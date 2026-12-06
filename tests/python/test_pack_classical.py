"""The classical pack's own tests (phase_16.md 6): the matrix is complete, the
keyswitches mean the same everywhere, ranges have no holes, zones are in tune,
dynamics crossfade smoothly, release zones fire, the orchestra sits where 3 says,
presets fit their memory budget, and the licences hold."""

from __future__ import annotations

import json
import pathlib
import re
import struct
import sys
import types

import numpy as np
import pytest

from adx import engine_bridge
from adx.engine_bridge import Project

REPO = pathlib.Path(__file__).resolve().parents[2]
PACK = REPO / "engine" / "preset" / "packs" / "classical"
pytestmark = pytest.mark.skipif(not PACK.is_dir(), reason="the classical pack is not built")
sys.path.insert(0, str(REPO / "tools" / "packs"))

RATE = 48000


def matrix() -> types.ModuleType:
    import build_classical

    return build_classical


def presets() -> dict[str, dict]:
    return {str(p["name"]): p for p in engine_bridge.scan_presets([str(PACK)])}


def zones(path: pathlib.Path) -> list[str]:
    return [ln for ln in path.read_text("utf-8").splitlines() if ln.startswith("ZONE ")]


def field(zone: str, key: str) -> str | None:
    m = re.search(rf" {key}=(\S+)", zone)
    return m.group(1) if m else None


def keys(text: str) -> set[int]:
    lo, _, hi = text.partition("..")
    return set(range(int(lo), int(hi or lo) + 1))


def library_installed() -> bool:
    from fetch_libraries import LIBRARIES, store_root

    return all(
        (store_root() / LIBRARIES[i].folder).is_dir() for i in ("vsco2ce", "vcsl", "salamander")
    )


def test_classical_matrix_complete() -> None:
    """Every row of 4 has a loadable preset, a (Synth) fallback that is not a sampler,
    and a verdict line in phase_16.md 10."""
    b = matrix()
    found = presets()
    verdicts = (REPO / "plans" / "phase_16.md").read_text("utf-8").split("## 10.", 1)[1]
    for row in b.MATRIX:
        synth = found.get(f"{row.name} (Synth)")
        assert synth is not None, row.name
        assert synth["type"] != "sampler", row.name
        if row.arts:
            main = row.name
            assert main in found, row.name
            assert found[main]["fallback"] == f"classical/{row.name} (Synth)", row.name
        assert f"| {row.name} |" in verdicts, f"{row.name} has no verdict row in phase_16.md 10"
    assert len(b.MATRIX) >= 80


def test_keyswitch_convention() -> None:
    """Every multi-articulation preset switches on the same keys, and each switch key
    plays that articulation's own samples."""
    b = matrix()
    found = presets()
    for row in b.MATRIX:
        if len(row.arts) < 2 or row.name not in found:
            continue
        combined = zones(pathlib.Path(str(found[row.name]["path"])))
        assert combined, row.name
        by_path: dict[str, set[str | None]] = {}
        for z in combined:
            by_path.setdefault(z.split('"')[1], set()).add(field(z, "sw"))
        for art in row.arts:
            single = found.get(f"{row.name} {art}")
            assert single is not None, f"{row.name} {art}"
            for z in zones(pathlib.Path(str(single["path"]))):
                wanted = f"{b.SWITCHES}:{b.ARTICULATION_KEYS[art]}"
                assert wanted in by_path[z.split('"')[1]], (row.name, art)
        # C0 always plays something: the plain sustain, or the ordinary one.
        assert any(
            f":{b.ARTICULATION_KEYS['Sustain']}" in (field(z, "sw") or "") for z in combined
        ), row.name


def test_range_coverage() -> None:
    """Inside a sampled preset's range, every key sounds: no holes between zones (keys
    outside the range are silent by construction)."""
    found = presets()
    for name, p in found.items():
        if p["type"] != "sampler" or str(p["category"]).startswith("Drums"):
            continue
        per_switch: dict[str, set[int]] = {}
        for z in zones(pathlib.Path(str(p["path"]))):
            per_switch.setdefault(field(z, "sw") or "", set()).update(
                keys(field(z, "key") or "0..127")
            )
        for sw, covered in per_switch.items():
            holes = set(range(min(covered), max(covered) + 1)) - covered
            assert not holes, f"{name} [{sw}]: silent keys {sorted(holes)[:8]}"


