"""The default voicebank (phase_19.md 6).

A Voice preset holds settings only - never a bank, whose licence usually forbids
redistribution - so a preset applied to a channel with no voicebank is silent, and the
engine says so once (ADX3008). With the preference set, the bank is put on the channel in
the same undo step and the diagnostic is dropped. A preset never names a bank by path.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from adx.engine_bridge import Project

MISSING = "ADX3008"
NEEDS_A_BANK = "needs a voicebank"


def default_voicebank() -> str:
    """The preference, or "" when it is unset or its folder is gone."""
    try:
        from PySide6.QtCore import QSettings

        from adx.preferences import Preferences

        folder = Preferences.load(QSettings()).default_voicebank
    except Exception:
        return ""
    return folder if folder and Path(folder).is_dir() else ""


def is_voice_preset(path: str) -> bool:
    try:
        head = Path(path).read_text(encoding="utf-8").split("[PARAMS]", 1)[0]
    except OSError:
        return False
    return any(line.strip() == "TYPE=voice" for line in head.splitlines())


def apply_preset(
    project: Project,
    channel: int,
    path: str,
    execute: Callable[..., object] | None = None,
    bank: str | None = None,
) -> list[dict[str, Any]]:
    """`project.apply_preset`, then the default voicebank on a Voice preset that left
    the channel without one. `execute(name, *args)` runs a command (the session's
    build_and_execute; the project's own when None). Returns the diagnostics left."""
    from adx import engine_bridge

    diagnostics = list(project.apply_preset(channel, path))
    if not any(d.get("code") == MISSING for d in diagnostics):
        return diagnostics
    folder = default_voicebank() if bank is None else bank
    if not folder:
        return diagnostics
    if execute is not None:
        execute("SetVoicebank", channel, folder)
    else:
        project.apply(engine_bridge.commands.build("SetVoicebank", channel, folder))
    return [d for d in diagnostics if d.get("code") != MISSING]
