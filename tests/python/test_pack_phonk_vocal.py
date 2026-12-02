"""The phonk and vocal packs' own tests (phase_19.md 7): the cowbell melody is in tune
across two octaves, the growl 808 keeps its sub clean, a Voice preset without a bank
says so once and stays silent, a four-layer stack fits the Voice cache, and stakillaz is
untouched."""

from __future__ import annotations

import pathlib
import re
import sys

import numpy as np
import pytest

from adx import engine_bridge
from adx.engine_bridge import Project

REPO = pathlib.Path(__file__).resolve().parents[2]
PACKS = REPO / "engine" / "preset" / "packs"
PHONK = PACKS / "phonk"
VOCAL = PACKS / "vocal"
sys.path.insert(0, str(REPO / "tools" / "packs"))
RATE = 48000
BLANK = '[PROJECT]\nADX_VERSION=2\n\n[TEMPO]\n0:0:0 120\n\n[MIXER]\nINSERT 1 name="Master"\n'


def render_notes(
    project: Project, keys: list[int], tmp: pathlib.Path, name: str, seconds: float = 1.5
) -> np.ndarray:
    from adx.testing.wav import read_wav

    length = 4 * 3840 * (len(keys) + 1)  # a bar (PPQ 3840) per note, and one to ring
    notes = np.zeros(len(keys), dtype=engine_bridge.empty_notes().dtype)
    for i, key in enumerate(keys):
        notes[i]["start"] = i * 4 * 3840
        notes[i]["length"] = 1920
        notes[i]["pitch"] = key
        notes[i]["velocity"] = 110
        notes[i]["release"] = 64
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
    out = tmp / f"{name}.wav"
    engine_bridge.render_to_file(project, str(out), tail_seconds=seconds)
    audio, _ = read_wav(out)
    return audio.mean(axis=1)


def rack_project(rack: pathlib.Path) -> Project:
    project, _ = Project.loads(BLANK)
    result = project.insert_rack(str(rack), [str(PACKS)])
    assert not result.get("diagnostics"), result.get("diagnostics")
    return project


@pytest.mark.skipif(not PHONK.is_dir(), reason="the phonk pack is not built")
def test_cowbell_melody_tuning(tmp_path: pathlib.Path) -> None:
    """Drift Cowbell's two 808 partials (540 and 800 Hz at C4) track the key within
    +-5 cents, C4..C6."""
    from pitch import cents, harmonic_peak

    keys = list(range(60, 85, 4))
    x = render_notes(
        rack_project(PHONK / "drums" / "drift-cowbell.adxrack"), keys, tmp_path, "cowbell", 1.0
    )
    beat = RATE // 2  # a beat at 120 BPM; the notes are a bar apart
    for i, key in enumerate(keys):
        start = i * 4 * beat
        seg = x[start + int(0.005 * RATE) : start + int(0.25 * RATE)]
        for partial in (540.0, 800.0):
            want = partial * 2 ** ((key - 60) / 12)
            if want > RATE * 0.4:
                continue
            got = harmonic_peak(seg, RATE, want, harmonics=1, span_cents=60)
            assert abs(cents(got, want)) <= 5, (key, partial, round(cents(got, want), 1))


@pytest.mark.skipif(not PHONK.is_dir(), reason="the phonk pack is not built")
def test_phonk_808_layers(tmp_path: pathlib.Path) -> None:
    """Below 100 Hz the growl 808 is at least 90 % its clean sub; 300 Hz-3 kHz carries
    the distortion."""
    rack = PHONK / "bass" / "phonk-808-growl.adxrack"
    full = render_notes(rack_project(rack), [31], tmp_path, "growl", 1.0)
    text = rack.read_text("utf-8")
    sub_only = tmp_path / "sub.adxrack"
    sub_only.write_text(
        re.sub(r"^\[LAYER mid\]\n(?:(?!^\[).*\n)*", "", text, flags=re.M), encoding="utf-8"
    )
    sub = render_notes(rack_project(sub_only), [31], tmp_path, "sub", 1.0)

    def energy(x: np.ndarray, lo: float, hi: float) -> float:
        spec = np.abs(np.fft.rfft(x[: RATE * 2])) ** 2
        f = np.fft.rfftfreq(len(x[: RATE * 2]), 1 / RATE)
        return float(spec[(f >= lo) & (f < hi)].sum())

    assert energy(full, 20, 100) >= 0.9 * energy(sub, 20, 100)
    assert energy(full, 300, 3000) >= 0.5 * energy(full, 100, 20000)


