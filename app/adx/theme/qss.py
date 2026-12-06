"""The Widgets stylesheet, built from a theme's colours and its Style.

The dark and light themes keep the original compact sheet (:func:`classic`). The
designed themes get :func:`designed`: every control Qt would otherwise draw in its
stock look - tabs, scroll bars, sliders, check boxes, spin and combo arrows, menus,
tool tips, dock title bars - restyled. Arrows and check marks are small SVGs written
once per theme into the temp folder, tinted to it, since a stylesheet cannot draw them.
"""

from __future__ import annotations

import sys
import tempfile
from functools import cache
from pathlib import Path

from PySide6.QtGui import QColor, QFontDatabase, QGuiApplication

from adx.theme.base import Theme, accent2

Rules = list[tuple[str, str]]

_ICONS = {
    "down": '<path d="M3 6l5 5 5-5" fill="none" stroke="{c}" stroke-width="{w}"/>',
    "up": '<path d="M3 10l5-5 5 5" fill="none" stroke="{c}" stroke-width="{w}"/>',
    "check": '<path d="M3 8.5l3.2 3.2L13 4.8" fill="none" stroke="{c}" stroke-width="{w}"/>',
    "right": '<path d="M6 3l5 5-5 5" fill="none" stroke="{c}" stroke-width="{w}"/>',
    "dot": '<circle cx="8" cy="8" r="3.5" fill="{c}"/>',
}


def stylesheet(theme: Theme) -> str:
    """The application stylesheet for the Widgets chrome."""
    return classic(theme) if theme.style.classic else designed(theme)


_MONO_HINTS = ("Consolas", "Cascadia")
_DISPLAY_HINTS = ("Bahnschrift", "Display")


def _mac_equivalents(candidates: tuple[str, ...]) -> tuple[str, ...]:
    """The Mac families standing in for a Windows stack (phase_20.md 4.8). Bahnschrift
    has no Mac counterpart; headings fall back to SF Pro Display."""
    if any(hint in name for name in candidates for hint in _MONO_HINTS):
        return ("SF Mono", "Menlo")
    if any(hint in name for name in candidates for hint in _DISPLAY_HINTS):
        return ("SF Pro Display", ".AppleSystemUIFont")
    return ("SF Pro Text", ".AppleSystemUIFont")


def pick_font(candidates: tuple[str, ...]) -> str:
    """The first installed family of ``candidates`` (the last one if none are). On a
    Mac the stack is extended with its Mac equivalents, after the Windows names."""
    if sys.platform == "darwin":
        candidates = candidates + _mac_equivalents(candidates)
    if QGuiApplication.instance() is None:
        # Qt 6.11 aborts the process on a font lookup before the application exists;
        # this answer is not cached, so the first call with one looks properly.
        return candidates[-1] if candidates else "Segoe UI"
    return _pick_installed(candidates)


@cache
def _pick_installed(candidates: tuple[str, ...]) -> str:
    installed = set(QFontDatabase.families())
    for family in candidates:
        if family in installed:
            return family
    return candidates[-1] if candidates else "Segoe UI"


def body_font(theme: Theme) -> str:
    """The family the whole application is set in."""
    style = theme.style
    return pick_font(style.mono if style.mono_everywhere else style.fonts)


def heading_font(theme: Theme) -> str:
    """The family dock titles and headings are set in."""
    return pick_font(theme.style.heading or theme.style.fonts)


def mono_font(theme: Theme) -> str:
    """The family numbers and readouts are set in."""
    return pick_font(theme.style.mono)


def _icon(theme: Theme, name: str, colour: str, weight: float = 1.8) -> str:
    """A tinted SVG for ``name``, written once; its path in url() form."""
    folder = Path(tempfile.gettempdir()) / "adx-theme" / theme.name
    path = folder / f"{name}-{colour.lstrip('#')}.svg"
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        shape = _ICONS[name].format(c=colour[:7], w=weight)
        path.write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" '
            f'viewBox="0 0 16 16" stroke-linecap="square">{shape}</svg>',
            encoding="utf-8",
        )
    return f"url({path.as_posix()})"


def _shade(colour: str, factor: int) -> str:
    """Lighter (factor > 100) or darker (factor < 100) by Qt's HSV rule."""
    base = QColor(colour[:7])
    shaded = base.lighter(factor) if factor >= 100 else base.darker(int(10000 / factor))
    return str(shaded.name())


