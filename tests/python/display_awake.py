"""Whether the screen a Qt Quick window is on is producing frames (P12-1).

Qt Quick renders nothing without a vsync, and a display that has gone to sleep gives
none: a GPU frame-time driver started on it then waits for a first frame that never
comes. The drivers call this first and stop in seconds with "display asleep" instead.
"""

from __future__ import annotations

import time
from typing import Protocol

from PySide6.QtCore import QCoreApplication, QEventLoop, Qt, SignalInstance

ASLEEP = "display asleep"


class Frames(Protocol):
    """A QQuickWindow, as far as this needs one."""

    @property
    def frameSwapped(self) -> SignalInstance: ...  # noqa: N802 - Qt's name

    def update(self) -> None: ...


def display_awake(window: Frames, seconds: float = 10.0, frames: int = 5) -> bool:
    """True once ``window`` has swapped ``frames`` frames; False after ``seconds``
    without them. ``window`` is a QQuickWindow (anything with frameSwapped and update)."""
    seen = [0]

    def swapped() -> None:
        seen[0] += 1

    window.frameSwapped.connect(swapped, Qt.ConnectionType.DirectConnection)
    deadline = time.monotonic() + seconds
    try:
        while seen[0] < frames and time.monotonic() < deadline:
            window.update()
            QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
            time.sleep(0.005)
    finally:
        window.frameSwapped.disconnect(swapped)
    return seen[0] >= frames
