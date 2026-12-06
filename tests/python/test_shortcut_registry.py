"""test_no_unregistered_shortcuts (P11.6-1): every key the app binds is a registry action.

The piano roll once set keys of its own, outside the action registry, so the shortcut
page could not show or remap them and two of them collided unseen (phase_11.6.md §7).
This opens every panel and walks every widget's QActions and QShortcuts: each one with
a key must be the registry's own action for its id.
"""

from __future__ import annotations

import pathlib

from PySide6.QtCore import QSettings
from PySide6.QtGui import QAction, QShortcut
from PySide6.QtWidgets import QApplication, QDockWidget

from adx.application import create
from conftest import dispose


def test_no_unregistered_shortcuts(quick: None, tmp_path: pathlib.Path) -> None:
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    _app, window = create(null_audio=True, settings=settings)
    try:
        window.new_project()
        for dock in window.findChildren(QDockWidget):
            dock.show()
        QApplication.processEvents()
        registry = window.registry
        known = {spec.id for spec in registry.specs()}
        stray: list[str] = []
        seen: set[int] = set()
        for widget in QApplication.allWidgets():
            for action in [*widget.actions(), *widget.findChildren(QAction)]:
                if id(action) in seen or not [k for k in action.shortcuts() if not k.isEmpty()]:
                    continue
                seen.add(id(action))
                name = action.objectName()
                if name not in known or registry.action(name) is not action:
                    keys = ", ".join(k.toString() for k in action.shortcuts())
                    owner = type(widget).__name__
                    stray.append(f"QAction {action.text()!r} ({keys}) on {owner}")
            for shortcut in widget.findChildren(QShortcut):
                if id(shortcut) in seen or shortcut.key().isEmpty():
                    continue
                seen.add(id(shortcut))
                stray.append(f"QShortcut {shortcut.key().toString()} on {type(widget).__name__}")
        assert len(seen) > 20, "the walk found almost nothing: is the registry bound?"
        assert not stray, stray
    finally:
        window.clock.stop()
        window.engine.stop()
        window.saved_revision = window.project.revision() if window.project else 0
        window.close()
        dispose(window)
