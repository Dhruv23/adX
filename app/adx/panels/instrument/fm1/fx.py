"""The FM-1's effects (phase_20.5.md 4.4): one knob per effect CC, in CC order.

A knob is labelled with the profile's confirmed name for its CC ([FX_NAMES]) and is
"FX n" until a naming session confirms what it does. The values are adX's (the device
never reports its effects): they go to the device when it is connected, and "Send all"
sends the whole set again (after the device was power-cycled, say).
"""

from __future__ import annotations

from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from adx.scripting import api
from adx.scripting import fm1 as fm1_script
from adx.widgets.knob import Knob

COLUMNS = 8


class EffectsPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.status = QLabel("")
        self.status.setObjectName("fm1.fx_status")
        bar.addWidget(self.status, 1)
        send = QPushButton("Send all")
        send.setObjectName("fm1.fx_send_all")
        send.clicked.connect(self.send_all)
        bar.addWidget(send)
        layout.addLayout(bar)
        self.grid = QGridLayout()
        layout.addLayout(self.grid)
        layout.addStretch(1)
        self.knobs: list[Knob] = []
        self._labels: list[str] = []
        self.refresh()

    @property
    def fx(self) -> fm1_script.Effects:
        return api.fm1.fx

    def _build(self, labels: list[str]) -> None:
        for knob in self.knobs:
            knob.setParent(None)
        self.knobs = []
        while self.grid.count():
            item = self.grid.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.setParent(None)
        for index, label in enumerate(labels):
            knob = Knob(0, 127, 0, 0, label=label, formatter=lambda v: str(int(v)))
            knob.setObjectName(f"fm1.fx{index}")
            knob.value_changed.connect(lambda value, i=index: self.set(i, int(value)))
            self.grid.addWidget(knob, index // COLUMNS, index % COLUMNS)
            self.knobs.append(knob)
        self._labels = labels

    def refresh(self) -> None:
        labels = self.fx.labels()
        if labels != self._labels:
            self._build(labels)
        for index, knob in enumerate(self.knobs):
            value = self.fx[index]
            if knob.value != value:
                knob.set_value(value)
        connected = fm1_script._manager is not None and fm1_script._manager.device is not None
        self.status.setText(
            "Sent to the FM-1 as you turn."
            if connected
            else "FM-1 not connected: values are kept and sent on connect."
        )

    def set(self, index: int, value: int) -> None:
        self.fx[index] = value

    def send_all(self) -> int:
        manager = fm1_script._manager
        if manager is None or manager.device is None:
            return 0
        return manager.device.send_snapshot()
