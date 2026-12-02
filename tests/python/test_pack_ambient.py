"""The ambient pack's own tests (phase_17.md 6): the steel pan's partials and its
aftersound, the Wurlitzer's bark rising with velocity, a 45 s hall that dies cleanly
and costs the same in silence, and the c418 pack left exactly as it was."""

from __future__ import annotations

import itertools
import pathlib
import sys
import time

import numpy as np
import pytest

from adx import engine_bridge
from adx.engine_bridge import Project

REPO = pathlib.Path(__file__).resolve().parents[2]
PACKS = REPO / "engine" / "preset" / "packs"
PACK = PACKS / "ambient"
pytestmark = pytest.mark.skipif(not PACK.is_dir(), reason="the ambient pack is not built")
sys.path.insert(0, str(REPO / "tools" / "packs"))
RATE = 48000


def render_rack(
    rack: pathlib.Path, key: str, velocity: int, tmp: pathlib.Path, seconds: float = 4.0
) -> np.ndarray:
    from adx.testing.wav import read_wav

    project, _ = Project.loads(
        '[PROJECT]\nADX_VERSION=2\n\n[TEMPO]\n0:0:0 120\n\n[MIXER]\nINSERT 1 name="Master"\n'
    )
    result = project.insert_rack(str(rack), [str(PACKS)])
    assert not result.get("diagnostics")
    notes = np.zeros(1, dtype=engine_bridge.empty_notes().dtype)
    notes[0]["length"] = 3840
    notes[0]["pitch"] = _midi(key)
    notes[0]["velocity"] = velocity
    notes[0]["release"] = 64
    length = 3840 * 8
    project.apply(engine_bridge.commands.build("AddPatternNew", "N", length, ""))
    for channel in project.channels():
        project.apply(
            engine_bridge.commands.edit_notes(
                "N", channel, np.zeros(0, dtype=np.uint32), engine_bridge.empty_notes(), notes, "N"
            )
        )
    project.apply(engine_bridge.commands.build("AddPlaylistTrackNew", "N"))
    track = int(project.playlist_info()["tracks"][0]["id"])
    pid = next(int(p["id"]) for p in project.patterns_info() if p["name"] == "N")
    project.apply(engine_bridge.commands.build("AddPatternItem", track, pid, 0, length))
    out = tmp / f"{rack.stem}-{key}-{velocity}.wav"
    engine_bridge.render_to_file(project, str(out), tail_seconds=seconds)
    audio, _ = read_wav(out)
    return audio.mean(axis=1)


def _midi(name: str) -> int:
    sys.path.insert(0, str(REPO / "tools" / "packs"))
    from packlib import midi

    return midi(name)


def band_db(x: np.ndarray, f: float, width: float = 0.03) -> np.ndarray:
    """The level of the partial near `f` over time (50 ms frames, dB)."""
    hop = RATE // 20
    out = []
    for i in range(0, len(x) - hop * 2, hop):
        seg = x[i : i + hop * 2] * np.hanning(hop * 2)
        spec = np.abs(np.fft.rfft(seg))
        freqs = np.fft.rfftfreq(len(seg), 1 / RATE)
        band = (freqs > f * (1 - width)) & (freqs < f * (1 + width))
        out.append(20 * np.log10(spec[band].max() + 1e-12))
    return np.array(out)


