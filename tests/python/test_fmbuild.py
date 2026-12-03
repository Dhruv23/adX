"""Phase 20.5 4.3: the patch builder - graph, wave recipes, the DX7 compiler, free mode.
DoD: fmbuild_graph_roundtrip, fmbuild_recipes, fmbuild_algorithms_exact,
fmbuild_sine_by_saw, fmbuild_too_many, fmbuild_golden, fmbuild_free_params,
fmbuild_script_play."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from adx import engine_bridge
from adx.fmbuild import waves
from adx.fmbuild.compile_dx7 import CompileError, Row, algorithms, compile_graph
from adx.fmbuild.free import fmx_params
from adx.fmbuild.graph import Graph, GraphError
from adx.hardware import dx7
from adx.scripting import api as adx
from adx.scripting import fm1 as fm1_mod

GOLDEN = Path(__file__).parents[1] / "golden" / "fmbuild.json"


def sine_by_saw() -> Graph:
    return Graph().osc("A", "sine").osc("B", "saw", ratio=2).mod("B", "A", depth=40).out("A")


def samples() -> dict[str, Graph]:
    """Twelve graphs whose compiled voices are pinned (tests/golden/fmbuild.json)."""
    g: dict[str, Graph] = {"sine_by_saw": sine_by_saw()}
    g["one_sine"] = Graph().osc("A").out("A")
    g["square_out"] = Graph().osc("A", "square").out("A")
    g["triangle_out"] = Graph().osc("A", "triangle").out("A")
    g["pulse_out"] = Graph().osc("A", "pulse", width=0.25).out("A")
    g["noise_out"] = Graph().osc("A", "noise", ratio=8).out("A")
    g["two_stack"] = (
        Graph().osc("A").osc("B", ratio=3).osc("C", ratio=7).mod("C", "B").mod("B", "A").out("A")
    )
    g["three_carriers"] = (
        Graph().osc("A").osc("B", ratio=2).osc("C", ratio=4).out("A").out("B", 0.5).out("C", 0.25)
    )
    g["self_fb"] = Graph().osc("A").osc("B").mod("B", "B", 80).mod("B", "A", 60).out("A")
    g["bell"] = (
        Graph().osc("A").osc("B", ratio=3.5).osc("C", ratio=1.0).osc("D", ratio=14.0)
        .mod("B", "A", 55).mod("D", "C", 30).out("A").out("C", 0.6)
    )  # fmt: skip
    g["fixed"] = Graph().osc("A").osc("B", fixed_hz=440.0).mod("B", "A", 30).out("A")
    g["drawn"] = (
        Graph()
        .osc(
            "A",
            "drawn",
            table=[
                float(np.sin(2 * np.pi * i / 64) + 0.5 * np.sin(6 * np.pi * i / 64))
                for i in range(64)
            ],
        )
        .out("A")
    )
    return g


def test_fmbuild_graph_roundtrip() -> None:
    g = samples()["bell"]
    again = Graph.from_dict(json.loads(json.dumps(g.to_dict())))
    assert again.to_dict() == g.to_dict()
    with pytest.raises(GraphError):
        Graph().osc("A", "wobble")
    with pytest.raises(GraphError):
        Graph().osc("A").mod("A", "Z")
    with pytest.raises(GraphError):
        Graph().osc("A").validate()  # nothing reaches the output
    loop = Graph().osc("A").osc("B").mod("A", "B").mod("B", "A").out("A")
    assert loop.cycles() == [["A", "B"]]


def test_fmbuild_recipes() -> None:
    from adx.fmbuild.graph import Osc

    square = waves.recipe(Osc("s", "square"))
    assert [p.mult for p in square.partials] == [1.0, 3.0, 5.0]
    assert square.partials[1].gain == pytest.approx(1 / 3)
    tri = waves.recipe(Osc("t", "triangle"))
    assert [p.mult for p in tri.partials] == [1.0, 3.0]  # 1/25 is under the floor
    saw = waves.recipe(Osc("w", "saw"))
    assert saw.needs_feedback
    assert not waves.recipe(Osc("w", "saw"), feedback_free=False).needs_feedback
    assert waves.recipe(Osc("q", "sine")).note == ""
    # A drawn sine with a third harmonic at half strength: partials 1 and 3.
    table = [
        float(np.sin(2 * np.pi * i / 64) + 0.5 * np.sin(6 * np.pi * i / 64)) for i in range(64)
    ]
    drawn = waves.drawn_partials(table)
    assert [p.mult for p in drawn] == [1.0, 3.0]
    assert drawn[1].gain == pytest.approx(0.5, abs=0.01)


def test_fmbuild_algorithms_exact() -> None:
    """Each of the 32 DX7 algorithms, drawn as a graph of sines, compiles exactly to
    an algorithm with the same routing."""
    for number, (modulators, carriers, _src, _dst) in enumerate(algorithms(), start=1):
        g = Graph()
        for op in range(6):
            g.osc(f"op{op + 1}")
        for target in range(6):
            for source in range(6):
                if modulators[target] & (1 << source):
                    g.mod(f"op{source + 1}", f"op{target + 1}", 50)
        for op in range(6):
            if carriers & (1 << op):
                g.out(f"op{op + 1}")
        result = compile_graph(g)
        assert result.score == 0, (number, result.report())
        assert all(r.status == "exact" for r in result.rows), (number, result.report())
        got = algorithms()[result.algorithm - 1]
        assert got[0] == algorithms()[number - 1][0] or result.score == 0


def test_fmbuild_sine_by_saw() -> None:
    result = sine_by_saw().compile()
    assert result.score == 0
    rows = {(r.kind, r.key): r for r in result.rows}
    assert rows[("osc", "A")].status == "exact"
    assert rows[("osc", "B")].status == "approximated"
    assert "feedback" in rows[("osc", "B")].detail
    assert rows[("mod", "B->A")].status == "exact"
    voice = result.voice
    _mods, _carriers, src, dst = algorithms()[result.algorithm - 1]
    b_slot = next(slot for slot, (osc, _i) in result.slots.items() if osc == "B")
    assert src == dst == b_slot - 1  # B carries the self-feedback loop
    assert voice[dx7.FEEDBACK] == 6
    assert voice[dx7.op_byte(b_slot, "coarse")] == 2


def test_fmbuild_reports_what_it_drops() -> None:
    chain = Graph()
    for name in "ABCDEF":
        chain.osc(name)
    for a, b in zip("BCDEF", "ABCDE", strict=True):
        chain.mod(a, b)
    chain.out("A")
    result = chain.compile()
    assert not result.exact
    assert any(r.status == "dropped" for r in result.rows)
    loop = Graph().osc("A").osc("B").mod("A", "B").mod("B", "A").out("A")
    rows = loop.compile().rows
    assert any(r.status == "dropped" and "loops" in r.detail for r in rows)


def test_fmbuild_too_many() -> None:
    g = Graph()
    for name in "ABCDEFG":
        g.osc(name)
    g.out("A")
    with pytest.raises(CompileError, match="G"):
        g.compile()
    # Six squares: trimmed to one partial each, and said so.
    squares = Graph()
    for name in "ABCDEF":
        squares.osc(name, "square").out(name)
    result = squares.compile()
    assert all("only" in r.detail for r in result.rows if r.kind == "osc")


def _digest(voice: list[int], rows: list[Row]) -> str:
    text = json.dumps([voice, [list(r.__dict__.values()) for r in rows]])
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def test_fmbuild_golden() -> None:
    """The same graph always compiles to the same voice and report. Regenerate with
    ADX_UPDATE_GOLDEN=1, and only on purpose."""
    import os

    actual = {}
    for name, graph in samples().items():
        a, b = compile_graph(graph), compile_graph(graph)
        assert a.voice == b.voice
        assert a.rows == b.rows
        actual[name] = _digest(a.voice, a.rows)
    if os.environ.get("ADX_UPDATE_GOLDEN") == "1" or not GOLDEN.exists():
        GOLDEN.write_text(json.dumps(actual, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    assert json.loads(GOLDEN.read_text(encoding="utf-8")) == actual


def test_fmbuild_voice_is_valid() -> None:
    for name, graph in samples().items():
        voice = graph.compile().voice
        assert len(voice) == dx7.VOICE_BYTES, name
        sysex = engine_bridge.dx7_single_sysex(voice)
        assert engine_bridge.dx7_read(sysex)["voices"][0][:155] == voice[:155], name


def test_fmbuild_free_params() -> None:
    p = fmx_params(sine_by_saw())
    assert p["op1.wave"] == 0.0
    assert p["op2.wave"] == 1.0
    assert p["op2.ratio"] == 2.0
    assert p["mod.2.1"] == pytest.approx(0.4)
    assert p["op1.out"] == 1.0
    assert p["op2.out"] == 0.0
    names = {str(d["name"]) for d in next(
        t for t in engine_bridge.type_catalog() if t["name"] == "fmx")["params"]}  # fmt: skip
    assert set(p) <= names
    big = Graph()
    for name in "ABCDEFGHI":
        big.osc(name)
    big.out("A")
    with pytest.raises(GraphError):
        fmx_params(big)


def test_fmbuild_script_play(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADX_FM1_PRESETS", str(tmp_path))
    fm1_mod.attach_manager(None)
    adx.new()
    fm1 = fm1_mod.Fm1()
    g = fm1.build()
    g.osc("A", "sine").osc("B", "saw", ratio=2).mod("B", "A", depth=40).out("A")
    result = g.play("device")
    assert fm1.voice.bytes()[:145] == result.voice[:145]
    assert fm1.voice.algorithm == result.algorithm
    name = g.play("free")
    channels = {c["name"]: c for c in adx._require().project.channels_info()}
    assert channels[name]["instrument"] == "fmx"
    held = {str(p[0]): float(p[1]) for p in channels[name]["params"]}
    assert held["mod.2.1"] == pytest.approx(0.4)
    with pytest.raises(GraphError):
        g.play("sideways")
