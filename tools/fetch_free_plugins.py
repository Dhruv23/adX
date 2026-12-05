"""Fetch and install the free stand-ins for FL Studio's plugins (phase_21.md G4).

    py -3.12 tools/fetch_free_plugins.py            fetch, verify, install everything
    py -3.12 tools/fetch_free_plugins.py --status   what is installed, what is missing
    py -3.12 tools/fetch_free_plugins.py --only ID  one plugin (repeatable)
    py -3.12 tools/fetch_free_plugins.py --pin      fill in missing SHA-256s (maintainer)

Reads tools/free_plugins_manifest.json. Each "url" plugin is downloaded into
%LOCALAPPDATA%/adX/Downloads, its SHA-256 checked (a mismatch is refused), and its plugin
files unpacked into %LOCALAPPDATA%/adX/Plugins/{VST2,VST3,CLAP}/<id>/, which adX always
scans. No installer runs and nothing needs administrator rights: zips are unpacked, MSIs
are extracted with an administrative install, Inno Setup installers with innoextract.

"manual" plugins need an account to download: the owner puts the file in Downloads once
(or installs it with the maker's own app) and this script checks its hash and that the
plugin is where the manifest says. "installed" plugins are only checked.

adX ships to nobody, so nothing here is redistributed (phase_21.md §0).
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tools" / "free_plugins_manifest.json"
FORMAT_DIRS = {"vst2": "VST2", "vst3": "VST3", "clap": "CLAP"}
INNOEXTRACT_URL = (
    "https://github.com/dscharrer/innoextract/releases/download/1.9/innoextract-1.9-windows.zip"
)
INNOEXTRACT_SHA256 = "6989342c9b026a00a72a38f23b62a8e6a22cc5de69805cf47d68ac2fec993065"


def adx_root() -> Path:
    forced = os.environ.get("ADX_FREE_PLUGINS_ROOT")
    if forced:
        return Path(forced)
    # adX's own data folder (LOCALAPPDATA/adX on Windows), through its one helper.
    sys.path.insert(0, str(ROOT / "app"))
    from adx import paths

    return paths.data_dir()


def downloads() -> Path:
    return adx_root() / "Downloads"


def plugins_dir() -> Path:
    return adx_root() / "Plugins"


def load() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def expand(path: str) -> Path:
    env = dict(os.environ)
    env.setdefault("ADXPLUGINS", str(plugins_dir()))
    for key, value in env.items():
        path = path.replace(f"%{key.upper()}%", value)
    return Path(path)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download(url: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    request = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    )
    with urllib.request.urlopen(request, timeout=300) as response, partial.open("wb") as out:
        shutil.copyfileobj(response, out)
    partial.replace(target)


def latest_asset(plugin: dict) -> None:
    """A rolling GitHub release replaces its file: find today's name and pin its hash.
    The pin then holds for that file; TLS to GitHub is the trust for the new one."""
    import re

    parts = plugin["url"].split("/")
    repo, tag = f"{parts[3]}/{parts[4]}", parts[7]
    api = f"https://api.github.com/repos/{repo}/releases/tags/{tag}"
    with urllib.request.urlopen(
        urllib.request.Request(api, headers={"User-Agent": "adx"}), timeout=60
    ) as r:
        assets = json.load(r)["assets"]
    for asset in assets:
        if re.match(plugin["asset"], asset["name"]):
            plugin["url"] = asset["browser_download_url"]
            plugin["sha256"] = ""
            plugin.pop("file", None)
            return
    raise RuntimeError(f"no asset like {plugin['asset']} in {repo} {tag}")


def fetched(plugin: dict, pin: bool) -> Path:
    """The plugin's archive in Downloads, verified."""
    if plugin.get("rolling") and plugin.get("asset"):
        name = plugin["url"].split("?")[0].rsplit("/", 1)[1]
        if not (downloads() / name).exists():
            try:
                urllib.request.urlopen(
                    urllib.request.Request(plugin["url"], method="HEAD"), timeout=60
                )
            except urllib.error.HTTPError:
                latest_asset(plugin)
                pin = True
    name = plugin.get("file") or plugin["url"].split("?")[0].rsplit("/", 1)[1]
    target = downloads() / urllib.request.url2pathname(name).replace("\\", "_")
    want = plugin.get("sha256", "")
    if not target.exists() or (want and sha256(target) != want):
        if plugin["source"] != "url":
            raise RuntimeError(
                f"download {name} from {plugin.get('download_page')} into {downloads()}"
            )
        try:
            download(plugin["url"], target)
        except urllib.error.URLError as error:
            raise RuntimeError(f"{plugin['url']}: {error}") from error
    got = sha256(target)
    if not want:
        if not pin:
            raise RuntimeError("no SHA-256 pinned (run --pin)")
        plugin["sha256"] = got
    elif got != want:
        target.unlink()
        raise RuntimeError(f"SHA-256 {got}, pinned {want}: refused")
    return target


