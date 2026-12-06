"""browser_drop_break (P18-1, phase_21.md D2): a break dropped on the browser from outside
the app is sliced into a Slicer preset that appears in the browser, with no Preferences path.
"""

from __future__ import annotations

import pathlib

import numpy as np

from adx.testing.driver import Driver
from adx.testing.wav import write_wav

RATE = 48000


def synthetic_break(path: pathlib.Path) -> int:
    """Eight decaying drum-like hits, a quarter second apart (120 bpm eighths); the hit
    count. Tonal, not noise: white noise gives the onset detector spikes inside a hit."""
    hits = 8
    audio = np.zeros((RATE * 2, 2), dtype=np.float32)
    for i in range(hits):
        start = i * RATE // 4
        length = RATE // 4
        t = np.arange(length) / RATE
        env = np.exp(-t / 0.02)
        hit = (np.sin(2 * np.pi * 180 * t) * env * 0.8).astype(np.float32)
        audio[start : start + length, 0] += hit
        audio[start : start + length, 1] += hit
    write_wav(path, audio, RATE)
    return hits


def test_browser_drop_break(tmp_path: pathlib.Path) -> None:
    wav = tmp_path / "amen_test_break.wav"
    hits = synthetic_break(wav)
    settings = tmp_path / "settings"
    with Driver.launch(via="gui", settings_dir=settings) as app:
        app.drop_files([wav], "browser.tree")
        made = app.script(
            "import pathlib\n"
            "folder = window.browser.breaks_dir\n"
            "result = sorted(p.name for p in pathlib.Path(folder).glob('*.adxpreset'))"
        )
        assert made == ["amen-test-break.adxpreset"], made
        shown = app.script(
            "def walk(item):\n"
            "    yield item.text(0)\n"
            "    for i in range(item.childCount()):\n"
            "        yield from walk(item.child(i))\n"
            "tree = window.browser.tree\n"
            "result = [t for i in range(tree.topLevelItemCount())\n"
            "          for t in walk(tree.topLevelItem(i))]"
        )
        assert any(t.startswith("Amen Test Break") for t in shown), shown
        status = app.script("result = window.statusBar().currentMessage()")
        assert "slices" in status, status
    preset = next((settings / "presets" / "user").glob("*.adxpreset")).read_text("utf-8")
    assert "TYPE=slicer" in preset
    zones = [ln for ln in preset.splitlines() if ln.startswith("ZONE ")]
    assert abs(len(zones) - hits) <= 1, zones
