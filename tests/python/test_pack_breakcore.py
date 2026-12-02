"""The breakcore pack's own tests (phase_18.md 6): the breaks render deterministically,
their slices start on onsets, a sliced break follows the project's tempo, importing a
break gives the shipped slices back, the reese beats faster as it rises, the 7/4
template's bars are seven beats, and nothing third-party is in the pack."""

from __future__ import annotations

import os
import pathlib
import re
import subprocess
import sys

import numpy as np
import pytest

from adx import engine_bridge
from adx.engine_bridge import Project

REPO = pathlib.Path(__file__).resolve().parents[2]
PACKS = REPO / "engine" / "preset" / "packs"
PACK = PACKS / "breakcore"
pytestmark = pytest.mark.skipif(not PACK.is_dir(), reason="the breakcore pack is not built")
sys.path.insert(0, str(REPO / "tools" / "packs"))
RATE = 48000
PPQ = 3840
SLICES = sorted((PACK / "breaks").glob("*-slices.adxpreset"))


def store_wav(preset: pathlib.Path) -> pathlib.Path | None:
    import render_multisample

    m = re.search(r'ZONE "lib://rendered/([^"]+)"', preset.read_text("utf-8"))
    if m is None:
        return None
    path = render_multisample.default_out() / m.group(1)
    return path if path.is_file() else None


def starts(preset: pathlib.Path) -> list[int]:
    return [int(s) for s in re.findall(r"^ZONE .* start=(\d+)", preset.read_text("utf-8"), re.M)]


