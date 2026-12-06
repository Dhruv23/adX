"""theme_fonts_resolve (phase_20.md 4.8): every theme's font stacks name a family this
machine has, on Windows from the stacks as written and on a Mac through the SF/Menlo
names pick_font adds after them."""

from __future__ import annotations

import sys

import pytest
from PySide6.QtGui import QFontDatabase

from adx.theme import qss
from adx.theme.tokens import THEMES


def test_theme_fonts_resolve(qapp: object) -> None:
    installed = set(QFontDatabase.families())
    if not installed:
        pytest.skip("no font database on this platform plugin")
    missing: list[str] = []
    for name, theme in THEMES.items():
        style = theme.style
        for role, stack in (
            ("fonts", style.fonts),
            ("mono", style.mono),
            ("heading", style.heading or style.fonts),
        ):
            if qss.pick_font(tuple(stack)) not in installed:
                missing.append(f"{name}.{role}: {stack}")
    assert not missing, missing


def test_mac_equivalents_follow_the_windows_names() -> None:
    """The Mac names come after the Windows ones, so Windows picks exactly as before."""
    assert qss._mac_equivalents(("Cascadia Mono", "Consolas")) == ("SF Mono", "Menlo")
    assert qss._mac_equivalents(("Bahnschrift SemiBold", "Segoe UI"))[0] == "SF Pro Display"
    assert qss._mac_equivalents(("Segoe UI",))[0] == "SF Pro Text"
    if sys.platform == "win32":
        qss._pick_installed.cache_clear()
        assert qss.pick_font(("Segoe UI",)) == "Segoe UI"