def _mix(a: str, b: str, amount: float) -> str:
    """``a`` moved ``amount`` of the way to ``b``."""
    ca, cb = QColor(a[:7]), QColor(b[:7])
    channels = (
        round(x + (y - x) * amount)
        for x, y in (
            (ca.red(), cb.red()),
            (ca.green(), cb.green()),
            (ca.blue(), cb.blue()),
        )
    )
    return "#{:02x}{:02x}{:02x}".format(*channels)


def _is_light(theme: Theme) -> bool:
    return QColor(theme.window).lightness() > 128


def _cap(theme: Theme, colour: str) -> str:
    """A control's face: a lit hardware cap under ``bevel``, flat otherwise."""
    if not theme.style.bevel:
        return colour
    top, bottom = _shade(colour, 118), _shade(colour, 92)
    return f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {top}, stop:1 {bottom})"


def designed(theme: Theme) -> str:
    """The full stylesheet for a designed theme."""
    rules: Rules = []
    for part in (
        _base_rules,
        _dock_rules,
        _button_rules,
        _toggle_rules,
        _field_rules,
        _menu_rules,
        _tab_rules,
        _scroll_rules,
        _view_rules,
        _misc_rules,
        _transport_rules,
    ):
        rules.extend(part(theme))
    return "\n".join(f"{selector} {{ {body}; }}" for selector, body in rules)


def _base_rules(t: Theme) -> Rules:
    s, m = t.style, t.metrics
    frame = s.frame or t.window
    return [
        (
            "QWidget",
            f"background: {t.window}; color: {t.text}; font-family: '{body_font(t)}'; "
            f"font-size: {m.font_pt}pt",
        ),
        ("QMainWindow", f"background: {frame}"),
        (
            "QMainWindow::separator",
            f"background: {frame}; width: {s.gap}px; height: {s.gap}px",
        ),
        ("QMainWindow::separator:hover", f"background: {t.accent}"),
        ("QDialog", f"background: {t.panel}"),
        ("QLabel", "background: transparent"),
        ("QLabel:disabled, QCheckBox:disabled, QRadioButton:disabled", f"color: {t.text_dim}"),
        (
            "QToolTip",
            f"background: {t.raised}; color: {t.text}; border: 1px solid {t.accent}; "
            f"border-radius: {s.radius}px; padding: 4px 7px",
        ),
        ("QLabel#columnHeader", f"color: {t.text_dim}; font-size: {m.font_pt - 1}pt"),
        ("QStatusBar", f"background: {frame}; color: {t.text_dim}"),
        ("QStatusBar QLabel", f"color: {t.text_dim}"),
        ("QStatusBar::item", "border: none"),
        ("QSizeGrip", "background: transparent; width: 10px; height: 10px"),
    ]


def _dock_rules(t: Theme) -> Rules:
    s, m = t.style, t.metrics
    line = t.accent if s.tabs in ("underline", "box") else t.border
    radius = s.radius
    return [
        ("QDockWidget", f"color: {t.text}; titlebar-close-icon: none; titlebar-normal-icon: none"),
        (
            "QDockWidget > QWidget",
            f"background: {t.panel}; border: none; "
            f"border-bottom-left-radius: {radius}px; border-bottom-right-radius: {radius}px",
        ),
        (
            "QDockWidget::title",
            f"background: {t.panel}; padding: 5px 9px; border-bottom: 1px solid {t.border}",
        ),
        (
            "QWidget#dockTitleBar",
            f"background: {t.panel}; border-bottom: 1px solid {t.border}; "
            f"border-top-left-radius: {radius}px; border-top-right-radius: {radius}px",
        ),
        (
            'QWidget#dockTitleBar[active="true"]',
            f"border-bottom: 1px solid {line}",
        ),
        (
            "QLabel#dockTitle",
            f"color: {t.text}; font-family: '{heading_font(t)}'; "
            f"font-size: {m.font_pt - (0.5 if s.heading_upper else 0)}pt; "
            f"font-weight: {s.heading_weight}; background: transparent",
        ),
        ("QLabel#dockMark", f"background: {t.accent}; border-radius: {min(radius, 1)}px"),
        ('QLabel#dockMark[shape="dot"]', "border-radius: 3px"),
        (
            "QToolButton#dockButton",
            f"background: transparent; border: none; color: {t.text_dim}; "
            f"padding: 0px; border-radius: {min(radius, 4)}px; font-size: {m.font_pt}pt",
        ),
        ("QToolButton#dockButton:hover", f"background: {t.raised}; color: {t.text}"),
        ("QToolButton#dockButton:pressed", f"background: {t.accent}; color: {s.on_accent}"),
        ("QScrollArea", f"background: {t.panel}; border: none"),
        ("QScrollArea > QWidget > QWidget", f"background: {t.panel}"),
        ("QToolBar", f"background: {t.panel}; border: none; spacing: {m.spacing}px; padding: 4px"),
        ("QToolBar::separator", f"background: {t.border}; width: 1px; margin: 4px 6px"),
        ("QToolBar::handle", "width: 0px; image: none"),
    ]


