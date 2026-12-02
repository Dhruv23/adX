"""Fit the core pack's synthesized voices to reference recordings (phase_13.md 6).

    python tools/packs/fit_core.py [--only NAME...] [--iterations N]

Every DrumSynth and VA voice in build_core.py has references - the real TR-808's hits
for the 808 voices, the TR-909's snare and hats, real 808 subs for the basses - fetched
from TidalCycles' Dirt-Samples into build/references/<voice>/ (local listening only;
never committed). A voice is rendered as one hit and compared with each reference by
three things, after aligning onsets and normalising level:

  envelope   RMS in dB over time (2 ms windows for 30 ms, then 10 ms to one second)
  spectrum   energy in 24 log-spaced bands, 30 Hz to 16 kHz, over its first 0.4 s
  pitch      the body's strongest partial, for the pitched voices (kicks, toms, congas)

The distance is the median over its references. A random local search over the voice's
parameters, from its recipe, keeps what lowers it. The fitted values are written to
tools/packs/core_fit.json, which build_core.py lays over its tables.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import random
import subprocess
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_core  # noqa: E402
from wavio import read_any  # noqa: E402

SOURCE = "https://raw.githubusercontent.com/tidalcycles/Dirt-Samples/master/"
REFS_DIR = REPO / "build" / "references"
FIT = Path(__file__).resolve().with_name("core_fit.json")

#: voice -> Dirt-Samples paths of its references.
REFS: dict[str, list[str]] = {
    "808 Kick Short": ["808bd/BD0010.WAV", "808bd/BD0025.WAV", "808bd/BD2525.WAV"],
    "808 Kick Long": ["808bd/BD0075.WAV", "808bd/BD2575.WAV", "808bd/BD1075.WAV"],
    "909 Kick": ["909/BT0A0A7.WAV", "techno/001_1.wav", "techno/000_0.wav"],
    "House Kick": ["house/000_BD.wav", "clubkick/1.wav", "clubkick/3.wav"],
    "Trap Kick": ["popkick/000_1.wav", "popkick/002_2.wav", "popkick/004_4.wav"],
    "808 Snare": ["808sd/SD0010.WAV", "808sd/SD0050.WAV", "808sd/SD5050.WAV"],
    "909 Snare": ["sn/ST0T0S3.wav", "sn/ST0T0S7.wav", "sd/rytm-01-classic.wav"],
    "Rimshot 808": ["808/RS.WAV", "rm/RIM0.wav"],
    "808 Clap": ["808/CP.WAV", "cp/HANDCLP0.wav"],
    "Snap": ["cp/HANDCLPA.wav", "realclaps/1.wav"],
    "808 Closed Hat": ["808/CH.WAV", "hh27/000_hh27closedhh.wav"],
    "808 Open Hat": ["808oh/OH25.WAV", "808oh/OH50.WAV"],
    "808 Hat Pair": ["808/CH.WAV", "hh27/000_hh27closedhh.wav"],
    # 909 Hat: Dirt-Samples has no TR-909 closed hat; it keeps its recipe, unfitted.
    "Trap Hat": ["808/CH.WAV"],
    "808 Cymbal": ["808cy/CY0050.WAV", "808cy/CY5050.WAV"],
    "808 Cowbell": ["808/CB.WAV", "cb/rytm-cb.wav"],
    "808 Clave": ["808/CL.WAV"],
    "Shaker": ["808/MA.WAV"],
    "808 Tom Low": ["808lt/LT25.WAV", "808lt/LT50.WAV"],
    "808 Tom Mid": ["808mt/MT25.WAV", "808mt/MT50.WAV"],
    "808 Tom High": ["808ht/HT25.WAV", "808ht/HT50.WAV"],
    "808 Conga Low": ["808lc/LC25.WAV", "808lc/LC50.WAV"],
    "808 Conga Mid": ["808mc/MC25.WAV", "808mc/MC50.WAV"],
    "808 Conga High": ["808hc/HC25.WAV", "808hc/HC50.WAV"],
    "808 Clean": ["jungbass/001_fat_808_sub.wav", "808bd/BD0075.WAV"],
    "808 Long Glide": ["jungbass/004_gliding_808_sub.wav", "jungbass/001_fat_808_sub.wav"],
    "Sub Sine": ["simplesine/000_sine.wav"],
}

#: Listened to beside their references, not fitted: real recordings already (VCSL), or
#: racks whose voices are fitted.
LISTEN_ONLY: dict[str, list[str]] = {
    "Acoustic Kick": ["gretsch/013_kick.wav"],
    "Acoustic Snare": ["gretsch/020_snare.wav", "gretsch/022_snarehard.wav"],
    "Rope Snare": ["gretsch/023_snareslack.wav"],
    "Piccolo Snare": ["gretsch/022_snarehard.wav"],
    "Acoustic Clap": ["realclaps/1.wav", "realclaps/2.wav"],
    "Acoustic Hat": ["gretsch/004_closedhat.wav", "gretsch/017_openhat.wav"],
    "Crash": ["hh27/001_hh27crash.wav"],
    "Suspended Cymbal": ["gretsch/019_ridecymbal.wav"],
    "909 Kick Hard": ["hardkick/VEC1 BD Distortion 06.wav", "909/BT0A0A7.WAV"],
    "Techno Rumble Kick": ["reverbkick/1.wav", "techno/001_1.wav"],
    "808 Distorted": ["jungbass/002_fukubass2.wav", "jungbass/001_fat_808_sub.wav"],
    "808 Punchy": ["808bd/BD5050.WAV", "808bd/BD2550.WAV"],
    "Trap Snare": ["sd/rytm-00-hard.wav", "808/CP.WAV"],
    "Stacked Clap": ["808/CP.WAV", "realclaps/3.wav"],
}

PITCHED = ("Kick", "Tom", "Conga", "808 Clean", "808 Long Glide")

#: What a voice is, kept while fitting: a closed hat stays short whatever a reference
#: from another machine does (the 909's closed hat has no reference of its own here).
BOUNDS: dict[str, dict[str, tuple[float, float]]] = {
    name: {"decay": (0.01, 0.3), "tune": (-12.0, 12.0)}
    for name in ("808 Closed Hat", "808 Hat Pair", "909 Hat", "Trap Hat")
}
LOG = {"decay", "pitchTime", "hat.openDecay", "env.decay", "pitchEnv.time"}

#: Searchable ranges by engine.
DRUM_SPACE = {
    "tune": (-24.0, 24.0),
    "decay": (0.01, 4.0),
    "tone": (0.0, 1.0),
    "click": (0.0, 1.0),
    "noise": (0.0, 1.0),
    "pitchDrop": (0.0, 48.0),
    "pitchTime": (0.002, 0.3),
    "drive": (0.0, 8.0),
    "sub": (0.0, 1.0),
}
VA_SPACE = {
    "env.decay": (0.2, 4.0),
    "pitchEnv.amount": (0.0, 36.0),
    "pitchEnv.time": (0.005, 0.3),
    "filter.drive": (0.0, 4.0),
    "osc2.level": (0.0, 0.5),
}
#: Per model, which drum parameters do anything (hats ignore the kick's pitch sweep).
DRUM_FREE = {
    0: ("tune", "decay", "tone", "click", "pitchDrop", "pitchTime", "drive", "sub"),
    1: ("tune", "decay", "tone", "noise", "click"),
    2: ("tune", "decay", "tone", "noise"),
    3: ("decay", "tone", "noise"),
    4: ("tune", "decay", "tone", "click", "pitchDrop", "pitchTime"),
    6: ("tune", "decay", "tone"),
    7: ("tune", "decay", "tone", "noise"),
    8: ("tune", "decay", "tone"),
    9: ("tune", "decay", "tone"),
    10: ("decay", "tone"),
    11: ("tune", "decay", "tone"),
}


def fetch(paths: list[str], folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for rel in paths:
        target = folder / rel.replace("/", " ")
        if not target.is_file():
            url = SOURCE + rel.replace(" ", "%20")
            subprocess.run(
                ["curl", "-s", "-f", "-A", "adx-ref", "-o", str(target), url], check=False
            )
        if target.is_file() and target.stat().st_size > 100:
            out.append(target)
    return out


def mono(path: Path) -> tuple[np.ndarray, int]:
    audio, rate = read_any(path)
    x = audio.mean(axis=1)
    if rate != 48000:  # linear resample: enough for envelopes and bands
        t = np.arange(int(len(x) * 48000 / rate)) * rate / 48000
        x = np.interp(t, np.arange(len(x)), x)
    return x, 48000


EDGES = np.geomspace(30, 16000, 25)


def profile(x: np.ndarray, rate: int) -> dict[str, np.ndarray | float]:
    x = x / (np.abs(x).max() + 1e-12)
    onset = int(np.argmax(np.abs(x) > 0.05))
    x = x[onset:]
    windows = [(i * 96, 96) for i in range(15)] + [(1440 + i * 480, 480) for i in range(200)]
    env = []
    for start, size in windows:
        seg = x[start : start + size]
        rms = float(np.sqrt(np.mean(seg**2))) if len(seg) else 0.0
        env.append(max(-60.0, 20 * math.log10(rms + 1e-9)))
    env_a = np.array(env)
    env_a -= env_a.max()
    seg = x[: int(0.4 * rate)]
    n = 1 << int(np.ceil(np.log2(max(len(seg), 64) * 2)))
    sp = np.abs(np.fft.rfft(seg * np.hanning(len(seg)), n)) ** 2
    fr = np.fft.rfftfreq(n, 1 / rate)
    bands = np.array([sp[(fr >= lo) & (fr < hi)].sum() for lo, hi in itertools.pairwise(EDGES)])
    bands = 10 * np.log10(bands + 1e-12)
    bands = np.maximum(bands - bands.max(), -60.0)
    body_seg = x[int(0.03 * rate) : int(0.35 * rate)]
    body = 0.0
    if len(body_seg) > 256:
        m = 1 << int(np.ceil(np.log2(len(body_seg) * 8)))
        bsp = np.abs(np.fft.rfft(body_seg * np.hanning(len(body_seg)), m))
        bfr = np.fft.rfftfreq(m, 1 / rate)
        band = (bfr >= 25) & (bfr <= 600)
        body = float(bfr[band][np.argmax(bsp[band])])
    return {"env": env_a, "bands": bands, "body": body}


def distance(a: dict, b: dict, pitched: bool) -> float:
    d = (
        float(np.mean(np.abs(a["env"] - b["env"]))) / 6
        + float(np.mean(np.abs(a["bands"] - b["bands"]))) / 6
    )
    if pitched and a["body"] > 0 and b["body"] > 0:
        d += 3 * abs(math.log2(a["body"] / b["body"]))
    return d


def render(type_: str, params: dict[str, float], key: str = "C2") -> tuple[np.ndarray, int]:
    from adx import engine_bridge
    from adx.engine_bridge import Project

    preset = REPO / "build" / "fit-voice.adxpreset"
    lines = ["[PRESET]", 'NAME="fit"', f"TYPE={type_}", "", "[PARAMS]"] + [
        f"{k}={v:.6g}" for k, v in params.items()
    ]
    preset.write_text("\n".join(lines) + "\n", encoding="utf-8")
    text = (
        "[PROJECT]\nADX_VERSION=2\n\n[CHANNEL D]\nINSTRUMENT=drumsynth\nOUTPUT=insert.1\n\n"
        f"[PATTERN P]\nLENGTH=1:0:0\nNOTES D\n  {key} 0:0:0 0:2:0 110\n\n"
        '[PLAYLIST]\nTRACK 1\n  PATTERN P 0:0:0\n\n[MIXER]\nINSERT 1 name="Master"\n'
    )
    project, _ = Project.loads(text)
    project.apply_preset(int(project.channels_info()[0]["id"]), str(preset))
    out = REPO / "build" / "fit-voice.wav"
    engine_bridge.render_to_file(project, str(out), tail_seconds=1.5)
    audio, rate = read_any(out)
    return audio.mean(axis=1), rate


def recipe(name: str) -> tuple[str, dict[str, float]]:
    if name in build_core.DRUMS:
        return "drumsynth", dict(build_core.DRUMS[name][2])
    return "va", dict(build_core.SYNTHS[name][2])


def space(type_: str, params: dict[str, float]) -> dict[str, tuple[float, float]]:
    if type_ == "va":
        return VA_SPACE
    free = DRUM_FREE.get(int(params.get("model", 0)), ("decay", "tone"))
    return {k: DRUM_SPACE[k] for k in free}


def propose(
    value: float, lo: float, hi: float, log: bool, scale: float, rng: random.Random
) -> float:
    if log:
        v = math.exp(math.log(max(value, lo)) + rng.gauss(0, scale * math.log(hi / lo)))
    else:
        v = value + rng.gauss(0, scale * (hi - lo))
    return min(hi, max(lo, v))


def fit(name: str, iterations: int, seed: int = 7) -> tuple[dict[str, float], float, float]:
    type_, params = recipe(name)
    refs = fetch(REFS[name], REFS_DIR / name)
    if not refs:
        raise RuntimeError(f"{name}: no references")
    targets = [profile(*mono(r)) for r in refs]
    pitched = any(word in name for word in PITCHED)
    free = {**space(type_, params), **BOUNDS.get(name, {})}
    for key, (lo, hi) in BOUNDS.get(name, {}).items():
        if key in params:
            params[key] = min(hi, max(lo, params[key]))
    defaults = {
        "tune": 0.0,
        "decay": 0.4,
        "tone": 0.5,
        "click": 0.5,
        "noise": 0.5,
        "pitchDrop": 24.0,
        "pitchTime": 0.04,
        "drive": 0.0,
        "sub": 0.0,
        "env.decay": 0.3,
        "pitchEnv.amount": 0.0,
        "pitchEnv.time": 0.05,
        "filter.drive": 0.0,
        "osc2.level": 0.0,
    }
    current = {**{k: defaults[k] for k in free}, **params}

    note = build_core.ROOTS.get(name, "C2")

    def score(p: dict[str, float]) -> float:
        audio, rate = render(type_, p, note)
        mine = profile(audio, rate)
        return float(np.median([distance(mine, t, pitched) for t in targets]))

    best = score(current)
    start = best
    rng = random.Random(seed)
    for i in range(iterations):
        scale = 0.25 * (1 - i / iterations) + 0.03
        trial = dict(current)
        for key in rng.sample(list(free), k=min(len(free), rng.choice((1, 1, 2, 3)))):
            lo, hi = free[key]
            trial[key] = propose(
                float(trial.get(key, defaults[key])), lo, hi, key in LOG, scale, rng
            )
        got = score(trial)
        if got < best:
            best, current = got, trial
    fitted = {k: round(float(v), 4) for k, v in current.items() if k in free}
    return fitted, start, best


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", nargs="*")
    parser.add_argument("--iterations", type=int, default=140)
    args = parser.parse_args(argv)
    results = json.loads(FIT.read_text(encoding="utf-8")) if FIT.is_file() else {}
    for name in args.only or list(REFS):
        fitted, start, best = fit(name, args.iterations)
        results[name] = fitted
        print(f"{name:18} distance {start:6.2f} -> {best:6.2f}  {fitted}", flush=True)
        FIT.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for name, paths in LISTEN_ONLY.items():
        fetch(paths, REFS_DIR / name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