def innoextract() -> Path:
    tool = downloads() / "tools" / "innoextract.exe"
    if tool.exists():
        return tool
    archive = downloads() / "tools" / "innoextract-1.9-windows.zip"
    download(INNOEXTRACT_URL, archive)
    if sha256(archive) != INNOEXTRACT_SHA256:
        archive.unlink()
        raise RuntimeError("innoextract: SHA-256 mismatch")
    with zipfile.ZipFile(archive) as zipped:
        zipped.extract("innoextract.exe", tool.parent)
    return tool


def seven_zip() -> Path:
    """7-Zip reads NSIS installers. Not fetched: it is a common tool, and the owner has it."""
    for base in (os.environ.get("PROGRAMFILES", ""), os.environ.get("PROGRAMW6432", "")):
        candidate = Path(base) / "7-Zip" / "7z.exe"
        if base and candidate.exists():
            return candidate
    found = shutil.which("7z")
    if found:
        return Path(found)
    raise RuntimeError("an NSIS installer needs 7-Zip (7z.exe)")


def unpack(archive: Path, kind: str, into: Path) -> None:
    """Every file the archive or installer holds, under `into`, without running it."""
    if kind == "zip":
        with zipfile.ZipFile(archive) as zipped:
            for member in zipped.namelist():
                if ".." in Path(member).parts:
                    raise RuntimeError(f"{archive.name}: unsafe path {member}")
            zipped.extractall(into)
    elif kind == "msi":
        subprocess.run(
            ["msiexec", "/a", str(archive), "/qn", f"TARGETDIR={into}"], check=True, timeout=600
        )
    elif kind == "inno":
        subprocess.run(
            [str(innoextract()), "--silent", "--extract", "--output-dir", str(into), str(archive)],
            check=True,
            timeout=600,
        )
    elif kind == "nsis":
        subprocess.run(
            [str(seven_zip()), "x", "-y", f"-o{into}", str(archive)],
            check=True,
            timeout=600,
            capture_output=True,
        )
    elif kind.startswith("zip+"):
        inner_kind = kind.split("+", 1)[1]
        staging = into / "_zip"
        unpack(archive, "zip", staging)
        inner = [
            p
            for p in staging.rglob("*")
            if p.suffix.lower() in (".exe", ".msi") and "__macosx" not in p.as_posix().lower()
        ]
        if len(inner) != 1:
            raise RuntimeError(f"{archive.name}: expected one installer inside, found {len(inner)}")
        unpack(inner[0], inner_kind, into)
    else:
        raise RuntimeError(f"unknown archive kind {kind}")


def is_vst2(path: Path) -> bool:
    # The PE export check the scanner makes, without loading the DLL: VSTPluginMain in
    # the export name table. A substring test is enough to sort a plugin from its helpers.
    data = path.read_bytes()
    return data[:2] == b"MZ" and (b"VSTPluginMain\x00" in data or b"\x00main\x00" in data)