def _button_rules(t: Theme) -> Rules:
    s = t.style
    r = s.control_radius
    face = _cap(t, t.raised)
    hover = _cap(t, _shade(t.raised, 112 if not _is_light(t) else 97))
    pressed = _shade(t.raised, 85 if not _is_light(t) else 94)
    edge = f"border-top-color: {_shade(t.raised, 140)}" if s.bevel else f"border-color: {t.border}"
    return [
        (
            "QToolButton",
            "background: transparent; border: 1px solid transparent; "
            f"border-radius: {r}px; padding: 3px 7px; color: {t.text}",
        ),
        ("QToolButton:hover", f"background: {t.raised}; border-color: {t.border}"),
        ("QToolButton:pressed", f"background: {pressed}"),
        (
            "QToolButton:checked",
            f"background: {_mix(t.raised, t.accent, 0.18)}; border-color: {t.accent}; "
            f"color: {t.accent}",
        ),
        ("QToolButton:disabled", f"color: {_mix(t.text_dim, t.window, 0.35)}"),
        ("QToolButton::menu-indicator", "image: none; width: 0px"),
        (
            "QPushButton",
            f"background: {face}; border: 1px solid {t.border}; {edge}; "
            f"border-radius: {r}px; padding: 4px 13px; color: {t.text}",
        ),
        ("QPushButton:hover", f"background: {hover}; border-color: {t.accent}"),
        ("QPushButton:pressed", f"background: {pressed}"),
        (
            "QPushButton:checked",
            f"background: {t.accent}; border-color: {t.accent}; color: {s.on_accent}",
        ),
        ("QPushButton:default", f"border-color: {t.accent}"),
        ("QPushButton:disabled", f"color: {t.text_dim}; background: {t.panel}"),
        ("QPushButton:flat", "background: transparent; border: none"),
    ]


def _toggle_rules(t: Theme) -> Rules:
    """StepButtons: mute, solo, bypass. Lit like a button on a console."""
    s = t.style
    r = min(s.control_radius, 5)
    mute, solo = t.roles["meter_hot"], t.roles["session_playing"]
    off_text = t.text if _is_light(t) else t.text_dim
    return [
        (
            'QToolButton[toggle="true"]',
            f"padding: 0px; border: 1px solid {t.border}; background: {_cap(t, t.raised)}; "
            f"color: {off_text}; font-weight: bold; border-radius: {r}px",
        ),
        ('QToolButton[toggle="true"]:hover', f"border-color: {t.accent}; color: {t.text}"),
        (
            'QToolButton[toggle="true"]:checked',
            f"background: {t.accent}; border-color: {t.accent}; color: {s.on_accent}",
        ),
        (
            'QToolButton[kind="mute"]:checked',
            f"background: {mute}; border-color: {mute}; color: {s.on_accent}",
        ),
        (
            'QToolButton[kind="solo"]:checked',
            f"background: {solo}; border-color: {solo}; color: {s.on_accent}",
        ),
    ]


