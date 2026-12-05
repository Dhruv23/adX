"""A listening-notes window for a sound set (the phase 12 and 13 human gates).

    python tools/packs/listen_gui.py [FOLDER]

FOLDER defaults to build/phase12-listening. The .wav files under it are shown as a tree:
category, then sound, then that sound's files. Files named "<Sound> - <what>" in one
folder are one sound - its audition phrase, one hit, and the references beside it - and
share one verdict and one notes box; clicking any of them plays it there. A file on its
own is a sound by itself.

Nothing plays until Play (or Space). Notes, verdicts and the overall verdict are written
to FOLDER/listening_notes.json on every keystroke (atomically, so a crash never leaves a
half-written file). Ctrl+T puts the playback time in the notes as [m:ss]; Ctrl+Up and
Ctrl+Down move between sounds.

Float32 WAVs are converted to 16-bit in a temp folder first; the originals are never
touched.
"""

from __future__ import annotations

import json
import os
import struct
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packs"))

from wavio import read_any  # noqa: E402

DEFAULT = REPO / "build" / "phase12-listening"
VERDICTS = ["", "good", "ok, minor issues", "needs work", "broken"]
#: The order a sound's files are listed in: what adX made, then the references.
FIRST = ("adX phrase", "adX one hit")


def playable_copy(path: Path, cache: Path, index: int) -> Path:
    """A 16-bit copy QtMultimedia always plays, normalised never: just clipped."""
    target = cache / f"{index:04d}.wav"
    if target.exists() and target.stat().st_mtime >= path.stat().st_mtime:
        return target
    audio, rate = read_any(path)
    pcm = (np.clip(audio, -1.0, 1.0) * 32767.0).astype("<i2")
    channels = pcm.shape[1]
    raw = pcm.tobytes()
    block = channels * 2
    header = b"RIFF" + struct.pack("<I", 36 + len(raw)) + b"WAVE"
    header += b"fmt " + struct.pack("<IHHIIHH", 16, 1, channels, rate, rate * block, block, 16)
    header += b"data" + struct.pack("<I", len(raw))
    target.write_bytes(header + raw)
    return target


def clock(ms: int) -> str:
    seconds = max(0, ms) // 1000
    return f"{seconds // 60}:{seconds % 60:02d}"


@dataclass
class Sound:
    """One sound: the key its notes are saved under, and its files with their labels."""

    key: str
    name: str
    category: str
    files: list[tuple[str, Path]] = field(default_factory=list)


def group(folder: Path) -> list[Sound]:
    """The .wav files under `folder` as sounds, in category then name order."""
    files = sorted(folder.rglob("*.wav"))
    by_prefix: dict[tuple[Path, str], list[Path]] = {}
    for path in files:
        if " - " in path.stem:
            by_prefix.setdefault((path.parent, path.stem.split(" - ", 1)[0]), []).append(path)
    sounds: dict[str, Sound] = {}
    for path in files:
        rel = path.relative_to(folder)
        prefix = path.stem.split(" - ", 1)[0] if " - " in path.stem else ""
        siblings = by_prefix.get((path.parent, prefix), []) if prefix else []
        if len(siblings) >= 2:
            # A sound's own folder (Category/Sound/files) or its files side by side.
            sound_dir = path.parent.relative_to(folder)
            in_own = sound_dir.name == prefix
            category = sound_dir.parent.as_posix() if in_own else sound_dir.as_posix()
            key = (sound_dir / prefix).as_posix() if not in_own else sound_dir.as_posix()
            label = path.stem.split(" - ", 1)[1]
            sound = sounds.setdefault(key, Sound(key, prefix, category or "."))
            sound.files.append((label, path))
        else:
            parent = rel.parent.as_posix()
            sounds[rel.as_posix()] = Sound(rel.as_posix(), path.stem, parent or ".", [("", path)])

    def order(item: tuple[str, Path]) -> tuple[int, str]:
        label = item[0]
        return (FIRST.index(label) if label in FIRST else len(FIRST), label)

    for sound in sounds.values():
        sound.files.sort(key=order)
    return sorted(sounds.values(), key=lambda s: (s.category, s.name.lower()))


