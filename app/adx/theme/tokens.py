"""Colour and metric tokens: defined once, used everywhere (phase_5.md 4.10).

Three consumers read these and nothing else defines a colour:

- the widget stylesheet (:func:`stylesheet`), for the Qt Widgets chrome;
- QML, through :func:`qml_palette` set as the ``adxTheme`` context property;
- the scene-graph items, through :func:`role_colors` - one colour per
  ``engine/geometry/ColorPalette.h`` role, resolved at upload. Switching theme
  recolours the piano roll without rebuilding a single vertex.

Painted widgets that are not handed a theme read :func:`active`, the one the main
window last switched to.
"""

from __future__ import annotations

from PySide6.QtGui import QColor

from adx.theme import qss
from adx.theme.base import ROLE_NAMES, Metrics, Style, Theme, accent2, color

__all__ = [
    "DARK",
    "LIGHT",
    "ROLE_NAMES",
    "THEMES",
    "Metrics",
    "Style",
    "Theme",
    "accent2",
    "active",
    "color",
    "qml_palette",
    "role_colors",
    "set_active",
    "stylesheet",
]

DARK = Theme(
    name="dark",
    label="Dark (classic)",
    window="#1b1d21",
    panel="#23262b",
    raised="#2d3137",
    border="#3a3f47",
    text="#e3e6ea",
    text_dim="#8e959f",
    accent="#5fb2f0",
    danger="#ff5a50",
    roles={
        "background": "#1e2024",
        "row_white": "#2c2f35",
        "row_black": "#24262b",
        "row_in_scale": "#323842",
        "row_root": "#3e4656",
        "grid_sub": "#383b42",
        "grid_beat": "#484c55",
        "grid_bar": "#696e7a",
        "note": "#60b2f0",
        "note_selected": "#ffc45c",
        "note_muted": "#606874",
        "ghost": "#8c96aa46",
        "density": "#60b2f0c8",
        "lane": "#60b2f0",
        "lane_selected": "#ffc45c",
        "curve": "#ff78a0",
        "playhead": "#ff5a50",
        "wave_fill": "#78c896",
        "wave_pending": "#78808c",
        "selection_rect": "#ffc45c3c",
        "track_a": "#22252a",
        "track_b": "#272a30",
        "clip": "#3f6f96",
        "clip_selected": "#c48a2a",
        "clip_muted": "#3d424a",
        "clip_header": "#5a93c0",
        "clip_preview": "#d8e8f6",
        "automation_line": "#ff78a0",
        "automation_point": "#ffd0dd",
        "automation_point_selected": "#ffc45c",
        "step_off": "#30343b",
        "step_on": "#60b2f0",
        "step_group": "#383c44",
        "step_velocity": "#a8d6fa",
        "meter_back": "#15171a",
        "meter_rms": "#3d9a64",
        "meter_peak": "#78c896",
        "meter_hot": "#e8c04a",
        "meter_clip": "#ff5a50",
        "eq_curve": "#ffc45c",
        "analyzer_grid": "#2e3440",
        "spectrum_fill": "#3b6ea866",
        "spectrum_line": "#7fb4ff",
        "spectrum_peak": "#ffc45c",
        "scope_left": "#7fb4ff",
        "scope_right": "#ff8fb1",
        "vector_trace": "#8ae0c0",
        "correlation": "#ffc45c",
        "loudness": "#7fd17f",
        "particle_young": "#a03cdc",
        "particle_old": "#3cdce6",
        "session_empty": "#23272e",
        "session_stopped": "#3a4150",
        "session_queued": "#c9922a",
        "session_playing": "#2fa85a",
        "session_queued_stop": "#c0532f",
        "session_recording": "#d23a3a",
        "session_progress": "#eef2f6",
    },
    syntax={
        "comment": "#6f7782",
        "section-bracket": "#5fb2f0",
        "section-type": "#5fb2f0",
        "section-name": "#ffc45c",
        "key": "#c792ea",
        "operator": "#8e959f",
        "number": "#f78c6c",
        "position": "#78c896",
        "note": "#82aaff",
        "string": "#c3e88d",
        "boolean": "#f78c6c",
        "reference": "#89ddff",
        "keyword": "#5fb2f0",
        "identifier": "#e3e6ea",
        "mini-step": "#ffcb6b",
        "mini-rest": "#6f7782",
        "mini-operator": "#89ddff",
        "mini-number": "#f78c6c",
        "mini-transform": "#c792ea",
        "error": "#ff5a50",
        "diag-error": "#ff5a50",
        "diag-warning": "#e8c04a",
        "diag-info": "#5fb2f0",
        "step-active": "#ffc45c55",
        "current-line": "#2a2e34",
        "gutter": "#1e2024",
        "gutter-text": "#5d636d",
    },
)

