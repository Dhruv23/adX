"""Phase 20.5 4.2: the FM-1 instrument editor, offscreen, on a dx7 channel.
DoD: fm1_editor_controls, fm1_editor_envelope_drag, fm1_editor_presets,
fm1_editor_morph_randomize, fm1_editor_builder, fm1_editor_effects."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QPointF

from adx.hardware import dx7
from adx.mainwindow import MainWindow
from adx.panels.instrument.editors import editor_for
from adx.panels.instrument.fm1.builder_tab import BuilderTab, starter
from adx.panels.instrument.fm1.editor import Fm1Editor

FIXTURES = Path(__file__).parents[1] / "fixtures" / "dx7"


@pytest.fixture
def editor(studio: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Fm1Editor:
    monkeypatch.setenv("ADX_FM1_PRESETS", str(tmp_path / "lib"))
    voice = dx7.read_file(FIXTURES / "random.syx")["voices"][4]
    name = dx7.open_as_channel(studio.session, voice)
    cid = next(int(c["id"]) for c in studio.session.require().channels_info() if c["name"] == name)
    made = editor_for(studio.session, cid, "dx7")
    assert isinstance(made, Fm1Editor)
    return made


def values(editor: Fm1Editor) -> dict[str, float]:
    return editor.overview.values()


def test_fm1_editor_controls(editor: Fm1Editor) -> None:
    ov = editor.overview
    for op in range(1, 7):
        for suffix in ("level", "coarse", "fine", "detune", "mode", "kvs"):
            assert f"op{op}.{suffix}" in ov.controls.controls
    for name in ("lfo.speed", "lfo.wave", "feedback", "transpose", "porta.time"):
        assert name in ov.controls.controls
    # A control turns its parameter, and a refresh shows a change made elsewhere.
    ov.controls.controls["op2.level"].value_changed.emit(12.0)  # type: ignore[attr-defined]
    assert values(editor)["op2.level"] == 12.0
    ov.target.turn("op2.level", 40.0)
    editor.refresh()
    assert ov.controls.controls["op2.level"].value == 40.0  # type: ignore[attr-defined]
    # Algorithm spin and the diagram.
    ov.algo_spin.setValue(17)
    assert values(editor)["algorithm"] == 17.0
    ov.algorithm.resize(300, 200)
    box = ov.algorithm.layout_boxes()[2]
    assert ov.algorithm.click(box.center()) == 3
    assert ov.env_choice.currentIndex() == 2
    # Operator on/off and mono.
    ov.on_boxes[1].setChecked(False)
    assert not int(values(editor)["ops.on"]) & (1 << 4)
    ov.mono.setChecked(True)
    assert values(editor)["mono"] == 1.0
    # Stock firmware: glide is shown disabled.
    assert not ov.glide.isEnabled()
    # The name.
    ov.name.setText("NEW NAME")
    ov.commit_name()
    assert dx7.name_of(ov.voice()) == "NEW NAME  "
    # Play on: without a device the notes stay on adX's engine.
    ov.play_on.setCurrentText("FM-1")
    assert ov.play_on.currentText() == "adX"
    assert values(editor)["out.port"] == -1.0
    assert "not connected" in ov.note.text()
    ov.convert()
    kinds = [c["instrument"] for c in ov.session.require().channels_info()]
    assert "fm" in kinds


def test_fm1_editor_envelope_drag(editor: Fm1Editor) -> None:
    env = editor.overview.envelope
    env.resize(400, 160)
    env.refresh()
    before = values(editor)
    handle = env.handles()[1]
    env._drag, env._origin, env._start = 1, handle, (env.rates[1], env.levels[1])
    env.drag_to(1, handle + QPointF(-20.0, -30.0))
    after = values(editor)
    assert after["op1.eg.l2"] > before["op1.eg.l2"] or before["op1.eg.l2"] == 99
    assert after["op1.eg.r2"] >= before["op1.eg.r2"]
    editor.overview.env_choice.setCurrentIndex(6)
    assert env.prefix == "peg."


def test_fm1_editor_presets(editor: Fm1Editor, tmp_path: Path) -> None:
    page = editor.presets
    page.save("Mine")
    assert "Mine" in page.names()
    assert page.list.count() == 1
    original = dx7.channel_voice(page.session, page.channel)
    page.target.turn("algorithm", 1.0 if original[dx7.ALGORITHM] != 0 else 2.0)
    page.load("Mine")
    assert dx7.channel_voice(page.session, page.channel)[:155] == original[:155]
    page.import_syx(str(FIXTURES / "random.syx"), 9)
    tenth = dx7.read_file(FIXTURES / "random.syx")["voices"][9]
    assert dx7.channel_voice(page.session, page.channel)[:145] == tenth[:145]


def test_fm1_editor_morph_randomize(editor: Fm1Editor, studio: MainWindow) -> None:
    page = editor.presets
    page.target.turn("op1.level", 0.0)
    page.save("A")
    page.target.turn("op1.level", 98.0)
    page.save("B")
    history = len(studio.session.require().history())
    page.morph("A", "B", 0.5)
    assert values(editor)["op1.level"] == 49.0
    assert len(studio.session.require().history()) == history + 1  # one undo step
    page.locks["op2"].setChecked(True)
    before = values(editor)
    changed = page.randomize(0.4, seed=3)
    after = values(editor)
    assert changed > 0
    assert after["algorithm"] == before["algorithm"]  # locked by default
    assert all(after[k] == before[k] for k in before if k.startswith("op2."))
    studio.session.require().undo()
    assert values(editor) == before


def test_fm1_editor_builder(editor: Fm1Editor) -> None:
    tab: BuilderTab = editor.builder
    assert set(tab.graph.oscs) == set(starter().oscs)
    result = tab.play_device()
    assert result is not None
    assert tab.report.count() == len(result.rows)
    assert values(editor)["algorithm"] == float(result.algorithm)
    # Draw: a new square modulating A.
    added = tab.add_osc()
    tab.canvas.link(added, "A")
    assert any((m.src, m.dst) == (added, "A") for m in tab.graph.mods)
    tab.canvas.link(added, "OUT")
    assert added in tab.graph.outs
    tab.canvas.select("mod", f"{added}->A")
    tab.depth_spin.setValue(77.0)
    assert next(m for m in tab.graph.mods if (m.src, m.dst) == (added, "A")).depth == 77.0
    name = tab.play_free()
    assert name is not None
    assert name.endswith("(free)")
    channels = {c["name"]: c for c in tab.session.require().channels_info()}
    assert channels[name]["instrument"] == "fmx"
    tab.canvas.select("osc", added)
    tab.remove_selected()
    assert added not in tab.graph.oscs


def test_fm1_editor_effects(editor: Fm1Editor) -> None:
    fx = editor.effects
    assert len(fx.knobs) == 24
    fx.knobs[5].value_changed.emit(90.0)
    from adx.scripting import api

    assert api.fm1.fx[5] == 90
    assert fx.send_all() == 0  # no device
    assert "not connected" in fx.status.text()
