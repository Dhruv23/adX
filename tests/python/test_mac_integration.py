"""Mac integration (phase_21.md A5): menu roles and Finder's file-open event."""

from __future__ import annotations

from unittest import mock

from PySide6.QtGui import QAction, QFileOpenEvent

from adx.actions import MENU_ROLES
from adx.application import AdxApplication


def test_menu_roles() -> None:
    assert MENU_ROLES["file.quit"] == QAction.MenuRole.QuitRole
    assert MENU_ROLES["file.preferences"] == QAction.MenuRole.PreferencesRole
    assert MENU_ROLES["help.about"] == QAction.MenuRole.AboutRole


def test_file_open_event_opens_project() -> None:
    window = mock.Mock()
    app = mock.Mock(window=window)
    assert AdxApplication.event(app, QFileOpenEvent("/tmp/a.adx"))
    window.open_project.assert_called_once_with("/tmp/a.adx")
