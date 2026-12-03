"""Whole-voice live edit (phase_20.5.md 4.1).

Stock firmware ignores DX7 voice parameter changes but takes a whole single-voice
dump (measured on a V15, STATE P11.5-6). So while editing, adX resends the whole
voice: an edit marks it dirty, and a tick sends it when it is dirty and the last send
is at least MIN_INTERVAL old. With the manager's 33 ms tick a burst of edits reaches the
device as about 30 voices a second (5 KB/s), and the final state is always sent.

Function parameters (mono, and glide where the firmware has it) are not in the voice;
they go out as DX7 function parameter changes, only when they change.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from adx import engine_bridge

#: Seconds between two whole-voice sends while editing.
MIN_INTERVAL = 0.03
#: DX7 function parameter numbers (group 2).
FN_MONO = 64
FN_PORTA_MODE = 65
FN_PORTA_GLISS = 66
FN_PORTA_TIME = 67


def function_change(number: int, value: int, channel: int = 0) -> bytes:
    """A DX7 function parameter change: F0 43 1n 08 pp vv F7 (group 2)."""
    return bytes(
        [0xF0, 0x43, 0x10 | (channel & 0x0F), 0x08 | (number >> 7), number & 0x7F,
         value & 0x7F, 0xF7]
    )  # fmt: skip


@dataclass
class VoiceSender:
    """Coalesces voice edits into whole-voice sends."""

    send_sysex: Callable[[bytes, int], None]
    clock: Callable[[], float] = time.monotonic
    min_interval: float = MIN_INTERVAL
    channel: int = 0
    sent: int = 0
    functions_sent: int = 0
    _voice: list[int] | None = None
    _dirty: bool = False
    _last_send: float = -1e9
    _functions: dict[int, int] = field(default_factory=dict)

    def set_voice(self, voice: list[int], resend: bool = False) -> None:
        """The voice as it is now; sent on a later tick if it differs from the last (or
        always with ``resend``)."""
        if resend or voice != self._voice:
            self._voice = list(voice)
            self._dirty = True

    def set_function(self, number: int, value: int) -> None:
        if self._functions.get(number) != value:
            self._functions[number] = value
            self.send_sysex(function_change(number, value, self.channel), 0)
            self.functions_sent += 1

    def tick(self, force: bool = False) -> bool:
        """Send the voice if it is dirty and the interval has passed (always with
        ``force``); True when it sent."""
        if not self._dirty or self._voice is None:
            return False
        now = self.clock()
        if not force and now - self._last_send < self.min_interval:
            return False
        self.send_sysex(engine_bridge.dx7_single_sysex(self._voice, self.channel), 0)
        self._dirty = False
        self._last_send = now
        self.sent += 1
        return True

    @property
    def pending(self) -> bool:
        return self._dirty
