"""Measures the pitch of every sampled zone in a pack against the key it is mapped to
(phase_16.md 6, tuning_a440).

    python tools/packs/measure_tuning.py classical [--write tools/packs/classical_tuning.json]

Each zone's sample is read from the library store; its fundamental over the steady part
(0.25-0.75 s, or the middle half of a short sample) is found by autocorrelation with
parabolic interpolation, and compared with the zone's root and tune. The result is the
deviation in cents per sample path - what build_classical.py subtracts from a zone's
tune when it is between 3 and 60 cents (more is a mis-mapped row, reported, not hidden).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
REPO = HERE.parents[1]

from fetch_libraries import LIBRARIES, store_root  # noqa: E402
from wavio import read_any  # noqa: E402


def hz(key: float) -> float:
    return 440.0 * 2 ** ((key - 69) / 12)


def fundamental(x: np.ndarray, rate: int, expect: float) -> float:
    """Autocorrelation pitch near `expect` (within a fifth either way)."""
    n = len(x)
    if n < 2048:
        return 0.0
    x = x - x.mean()
    x = x * np.hanning(n)
    spec = np.fft.rfft(x, 2 * n)
    ac = np.fft.irfft(np.abs(spec) ** 2)[:n]
    lo = max(2, int(rate / (expect * 1.5)))
    hi = min(n - 2, int(rate / (expect / 1.5)))
    if hi <= lo + 2:
        return 0.0
    i = lo + int(np.argmax(ac[lo:hi]))
    a, b, c = ac[i - 1], ac[i], ac[i + 1]
    shift = 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) != 0 else 0.0
    return rate / (i + shift)


def read_audio(path: Path) -> tuple[np.ndarray, int]:
    """A WAV directly; anything else (Salamander's FLAC) through ffmpeg."""
    if path.suffix.lower() == ".wav":
        return read_any(path)
    import subprocess
    import tempfile

    with tempfile.TemporaryDirectory() as scratch:
        out = Path(scratch) / "x.wav"
        subprocess.run(
            ["ffmpeg", "-v", "quiet", "-i", str(path), "-c:a", "pcm_f32le", str(out)],
            check=True,
        )
        return read_any(out)


def measure(path: Path, root: int, tune: float) -> float | None:
    try:
        audio, rate = read_audio(path)
    except (ValueError, OSError):
        return None
    x = np.asarray(audio, dtype=np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    seconds = len(x) / rate
    long_enough = seconds >= 1.0
    seg = (
        x[int(0.25 * rate) : int(0.75 * rate)] if long_enough else x[len(x) // 4 : 3 * len(x) // 4]
    )
    if np.sqrt(np.mean(seg**2)) < 1e-4:
        return None
    from pitch import harmonic_peak

    # Within a semitone of the root (no octave or fifth errors), over six harmonics (a
    # low string's fundamental is weak). A reading at the edge (+-95 cents or more) is
    # no pitch near the root: an unpitched or mis-mapped sample.
    want = hz(root) * 2 ** (-tune / 1200)
    got = harmonic_peak(seg[: rate // 2], rate, want, harmonics=6, step_cents=0.5)
    if got <= 0:
        return None
    return float(1200 * np.log2(got / want))


def zones_of(preset: Path) -> list[tuple[str, int, float]]:
    """The attack zones' samples, roots and tunes (a release zone is a noise)."""
    out = []
    for m in re.finditer(r'^ZONE "(lib://[^"]+)"([^\n]*)$', preset.read_text("utf-8"), re.M):
        rest = m.group(2)
        if "trigger=release" in rest:
            continue
        root = re.search(r" root=(\d+)", rest)
        tune = re.search(r" tune=(\S+)", rest)
        out.append(
            (m.group(1), int(root.group(1)) if root else 60, float(tune.group(1)) if tune else 0.0)
        )
    return out


def resolve(lib_path: str) -> Path | None:
    m = re.match(r"lib://([^/]+)/(.*)", lib_path)
    if not m or m.group(1) not in LIBRARIES:
        return None
    return store_root() / LIBRARIES[m.group(1)].folder / m.group(2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pack")
    parser.add_argument("--write", type=Path)
    parser.add_argument("--only", default="", help="regex over preset file stems")
    args = parser.parse_args(argv)
    pack = REPO / "engine" / "preset" / "packs" / args.pack
    seen: dict[str, float] = {}
    for preset in sorted(pack.rglob("*.adxpreset")):
        text = preset.read_text("utf-8")
        if "TYPE=sampler" not in text or (args.only and not re.search(args.only, preset.stem)):
            continue
        if "CATEGORY=Drums/" in text:
            continue
        for lib_path, root, _tune in zones_of(preset):
            if lib_path in seen:
                continue
            path = resolve(lib_path)
            if path is None or not path.is_file():
                continue
            cents = measure(path, root, 0.0)
            if cents is not None:
                seen[lib_path] = round(cents, 1)
    off = {k: v for k, v in seen.items() if abs(v) > 8}
    print(f"{len(seen)} samples measured; {len(off)} more than 8 cents off")
    for k, v in sorted(off.items(), key=lambda kv: -abs(kv[1]))[:20]:
        print(f"  {v:+7.1f}  {k}")
    if args.write:
        args.write.write_text(json.dumps(seen, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
