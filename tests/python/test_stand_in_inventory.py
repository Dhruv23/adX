"""stand_in_inventory (phase_21.md G4): every free stand-in that is installed on this
machine loads, makes sound from its default state (an instrument from a C4, an effect
from a tone through it), and its state saves and reloads bit for bit.

Local only (marker freeplugins): the plugins come from tools/fetch_free_plugins.py and
the owner's own installs, which CI does not have. A stand-in that is not installed is
skipped, not failed; `fetch_free_plugins.py --status` says what is missing.
"""

from __future__ import annotations

import base64
import importlib.util
import io
import json
import pathlib
import re
import sys
import types
import zipfile
from typing import Any

import pytest

from adx import engine_bridge
from adx.engine_bridge import Engine, Plugins, Project

ROOT = pathlib.Path(__file__).resolve().parents[2]
PRESETS = ("windows-x64-release", "windows-x64-relwithdebinfo", "windows-x64-debug")

pytestmark = [
    pytest.mark.freeplugins,
    pytest.mark.skipif(sys.platform != "win32", reason="the stand-ins are Windows builds"),
]

#: Formats in the order a stand-in is tried: the first one it ships in is checked.
ORDER = ("clap", "vst3", "vst2")


def _fetch() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(
        "fetch_free_plugins", ROOT / "tools" / "fetch_free_plugins.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FETCH = _fetch()
MANIFEST = FETCH.load()


def _roots(plugin: dict[str, Any]) -> dict[str, pathlib.Path]:
    if plugin["source"] == "url":
        return {
            fmt: FETCH.plugins_dir() / FETCH.FORMAT_DIRS[fmt] / plugin["id"]
            for fmt in plugin["pick"]
        }
    return {fmt: FETCH.expand(path) for fmt, path in plugin.get("formats", {}).items()}


def _params() -> list[Any]:
    return [pytest.param(p, id=p["id"]) for p in MANIFEST["plugins"] if not p.get("pending")]


@pytest.fixture(scope="module")
def scanned(tmp_path_factory: pytest.TempPathFactory) -> list[dict[str, Any]]:
    if not Plugins.available():
        for preset in PRESETS:
            host = ROOT / "build" / preset / "engine" / "plugin" / "adx_plugin_host.exe"
            if host.exists():
                Plugins.set_host(str(host))
                break
        else:
            pytest.skip("no adx_plugin_host.exe")
    ok, error = Plugins.load_cache(str(tmp_path_factory.mktemp("cache") / "cache.json"))
    assert ok, error
    folders = sorted(
        {
            str(root if root.is_dir() else root.parent)
            for plugin in MANIFEST["plugins"]
            for root in _roots(plugin).values()
            if root.exists()
        }
    )
    Plugins.scan(folders, force=True)
    return list(Plugins.listing())


def _under(path: str, root: pathlib.Path) -> bool:
    found = pathlib.Path(path).resolve()
    root = root.resolve()
    return found == root or root in found.parents


def _project_text(entry: dict[str, Any]) -> str:
    path = str(entry["path"]).replace("\\", "/")
    fmt, uid, name = entry["format"], entry["uid"], str(entry["name"]).replace('"', "'")
    if entry["instrument"]:
        channel = (
            f'[CHANNEL Stand-in]\nINSTRUMENT={fmt}\nPLUGIN="{uid}"\nPLUGIN_NAME="{name}"\n'
            f'PLUGIN_PATH="{path}"\nOUTPUT=insert.1\n'
        )
        mixer = '[MIXER]\nINSERT 1 name="Master"\n'
    else:
        channel = "[CHANNEL Stand-in]\nINSTRUMENT=testtone\nOUTPUT=insert.2\n"
        mixer = (
            '[MIXER]\nINSERT 1 name="Master"\nINSERT 2 name="Stand-in"\n'
            f'  SLOT 1 {fmt} plugin="{uid}" name="{name}" path="{path}"\n'
            "ROUTE insert.2 -> insert.1\n"
        )
    return (
        "[PROJECT]\nADX_VERSION=2\n\n[TEMPO]\n0:0:0 120\n\n"
        + channel
        + "\n[PATTERN P]\nLENGTH=2:0:0\nNOTES Stand-in\n  C4 0:0:0 1:0:0 100\n"
        + '\n[PLAYLIST]\nTRACK 1 name="L"\n  PATTERN P 0:0:0\n\n'
        + mixer
    )


def _states(text: str) -> list[str]:
    return re.findall(r'STATE[ =]"base64:([^"]*)"', text)


def _comparable(blob: str, mode: str) -> object:
    """A saved state as the manifest says to compare it: the bytes, or for a plugin whose
    state is not byte-stable on its own (its `state_compare` says why) the part that is."""
    data = base64.b64decode(blob)
    if mode.startswith("zip-members"):
        start = data.find(b"PK\x03\x04")
        with zipfile.ZipFile(io.BytesIO(data[start:])) as zipped:
            return data[:start], {n: zipped.read(n) for n in zipped.namelist()}
    if mode.startswith("strip-midimap"):
        return re.sub(rb"<midimap>.*?</midimap>", b"", data, flags=re.DOTALL)
    if mode.startswith("json-without-samples"):
        start, end = data.find(b"{"), data.rfind(b"}") + 1

        def strip(node: object) -> object:
            if isinstance(node, dict):
                return {k: strip(v) for k, v in node.items() if k != "samples"}
            if isinstance(node, list):
                return [strip(v) for v in node]
            return node

        return data[:start], strip(json.loads(data[start:end]))
    return data


def _saved(project: Project, path: pathlib.Path) -> str:
    engine = Engine(loopback=0)
    engine.set_project(project)
    engine.start()
    engine.play()
    engine.render_offline(48000)
    engine.sync_plugin_states(project)
    crashed = [i["name"] for i in Plugins.instances() if i["state"] == "crashed"]
    engine.stop()
    assert not crashed, f"crashed in the sandbox: {crashed}"
    project.save(str(path))
    return path.read_text(encoding="utf-8")


@pytest.mark.parametrize("plugin", _params())
def test_stand_in_inventory(
    plugin: dict[str, Any], scanned: list[dict[str, Any]], tmp_path: pathlib.Path
) -> None:
    roots = _roots(plugin)
    if not any(root.exists() for root in roots.values()):
        pytest.skip(f"{plugin['id']} is not installed (fetch_free_plugins.py --status)")
    entries = []
    for fmt in ORDER:
        if fmt in roots and roots[fmt].exists():
            entries = [e for e in scanned if e["format"] == fmt and _under(e["path"], roots[fmt])]
            if entries:
                break
    assert entries, f"{plugin['id']}: installed but nothing scanned under {list(roots.values())}"
    silent_ok = str(plugin.get("sound_check", "")).startswith("none")
    for entry in entries:
        label = f"{plugin['id']}: {entry['name']} ({entry['format']})"
        project, diagnostics = Project.loads(_project_text(entry))
        assert not [d for d in diagnostics if d["severity"] == "error"], (label, diagnostics)

        stats = engine_bridge.render_to_file(project, str(tmp_path / "out.wav"), tail_seconds=0.5)
        if not silent_ok:
            assert float(stats["peak"]) > 1e-4, f"{label}: silent from its default state"

        first = _saved(project, tmp_path / "a.adx")
        assert _states(first), f"{label}: no state saved"
        reopened, _ = Project.load(str(tmp_path / "a.adx"))
        second = _saved(reopened, tmp_path / "b.adx")
        mode = str(plugin.get("state_compare", ""))
        if mode.startswith("settled"):
            # Compare from the first reload on (the manifest says why).
            first = second
            reopened, _ = Project.load(str(tmp_path / "b.adx"))
            second = _saved(reopened, tmp_path / "c.adx")
        assert [_comparable(b, mode) for b in _states(second)] == [
            _comparable(b, mode) for b in _states(first)
        ], f"{label}: state changed on reload"
