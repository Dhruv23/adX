"""The FM-1 instrument editor (phase_20.5.md 4.2): everything the FM-1's voice holds,
on one screen, for any dx7 channel.

The device's own controls map onto it: OP1-6 are the operator strips; the Algorithm
dial is the picker (click an operator in the diagram to choose it); ENV and PIT are the
envelope you drag; LFO, MONO/POLY and GLO(glide) are on the bottom row; FX is the
Effects tab; Presets/SAVE are the Presets tab. Edits are ordinary parameter changes,
so undo, automation and MIDI learn all work; with "Send to FM-1" on, the device plays
each edit (as whole voices on stock firmware, live.VoiceSender).
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QPointF, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from adx.hardware import dx7
from adx.panels.instrument.dx7.editor import LIVE_EDIT_HOOK, Dx7AlgorithmView
from adx.panels.instrument.fm1.envelope import EnvelopeEditor
from adx.panels.instrument.generic_editor import channel_target, generic_for
from adx.panels.params import ParamTarget, make_control
from adx.scripting import fm1 as fm1_script
from adx.session import Session

#: Per operator strip, in order: (parameter suffix, label).
STRIP = (
    ("level", "Level"), ("coarse", "Coarse"), ("fine", "Fine"), ("detune", "Detune"),
    ("mode", "Fixed"), ("kvs", "Velocity"), ("krs", "Rate scale"), ("ams", "Amp mod"),
)  # fmt: skip
LFO = (
    ("lfo.wave", "Wave"), ("lfo.speed", "Speed"), ("lfo.delay", "Delay"),
    ("lfo.pmd", "Pitch depth"), ("lfo.amd", "Amp depth"), ("lfo.pms", "Pitch sens"),
    ("lfo.sync", "Key sync"),
)  # fmt: skip
GLOBAL = (("feedback", "Feedback"), ("transpose", "Transpose"), ("osc.sync", "Osc sync"))
#: "Play on" -> (notes to the FM-1, adX's engine sounds).
PLAY_ON = {"adX": (False, True), "FM-1": (True, False), "Both": (True, True)}


def play_on_of(values: dict[str, float]) -> str:
    to_device = values.get("out.port", -1.0) >= 0
    local = values.get("out.local", 1.0) >= 0.5
    return "Both" if to_device and local else "FM-1" if to_device else "adX"


def descriptors() -> dict[str, dict[str, Any]]:
    return {str(d["name"]): d for d in dx7._descriptors()}


class Controls:
    """Named parameter controls bound to a target, refreshed in one read."""

    def __init__(self, target: ParamTarget) -> None:
        self.target = target
        self.controls: dict[str, QWidget] = {}
        self._descriptors = descriptors()

    def values(self) -> dict[str, float]:
        held = self.target.read_values()
        return {n: held.get(n, float(d["default"])) for n, d in self._descriptors.items()}

    def make(self, name: str, label: str) -> QWidget:
        d = dict(self._descriptors[name])
        control = make_control(d, self.values()[name], "dx7")
        control.setObjectName(f"fm1:{name}")
        control.setToolTip(f"{label} ({name})")
        changed = getattr(control, "value_changed", None)
        if changed is not None:
            changed.connect(lambda value, n=name: self.target.turn(n, float(value)))
        self.controls[name] = control
        return control

    def refresh(self) -> None:
        values = self.values()
        for name, control in self.controls.items():
            setter = getattr(control, "set_value", None)
            if setter is not None and getattr(control, "value", None) != values[name]:
                setter(values[name])


class AlgorithmPicker(Dx7AlgorithmView):
    """The algorithm diagram; clicking an operator chooses it."""

    op_clicked = Signal(int)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt's name
        self.click(event.position())

    def click(self, pos: QPointF) -> int | None:
        for op, box in self.layout_boxes().items():
            if box.adjusted(-4, -4, 4, 4).contains(pos):
                self.op_clicked.emit(op + 1)
                return op + 1
        return None


class Fm1Overview(QWidget):
    def __init__(self, session: Session, channel: int) -> None:
        super().__init__()
        self.session = session
        self.channel = channel
        self.target = channel_target(session, channel)
        self.controls = Controls(self.target)
        self.op = 1
        layout = QVBoxLayout(self)

        # --- top: name, device ---------------------------------------------------------
        top = QHBoxLayout()
        top.addWidget(QLabel("Name"))
        self.name = QLineEdit()
        self.name.setObjectName("fm1.name")
        self.name.setMaxLength(10)
        self.name.editingFinished.connect(self.commit_name)
        top.addWidget(self.name)
        self.live = QCheckBox("Send to FM-1")
        self.live.setObjectName("fm1.live")
        self.live.setToolTip("Every edit plays on the connected FM-1 as you make it")
        self.live.toggled.connect(self._live)
        top.addWidget(self.live)
        push = QPushButton("Push")
        push.setObjectName("fm1.push")
        push.setToolTip("Send the whole voice to the FM-1 now")
        push.clicked.connect(self.push)
        top.addWidget(push)
        convert = QPushButton("Convert to FM")
        convert.setObjectName("fm1.convert")
        convert.setToolTip("A new FM channel from this voice, approximately, with a report")
        convert.clicked.connect(self.convert)
        top.addWidget(convert)
        top.addWidget(QLabel("Play on"))
        self.play_on = QComboBox()
        self.play_on.setObjectName("fm1.play_on")
        self.play_on.addItems(list(PLAY_ON))
        self.play_on.setToolTip(
            "Where the track's notes sound: adX's dx7 engine, the FM-1, or both"
        )
        self.play_on.currentTextChanged.connect(self.set_play_on)
        top.addWidget(self.play_on)
        self.mono = QCheckBox("Mono")
        self.mono.setObjectName("fm1.mono")
        self.mono.toggled.connect(lambda on: self.target.turn("mono", 1.0 if on else 0.0))
        top.addWidget(self.mono)
        top.addStretch(1)
        layout.addLayout(top)
        self.note = QLabel("")
        self.note.setObjectName("fm1.note")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)

        # --- middle: algorithm + envelope ----------------------------------------------
        middle = QHBoxLayout()
        algo_box = QVBoxLayout()
        self.algorithm = AlgorithmPicker(self.target)
        self.algorithm.setObjectName("fm1.algorithm")
        self.algorithm.op_clicked.connect(self.choose_op)
        algo_box.addWidget(self.algorithm)
        row = QHBoxLayout()
        row.addWidget(QLabel("Algorithm"))
        self.algo_spin = QSpinBox()
        self.algo_spin.setObjectName("fm1.algorithm_number")
        self.algo_spin.setRange(1, 32)
        self.algo_spin.valueChanged.connect(self._algorithm_chosen)
        row.addWidget(self.algo_spin)
        for name, label in GLOBAL:
            row.addWidget(self.controls.make(name, label))
        algo_box.addLayout(row)
        middle.addLayout(algo_box, 2)
        env_box = QVBoxLayout()
        pick = QHBoxLayout()
        self.env_choice = QComboBox()
        self.env_choice.setObjectName("fm1.envelope")
        self.env_choice.addItems([f"OP{i} EG" for i in range(1, 7)] + ["Pitch EG"])
        self.env_choice.currentIndexChanged.connect(self._env_chosen)
        pick.addWidget(self.env_choice)
        pick.addStretch(1)
        env_box.addLayout(pick)
        self.envelope = EnvelopeEditor(self.controls.values, "op1.eg.", "OP1 EG")
        self.envelope.setObjectName("fm1.envelope_editor")
        self.envelope.changed.connect(self.target.turn)
        env_box.addWidget(self.envelope, 1)
        middle.addLayout(env_box, 3)
        layout.addLayout(middle, 1)

        # --- operators -----------------------------------------------------------------
        ops = QGroupBox("Operators")
        grid = QGridLayout(ops)
        self.on_boxes: list[QCheckBox] = []
        for op in range(1, 7):
            on = QCheckBox(f"OP{op}")
            on.setObjectName(f"fm1.op{op}.on")
            on.toggled.connect(lambda checked, n=op: self.set_op_on(n, checked))
            grid.addWidget(on, 0, op - 1)
            self.on_boxes.append(on)
            for row_index, (suffix, label) in enumerate(STRIP, start=1):
                grid.addWidget(
                    self.controls.make(f"op{op}.{suffix}", f"OP{op} {label}"), row_index, op - 1
                )
        layout.addWidget(ops)

        # --- LFO and glide -------------------------------------------------------------
        lfo = QGroupBox("LFO")
        lfo_row = QHBoxLayout(lfo)
        for name, label in LFO:
            lfo_row.addWidget(self.controls.make(name, label))
        lfo_row.addSpacing(16)
        self.glide = self.controls.make("porta.time", "Glide time")
        lfo_row.addWidget(QLabel("Glide"))
        lfo_row.addWidget(self.glide)
        layout.addWidget(lfo)
        self.refresh()

    # --- state -------------------------------------------------------------------------

    def values(self) -> dict[str, float]:
        return self.controls.values()

    def voice(self) -> list[int]:
        return dx7.channel_voice(self.session, self.channel)

    def refresh(self) -> None:
        values = self.values()
        if not self.name.hasFocus():
            self.name.setText(dx7.name_of(self.voice()).rstrip())
        self.algo_spin.blockSignals(True)
        self.algo_spin.setValue(int(values["algorithm"]))
        self.algo_spin.blockSignals(False)
        self.play_on.blockSignals(True)
        self.play_on.setCurrentText(play_on_of(values))
        self.play_on.blockSignals(False)
        self.mono.blockSignals(True)
        self.mono.setChecked(bool(values["mono"]))
        self.mono.blockSignals(False)
        mask = int(values["ops.on"])
        for op, box in enumerate(self.on_boxes, start=1):
            box.blockSignals(True)
            box.setChecked(bool(mask & (1 << (6 - op))))
            box.blockSignals(False)
        self.controls.refresh()
        self.algorithm.refresh()
        self.envelope.refresh()
        self._show_caps()

    def _show_caps(self) -> None:
        caps = fm1_script.Fm1().caps
        self.glide.setEnabled(caps.glide)
        self.glide.setToolTip(
            "Glide time" if caps.glide else "Glide: the FM-1's firmware ignores it (needs firmware)"
        )
        manager = fm1_script._manager
        if manager is None or manager.device is None:
            self.note.setText("FM-1 not connected: edits play on adX's dx7 engine.")
        elif not caps.param_change:
            self.note.setText(
                "Stock firmware: each edit resends the whole voice, so held notes retrigger."
            )
        else:
            self.note.setText("")

    # --- actions -------------------------------------------------------------------------

    def set_play_on(self, choice: str) -> None:
        """Where the notes sound. To the FM-1 means its MIDI output slot as it is now
        (the manager re-points it when the device reconnects): one undo step."""
        to_device, local = PLAY_ON[choice]
        manager = fm1_script._manager
        slot = manager.port_slot() if manager is not None and to_device else -1
        if to_device and slot < 0:
            self.note.setText("FM-1 not connected: the notes stay on adX's engine.")
            self.play_on.blockSignals(True)
            self.play_on.setCurrentText(play_on_of(self.values()))
            self.play_on.blockSignals(False)
            return
        with self.session.group(f"Play on {choice}"):
            self.target.turn("out.port", float(slot if to_device else -1))
            self.target.turn("out.local", 1.0 if local else 0.0)
            if to_device and manager is not None and manager.device is not None:
                channel = manager.device.parts[0].channel if manager.device.parts else 1
                self.target.turn("out.channel", float(channel))

    def choose_op(self, op: int) -> None:
        self.op = op
        self.env_choice.setCurrentIndex(op - 1)

    def _env_chosen(self, index: int) -> None:
        if index < 6:
            self.op = index + 1
            self.envelope.set_prefix(f"op{index + 1}.eg.", f"OP{index + 1} EG")
        else:
            self.envelope.set_prefix("peg.", "Pitch EG")

    def _algorithm_chosen(self, number: int) -> None:
        self.target.turn("algorithm", float(number))
        self.algorithm.refresh()

    def set_op_on(self, op: int, on: bool) -> None:
        mask = int(self.values()["ops.on"])
        bit = 1 << (6 - op)
        self.target.turn("ops.on", float((mask | bit) if on else (mask & ~bit)))

    def commit_name(self) -> None:
        named = dx7.with_name(self.voice(), self.name.text()[:10])
        with self.session.group("Rename voice"):
            for i in range(dx7.NAME_BYTES):
                self.target.turn(f"name.{i + 1}", float(named[dx7.NAME_OFFSET + i]))

    def _live(self, on: bool) -> None:
        for hook in LIVE_EDIT_HOOK:
            hook(self.channel, on)
        self._show_caps()

    def convert(self) -> list[str]:
        """The old dx7 editor's Convert to FM: a new fm channel and what was lost."""
        name, report = dx7.convert_channel_to_fm(self.session, self.channel)
        self.note.setText(f"{name}: " + ("; ".join(report) or "nothing was lost"))
        return report

    def push(self) -> bool:
        manager = fm1_script._manager
        if manager is None or manager.device is None:
            self.note.setText("FM-1 not connected: nothing sent.")
            return False
        if manager.live_channel != self.channel:
            manager.set_live_edit(self.channel)
        return manager.push_voice()


class Fm1Editor(QTabWidget):
    """Overview, Effects, Presets, Builder and every parameter."""

    def __init__(self, session: Session, channel: int) -> None:
        super().__init__()
        from adx.panels.instrument.fm1.builder_tab import BuilderTab
        from adx.panels.instrument.fm1.fx import EffectsPage
        from adx.panels.instrument.fm1.presets import PresetsPage

        self.overview = Fm1Overview(session, channel)
        self.effects = EffectsPage()
        self.presets = PresetsPage(session, channel, self.overview.target)
        self.builder = BuilderTab(session, channel)
        self.generic = generic_for(session, channel, "dx7")
        self.addTab(self.overview, "Overview")
        self.addTab(self.effects, "Effects")
        self.addTab(self.presets, "Presets")
        self.addTab(self.builder, "Builder")
        self.addTab(self.generic, "All parameters")

    def refresh(self) -> None:
        self.overview.refresh()
        self.effects.refresh()
        self.presets.refresh()
        self.builder.refresh()
        self.generic.refresh()


def fm1_editor(session: Session, channel: int) -> Fm1Editor:
    return Fm1Editor(session, channel)
