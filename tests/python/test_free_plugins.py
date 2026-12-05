"""The free stand-ins for FL Studio's plugins (phase_21.md G3, G4, G7):
free_plugins_manifest_valid, the browser's search by FL name, and the fetch script's
pieces that need no network."""

from __future__ import annotations

import importlib.util
import json
import re
import types
import zipfile
from pathlib import Path
from typing import Any

import pytest

from adx.engine_bridge import Project

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "tools" / "free_plugins_manifest.json"
PLAN = ROOT / "plans" / "phase_21.md"


def _fetch_module() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(
        "fetch_free_plugins", ROOT / "tools" / "fetch_free_plugins.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _manifest() -> dict[str, Any]:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def _g3_rows() -> list[str]:
    """The FL plugin names in phase_21.md's G3 table, first column, split on commas and
    slashes ("Fruity Limiter / Maximus" is two)."""
    text = PLAN.read_text(encoding="utf-8")
    start = text.index("| FL plugin | Ed. |")
    rows = []
    for line in text[start:].splitlines()[2:]:
        if not line.startswith("|"):
            break
        cell = line.split("|")[1].strip()
        rows.append(cell)
    return rows


def test_free_plugins_manifest_valid() -> None:
    manifest = _manifest()
    assert manifest["version"] == 1
    ids = [p["id"] for p in manifest["plugins"]]
    assert len(ids) == len(set(ids)), "duplicate ids"
    for plugin in manifest["plugins"]:
        assert re.fullmatch(r"[a-z0-9-]+", plugin["id"]), plugin["id"]
        assert plugin["kind"] in ("instrument", "effect"), plugin["id"]
        assert plugin["source"] in ("url", "manual", "installed"), plugin["id"]
        assert plugin["license"], plugin["id"]
        assert plugin.get("replaces") or plugin.get("members"), plugin["id"]
        assert plugin.get("default_preset"), plugin["id"]
        if plugin["source"] == "url":
            assert plugin["url"].startswith("https://"), plugin["id"]
            assert re.fullmatch(r"[0-9a-f]{64}", plugin["sha256"]), f"{plugin['id']}: no hash"
            assert plugin["archive"] in ("zip", "msi", "inno", "nsis", "zip+nsis"), plugin["id"]
            assert plugin["pick"], plugin["id"]
            assert set(plugin["pick"]) <= {"vst2", "vst3", "clap"}, plugin["id"]
        if plugin["source"] == "manual":
            # Pending: the owner has not downloaded it yet, so there is no file to hash.
            if not plugin.get("pending"):
                assert re.fullmatch(r"[0-9a-f]{64}", plugin["sha256"]), f"{plugin['id']}: no hash"
            assert plugin["download_page"].startswith("https://"), plugin["id"]
            assert plugin["formats"], plugin["id"]
        if plugin["source"] == "installed":
            assert plugin["formats"], plugin["id"]

    # Every FL row of the G3 table has a stand-in or a named adX feature.
    covered = manifest["fl_rows"]
    known = set(ids)
    for row in _g3_rows():
        assert row in covered, f"G3 row {row!r} has no entry in fl_rows"
        target = covered[row]
        assert target, row
        for name in target:
            assert name in known or name.startswith("adx:") or name.startswith("none:"), (row, name)


def test_browser_finds_stand_ins_by_fl_name() -> None:
    from adx import fl_standins

    octasine = {"name": "OctaSine", "vendor": "Joakim Frostegard", "format": "clap"}
    vital = {"name": "Vital", "vendor": "Vital Audio", "format": "vst3"}
    other = {"name": "Something Else", "vendor": "Nobody", "format": "vst3"}
    assert "Sytrus" in fl_standins.fl_names(octasine)
    assert fl_standins.matches(octasine, "sytrus")
    assert fl_standins.matches(vital, "Harmor")
    assert not fl_standins.matches(other, "sytrus")
    assert fl_standins.matches(other, "")
    assert fl_standins.label(octasine).endswith("→ OctaSine")
    assert fl_standins.label(other) == "Something Else"
    # A member of a bundle stands in on its own.
    assert "Gross Beat" in fl_standins.fl_names({"name": "kHs Trance Gate"})


def test_browser_panel_search(qapp: object, monkeypatch: pytest.MonkeyPatch) -> None:
    from adx import engine_bridge
    from adx.panels.plugins.browser import PluginBrowserPanel
    from adx.selection import Selection
    from adx.session import Session

    listing = [
        {
            "name": "OctaSine",
            "vendor": "x",
            "format": "clap",
            "instrument": True,
            "uid": "a",
            "path": "a",
            "version": "",
            "editor": True,
            "latency": 0,
            "param_count": 1,
        },
        {
            "name": "Plain Comp",
            "vendor": "y",
            "format": "vst3",
            "instrument": False,
            "uid": "b",
            "path": "b",
            "version": "",
            "editor": True,
            "latency": 0,
            "param_count": 1,
        },
    ]
    monkeypatch.setattr(engine_bridge.Plugins, "listing", staticmethod(lambda: listing))
    monkeypatch.setattr(engine_bridge.Plugins, "scan_results", staticmethod(lambda: []))
    monkeypatch.setattr(engine_bridge.Plugins, "load_cache", staticmethod(lambda *a: True))
    panel = PluginBrowserPanel(Session(object()), Selection())  # type: ignore[arg-type]
    try:
        tops = [
            panel.plugins.topLevelItem(i).text(0) for i in range(panel.plugins.topLevelItemCount())
        ]
        assert tops == ["FL Studio stand-ins", "Instruments", "Effects"]
        assert "Sytrus" in panel.plugins.topLevelItem(0).child(0).text(0)
        panel.search.setText("Sytrus")
        tops = [
            panel.plugins.topLevelItem(i).text(0) for i in range(panel.plugins.topLevelItemCount())
        ]
        assert tops == ["FL Studio stand-ins", "Instruments"]
        assert panel.status.text().startswith("1 of 2")
        panel.search.setText("nothing like it")
        assert panel.plugins.topLevelItemCount() == 0
    finally:
        panel.deleteLater()


def test_fetch_picks_plugin_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fetch = _fetch_module()
    monkeypatch.setenv("ADX_FREE_PLUGINS_ROOT", str(tmp_path / "adx"))
    archive = tmp_path / "plugin.zip"
    vst2 = b"MZ" + b"\x00" * 100 + b"VSTPluginMain\x00"
    helper = b"MZ" + b"\x00" * 100 + b"SomethingElse\x00"
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("Thing/VST3/Thing.vst3/Contents/x86_64-win/Thing.vst3", b"MZ")
        zipped.writestr("Thing/CLAP/Thing.clap", b"MZ")
        zipped.writestr("Thing/VST2/Thing.dll", vst2)
        zipped.writestr("Thing/VST2/helper.dll", helper)
        zipped.writestr("Thing/readme.txt", b"hello")
    plugin = {
        "id": "thing",
        "archive": "zip",
        "pick": {"vst3": ["*/thing.vst3"], "clap": ["*.clap"], "vst2": ["*/vst2/*.dll"]},
    }
    placed = fetch.install(plugin, archive)
    root = tmp_path / "adx" / "Plugins"
    assert (root / "VST3" / "thing" / "Thing.vst3" / "Contents" / "x86_64-win").is_dir()
    assert (root / "CLAP" / "thing" / "Thing.clap").is_file()
    assert (root / "VST2" / "thing" / "Thing.dll").is_file()
    assert not (root / "VST2" / "thing" / "helper.dll").exists()
    assert len(placed) == 3
    assert fetch.present({**plugin, "source": "url"}) == {"vst3": True, "clap": True, "vst2": True}


def test_fetch_refuses_a_wrong_hash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fetch = _fetch_module()
    monkeypatch.setenv("ADX_FREE_PLUGINS_ROOT", str(tmp_path / "adx"))
    downloads = tmp_path / "adx" / "Downloads"
    downloads.mkdir(parents=True)
    (downloads / "x.zip").write_bytes(b"not what was pinned")
    plugin = {
        "id": "x",
        "source": "manual",
        "file": "x.zip",
        "sha256": "0" * 64,
        "download_page": "https://example.invalid",
    }
    with pytest.raises(RuntimeError, match=r"download x\.zip"):
        # A mismatch on a manual file: removed, and the owner is told where to get it.
        fetch.fetched(plugin, pin=False)


def _missing_project() -> Project:

    text = (ROOT / "tests" / "data" / "canonical" / "tests_golden_single_tone.adx").read_text(
        encoding="utf-8"
    )
    text = text.replace(
        "INSTRUMENT=additive",
        'INSTRUMENT=clap\nPLUGIN="org.octasine.OctaSine"\nPLUGIN_NAME="OctaSine"\n'
        'PLUGIN_PATH="C:/nowhere/OctaSine.clap"\nSTATE="base64:AAECAw=="',
    )
    project, _ = Project.loads(text)
    return project


def test_missing_plugin_dialog_offers_the_fetch(
    qapp: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    from adx import missing_plugins

    project = _missing_project()
    before = project.dumps()
    gone = missing_plugins.missing(project, listing=[])
    assert [(r["name"], r["format"]) for r in gone] == [("OctaSine", "clap")]
    # Scanned under its uid: not missing, wherever its file now is.
    assert (
        missing_plugins.missing(
            project, listing=[{"format": "clap", "uid": "org.octasine.OctaSine"}]
        )
        == []
    )
    assert missing_plugins.stand_in_id("OctaSine") == "octasine"
    assert missing_plugins.stand_in_id("kHs Trance Gate") == "kilohearts-essentials"

    ran: list[list[str]] = []

    class Done:
        returncode, stdout, stderr = 0, "", ""

    monkeypatch.setattr(missing_plugins, "fetch", lambda ids: ran.append(ids) or Done())
    monkeypatch.setattr(missing_plugins.Plugins, "scan", staticmethod(lambda *a, **k: 0))
    dialog = missing_plugins.MissingPluginsDialog(gone)
    try:
        assert dialog.fetch_button.isEnabled()
        assert "Sytrus" in dialog.list.topLevelItem(0).text(3)
        assert dialog.fetch()
        assert ran == [["octasine"]]
    finally:
        dialog.deleteLater()
    # The project and its state blob are untouched.
    assert project.dumps() == before
    assert 'STATE="base64:AAECAw=="' in before


def test_new_project_starts_on_the_3x_osc_stand_in() -> None:
    from adx import fl_standins
    from adx.engine_bridge import Project
    from adx.mainwindow import NEW_PROJECT

    surge = {"format": "vst3", "name": "Surge XT", "uid": "ABC", "path": "C:/p/Surge XT.vst3"}
    lines = fl_standins.new_project_instrument([surge, {**surge, "format": "clap", "uid": "s.x"}])
    assert lines.startswith("INSTRUMENT=clap\n")
    assert 'PLUGIN="s.x"' in lines
    text = NEW_PROJECT.replace("[CHANNEL Lead]\n", "[CHANNEL Lead]\n" + lines)
    project, diagnostics = Project.loads(text)
    assert not [d for d in diagnostics if d["severity"] == "error"]
    assert project.channels_info()[0]["plugin"]["name"] == "Surge XT"
    # Not installed: adX's own default, as before.
    assert fl_standins.new_project_instrument([]) == ""