class Listener(QMainWindow):
    def __init__(self, folder: Path) -> None:
        super().__init__()
        self.folder = folder
        self.store = folder / "listening_notes.json"
        self.cache = Path(tempfile.mkdtemp(prefix="adx_listen_"))
        self.sounds = group(folder)
        self.files = [path for s in self.sounds for _, path in s.files]
        self.state: dict[str, object] = {"overall": "", "overall_verdict": "", "sounds": {}}
        self.current: Sound | None = None
        self.loading = False
        self.status = QLabel("")
        self._load()

        self.setWindowTitle(f"adX listening notes - {folder.name}")
        self.resize(1100, 680)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumWidth(380)
        self.tree.setMaximumWidth(460)
        self.sound_items: list[QTreeWidgetItem] = []
        categories: dict[str, QTreeWidgetItem] = {}
        for sound in self.sounds:
            parent = categories.get(sound.category)
            if parent is None:
                parent = QTreeWidgetItem(self.tree, [sound.category])
                parent.setFlags(parent.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                font = parent.font(0)
                font.setBold(True)
                parent.setFont(0, font)
                categories[sound.category] = parent
            node = QTreeWidgetItem(parent, [self._label(sound)])
            node.setData(0, Qt.ItemDataRole.UserRole, (sound.key, -1))
            self.sound_items.append(node)
            if len(sound.files) > 1:
                for label, path in sound.files:
                    child = QTreeWidgetItem(node, [label])
                    child.setData(0, Qt.ItemDataRole.UserRole, (sound.key, self.files.index(path)))
            else:
                node.setData(
                    0, Qt.ItemDataRole.UserRole, (sound.key, self.files.index(sound.files[0][1]))
                )
        self.tree.expandAll()
        self.tree.currentItemChanged.connect(self._select)
        self.by_key = {s.key: s for s in self.sounds}

        self.audio = QAudioOutput()
        self.player = QMediaPlayer()
        self.player.setAudioOutput(self.audio)
        self.player.positionChanged.connect(self._position)
        self.player.durationChanged.connect(lambda d: self.seek.setRange(0, d))
        self.player.playbackStateChanged.connect(self._state)

        self.play = QPushButton("Play")
        self.play.clicked.connect(self._toggle)
        self.seek = QSlider(Qt.Orientation.Horizontal)
        self.seek.sliderMoved.connect(self.player.setPosition)
        self.time = QLabel("0:00 / 0:00")
        volume = QSlider(Qt.Orientation.Horizontal)
        volume.setRange(0, 100)
        volume.setValue(80)
        volume.setMaximumWidth(110)
        volume.valueChanged.connect(lambda v: self.audio.setVolume(v / 100.0))
        self.audio.setVolume(0.8)
        self.playing_label = QLabel("")
        self.playing_label.setStyleSheet("color: palette(mid);")

        transport = QHBoxLayout()
        transport.addWidget(self.play)
        transport.addWidget(self.seek, 1)
        transport.addWidget(self.time)
        transport.addWidget(QLabel("vol"))
        transport.addWidget(volume)

        self.title = QLabel("")
        self.title.setStyleSheet("font-size: 16px; font-weight: 600;")
        self.verdict = QComboBox()
        self.verdict.addItems(VERDICTS)
        self.verdict.currentTextChanged.connect(self._changed)
        stamp = QPushButton("Insert time  (Ctrl+T)")
        stamp.clicked.connect(self._stamp)
        head = QHBoxLayout()
        head.addWidget(self.title, 1)
        head.addWidget(QLabel("verdict"))
        head.addWidget(self.verdict)
        head.addWidget(stamp)

        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText(
            "Notes for this sound - one box for its phrase, hit and references. Saved as you type."
        )
        self.notes.textChanged.connect(self._changed)

        self.overall_verdict = QComboBox()
        self.overall_verdict.addItems(["", "ready for pack building", "not ready"])
        self.overall_verdict.currentTextChanged.connect(self._changed)
        self.overall = QPlainTextEdit()
        self.overall.setPlaceholderText(
            "Overall: is the set ready for pack building? In your own words."
        )
        self.overall.setMaximumHeight(110)
        self.overall.textChanged.connect(self._changed)
        foot = QHBoxLayout()
        foot.addWidget(QLabel("Overall"))
        foot.addWidget(self.overall_verdict)
        foot.addStretch(1)
        foot.addWidget(self.status)

        right = QVBoxLayout()
        right.addLayout(head)
        right.addWidget(self.playing_label)
        right.addLayout(transport)
        right.addWidget(self.notes, 1)
        right.addLayout(foot)
        right.addWidget(self.overall)

        root = QHBoxLayout()
        root.addWidget(self.tree)
        side = QWidget()
        side.setLayout(right)
        root.addWidget(side, 1)
        holder = QWidget()
        holder.setLayout(root)
        self.setCentralWidget(holder)

        QShortcut(QKeySequence("Ctrl+T"), self, activated=self._stamp)
        QShortcut(QKeySequence("Space"), self.tree, activated=self._toggle)
        QShortcut(QKeySequence("Ctrl+Down"), self, activated=lambda: self._step(1))
        QShortcut(QKeySequence("Ctrl+Up"), self, activated=lambda: self._step(-1))

        self.loading = True
        self.overall.setPlainText(str(self.state.get("overall", "")))
        self.overall_verdict.setCurrentText(str(self.state.get("overall_verdict", "")))
        self.loading = False
        if self.sound_items:
            self.tree.setCurrentItem(self.sound_items[0])

    def _label(self, sound: Sound) -> str:
        saved = self.state["sounds"]
        assert isinstance(saved, dict)
        verdict = str(saved.get(sound.key, {}).get("verdict", ""))
        count = f"  ({len(sound.files)})" if len(sound.files) > 1 else ""
        return f"{sound.name}{count}" + (f"  - {verdict}" if verdict else "")

    # --- storage -----------------------------------------------------------------------

    def _load(self) -> None:
        try:
            loaded = json.loads(self.store.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                self.state.update(loaded)
        except (OSError, ValueError):
            pass

    def _save(self) -> None:
        if self.loading:
            return
        if self.current is not None:
            sounds = self.state["sounds"]
            assert isinstance(sounds, dict)
            sounds[self.current.key] = {
                "notes": self.notes.toPlainText(),
                "verdict": self.verdict.currentText(),
                "files": [label or path.name for label, path in self.current.files],
                "updated": datetime.now().isoformat(timespec="seconds"),
            }
            for item in self.sound_items:
                if item.data(0, Qt.ItemDataRole.UserRole)[0] == self.current.key:
                    item.setText(0, self._label(self.current))
        self.state["overall"] = self.overall.toPlainText()
        self.state["overall_verdict"] = self.overall_verdict.currentText()
        self.state["saved"] = datetime.now().isoformat(timespec="seconds")
        temp = self.store.with_suffix(".json.tmp")
        try:
            temp.write_text(json.dumps(self.state, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(temp, self.store)
            self.status.setText(f"saved {datetime.now():%H:%M:%S} -> {self.store.name}")
        except OSError as error:
            self.status.setText(f"SAVE FAILED: {error}")

    def _changed(self, *_: object) -> None:
        self._save()

    # --- selection and playback --------------------------------------------------------

    def _select(self, item: QTreeWidgetItem | None, _previous: QTreeWidgetItem | None) -> None:
        if item is None:
            return
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data:
            return  # a category heading
        key, index = data
        sound = self.by_key[key]
        if sound is not self.current:
            self._save()  # the notes on screen belong to the sound being left
            self.loading = True
            self.current = sound
            self.title.setText(sound.name)
            saved = self.state["sounds"]
            assert isinstance(saved, dict)
            entry = saved.get(sound.key, {})
            self.notes.setPlainText(str(entry.get("notes", "")))
            self.verdict.setCurrentText(str(entry.get("verdict", "")))
            self.loading = False
        if index < 0:  # the sound itself: its first file
            index = self.files.index(sound.files[0][1])
        path = self.files[index]
        label = next((lbl for lbl, p in sound.files if p == path), "")
        self.playing_label.setText(f"playing: {label or path.stem}")
        self.player.stop()
        try:
            self.player.setSource(QUrl.fromLocalFile(str(playable_copy(path, self.cache, index))))
        except (OSError, ValueError) as error:
            self.status.setText(str(error))
        # Loaded and waiting: Play (or Space) starts it.

    def _toggle(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            if self.player.position() >= self.player.duration() > 0:
                self.player.setPosition(0)
            self.player.play()

    def _state(self, state: QMediaPlayer.PlaybackState) -> None:
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.play.setText("Pause" if playing else "Play")

    def _position(self, ms: int) -> None:
        if not self.seek.isSliderDown():
            self.seek.setValue(ms)
        self.time.setText(f"{clock(ms)} / {clock(self.player.duration())}")

    def _stamp(self) -> None:
        self.notes.insertPlainText(f"[{clock(self.player.position())}] ")
        self.notes.setFocus()

    def _step(self, delta: int) -> None:
        """To the next or previous sound."""
        keys = [s.key for s in self.sounds]
        at = keys.index(self.current.key) if self.current is not None else -1
        target = min(max(at + delta, 0), len(keys) - 1)
        self.tree.setCurrentItem(self.sound_items[target])

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt's name
        self.player.stop()
        self._save()
        super().closeEvent(event)


def main() -> int:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    if not folder.is_dir():
        print(f"listen_gui: no folder {folder}", file=sys.stderr)
        return 1
    app = QApplication(sys.argv)
    window = Listener(folder)
    if not window.files:
        print(f"listen_gui: no .wav files under {folder}", file=sys.stderr)
        return 1
    window.show()
    QTimer.singleShot(0, window.tree.setFocus)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