LIGHT = Theme(
    name="light",
    label="Light (classic)",
    window="#eef0f3",
    panel="#f7f8fa",
    raised="#ffffff",
    border="#c9ced6",
    text="#1d2026",
    text_dim="#5d6470",
    accent="#1f78c8",
    danger="#d23c32",
    roles={
        "background": "#f4f5f7",
        "row_white": "#fbfbfc",
        "row_black": "#e7e9ed",
        "row_in_scale": "#dfe8f4",
        "row_root": "#c9daf0",
        "grid_sub": "#e2e4e8",
        "grid_beat": "#cdd1d8",
        "grid_bar": "#9aa1ac",
        "note": "#1f78c8",
        "note_selected": "#e08a00",
        "note_muted": "#a8afb9",
        "ghost": "#5a647850",
        "density": "#1f78c8c8",
        "lane": "#1f78c8",
        "lane_selected": "#e08a00",
        "curve": "#d0306a",
        "playhead": "#d23c32",
        "wave_fill": "#2f9a5a",
        "wave_pending": "#9aa1ac",
        "selection_rect": "#e08a003c",
        "track_a": "#f4f5f7",
        "track_b": "#eceef2",
        "clip": "#8fbde3",
        "clip_selected": "#f0b85a",
        "clip_muted": "#c4c9d0",
        "clip_header": "#5d9ad0",
        "clip_preview": "#1d4f7c",
        "automation_line": "#d0306a",
        "automation_point": "#8a1a44",
        "automation_point_selected": "#e08a00",
        "step_off": "#dfe2e7",
        "step_on": "#1f78c8",
        "step_group": "#d2d6dd",
        "step_velocity": "#0f4f8a",
        "meter_back": "#d7dbe1",
        "meter_rms": "#2f9a5a",
        "meter_peak": "#56b97e",
        "meter_hot": "#d29e10",
        "meter_clip": "#d23c32",
        "eq_curve": "#e08a00",
        "analyzer_grid": "#d8dbe2",
        "spectrum_fill": "#2f6fd04d",
        "spectrum_line": "#1f5fbf",
        "spectrum_peak": "#e08a00",
        "scope_left": "#1f5fbf",
        "scope_right": "#c2185b",
        "vector_trace": "#1b8a64",
        "correlation": "#e08a00",
        "loudness": "#2e8b2e",
        "particle_young": "#7a1fb0",
        "particle_old": "#0f9aa5",
        "session_empty": "#e4e7ec",
        "session_stopped": "#b9c0cc",
        "session_queued": "#d99a1e",
        "session_playing": "#22914b",
        "session_queued_stop": "#c24a24",
        "session_recording": "#c62828",
        "session_progress": "#1d2330",
    },
    syntax={
        "comment": "#7a828d",
        "section-bracket": "#1f78c8",
        "section-type": "#1f78c8",
        "section-name": "#a3570b",
        "key": "#7a3e9d",
        "operator": "#5d6470",
        "number": "#b5470f",
        "position": "#2f7a4a",
        "note": "#2a4fb0",
        "string": "#4a7a12",
        "boolean": "#b5470f",
        "reference": "#0e7490",
        "keyword": "#1f78c8",
        "identifier": "#1d2026",
        "mini-step": "#9a6700",
        "mini-rest": "#7a828d",
        "mini-operator": "#0e7490",
        "mini-number": "#b5470f",
        "mini-transform": "#7a3e9d",
        "error": "#d23c32",
        "diag-error": "#d23c32",
        "diag-warning": "#b98a00",
        "diag-info": "#1f78c8",
        "step-active": "#e08a0044",
        "current-line": "#e8ecf2",
        "gutter": "#eceef2",
        "gutter-text": "#8a919c",
    },
)

from adx.theme.palettes import GRAPHITE, NOCTURNE, PAPER, PHOSPHOR  # noqa: E402

THEMES: dict[str, Theme] = {
    theme.name: theme for theme in (DARK, LIGHT, GRAPHITE, NOCTURNE, PAPER, PHOSPHOR)
}

_active: list[Theme] = [DARK]


def active() -> Theme:
    """The theme the window is showing."""
    return _active[0]


def set_active(theme: Theme) -> None:
    """Record the theme the window switched to."""
    _active[0] = theme


def role_colors(theme: Theme) -> list[QColor]:
    """One colour per scene-graph role, in role-index order."""
    return [color(theme.roles[name]) for name in ROLE_NAMES]


def qml_palette(theme: Theme) -> dict[str, str]:
    """The tokens QML reads, as the ``adxTheme`` context property."""
    return {
        "window": theme.window,
        "panel": theme.panel,
        "raised": theme.raised,
        "border": theme.border,
        "text": theme.text,
        "textDim": theme.text_dim,
        "accent": theme.accent,
        "danger": theme.danger,
        "noteSelected": theme.roles["note_selected"][:7],
    }


def stylesheet(theme: Theme) -> str:
    """The application stylesheet for the Widgets chrome."""
    return qss.stylesheet(theme)
