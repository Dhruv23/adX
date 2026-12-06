"""The packs of Phases 14-19, the checks every pack gets (phase_14.md 6 and its
successors): `pack_<id>_loads` (every rack inserts with no diagnostic, every template
and demo loads clean), `pack_loudness_window`, `pack_<id>_fallbacks` and
`pack_<id>_demo_renders`. Golden hashes, the allocator run and the CPU budgets are the
C++ side's (tests/cpp/render/test_golden_racks.cpp, test_golden_units.cpp)."""

from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys
import time

import numpy as np
import pytest

from adx import engine_bridge
from adx.engine_bridge import Project

REPO = pathlib.Path(__file__).resolve().parents[2]
PACKS_DIR = REPO / "engine" / "preset" / "packs"
PACKS = str(PACKS_DIR)
BLANK = '[PROJECT]\nADX_VERSION=2\n\n[MIXER]\nINSERT 1 name="Master"\n'

#: pack id -> (plan, the least number of presets + racks it ships, chains it ships).
SPECS: dict[str, tuple[str, int, int]] = {
    "hyperpop": ("phase_14.md", 55, 9),
    "hardcore": ("phase_15.md", 66, 6),
    "classical": ("phase_16.md", 110, 6),
    "ambient": ("phase_17.md", 44, 6),
    "breakcore": ("phase_18.md", 40, 6),
    "phonk": ("phase_19.md", 19, 3),
    "vocal": ("phase_19.md", 12, 8),
}
BUILT = [p for p in SPECS if (PACKS_DIR / p / "pack.adxpack").is_file()]


def files(pack: str, pattern: str) -> list[pathlib.Path]:
    return sorted((PACKS_DIR / pack).rglob(pattern))


def all_racks() -> list[pathlib.Path]:
    return [r for p in BUILT for r in files(p, "*.adxrack")]


def all_sounds() -> list[pathlib.Path]:
    sounds = []
    for p in BUILT:
        for f in [*files(p, "*.adxpreset"), *files(p, "*.adxrack")]:
            text = f.read_text(encoding="utf-8")
            if f.parent.name == "chains" or (f.suffix == ".adxrack" and "[LAYER" not in text):
                continue
            sounds.append(f)
    return sounds


def songs() -> list[pathlib.Path]:
    out = [t for p in BUILT for t in files(p, "templates/*.adx")]
    return out + [REPO / "docs" / "examples" / f"{p}_demo.adx" for p in BUILT]


def ident(path: pathlib.Path) -> str:
    return f"{path.parents[1].name}/{path.stem}" if path.parent.name != "examples" else path.stem


@pytest.mark.parametrize("pack", BUILT)
def test_pack_contents(pack: str) -> None:
    """The manifest names the pack and core, and the pack ships what its plan counts."""
    plan, least, chains = SPECS[pack]
    manifest = (PACKS_DIR / pack / "pack.adxpack").read_text(encoding="utf-8")
    assert f"ID={pack}" in manifest
    assert plan in manifest
    presets = engine_bridge.scan_presets([str(PACKS_DIR / pack)])
    racks = engine_bridge.scan_racks([str(PACKS_DIR / pack)])
    assert all(p["pack"] == pack for p in presets + racks)
    effect_only = [r for r in racks if str(r["category"]).startswith("Chain")]
    assert len(effect_only) >= chains
    assert len(presets) + len(racks) - len(effect_only) >= least, (len(presets), len(racks))
    if pack != "vocal":
        assert "REQUIRES=adx>=0.1, core" in manifest
    # Preset names describe sounds, never artists (phase_14.md 8).
    artists = ("porter", "madeon", "ninajirachi", "sophie", "glaive", "underscores", "stakillaz")
    for item in presets + racks:
        if pack == "phonk" and "Stakillaz" in str(item["name"]):
            continue
        assert not any(a in str(item["name"]).lower() for a in artists), item["name"]