def _field_rules(t: Theme) -> Rules:
    s = t.style
    r = s.control_radius
    well = _shade(t.window, 92) if not _is_light(t) else t.raised
    down, up = _icon(t, "down", t.text_dim), _icon(t, "up", t.text_dim)
    fields = "QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit, QDateEdit, QTimeEdit"
    spins = "QSpinBox, QDoubleSpinBox"
    return [
        (
            fields,
            f"background: {well}; border: 1px solid {t.border}; border-radius: {r}px; "
            f"padding: 3px 7px; color: {t.text}; selection-background-color: {t.accent}; "
            f"selection-color: {s.on_accent}",
        ),
        (
            "QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QLineEdit:hover",
            f"border-color: {_mix(t.border, t.accent, 0.5)}",
        ),
        (
            "QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus",
            f"border-color: {t.accent}",
        ),
        (f"{fields}:disabled".replace(", ", ":disabled, "), f"color: {t.text_dim}"),
        ("QComboBox", f"padding-right: 22px; background: {_cap(t, t.raised)}"),
        ("QComboBox:editable", f"background: {well}"),
        (
            "QComboBox::drop-down",
            "subcontrol-origin: padding; subcontrol-position: center right; width: 20px; "
            "border: none; background: transparent",
        ),
        ("QComboBox::down-arrow", f"image: {down}; width: 10px; height: 10px"),
        ("QComboBox::down-arrow:on", f"image: {up}"),
        (
            "QComboBox QAbstractItemView",
            f"background: {t.raised}; border: 1px solid {t.border}; outline: none; "
            f"selection-background-color: {t.accent}; selection-color: {s.on_accent}; "
            "padding: 3px",
        ),
        (spins, "padding-right: 18px"),
        (
            "QSpinBox::up-button, QDoubleSpinBox::up-button",
            "subcontrol-origin: border; subcontrol-position: top right; width: 16px; "
            "border: none; background: transparent; margin-top: 1px",
        ),
        (
            "QSpinBox::down-button, QDoubleSpinBox::down-button",
            "subcontrol-origin: border; subcontrol-position: bottom right; width: 16px; "
            "border: none; background: transparent; margin-bottom: 1px",
        ),
        (
            "QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, "
            "QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover",
            f"background: {t.raised}",
        ),
        ("QSpinBox::up-arrow, QDoubleSpinBox::up-arrow", f"image: {up}; width: 8px; height: 8px"),
        (
            "QSpinBox::down-arrow, QDoubleSpinBox::down-arrow",
            f"image: {down}; width: 8px; height: 8px",
        ),
        (
            "QPlainTextEdit, QTextEdit, QTextBrowser",
            f"background: {well}; border: 1px solid {t.border}; border-radius: {s.radius}px; "
            f"selection-background-color: {_mix(t.window, t.accent, 0.45)}; "
            f"selection-color: {t.text}",
        ),
    ]


def _menu_rules(t: Theme) -> Rules:
    s = t.style
    frame = s.frame or t.window
    return [
        ("QMenuBar", f"background: {frame}; padding: 2px 4px; border: none"),
        (
            "QMenuBar::item",
            f"background: transparent; padding: 4px 10px; border-radius: {s.control_radius}px",
        ),
        ("QMenuBar::item:selected", f"background: {t.raised}; color: {t.text}"),
        ("QMenuBar::item:pressed", f"background: {t.accent}; color: {s.on_accent}"),
        (
            "QMenu",
            f"background: {t.raised}; border: 1px solid {t.border}; padding: 5px; "
            f"border-radius: {min(s.radius, 8)}px",
        ),
        (
            "QMenu::item",
            f"background: transparent; padding: 5px 26px 5px 22px; "
            f"border-radius: {min(s.control_radius, 6)}px",
        ),
        ("QMenu::item:selected", f"background: {t.accent}; color: {s.on_accent}"),
        ("QMenu::item:disabled", f"color: {t.text_dim}"),
        ("QMenu::separator", f"height: 1px; background: {t.border}; margin: 4px 8px"),
        ("QMenu::indicator", "width: 12px; height: 12px; left: 5px"),
        ("QMenu::indicator:checked", f"image: {_icon(t, 'check', t.accent, 2.2)}"),
        ("QMenu::right-arrow", f"image: {_icon(t, 'right', t.text_dim)}; width: 9px"),
    ]


