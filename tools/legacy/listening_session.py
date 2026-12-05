"""A pack's listening session for its human gate (phase_14.md 3 and the phases after it).

    python tools/packs/listening_session.py PACK [--refs DIR] [--out DIR]

Every sound in the pack is auditioned with its category's phrase (audition.py) into
OUT/<Category>/<Sound>/, the folder tools/packs/listen_gui.py opens. Where reference
tracks are given (--refs: a folder of the user's own audio, never committed), each is
decoded, measured (Phase 10's key and tempo analyzers, its loudness) and, for every sound,
the reference's most exposed moment for that sound's family is cut out - the stretch
richest in the sub for a bass, in 1-6 kHz tone for a lead, in transients for drums - and
put beside it at the sound's own loudness: "<Sound> - reference <track> @m:ss". A chain
(a vocal or bus chain, which makes no sound of its own) gets the reference's vocal-band
moment run through it instead: "<Chain> - on <track> @m:ss", beside the dry excerpt.

LISTEN.md lists every sound and each reference's key, tempo and loudness. Notes made in
listen_gui are saved to OUT/listening_notes.json.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "packs"))
sys.path.insert(0, str(REPO / "app"))

import audition  # noqa: E402
from wavio import read_any, write_wav  # noqa: E402

RATE = 48000
EXCERPT = 8.0  # seconds
AUDIO = {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".mp4", ".aiff", ".aif"}

#: The phase each pack's gate belongs to.
PHASE = {
    "hyperpop": 14,
    "hardcore": 15,
    "classical": 16,
    "ambient": 17,
    "breakcore": 18,
    "phonk": 19,
    "vocal": 19,
    "core": 13,
}


@dataclass
class Reference:
    name: str
    wav: Path
    audio: np.ndarray  # (frames, 2)
    lufs: float
    key: str
    bpm: float
    features: dict[str, np.ndarray]


def decode(src: Path, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / (src.stem + ".wav")
    if not target.is_file() or target.stat().st_mtime < src.stat().st_mtime:
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "quiet",
                "-y",
                "-i",
                str(src),
                "-ac",
                "2",
                "-ar",
                str(RATE),
                "-c:a",
                "pcm_f32le",
                str(target),
            ],
            check=True,
        )
    return target


def frame_features(x: np.ndarray) -> dict[str, np.ndarray]:
    """Per half-second frame: energy in each family's band, and spectral flux."""
    mono = x.mean(axis=1)
    hop = RATE // 2
    n = len(mono) // hop
    bands = {
        "sub": (30, 120),
        "low": (120, 400),
        "mid": (400, 2000),
        "tone": (1000, 6000),
        "air": (6000, 16000),
        "voice": (300, 3400),
    }
    out: dict[str, list[float]] = {k: [] for k in [*bands, "flux", "total"]}
    previous = None
    freqs = np.fft.rfftfreq(hop, 1 / RATE)
    for i in range(n):
        seg = mono[i * hop : (i + 1) * hop] * np.hanning(hop)
        spec = np.abs(np.fft.rfft(seg)) ** 2
        total = float(spec.sum()) + 1e-12
        out["total"].append(total)
        for name, (lo, hi) in bands.items():
            out[name].append(float(spec[(freqs >= lo) & (freqs < hi)].sum()) / total)
        mag = np.sqrt(spec)
        out["flux"].append(
            float(np.maximum(mag - previous, 0).sum() / (mag.sum() + 1e-12))
            if previous is not None
            else 0.0
        )
        previous = mag
    return {k: np.asarray(v) for k, v in out.items()}


def family(category: str) -> str:
    top = category.split("/")[0]
    if category.startswith("Drums/Kick") or category.startswith("Bass"):
        return "sub"
    if top == "Drums":
        return "flux"
    if top in ("Lead", "Pluck", "Guitar") or category.startswith("Keys"):
        return "tone"
    if top in ("Pad", "Strings", "Choir", "Brass", "Woodwind"):
        return "mid"
    if top == "Chain":
        return "voice"
    return "flux"


