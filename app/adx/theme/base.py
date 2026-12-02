"""The theme types: role names, metrics, the look (Style) and the Theme itself.

Kept apart from tokens.py so the palettes and the stylesheet builder can import them
without importing each other.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtGui import QColor

#: engine/geometry/ColorPalette.h's roles, index for index. Copied rather than
#: imported so this module stays free of the engine; test_bridge_contract.py checks the
#: two lists agree.
ROLE_NAMES: tuple[str, ...] = (
    "background",
    "row_white",
    "row_black",
    "row_in_scale",
    "row_root",
    "grid_sub",
    "grid_beat",
    "grid_bar",
    "note",
    "note_selected",
    "note_muted",
    "ghost",
    "density",
    "lane",
    "lane_selected",
    "curve",
    "playhead",
    "wave_fill",
    "wave_pending",
    "selection_rect",
    "track_a",
    "track_b",
    "clip",
    "clip_selected",
    "clip_muted",
    "clip_header",
    "clip_preview",
    "automation_line",
    "automation_point",
    "automation_point_selected",
    "step_off",
    "step_on",
    "step_group",
    "step_velocity",
    "meter_back",
    "meter_rms",
    "meter_peak",
    "meter_hot",
    "meter_clip",
    "eq_curve",
    "analyzer_grid",
    "spectrum_fill",
    "spectrum_line",
    "spectrum_peak",
    "scope_left",
    "scope_right",
    "vector_trace",
    "correlation",
    "loudness",
    "particle_young",
    "particle_old",
    "session_empty",
    "session_stopped",
    "session_queued",
    "session_playing",
    "session_queued_stop",
    "session_recording",
    "session_progress",
)


@dataclass(frozen=True, slots=True)
class Metrics:
    """Sizes shared by widgets and QML."""

    spacing: int = 6
    radius: int = 4
    toolbar_icon: int = 18
    font_pt: float = 9.5
    keyboard_width: int = 56
    ruler_height: int = 22
    lane_height: int = 84


@dataclass(frozen=True, slots=True)
class Style:
    """How a theme looks beyond its colours: type, shapes and how controls are drawn.

    ``classic`` keeps the original compact stylesheet and Qt's own dock title bars
    (the dark and light themes). Every other theme gets the full stylesheet
    (theme/qss.py) and adX's own title bars.
    """

    classic: bool = True
    #: Font candidates, first installed wins.
    fonts: tuple[str, ...] = ("Segoe UI",)
    mono: tuple[str, ...] = ("Consolas",)
    #: Dock titles and section headings; empty means ``fonts``.
    heading: tuple[str, ...] = ()
    heading_upper: bool = False
    #: Letter spacing for headings, percent (100 is normal).
    heading_spacing: float = 100.0
    heading_weight: int = 600
    #: Text before every dock title ("// ", "> ").
    heading_prefix: str = ""
    #: The body font, whole application.
    mono_everywhere: bool = False
    radius: int = 4
    #: Buttons and fields; pill themes set this high.
    control_radius: int = 4
    #: Second accent, for gradients and the "on" half of two-tone controls.
    accent2: str = ""
    #: Text drawn on an accent fill.
    on_accent: str = "#000000"
    #: Buttons as lit hardware caps (a vertical gradient) rather than flat.
    bevel: bool = False
    #: box | underline | pill | block
    tabs: str = "box"
    #: arc | cap | ring | dot | segment
    knob: str = "arc"
    #: flat | pill | cap | line | block
    fader: str = "flat"
    #: solid | segments | gradient
    meter: str = "solid"
    #: Space between docks.
    gap: int = 3
    #: Window background behind the docks, when it differs from ``window``.
    frame: str = ""
    #: The transport's time readout: its own colours, like a little display.
    display_back: str = ""
    display_text: str = ""


@dataclass(frozen=True, slots=True)
class Theme:
    """A complete theme: chrome colours, role colours and metrics."""

    name: str
    window: str
    panel: str
    raised: str
    border: str
    text: str
    text_dim: str
    accent: str
    danger: str
    roles: dict[str, str]
    metrics: Metrics = field(default_factory=Metrics)
    #: The editor panel's colours, by engine token kind (engine/format/adx/Tokenize.h)
    #: and for diagnostics and the playing step (phase_7.md 4.6).
    syntax: dict[str, str] = field(default_factory=dict)
    style: Style = field(default_factory=Style)
    #: The name people see in menus and preferences.
    label: str = ""


def color(text: str) -> QColor:
    """A QColor from ``#rrggbb`` or ``#rrggbbaa`` (CSS order, not Qt's ``#aarrggbb``)."""
    if len(text) == 9:
        result = QColor(text[:7])
        result.setAlpha(int(text[7:9], 16))
        return result
    return QColor(text)


def accent2(theme: Theme) -> str:
    """The theme's second accent, or its accent."""
    return theme.style.accent2 or theme.accent