def _tab_rules(t: Theme) -> Rules:
    s, m = t.style, t.metrics
    common: Rules = [
        ("QTabWidget::pane", f"border: none; border-top: 1px solid {t.border}; top: -1px"),
        ("QTabWidget::tab-bar", "left: 6px"),
        ("QTabBar", "background: transparent; qproperty-drawBase: 0"),
        ("QTabBar::scroller", "width: 18px"),
        ("QTabBar QToolButton", f"background: {t.panel}; border: none"),
        ("QTabBar::close-button", "subcontrol-position: right"),
    ]
    r = s.control_radius
    tab = "QTabBar::tab"
    if s.tabs == "pill":
        variant: Rules = [
            (
                tab,
                f"background: transparent; color: {t.text_dim}; border: none; "
                f"padding: 4px 12px; margin: 3px 2px; border-radius: {r}px",
            ),
            (f"{tab}:hover", f"background: {t.raised}; color: {t.text}"),
            (
                f"{tab}:selected",
                f"background: {_mix(t.raised, t.accent, 0.22)}; color: {t.text}",
            ),
        ]
    elif s.tabs == "block":
        variant = [
            (
                tab,
                f"background: transparent; color: {t.text_dim}; padding: 4px 11px; "
                f"border: 1px solid {t.border}; margin-right: -1px; "
                f"font-family: '{heading_font(t)}'; font-size: {m.font_pt - 0.5}pt",
            ),
            (f"{tab}:hover", f"color: {t.text}; background: {t.raised}"),
            (
                f"{tab}:selected",
                f"background: {accent2(t)}; color: {t.raised}; border-color: {accent2(t)}",
            ),
        ]
    elif s.tabs == "box":
        variant = [
            (
                tab,
                f"background: {t.window}; color: {t.text_dim}; padding: 3px 10px; "
                f"border: 1px solid {t.border}; margin-right: 2px",
            ),
            (f"{tab}:hover", f"color: {t.text}; border-color: {t.text_dim}"),
            (
                f"{tab}:selected",
                f"background: {t.accent}; color: {s.on_accent}; border-color: {t.accent}",
            ),
        ]
    else:  # underline
        variant = [
            (
                tab,
                f"background: transparent; color: {t.text_dim}; padding: 5px 12px; "
                "border: none; border-bottom: 2px solid transparent",
            ),
            (f"{tab}:bottom", "border-bottom: none; border-top: 2px solid transparent"),
            (f"{tab}:hover", f"color: {t.text}"),
            (f"{tab}:selected", f"color: {t.text}; border-bottom-color: {t.accent}"),
            (f"{tab}:bottom:selected", f"border-top-color: {t.accent}"),
        ]
    return common + variant


def _scroll_rules(t: Theme) -> Rules:
    s = t.style
    size = 9 if s.radius < 6 else 10
    handle = _mix(t.border, t.text_dim, 0.35)
    r = 0 if s.radius == 0 else size // 2 - 1
    return [
        (
            "QScrollBar:vertical",
            f"background: transparent; width: {size}px; margin: 2px; border: none",
        ),
        (
            "QScrollBar:horizontal",
            f"background: transparent; height: {size}px; margin: 2px; border: none",
        ),
        (
            "QScrollBar::handle",
            f"background: {handle}; border-radius: {r}px; min-height: 24px; min-width: 24px",
        ),
        ("QScrollBar::handle:hover", f"background: {t.text_dim}"),
        ("QScrollBar::handle:pressed", f"background: {t.accent}"),
        ("QScrollBar::add-line, QScrollBar::sub-line", "width: 0px; height: 0px; border: none"),
        ("QScrollBar::add-page, QScrollBar::sub-page", "background: transparent"),
        ("QAbstractScrollArea::corner", "background: transparent"),
    ]


def _view_rules(t: Theme) -> Rules:
    s = t.style
    light = _is_light(t)
    pick = _mix(t.panel, t.accent, 0.18 if light else 0.28)
    hover = _mix(t.panel, t.text, 0.05)
    closed = _icon(t, "right", t.text_dim)
    opened = _icon(t, "down", t.text_dim)
    views = "QTreeView, QListView, QTableView"
    return [
        (
            views,
            f"background: {t.panel}; border: none; alternate-background-color: "
            f"{_mix(t.panel, t.window, 0.5)}; outline: none; "
            f"selection-background-color: {pick}; selection-color: {t.text}",
        ),
        ("QTreeView::item, QListView::item", "padding: 2px 2px; border: none"),
        ("QTreeView::item:hover, QListView::item:hover", f"background: {hover}"),
        (
            "QTreeView::item:selected, QListView::item:selected",
            f"background: {pick}; color: {t.text}",
        ),
        ("QTreeView::branch", "background: transparent"),
        ("QTreeView::branch:has-children:closed", f"image: {closed}"),
        ("QTreeView::branch:has-children:open", f"image: {opened}"),
        ("QTableView", f"gridline-color: {t.border}"),
        (
            "QHeaderView::section",
            f"background: {t.panel}; border: none; border-bottom: 1px solid {t.border}; "
            f"border-right: 1px solid {t.border}; padding: 4px 6px; color: {t.text_dim}",
        ),
        ("QHeaderView", f"background: {t.panel}; border: none"),
        ("QTableCornerButton::section", f"background: {t.panel}; border: none"),
        ("QListView#paletteList, QListWidget", f"border-radius: {s.radius}px"),
    ]


