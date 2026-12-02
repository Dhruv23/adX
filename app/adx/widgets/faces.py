"""How knobs, faders and meters are drawn, per theme (base.Style.knob/fader/meter).

The widgets own their geometry and input; these functions only paint. Each style is
one function, picked by name, so a theme changes the look of every control at once:

- knobs: arc (the classic), cap (a hardware cap in a value ring), ring (a thick
  two-tone ring), dot (a flat disk with ticks), segment (lit segments);
- faders: flat (the classic), pill (a filled track), cap (a console cap in a slot),
  line (a hairline and a square), block (a ladder of lit blocks);
- meters: solid (the classic), segments (an LED ladder), gradient.
"""

from __future__ import annotations

import math
from collections.abc import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen

from adx.theme.base import Theme, accent2, color

#: The knob's arc: 270 degrees, starting at the bottom left.
START, SWEEP = 225.0, -270.0


def _point(center: QPointF, radius: float, degrees: float) -> QPointF:
    angle = math.radians(degrees)
    return QPointF(center.x() + math.cos(angle) * radius, center.y() - math.sin(angle) * radius)


def _arc(painter: QPainter, rect: QRectF, pen: QPen, fraction: float = 1.0) -> None:
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawArc(rect, int(START * 16), int(SWEEP * fraction * 16))


def _pen(colour: str | QColor | QBrush, width: float, round_cap: bool = False) -> QPen:
    brush = (
        colour
        if isinstance(colour, QBrush)
        else QBrush(color(colour) if isinstance(colour, str) else colour)
    )
    pen = QPen(brush, width)
    if round_cap:
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    return pen


# Knobs ---------------------------------------------------------------------------


def knob_arc(painter: QPainter, theme: Theme, rect: QRectF, fraction: float) -> None:
    """The classic: a value arc and a pointer."""
    size = rect.width()
    _arc(painter, rect, _pen(theme.raised, 4))
    _arc(painter, rect, _pen(theme.accent, 4), fraction)
    tip = _point(rect.center(), size * 0.38, START + SWEEP * fraction)
    painter.setPen(_pen(theme.text, 2))
    painter.drawLine(rect.center(), tip)


def knob_cap(painter: QPainter, theme: Theme, rect: QRectF, fraction: float) -> None:
    """A ridged hardware cap inside a thin value ring."""
    size = rect.width()
    _arc(painter, rect, _pen(theme.raised, 3))
    _arc(painter, rect, _pen(theme.accent, 3), fraction)
    cap = rect.adjusted(size * 0.17, size * 0.17, -size * 0.17, -size * 0.17)
    light = QColor(theme.raised).lighter(150)
    dark = QColor(theme.window).darker(115)
    gradient = QLinearGradient(cap.topLeft(), cap.bottomLeft())
    gradient.setColorAt(0.0, light)
    gradient.setColorAt(1.0, dark)
    painter.setBrush(gradient)
    painter.setPen(_pen(QColor(theme.window).darker(140), 1))
    painter.drawEllipse(cap)
    inner = cap.adjusted(2, 2, -2, -2)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(_pen(QColor(theme.raised).lighter(175), 1))
    painter.drawArc(inner, 40 * 16, 100 * 16)
    angle = START + SWEEP * fraction
    radius = cap.width() / 2
    painter.setPen(_pen(accent2(theme), 2, round_cap=True))
    painter.drawLine(
        _point(cap.center(), radius * 0.25, angle), _point(cap.center(), radius * 0.82, angle)
    )


def knob_ring(painter: QPainter, theme: Theme, rect: QRectF, fraction: float) -> None:
    """A thick ring, accent into second accent, with a bright dot at the value."""
    size = rect.width()
    ring = rect.adjusted(2, 2, -2, -2)
    _arc(painter, ring, _pen(theme.raised, 5, round_cap=True))
    if fraction > 0.004:
        gradient = QLinearGradient(ring.bottomLeft(), ring.topRight())
        gradient.setColorAt(0.0, QColor(theme.accent))
        gradient.setColorAt(1.0, QColor(accent2(theme)))
        _arc(painter, ring, _pen(QBrush(gradient), 5, round_cap=True), fraction)
    tip = _point(ring.center(), ring.width() / 2, START + SWEEP * fraction)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(theme.text))
    painter.drawEllipse(tip, 2.2, 2.2)
    core = rect.adjusted(size * 0.3, size * 0.3, -size * 0.3, -size * 0.3)
    painter.setBrush(QColor(theme.raised))
    painter.drawEllipse(core)


