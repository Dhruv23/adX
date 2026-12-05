"""scenario_sytrus_stand_in (phase_21.md G7): the owner types an FL plugin's name.

Search the Plugins panel for "Sytrus", which finds OctaSine under "FL Studio stand-ins";
put it on the project's channel with Use, play, and save. The saved project names the
CLAP plugin and carries its state. Local only (marker freeplugins): OctaSine comes from
tools/fetch_free_plugins.py, which CI does not run.
"""

from __future__ import annotations

import os
import pathlib
import shutil
import sys

import pytest
from wannacry import VIA

from adx import fl_standins
from adx.engine_bridge import Project
from adx.testing.driver import Driver

ROOT = pathlib.Path(__file__).resolve().parents[2]
SONG = ROOT / "tests" / "data" / "canonical" / "tests_golden_single_tone.adx"
OCTASINE = (
    pathlib.Path(os.environ.get("LOCALAPPDATA", str(pathlib.Path.home())))
    / "adX"
    / "Plugins"
    / "CLAP"
    / "octasine"
)

pytestmark = [
    pytest.mark.freeplugins,
    pytest.mark.skipif(sys.platform != "win32", reason="the Windows launcher and plugin host"),
    pytest.mark.skipif(
        not any(OCTASINE.glob("*.clap")), reason="OctaSine not fetched (fetch_free_plugins.py)"
    ),
]


def test_sytrus_finds_octasine(tmp_path: pathlib.Path, evidence: pathlib.Path) -> None:
    song = tmp_path / "song.adx"
    shutil.copy(SONG, song)
    channel = Project.load(str(song))[0].channels_info()[0]
    env = dict(
        os.environ,
        ADX_PLUGIN_PATH=str(OCTASINE),
        ADX_PLUGIN_CACHE=str(tmp_path / "plugin-cache.json"),
    )
    with Driver.launch(song, via=VIA, env=env, settings_dir=evidence / "settings") as app:
        app.wait_for("project.open", timeout=30)
        app.trigger("view.plugins")
        app.click("plugins.scan")
        app.wait_for("plugins.scanning", predicate="falsy", timeout=300)
        app.wait_for("plugins.known", predicate="gte", value=1, timeout=10)

        app.type("plugins.search", "Sytrus")
        app.trigger("view.channel_rack")
        app.click(f"channel_rack.row:{channel['id']}.name")
        app.trigger("view.plugins")
        app.click("plugins.list", item=[fl_standins.label({"name": "OctaSine"}), "CLAP"])
        app.click("plugins.use")
        app.wait_for(lambda s: len(s["plugins"]["instances"]) >= 1, timeout=60)
        assert app.state()["control"]["errors"] == []

        app.trigger("transport.play")
        app.wait_for("transport.position_seconds", predicate="gt", value=1.0, timeout=20)
        app.trigger("transport.stop")
        app.trigger("file.save")
        app.wait_for("project.dirty", predicate="falsy", timeout=30)

    saved = song.read_text(encoding="utf-8")
    assert "INSTRUMENT=clap" in saved
    assert 'PLUGIN_NAME="OctaSine"' in saved
    assert 'STATE="base64:' in saved
