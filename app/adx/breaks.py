"""A drum break, sliced into a Slicer preset (phase_18.md 4.2).

The browser's drop target (P18-1) and tools/packs/import_break.py share this: the break is
cut at its onsets (the engine's onset detector), one choking slice per key from C3, each
at least 20 ms (a closer onset joins the slice before it), its tempo the engine's estimate.
The same WAV gives the same slice points every time.
"""

from __future__ import annotations

import re
from pathlib import Path

from adx.testing.wav import read_wav

MIN_SLICE = 0.020  # seconds
#: What the browser takes as a break.
AUDIO_SUFFIXES = (".wav",)


def slice_points(path: Path) -> tuple[list[int], int, int]:
    """Onset frames (the first at 0), the frame count, the rate."""
    from adx import engine_bridge

    audio, rate = read_wav(path)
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


def name_for(wav: Path) -> str:
    return wav.stem.replace("_", " ").title()


def file_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") + ".adxpreset"


def import_dropped(wav: Path, folder: Path, pack: str = "user") -> tuple[Path, int, float]:
    """`wav` sliced into `folder` as a Slicer preset named after the file; the preset's
    path, how many slices, and the tempo."""
    name = name_for(wav)
    points, frames, _rate = slice_points(wav)
    bpm = estimate(wav)
    text = preset_text(
        name,
        pack,
        bpm,
        zones_for(wav.as_posix(), points, frames, 48),
        "",
        f"{name}: {wav.name}, sliced on drop into the browser.",
    )
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / file_name(name)
    target.write_text(text, encoding="utf-8", newline="\n")
    return target, len(points), bpm
