"""The 60 fps claim, measured on a real GPU (phase_5.md 4.9, 6). Non-blocking in CI.

GitHub's Windows runners have no usable GPU, and a frame-rate test under a software
rasterizer measures the rasterizer, not adX - so this is marked ``gpu``, CI deselects
it (``-m "not gpu"``), and it is run locally and recorded in the phase log. The
deterministic causes of a slow frame (build cost, FFI calls per pan frame) are gated
on every push by test_perf_geometry.py and bench_piano_roll.cpp.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import time
from typing import Any

import pytest

from display_awake import ASLEEP

DRIVER = pathlib.Path(__file__).with_name("perf_frames_driver.py")
FRAME_BUDGET_MS = 1000.0 / 60.0


def _run_gpu_driver(
    driver: pathlib.Path, frames: str
) -> tuple[subprocess.CompletedProcess[str], dict[str, Any]]:
    """Run a frame-time driver. With every panel powered off Windows can freeze the
    present call in the kernel, past any in-process timer, so a timeout means asleep."""
    try:
        result = subprocess.run(
            [sys.executable, str(driver), frames],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
    except subprocess.TimeoutExpired:
        pytest.fail("display asleep: the GPU present froze; wake the ASUS monitor and rerun")
    stats = json.loads(result.stdout.strip().splitlines()[-1]) if result.stdout.strip() else {}
    return result, stats


@pytest.mark.gpu
def test_perf_frames_gpu() -> None:
    """p99 frame time under 16.6 ms while panning and zooming 10,000 notes."""
    if os.environ.get("CI"):
        pytest.skip("no usable GPU on CI runners (phase_5.md 4.9)")
    result, stats = _run_gpu_driver(DRIVER, "1200")
    assert stats.get("error") != ASLEEP, "display asleep: wake the ASUS monitor and rerun"
    assert result.returncode == 0, result.stderr
    print(f"perf_frames_gpu: {stats}")
    if stats["api"] in ("Software", "Null"):
        pytest.skip(f"Qt Quick is on the {stats['api']} backend: no GPU to measure")
    assert stats["frames"] >= 1000
    # The work per frame fits in a 60 Hz frame at the 99th percentile...
    assert stats["p99_ms"] < FRAME_BUDGET_MS, stats
    # ...and fewer than 1% of frames missed their vsync (a miss doubles the interval).
    assert stats["interval_p99_ms"] < FRAME_BUDGET_MS * 1.5, stats


MIXER_DRIVER = pathlib.Path(__file__).with_name("perf_mixer_driver.py")


@pytest.mark.gpu
def test_perf_mixer_gpu() -> None:
    """phase_6.md 6: the mixer holds 60 fps with 200 inserts metering - p99 frame time
    under 16.6 ms, one engine call per frame - same protocol as the piano roll above."""
    if os.environ.get("CI"):
        pytest.skip("no usable GPU on CI runners (phase_5.md 4.9)")
    result, stats = _run_gpu_driver(MIXER_DRIVER, "1200")
    assert stats.get("error") != ASLEEP, "display asleep: wake the ASUS monitor and rerun"
    assert result.returncode == 0, result.stderr
    print(f"perf_mixer_gpu: {stats}")
    if stats["api"] in ("Software", "Null"):
        pytest.skip(f"Qt Quick is on the {stats['api']} backend: no GPU to measure")
    assert stats["frames"] >= 1000
    assert stats["strips_metered"] == 200
    assert stats["meters_moved"]
    assert stats["engine_calls_per_step"] == 1.0
    assert stats["p99_ms"] < FRAME_BUDGET_MS, stats
    assert stats["interval_p99_ms"] < FRAME_BUDGET_MS * 1.5, stats


def test_driver_display_awake_check() -> None:
    """P12-1: the drivers' display check gives up in its timeout when no frame comes,
    and passes as soon as frames do - on a stand-in window, so it runs offscreen."""
    from PySide6.QtCore import QObject, QTimer, Signal
    from PySide6.QtWidgets import QApplication

    from display_awake import display_awake

    _ = QApplication.instance() or QApplication([])

    class Asleep(QObject):
        frameSwapped = Signal()  # noqa: N815 - Qt's name

        def update(self) -> None:
            pass

    class Awake(Asleep):
        def update(self) -> None:
            QTimer.singleShot(0, self.frameSwapped.emit)

    began = time.monotonic()
    assert not display_awake(Asleep(), seconds=0.5)
    assert time.monotonic() - began < 2.0
    assert display_awake(Awake(), seconds=5.0)