def pe_machine(path: Path) -> str:
    data = path.read_bytes()[:4096]
    if data[:2] != b"MZ":
        return "?"
    at = int.from_bytes(data[0x3C:0x40], "little")
    machine = int.from_bytes(data[at + 4 : at + 6], "little")
    return {0x14C: "x86", 0x8664: "x64", 0xAA64: "arm64"}.get(machine, "?")


def install(plugin: dict, archive: Path) -> list[Path]:
    """Unpacks `archive` and copies the plugin files the manifest picks."""
    placed: list[Path] = []
    with tempfile.TemporaryDirectory(prefix="adx-free-") as temp:
        staging = Path(temp)
        unpack(archive, plugin["archive"], staging)
        for fmt, patterns in plugin["pick"].items():
            dest = plugins_dir() / FORMAT_DIRS[fmt] / plugin["id"]
            picked: set[Path] = set()
            shutil.rmtree(dest, ignore_errors=True)
            for pattern in patterns:
                for found in sorted(staging.rglob("*")):
                    rel = found.relative_to(staging).as_posix()
                    if not fnmatch.fnmatch(rel.lower(), pattern.lower()):
                        continue
                    if any(parent in picked for parent in found.parents):
                        continue  # inside a bundle already copied
                    if fmt == "vst2" and (found.is_dir() or not is_vst2(found)):
                        continue
                    if fmt == "vst2" and plugin.get("bits") and pe_machine(found) != plugin["bits"]:
                        continue
                    target = dest / found.name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if found.is_dir():
                        shutil.copytree(found, target, dirs_exist_ok=True)
                    else:
                        shutil.copy2(found, target)
                    placed.append(target)
                    picked.add(found)
            if not any(p.is_relative_to(dest) for p in placed):
                raise RuntimeError(f"no {fmt} file matched {patterns}")
    return placed


def present(plugin: dict) -> dict[str, bool]:
    if plugin["source"] == "url":
        return {
            fmt: any((plugins_dir() / FORMAT_DIRS[fmt] / plugin["id"]).glob("*"))
            for fmt in plugin["pick"]
        }
    return {fmt: expand(path).exists() for fmt, path in plugin.get("formats", {}).items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--only", action="append", default=[])
    parser.add_argument("--pin", action="store_true")
    parser.add_argument("--json", action="store_true", help="--status as JSON")
    args = parser.parse_args()
    manifest = load()
    chosen = [p for p in manifest["plugins"] if not args.only or p["id"] in args.only]
    if args.status:
        rows = [
            {"id": p["id"], "name": p["name"], "source": p["source"], "present": present(p)}
            for p in chosen
        ]
        if args.json:
            print(json.dumps(rows, indent=1))
        else:
            for row in rows:
                state = ", ".join(
                    f"{k}:{'ok' if v else 'MISSING'}" for k, v in row["present"].items()
                )
                print(f"{row['id']:<24} {row['source']:<9} {state}")
        return 0 if all(all(r["present"].values()) for r in rows) else 1
    failed = 0
    for plugin in chosen:
        try:
            if plugin.get("pending"):
                print(
                    f"{plugin['id']}: waiting on the owner's download ({plugin['download_page']})"
                )
                continue
            if plugin["source"] == "installed":
                ok = present(plugin)
                print(f"{plugin['id']}: installed {ok}")
                continue
            archive = fetched(plugin, args.pin)
            if plugin["source"] == "manual":
                print(f"{plugin['id']}: {archive.name} verified; installed {present(plugin)}")
                continue
            placed = install(plugin, archive)
            print(f"{plugin['id']}: {len(placed)} file(s) into {plugins_dir()}")
        except (RuntimeError, OSError, subprocess.SubprocessError, zipfile.BadZipFile) as error:
            failed += 1
            print(f"{plugin['id']}: FAILED - {error}", file=sys.stderr)
    if args.pin or any(p.get("rolling") for p in chosen):
        MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
