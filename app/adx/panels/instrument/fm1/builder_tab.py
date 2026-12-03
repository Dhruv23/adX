"""The Builder tab (phase_20.5.md 4.3): draw a patch from oscillators and arrows, then
compile it to the FM-1 (device mode) or play it as drawn on fmx (free mode).

Device mode writes the compiled voice onto this channel (one undo step) and pushes it
to the FM-1 when connected; the report lists what is exact, what is approximated and
with what, and what was dropped, and the canvas is outlined to match. Free mode makes
(or updates) an fmx channel named "<this channel> (free)".
"""

from __future__ import annotations

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from adx import engine_bridge
from adx.fmbuild.canvas import STATUS_COLOURS, BuilderCanvas
from adx.fmbuild.compile_dx7 import Compiled, CompileError
from adx.fmbuild.free import fmx_params
from adx.fmbuild.graph import WAVES, Graph, GraphError
from adx.hardware import dx7
from adx.panels.instrument.generic_editor import channel_target
from adx.scripting import fm1 as fm1_script
from adx.session import Session

#: Each channel's graph, kept while the app runs (a preset also carries it).
GRAPHS: dict[int, Graph] = {}


def starter() -> Graph:
    """What a new builder shows: a sine carrier modulated by a saw."""
    g = Graph()
    g.osc("A", "sine", x=60.0, y=150.0).osc("B", "saw", ratio=2.0, x=60.0, y=40.0)
    return g.mod("B", "A", 40.0).out("A")