def knob_dot(painter: QPainter, theme: Theme, rect: QRectF, fraction: float) -> None:
    """A flat printed disk with tick marks and a signal-coloured pointer."""
    center, radius = rect.center(), rect.width() / 2
    painter.setPen(_pen(theme.text_dim, 1))
    for i in range(11):
        angle = START + SWEEP * i / 10
        painter.drawLine(_point(center, radius, angle), _point(center, radius - 2.5, angle))
    disk = rect.adjusted(radius * 0.28, radius * 0.28, -radius * 0.28, -radius * 0.28)
    painter.setBrush(QColor(theme.raised))
    painter.setPen(_pen(theme.text, 1.3))
    painter.drawEllipse(disk)
    angle = START + SWEEP * fraction
    painter.setPen(_pen(theme.accent, 2.4))
    painter.drawLine(center, _point(center, disk.width() / 2, angle))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(theme.text))
    painter.drawEllipse(center, 1.6, 1.6)


def knob_segment(painter: QPainter, theme: Theme, rect: QRectF, fraction: float) -> None:
    """Fifteen radial segments, lit up to the value."""
    center, radius = rect.center(), rect.width() / 2
    count = 15
    lit = round(fraction * (count - 1))
    for i in range(count):
        angle = START + SWEEP * i / (count - 1)
        on = i <= lit and fraction > 0.0
        painter.setPen(_pen(theme.accent if on else theme.border, 2.4))
        painter.drawLine(_point(center, radius, angle), _point(center, radius * 0.66, angle))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(theme.accent))
    painter.drawRect(QRectF(center.x() - 1.5, center.y() - 1.5, 3, 3))


KNOBS: dict[str, Callable[[QPainter, Theme, QRectF, float], None]] = {
    "arc": knob_arc,
    "cap": knob_cap,
    "ring": knob_ring,
    "dot": knob_dot,
    "segment": knob_segment,
}


def paint_knob(painter: QPainter, theme: Theme, rect: QRectF, fraction: float) -> None:
    """The theme's knob face in ``rect``."""
    KNOBS.get(theme.style.knob, knob_arc)(painter, theme, rect, fraction)


# Faders --------------------------------------------------------------------------


