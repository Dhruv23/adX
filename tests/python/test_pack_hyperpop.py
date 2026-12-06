"""The hyperpop pack's own tests (phase_14.md 6): `vocal_chain_latency` (each vocal
chain's delay is reported and compensated) and `gm_set_rendered_deterministic`."""

from __future__ import annotations

import hashlib
import pathlib
import re
import subprocess
import sys

import numpy as np
import pytest

from adx import engine_bridge
from adx.engine_bridge import Engine, Project

REPO = pathlib.Path(__file__).resolve().parents[2]
PACK = REPO / "engine" / "preset" / "packs" / "hyperpop"
pytestmark = pytest.mark.skipif(not PACK.is_dir(), reason="the hyperpop pack is not built")


def chain_slots(rack: pathlib.Path) -> list[str]:
    text = rack.read_text(encoding="utf-8")
    body = text.split("[CHAIN]", 1)[1].split("\n[", 1)[0]
    return [ln[len("SLOT ") :] for ln in body.splitlines() if ln.startswith("SLOT ")]


def project_text(slots: list[str], wet: bool) -> str:
    """A rim hit on the dry channel at beat 2; a second channel, silent unless `wet`,
    through an insert holding `slots`."""
    mixer = "\n".join(f"  SLOT {i + 1} {s}" for i, s in enumerate(slots))
    who = "Wet" if wet else "Dry"
    return (
        "[PROJECT]\nADX_VERSION=2\n\n[TEMPO]\n0:0:0 120\n\n"
        "[CHANNEL Dry]\nINSTRUMENT=drumsynth\nPARAM model=8\nOUTPUT=insert.1\n\n"
        "[CHANNEL Wet]\nINSTRUMENT=drumsynth\nPARAM model=8\nOUTPUT=insert.2\n\n"
        f"[PATTERN P]\nLENGTH=1:0:0\nNOTES {who}\n  C4 0:1:0 0:0:480 110\n\n"
        "[PLAYLIST]\nTRACK 1\n  PATTERN P 0:0:0\n\n"
        f'[MIXER]\nINSERT 1 name="Master"\nINSERT 2 name="Vocal"\n{mixer}\n'
        "ROUTE insert.2 -> insert.1\n"
    )


def onset(path: pathlib.Path) -> int:
    from adx.testing.wav import read_wav

    audio, _ = read_wav(path)
    x = np.abs(audio).max(axis=1)
    return int(np.argmax(x > 0.05 * x.max()))


VOCAL = [
    r for r in sorted((PACK / "chains").glob("*.adxrack")) if "Chain/Vocal" in r.read_text("utf-8")
]


@pytest.mark.parametrize("chain", VOCAL, ids=lambda p: p.stem)
def test_vocal_chain_latency(chain: pathlib.Path, tmp_path: pathlib.Path) -> None:
    """The chain's delay is reported (the engine's slowest path), and compensated: a
    dry channel beside it is held back by exactly that much (Phase 3's PDC), and the
    export trims that much from its start (P19-4), so the dry note lands where it
    would with no chain at all."""
    slots = chain_slots(chain)
    plain, diagnostics = Project.loads(project_text([], wet=False))
    assert not diagnostics
    beside, diagnostics = Project.loads(project_text(slots, wet=False))
    assert not diagnostics, diagnostics
    engine = Engine(loopback=0)
    engine.set_project(beside)
    reported = engine.latency_samples()
    a, b = tmp_path / "plain.wav", tmp_path / "beside.wav"
    engine_bridge.render_to_file(plain, str(a), tail_seconds=0.5)
    engine_bridge.render_to_file(beside, str(b), tail_seconds=0.5)
    shift = onset(b) - onset(a)
    assert reported >= 0
    assert shift == 0, f"{chain.stem}: reported {reported}, dry moved {shift}"


def test_gm_set_rendered_deterministic(tmp_path: pathlib.Path) -> None:
    """Re-rendering a GM-set multisample reproduces its files byte for byte."""
    tool = REPO / "tools" / "packs" / "render_multisample.py"
    hashes = []
    for run in range(2):
        out = tmp_path / f"run{run}"
        subprocess.run(
            [
                sys.executable,
                str(tool),
                str(PACK / "gm" / "gm-celesta.adxrack"),
                "--low",
                "C4",
                "--high",
                "C5",
                "--step",
                "6",
                "--velocities",
                "100",
                "--round-robins",
                "1",
                "--seconds",
                "1",
                "--tail",
                "0.5",
                "--out",
                str(out),
                "--pack",
                "hyperpop",
            ],
            check=True,
            capture_output=True,
            timeout=600,
        )
        digest = hashlib.sha256()
        for f in sorted(out.rglob("*.wav")):
            digest.update(f.read_bytes())
        hashes.append(digest.hexdigest())
        assert list(out.rglob("*.wav")), "nothing rendered"
    assert hashes[0] == hashes[1]


def test_hyperpop_808s_sit_at_g1() -> None:
    """The Phase 13 gate's "too high" 808s: hyperpop's are auditioned at G1."""
    for rack in (PACK / "bass").glob("*808*.adxrack"):
        assert re.search(r"^ROOT_HINT=G1$", rack.read_text("utf-8"), re.M), rack.stem
