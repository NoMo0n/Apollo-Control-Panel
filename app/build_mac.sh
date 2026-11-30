#!/bin/bash
# Builds dist/Apollo LED.app  (run on a Mac; needs Python 3.10+, e.g. from python.org)
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
    python3 -m venv .venv
fi
source .venv/bin/activate
python -m pip install --upgrade pip >/dev/null
python -m pip install -r requirements-dev.txt
python scripts/make_icon.py
pyinstaller --noconfirm --clean --windowed --name "Apollo LED" \
    --paths src --icon build_assets/app_icon.png --exclude-module tkinter \
    --osx-bundle-identifier com.apolloswitch.led src/apollo_led_app.py
echo
echo "Built: $(pwd)/dist/Apollo LED.app"
echo "The app is unsigned: the first time, right-click it and choose Open."
