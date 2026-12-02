#!/bin/sh
# adX - double-click in Finder to open the application; drop a .adx on it in the Dock
# or pass one as an argument to open that project. The Mac counterpart of adX.cmd
# (phase_20.md 4.8).
#
# It runs the code in this folder as last built. Every phase ends by rebuilding
# (python3.12 -m pip install -e '.[dev]') and checking this launcher starts the app
# (plans/STATE.md, "When you finish a phase"), so it is always the latest build.
cd "$(dirname "$0")" || exit 1
PY="${ADX_PYTHON:-python3.12}"
if ! "$PY" -c "import adx, adx_engine" >/dev/null 2>&1; then
    echo "adX is not built for Python 3.12 on this machine. Build it once, from this folder:"
    echo
    echo "    python3.12 -m pip install -e '.[dev]'"
    echo
    printf "Press Return to close. "
    read -r _
    exit 1
fi
# The microphone permission is asked for on behalf of Terminal when adX starts from
# here: that is expected (docs/macos.md).
exec "$PY" -m adx gui "$@"
