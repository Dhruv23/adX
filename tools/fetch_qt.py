"""Fetch the Qt C++ SDK that the scene-graph plugin builds against (phase_5.md 4.3).

PySide6 ships Qt's runtime DLLs but none of its headers or import libraries, and the
piano roll's QQuickItem is C++ (it must not take the GIL on Qt's render thread). So
the plugin is compiled against a Qt SDK of *exactly* PySide6's version and loaded into
PySide6's Qt at run time. This fetches qtbase and qtdeclarative for that version from
download.qt.io into ``.qt/<version>/`` (gitignored), where CMake looks by default.

    python tools/fetch_qt.py              # the version pyproject.toml pins PySide6 to
    python tools/fetch_qt.py --version 6.11.2
    python tools/fetch_qt.py --platform mac   # default: this machine's

On a Mac it reads ``mac_x64/desktop`` and the ``clang_64`` archives: despite the name
they are universal and hold arm64 (phase_20.md 4.1).

aqtinstall is the usual tool for this, but 3.3.0 cannot read the repository layout
Qt adopted in 6.11 (``qt6_6112/qt6_6112_msvc2022_64/``), so this reads it directly.
Archives are kept in ``.qt/dl/`` so CI can cache 200 MB rather than the extracted 2 GB.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
QT_ROOT = REPO_ROOT / ".qt"
REPOSITORY = "https://download.qt.io/online/qtsdkrepository"
MODULES = ("qtbase", "qtdeclarative")
#: Must equal the PySide6 version pyproject.toml pins: a plugin built against a newer
#: Qt than the one that loads it is refused, and the bindings test checks the match.
DEFAULT_VERSION = "6.11.2"


def host_platform() -> str:
    return "mac" if sys.platform == "darwin" else "windows"


def _candidate_urls(version: str, platform: str) -> list[str]:
    tag = version.replace(".", "")
    if platform == "mac":
        base = f"{REPOSITORY}/mac_x64/desktop/qt6_{tag}"
        # 6.11 nests a per-toolchain folder on Windows; the Mac layout has varied, so
        # both shapes are tried.
        return [
            f"{base}/qt6_{tag}/qt.qt6.{tag}.clang_64/",
            f"{base}/qt.qt6.{tag}.clang_64/",
        ]
    base = f"{REPOSITORY}/windows_x86/desktop/qt6_{tag}"
    return [f"{base}/qt6_{tag}_msvc2022_64/qt.qt6.{tag}.win64_msvc2022_64/"]


def _archive_pattern(version: str, module: str, platform: str) -> str:
    if platform == "mac":
        return rf'href="({re.escape(version)}-0-\d+{module}-MacOS-[^"]*\.7z)"'
    return rf'href="({re.escape(version)}-0-\d+{module}-Windows-[^"]*MSVC2022[^"]*X86_64\.7z)"'


def _archive_names(version: str, platform: str) -> tuple[str, list[str]]:
    """The package folder's URL and the module archives in it."""
    tried: list[str] = []
    for url in _candidate_urls(version, platform):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                listing = response.read().decode("utf-8", "replace")
        except OSError:
            tried.append(url)
            continue
        names: list[str] = []
        for module in MODULES:
            found = re.findall(_archive_pattern(version, module, platform), listing)
            if not found:
                raise SystemExit(f"fetch_qt: no {module} archive for Qt {version} at {url}")
            names.append(found[0])
        return url, names
    raise SystemExit(f"fetch_qt: no Qt {version} package for {platform} at " + ", ".join(tried))


def _download(url: str, target: Path) -> None:
    if target.exists():
        return
    print(f"fetch_qt: downloading {target.name}")
    partial = target.with_suffix(".part")
    with urllib.request.urlopen(url, timeout=600) as response, partial.open("wb") as out:
        shutil.copyfileobj(response, out)
    partial.rename(target)


def _extract(archive: Path, destination: Path) -> None:
    seven = shutil.which("7z")
    if seven:
        subprocess.run(
            [seven, "x", "-y", f"-o{destination}", str(archive)],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        return
    try:
        import py7zr  # type: ignore[import-not-found,unused-ignore]
    except ImportError as error:
        raise SystemExit("fetch_qt: needs 7z on PATH or `pip install py7zr`") from error
    with py7zr.SevenZipFile(archive) as handle:
        handle.extractall(destination)


def fetch(version: str, platform: str | None = None) -> Path:
    """Fetch and extract Qt `version`; return its prefix. A no-op when already there."""
    platform = platform or host_platform()
    prefix = QT_ROOT / version
    marker = prefix / ".complete"
    if marker.exists():
        return prefix
    downloads = QT_ROOT / "dl"
    downloads.mkdir(parents=True, exist_ok=True)
    url, names = _archive_names(version, platform)
    for name in names:
        archive = downloads / name
        _download(url + name, archive)
        print(f"fetch_qt: extracting {name}")
        _extract(archive, prefix)
    marker.write_text(version, encoding="utf-8")
    return prefix


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fetch_qt", description=__doc__.splitlines()[0])
    parser.add_argument("--version", default=DEFAULT_VERSION)
    parser.add_argument("--platform", choices=("windows", "mac"), default=host_platform())
    args = parser.parse_args(argv)
    prefix = fetch(str(args.version), str(args.platform))
    print(f"fetch_qt: Qt {args.version} at {prefix}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
