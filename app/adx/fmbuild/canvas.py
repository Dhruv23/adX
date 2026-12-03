"""The builder's boxes and arrows (phase_20.5.md 4.3).

- Drag a box to move it.
- Right-drag (or Shift-drag) from one box to another: the first modulates the second.
  Onto itself: self-feedback. Onto OUT: the box is heard.
- Click a box or an arrow to select it; the tab's form edits the selection.
- After a device-mode compile, each box and arrow is outlined by its report row:
  exact, approximated or dropped.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from adx.fmbuild.graph import Graph, Mod
from adx.theme.tokens import active

BOX_W, BOX_H = 86.0, 44.0
OUT_KEY = "OUT"
STATUS_COLOURS = {"exact": "#3fb950", "approximated": "#d29922", "dropped": "#f85149"}


class BuilderCanvas(QWidget):
    #: The selection changed: ("osc", name), ("mod", "SRC->DST"), ("out", name) or ("", "").
    selected = Signal(str, str)
    #: The graph changed (a box moved, an arrow was drawn).
    edited = Signal()

    def __init__(self, graph: Graph) -> None:
        super().__init__()
        self.graph = graph
        self.status: dict[tuple[str, str], str] = {}
        self.selection: tuple[str, str] = ("", "")
        self._move: str | None = None
        self._link: str | None = None
        self._offset = QPointF()
        self._cursor = QPointF()
        self.setMinimumSize(420, 260)
        self.setMouseTracking(True)

    # --- geometry ----------------------------------------------------------------------

    def box(self, name: str) -> QRectF:
        node = self.graph.oscs[name]
        return QRectF(node.x, node.y, BOX_W, BOX_H)

    def out_box(self) -> QRectF:
        return QRectF(self.width() - BOX_W - 16, self.height() / 2 - BOX_H / 2, BOX_W, BOX_H)

    def node_at(self, pos: QPointF) -> str | None:
        if self.out_box().contains(pos):
            return OUT_KEY
        for name in reversed(list(self.graph.oscs)):
            if self.box(name).contains(pos):
                return name
        return None

    def _ends(self, m: Mod) -> tuple[QPointF, QPointF]:
        a, b = self.box(m.src), self.box(m.dst)
        return a.center(), b.center()

    def mod_at(self, pos: QPointF) -> Mod | None:
        for m in self.graph.mods:
            if m.src == m.dst:
                ring = self.box(m.src).adjusted(-8, -14, 8, 0)
                if abs(pos.y() - ring.top()) < 8 and ring.left() < pos.x() < ring.right():
                    return m
                continue
            a, b = self._ends(m)
            length = math.hypot(b.x() - a.x(), b.y() - a.y()) or 1.0
            t = (
                (pos.x() - a.x()) * (b.x() - a.x()) + (pos.y() - a.y()) * (b.y() - a.y())
            ) / length**2
            if 0.0 < t < 1.0:
                px, py = a.x() + t * (b.x() - a.x()), a.y() + t * (b.y() - a.y())
                if math.hypot(pos.x() - px, pos.y() - py) < 6.0:
                    return m
        return None

    # --- mouse -------------------------------------------------------------------------

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt's name
        pos = event.position()
        name = self.node_at(pos)
        linking = event.button() == Qt.MouseButton.RightButton or bool(
            event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        )
        if name and name != OUT_KEY and linking:
            self._link = name
            self._cursor = pos
            return
        if name and name != OUT_KEY:
            self._move = name
            self._offset = pos - self.box(name).topLeft()
            self.select("osc", name)
            return
        m = self.mod_at(pos)
        if m is not None:
            self.select("mod", f"{m.src}->{m.dst}")
            return
        self.select("", "")

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt's name
        pos = event.position()
        if self._move is not None:
            node = self.graph.oscs[self._move]
            top_left = pos - self._offset
            node.x = max(0.0, min(self.width() - BOX_W, top_left.x()))
            node.y = max(0.0, min(self.height() - BOX_H, top_left.y()))
            self.update()
        elif self._link is not None:
            self._cursor = pos
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt's name
        if self._move is not None:
            self._move = None
            self.edited.emit()
        elif self._link is not None:
            self.link(self._link, self.node_at(event.position()))
            self._link = None
            self.update()

    def link(self, src: str, dst: str | None) -> None:
        """A drawn arrow: a modulation, self-feedback, or (onto OUT) heard."""
        if dst is None:
            return
        if dst == OUT_KEY:
            self.graph.out(src)
            self.select("out", src)
        else:
            self.graph.mod(src, dst, 50.0)
            self.select("mod", f"{src}->{dst}")
        self.edited.emit()

    def select(self, kind: str, key: str) -> None:
        self.selection = (kind, key)
        self.selected.emit(kind, key)
        self.update()

    # --- drawing -----------------------------------------------------------------------

    def _pen(self, kind: str, key: str, base: str, width: float = 1.6) -> QPen:
        colour = STATUS_COLOURS.get(self.status.get((kind, key), ""), base)
        pen = QPen(QColor(colour), width)
        if self.selection == (kind, key):
            pen.setWidthF(width + 1.4)
        return pen

    @staticmethod
    def _arrow(painter: QPainter, a: QPointF, b: QPointF) -> None:
        painter.drawLine(a, b)
        angle = math.atan2(b.y() - a.y(), b.x() - a.x())
        head = QPolygonF(
            [b, b - QPointF(math.cos(angle - 0.4) * 9, math.sin(angle - 0.4) * 9),
             b - QPointF(math.cos(angle + 0.4) * 9, math.sin(angle + 0.4) * 9)]
        )  # fmt: skip
        painter.drawPolygon(head)

    @staticmethod
    def _edge_point(rect: QRectF, toward: QPointF) -> QPointF:
        c = rect.center()
        dx, dy = toward.x() - c.x(), toward.y() - c.y()
        if dx == 0 and dy == 0:
            return c
        scale = min(
            (rect.width() / 2) / abs(dx) if dx else math.inf,
            (rect.height() / 2) / abs(dy) if dy else math.inf,
        )
        return QPointF(c.x() + dx * scale, c.y() + dy * scale)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt's name
        theme = active()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(theme.raised))
        out = self.out_box()
        for name, level in self.graph.outs.items():
            if name in self.graph.oscs:
                painter.setPen(self._pen("out", name, theme.text_dim))
                painter.setBrush(QColor(theme.text_dim))
                b = self.box(name)
                self._arrow(
                    painter, self._edge_point(b, out.center()), self._edge_point(out, b.center())
                )
                del level
        for m in self.graph.mods:
            key = f"{m.src}->{m.dst}"
            painter.setPen(self._pen("mod", key, theme.accent))
            painter.setBrush(QColor(theme.accent))
            if m.src == m.dst:
                b = self.box(m.src)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawArc(b.adjusted(10, -16, -10, -BOX_H + 12), 0, 180 * 16)
                painter.drawText(QPointF(b.right() - 4, b.top() - 6), f"{m.depth:.0f}")
                continue
            a, b = self.box(m.src), self.box(m.dst)
            start, end = self._edge_point(a, b.center()), self._edge_point(b, a.center())
            self._arrow(painter, start, end)
            mid = (start + end) / 2
            painter.drawText(mid + QPointF(4, -4), f"{m.depth:.0f}")
        if self._link is not None:
            painter.setPen(QPen(QColor(theme.text), 1.2, Qt.PenStyle.DashLine))
            painter.drawLine(self.box(self._link).center(), self._cursor)
        painter.setBrush(QColor(theme.window))
        painter.setPen(QPen(QColor(theme.text), 1.6))
        painter.drawRoundedRect(out, 6, 6)
        painter.drawText(out, Qt.AlignmentFlag.AlignCenter, "OUT")
        for name, node in self.graph.oscs.items():
            rect = self.box(name)
            painter.setPen(self._pen("osc", name, theme.border, 2.0))
            painter.setBrush(QColor(theme.window))
            painter.drawRoundedRect(rect, 6, 6)
            painter.setPen(QColor(theme.text))
            ratio = f"{node.fixed_hz:.0f} Hz" if node.fixed_hz is not None else f"x{node.ratio:g}"
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"{name}\n{node.wave} {ratio}")
        painter.end()
