"""Device mode (phase_20.5.md 4.3): a builder graph to the nearest DX7 voice, with a
report row for every oscillator and every connection: exact, approximated (and with
what), or dropped (and why). Deterministic: one graph always gives one voice.

1. Each oscillator becomes its recipe's operators (waves.py). The one feedback loop
   goes to the first oscillator that wants it, in graph order: a self-modulated
   oscillator, then a saw, then noise.
2. Over six operators, recipes lose their weakest partials, largest first; a graph
   whose sines alone are over six is an error naming the oscillators.
3. Every algorithm (32) and every assignment of the operators to slots is scored:
   a wanted modulation the algorithm lacks, an unwanted one it has, a carrier that is
   not an output or an output that is not a carrier, and the feedback in the wrong
   place. The lowest score wins (ties: the lower algorithm, then the first
   assignment found).
4. The voice is written from the winner, and every difference becomes a report row.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

from adx import engine_bridge
from adx.fmbuild.graph import Graph, GraphError, Osc
from adx.fmbuild.waves import Recipe, recipe, trimmed
from adx.hardware import dx7

SLOTS = 6
#: Score weights: an output that cannot sound is worst, then a missing modulation.
W_CARRIER = 100
W_MISSING = 20
W_EXTRA = 8
W_FEEDBACK = 6


class CompileError(GraphError):
    pass


@dataclass(frozen=True)
class Row:
    #: "osc" or "mod".
    kind: str
    #: The oscillator's name, or "SRC->DST".
    key: str
    #: "exact", "approximated" or "dropped".
    status: str
    detail: str = ""


@dataclass(frozen=True)
class Op:
    """One DX7 operator the graph needs: which oscillator, which partial."""

    osc: str
    index: int
    mult: float
    gain: float
    feedback: int


@dataclass
class Compiled:
    voice: list[int]
    algorithm: int
    #: Operator number (1-6) -> (oscillator, partial index).
    slots: dict[int, tuple[str, int]]
    rows: list[Row] = field(default_factory=list)
    score: int = 0

    @property
    def exact(self) -> bool:
        return all(r.status == "exact" for r in self.rows)

    def report(self) -> str:
        return "\n".join(f"{r.status:12} {r.kind:3} {r.key}: {r.detail}" for r in self.rows)


_ALGORITHMS: list[tuple[list[int], int, int, int]] = []


def algorithms() -> list[tuple[list[int], int, int, int]]:
    if not _ALGORITHMS:
        _ALGORITHMS.extend(engine_bridge.fm_algorithm(n) for n in range(1, 33))
    return _ALGORITHMS


def _feedback_owner(graph: Graph) -> str | None:
    for name in graph.oscs:
        if graph.self_feedback(name) > 0:
            return name
    for wave in ("saw", "noise"):
        for name, osc in graph.oscs.items():
            if osc.wave == wave:
                return name
    return None


def expand(graph: Graph, max_ops: int = SLOTS) -> tuple[list[Op], dict[str, Recipe]]:
    """Every operator the graph needs, trimmed to ``max_ops``."""
    owner = _feedback_owner(graph)
    recipes = {name: recipe(osc, feedback_free=(name == owner)) for name, osc in graph.oscs.items()}
    if sum(1 for _ in graph.oscs) > max_ops:
        raise CompileError(
            f"{len(graph.oscs)} oscillators but the FM-1 has {max_ops} operators: "
            f"remove or merge {', '.join(list(graph.oscs)[max_ops:])}"
        )
    while sum(len(r.partials) for r in recipes.values()) > max_ops:
        name = max(recipes, key=lambda n: (len(recipes[n].partials), n))
        recipes[name] = trimmed(recipes[name], len(recipes[name].partials) - 1)
    ops: list[Op] = []
    for name, rec in recipes.items():
        fb_self = graph.self_feedback(name)
        for i, p in enumerate(rec.partials):
            feedback = p.feedback
            if i == 0 and fb_self > 0:
                feedback = max(1, min(7, round(fb_self / 100 * 7)))
            ops.append(Op(name, i, p.mult, p.gain, feedback))
    return ops, recipes


def _wanted(graph: Graph, ops: list[Op]) -> tuple[set[tuple[int, int]], set[int]]:
    """Wanted (source op, target op) pairs by index into ``ops``, and the carriers."""
    by_osc: dict[str, list[int]] = {}
    for i, op in enumerate(ops):
        by_osc.setdefault(op.osc, []).append(i)
    edges = {
        (s, d) for m in graph.mods if m.src != m.dst for s in by_osc[m.src] for d in by_osc[m.dst]
    }
    carriers = {i for name in graph.outs for i in by_osc[name]}
    return edges, carriers


def _score(
    assign: tuple[int, ...],
    algo: tuple[list[int], int, int, int],
    edges: set[tuple[int, int]],
    carriers: set[int],
    fb_op: int | None,
) -> int:
    modulators, carrier_mask, fb_src, fb_dst = algo
    slot_of = dict(enumerate(assign))
    used = set(assign)
    score = 0
    for s, d in edges:
        if not modulators[slot_of[d]] & (1 << slot_of[s]):
            score += W_MISSING
    for d_slot in used:
        for s_slot in used:
            if s_slot != d_slot and modulators[d_slot] & (1 << s_slot):
                s = assign.index(s_slot)
                d = assign.index(d_slot)
                if (s, d) not in edges:
                    score += W_EXTRA
    for op, slot in slot_of.items():
        is_carrier = bool(carrier_mask & (1 << slot))
        if is_carrier != (op in carriers):
            score += W_CARRIER
    if fb_op is not None and not (fb_src == fb_dst == slot_of[fb_op]):
        score += W_FEEDBACK
    return score


def _level(fraction: float) -> int:
    """0..1 to a DX7 output level (about 0.75 dB a step)."""
    if fraction <= 0.0:
        return 0
    return max(0, min(99, round(99 + 20 * math.log10(fraction) / 0.75)))


def _depth_level(depth: float, gain: float) -> int:
    """A modulation depth 0-100 (and a partial's gain) to the modulator's level. 99 is
    an index of about 4pi on a DX7; depth 100 maps there, 50 to about 75 (index ~1)."""
    if depth <= 0.0 or gain <= 0.0:
        return 0
    return _level(min(1.0, (depth / 100.0) ** 1.3 * gain))


def _fixed_coarse_fine(hz: float) -> tuple[int, int]:
    """The DX7 fixed-frequency pair nearest ``hz`` (1 Hz to about 9772 Hz)."""
    hz = max(1.0, min(9772.0, hz))
    best = min(
        ((c, f) for c in range(4) for f in range(100)),
        key=lambda cf: abs(10 ** (cf[0] + cf[1] / 100.0) - hz),
    )
    return best


def compile_graph(graph: Graph, max_ops: int = SLOTS) -> Compiled:
    from adx.scripting.fm1 import ratio_to_coarse_fine

    graph.validate()
    ops, recipes = expand(graph, max_ops)
    edges, carriers = _wanted(graph, ops)
    fb_ops = [i for i, op in enumerate(ops) if op.feedback]
    fb_op = fb_ops[0] if fb_ops else None
    best: tuple[int, int, tuple[int, ...]] | None = None
    for number, algo in enumerate(algorithms(), start=1):
        for assign in itertools.permutations(range(SLOTS), len(ops)):
            score = _score(assign, algo, edges, carriers, fb_op)
            if best is None or score < best[0]:
                best = (score, number, assign)
                if score == 0:
                    break
        if best is not None and best[0] == 0:
            break
    assert best is not None
    score, number, assign = best
    modulators, carrier_mask, fb_src, fb_dst = algorithms()[number - 1]

    params = {n: float(d["default"]) for n, d in ((str(d["name"]), d) for d in dx7._descriptors())}
    params["algorithm"] = float(number)
    enabled = 0
    for slot in range(SLOTS):
        params[f"op{slot + 1}.level"] = 0.0
    depth_into: dict[tuple[str, str], float] = {(m.src, m.dst): m.depth for m in graph.mods}
    for i, op in enumerate(ops):
        slot = assign[i]
        n = slot + 1
        osc: Osc = graph.oscs[op.osc]
        enabled |= 1 << (6 - n)
        if i in carriers:
            level = _level(graph.outs[op.osc] * osc.level * op.gain)
        else:
            depth = max(
                (d for (s, _d), d in depth_into.items() if s == op.osc and _d != s), default=0.0
            )
            level = _depth_level(depth * osc.level, op.gain)
        params[f"op{n}.level"] = float(level)
        if osc.fixed_hz is not None:
            coarse, fine = _fixed_coarse_fine(osc.fixed_hz * op.mult)
            params[f"op{n}.mode"] = 1.0
        else:
            coarse, fine = ratio_to_coarse_fine(max(0.5, min(61.69, osc.ratio * op.mult)))
            params[f"op{n}.mode"] = 0.0
        params[f"op{n}.coarse"], params[f"op{n}.fine"] = float(coarse), float(fine)
        params[f"op{n}.detune"] = float(max(-7, min(7, round(osc.detune))))
        for k in range(4):
            params[f"op{n}.eg.r{k + 1}"] = float(osc.env.rates[k])
            params[f"op{n}.eg.l{k + 1}"] = float(osc.env.levels[k])
    if fb_op is not None:
        params["feedback"] = float(ops[fb_op].feedback)
    else:
        params["feedback"] = 0.0
    params["ops.on"] = float(enabled | _unused_mask(assign))
    names = dx7.param_names()[:156]
    voice = engine_bridge.dx7_params_to_voice([params[n] for n in names])

    rows = _report(
        graph,
        ops,
        recipes,
        assign,
        (modulators, carrier_mask, fb_src, fb_dst),
        edges,
        carriers,
        fb_op,
    )
    slots = {assign[i] + 1: (op.osc, op.index) for i, op in enumerate(ops)}
    return Compiled(voice=voice, algorithm=number, slots=slots, rows=rows, score=score)


def _unused_mask(assign: tuple[int, ...]) -> int:
    """Unused operators stay switched on at level 0: a silent one changes nothing, and
    the device's OP buttons then all light as usual."""
    return sum(1 << (5 - s) for s in range(SLOTS) if s not in assign)


def _report(
    graph: Graph,
    ops: list[Op],
    recipes: dict[str, Recipe],
    assign: tuple[int, ...],
    algo: tuple[list[int], int, int, int],
    edges: set[tuple[int, int]],
    carriers: set[int],
    fb_op: int | None,
) -> list[Row]:
    modulators, carrier_mask, fb_src, fb_dst = algo
    rows: list[Row] = []
    for name, osc in graph.oscs.items():
        rec = recipes[name]
        mine = [i for i, op in enumerate(ops) if op.osc == name]
        slots = ", ".join(f"OP{assign[i] + 1}" for i in mine)
        problems = []
        is_out = name in graph.outs
        for i in mine:
            if bool(carrier_mask & (1 << assign[i])) != is_out:
                role = "a carrier" if not is_out else "not a carrier"
                problems.append(f"OP{assign[i] + 1} is {role} in this algorithm")
        if osc.fixed_hz is not None and osc.fixed_hz > 9772:
            problems.append("fixed frequency clipped to 9772 Hz")
        if problems:
            rows.append(Row("osc", name, "approximated", f"{slots}; " + "; ".join(problems)))
        elif rec.note:
            rows.append(Row("osc", name, "approximated", f"{slots}; {rec.note}"))
        else:
            rows.append(Row("osc", name, "exact", slots))
    slot_of = dict(enumerate(assign))
    for m in graph.mods:
        key = f"{m.src}->{m.dst}"
        if m.src == m.dst:
            mine = [i for i, op in enumerate(ops) if op.osc == m.src]
            if fb_op in mine and fb_src == fb_dst == slot_of[fb_op]:
                rows.append(
                    Row(
                        "mod",
                        key,
                        "approximated",
                        f"self-feedback {ops[fb_op].feedback}/7 (DX7 steps)",
                    )
                )
            elif fb_op in mine:
                rows.append(
                    Row(
                        "mod",
                        key,
                        "approximated",
                        "feedback runs through more than one operator in this algorithm",
                    )
                )
            else:
                rows.append(
                    Row(
                        "mod",
                        key,
                        "dropped",
                        "the voice's one feedback loop is used by another oscillator",
                    )
                )
            continue
        pairs = [(s, d) for (s, d) in edges if ops[s].osc == m.src and ops[d].osc == m.dst]
        have = [p for p in pairs if modulators[slot_of[p[1]]] & (1 << slot_of[p[0]])]
        if len(have) == len(pairs):
            rows.append(Row("mod", key, "exact", f"depth {m.depth:.0f}"))
        elif have:
            rows.append(
                Row(
                    "mod",
                    key,
                    "approximated",
                    f"{len(have)} of {len(pairs)} operator links fit an algorithm",
                )
            )
        else:
            rows.append(
                Row("mod", key, "dropped", "no algorithm has this link alongside the others")
            )
    for a, b in itertools.permutations(range(len(ops)), 2):
        if (
            (a, b) not in edges
            and modulators[slot_of[b]] & (1 << slot_of[a])
            and ops[a].osc != ops[b].osc
        ):
            rows.append(
                Row("mod", f"{ops[a].osc}->{ops[b].osc}", "approximated",
                    f"extra link OP{slot_of[a] + 1}->OP{slot_of[b] + 1} the algorithm forces")
            )  # fmt: skip
    for cycle in graph.cycles():
        rows.append(
            Row(
                "mod",
                "->".join([*cycle, cycle[0]]),
                "dropped",
                "the DX7 has no loops through several operators",
            )
        )
    return rows
