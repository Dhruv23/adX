"""Phase 20.5 4.1/4.7: whole-voice live edit and the profiles' capabilities.
DoD: fm1_whole_voice_burst, fm1_function_change, fm1_caps_parse, fm1_live_mode_by_caps."""

from __future__ import annotations

from typing import Any

from adx import engine_bridge
from adx.hardware.fm1 import profile
from adx.hardware.fm1.device import LiveEdit
from adx.hardware.fm1.live import FN_MONO, VoiceSender, function_change
from adx.hardware.fm1.manager import Fm1Manager


class Sent:
    def __init__(self) -> None:
        self.sysex: list[bytes] = []

    def send_sysex(self, message: bytes, _gap: int = 0) -> None:
        self.sysex.append(bytes(message))


def _voice(level: int) -> list[int]:
    voice: list[int] = engine_bridge.dx7_read(engine_bridge.dx7_single_sysex([0] * 155 + [63]))[
        "voices"
    ][0]
    voice[16] = level
    return voice


def test_fm1_whole_voice_burst() -> None:
    now = [0.0]
    out = Sent()
    sender = VoiceSender(out.send_sysex, clock=lambda: now[0])
    # A knob dragged at 1 kHz for two seconds, ticked every 33 ms as the manager does.
    last = 0
    for i in range(2000):
        now[0] = i / 1000.0
        last = i % 100
        sender.set_voice(_voice(last))
        if i % 33 == 0:
            sender.tick()
    now[0] = 2.05  # the next tick after the burst carries its final state
    sender.tick()
    assert 2 * 25 <= sender.sent <= 2 * 31 + 1
    final = engine_bridge.dx7_read(out.sysex[-1])["voices"][0]
    assert final[16] == last
    assert all(len(m) == 163 for m in out.sysex)
    # Nothing changed: nothing sent. A resend is sent even when unchanged.
    before = sender.sent
    now[0] = 3.0
    sender.set_voice(_voice(last))
    assert not sender.tick()
    sender.set_voice(_voice(last), resend=True)
    assert sender.tick(force=True)
    assert sender.sent == before + 1


def test_fm1_function_change() -> None:
    assert function_change(FN_MONO, 1) == bytes([0xF0, 0x43, 0x10, 0x08, 64, 1, 0xF7])
    assert function_change(67, 70, channel=3) == bytes([0xF0, 0x43, 0x13, 0x08, 67, 70, 0xF7])
    out = Sent()
    sender = VoiceSender(out.send_sysex)
    sender.set_function(FN_MONO, 1)
    sender.set_function(FN_MONO, 1)
    sender.set_function(FN_MONO, 0)
    assert sender.functions_sent == 2


def test_fm1_caps_parse() -> None:
    for shipped in profile.shipped():
        assert not shipped.caps.param_change
        assert shipped.caps.mono
        assert shipped.caps.waveforms == ("sine",)
        assert shipped.caps.max_ops == 6
    custom = profile.parse(
        '[DEVICE_PROFILE]\nNAME="x"\nMATCH_DEVICE="d"\nMATCH_MODEL="m"\n'
        "[CAPS]\nPARAM_CHANGE=1 GLIDE=yes WAVEFORMS=sine,saw,square FREE_ROUTING=1 MAX_OPS=8\n"
        '[FX_NAMES]\n10="Phaser depth"\n'
    )
    assert custom.caps.param_change
    assert custom.caps.glide
    assert custom.caps.free_routing
    assert custom.caps.waveforms == ("sine", "saw", "square")
    assert custom.caps.max_ops == 8
    assert custom.fx_labels == {10: "Phaser depth"}


def test_fm1_live_mode_by_caps() -> None:
    dummy: Any = object()
    manager = Fm1Manager(dummy, dummy, dummy)
    manager.profile = profile.for_model("FM-1_015")
    manager.set_live_edit(3)
    assert isinstance(manager.live_edit, VoiceSender)
    base = profile.for_model("FM-1_015")
    assert base is not None
    manager.profile = profile.DeviceProfile(
        name="custom", match_device="d", match_model="m",
        caps=profile.Caps(param_change=True),
    )  # fmt: skip
    manager.set_live_edit(3)
    assert isinstance(manager.live_edit, LiveEdit)
    manager.set_live_edit(None)
    assert manager.live_edit is None
