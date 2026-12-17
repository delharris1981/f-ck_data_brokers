#!/usr/bin/env bash
# Build dist/"Fuck Data Brokers.app" from the source tree. No icon, no signing, no notarization.
set -euo pipefail

cd "$(dirname "$0")/.."

PYINSTALLER="${PYINSTALLER:-}"
if [ -z "$PYINSTALLER" ]; then
    if [ -x "$HOME/Library/Python/3.9/bin/pyinstaller" ]; then
        PYINSTALLER="$HOME/Library/Python/3.9/bin/pyinstaller"
    else
        PYINSTALLER="$(command -v pyinstaller || true)"
    fi
fi
if [ -z "$PYINSTALLER" ] || [ ! -x "$PYINSTALLER" ]; then
    echo "PyInstaller is not installed. Install it with: python3 -m pip install pyinstaller" >&2
    exit 1
fi

"$PYINSTALLER" --noconfirm --clean --distpath dist --workpath build fuck_data_brokers.spec

APP="dist/Fuck Data Brokers.app"
if [ -d "$APP" ]; then
    echo "Built $APP"
else
    echo "Built dist/Fuck Data Brokers (PyInstaller did not make a .app bundle)" >&2
    exit 1
fi