def paint_fader(
    painter: QPainter,
    theme: Theme,
    cx: float,
    top: float,
    travel: float,
    fraction: float,
    unity: float | None = None,
) -> None:
    """A vertical fader centred on ``cx``: the track from ``top`` down ``travel``
    pixels, the handle at ``fraction`` (1 is the top), a mark at ``unity`` if given."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    y = top + (1.0 - fraction) * travel
    style = theme.style.fader
    if style == "block":
        _fader_block(painter, theme, cx, top, travel, fraction)
        return
    if style == "cap":
        _fader_ticks(painter, theme, cx, top, travel, 12.0)
        painter.fillRect(QRectF(cx - 2, top, 4, travel), QColor(theme.window).darker(130))
    elif style == "line":
        _fader_ticks(painter, theme, cx, top, travel, 9.0)
        painter.fillRect(QRectF(cx - 0.5, top, 1, travel), QColor(theme.text))
    elif style == "pill":
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.raised))
        painter.drawRoundedRect(QRectF(cx - 3, top, 6, travel), 3, 3)
        gradient = QLinearGradient(QPointF(cx, top + travel), QPointF(cx, top))
        gradient.setColorAt(0.0, QColor(theme.accent))
        gradient.setColorAt(1.0, QColor(accent2(theme)))
        painter.setBrush(gradient)
        painter.drawRoundedRect(QRectF(cx - 3, y, 6, top + travel - y), 3, 3)
    else:
        painter.fillRect(QRectF(cx - 2, top, 4, travel), QColor(theme.raised))
    if unity is not None:
        painter.fillRect(QRectF(cx - 8, unity, 16, 1), QColor(theme.text_dim))
    _fader_handle(painter, theme, cx, y)


def _fader_ticks(
    painter: QPainter, theme: Theme, cx: float, top: float, travel: float, reach: float
) -> None:
    painter.setPen(_pen(theme.border, 1))
    for i in range(11):
        ty = top + travel * i / 10
        painter.drawLine(QPointF(cx - reach, ty), QPointF(cx - reach + 4, ty))
        painter.drawLine(QPointF(cx + reach - 4, ty), QPointF(cx + reach, ty))


def _fader_handle(painter: QPainter, theme: Theme, cx: float, y: float) -> None:
    style = theme.style.fader
    if style == "cap":
        cap = QRectF(cx - 9, y - 12, 18, 24)
        gradient = QLinearGradient(cap.topLeft(), cap.bottomLeft())
        face = QColor(theme.raised).lighter(160)
        gradient.setColorAt(0.0, face)
        gradient.setColorAt(0.48, QColor(theme.raised))
        gradient.setColorAt(0.52, QColor(theme.raised).darker(120))
        gradient.setColorAt(1.0, face.darker(110))
        painter.setBrush(gradient)
        painter.setPen(_pen(QColor(theme.window).darker(140), 1))
        painter.drawRoundedRect(cap, 2, 2)
        painter.fillRect(QRectF(cx - 8, y - 1, 16, 2), QColor(theme.accent))
    elif style == "line":
        painter.setBrush(QColor(theme.accent))
        painter.setPen(_pen(theme.text, 1))
        painter.drawRect(QRectF(cx - 8, y - 6, 16, 12))
    elif style == "pill":
        painter.setBrush(QColor(theme.text))
        painter.setPen(_pen(theme.window, 2))
        painter.drawEllipse(QPointF(cx, y), 7, 7)
    else:
        painter.setBrush(QColor(theme.accent))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(cx - 9, y - 5, 18, 10), 3, 3)


def _fader_block(
    painter: QPainter, theme: Theme, cx: float, top: float, travel: float, fraction: float
) -> None:
    step = 5.0
    count = max(2, int(travel // step))
    lit = fraction * count
    for i in range(count):
        by = top + travel - (i + 1) * step
        on = i < lit
        painter.fillRect(
            QRectF(cx - 6, by + 1, 12, step - 2), QColor(theme.accent if on else theme.raised)
        )
    y = top + (1.0 - fraction) * travel
    painter.fillRect(QRectF(cx - 10, y - 1, 20, 2), QColor(theme.text))


# Meters --------------------------------------------------------------------------


def paint_meter_bar(
    painter: QPainter, theme: Theme, bar: QRectF, rms: float, peak_db: float, peak: float
) -> None:
    """One channel of a level meter in ``bar``: ``rms`` and ``peak`` are 0..1 heights,
    ``peak_db`` decides the hot colour."""
    style = theme.style.meter
    height, bottom = bar.height(), bar.bottom()
    if style == "segments":
        _meter_segments(painter, theme, bar, max(rms, 0.0))
    elif style == "gradient":
        painter.fillRect(bar, QColor(theme.roles["meter_back"][:7]))
        gradient = QLinearGradient(QPointF(0, bottom), QPointF(0, bar.top()))
        gradient.setColorAt(0.0, QColor(theme.roles["meter_rms"][:7]))
        gradient.setColorAt(0.75, QColor(theme.roles["meter_peak"][:7]))
        gradient.setColorAt(0.92, QColor(theme.roles["meter_hot"][:7]))
        gradient.setColorAt(1.0, QColor(theme.roles["meter_clip"][:7]))
        painter.fillRect(
            QRectF(bar.left(), bottom - rms * height, bar.width(), rms * height), gradient
        )
    else:
        painter.fillRect(bar, QColor(theme.raised))
        fill = QColor(theme.roles["wave_fill"]) if peak_db < -3 else QColor(theme.danger)
        painter.fillRect(QRectF(bar.left(), bottom - rms * height, bar.width(), rms * height), fill)
    painter.fillRect(QRectF(bar.left(), bottom - peak * height, bar.width(), 1), QColor(theme.text))


def _meter_segments(painter: QPainter, theme: Theme, bar: QRectF, level: float) -> None:
    painter.fillRect(bar, QColor(theme.roles["meter_back"][:7]))
    step = 4.0
    count = max(1, int(bar.height() // step))
    roles = theme.roles
    for i in range(count):
        at = (i + 0.5) / count
        role = "meter_rms" if at < 0.8 else "meter_hot" if at < 0.95 else "meter_clip"
        lit = QColor(roles[role][:7])
        if at > level:
            lit = QColor(lit)
            lit.setAlphaF(0.16)
        y = bar.bottom() - (i + 1) * step
        painter.fillRect(QRectF(bar.left(), y + 1, bar.width(), step - 1), lit)