def test_breaks_render_deterministic(tmp_path: pathlib.Path) -> None:
    """Each break's performance renders to its committed hash with no library store
    (its fallbacks), so the hash means the same on every machine."""
    probe = (
        "import hashlib, sys, pathlib\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from adx import engine_bridge\n"
        "from adx.engine_bridge import Project\n"
        "for src in sorted(pathlib.Path(sys.argv[2]).glob('*.adx')):\n"
        "    p, d = Project.load(str(src))\n"
        "    out = pathlib.Path(sys.argv[3]) / (src.stem + '.wav')\n"
        "    engine_bridge.render_to_file(p, str(out), tail_seconds=0.0)\n"
        "    print(src.name, hashlib.sha256(out.read_bytes()).hexdigest())\n"
    )
    empty = tmp_path / "empty"
    empty.mkdir()
    env = {**os.environ, "ADX_LIBRARY_STORE": str(empty)}
    done = subprocess.run(
        [
            sys.executable,
            "-c",
            probe,
            str(REPO / "app"),
            str(PACK / "breaks" / "src"),
            str(tmp_path),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=True,
        timeout=600,
    )
    rendered = dict(
        ln.split() for ln in done.stdout.splitlines() if ln.endswith(tuple("0123456789abcdef"))
    )
    committed = dict(
        ln.split()
        for ln in (PACK / "breaks" / "src" / "hashes.txt").read_text("utf-8").splitlines()
        if ln and not ln.startswith("#")
    )
    assert len(committed) == 10
    assert rendered == committed


@pytest.mark.parametrize("preset", SLICES, ids=lambda p: p.stem)
def test_break_slices_on_onsets(preset: pathlib.Path) -> None:
    """Every slice starts within 2 ms of a detected onset; none is shorter than 20 ms."""
    wav = store_wav(preset)
    if wav is None:
        pytest.skip("the break renders are not in this library store")
    onsets = np.array(sorted(engine_bridge.detect_onsets(str(wav)))) * RATE
    points = starts(preset)
    ends = [int(e) for e in re.findall(r"^ZONE .* end=(\d+)", preset.read_text("utf-8"), re.M)]
    assert len(points) >= 8
    for start, end in zip(points, ends, strict=True):
        assert end - start >= 0.020 * RATE
        if start == 0:
            continue
        assert np.min(np.abs(onsets - start)) <= 0.002 * RATE, start


def test_slicer_tempo_follow(tmp_path: pathlib.Path) -> None:
    """Think Funky (112 BPM), each slice played at its own beat in a 174 BPM project:
    every slice still lands on its beat in the eighth bar."""
    preset = PACK / "breaks" / "think-funky-slices.adxpreset"
    wav = store_wav(preset)
    if wav is None:
        pytest.skip("the break renders are not in this library store")
    from packlib import note_name

    from adx.testing.wav import read_wav

    points = starts(preset)
    zones = [ln for ln in preset.read_text("utf-8").splitlines() if ln.startswith("ZONE ")]
    loop_beats = 16  # four bars
    notes = []
    for rep in range(2):
        for i, start in enumerate(points):
            ticks = round((start / RATE * 112 / 60 + rep * loop_beats) * PPQ)
            at = f"{ticks // (4 * PPQ)}:{ticks % (4 * PPQ) // PPQ}:{ticks % PPQ}"
            notes.append(f"  {note_name(48 + i)} {at} 0:0:{PPQ // 4} 100")
    zone_lines = "".join(
        z.replace(f'"lib://rendered/breakcore/{wav.name}"', f'"{wav.as_posix()}"') + "\n"
        for z in zones
    )
    text = (
        "[PROJECT]\nADX_VERSION=2\n\n[TEMPO]\n0:0:0 174\n\n"
        f"[CHANNEL S]\nINSTRUMENT=slicer\nPARAM choke=1\n{zone_lines}OUTPUT=insert.1\n\n"
        "[PATTERN P]\nLENGTH=8:0:0\nNOTES S\n" + "\n".join(notes) + "\n\n"
        '[PLAYLIST]\nTRACK 1\n  PATTERN P 0:0:0\n\n[MIXER]\nINSERT 1 name="Master"\n'
    )
    project, diagnostics = Project.loads(text)
    assert not diagnostics, diagnostics
    out = tmp_path / "follow.wav"
    engine_bridge.render_to_file(project, str(out), tail_seconds=0.5)
    fast = read_wav(out)[0].mean(axis=1)
    source = read_wav(wav)[0]
    source = source.mean(axis=1) if source.ndim == 2 else source
    # Each slice of the fourth bar, second time round, found in the render by its own
    # first 20 ms (in a dense break an onset detector loses some): on its beat.
    last_bar = [p for p in points if p / RATE * 112 / 60 >= 12]
    assert last_bar
    width, reach = int(0.020 * RATE), int(0.1 * RATE)
    for start in last_bar:
        expected = round((start / RATE * 112 / 60 + loop_beats) * 60 / 174 * RATE)
        template = source[start : start + width]
        if float(np.abs(template).max()) < 1e-3:
            continue
        window = fast[expected - reach : expected + reach + width]
        scores = np.array(
            [
                np.dot(window[i : i + width], template)
                / (np.linalg.norm(window[i : i + width]) + 1e-9)
                for i in range(len(window) - width)
            ]
        )
        lag = int(np.argmax(scores)) - reach
        assert abs(lag) <= 0.002 * RATE, (start, lag)


@pytest.mark.parametrize("preset", SLICES[:3], ids=lambda p: p.stem)
def test_import_break_roundtrip(preset: pathlib.Path) -> None:
    """Importing a rendered break gives the shipped preset's slice points back."""
    import import_break

    wav = store_wav(preset)
    if wav is None:
        pytest.skip("the break renders are not in this library store")
    _text, points, _bpm = import_break.import_break(wav, "Check", "breakcore", bpm=112)
    assert points == starts(preset)


def test_reese_beating_tracks_pitch(tmp_path: pathlib.Path) -> None:
    """The two saws' beating speeds up as the reese rises: C3 < C4 < C5."""
    from adx.testing.wav import read_wav

    rates = []
    for key, name in ((48, "C3"), (60, "C4"), (72, "C5")):
        params = {
            "osc1.wave": 1,
            "osc1.fine": -25,
            "osc2.wave": 1,
            "osc2.fine": 25,
            "osc2.level": 1,
            "filter.type": 1,
            "filter.cutoff": 20000,
            "env.sustain": 1,
        }
        lines = "".join(f"PARAM {k}={v}\n" for k, v in params.items())
        text = (
            "[PROJECT]\nADX_VERSION=2\n\n[TEMPO]\n0:0:0 120\n\n"
            f"[CHANNEL R]\nINSTRUMENT=va\n{lines}OUTPUT=insert.1\n\n"
            f"[PATTERN P]\nLENGTH=2:0:0\nNOTES R\n  {name} 0:0:0 2:0:0 100\n\n"
            '[PLAYLIST]\nTRACK 1\n  PATTERN P 0:0:0\n\n[MIXER]\nINSERT 1 name="Master"\n'
        )
        project, _ = Project.loads(text)
        out = tmp_path / f"reese-{name}.wav"
        engine_bridge.render_to_file(project, str(out), tail_seconds=0.0)
        audio, _ = read_wav(out)
        x = audio.mean(axis=1)[RATE // 2 : RATE * 3]
        f0 = 440 * 2 ** ((key - 69) / 12)
        spec = np.fft.rfft(x)
        freqs = np.fft.rfftfreq(len(x), 1 / RATE)
        spec[(freqs < f0 * 0.9) | (freqs > f0 * 1.1)] = 0
        envelope = np.sqrt(
            np.convolve(np.fft.irfft(spec, len(x)) ** 2, np.ones(240) / 240, mode="same")
        )
        e = envelope - envelope.mean()
        es = np.abs(np.fft.rfft(e * np.hanning(len(e))))
        ef = np.fft.rfftfreq(len(e), 1 / RATE)
        band = (ef > 0.5) & (ef < 60)
        rates.append(float(ef[band][np.argmax(es[band])]))
    assert rates[0] < rates[1] < rates[2], rates


def test_odd_meter_template() -> None:
    """breakcore_7_4_180's bar lines fall every seven beats."""
    path = PACK / "templates" / "breakcore_7_4_180.adx"
    text = path.read_text("utf-8")
    assert re.search(r"^\[METER\]\n0:0:0 7/4$", text, re.M)
    project, diagnostics = Project.load(str(path))
    assert not diagnostics
    for pattern in project.patterns_info():
        assert int(pattern["length"]) % (7 * 3840) == 0, pattern


def test_no_third_party_breaks() -> None:
    """Only adX's own renders and CC0 libraries: every sample the pack names is
    lib://rendered/breakcore/ or lib://vcsl/, and every asset is shippable."""
    import licence_report

    for f in [*PACK.rglob("*.adxpreset"), *PACK.rglob("*.adxrack")]:
        for path in re.findall(r'ZONE "([^"]+)"', f.read_text("utf-8")):
            assert path.startswith(("lib://rendered/breakcore/", "lib://vcsl/")), (f.name, path)
    pack = next(p for p in licence_report.packs() if p.id == "breakcore")
    assert all(a.redistributable for a in pack.assets)
    assert "amen" not in " ".join(
        p.name.lower() for p in PACK.rglob("*") if "amen-free" not in p.name
    )
