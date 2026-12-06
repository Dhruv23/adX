"""Mac integration (phase_21.md A5): menu roles and Finder's file-open event."""

from __future__ import annotations

from unittest import mock

from PySide6.QtGui import QAction, QFileOpenEvent

from adx.actions import MENU_ROLES
from adx.application import FileOpenFilter


def test_menu_roles() -> None:
    assert MENU_ROLES["file.quit"] == QAction.MenuRole.QuitRole
    assert MENU_ROLES["file.preferences"] == QAction.MenuRole.PreferencesRole
    assert MENU_ROLES["help.about"] == QAction.MenuRole.AboutRole


def test_file_open_event_opens_project(qapp: object) -> None:
    window = mock.Mock()
    opener = FileOpenFilter.__new__(FileOpenFilter)
    opener.window = window
    assert FileOpenFilter.eventFilter(opener, mock.Mock(), QFileOpenEvent("/tmp/a.adx"))
    window.open_project.assert_called_once_with("/tmp/a.adx")
