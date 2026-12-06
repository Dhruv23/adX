"""The missing-plugin dialog (phase_21.md G4, the Windows half of A8).

A project names each hosted plugin by format, uid and the path it was found at. When a
project opens and one of them is neither scanned nor at its path, the owner is told
which, and what it stands in for. A plugin that is one of the free stand-ins gets a
"Fetch it" button that runs tools/fetch_free_plugins.py for it and rescans.

The project is never touched: the channel or slot keeps its plugin reference and its
state blob, so the plugin comes back as it was once it is installed.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from adx import fl_standins
from adx.engine_bridge import Plugins, Project

FETCH_SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "fetch_free_plugins.py"


def plugin_refs(project: Project) -> list[dict[str, str]]:
    """Every plugin the project hosts: where, format, uid, name and path."""
    refs = []
    for channel in project.channels_info():
        plugin = channel.get("plugin")
        if plugin and plugin.get("uid"):
            refs.append(
                {
                    "where": f"Channel {channel['name']}",
                    "format": str(channel["instrument"]),
                    "uid": str(plugin["uid"]),
                    "name": str(plugin.get("name") or plugin["uid"]),
                    "path": str(plugin.get("path") or ""),
                }
            )
    for insert in project.mixer_info()["inserts"]:
        for slot in insert.get("slots", []):
            plugin = slot.get("plugin")
            if plugin and plugin.get("uid"):
                refs.append(
                    {
                        "where": f"Insert {insert.get('name') or insert.get('id')}",
                        "format": str(slot["type"]),
                        "uid": str(plugin["uid"]),
                        "name": str(plugin.get("name") or plugin["uid"]),
                        "path": str(plugin.get("path") or ""),
                    }
                )
    return refs


def missing(project: Project, listing: list[dict[str, Any]] | None = None) -> list[dict[str, str]]:
    """The project's plugins that are neither in the scan cache nor at their saved path.
    One that is on disk but not scanned yet is not missing: the next scan finds it."""
    scanned = listing if listing is not None else Plugins.listing()
    known = {(str(d["format"]), str(d["uid"])) for d in scanned}
    out = []
    for ref in plugin_refs(project):
        if (ref["format"], ref["uid"]) in known:
            continue
        if ref["path"] and Path(ref["path"]).exists():
            continue
        out.append(ref)
    return out


def stand_in_id(name: str) -> str:
    """The manifest id of the free stand-in called ``name`` (or holding a member of that
    name), or ""."""
    for plugin in fl_standins.manifest().get("plugins", []):
        names = {
            str(plugin.get("name", "")),
            *plugin.get("aliases", []),
            *plugin.get("members", {}),
        }
        if name.lower() in {str(n).lower() for n in names}:
            return str(plugin["id"])
    return ""


def fetch(ids: list[str]) -> subprocess.CompletedProcess[str]:
    """Runs the fetch script for these stand-ins (no installer runs, no admin rights)."""
    command = [sys.executable, str(FETCH_SCRIPT)]
    for ident in ids:
        command += ["--only", ident]
    return subprocess.run(command, capture_output=True, text=True, check=False, timeout=1800)


class MissingPluginsDialog(QDialog):
    """Lists the missing plugins; "Fetch it" installs the stand-ins among them."""

    def __init__(self, refs: list[dict[str, str]], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("missing-plugins")
        self.setWindowTitle("Missing plugins")
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.refs = refs
        self.ids = sorted({i for i in (stand_in_id(r["name"]) for r in refs) if i})
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "These plugins are not installed. Their channels and slots keep their "
                "settings and play silence until the plugin is back."
            )
        )
        self.list = QTreeWidget()
        self.list.setObjectName("missing-plugins.list")
        self.list.setHeaderLabels(["Plugin", "Used on", "Format", "Stands in for"])
        for ref in refs:
            fl = ", ".join(fl_standins.fl_names({"name": ref["name"]}))
            self.list.addTopLevelItem(
                QTreeWidgetItem([ref["name"], ref["where"], ref["format"].upper(), fl])
            )
        layout.addWidget(self.list)
        self.status = QLabel()
        self.status.setObjectName("missing-plugins.status")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.fetch_button = QPushButton("Fetch it" if len(self.ids) == 1 else "Fetch them")
        self.fetch_button.setObjectName("missing-plugins.fetch")
        self.fetch_button.setEnabled(bool(self.ids))
        self.fetch_button.setToolTip(
            "Download and install the free stand-ins with tools/fetch_free_plugins.py"
            if self.ids
            else "None of these is one of adX's free stand-ins"
        )
        self.fetch_button.clicked.connect(self.fetch)
        buttons.addButton(self.fetch_button, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def fetch(self) -> bool:
        self.status.setText("Fetching " + ", ".join(self.ids) + "...")
        self.repaint()
        run = fetch(self.ids)
        if run.returncode != 0:
            self.status.setText(f"Fetch failed:\n{(run.stderr or run.stdout).strip()[-800:]}")
            return False
        Plugins.scan(None, force=False)
        self.status.setText("Installed and scanned. Reopen the project to load them.")
        self.fetch_button.setEnabled(False)
        return True


def portability_warnings(
    project: Project, inputs: list[str], platform: str = sys.platform
) -> list[str]:
    """What sounds or plays differently here than where the project was made
    (phase_20.md 4.11 4 and 6). The project itself is left as written."""
    found = []
    if platform != "win32":
        for channel in project.channels_info():
            if channel.get("instrument") == "gm" and channel.get("voicebank", "") in (
                "",
                "system:gm.dls",
            ):
                found.append(
                    f"Channel {channel['name']} uses Windows' GM bank; here it plays "
                    "GeneralUser GS and will sound different"
                )
    named = [r.get("device", "") for r in project.midi_routes()]
    named += [b.get("device", "") for b in project.midi_bindings()]
    for device in dict.fromkeys(d for d in named if d):
        if device not in inputs:
            found.append(f"MIDI input {device!r} is not connected; listening to any input")
    return found