def _misc_rules(t: Theme) -> Rules:
    s = t.style
    r = min(s.control_radius, 4)
    check = _icon(t, "check", s.on_accent, 2.4)
    dot = _icon(t, "dot", s.on_accent)
    handle_r = 0 if s.radius == 0 else 7
    groove = _shade(t.window, 92) if not _is_light(t) else _shade(t.border, 108)
    return [
        ("QCheckBox, QRadioButton", "spacing: 7px; background: transparent"),
        (
            "QCheckBox::indicator, QRadioButton::indicator, QGroupBox::indicator",
            f"width: 13px; height: 13px; border: 1px solid {t.text_dim}; "
            f"background: {t.panel}; border-radius: {r}px",
        ),
        ("QRadioButton::indicator", "border-radius: 7px"),
        (
            "QCheckBox::indicator:hover, QRadioButton::indicator:hover",
            f"border-color: {t.accent}",
        ),
        (
            "QCheckBox::indicator:checked, QGroupBox::indicator:checked",
            f"background: {t.accent}; border-color: {t.accent}; image: {check}",
        ),
        (
            "QRadioButton::indicator:checked",
            f"background: {t.accent}; border-color: {t.accent}; image: {dot}",
        ),
        (
            "QSlider::groove:horizontal",
            f"height: 4px; background: {groove}; border-radius: {min(r, 2)}px",
        ),
        (
            "QSlider::groove:vertical",
            f"width: 4px; background: {groove}; border-radius: {min(r, 2)}px",
        ),
        ("QSlider::sub-page:horizontal", f"background: {t.accent}; border-radius: 2px"),
        ("QSlider::add-page:vertical", f"background: {t.accent}; border-radius: 2px"),
        (
            "QSlider::handle:horizontal, QSlider::handle:vertical",
            f"background: {_cap(t, _shade(t.raised, 130) if not _is_light(t) else t.raised)}; "
            f"border: 1px solid {t.text_dim}; width: 13px; height: 13px; "
            f"margin: -5px; border-radius: {handle_r}px",
        ),
        ("QSlider::handle:hover", f"border-color: {t.accent}"),
        (
            "QProgressBar",
            f"background: {groove}; border: none; border-radius: {r}px; text-align: center; "
            f"color: {t.text}; min-height: 12px",
        ),
        ("QProgressBar::chunk", f"background: {t.accent}; border-radius: {r}px"),
        (
            "QGroupBox",
            f"border: 1px solid {t.border}; border-radius: {s.radius}px; margin-top: 14px; "
            "padding: 8px 6px 6px 6px",
        ),
        (
            "QGroupBox::title",
            f"subcontrol-origin: margin; left: 9px; padding: 0 4px; color: {t.text_dim}; "
            f"font-family: '{heading_font(t)}'",
        ),
        ("QSplitter::handle", f"background: {t.border}"),
        ("QSplitter::handle:hover", f"background: {t.accent}"),
        ('QFrame[frameShape="4"], QFrame[frameShape="5"]', f"color: {t.border}"),
        ("QDialogButtonBox", "button-layout: 0"),
    ]


