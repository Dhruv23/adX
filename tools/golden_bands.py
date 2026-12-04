"""Compare two golden band files written under ADX_GOLDEN_BANDS.

A deliberate golden re-baseline (phase_21.md §3 B2) moves hashes but must not move
what the renders sound like: per golden, the spectral centroid stays within 0.5 %
and the K-weighted loudness within 0.1 LU.

    py -3.12 tools/golden_bands.py before.txt after.txt
"""

from __future__ import annotations

import sys
from pathlib import Path

CENTROID_TOLERANCE = 0.005
LOUDNESS_TOLERANCE = 0.1
# Below this the render is silence or a tail; its centroid is noise.
SILENT_LUFS = -90.0


def read(path: Path) -> dict[str, tuple[float, float]]:
    rows: dict[str, tuple[float, float]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 3:
            rows[parts[0]] = (float(parts[1]), float(parts[2]))
    return rows


def compare(
    before: dict[str, tuple[float, float]], after: dict[str, tuple[float, float]]
) -> list[str]:
    failures = []
    for name, (centroid, loudness) in sorted(before.items()):
        if name not in after:
            failures.append(f"{name}: missing after")
            continue
        centroid2, loudness2 = after[name]
        if loudness < SILENT_LUFS and loudness2 < SILENT_LUFS:
            continue
        if abs(loudness2 - loudness) > LOUDNESS_TOLERANCE:
            failures.append(f"{name}: loudness {loudness:.3f} -> {loudness2:.3f} LU")
        if centroid > 0 and abs(centroid2 - centroid) / centroid > CENTROID_TOLERANCE:
            failures.append(f"{name}: centroid {centroid:.1f} -> {centroid2:.1f} Hz")
    for name in sorted(set(after) - set(before)):
        failures.append(f"{name}: new after")
    return failures


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    before = read(Path(argv[1]))
    after = read(Path(argv[2]))
    failures = compare(before, after)
    for failure in failures:
        print(failure)
    print(f"{len(before)} goldens, {len(failures)} outside the band")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
