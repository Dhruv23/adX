"""Where adX keeps its per-user files, on each platform (phase_20.md 4.8).

Every lookup of a per-user folder goes through here; `tools/lint.py rules` refuses a
`LOCALAPPDATA`/`APPDATA` read anywhere else. Plain Python, no Qt, so the build tools
can use it too.

| | Windows | macOS | other |
|---|---|---|---|
| data | %LOCALAPPDATA%/adX | ~/Library/Application Support/adX | ~/.local/share/adX |
| cache | %LOCALAPPDATA%/adX | ~/Library/Caches/adX | ~/.cache/adX |
| projects | ~/Documents/adX | ~/Music/adX | ~/adX |

The Windows folders are the ones adX has always used. The engine's own default
(`format::appDataDirectory`, the library store and the plugin cache) names the same
data folder.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _windows_local() -> Path | None:
    local = os.environ.get("LOCALAPPDATA")
    return Path(local) if local else None


def data_dir() -> Path:
    """adX's per-user data: libraries, presets, the plugin cache, the FM-1 cache."""
    if sys.platform == "win32" and (local := _windows_local()) is not None:
        return local / "adX"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "adX"
    return Path.home() / ".local" / "share" / "adX"


def cache_dir() -> Path:
    """Files adX can rebuild: audition renders, downloads."""
    if sys.platform == "win32" and (local := _windows_local()) is not None:
        return local / "adX"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "adX"
    return Path.home() / ".cache" / "adX"


def projects_dir() -> Path:
    """The default folder for new projects."""
    if sys.platform == "darwin":
        return Path.home() / "Music" / "adX"
    if sys.platform == "win32":
        return Path.home() / "Documents" / "adX"
    return Path.home() / "adX"