@pytest.mark.skipif(not VOCAL.is_dir(), reason="the vocal pack is not built")
def test_voice_preset_no_bank(tmp_path: pathlib.Path) -> None:
    """A Voice preset on a channel with no voicebank: one diagnostic (ADX3008), no
    crash, silence; the browser marks it as needing a bank; with the preference, the
    bank is set in the same step and the diagnostic goes."""
    from adx import voicebank
    from adx.panels.browser.model import preset_entries

    preset = VOCAL / "voices" / "natural.adxpreset"
    project, _ = Project.loads(
        BLANK.replace("[MIXER]", "[CHANNEL Voice]\nINSTRUMENT=voice\nOUTPUT=insert.1\n\n[MIXER]")
    )
    channel = int(project.channels_info()[0]["id"])
    depth = project.undo_depth()
    diagnostics = project.apply_preset(channel, str(preset))
    assert [d["code"] for d in diagnostics] == ["ADX3008"]
    assert project.undo_depth() == depth + 1
    x = render_notes(project, [60], tmp_path, "silent", 0.5)
    assert float(np.abs(x).max()) == 0.0
    labels = [
        e.label
        for pack in preset_entries(engine_bridge.scan_presets([str(VOCAL)]))
        for e in pack.children
    ]
    if not voicebank.default_voicebank():
        assert all(voicebank.NEEDS_A_BANK in label for label in labels if "(voice)" in label)
    bank = tmp_path / "bank"
    bank.mkdir()
    fresh, _ = Project.loads(
        BLANK.replace("[MIXER]", "[CHANNEL Voice]\nINSTRUMENT=voice\nOUTPUT=insert.1\n\n[MIXER]")
    )
    left = voicebank.apply_preset(
        fresh, int(fresh.channels_info()[0]["id"]), str(preset), bank=str(bank)
    )
    assert not left
    assert (
        fresh.channels_info()[0].get("voicebank", "") == str(bank) or "VOICEBANK" in fresh.dumps()
    )
    # No preset in the pack names a bank by path: the pack is redistributable.
    for f in VOCAL.rglob("*.adx*"):
        assert "VOICEBANK" not in f.read_text("utf-8"), f


@pytest.mark.skipif(not VOCAL.is_dir(), reason="the vocal pack is not built")
def test_voice_stack_cache_budget() -> None:
    """Stacks stay at four Voice layers at most (four render-cache entries). The 16-bar
    render against the cache's budget needs a bank: test_pack_vocal_teto.py."""
    for rack in (VOCAL / "stacks").glob("*.adxrack"):
        assert len(re.findall(r"^\[LAYER ", rack.read_text("utf-8"), re.M)) <= 4, rack.stem


def test_stakillaz_pack_unchanged() -> None:
    """The original stakillaz presets keep their golden hashes (the Phase 11 baseline)."""
    golden = REPO / "tests" / "golden"

    def stakillaz(path: pathlib.Path) -> dict[str, str]:
        rows = [
            ln.split()
            for ln in path.read_text("utf-8").splitlines()
            if ln.startswith("preset/stakillaz/")
        ]
        return {r[0]: r[1] for r in rows}

    baseline = stakillaz(golden / "baseline_phase11" / "instruments.txt")
    assert len(baseline) >= 4
    assert stakillaz(golden / "instruments.txt") == baseline
