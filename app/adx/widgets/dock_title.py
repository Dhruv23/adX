"""A dock's title bar for the designed themes: a mark, the title in the theme's heading
type, and flat float and close buttons in place of Qt's stock ones.

Dragging and double-clicking still move and float the dock: the bar does not take
those mouse events, so QDockWidget handles them as it does on its own bar.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QDockWidget, QHBoxLayout, QLabel, QToolButton, QWidget

from adx.theme.base import Theme

#: The mark before the title, by the theme's tab style: (width, height, shape).
_MARKS = {
    "underline": (3, 12, "bar"),
    "pill": (7, 7, "dot"),
    "block": (7, 7, "square"),
}


class DockTitleBar(QWidget):
    """Installed with ``dock.setTitleBarWidget``; follows the dock's title and features."""

    def __init__(self, dock: QDockWidget, theme: Theme) -> None:
        super().__init__(dock)
        self.setObjectName("dockTitleBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.dock = dock
        self.theme = theme
        layout = QHBoxLayout(self)
        layout.setContentsMargins(9, 4, 4, 4)
        layout.setSpacing(7)
        self.mark = QLabel()
        self.mark.setObjectName("dockMark")
        self.label = QLabel()
        self.label.setObjectName("dockTitle")
        self.float_button = self._button("❐", "Float or dock this panel")
        self.float_button.clicked.connect(lambda: dock.setFloating(not dock.isFloating()))
        self.close_button = self._button("✕", "Close this panel (View menu brings it back)")
        self.close_button.clicked.connect(dock.close)
        layout.addWidget(self.mark, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.label, 1)
        layout.addWidget(self.float_button)
        layout.addWidget(self.close_button)
        dock.windowTitleChanged.connect(self._retitle)
        dock.featuresChanged.connect(self._show_buttons)
        self.apply_theme(theme)
        self._show_buttons()

    def _button(self, text: str, tip: str) -> QToolButton:
        button = QToolButton()
        button.setObjectName("dockButton")
        button.setText(text)
        button.setToolTip(tip)
        button.setFixedSize(20, 20)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setAutoRaise(True)
        return button

    def apply_theme(self, theme: Theme) -> None:
        """Mark shape, heading case and spacing from the theme."""
        self.theme = theme
        style = theme.style
        mark = _MARKS.get(style.tabs)
        self.mark.setVisible(mark is not None)
        if mark is not None:
            width, height, shape = mark
            self.mark.setFixedSize(width, height)
            self.mark.setProperty("shape", shape)
            self.mark.style().unpolish(self.mark)
            self.mark.style().polish(self.mark)
        font = QFont(self.label.font())
        font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, style.heading_spacing)
        font.setCapitalization(
            QFont.Capitalization.AllUppercase
            if style.heading_upper
            else QFont.Capitalization.MixedCase
        )
        self.label.setFont(font)
        self._retitle(self.dock.windowTitle())

    def _retitle(self, title: str) -> None:
        self.label.setText(self.theme.style.heading_prefix + title)

    def _show_buttons(self) -> None:
        features = self.dock.features()
        self.float_button.setVisible(
            bool(features & QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        )
        self.close_button.setVisible(
            bool(features & QDockWidget.DockWidgetFeature.DockWidgetClosable)
        )
