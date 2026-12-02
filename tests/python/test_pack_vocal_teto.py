"""The vocal pack through a real voicebank (phase_19.md 7, the voicebank-tagged half).

Kasane Teto is the reference bank. Its licence forbids shipping it, so these run only
where ADX_TETO_DIR points at the extracted bank (third_party_assets/voicebanks/teto/
重音テト音声ライブラリー on the development machine) and skip everywhere else, CI
included. CI covers the bank-less path in test_pack_phonk_vocal.py.

Every Voice preset and stack sings its audition phrase: audible, finite, within the
taxonomy's loudness window, and bit-identical to its hash in
tests/golden/voicebank_teto.txt (ADX_UPDATE_GOLDEN=1 rewrites it). The presets sing in
tune, and Choir of One's 16-bar phrase fits the Voice cache's budget.
"""

from __future__ import annotations

import os
import pathlib
import sys

import numpy as np
import pytest

from adx import engine_bridge, taxonomy
from adx.engine_bridge import Project

REPO = pathlib.Path(__file__).resolve().parents[2]
PACKS = REPO / "engine" / "preset" / "packs"
VOCAL = PACKS / "vocal"
GOLDEN = REPO / "tests" / "golden" / "voicebank_teto.txt"
sys.path.insert(0, str(REPO / "tools" / "packs"))
RATE = 48000
PPQ = 3840
TETO = os.environ.get("ADX_TETO_DIR", "")

pytestmark = [
    pytest.mark.voicebank,
    pytest.mark.skipif(
        not TETO or not pathlib.Path(TETO).is_dir(),
        reason="voicebank: needs the Teto reference bank (ADX_TETO_DIR), local only",
    ),
]

SOUNDS = sorted([*(VOCAL / "voices").glob("*.adxpreset"), *(VOCAL / "stacks").glob("*.adxrack")])

# The Voice cache keeps every render (P4-7), so a stack's cost is what it leaves there.
# A 16-bar phrase at 120 BPM is 32 s; four layers of it, mono float at 48 kHz, are
# 24.6 MB of sung audio. The budget allows each note's consonant lead and release tail
# on top of that (2x), and 64 MiB at most. No earlier plan stated one; this is it.
CACHE_BUDGET_FACTOR = 2.0
CACHE_BUDGET_BYTES = 64 * 1024 * 1024


def _sung(path: pathlib.Path, out: pathlib.Path) -> dict[str, object]:
    import audition

    return dict(audition.audition(path, out=out, voicebank=TETO))


def test_teto_sounds_render(tmp_path: pathlib.Path) -> None:
    """Each preset and stack: no diagnostic left, audible, finite, no overs, in the
    loudness window, and bit-identical to its golden hash."""
    from audition import read_wav_float

    hashes: dict[str, str] = {}
    problems: list[str] = []
    for sound in SOUNDS:
        result = _sung(sound, tmp_path)
        key = sound.relative_to(PACKS).as_posix()
        assert not result["diagnostics"], (key, result["diagnostics"])
        audio, _ = read_wav_float(pathlib.Path(str(result["wav"])))
        assert np.isfinite(audio).all(), key
        peak = float(np.abs(audio).max())
        assert peak > 10 ** (-30 / 20), f"{key} is silent through Teto (peak {peak:.2e})"
        assert peak <= 1.0, f"{key} peaks at {peak:.3f}"
        target = taxonomy.category(str(result["category"])).loudness_target
        lufs = float(result["lufs"])  # type: ignore[arg-type]
        if abs(lufs - target) > taxonomy.LOUDNESS_WINDOW:
            problems.append(f"{key}: {lufs:.1f} LUFS, target {target}")
        hashes[key] = str(result["hash"])
    lines = [f"{k} {v}" for k, v in sorted(hashes.items())]
    if os.environ.get("ADX_UPDATE_GOLDEN") == "1":
        GOLDEN.write_text(
            "# Vocal pack renders through Teto (test_pack_vocal_teto.py); local only.\n"
            + "\n".join(lines)
            + "\n",
            encoding="utf-8",
        )
    assert not problems, problems
    want = {
        ln.split()[0]: ln.split()[1]
        for ln in GOLDEN.read_text("utf-8").splitlines()
        if ln and not ln.startswith("#")
    }
    assert hashes == want


def _sing(preset: pathlib.Path, keys: list[int], tmp: pathlib.Path) -> np.ndarray:
    """One channel with `preset` and Teto, each key held a beat, a bar apart."""
    from adx import voicebank
    from adx.testing.wav import read_wav

    project, _ = Project.loads(
        "[PROJECT]\nADX_VERSION=2\n\n[TEMPO]\n0:0:0 120\n\n[CHANNEL Voice]\n"
        'INSTRUMENT=voice\nOUTPUT=insert.1\n\n[MIXER]\nINSERT 1 name="Master"\n'
    )
    channel = int(project.channels_info()[0]["id"])
    assert not voicebank.apply_preset(project, channel, str(preset), bank=TETO)
    length = 4 * PPQ * (len(keys) + 1)
    notes = np.zeros(len(keys), dtype=engine_bridge.empty_notes().dtype)
    for i, key in enumerate(keys):
        notes[i]["start"] = i * 4 * PPQ
        notes[i]["length"] = PPQ
        notes[i]["pitch"] = key
        notes[i]["velocity"] = 100
        notes[i]["release"] = 64
    project.apply(engine_bridge.commands.build("AddPatternNew", "N", length, ""))
    project.apply(
        engine_bridge.commands.edit_notes(
            "N", "Voice", np.zeros(0, dtype=np.uint32), engine_bridge.empty_notes(), notes, "N"
        )
    )
    project.apply(engine_bridge.commands.build("AddPlaylistTrackNew", "N"))
    track = int(project.playlist_info()["tracks"][0]["id"])
    pid = next(int(p["id"]) for p in project.patterns_info() if p["name"] == "N")
    project.apply(engine_bridge.commands.build("AddPatternItem", track, pid, 0, length))
    out = tmp / f"{preset.stem}.wav"
    engine_bridge.render_to_file(project, str(out), tail_seconds=1.0)
    audio, _ = read_wav(out)
    return np.asarray(audio.mean(axis=1), dtype=np.float64)