def test_tuning_a440() -> None:
    """Every measured sampled zone sounds within +-8 cents of its key after its tune
    (tools/packs/measure_tuning.py's readings; a larger miss is a mis-mapped row)."""
    readings = json.loads((REPO / "tools" / "packs" / "classical_tuning.json").read_text("utf-8"))
    checked = 0
    bad = []
    for p in presets().values():
        if p["type"] != "sampler" or str(p["category"]).startswith("Drums"):
            continue
        for z in zones(pathlib.Path(str(p["path"]))):
            cents = readings.get(z.split('"')[1])
            if cents is None or abs(cents) >= 60:
                continue  # not measured, or a mis-mapped sample reported by the tool
            checked += 1
            heard = cents + float(field(z, "tune") or 0)
            if abs(heard) > 8:
                bad.append((p["name"], z.split('"')[1].rsplit("/", 1)[-1], round(heard, 1)))
    assert checked > 500
    assert not bad, bad[:10]


def render(project_text: str, tmp: pathlib.Path, name: str, base: str = "") -> np.ndarray:
    from adx.testing.wav import read_wav

    project, diagnostics = Project.loads(project_text, base)
    assert not diagnostics, diagnostics
    out = tmp / f"{name}.wav"
    engine_bridge.render_to_file(project, str(out), tail_seconds=1.0)
    audio, _ = read_wav(out)
    return audio.mean(axis=1)


def preset_project(preset: pathlib.Path, notes: str, extra: str = "") -> str:
    text = preset.read_text("utf-8")
    params = text.split("[PARAMS]", 1)[1].split("[ZONES]", 1)[0]
    lines = "".join(f"PARAM {ln}\n" for ln in params.strip().splitlines() if "=" in ln)
    zone_lines = "".join(ln + "\n" for ln in zones(preset))
    return (
        "[PROJECT]\nADX_VERSION=2\n\n[TEMPO]\n0:0:0 120\n\n"
        f"[CHANNEL S]\nINSTRUMENT=sampler\n{lines}{zone_lines}OUTPUT=insert.1\n\n"
        f"[PATTERN P]\nLENGTH=4:0:0\nNOTES S\n{notes}\n{extra}\n"
        '[PLAYLIST]\nTRACK 1\n  PATTERN P 0:0:0\n\n[MIXER]\nINSERT 1 name="Master"\n'
    )


@pytest.mark.skipif(not library_installed(), reason="needs VSCO 2 CE")
def test_dynamics_crossfade_smooth(tmp_path: pathlib.Path) -> None:
    """A CC1 sweep over a held sustain: the level steps no more than 0.5 dB beyond what
    the recordings themselves do (the velocity layers crossfade; they do not switch)."""
    preset = next(PACK.rglob("contrabass-solo-non-vibrato.adxpreset"))
    sweep = "AUTOMATION channel.S.dynamics\n  0:0:0 0 linear\n  3:0:0 1\n"
    win = RATE // 20

    def steps(extra: str, start: str, name: str) -> np.ndarray:
        # An automation lane resolves against the channel's own PARAMs: set it first.
        text = preset_project(preset, "  E2 0:0:0 3:2:0 100", extra)
        text = text.replace(
            "INSTRUMENT=sampler\n", f"INSTRUMENT=sampler\nPARAM dynamics={start}\n", 1
        )
        x = render(text, tmp_path, name)
        env = np.array(
            [
                np.sqrt(np.mean(x[i : i + win] ** 2))
                for i in range(int(0.5 * RATE), int(5.5 * RATE), win)
            ]
        )
        return np.abs(np.diff(20 * np.log10(np.maximum(env, 1e-9))))

    swept = steps(sweep, "0", "sweep")
    # Each layer held where the sweep passes it: a bowed note's own swells, its loop seams.
    held = ("0", "0.25", "0.5", "0.75", "1")
    own = np.max([steps("", d, f"held{d}") for d in held], axis=0)
    excess = swept - own
    assert np.max(excess) <= 0.5, (float(np.max(excess)), int(np.argmax(excess)))