def _transport_rules(t: Theme) -> Rules:
    s, m = t.style, t.metrics
    back = s.display_back or t.window
    text = s.display_text or t.accent
    mono = mono_font(t)
    r = min(s.radius, 6)
    frame = s.frame or t.window
    return [
        (
            "QToolBar#transport",
            f"background: {t.panel}; border-bottom: 1px solid {t.border}; "
            f"padding: 5px 8px; spacing: {m.spacing + 1}px",
        ),
        ("QToolBar#transport QToolButton", f"padding: 4px {5 if s.mono_everywhere else 8}px"),
        ("QToolBar#transport QToolButton#transport-play", f"color: {t.accent}; font-weight: bold"),
        (
            "QToolBar#transport QToolButton#transport-rec:enabled, "
            "QToolBar#transport QToolButton#transport-perform",
            f"color: {t.danger}",
        ),
        (
            "QToolBar#transport QToolButton#transport-perform:checked",
            f"background: {t.danger}; border-color: {t.danger}; color: {s.on_accent}",
        ),
        (
            "QToolBar#transport QDoubleSpinBox",
            f"font-family: '{mono}'; font-size: {m.font_pt + 0.5}pt; min-width: 92px",
        ),
        (
            "QLabel#position",
            f"font-family: '{mono}'; font-size: {m.font_pt + (2 if s.mono_everywhere else 3)}pt; "
            f"color: {text}; "
            f"background: {back}; border: 1px solid {_mix(back, frame, 0.5)}; "
            f"border-radius: {r}px; padding: 3px 12px",
        ),
        (
            "QLabel#transport-rate",
            f"font-family: '{mono}'; color: {t.text_dim}; padding: 0 4px",
        ),
    ]


def classic(theme: Theme) -> str:
    """The original compact stylesheet: the dark and light themes."""
    m = theme.metrics
    t = theme
    box = f"background: {t.raised}; border: 1px solid {t.border}; border-radius: {m.radius}px"
    rules = [
        ("QWidget", f"background: {t.window}; color: {t.text}; font-size: {m.font_pt}pt"),
        ("QMainWindow::separator", f"background: {t.border}; width: 3px; height: 3px"),
        (
            "QDockWidget::title",
            f"background: {t.panel}; padding: 4px 8px; border-bottom: 1px solid {t.border}",
        ),
        ("QToolBar", f"background: {t.panel}; border: none; spacing: {m.spacing}px; padding: 3px"),
        (
            "QToolButton",
            "background: transparent; border: 1px solid transparent; "
            f"border-radius: {m.radius}px; padding: 3px 6px",
        ),
        ("QToolButton:hover", f"background: {t.raised}; border-color: {t.border}"),
        (
            "QToolButton:checked",
            f"background: {t.raised}; border-color: {t.accent}; color: {t.accent}",
        ),
        ("QToolButton:disabled", f"color: {t.text_dim}"),
        # Toggles (StepButton: mute, solo, bypass...): a visible box, no padding - at
        # 3px 6px an "M" was clipped to a "V" - and a filled, coloured "on" state.
        (
            'QToolButton[toggle="true"]',
            f"padding: 0px; border: 1px solid {t.border}; background: {t.raised}; "
            "font-weight: bold",
        ),
        (
            'QToolButton[toggle="true"]:checked',
            f"background: {t.accent}; border-color: {t.accent}; color: {t.window}",
        ),
        ("QLabel#columnHeader", f"color: {t.text_dim}; font-size: {m.font_pt - 1}pt"),
        ('QToolButton[kind="mute"]:checked', "background: #e0a040; border-color: #e0a040"),
        ('QToolButton[kind="solo"]:checked', "background: #5ec27a; border-color: #5ec27a"),
        ("QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit", f"{box}; padding: 2px 6px"),
        ("QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover", f"border-color: {t.accent}"),
        ("QMenuBar, QMenu", f"background: {t.panel}"),
        (
            "QMenu::item:selected, QMenuBar::item:selected",
            f"background: {t.raised}; color: {t.accent}",
        ),
        ("QStatusBar", f"background: {t.panel}; color: {t.text_dim}"),
        ("QTreeView", f"background: {t.panel}; border: none"),
        ("QTreeView::item:selected", f"background: {t.raised}; color: {t.accent}"),
        (
            "QHeaderView::section",
            f"background: {t.panel}; border: none; padding: 3px; color: {t.text_dim}",
        ),
        ("QPushButton", f"{box}; padding: 4px 12px"),
        ("QPushButton:hover", f"border-color: {t.accent}"),
        (
            "QLabel#position",
            f"font-family: Consolas, monospace; font-size: {m.font_pt + 2}pt; color: {t.accent}",
        ),
    ]
    return "\n".join(f"{selector} {{ {body}; }}" for selector, body in rules)
