"""Build adx_plugin_host_x86, the 32-bit sandbox child (phase_21.md G2).

The 64-bit build never compiles it: it needs the x86 MSVC toolchain, which this script
sets up with vcvarsamd64_x86.bat. The result is copied beside every adx_plugin_host.exe
it finds (the CMake build trees and the installed wheel), where PluginHost looks for it.

    py -3.12 tools/build_host_x86.py [--config Release] [--deps .deps/windows-x64-release]
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "engine" / "plugin" / "host_x86"


def vcvars() -> Path:
    found = os.environ.get("ADX_VCVARS_X86")
    if found:
        return Path(found)
    where = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    vswhere = where / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if vswhere.exists():
        install = subprocess.run(
            [str(vswhere), "-latest", "-products", "*", "-property", "installationPath"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        if install:
            return Path(install) / "VC" / "Auxiliary" / "Build" / "vcvarsamd64_x86.bat"
    raise SystemExit("no Visual Studio found (set ADX_VCVARS_X86)")


def default_deps() -> Path:
    for preset in ("windows-x64-release", "windows-x64-debug", "windows-x64-relwithdebinfo"):
        candidate = ROOT / ".deps" / preset
        if (candidate / "vst3sdk").is_dir() and (candidate / "clap-src").is_dir():
            return candidate
    for candidate in sorted((ROOT / ".deps").glob("*")):
        if (candidate / "vst3sdk").is_dir() and (candidate / "clap-src").is_dir():
            return candidate
    raise SystemExit("no .deps folder with the VST3 SDK and CLAP: build adX once first")


def targets() -> list[Path]:
    found = sorted((ROOT / "build").glob("**/adx_plugin_host.exe"))
    try:
        import adx_engine  # noqa: PLC0415 - optional: the installed wheel

        found.append(Path(adx_engine.__file__).with_name("adx_plugin_host.exe"))
    except ImportError:
        pass
    return [p for p in found if p.exists()]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="Release")
    parser.add_argument("--deps", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "host-x86")
    parser.add_argument("--no-copy", action="store_true")
    args = parser.parse_args()
    deps = (args.deps or default_deps()).resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    # A batch file: cmd /c mangles a quoted first token followed by more quotes.
    batch = out / "build_x86.cmd"
    batch.write_text(
        "@echo off\r\n"
        f'call "{vcvars()}" >nul || exit /b 1\r\n'
        f'cmake -S "{SOURCE}" -B "{out}" -G Ninja -DCMAKE_BUILD_TYPE={args.config} '
        f'-DADX_DEPS_DIR="{deps.as_posix()}" || exit /b 1\r\n'
        f'cmake --build "{out}"\r\n',
        encoding="utf-8",
    )
    env = dict(os.environ)
    env.pop("VIRTUAL_ENV", None)
    result = subprocess.run(["cmd", "/d", "/c", str(batch)], env=env, check=False)
    if result.returncode != 0:
        return result.returncode
    built = out / "adx_plugin_host_x86.exe"
    if not built.exists():
        print(f"build_host_x86: {built} missing", file=sys.stderr)
        return 1
    if not args.no_copy:
        for host in targets():
            shutil.copy2(built, host.with_name(built.name))
            print(f"copied beside {host}")
    print(built)
    return 0


if __name__ == "__main__":
    sys.exit(main())