@pytest.mark.parametrize("rack", all_racks(), ids=ident)
def test_pack_racks_insert(rack: pathlib.Path) -> None:
    """pack_<id>_loads, for racks: each inserts into an empty project as one step, with
    no diagnostic and every layer's preset resolved."""
    project, _ = Project.loads(BLANK)
    depth = project.undo_depth()
    result = project.insert_rack(str(rack), [PACKS])
    # Where a layer's sound library is not installed (CI) it plays its fallback and says
    # so, once: ADX3006. Nothing else may be reported.
    found = [d for d in result.get("diagnostics", []) if d.get("code") != "ADX3006"]
    assert not found, found
    assert not result.get("unresolved"), result.get("unresolved")
    assert project.undo_depth() == depth + 1


@pytest.mark.parametrize("song", songs(), ids=ident)
def test_pack_songs_load(song: pathlib.Path) -> None:
    """Templates and demos load with no diagnostic and have notes to play."""
    assert song.is_file(), song
    project, diagnostics = Project.load(str(song))
    assert not diagnostics, diagnostics
    assert project.info()["length_seconds"] > 4.0
    assert project.channels()


def _system_gm_bank() -> pathlib.Path:
    """The Windows GS bank the gm instrument plays (Sf2Parser.cpp systemGmBank)."""
    return pathlib.Path(os.environ.get("SYSTEMROOT", "C:/Windows")) / "System32/drivers/gm.dls"


def _libraries(sound: pathlib.Path) -> set[str]:
    """Every lib://<name>/ the sound reads, its own zones or a preset it layers (sampler or
    slicer alike)."""
    pattern = re.compile(r"lib://([^/\"]+)/")
    text = sound.read_text(encoding="utf-8")
    names = set(pattern.findall(text))
    for p in engine_bridge.scan_presets([PACKS]):
        if f'PRESET="{p["pack"]}/{p["name"]}"' in text:
            names |= set(pattern.findall(pathlib.Path(str(p["path"])).read_text("utf-8")))
    return names


@pytest.mark.parametrize("sound", all_sounds(), ids=ident)
def test_pack_loudness_window(sound: pathlib.Path) -> None:
    """Every audition within the taxonomy's window of its category's target. A sound that
    samples a library is measured only where the library is installed (not CI)."""
    sys.path.insert(0, str(REPO / "tools" / "packs"))
    import audition
    from fetch_libraries import LIBRARIES, store_root

    from adx import taxonomy

    text = sound.read_text("utf-8")
    if "TYPE=voice" in text or sound.parent.name == "stacks":
        pytest.skip("a Voice sound is silent without the user's voicebank (phase_19.md 6)")
    if "TYPE=gm" in text.splitlines() and not _system_gm_bank().is_file():
        pytest.skip("a GM layer plays the Windows GS bank, which this machine does not have")
    needed = _libraries(sound)
    folders = [LIBRARIES[n].folder if n in LIBRARIES else n for n in needed]
    if folders and not all((store_root() / f).is_dir() for f in folders):
        pytest.skip("samples a library that is not in the library store")
    result = audition.audition(sound, out=REPO / "build" / "packs-audition")
    target = taxonomy.category(result["category"]).loudness_target
    assert abs(float(result["lufs"]) - target) <= taxonomy.LOUDNESS_WINDOW, (
        f"{sound.stem}: {result['lufs']:.1f} LUFS, target {target}"
    )


#: Run in its own process: library lookups are remembered per process, so the empty
#: store has to be the only one it has seen.
_FALLBACK_PROBE = """
import json, sys
sys.path.insert(0, sys.argv[1])
from adx import engine_bridge
from adx.engine_bridge import Project
blank = ('[PROJECT]\\nADX_VERSION=2\\n\\n'
         '[CHANNEL S]\\nINSTRUMENT=sampler\\nOUTPUT=insert.1\\n\\n'
         '[MIXER]\\nINSERT 1 name="Master"\\n')
out = {}
for preset in engine_bridge.scan_presets([sys.argv[2]]):
    if preset["type"] != "sampler" or not preset["fallback"]:
        continue
    project, _ = Project.loads(blank)
    diagnostics = project.apply_preset(int(project.channels_info()[0]["id"]), str(preset["path"]))
    out[preset["name"]] = [d.get("code") for d in diagnostics]
print(json.dumps(out))
"""