def test_steel_pan_partials(tmp_path: pathlib.Path) -> None:
    """At C5 the first three partials sit at 1 : 2 : 3 within 1 %, and the third
    outlasts the first by 1.4x or more (the aftersound)."""
    x = render_rack(PACK / "keys" / "steel-pan.adxrack", "C5", 100, tmp_path, 6.0)
    f0 = 523.25
    onset = int(np.argmax(np.abs(x) > 0.05 * np.abs(x).max()))
    head = x[onset : onset + RATE // 2] * np.hanning(RATE // 2)
    spec = np.abs(np.fft.rfft(head, 8 * len(head)))
    freqs = np.fft.rfftfreq(8 * len(head), 1 / RATE)

    def peak(near: float) -> float:
        band = (freqs > near * 0.95) & (freqs < near * 1.05)
        return float(freqs[band][np.argmax(spec[band])])

    p1, p2, p3 = peak(f0), peak(2 * f0), peak(3 * f0)
    assert p2 / p1 == pytest.approx(2.0, rel=0.01)
    assert p3 / p1 == pytest.approx(3.0, rel=0.01)

    def ring(f: float) -> float:
        level = band_db(x[onset:], f)
        top = int(np.argmax(level))
        below = np.nonzero(level[top:] < level[top] - 30)[0]
        return (below[0] if len(below) else len(level) - top) / 20.0

    assert ring(p3) >= 1.4 * ring(p1), (ring(p1), ring(p3))


def test_wurlitzer_velocity_drive(tmp_path: pathlib.Path) -> None:
    """The 2nd and 3rd harmonics against the fundamental grow with velocity: the bark."""
    rack = PACK / "keys" / "wurlitzer.adxrack"
    ratios = []
    for velocity in (40, 120):
        x = render_rack(rack, "C4", velocity, tmp_path, 2.0)
        onset = int(np.argmax(np.abs(x) > 0.05 * np.abs(x).max()))
        seg = x[onset + RATE // 20 : onset + RATE // 2] * np.hanning(RATE // 2 - RATE // 20)
        spec = np.abs(np.fft.rfft(seg, 4 * len(seg)))
        freqs = np.fft.rfftfreq(4 * len(seg), 1 / RATE)
        f0 = 261.63
        at = [
            float(spec[(freqs > f * 0.98) & (freqs < f * 1.02)].max()) for f in (f0, 2 * f0, 3 * f0)
        ]
        ratios.append((at[1] + at[2]) / at[0])
    assert ratios[1] > ratios[0] * 1.2, ratios


def test_long_tail_no_denormals() -> None:
    """The 45 s Infinite Hall, two seconds of input then silence: the CPU per block stays
    flat while it rings down (no denormal slowdown), and the output decays cleanly."""
    import tempfile

    from wavio import write_wav

    from adx.engine_bridge import Engine

    chain = (PACK / "chains" / "infinite-hall.adxrack").read_text("utf-8")
    slots = [
        ln[5:]
        for ln in chain.split("[CHAIN]", 1)[1].split("\n[", 1)[0].splitlines()
        if ln.startswith("SLOT ")
    ]
    with tempfile.TemporaryDirectory() as scratch:
        noise = np.random.default_rng(5).standard_normal((RATE * 2, 2)) * 0.2
        wav = pathlib.Path(scratch) / "in.wav"
        write_wav(wav, noise, RATE)
        mixer = "\n".join(f"  SLOT {i + 1} {s}" for i, s in enumerate(slots))
        text = (
            "[PROJECT]\nADX_VERSION=2\n\n[TEMPO]\n0:0:0 120\n\n"
            f'[PLAYLIST]\nTRACK 1 out=insert.2\n  AUDIO "{wav.as_posix()}" 0:0:0\n\n'
            f'[MIXER]\nINSERT 1 name="Master"\nINSERT 2 name="Hall"\n{mixer}\n'
            "ROUTE insert.2 -> insert.1\n"
        )
        project, diagnostics = Project.loads(text, scratch)
        assert not diagnostics, diagnostics
        engine = Engine(loopback=0)
        engine.set_project(project)
        engine.start()
        times = []
        try:
            engine.capture_start()
            engine.play()
            for _chunk in range(60):  # 60 chunks of 2 s
                began = time.perf_counter()
                for _ in range(375):
                    engine.render_offline(256)
                times.append(time.perf_counter() - began)
            result = engine.capture_stop()
        finally:
            engine.stop()
    out = np.asarray(result["samples"], dtype=np.float32).reshape(-1, 2)
    assert np.isfinite(out).all()
    # After the input: as costly at the end, in near-silence, as just after it.
    early, late = np.median(times[2:8]), np.median(times[-6:])
    assert late < early * 1.5 + 0.002, (early, late)
    level = [
        float(np.sqrt(np.mean(out[i * RATE * 10 : (i + 1) * RATE * 10] ** 2)))
        for i in range(1, len(out) // (RATE * 10))
    ]
    assert all(b <= a * 1.05 + 1e-7 for a, b in itertools.pairwise(level)), level


def test_c418_pack_unchanged() -> None:
    """Phase 4's c418 presets keep their golden hashes (the Phase 11 baseline)."""
    golden = REPO / "tests" / "golden"

    def c418(path: pathlib.Path) -> dict[str, str]:
        rows = [
            ln.split()
            for ln in path.read_text("utf-8").splitlines()
            if ln.startswith("preset/c418/")
        ]
        return {r[0]: r[1] for r in rows}

    baseline = c418(golden / "baseline_phase11" / "instruments.txt")
    assert len(baseline) >= 5
    assert c418(golden / "instruments.txt") == baseline
