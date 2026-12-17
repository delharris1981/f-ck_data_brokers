#!/usr/bin/env bash
# Build dist/"Fuck Data Brokers.app" from the source tree. Unsigned and unnotarized.
# The GUI needs Tk 9 (Homebrew Python 3.13); the system Python's Tk 8.5 cannot draw
# labels or text widgets on current macOS.
set -euo pipefail

cd "$(dirname "$0")/.."

VENV_PYTHON=".venv/bin/python"
if [ -n "${PYINSTALLER:-}" ]; then
    RUNNER=("$PYINSTALLER")
elif [ -x "$VENV_PYTHON" ]; then
    RUNNER=("$VENV_PYTHON" -m PyInstaller)
elif [ -n "${PYTHON:-}" ] && "$PYTHON" -c 'import PyInstaller' >/dev/null 2>&1; then
    RUNNER=("$PYTHON" -m PyInstaller)
else
    echo "Build environment is missing. Create it with:" >&2
    echo "  /opt/homebrew/opt/python@3.13/bin/python3.13 -m venv .venv" >&2
    echo "  .venv/bin/python -m pip install pyinstaller" >&2
    exit 1
fi

"${RUNNER[@]}" --noconfirm --clean --distpath dist --workpath build fuck_data_brokers.spec

APP="dist/Fuck Data Brokers.app"
if [ -d "$APP" ]; then
    echo "Built $APP"
else
    echo "Built dist/Fuck Data Brokers (PyInstaller did not make a .app bundle)" >&2
    exit 1
fi