@pytest.mark.skipif(not library_installed(), reason="needs the libraries")
def test_release_triggers(tmp_path: pathlib.Path) -> None:
    """Pianos and harpsichords that record release noises play them at note-off."""
    found = 0
    for preset in [*PACK.rglob("concert-grand.adxpreset"), *PACK.rglob("harpsichord-*.adxpreset")]:
        release = [z for z in zones(preset) if "trigger=release" in z]
        if not release:
            continue
        found += 1
        with_rel = render(
            preset_project(preset, "  C4 0:0:0 0:2:0 100"), tmp_path, preset.stem + "a"
        )
        text = preset.read_text("utf-8")
        stripped = tmp_path / preset.name
        stripped.write_text(
            "\n".join(ln for ln in text.splitlines() if "trigger=release" not in ln) + "\n", "utf-8"
        )
        without = render(
            preset_project(stripped, "  C4 0:0:0 0:2:0 100"), tmp_path, preset.stem + "b"
        )
        off = int(1.0 * RATE)
        diff = np.abs(with_rel[off : off + RATE // 2] - without[off : off + RATE // 2]).max()
        assert diff > 1e-3, f"{preset.stem}: the release zone did not sound"
    assert found >= 1


def test_seating_defaults() -> None:
    """The Full Orchestra template seats each section where 3 says."""
    b = matrix()
    text = (PACK / "templates" / "full_orchestra.adx").read_text("utf-8")
    for name, pan in b.ORCHESTRA_PANS.items():
        m = re.search(rf"\[CHANNEL {re.escape(name)}\]\n(?:(?!^\[).*\n)*?PAN=(\S+)", text, re.M)
        assert m is not None, name
        assert float(m.group(1)) == pytest.approx(pan), name


def decoded_bytes(path: pathlib.Path) -> int:
    """Frames x channels x 4: what a sample takes resident, decoded to float."""
    blob = path.read_bytes()[:4096]
    if path.suffix.lower() == ".flac":
        # STREAMINFO: 18 bytes after the 'fLaC' marker and the block header.
        info = blob[8:26]
        channels = ((info[12] >> 1) & 7) + 1
        frames = ((info[13] & 0x0F) << 32) | struct.unpack(">I", info[14:18])[0]
        return frames * channels * 4
    pos = 12
    channels, bits = 2, 16
    while pos + 8 <= len(blob):
        tag, size = blob[pos : pos + 4], struct.unpack_from("<I", blob, pos + 4)[0]
        if tag == b"fmt ":
            channels, bits = (
                struct.unpack_from("<H", blob, pos + 10)[0],
                struct.unpack_from("<H", blob, pos + 22)[0],
            )
        if tag == b"data":
            return size // (bits // 8) * 4
        pos += 8 + size + (size & 1)
    return path.stat().st_size * 2


@pytest.mark.skipif(not library_installed(), reason="needs the libraries")
def test_pack_memory_budget() -> None:
    """Each preset 1.5 GB resident at most; the Full Orchestra template 12 GB."""
    import measure_tuning

    sizes: dict[str, int] = {}
    per_preset: dict[str, int] = {}
    for p in presets().values():
        if p["type"] != "sampler":
            continue
        total = 0
        for z in zones(pathlib.Path(str(p["path"]))):
            lib = z.split('"')[1]
            if lib not in sizes:
                path = measure_tuning.resolve(lib)
                sizes[lib] = decoded_bytes(path) if path is not None and path.is_file() else 0
            total += sizes[lib]
        per_preset[str(p["name"])] = total
    heaviest = max(per_preset.items(), key=lambda kv: kv[1])
    assert heaviest[1] <= 1.5e9, heaviest
    template = (PACK / "templates" / "full_orchestra.adx").read_text("utf-8")
    used = set(re.findall(r'ZONE "(lib://[^"]+)"', template))
    assert sum(sizes.get(u, 0) for u in used) <= 12e9


def test_licence_gate(tmp_path: pathlib.Path) -> None:
    """Only Iowa MIS is unshippable, and it is fetched, never staged (no Iowa MIS file can
    reach the installer); Salamander's and Iowa's credits are carried."""
    import licence_report

    manifest = (PACK / "pack.adxpack").read_text("utf-8")
    assert 'credit="Alexander Holm"' in manifest
    pack = next(p for p in licence_report.packs() if p.id == "classical")
    assert all(a.redistributable for a in pack.assets if "iowamis" not in a.prefix)
    assert 'lib://iowamis/" licence=Iowa-MIS-unrestricted redistributable=no' in manifest
    stage = tmp_path / "stage"
    stage.mkdir()
    assert licence_report.gate(stage) == []
    assert "Alexander Holm" in licence_report.section()
    assert "University of Iowa" in licence_report.section()


def test_iowa_mis_rows_sampled() -> None:
    """P16-1 (phase_21.md E1): the rows VSCO and VCSL lack play Iowa MIS recordings,
    with their synthesized voices kept as fallbacks, and none is tagged known weak."""
    rows = {
        "woodwinds/alto-flute": 1,
        "woodwinds/clarinet-eb": 1,
        "woodwinds/bass-clarinet": 1,
        "band/soprano-sax": 2,
        "band/alto-sax": 2,
        "brass/bass-trombone": 1,
        "percussion/crotales": 1,
    }
    for row, articulations in rows.items():
        text = (PACK / f"{row}.adxpreset").read_text("utf-8")
        assert 'ZONE "lib://iowamis/' in text, row
        folders = set(re.findall(r'ZONE "lib://iowamis/([^"]+)/[^/"]+"', text))
        assert len(folders) == articulations, (row, folders)
        assert "known weak" not in text, row
        assert (PACK / f"{row}-synth.adxpreset").is_file(), row
