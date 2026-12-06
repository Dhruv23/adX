"""playlist_session_drag_roundtrip (P11-9, phase_21.md D1): a playlist item Alt-dragged
onto the session grid becomes a cell, pattern or audio, at the item's length, and the
audio cell plays; a cell Alt-dragged onto the playlist becomes a placement there.
"""

from __future__ import annotations

import pathlib
import time

import numpy as np

from adx.engine_bridge import PPQ
from adx.testing.driver import Driver
from adx.testing.wav import write_wav

RATE = 48000
CELL_W = 96
CELL_H = 28


def project_text(wav: pathlib.Path) -> str:
    return (
        "[PROJECT]\nADX_VERSION=2\n\n[TEMPO]\n0:0:0 120\n"
        "\n[CHANNEL Lead]\nINSTRUMENT=testtone\nOUTPUT=insert.1\n"
        "\n[PATTERN A]\nLENGTH=1:0:0\nNOTES Lead\n  C4 0:0:0 0:1:0 100\n"
        '\n[PLAYLIST]\nTRACK 1 name="Lead"\n'
        '  PATTERN "A" 0:0:0 length=2:0:0\n'
        f'  AUDIO "{wav.as_posix()}" 4:0:0\n'
        '\n[MIXER]\nINSERT 1 name="Master"\n'
        '\n[SESSION]\nQUANTIZE=bar\nSCENE "One"\nSCENE "Two"\nSCENE "Three"\n'
        "TRACK Lead linked=1\n"
    )


def panel(name: str) -> str:
    """Script lines binding ``panel`` to a dock panel by id."""
    return f"panel = next(p for p in window.panels if p.panel_id == {name!r})\n"


def find_item(kind: int) -> str:
    """Script: where the first placement of ``kind`` is on the playlist canvas, found
    with the panel's own hit test, and its length."""
    return panel("playlist") + (
        "items = window.session.require().playlist_items()\n"
        f"row = items[items['kind'] == {kind}][0]\n"
        "x = panel.view.x_of(float(row['start']) + float(row['length']) / 2)\n"
        "found = None\n"
        "for y in range(0, int(panel.canvas.height()), 2):\n"
        "    if panel.hit(x, y)[1] == int(row['item']):\n"
        "        found = (x, y + 2)\n"
        "        break\n"
        "result = {'x': found[0], 'y': found[1], 'length': int(row['length'])}"
    )


def test_playlist_session_drag_roundtrip(tmp_path: pathlib.Path) -> None:
    wav = tmp_path / "loop.wav"
    t = np.arange(RATE) / RATE  # one second: two beats at 120
    tone = (np.sin(2 * np.pi * 220 * t) * 0.5).astype(np.float32)
    write_wav(wav, np.stack([tone, tone], axis=1), RATE)
    song = tmp_path / "drag.adx"
    song.write_text(project_text(wav), "utf-8")

    with Driver.launch(song, via="gui", settings_dir=tmp_path / "settings") as app:
        # A pattern placement into scene one, the audio placement into scene two.
        spot = app.script(find_item(0))
        app.click("playlist.canvas", spot["x"], spot["y"], modifiers=["alt"])
        app.drop("playlist.canvas", "session-grid", x=CELL_W // 2, y=CELL_H // 2)
        audio = app.script(find_item(1))
        app.click("playlist.canvas", audio["x"], audio["y"], modifiers=["alt"])
        app.drop("playlist.canvas", "session-grid", x=CELL_W // 2, y=CELL_H + CELL_H // 2)

        slots = app.script("result = window.session.require().session_info()['tracks'][0]['slots']")
        assert slots[0]["pattern"] == "A", slots
        assert slots[0]["length"] == 2 * 4 * PPQ, slots
        assert pathlib.Path(slots[1]["audio"]).name == "loop.wav", slots
        assert slots[1]["length"] == audio["length"] > 0, slots
        labels = app.script(
            panel("session") + "result = [panel.cell_text(0, 0), panel.cell_text(0, 1)]"
        )
        assert labels == ["A", "loop"], labels

        # The audio cell launches and plays.
        app.script("window.session.engine.launch_clip(0, 1)\nresult = 1")
        deadline = time.monotonic() + 10
        state = ""
        while time.monotonic() < deadline and state != "playing":
            state = app.script("result = window.session.engine.clip_state(0, 1)")
            time.sleep(0.1)
        assert state == "playing", state

        # Scene one's cell back onto the playlist, at bar 9.
        app.click("session-grid", CELL_W // 2, CELL_H // 2, modifiers=["alt"])
        target = app.script(
            panel("playlist") + f"x = panel.view.x_of({8 * 4 * PPQ})\n"
            "y = next(y for y in range(0, int(panel.canvas.height()), 2)\n"
            "         if panel.track_at(y) == 1)\n"
            "result = {'x': x, 'y': y + 4}"
        )
        app.drop("session-grid", "playlist.canvas", x=target["x"], y=target["y"])
        placed = app.script(
            "items = window.session.require().playlist_items()\n"
            "result = [(int(r['kind']), int(r['start']), int(r['length'])) for r in items]"
        )
        patterns = [p for p in placed if p[0] == 0]
        assert len(patterns) == 2, placed
        assert any(length == 2 * 4 * PPQ and start > 0 for _k, start, length in patterns), placed