def best_window(ref: Reference, fam: str, used: set[int]) -> int:
    """The excerpt's first frame: where `fam` is strongest, in a loud enough stretch,
    preferring a window no other family took."""
    f = ref.features
    width = int(EXCERPT * 2)
    loud = f["total"] > np.percentile(f["total"], 40)
    score = np.convolve(f[fam] * loud, np.ones(width) / width, mode="valid")
    order = np.argsort(score)[::-1]
    for start in order:
        if all(abs(int(start) - u) >= width for u in used):
            return int(start)
    return int(order[0])


def excerpt(ref: Reference, start_frame: int, target_lufs: float) -> np.ndarray:
    from adx import engine_bridge

    a = start_frame * RATE // 2
    piece = ref.audio[a : a + int(EXCERPT * RATE)].astype(np.float32)
    fade = int(0.05 * RATE)
    ramp = np.linspace(0, 1, fade)[:, None]
    piece[:fade] *= ramp
    piece[-fade:] *= ramp[::-1]
    lufs = float(engine_bridge.measure_loudness(piece, RATE)["integrated"])
    if np.isfinite(lufs) and np.isfinite(target_lufs):
        piece *= 10 ** ((target_lufs - lufs) / 20)
    return np.clip(piece, -1, 1)


def load_reference(src: Path, scratch: Path) -> Reference:
    from adx import engine_bridge

    wav = decode(src, scratch)
    audio, _rate = read_any(wav)
    lufs = float(engine_bridge.measure_loudness(audio.astype(np.float32), RATE)["integrated"])
    key_result = engine_bridge.analyze("key", {"path": str(wav)})
    bpm_result = engine_bridge.analyze("bpm", {"path": str(wav)})
    found = key_result.get("key") or key_result
    if isinstance(found, dict):
        key = f"{found.get('name', '?')} (confidence {float(found.get('confidence', 0)):.2f})"
    else:
        key = str(key_result.get("name") or found or "?")
    bpm = float(bpm_result.get("bpm") or 0.0)
    return Reference(src.stem, wav, audio, lufs, key, bpm, frame_features(audio))


def stamp(frame: int) -> str:
    seconds = frame // 2
    return f"{seconds // 60}.{seconds % 60:02d}"


def safe(name: str) -> str:
    return "".join(c if c.isalnum() or c in " -_()&'" else "_" for c in name).strip()


def chain_on(chain: Path, piece: np.ndarray) -> np.ndarray:
    import kick_lab

    return kick_lab.through_chain(chain, piece, len(piece) / RATE)


