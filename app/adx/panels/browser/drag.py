"""The browser's tree as a drag source: an entry with a payload drags it (dnd.py).
And as a drop target for audio files from outside: a break dropped on it is sliced
(P18-1, adx/breaks.py)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QMimeData, Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem

from adx import dnd
from adx.breaks import AUDIO_SUFFIXES
from adx.panels.browser.model import Entry

ENTRY_ROLE = int(Qt.ItemDataRole.UserRole) + 1


class EntryTree(QTreeWidget):
    """A tree of Entry rows that drags their payloads, and takes audio files dropped
    on it from outside (`audio_dropped`, their paths)."""

    audio_dropped = Signal(list)

    def __init__(self) -> None:
        super().__init__()
        self.setHeaderHidden(True)
        self.setDragEnabled(True)
        # DragDrop so files from outside can land; rows never move (dropEvent below).
        self.setDragDropMode(QTreeWidget.DragDropMode.DragDrop)
        self.setAcceptDrops(True)

    def add_entries(
        self, parent: QTreeWidgetItem | QTreeWidget, entries: tuple[Entry, ...]
    ) -> None:
        """Rows for ``entries`` under ``parent``."""
        for entry in entries:
            item = QTreeWidgetItem(parent)
            item.setText(0, entry.label)
            item.setData(0, ENTRY_ROLE, entry)
            if entry.path:
                item.setToolTip(0, entry.path)
            if entry.payload is None:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsDragEnabled)
            if entry.children:
                self.add_entries(item, entry.children)

    @staticmethod
    def entry(item: QTreeWidgetItem | None) -> Entry | None:
        """The Entry a row shows."""
        if item is None:
            return None
        value = item.data(0, ENTRY_ROLE)
        return value if isinstance(value, Entry) else None

    def mimeData(self, items: Sequence[QTreeWidgetItem]) -> QMimeData:  # noqa: N802 - Qt's name
        entry = self.entry(items[0]) if items else None
        if entry is None or entry.payload is None:
            return QMimeData()
        return dnd.encode(entry.payload)

    def mimeTypes(self) -> list[str]:  # noqa: N802 - Qt's name
        return [dnd.MIME, "text/uri-list"]

    @staticmethod
    def audio_files(mime: QMimeData) -> list[str]:
        """The local audio files a drop carries (none from the browser itself)."""
        if mime.hasFormat(dnd.MIME) or not mime.hasUrls():
            return []
        paths = [url.toLocalFile() for url in mime.urls() if url.isLocalFile()]
        return [p for p in paths if Path(p).suffix.lower() in AUDIO_SUFFIXES]

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802 - Qt's name
        if self.audio_files(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:  # noqa: N802 - Qt's name
        if self.audio_files(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802 - Qt's name
        files = self.audio_files(event.mimeData())
        if not files:
            event.ignore()
            return
        event.acceptProposedAction()
        self.audio_dropped.emit(files)