def _f0(x: np.ndarray, expected: float) -> float:
    """F0 from the autocorrelation peak within half an octave of `expected`."""
    x = x - x.mean()
    lo = int(RATE / (expected * 1.41))
    hi = int(RATE / (expected / 1.41))
    corr = np.array([float(np.dot(x[:-lag], x[lag:])) for lag in range(lo, hi)])
    i = int(np.argmax(corr))
    if 0 < i < len(corr) - 1:
        a, b, c = corr[i - 1], corr[i], corr[i + 1]
        shift = 0.5 * (a - c) / (a - 2 * b + c)
    else:
        shift = 0.0
    return float(RATE / (lo + i + shift))


@pytest.mark.parametrize(("stem", "limit"), [("robotic", 15.0), ("natural", 35.0)])
def test_teto_voice_in_tune(stem: str, limit: float, tmp_path: pathlib.Path) -> None:
    """Robotic (no vibrato) and Natural (25-cent vibrato) sing C4, G4 and C5 in tune: the
    median of 40 ms windows across each note's held middle, within `limit` cents."""
    keys = [60, 67, 72]
    x = _sing(VOCAL / "voices" / f"{stem}.adxpreset", keys, tmp_path)
    beat = RATE // 2
    window = int(0.04 * RATE)
    envelope = np.sqrt(np.convolve(x**2, np.ones(window) / window, mode="same"))
    for i, key in enumerate(keys):
        want = 440.0 * 2 ** ((key - 69) / 12)
        # Each note's onset, not its tick: a Voice channel carries the preroll's latency
        # (P4-6), which a project of Voice alone does not compensate away.
        start = i * 4 * beat
        bar = envelope[start : start + 4 * beat]
        onset = start + int(np.argmax(bar > 0.1 * bar.max()))
        f0s = [
            _f0(x[at : at + window], want)
            for at in range(onset + beat // 5, onset + beat - beat // 5 - window, window // 2)
        ]
        off = 1200 * np.log2(float(np.median(f0s)) / want)
        assert abs(off) <= limit, (stem, key, round(float(off), 1))


def test_voice_stack_cache_budget_teto(tmp_path: pathlib.Path) -> None:
    """Choir of One sings a 16-bar phrase (a note a beat, 64 notes on each of its four
    layers) through Teto; what it adds to the Voice cache stays within the budget."""
    from adx.testing.wav import read_wav

    project, _ = Project.loads(
        '[PROJECT]\nADX_VERSION=2\n\n[TEMPO]\n0:0:0 120\n\n[MIXER]\nINSERT 1 name="Master"\n'
    )
    result = project.insert_rack(str(VOCAL / "stacks" / "choir-of-one.adxrack"), [str(PACKS)])
    channels = [int(c) for c in result["channels"]]
    assert len(channels) == 4
    for channel in channels:
        project.apply(engine_bridge.commands.build("SetVoicebank", channel, TETO))
    bars = 16
    length = bars * 4 * PPQ
    melody = [60, 62, 64, 67, 69, 67, 64, 62]
    notes = np.zeros(bars * 4, dtype=engine_bridge.empty_notes().dtype)
    for i in range(bars * 4):
        notes[i]["start"] = i * PPQ
        notes[i]["length"] = PPQ - 120
        # 32 distinct notes: the phrase repeats once, so its second half is cache hits
        notes[i]["pitch"] = melody[i % 8] + 12 * ((i // 8) % 4 == 3)
        notes[i]["velocity"] = 96 + (i // 8) % 4
        notes[i]["release"] = 64
    project.apply(engine_bridge.commands.build("AddPatternNew", "Phrase", length, ""))
    for name in project.channels():
        project.apply(
            engine_bridge.commands.edit_notes(
                "Phrase",
                name,
                np.zeros(0, dtype=np.uint32),
                engine_bridge.empty_notes(),
                notes,
                "Phrase",
            )
        )
    project.apply(engine_bridge.commands.build("AddPlaylistTrackNew", "Phrase"))
    track = int(project.playlist_info()["tracks"][0]["id"])
    pid = next(int(p["id"]) for p in project.patterns_info() if p["name"] == "Phrase")
    project.apply(engine_bridge.commands.build("AddPatternItem", track, pid, 0, length))

    before = engine_bridge.voice_cache_stats()
    out = tmp_path / "choir.wav"
    engine_bridge.render_to_file(project, str(out), tail_seconds=2.0)
    after = engine_bridge.voice_cache_stats()
    audio, _ = read_wav(out)
    assert float(np.abs(audio).max()) > 10 ** (-30 / 20), "the choir is silent"

    added = after["bytes"] - before["bytes"]
    renders = after["renders"] - before["renders"]
    seconds = bars * 4 * 0.5
    dry = 4 * seconds * RATE * 4  # four layers of the phrase, mono float
    assert renders <= 4 * 64
    assert added <= CACHE_BUDGET_FACTOR * dry, (added, dry)
    assert added <= CACHE_BUDGET_BYTES, added
