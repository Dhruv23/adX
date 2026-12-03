"""A DX7 envelope you drag (phase_20.5.md 4.2): four rates and four levels.

Each stage's end is a handle. Dragging it up or down sets that stage's level (0-99);
dragging it left or right sets its rate (left is faster, a higher rate). The picture
uses dx7 editor's rough time scale, so a handle sits where the envelope bends.
"""

from __future__ import annotations

from collections.abc import Callable
from itertools import pairwise

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

from adx.panels.instrument.dx7.editor import eg_points
from adx.theme.tokens import active

HANDLE = 6.0
#: Rate steps per pixel of horizontal drag.
RATE_PER_PIXEL = 0.35


class EnvelopeEditor(QWidget):
    #: (parameter name, new value) for each change a drag makes.
    changed = Signal(str, float)

    def __init__(self, read: Callable[[], dict[str, float]], prefix: str, title: str) -> None:
        super().__init__()
        self.read = read
        self.prefix = prefix
        self.title = title
        self.rates = [99.0, 99.0, 99.0, 99.0]
        self.levels = [99.0, 99.0, 99.0, 0.0]
        self._drag: int | None = None
        self._origin = QPointF()
        self._start = (0.0, 0.0)
        self.setMinimumHeight(130)
        self.setMouseTracking(True)

    def set_prefix(self, prefix: str, title: str) -> None:
        self.prefix, self.title = prefix, title
        self.refresh()

    def refresh(self) -> None:
        v = self.read()
        p = self.prefix
        default_level = 50.0 if p.startswith("peg") else 99.0
        self.rates = [v.get(f"{p}r{i}", 99.0) for i in range(1, 5)]
        self.levels = [
            v.get(f"{p}l{i}", default_level if i < 4 else (50.0 if p.startswith("peg") else 0.0))
            for i in range(1, 5)
        ]
        self.update()

    # --- geometry --------------------------------------------------------------------

    def _area(self) -> QRectF:
        return QRectF(8, 18, self.width() - 16, self.height() - 26)

    def points(self) -> list[QPointF]:
        """The corners on screen: start, stage 1-3 ends, sustain end, stage 4 end."""
        corners = eg_points(self.rates, self.levels)
        end = max(c[0] for c in corners) or 1.0
        area = self._area()
        return [
            QPointF(area.left() + t / end * area.width(), area.bottom() - lv * area.height())
            for t, lv in corners
        ]

    def handles(self) -> dict[int, QPointF]:
        """Stage (0-3) -> its handle: the end of stages 1-3, and the end of release."""
        pts = self.points()
        return {0: pts[1], 1: pts[2], 2: pts[3], 3: pts[5]}

    def handle_at(self, pos: QPointF) -> int | None:
        for stage, point in self.handles().items():
            if (
                abs(point.x() - pos.x()) <= HANDLE * 1.6
                and abs(point.y() - pos.y()) <= HANDLE * 1.6
            ):
                return stage
        return None

    # --- dragging --------------------------------------------------------------------

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt's name
        stage = self.handle_at(event.position())
        if stage is None:
            return
        self._drag = stage
        self._origin = event.position()
        self._start = (self.rates[stage], self.levels[stage])

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt's name
        if self._drag is None:
            cursor = (
                Qt.CursorShape.SizeAllCursor
                if self.handle_at(event.position()) is not None
                else Qt.CursorShape.ArrowCursor
            )
            self.setCursor(cursor)
            return
        self.drag_to(self._drag, event.position())

    def mouseReleaseEvent(self, _event: QMouseEvent) -> None:  # noqa: N802 - Qt's name
        self._drag = None

    def drag_to(self, stage: int, pos: QPointF) -> None:
        """Move ``stage``'s handle to ``pos`` (relative to where the drag began)."""
        area = self._area()
        rate0, level0 = self._start
        dy = (self._origin.y() - pos.y()) / max(1.0, area.height()) * 99.0
        dx = pos.x() - self._origin.x()
        level = float(max(0, min(99, round(level0 + dy))))
        rate = float(max(0, min(99, round(rate0 - dx * RATE_PER_PIXEL))))
        if level != self.levels[stage]:
            self.levels[stage] = level
            self.changed.emit(f"{self.prefix}l{stage + 1}", level)
        if rate != self.rates[stage]:
            self.rates[stage] = rate
            self.changed.emit(f"{self.prefix}r{stage + 1}", rate)
        self.update()

    # --- drawing ---------------------------------------------------------------------

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt's name
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme = active()
        painter.fillRect(self.rect(), QColor(theme.raised))
        pts = self.points()
        painter.setPen(QPen(QColor(theme.accent), 1.8))
        for a, b in pairwise(pts):
            painter.drawLine(a, b)
        painter.setPen(QPen(QColor(theme.text), 1.2))
        for stage, point in self.handles().items():
            painter.setBrush(QColor(theme.accent if stage == self._drag else theme.window))
            painter.drawEllipse(point, HANDLE, HANDLE)
        painter.setPen(QColor(theme.text_dim))
        text = "  ".join(
            f"R{i + 1} {int(r)} L{i + 1} {int(lv)}"
            for i, (r, lv) in enumerate(zip(self.rates, self.levels, strict=True))
        )
        painter.drawText(
            QRectF(6, 1, self.width() - 12, 15),
            Qt.AlignmentFlag.AlignLeft,
            f"{self.title}   {text}",
        )
        painter.end()
