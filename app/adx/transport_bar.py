"""The transport bar: undo and redo, return to start, play, stop, record, loop, tempo,
position, metronome - and the performer's controls (phase_11.md 4.8): tap tempo, tempo
nudge (held: the rate moves while the button is down and returns exactly when let go),
and arming the performance recording.

Every button is one engine call; the position display reads the frame clock (one engine
call a frame, shared with the meters and the playhead) and never calls the engine
itself.

Record is Phase 8's (plans/phase_8.md). The metronome is the engine's click (P5-3,
closed in Phase 6): realtime only, mixed after the graph, never in a render.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QDoubleSpinBox, QLabel, QToolBar, QToolButton, QWidget

from adx.engine_bridge import PPQ


def format_position(ticks: int, numerator: int, denominator: int, seconds: float) -> str:
    """``bar:beat:tick`` (1-based bar and beat) and ``m:ss.mmm``."""
    beat = PPQ * 4 // max(1, denominator)
    bar = beat * max(1, numerator)
    bars, rest = divmod(max(0, ticks), bar)
    beats, sub = divmod(rest, beat)
    minutes, secs = divmod(max(0.0, seconds), 60.0)
    return f"{bars + 1:>3}:{beats + 1}:{sub:04d}   {int(minutes)}:{secs:06.3f}"


class TransportBar(QToolBar):
    """Emits requests; the main window turns them into engine calls and commands."""

    rewind_requested = Signal()
    play_requested = Signal()
    stop_requested = Signal()
    loop_toggled = Signal(bool)
    tempo_changed = Signal(float)
    metronome_toggled = Signal(bool)
    #: A tap of tap tempo.
    tap_requested = Signal()
    #: A nudge held (+1 faster, -1 slower) or let go (0).
    nudge_changed = Signal(int)
    #: The performance recording armed or disarmed.
    perform_record_toggled = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Transport", parent)
        self.setObjectName("transport")
        self.rewind_action = QAction("⇤ Start", self)
        self.rewind_action.setToolTip("Return the playhead to the start (Home)")
        self.rewind_action.triggered.connect(self.rewind_requested)
        self.play_action = QAction("▶ Play", self)
        self.play_action.setToolTip("Play / pause (Space)")
        self.play_action.triggered.connect(self.play_requested)
        self.stop_action = QAction("■ Stop", self)
        self.stop_action.setToolTip("Stop where it is (Ctrl+Space); ⇤ Start returns to the start")
        self.stop_action.triggered.connect(self.stop_requested)
        self.record_action = QAction("● Rec", self)
        self.record_action.setEnabled(False)
        self.record_action.setToolTip("Recording arrives in Phase 8 (plans/phase_8.md)")
        self.loop_action = QAction("⟲ Loop", self, checkable=True)
        self.loop_action.setToolTip("Loop the arrangement")
        self.loop_action.toggled.connect(self.loop_toggled)
        self.metronome_action = QAction("Metronome", self, checkable=True)
        self.metronome_action.setToolTip("A click on every beat while playing (never rendered)")
        self.metronome_action.toggled.connect(self.metronome_toggled)
        self._edit_separator = self.addSeparator()
        for action in (
            self.rewind_action,
            self.play_action,
            self.stop_action,
            self.record_action,
            self.loop_action,
        ):
            self.addAction(action)
        # Named so the designed themes can light play and record (theme/qss.py).
        for action, name in (
            (self.play_action, "transport-play"),
            (self.stop_action, "transport-stop"),
            (self.record_action, "transport-rec"),
            (self.loop_action, "transport-loop"),
        ):
            widget = self.widgetForAction(action)
            if widget is not None:
                widget.setObjectName(name)
        self.addSeparator()
        self.tempo = QDoubleSpinBox()
        self.tempo.setRange(1.0, 999.0)
        self.tempo.setDecimals(2)
        self.tempo.setSuffix(" bpm")
        self.tempo.setKeyboardTracking(False)
        self.tempo.valueChanged.connect(self._tempo_edited)
        # Focus only on a click, and hand it back once edited: a focused text field's
        # caret repaints every 500 ms, and in a window compositing Qt Quick views each
        # repaint is a full flush that costs a vsync - one dropped frame per blink, for
        # as long as the field keeps focus (phase_6.md §10).
        self.tempo.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.tempo.editingFinished.connect(self.tempo.clearFocus)
        self.addWidget(self.tempo)
        self.addAction(self.metronome_action)
        self.addSeparator()
        self.tap = QToolButton()
        self.tap.setObjectName("transport-tap")
        self.tap.setText("Tap")
        self.tap.setToolTip("Tap tempo: four taps set the tempo every clip runs at")
        self.tap.pressed.connect(self.tap_requested)
        self.nudge_down = QToolButton()
        self.nudge_down.setObjectName("transport-nudge-down")
        self.nudge_down.setText("◀◀")
        self.nudge_down.setToolTip("Hold to slow everything 4 %; it returns when let go")
        self.nudge_down.pressed.connect(lambda: self.nudge_changed.emit(-1))
        self.nudge_down.released.connect(lambda: self.nudge_changed.emit(0))
        self.nudge_up = QToolButton()
        self.nudge_up.setObjectName("transport-nudge-up")
        self.nudge_up.setText("▶▶")
        self.nudge_up.setToolTip("Hold to speed everything up 4 %; it returns when let go")
        self.nudge_up.pressed.connect(lambda: self.nudge_changed.emit(1))
        self.nudge_up.released.connect(lambda: self.nudge_changed.emit(0))
        self.rate = QLabel("x1.000")
        self.rate.setObjectName("transport-rate")
        self.rate.setToolTip("The master rate the session runs at")
        self.perform_action = QAction("● Perform", self, checkable=True)
        self.perform_action.setObjectName("transport-perform")
        self.perform_action.setToolTip(
            "Record the session performance; let go to write it into the arrangement"
        )
        self.perform_action.toggled.connect(self.perform_record_toggled)
        for widget in (self.tap, self.nudge_down, self.nudge_up, self.rate):
            self.addWidget(widget)
        self.addAction(self.perform_action)
        button = self.widgetForAction(self.perform_action)
        if button is not None:
            button.setObjectName("transport-perform")
        self.addSeparator()
        self.position = QLabel(format_position(0, 4, 4, 0.0))
        self.position.setObjectName("position")
        self.addWidget(self.position)
        self._quiet = False
        self.seconds_at: Callable[[int], float] | None = None
        self.meter = (4, 4)

    def add_edit_actions(self, undo: QAction, redo: QAction) -> None:
        """Undo and redo at the bar's left: the main window's actions themselves, so
        their keys, tooltips and enablement are the menu's."""
        undo.setIconText("↶ Undo")
        redo.setIconText("↷ Redo")
        self.insertActions(self._edit_separator, [undo, redo])

    def _tempo_edited(self, bpm: float) -> None:
        if not self._quiet:
            self.tempo_changed.emit(bpm)

    def set_tempo(self, bpm: float) -> None:
        """Show a tempo without emitting a change."""
        self._quiet = True
        self.tempo.setValue(bpm)
        self._quiet = False

    def show_rate(self, rate: float) -> None:
        """The session's master rate, as the performer last left it."""
        text = f"x{rate:.3f}"
        if self.rate.text() != text:
            self.rate.setText(text)

    def set_playing(self, playing: bool) -> None:
        """Flip the play button's label."""
        self.play_action.setText("❚❚ Pause" if playing else "▶ Play")

    def show_position(self, ticks: int, seconds: float) -> None:
        """The frame clock's position, formatted."""
        self.position.setText(format_position(ticks, self.meter[0], self.meter[1], seconds))
