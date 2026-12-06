"""Install the FM-1 firmware catalog (phase_11.5.md 3, phase_21.md F2).

No machine-readable list of FM-1 firmwares exists, so the catalog is the checked-in
manifest next to this file, pinned by hand. This checks it and copies it into adX's
firmware cache, where the Hardware panel reads it (adx.hardware.fm1.firmware). An
entry is installable only with a download URL and its SHA-256; everything else is a
link card.

    py -3.12 tools/fetch_fm1_firmware_catalog.py            # check, then install
    py -3.12 tools/fetch_fm1_firmware_catalog.py --check    # check only
    py -3.12 tools/fetch_fm1_firmware_catalog.py --verify   # also download and hash
                                                            # every installable entry
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path(__file__).with_name("fm1_firmware_manifest.json")


def problems(manifest: dict[str, Any]) -> list[str]:
    """What is wrong with the manifest ([] when nothing)."""
    found: list[str] = []
    if manifest.get("version") != 1:
        found.append("version must be 1")
    entries = manifest.get("entries")
    if not isinstance(entries, list) or not entries:
        return [*found, "no entries"]
    seen: set[tuple[str, str]] = set()
    for entry in entries:
        name = str(entry.get("name", ""))
        if not name or not entry.get("version"):
            found.append(f"an entry without a name or version: {entry}")
            continue
        key = (name, str(entry["version"]))
        if key in seen:
            found.append(f"{name} {entry['version']} is listed twice")
        seen.add(key)
        url, sha = str(entry.get("url", "")), str(entry.get("sha256", ""))
        if url and not re.fullmatch(r"[0-9a-fA-F]{64}", sha):
            found.append(f"{name}: a download URL needs its SHA-256 pinned")
        if entry.get("open_source") and not url:
            found.append(f"{name}: open_source without a download URL")
        if not url and not entry.get("page"):
            found.append(f"{name}: neither a download nor a page")
    return found


def verify(manifest: dict[str, Any]) -> list[str]:
    """Download every installable entry and check its hash."""
    import urllib.request

    found = []
    for entry in manifest["entries"]:
        if not entry.get("url"):
            continue
        request = urllib.request.Request(entry["url"], headers={"User-Agent": "adX catalog"})
        with urllib.request.urlopen(request, timeout=60) as response:
            digest = hashlib.sha256(response.read()).hexdigest()
        if digest != str(entry["sha256"]).lower():
            found.append(f"{entry['name']}: SHA-256 {digest}, manifest {entry['sha256']}")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="check only, install nothing")
    parser.add_argument("--verify", action="store_true", help="download and hash packages")
    args = parser.parse_args(argv)

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    found = problems(manifest)
    if args.verify and not found:
        found = verify(manifest)
    for problem in found:
        print(f"error: {problem}", file=sys.stderr)
    if found:
        return 1
    if args.check:
        print(f"{MANIFEST.name}: {len(manifest['entries'])} entries, ok")
        return 0
    sys.path.insert(0, str(ROOT / "app"))
    from adx.hardware.fm1.firmware import FirmwareCatalog

    catalog = FirmwareCatalog()
    catalog.cache.mkdir(parents=True, exist_ok=True)
    catalog.manifest_path.write_text(MANIFEST.read_text(encoding="utf-8"), encoding="utf-8")
    entries = catalog.load()
    print(f"installed {len(entries)} entries to {catalog.manifest_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