def session(pack: str, refs_dir: Path | None, out: Path, voicebank: str | None = None) -> Path:
    root = REPO / "engine" / "preset" / "packs" / pack
    if out.exists():
        notes = out / "listening_notes.json"
        kept = notes.read_text(encoding="utf-8") if notes.is_file() else None
        shutil.rmtree(out)
        out.mkdir(parents=True)
        if kept:
            notes.write_text(kept, encoding="utf-8")
    out.mkdir(parents=True, exist_ok=True)
    references: list[Reference] = []
    if refs_dir and refs_dir.is_dir():
        for src in sorted(p for p in refs_dir.iterdir() if p.suffix.lower() in AUDIO):
            references.append(load_reference(src, REPO / "build" / f"{pack}-refs"))
    used: dict[tuple[str, str], int] = {}
    taken: dict[str, set[int]] = {r.name: set() for r in references}
    rows = []
    sounds = sorted([*root.rglob("*.adxpreset"), *root.rglob("*.adxrack")])
    for sound in sounds:
        text = sound.read_text(encoding="utf-8")
        is_chain = sound.suffix == ".adxrack" and "[LAYER" not in text
        if (
            sound.suffix == ".adxpreset"
            and "TYPE=sampler" not in text
            and not any(
                f"TYPE={t}" in text
                for t in (
                    "va",
                    "fm",
                    "physical",
                    "wavetable",
                    "drumsynth",
                    "additive",
                    "granular",
                    "slicer",
                    "voice",
                    "gm",
                )
            )
        ):
            continue
        category_line = next(
            (ln for ln in text.splitlines() if ln.startswith("CATEGORY=")), "CATEGORY=Misc"
        )
        category = category_line.split("=", 1)[1]
        name = next(
            (ln.split("=", 1)[1].strip('"') for ln in text.splitlines() if ln.startswith("NAME=")),
            sound.stem,
        )
        folder = out / category.replace("/", " - ") / safe(name)
        folder.mkdir(parents=True, exist_ok=True)
        fam = family(category)
        lufs = float("nan")
        if not is_chain:
            result = audition.audition(
                sound, out=REPO / "build" / f"{pack}-audition", voicebank=voicebank
            )
            lufs = float(result["lufs"])
            shutil.copy2(result["wav"], folder / f"{safe(name)} - adX phrase.wav")
        for ref in references:
            key = (ref.name, fam)
            if key not in used:
                used[key] = best_window(ref, fam, taken[ref.name])
                taken[ref.name].add(used[key])
            start = used[key]
            target = lufs if np.isfinite(lufs) else -16.0
            piece = excerpt(ref, start, target)
            label = f"{safe(name)} - reference {safe(ref.name)[:40]} @{stamp(start)}"
            if is_chain:
                write_wav(
                    folder / f"{safe(name)} - dry {safe(ref.name)[:40]} @{stamp(start)}.wav",
                    piece,
                    RATE,
                )
                wet = chain_on(sound, piece)
                write_wav(
                    folder / f"{safe(name)} - on {safe(ref.name)[:40]} @{stamp(start)}.wav",
                    np.clip(wet, -1, 1),
                    RATE,
                )
            else:
                write_wav(folder / f"{label}.wav", piece, RATE)
        rows.append((category, name, lufs, "chain" if is_chain else fam))
    phase = PHASE.get(pack, 0)
    lines = [
        f"# {pack}: listening session (phase {phase})",
        "",
        f"Open it with `python tools/packs/listen_gui.py {out.relative_to(REPO).as_posix()}`;",
        "notes save to listening_notes.json as you type. The gate wants a verdict per family",
        "in your words; matched-loudness A/Bs are beside each sound where references were given.",
        "",
    ]
    if references:
        lines += [
            "## References (local only, never committed)",
            "",
            "| Track | Key | BPM | LUFS |",
            "|---|---|---|---|",
        ]
        lines += [f"| {r.name} | {r.key} | {r.bpm:.1f} | {r.lufs:.1f} |" for r in references]
        lines += ["", "Excerpts were taken where each family is most exposed:", ""]
        for (ref_name, fam), start in sorted(used.items()):
            lines.append(f"- {ref_name}: {fam} at {stamp(start).replace('.', ':')}")
        lines.append("")
    else:
        lines += [
            "No reference tracks yet: drop your own into a folder and rerun with",
            "`--refs <folder>` to get excerpts at matched loudness beside every sound.",
            "",
        ]
    lines += ["| Category | Sound | LUFS | Family |", "|---|---|---|---|"]
    lines += [f"| {c} | {n} | {lufs:.1f} | {f} |" for c, n, lufs, f in sorted(rows)]
    (out / "LISTEN.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "references.json").write_text(
        json.dumps(
            [{"track": r.name, "key": r.key, "bpm": r.bpm, "lufs": r.lufs} for r in references],
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pack")
    parser.add_argument("--refs", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument(
        "--voicebank",
        default=os.environ.get("ADX_TETO_DIR", ""),
        help="UTAU bank for Voice sounds (default: ADX_TETO_DIR); silent without one",
    )
    args = parser.parse_args(argv)
    phase = PHASE.get(args.pack, 0)
    out = (args.out or REPO / "build" / f"phase{phase}-listening" / args.pack).resolve()
    made = session(args.pack, args.refs, out, args.voicebank or None)
    print(f"listening session: {made}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