SAMPLED_PACKS = [
    p
    for p in BUILT
    if any(s["type"] == "sampler" for s in engine_bridge.scan_presets([str(PACKS_DIR / p)]))
]


@pytest.mark.parametrize("pack", SAMPLED_PACKS)
def test_pack_fallbacks(pack: str, tmp_path: pathlib.Path) -> None:
    """With no library store, every sampled preset names a synthesized fallback, and
    loading it raises exactly one diagnostic: the missing library (ADX3006)."""
    everything = {f"{p['pack']}/{p['name']}": p for p in engine_bridge.scan_presets([PACKS])}
    sampled = [
        p
        for p in engine_bridge.scan_presets([str(PACKS_DIR / pack)])
        if p["type"] == "sampler" and "lib://" in pathlib.Path(str(p["path"])).read_text("utf-8")
    ]
    for preset in sampled:
        fallback = str(preset["fallback"])
        assert fallback in everything, f"{preset['name']} falls back to {fallback!r}"
        assert everything[fallback]["type"] != "sampler", preset["name"]
    env = {**os.environ, "ADX_LIBRARY_STORE": str(tmp_path / "empty")}
    done = subprocess.run(
        [sys.executable, "-c", _FALLBACK_PROBE, str(REPO / "app"), str(PACKS_DIR / pack)],
        capture_output=True,
        text=True,
        env=env,
        check=True,
        timeout=600,
    )
    codes = json.loads(done.stdout.strip().splitlines()[-1])
    for preset in sampled:
        assert codes.get(str(preset["name"])) == ["ADX3006"], (
            preset["name"],
            codes.get(preset["name"]),
        )


@pytest.mark.parametrize("pack", BUILT)
def test_pack_demo_renders(pack: str, tmp_path: pathlib.Path) -> None:
    """docs/examples/<pack>_demo.adx loads clean and renders offline bit-identically to
    the realtime engine's capture of the same project (pack_<id>_demo_renders)."""
    from adx.engine_bridge import Engine
    from adx.testing import glitch
    from adx.testing.wav import read_wav

    demo = REPO / "docs" / "examples" / f"{pack}_demo.adx"
    project, diagnostics = Project.load(str(demo))
    assert not diagnostics, diagnostics
    seconds = min(10.0, float(project.info()["length_seconds"]))
    path = tmp_path / "offline.wav"
    engine_bridge.render_to_file(project, str(path), tail_seconds=0.0)
    offline, _rate = read_wav(path)
    engine = Engine(loopback=0)
    engine.set_project(project)
    # The export starts on the timeline (P19-4); the live output is the graph's latency late.
    latency = engine.latency_samples()
    engine.wait_samples()  # as the offline render does: no zone may still be loading
    engine.start()
    try:
        engine.capture_start()
        engine.play()
        rendered = 0
        for block in range(int(seconds * 48000 / 256)):
            engine.render_offline(256)
            rendered += 256
            if block % 16 == 15:
                deadline = time.monotonic() + 5.0
                while engine.capture_frames() < rendered and time.monotonic() < deadline:
                    time.sleep(0.002)
        result = engine.capture_stop()
        assert int(result["lost"]) == 0
    finally:
        engine.stop()
    captured = np.asarray(result["samples"], dtype=np.float32).reshape(-1, 2)
    sys.path.insert(0, str(REPO / "tools" / "packs"))
    from fetch_libraries import LIBRARIES, store_root

    folders = [LIBRARIES[n].folder if n in LIBRARIES else n for n in _libraries(demo)]
    if all((store_root() / f).is_dir() for f in folders):
        # Without its libraries (CI) a sampled demo may be silent; it must still match.
        assert float(np.abs(captured).max()) > 0.01
    captured = captured[latency:]
    assert glitch.bit_identical(captured, offline[: len(captured)])