class BuilderTab(QWidget):
    def __init__(self, session: Session, channel: int) -> None:
        super().__init__()
        self.session = session
        self.channel = channel
        self.target = channel_target(session, channel)
        self.graph = GRAPHS.setdefault(channel, starter())
        self.last: Compiled | None = None
        layout = QHBoxLayout(self)

        left = QVBoxLayout()
        bar = QHBoxLayout()
        self.add_wave = QComboBox()
        self.add_wave.setObjectName("fm1.builder_wave")
        self.add_wave.addItems(list(WAVES))
        bar.addWidget(self.add_wave)
        add = QPushButton("Add oscillator")
        add.setObjectName("fm1.builder_add")
        add.clicked.connect(self.add_osc)
        bar.addWidget(add)
        remove = QPushButton("Remove")
        remove.setObjectName("fm1.builder_remove")
        remove.clicked.connect(self.remove_selected)
        bar.addWidget(remove)
        bar.addStretch(1)
        left.addLayout(bar)
        self.canvas = BuilderCanvas(self.graph)
        self.canvas.setObjectName("fm1.builder_canvas")
        self.canvas.selected.connect(self.show_selection)
        self.canvas.edited.connect(self.graph_edited)
        left.addWidget(self.canvas, 1)
        hint = QLabel(
            "Right-drag (or Shift-drag) from one box to another to modulate it; "
            "onto OUT to hear it."
        )
        hint.setWordWrap(True)
        left.addWidget(hint)
        layout.addLayout(left, 3)

        right = QVBoxLayout()
        self.form_title = QLabel("Nothing selected")
        self.form_title.setObjectName("fm1.builder_selection")
        right.addWidget(self.form_title)
        form = QFormLayout()
        self.wave = QComboBox()
        self.wave.setObjectName("fm1.builder_osc_wave")
        self.wave.addItems(list(WAVES))
        self.wave.currentTextChanged.connect(lambda w: self._set_osc("wave", w))
        form.addRow("Wave", self.wave)
        self.ratio = self._spin(
            "fm1.builder_ratio", 0.125, 64.0, 0.01, lambda v: self._set_osc("ratio", v)
        )
        form.addRow("Ratio", self.ratio)
        self.level = self._spin(
            "fm1.builder_level", 0.0, 1.0, 0.01, lambda v: self._set_osc("level", v)
        )
        form.addRow("Level", self.level)
        self.depth_spin = self._spin("fm1.builder_depth", 0.0, 100.0, 1.0, self._set_depth)
        form.addRow("Depth", self.depth_spin)
        right.addLayout(form)
        modes = QHBoxLayout()
        device = QPushButton("Compile to FM-1")
        device.setObjectName("fm1.builder_device")
        device.setToolTip("Device mode: the nearest DX7 voice, onto this channel and the FM-1")
        device.clicked.connect(self.play_device)
        modes.addWidget(device)
        free = QPushButton("Play free (fmx)")
        free.setObjectName("fm1.builder_free")
        free.setToolTip("Free mode: exactly as drawn, on adX's fmx engine")
        free.clicked.connect(self.play_free)
        modes.addWidget(free)
        right.addLayout(modes)
        self.report = QListWidget()
        self.report.setObjectName("fm1.builder_report")
        right.addWidget(self.report, 1)
        self.status = QLabel("")
        self.status.setObjectName("fm1.builder_status")
        self.status.setWordWrap(True)
        right.addWidget(self.status)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("new oscillator name (optional)")
        right.addWidget(self.name_edit)
        layout.addLayout(right, 2)
        self.show_selection("", "")

    @staticmethod
    def _spin(name: str, lo: float, hi: float, step: float, slot: object) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setObjectName(name)
        spin.setRange(lo, hi)
        spin.setSingleStep(step)
        spin.setDecimals(3 if step < 1 else 0)
        spin.valueChanged.connect(slot)
        return spin

    def refresh(self) -> None:
        self.canvas.update()

    # --- editing -----------------------------------------------------------------------

    def add_osc(self) -> str:
        name = self.name_edit.text().strip()
        if not name or name in self.graph.oscs:
            n = 1
            while f"{chr(64 + n) if n <= 26 else 'O' + str(n)}" in self.graph.oscs:
                n += 1
            name = chr(64 + n) if n <= 26 else f"O{n}"
        self.graph.osc(name, self.add_wave.currentText())
        self.name_edit.clear()
        self.canvas.select("osc", name)
        self.graph_edited()
        return name

    def remove_selected(self) -> None:
        kind, key = self.canvas.selection
        if kind == "osc":
            self.graph.remove(key)
        elif kind == "mod":
            src, dst = key.split("->")
            self.graph.unmod(src, dst)
        elif kind == "out":
            self.graph.outs.pop(key, None)
        self.canvas.select("", "")
        self.graph_edited()

    def graph_edited(self) -> None:
        self.canvas.status = {}
        self.canvas.update()

    def show_selection(self, kind: str, key: str) -> None:
        osc = self.graph.oscs.get(key) if kind == "osc" else None
        mod = None
        if kind == "mod":
            src, dst = key.split("->")
            mod = next((m for m in self.graph.mods if (m.src, m.dst) == (src, dst)), None)
        self.form_title.setText({"osc": f"Oscillator {key}", "mod": f"{key} (modulation)",
                                 "out": f"{key} -> OUT"}.get(kind, "Nothing selected"))  # fmt: skip
        for widget in (self.wave, self.ratio, self.level):
            widget.setEnabled(osc is not None)
        self.depth_spin.setEnabled(mod is not None)
        for widget in (self.wave, self.ratio, self.level, self.depth_spin):
            widget.blockSignals(True)
        if osc is not None:
            self.wave.setCurrentText(osc.wave)
            self.ratio.setValue(osc.ratio)
            self.level.setValue(osc.level)
        if mod is not None:
            self.depth_spin.setValue(mod.depth)
        for widget in (self.wave, self.ratio, self.level, self.depth_spin):
            widget.blockSignals(False)

    def _set_osc(self, field: str, value: object) -> None:
        kind, key = self.canvas.selection
        if kind != "osc" or key not in self.graph.oscs:
            return
        setattr(self.graph.oscs[key], field, value)
        self.graph_edited()

    def _set_depth(self, value: float) -> None:
        kind, key = self.canvas.selection
        if kind == "mod":
            src, dst = key.split("->")
            self.graph.mod(src, dst, value)
            self.graph_edited()

    # --- the two modes -----------------------------------------------------------------

    def play_device(self) -> Compiled | None:
        try:
            caps = fm1_script.Fm1().caps
            result = self.graph.compile(max_ops=caps.max_ops)
        except (GraphError, CompileError) as error:
            self.status.setText(str(error))
            return None
        params = engine_bridge.dx7_voice_to_params(result.voice)
        names = dx7.param_names()[:156]
        held = self.target.read_values()
        descriptors = {str(d["name"]): d for d in dx7._descriptors()}
        with self.session.group("Builder: compile to FM-1"):
            for name, value in zip(names, params, strict=False):
                if name.startswith("name."):
                    continue
                if held.get(name, float(descriptors[name]["default"])) != float(value):
                    self.target.turn(name, float(value))
        self.last = result
        self.show_report(result)
        manager = fm1_script._manager
        sent = False
        if manager is not None and manager.device is not None:
            if manager.live_channel != self.channel:
                manager.set_live_edit(self.channel)
            sent = manager.push_voice()
        self.status.setText(
            f"Algorithm {result.algorithm}; "
            + ("sent to the FM-1." if sent else "FM-1 not connected: playing on adX's dx7 engine.")
        )
        return result

    def show_report(self, result: Compiled) -> None:
        self.report.clear()
        status: dict[tuple[str, str], str] = {}
        for row in result.rows:
            item = QListWidgetItem(f"{row.status}: {row.key} - {row.detail}")
            item.setForeground(QColor(STATUS_COLOURS[row.status]))
            self.report.addItem(item)
            status[(row.kind, row.key)] = row.status
        self.canvas.status = status
        self.canvas.update()

    def play_free(self) -> str | None:
        try:
            params = fmx_params(self.graph)
        except GraphError as error:
            self.status.setText(str(error))
            return None
        project = self.session.require()
        base = next(
            (str(c["name"]) for c in project.channels_info() if int(c["id"]) == self.channel),
            "FM-1",
        )
        name = f"{base} (free)"
        with self.session.group("Builder: free mode"):
            info = next((c for c in project.channels_info() if c["name"] == name), None)
            if info is None:
                self.session.build_and_execute("AddChannelNew", name, "fmx", 0, "")
                info = next(c for c in project.channels_info() if c["name"] == name)
            cid = int(info["id"])
            for param, value in params.items():
                self.session.build_and_execute("SetChannelParam", cid, param, float(value))
        self.status.setText(f"Playing as drawn on the fmx channel {name!r}.")
        return name
