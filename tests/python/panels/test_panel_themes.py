"""The designed themes: their own title bars, every control face, a complete sheet."""

from __future__ import annotations

from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication, QDockWidget

from adx.mainwindow import MainWindow
from adx.theme import qss
from adx.theme.tokens import THEMES, active
from adx.widgets import faces
from adx.widgets.dock_title import DockTitleBar
from adx.widgets.knob import Knob

DESIGNED = [theme for theme in THEMES.values() if not theme.style.classic]


def test_there_are_four_designed_themes() -> None:
    assert {theme.name for theme in DESIGNED} == {"graphite", "nocturne", "paper", "phosphor"}
    assert all(theme.label for theme in THEMES.values())


def test_designed_themes_dress_and_undress_the_docks(studio: MainWindow) -> None:
    docks = studio.findChildren(QDockWidget)
    studio.set_theme_name("paper")
    assert active().name == "paper"
    bars = [dock.titleBarWidget() for dock in docks]
    assert all(isinstance(bar, DockTitleBar) for bar in bars)
    bar = studio.mixer.titleBarWidget()
    assert isinstance(bar, DockTitleBar)
    assert bar.label.text() == studio.mixer.windowTitle()
    studio.set_theme_name("phosphor")
    assert studio.mixer.titleBarWidget() is bar
    assert bar.label.text() == "> " + studio.mixer.windowTitle()
    studio.set_theme_name("dark")
    QApplication.processEvents()
    assert all(not isinstance(dock.titleBarWidget(), DockTitleBar) for dock in docks)


def test_title_bar_buttons_float_and_close(studio: MainWindow) -> None:
    studio.show()
    studio.set_theme_name("graphite")
    bar = studio.history.titleBarWidget()
    assert isinstance(bar, DockTitleBar)
    bar.float_button.click()
    assert studio.history.isFloating()
    bar.float_button.click()
    assert not studio.history.isFloating()
    bar.close_button.click()
    assert not studio.history.isVisible()
    studio.set_theme_name("dark")


def test_painted_controls_follow_the_switch(studio: MainWindow) -> None:
    knobs = studio.findChildren(Knob)
    assert knobs
    studio.set_theme_name("nocturne")
    assert all(knob._theme is THEMES["nocturne"] for knob in knobs)
    studio.set_theme_name("dark")


def test_every_face_paints() -> None:
    image = QImage(80, 160, QImage.Format.Format_ARGB32)
    for theme in THEMES.values():
        painter = QPainter(image)
        for fraction in (0.0, 0.37, 1.0):
            faces.paint_knob(painter, theme, QRectF(4, 4, 40, 40), fraction)
            faces.paint_fader(painter, theme, 40, 6, 140, fraction, 30)
            faces.paint_meter_bar(painter, theme, QRectF(2, 2, 8, 150), fraction, -1.0, fraction)
        painter.end()


def test_designed_sheets_cover_the_stock_controls() -> None:
    for theme in DESIGNED:
        sheet = qss.stylesheet(theme)
        for selector in (
            "QTabBar::tab",
            "QScrollBar::handle",
            "QCheckBox::indicator:checked",
            "QComboBox::down-arrow",
            "QLabel#dockTitle",
            "QLabel#position",
        ):
            assert selector in sheet, (theme.name, selector)
        assert sheet.count("{") == sheet.count("}")
