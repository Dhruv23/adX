"""The patch builder's model (phase_20.5.md 4.3): oscillators, who modulates whom, and
what reaches the output.

    g = adx.fm1.build()
    g.osc("A", "sine").osc("B", "saw", ratio=2).mod("B", "A", depth=40).out("A")
    result = g.compile()        # device mode: a DX7 voice and a report row per part
    g.play("device")            # that voice onto the FM-1 track (and the device)
    g.play("free")              # exactly as drawn, on adX's fmx engine

A graph is plain data (to_dict/from_dict round-trip as JSON), so a preset can carry it
and the canvas can redraw it.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from adx.fmbuild.compile_dx7 import Compiled
    from adx.scripting.fm1 import Fm1

WAVES = ("sine", "saw", "square", "triangle", "pulse", "noise", "drawn")
DRAWN_POINTS = 64


class GraphError(ValueError):
    pass


@dataclass
class Envelope:
    """DX7-style: four rates and four levels, 0-99."""

    rates: list[int] = field(default_factory=lambda: [99, 60, 40, 60])
    levels: list[int] = field(default_factory=lambda: [99, 90, 80, 0])


@dataclass
class Osc:
    name: str
    wave: str = "sine"
    ratio: float = 1.0
    #: A fixed frequency in Hz instead of a ratio (None: follows the key).
    fixed_hz: float | None = None
    #: Cents; the DX7 has +-7 steps of about 1 cent each... adX's engine is exact.
    detune: float = 0.0
    #: 0..1, the oscillator's own output level (as a carrier it is the volume).
    level: float = 1.0
    env: Envelope = field(default_factory=Envelope)
    #: Pulse width (0.05..0.95), for "pulse".
    width: float = 0.5
    #: The single cycle for "drawn", DRAWN_POINTS values in -1..1.
    table: list[float] = field(default_factory=list)
    #: Canvas position.
    x: float = 0.0
    y: float = 0.0

    def validate(self) -> None:
        if self.wave not in WAVES:
            raise GraphError(f"{self.name}: unknown wave {self.wave!r}; one of {WAVES}")
        if self.fixed_hz is None and not 0.0 < self.ratio <= 64.0:
            raise GraphError(f"{self.name}: ratio {self.ratio} is outside 0-64")
        if self.wave == "drawn" and len(self.table) != DRAWN_POINTS:
            raise GraphError(f"{self.name}: a drawn wave needs {DRAWN_POINTS} points")


@dataclass
class Mod:
    src: str
    dst: str
    #: 0..100: how hard ``src`` modulates ``dst``.
    depth: float = 50.0


class Graph:
    def __init__(self, owner: Fm1 | None = None) -> None:
        self.owner = owner
        self.oscs: dict[str, Osc] = {}
        self.mods: list[Mod] = []
        #: Output node -> level 0..1.
        self.outs: dict[str, float] = {}

    # --- building ----------------------------------------------------------------------

    def osc(self, name: str, wave: str = "sine", **fields: Any) -> Graph:  # noqa: ANN401 - Osc's fields
        """Add (or replace) an oscillator; fields as in Osc. Chainable."""
        env = fields.pop("env", None)
        node = Osc(name=name, wave=wave, **fields)
        if env is not None:
            node.env = env if isinstance(env, Envelope) else Envelope(**env)
        node.validate()
        if not node.x and not node.y:
            node.x, node.y = (
                80.0 + 110.0 * (len(self.oscs) % 5),
                60.0 + 90.0 * (len(self.oscs) // 5),
            )
        self.oscs[name] = node
        return self

    def mod(self, src: str, dst: str, depth: float = 50.0) -> Graph:
        """``src`` modulates ``dst``. ``src == dst`` is self-feedback. Chainable."""
        for name in (src, dst):
            if name not in self.oscs:
                raise GraphError(f"no oscillator {name!r}")
        self.mods = [m for m in self.mods if (m.src, m.dst) != (src, dst)]
        self.mods.append(Mod(src, dst, max(0.0, min(100.0, float(depth)))))
        return self

    def out(self, name: str, level: float = 1.0) -> Graph:
        if name not in self.oscs:
            raise GraphError(f"no oscillator {name!r}")
        self.outs[name] = max(0.0, min(1.0, float(level)))
        return self

    def remove(self, name: str) -> Graph:
        self.oscs.pop(name, None)
        self.outs.pop(name, None)
        self.mods = [m for m in self.mods if name not in (m.src, m.dst)]
        return self

    def unmod(self, src: str, dst: str) -> Graph:
        self.mods = [m for m in self.mods if (m.src, m.dst) != (src, dst)]
        return self

    def validate(self) -> None:
        if not self.oscs:
            raise GraphError("the graph has no oscillators")
        if not self.outs:
            raise GraphError("nothing reaches the output: use .out(name)")
        for node in self.oscs.values():
            node.validate()

    # --- queries -----------------------------------------------------------------------

    def modulators_of(self, name: str) -> list[Mod]:
        return [m for m in self.mods if m.dst == name and m.src != name]

    def self_feedback(self, name: str) -> float:
        return next((m.depth for m in self.mods if m.src == m.dst == name), 0.0)

    def cycles(self) -> list[list[str]]:
        """Modulation loops through more than one oscillator."""
        found: list[list[str]] = []
        edges: dict[str, list[str]] = {}
        for m in self.mods:
            if m.src != m.dst:
                edges.setdefault(m.src, []).append(m.dst)

        def walk(start: str, node: str, path: list[str]) -> None:
            for nxt in edges.get(node, []):
                if nxt == start:
                    loop = sorted(path)
                    if loop not in [sorted(c) for c in found]:
                        found.append(list(path))
                elif nxt not in path:
                    walk(start, nxt, [*path, nxt])

        for name in self.oscs:
            walk(name, name, [name])
        return found

    # --- data ----------------------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        return {
            "oscs": [asdict(o) for o in self.oscs.values()],
            "mods": [asdict(m) for m in self.mods],
            "outs": dict(self.outs),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], owner: Fm1 | None = None) -> Graph:
        graph = cls(owner)
        for raw in data.get("oscs", []):
            fields = dict(raw)
            env = fields.pop("env", None)
            node = Osc(**fields)
            if env is not None:
                node.env = Envelope(**env)
            graph.oscs[node.name] = node
        graph.mods = [Mod(**m) for m in data.get("mods", [])]
        graph.outs = {str(k): float(v) for k, v in dict(data.get("outs", {})).items()}
        return graph

    # --- the two modes ---------------------------------------------------------------------

    def compile(self, max_ops: int = 6) -> Compiled:
        """Device mode: the nearest DX7 voice and a report row per node and edge."""
        from adx.fmbuild.compile_dx7 import compile_graph

        return compile_graph(self, max_ops=max_ops)

    def play(self, mode: str = "device") -> Compiled | str:
        """``device``: play_device(); ``free``: play_free()."""
        if mode == "device":
            return self.play_device()
        if mode == "free":
            return self.play_free()
        raise GraphError(f"mode is 'device' or 'free', not {mode!r}")

    def _bound(self) -> Fm1:
        if self.owner is None:
            raise GraphError("this graph is not bound to adx.fm1 (use adx.fm1.build())")
        return self.owner

    def play_device(self) -> Compiled:
        """The compiled voice onto the FM-1 track (pushed if connected): one undo step."""
        owner = self._bound()
        result = self.compile(max_ops=owner.caps.max_ops)
        owner.voice.set_bytes(result.voice, "Builder: compile to FM-1")
        owner._graph_json = self.to_dict()
        owner.push()
        return result

    def play_free(self) -> str:
        """The graph as drawn on the fmx channel "<FM-1 channel> (free)"; its name."""
        from adx.fmbuild.free import apply_to_fmx

        return apply_to_fmx(self, self._bound().channel + " (free)")

    def __repr__(self) -> str:
        edges = ", ".join(f"{m.src}->{m.dst}" for m in self.mods)
        return f"Graph({list(self.oscs)}, mods=[{edges}], out={list(self.outs)})"
