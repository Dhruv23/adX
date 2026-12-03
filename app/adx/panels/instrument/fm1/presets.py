"""The FM-1 preset library (phase_20.5.md 4.2): load, save, .syx in and out, morph
between two presets and randomize with locks. Each change to the voice is one undo
step. The library is <data>/presets/FM-1 (adx.scripting.fm1.library_dir).
"""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from adx import engine_bridge
from adx.hardware import dx7
from adx.panels.params import ParamTarget
from adx.scripting import api
from adx.scripting import fm1 as fm1_script
from adx.session import Session


class PresetsPage(QWidget):
    def __init__(self, session: Session, channel: int, target: ParamTarget) -> None:
        super().__init__()
        self.session = session
        self.channel = channel
        self.target = target
        layout = QHBoxLayout(self)

        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.setObjectName("fm1.preset_list")
        self.list.itemDoubleClicked.connect(lambda item: self.load(item.text()))
        left.addWidget(self.list, 1)
        buttons = QHBoxLayout()
        for label, name, slot in (
            ("Load", "fm1.preset_load", self._load_selected),
            ("Save…", "fm1.preset_save", self.save_dialog),
            ("Import .syx…", "fm1.import_syx", self.import_dialog),
            ("Export .syx…", "fm1.export_syx", self.export_dialog),
        ):
            button = QPushButton(label)
            button.setObjectName(name)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        left.addLayout(buttons)
        layout.addLayout(left, 1)

        right = QVBoxLayout()
        morph = QGroupBox("Morph")
        m = QVBoxLayout(morph)
        pair = QHBoxLayout()
        self.morph_a = QComboBox()
        self.morph_a.setObjectName("fm1.morph_a")
        self.morph_b = QComboBox()
        self.morph_b.setObjectName("fm1.morph_b")
        pair.addWidget(QLabel("A"))
        pair.addWidget(self.morph_a, 1)
        pair.addWidget(QLabel("B"))
        pair.addWidget(self.morph_b, 1)
        m.addLayout(pair)
        self.morph_amount = QSlider(Qt.Orientation.Horizontal)
        self.morph_amount.setObjectName("fm1.morph_amount")
        self.morph_amount.setRange(0, 100)
        self.morph_amount.setValue(50)
        m.addWidget(self.morph_amount)
        apply_morph = QPushButton("Morph")
        apply_morph.setObjectName("fm1.morph")
        apply_morph.clicked.connect(self._morph_clicked)
        m.addWidget(apply_morph)
        right.addWidget(morph)

        rnd = QGroupBox("Randomize")
        r = QVBoxLayout(rnd)
        self.rnd_amount = QSlider(Qt.Orientation.Horizontal)
        self.rnd_amount.setObjectName("fm1.random_amount")
        self.rnd_amount.setRange(1, 100)
        self.rnd_amount.setValue(20)
        r.addWidget(self.rnd_amount)
        locks = QHBoxLayout()
        self.locks: dict[str, QCheckBox] = {}
        for group in (
            "algorithm",
            "op1",
            "op2",
            "op3",
            "op4",
            "op5",
            "op6",
            "lfo",
            "pitch_env",
            "global",
        ):
            box = QCheckBox(group)
            box.setObjectName(f"fm1.lock_{group}")
            box.setChecked(group == "algorithm")
            self.locks[group] = box
            locks.addWidget(box)
        r.addLayout(locks)
        go = QPushButton("Randomize")
        go.setObjectName("fm1.randomize")
        go.clicked.connect(lambda: self.randomize(self.rnd_amount.value() / 100.0))
        r.addWidget(go)
        right.addWidget(rnd)
        self.status = QLabel("")
        self.status.setObjectName("fm1.preset_status")
        self.status.setWordWrap(True)
        right.addWidget(self.status)
        right.addStretch(1)
        layout.addLayout(right, 1)
        self.refresh()

    # --- the library -------------------------------------------------------------------

    def names(self) -> list[str]:
        return sorted(p.stem for p in fm1_script.library_dir().glob("*.adxpreset"))

    def refresh(self) -> None:
        names = self.names()
        if [self.list.item(i).text() for i in range(self.list.count())] != names:
            self.list.clear()
            self.list.addItems(names)
            for combo in (self.morph_a, self.morph_b):
                current = combo.currentText()
                combo.clear()
                combo.addItems(names)
                if current in names:
                    combo.setCurrentText(current)

    def path_of(self, name: str) -> Path:
        return fm1_script.library_dir() / f"{fm1_script._safe(name)}.adxpreset"

    def save(self, name: str) -> Path:
        path = self.path_of(name)
        self.session.require().save_channel_preset(self.channel, str(path), name, "FM-1")
        side = {"fx": api.fm1.fx.values()}
        path.with_suffix(".fm1.json").write_text(json.dumps(side, indent=1), encoding="utf-8")
        self.status.setText(f"Saved {name}.")
        self.refresh()
        return path

    def load(self, name: str) -> None:
        path = self.path_of(name)
        if not path.exists():
            self.status.setText(f"No preset {name}.")
            return
        self.session.require().apply_preset(self.channel, str(path))
        self.session.notify()
        side = path.with_suffix(".fm1.json")
        if side.exists():
            fx = json.loads(side.read_text(encoding="utf-8")).get("fx") or {}
            names = api.fm1._profile_fx_names()
            for key, value in fx.items():
                if key in names:
                    api.fm1._set_fx(key, int(value))
        self.status.setText(f"Loaded {name}.")

    def _load_selected(self) -> None:
        item = self.list.currentItem()
        if item is not None:
            self.load(item.text())

    def save_dialog(self) -> None:
        name, ok = QInputDialog.getText(self, "Save FM-1 preset", "Name")
        if ok and name.strip():
            self.save(name.strip())

    # --- .syx --------------------------------------------------------------------------

    def import_syx(self, path: str, index: int = 0) -> None:
        voices = dx7.read_file(path)["voices"]
        if not voices:
            self.status.setText("No DX7 voices in that file.")
            return
        voice = voices[min(index, len(voices) - 1)]
        params = engine_bridge.dx7_voice_to_params(voice)
        self.apply(
            dict(zip(dx7.param_names()[:156], params, strict=False)), f"Import {Path(path).name}"
        )
        self.status.setText(f"Imported {dx7.name_of(voice).strip()} ({len(voices)} in the file).")

    def import_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import DX7 voice", "", "SysEx (*.syx)")
        if path:
            self.import_syx(path)

    def export_dialog(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export DX7 voice", "", "SysEx (*.syx)")
        if path:
            dx7.write_voice(path, dx7.channel_voice(self.session, self.channel))

    # --- morph and randomize -------------------------------------------------------------

    def current(self) -> dict[str, float]:
        held = self.target.read_values()
        return {n: held.get(n, float(d["default"])) for n, d in fm1_script._descriptors().items()}

    def params_of(self, name: str) -> dict[str, float]:
        values = {n: float(d["default"]) for n, d in fm1_script._descriptors().items()}
        values.update(
            {
                k: v
                for k, v in fm1_script.read_preset_params(self.path_of(name)).items()
                if k in values
            }
        )
        return values

    def apply(self, values: dict[str, float], label: str) -> int:
        """Turn every parameter that differs, as one undo step; how many changed."""
        current = self.current()
        changed = {k: v for k, v in values.items() if k in current and current[k] != v}
        if changed:
            with self.session.group(label):
                for name, value in changed.items():
                    self.target.turn(name, float(value))
        return len(changed)

    def morph(self, a: str, b: str, amount: float) -> int:
        return self.apply(
            fm1_script.morph_params(self.params_of(a), self.params_of(b), amount),
            f"Morph {a} - {b}",
        )

    def _morph_clicked(self) -> None:
        a, b = self.morph_a.currentText(), self.morph_b.currentText()
        if a and b:
            self.morph(a, b, self.morph_amount.value() / 100.0)

    def randomize(self, amount: float, seed: int | None = None) -> int:
        lock = [g for g, box in self.locks.items() if box.isChecked()]
        return self.apply(
            fm1_script.randomize_params(self.current(), amount, lock, seed), "Randomize FM-1"
        )
