"""Phase 20.5 4.6: adx.fm1 against a script-owned project (no device).
DoD: fm1_script_voice, fm1_script_presets, fm1_script_morph_randomize, fm1_script_fx."""

from __future__ import annotations

from pathlib import Path

import pytest

from adx import engine_bridge
from adx.hardware import dx7
from adx.scripting import api as adx
from adx.scripting import fm1 as fm1_mod
from adx.scripting.api import ScriptError

FIXTURES = Path(__file__).parents[1] / "fixtures" / "dx7"


@pytest.fixture
def fm1(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> fm1_mod.Fm1:
    monkeypatch.setenv("ADX_FM1_PRESETS", str(tmp_path / "lib"))
    fm1_mod.attach_manager(None)
    adx.new()
    return fm1_mod.Fm1()


def test_fm1_script_attribute() -> None:
    assert isinstance(adx.fm1, fm1_mod.Fm1)
    assert adx.fm1 is adx.fm1


def test_fm1_script_voice(fm1: fm1_mod.Fm1) -> None:
    fm1.voice.algorithm = 5
    assert fm1.voice.algorithm == 5
    fm1.voice.algorithm = 99  # clamped to the DX7's 1-32
    assert fm1.voice.algorithm == 32
    fm1.voice.op[3].ratio = 2.0
    assert fm1.voice.op[3].coarse == 2
    assert fm1.voice.op[3].fine == 0
    fm1.voice.op[3].ratio = 1.41
    assert abs(fm1.voice.op[3].ratio - 1.41) < 0.006
    fm1.voice.op[3].env.rate[1] = 80
    assert fm1.voice.op[3].env.rate[1] == 80
    fm1.voice.op[3].env.level = [99, 80, 60, 0]
    assert list(fm1.voice.op[3].env.level) == [99, 80, 60, 0]
    fm1.voice.op[2].on = False
    assert not fm1.voice.op[2].on
    assert fm1.voice.op[1].on
    fm1.voice.lfo.speed = 40
    assert fm1.voice.lfo.speed == 40
    fm1.voice.pitch_env.level[2] = 60
    fm1.voice.name = "SCRIPTED"
    assert fm1.voice.name == "SCRIPTED"
    fm1.mono = True
    assert fm1.mono
    # The bytes the device gets carry all of it.
    voice = fm1.voice.bytes()
    assert voice[dx7.ALGORITHM] == 31
    assert voice[dx7.op_byte(3, "eg.r1")] == 80
    assert dx7.name_of(voice).strip() == "SCRIPTED"
    assert not voice[dx7.OP_ENABLE] & (1 << 4)
    with pytest.raises(ScriptError):
        fm1.voice.op[7]
    with pytest.raises(ScriptError):
        fm1.voice.op[1].env.rate[5] = 1
    with pytest.raises(ScriptError):
        fm1.glide = 50  # stock firmware has no glide


def test_fm1_script_undo(fm1: fm1_mod.Fm1) -> None:
    project = adx.project()
    fm1.voice.op[1].env.level = [10, 20, 30, 0]  # one step for four values
    fm1.voice.op[1].env.level = [11, 21, 31, 0]
    project.undo()
    assert list(fm1.voice.op[1].env.level) == [10, 20, 30, 0]


def test_fm1_script_presets(fm1: fm1_mod.Fm1, tmp_path: Path) -> None:
    fm1.load(str(FIXTURES / "random.syx") + "#3")
    third = engine_bridge.dx7_read((FIXTURES / "random.syx").read_bytes())["voices"][2]
    assert fm1.voice.bytes()[:145] == third[:145]
    fm1.fx[3] = 99
    fm1.save("Mine")
    assert "Mine" in fm1.presets()
    fm1.voice.algorithm = 1
    fm1.fx[3] = 0
    fm1.load("Mine")
    assert fm1.voice.bytes()[:145] == third[:145]
    assert fm1.fx[3] == 99
    out = fm1.export_syx(str(tmp_path / "one.syx"))
    assert engine_bridge.dx7_read(out.read_bytes())["voices"][0][:145] == third[:145]
    with pytest.raises(ScriptError):
        fm1.load("nope")


def test_fm1_script_morph_randomize(fm1: fm1_mod.Fm1) -> None:
    fm1.voice.op[1].level = 0
    fm1.voice.algorithm = 1
    fm1.save("A")
    fm1.voice.op[1].level = 98
    fm1.voice.algorithm = 9
    fm1.save("B")
    fm1.morph("A", "B", 0.5)
    assert fm1.voice.op[1].level == 49
    assert fm1.voice.algorithm == 9  # discrete: B's from 0.5 on
    fm1.morph("A", "B", 0.0)
    assert fm1.voice.op[1].level == 0
    assert fm1.voice.algorithm == 1
    before = fm1.voice.params()
    fm1.randomize(0.5, lock=["algorithm", "op1"], seed=7)
    after = fm1.voice.params()
    assert after["algorithm"] == before["algorithm"]
    assert all(after[k] == before[k] for k in before if k.startswith("op1."))
    assert any(after[k] != before[k] for k in before if k.startswith("op2."))
    with pytest.raises(ScriptError):
        fm1.randomize(0.1, lock=["nope"])


def test_fm1_script_fx(fm1: fm1_mod.Fm1) -> None:
    assert len(fm1.fx) == 24
    labels = fm1.fx.labels()
    assert len(labels) == 24
    assert labels[0] == "FX 0"
    fm1.fx[10] = 200
    assert fm1.fx[10] == 127
    fm1.fx.reverb_mix = 30
    assert fm1.fx.values()["REVERB_MIX"] == 30
    with pytest.raises(ScriptError):
        fm1.fx[24] = 1
    assert not fm1.push()  # no device: nothing sent, no error


def test_ratio_to_coarse_fine() -> None:
    assert fm1_mod.ratio_to_coarse_fine(0.5) == (0, 0)
    assert fm1_mod.ratio_to_coarse_fine(1.0) == (1, 0)
    assert fm1_mod.ratio_to_coarse_fine(3.5) in ((3, 17), (2, 75), (1, 99))
    with pytest.raises(ScriptError):
        fm1_mod.ratio_to_coarse_fine(100.0)
