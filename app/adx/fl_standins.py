"""Which free plugin stands in for which FL Studio plugin (phase_21.md G3, G4).

The table lives in tools/free_plugins_manifest.json, beside the script that installs the
plugins. The browser uses it to label a plugin with the FL names it stands in for and to
find it by them: typing "Sytrus" finds OctaSine.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

MANIFEST = Path(__file__).resolve().parents[2] / "tools" / "free_plugins_manifest.json"


@cache
def manifest() -> dict[str, Any]:
    """tools/free_plugins_manifest.json, or an empty one when it cannot be read."""
    try:
        return dict(json.loads(MANIFEST.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


@cache
def _table() -> dict[str, list[str]]:
    """Lower-case plugin name -> the FL plugins it stands in for."""
    table: dict[str, list[str]] = {}
    for entry in manifest().get("plugins", []):
        names = [entry["name"], *entry.get("aliases", [])]
        for name in names:
            table.setdefault(name.lower(), []).extend(entry.get("replaces", []))
        for member, replaces in entry.get("members", {}).items():
            table.setdefault(member.lower(), []).extend(replaces)
    return {k: sorted(set(v)) for k, v in table.items()}


def fl_names(plugin: dict[str, Any]) -> list[str]:
    """The FL plugins `plugin` (a Plugins.listing() entry) stands in for, if any."""
    return _table().get(str(plugin.get("name", "")).lower(), [])


def matches(plugin: dict[str, Any], query: str) -> bool:
    """True when `query` is in the plugin's name, vendor or any FL name it stands in for."""
    needle = query.strip().lower()
    if not needle:
        return True
    haystack = [str(plugin.get("name", "")), str(plugin.get("vendor", "")), *fl_names(plugin)]
    return any(needle in text.lower() for text in haystack)


def label(plugin: dict[str, Any]) -> str:
    """ "Sytrus → OctaSine" for a stand-in, the plain name otherwise."""
    names = fl_names(plugin)
    return f"{' / '.join(names)} → {plugin['name']}" if names else str(plugin["name"])


#: The instrument a new project's first channel starts on: FL Studio's own new project
#: opens on 3x Osc, and its stand-in is Surge XT (phase_21.md G4).
NEW_PROJECT_STAND_IN = "Surge XT"


def new_project_instrument(listing: list[dict[str, Any]]) -> str:
    """The INSTRUMENT/PLUGIN lines for a new project's channel: the 3x Osc stand-in when
    it is scanned (CLAP first, then VST3), else "" for adX's built-in default."""
    for fmt in ("clap", "vst3", "vst2"):
        for entry in listing:
            if entry.get("format") == fmt and entry.get("name") == NEW_PROJECT_STAND_IN:
                path = str(entry["path"]).replace("\\", "/")
                return (
                    f"INSTRUMENT={fmt}\n"
                    f'PLUGIN="{entry["uid"]}"\n'
                    f'PLUGIN_NAME="{entry["name"]}"\n'
                    f'PLUGIN_PATH="{path}"\n'
                )
    return ""
