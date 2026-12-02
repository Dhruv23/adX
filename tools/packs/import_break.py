"""A drum break, sliced for the Slicer (phase_18.md 4.2).

    python tools/packs/import_break.py BREAK.wav [--bpm 112] [--name NAME] [--pack user]
        [--base C3] [--out DIR] [--render-variants] [--lib lib://user/breaks/x.wav]

The tempo comes from the engine's BPM estimate unless --bpm is given. The break is cut
at its onsets (the engine's onset detector), one slice per key from --base, choking,
each slice at least 20 ms (a closer onset joins the slice before it). The output is a
Slicer preset - zones on the slices, `choke=1`, its source tempo in TEMPO_HINT - written
to the user preset folder unless --out says otherwise.

--render-variants adds, above the plain slices, each slice pitched -12..+12 in steps of
4 and reversed, rendered to WAVs beside the source: the "resample it again" loop.

The same WAV gives the same slice points every time (import_break_roundtrip).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "app"))

from wavio import read_any, write_wav  # noqa: E402

MIN_SLICE = 0.020  # seconds


def note_number(name: str) -> int:
    m = re.fullmatch(r"([A-G])([#b]?)(-?\d+)", name)
    if m is None:
        return int(name)
    base = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[m.group(1)]
    return base + {"#": 1, "b": -1, "": 0}[m.group(2)] + (int(m.group(3)) + 1) * 12


def slice_points(path: Path) -> tuple[list[int], int, int]:
    """Onset frames (the first at 0), the frame count, the rate."""
    from adx import engine_bridge

    audio, rate = read_any(path)
    frames = len(audio)
    onsets = sorted(float(t) for t in engine_bridge.detect_onsets(str(path)))
    points = [0]
    for t in onsets:
        frame = round(t * rate)
        if frame - points[-1] >= MIN_SLICE * rate and frames - frame >= MIN_SLICE * rate:
            points.append(frame)
    return points, frames, rate


def estimate(path: Path) -> float:
    from adx import engine_bridge

    bpm = engine_bridge.estimate_bpm(str(path))
    return float(bpm) if bpm else 120.0


def zones_for(lib_path: str, points: list[int], frames: int, base: int) -> list[str]:
    zones = []
    for i, start in enumerate(points):
        end = points[i + 1] if i + 1 < len(points) else frames
        key = base + i
        if key > 127:
            break
        zones.append(f'ZONE "{lib_path}" key={key} root={key} start={start} end={end}')
    return zones


def variants(
    path: Path, points: list[int], frames: int, rate: int, base: int, lib_dir: str
) -> list[str]:
    """Each slice at -12..+12 semitones (every 4) and reversed, above the plain slices."""
    audio, _ = read_any(path)
    zones = []
    key = base + len(points)
    out_dir = path.parent / f"{path.stem}-variants"
    out_dir.mkdir(exist_ok=True)
    for i, start in enumerate(points):
        end = points[i + 1] if i + 1 < len(points) else frames
        piece = audio[start:end]
        renders = {f"rev{i:02d}": piece[::-1]}
        for semis in range(-12, 13, 4):
            if semis == 0:
                continue
            ratio = 2 ** (semis / 12)
            idx = np.arange(0, len(piece) - 1, ratio)
            renders[f"p{semis:+d}_{i:02d}"] = np.stack(
                [np.interp(idx, np.arange(len(piece)), piece[:, c]) for c in range(piece.shape[1])],
                axis=1,
            )
        for name, data in renders.items():
            if key > 127:
                return zones
            target = out_dir / f"{name}.wav"
            write_wav(target, np.clip(data, -1, 1), rate)
            zones.append(f'ZONE "{lib_dir}/{path.stem}-variants/{name}.wav" key={key} root={key}')
            key += 1
    return zones


def preset_text(
    name: str, pack: str, bpm: float, zones: list[str], fallback: str, comment: str
) -> str:
    lines = [
        f"# {comment}",
        "[PRESET]",
        f'NAME="{name}"',
        "TYPE=slicer",
        f"PACK={pack}",
        "CATEGORY=Drums/Break",
        "TAGS=break, sliced",
        "ROOT_HINT=C3",
        f"TEMPO_HINT={bpm:g}",
    ]
    if fallback:
        lines.append(f'FALLBACK="{fallback}"')
    lines += ["", "[PARAMS]", "choke=1", "oneShot=1", "env.release=0.01", "", "[ZONES]", *zones]
    return "\n".join(lines) + "\n"


def import_break(
    wav: Path,
    name: str,
    pack: str,
    bpm: float | None = None,
    base: int = 48,
    lib_path: str = "",
    render_variants: bool = False,
    fallback: str = "",
    comment: str = "",
) -> tuple[str, list[int], float]:
    points, frames, rate = slice_points(wav)
    tempo = bpm if bpm else estimate(wav)
    path = lib_path or wav.as_posix()
    zones = zones_for(path, points, frames, base)
    if render_variants:
        zones += variants(wav, points, frames, rate, base, path.rsplit("/", 1)[0])
    text = preset_text(
        name,
        pack,
        tempo,
        zones,
        fallback,
        comment or f"{name}: {wav.name}, sliced by tools/packs/import_break.py.",
    )
    return text, points, tempo


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("wav", type=Path)
    parser.add_argument("--bpm", type=float)
    parser.add_argument("--name")
    parser.add_argument("--pack", default="user")
    parser.add_argument("--base", default="C3")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--lib", default="")
    parser.add_argument("--render-variants", action="store_true")
    args = parser.parse_args(argv)
    name = args.name or args.wav.stem.replace("_", " ").title()
    text, points, bpm = import_break(
        args.wav, name, args.pack, args.bpm, note_number(args.base), args.lib, args.render_variants
    )
    if args.out is None:
        # A folder for the user's presets; add it under Preferences > Paths > Presets.
        from adx import paths

        out = paths.data_dir() / "presets" / args.pack
    else:
        out = args.out
    out.mkdir(parents=True, exist_ok=True)
    target = out / (re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") + ".adxpreset")
    target.write_text(text, encoding="utf-8", newline="\n")
    print(f"{len(points)} slices at {bpm:.1f} BPM -> {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
