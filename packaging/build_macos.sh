#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "1/3 Regenerating assets..."
.venv/bin/python tools/generate_sprites.py
.venv/bin/python tools/generate_sfx.py
.venv/bin/python tools/generate_icons.py

echo "2/3 Building Baby Batman.app with PyInstaller..."
PYINSTALLER_CONFIG_DIR="$ROOT/build/.pyinstaller-cache" \
  .venv/bin/pyinstaller --noconfirm --clean packaging/baby_batman.spec

echo "3/3 Done: $ROOT/dist/Baby Batman.app"

if [ "${CREATE_DMG:-0}" = "1" ]; then
  DMG_PATH="$ROOT/dist/BabyBatman-macOS.dmg"
  rm -f "$DMG_PATH"
  hdiutil create -volname "Baby Batman" -srcfolder "$ROOT/dist/Baby Batman.app" -ov -format UDZO "$DMG_PATH"
  echo "Created optional DMG: $DMG_PATH"
fi
