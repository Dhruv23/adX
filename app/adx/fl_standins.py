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
def _table() -> dict[str, list[str]]:
    """Lower-case plugin name -> the FL plugins it stands in for."""
    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    table: dict[str, list[str]] = {}
    for entry in manifest.get("plugins", []):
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
    """"Sytrus → OctaSine" for a stand-in, the plain name otherwise."""
    names = fl_names(plugin)
    return f"{' / '.join(names)} → {plugin['name']}" if names else str(plugin["name"])
