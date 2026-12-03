"""Free mode (phase_20.5.md 4.3, 4.5): a builder graph exactly as drawn, on an fmx
channel. Up to eight oscillators, any wave, any routing including loops. The DX7-style
envelope of each oscillator becomes fmx's ADSR by the same fit "Convert to FM" uses.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from adx.fmbuild.graph import WAVES, Graph, GraphError, Osc
from adx.hardware.dx7 import _rate_seconds

FMX_OPS = 8
FMX_HARMONICS = 8


def _adsr(osc: Osc) -> dict[str, float]:
    r, lv = osc.env.rates, osc.env.levels
    return {
        "attack": min(10.0, _rate_seconds(r[0]) * lv[0] / 99.0),
        "decay": min(10.0, _rate_seconds(r[1]) + (_rate_seconds(r[2]) if lv[1] != lv[2] else 0.0)),
        "sustain": lv[2] / 99.0,
        "release": min(10.0, _rate_seconds(r[3])),
    }


def _harmonics(table: list[float]) -> list[float]:
    if not table:
        return [1.0] + [0.0] * (FMX_HARMONICS - 1)
    spectrum = np.abs(np.fft.rfft(np.asarray(table, dtype=np.float64)))[1 : FMX_HARMONICS + 1]
    top = float(spectrum.max()) or 1.0
    out = [float(v) / top for v in spectrum]
    return out + [0.0] * (FMX_HARMONICS - len(out))


def fmx_params(graph: Graph) -> dict[str, float]:
    """Every fmx parameter for ``graph`` (oscillators in graph order are op1..op8)."""
    graph.validate()
    names = list(graph.oscs)
    if len(names) > FMX_OPS:
        raise GraphError(f"fmx has {FMX_OPS} operators; this graph has {len(names)}")
    index = {name: i + 1 for i, name in enumerate(names)}
    p: dict[str, float] = {"level": -6.0}
    for n in range(1, FMX_OPS + 1):
        p[f"op{n}.level"] = 0.0
        p[f"op{n}.out"] = 0.0
        for d in range(1, FMX_OPS + 1):
            p[f"mod.{n}.{d}"] = 0.0
    for name, osc in graph.oscs.items():
        n = index[name]
        key = f"op{n}."
        p[key + "wave"] = float(WAVES.index(osc.wave))
        if osc.fixed_hz is not None:
            p[key + "fixed"] = 1.0
            p[key + "freq"] = max(1.0, min(20000.0, osc.fixed_hz))
        else:
            p[key + "fixed"] = 0.0
            p[key + "ratio"] = max(0.125, min(64.0, osc.ratio))
        p[key + "detune"] = max(-100.0, min(100.0, osc.detune))
        p[key + "level"] = max(0.0, min(1.0, osc.level))
        p[key + "out"] = graph.outs.get(name, 0.0)
        p[key + "width"] = max(0.05, min(0.95, osc.width))
        p[key + "velocity"] = 0.5
        for field, value in _adsr(osc).items():
            p[key + field] = value
        for h, amp in enumerate(_harmonics(osc.table if osc.wave == "drawn" else []), start=1):
            p[f"{key}h{h}"] = amp
    for m in graph.mods:
        p[f"mod.{index[m.src]}.{index[m.dst]}"] = m.depth / 100.0
    return p


def apply_to_fmx(graph: Graph, channel: str) -> str:
    """The graph onto the fmx channel ``channel`` (made if missing), as one undo step,
    through the scripting host; the channel's name."""
    from adx import engine_bridge
    from adx.scripting.api import _require

    params = fmx_params(graph)
    host = _require()
    info = _find(host.project.channels_info(), channel)
    if info is None:
        host.execute(engine_bridge.commands.build("AddChannelNew", channel, "fmx", 0, ""))
        host.changed()
        info = _find(host.project.channels_info(), channel)
    if info is None or info["instrument"] != "fmx":
        raise GraphError(f"{channel!r} is not an fmx channel")
    cid = int(info["id"])
    with host.group("Builder: free mode"):
        for name, value in params.items():
            host.execute(engine_bridge.commands.build("SetChannelParam", cid, name, float(value)))
    return channel


def _find(channels: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    return next((c for c in channels if c["name"] == name), None)
