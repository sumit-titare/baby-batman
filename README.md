# Baby Batman

Offline 3D-rendered stylized miniature Dark Knight desktop companion for macOS and Windows, built with Python 3.12 and PySide6 (Qt 6).

## Features (MVP + FR-09)

- **Transparent frameless overlay (`FR-01`)**: Non-focus-stealing pet window (`WA_TranslucentBackground`, `NoFocus`, per-frame alpha hit-masking) with optional always-on-top mode. Transparent areas never intercept clicks.
- **Autonomous patrol & display recovery (`FR-02`)**: Walks, runs, jumps, and idles inside `QScreen.availableGeometry()` (avoiding macOS Menu Bar/Dock and Windows Taskbar), turns smoothly at edges, and recovers on display geometry or DPI changes.
- **Direct interaction (`FR-03`)**: Click for happy/surprised reactions; drag and release to reposition with a superhero landing; right-click for quick controls.
- **Local-only rest & sleep (`FR-04`)**: Curls up under his cape with drifting `Zzz` after configurable local inactivity (strictly local interaction timer — zero keystroke or global input logging).
- **Live customization (`FR-05`, `FR-08`)**: Editable name, 3 suit palettes (`classic`, `blue_gray`, `stealth`), 3 cape styles (`classic`, `long`, `short`), 4 cape colors (`midnight`, `royal_blue`, `crimson`, `charcoal`), accessories (`utility_belt`, `teddy_bear`, `both`, `none`), size (`50–125%`), 4 personalities (`curious`, `playful`, `protective`, `lazy`), movement speed, activity level, sleep timeout, and sound mute toggle — all with an animated live preview and `Apply`/`Cancel`/`Reset to Defaults`.
- **Tray / menu bar controls (`FR-06`)**: Pause/Resume, Hide/Show, Wake Up, Settings, and Quit via macOS menu bar or Windows system tray, plus optional OS startup launch (disabled by default).
- **Resilient local persistence (`FR-07`)**: Versioned JSON with atomic temp-file writes (`fsync` + `os.replace`) and safe recovery from missing or corrupt files.
  - macOS: `~/Library/Application Support/BabyBatman/settings.json`
  - Windows: `%APPDATA%\BabyBatman\settings.json`
- **Batarang toss & offline SFX (`FR-09`)**: Occasional click-through spinning Batarang boomerang arc and lightweight bundled WAV sound effects (fully muteable).

## Installation

Pre-built packages do **not** require Python. Use a release artifact from [GitHub Releases](https://github.com/sumit-titare/baby-batman/releases) (or a copy someone shared with you). To build installers yourself, see [Native Packaging (PyInstaller)](#native-packaging-pyinstaller).

### macOS

**Requirements:** macOS with Apple Silicon or Intel (build matches the machine that produced the `.app`).

1. Download **`Baby Batman.app`** (folder bundle) or **`BabyBatman-macOS.dmg`** if provided.
2. **From a DMG:** Open the disk image, drag **Baby Batman** into **Applications**.
3. **From a `.app` bundle:** Move **`Baby Batman.app`** into **Applications** (or run it from Downloads).
4. **First launch (unsigned builds):** macOS Gatekeeper may block the app. **Right-click** the app → **Open** → confirm **Open** (you only need this once).
5. Baby Batman runs from the **menu bar** (no Dock icon). Use the menu bar icon for Pause, Settings, Hide, and Quit.

Settings are stored at `~/Library/Application Support/BabyBatman/settings.json`.

### Windows

**Requirements:** Windows 10 or 11, 64-bit (`x64`).

1. Download **`BabyBatman.exe`**.
2. Save it anywhere you like (for example `Downloads`, `C:\Apps\BabyBatman\`, or the Desktop). There is no separate installer wizard—the `.exe` is the app.
3. Double-click **`BabyBatman.exe`** to start.
4. **First launch (unsigned builds):** Windows SmartScreen may show “Windows protected your PC.” Click **More info** → **Run anyway**.
5. Control the companion from the **system tray** (notification area). Use the tray menu for Pause, Settings, Hide, and Quit. Optional “launch at startup” is available from Settings (off by default).

Settings are stored at `%APPDATA%\BabyBatman\settings.json` (paste that path into File Explorer’s address bar).

## Quick Start (Development)

Requires [`uv`](https://docs.astral.sh/uv/) and Python 3.12.

```bash
cd baby-batman
uv sync --python 3.12
.venv/bin/python -m baby_batman.main
```

### Regenerating Assets

Sprites, sound effects, and icons are pre-generated in `assets/` and completely separated from behavior code (`assets/sprites/manifest.json`) so custom art packs can drop in later. To regenerate them:

```bash
.venv/bin/python tools/generate_sprites.py
.venv/bin/python tools/generate_sfx.py
.venv/bin/python tools/generate_icons.py
```

## Running Tests

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/pytest -v
```

## Native Packaging (PyInstaller)

PyInstaller builds natively per OS (no separate Python installation required for end users).

### macOS (`.app` and optional `.dmg`)

```bash
./packaging/build_macos.sh
# Optional compressed DMG:
CREATE_DMG=1 ./packaging/build_macos.sh
```

Output: `dist/Baby Batman.app` (configured with `LSUIElement=true` so it runs cleanly in the menu bar without Dock clutter).

### Windows (`.exe`)

Run on Windows 10/11 x64:

```powershell
uv sync --python 3.12
.\packaging\build_windows.ps1
```

Output: `dist\BabyBatman.exe`.

## Measured Performance (macOS arm64, Python 3.12 + PySide6 6.10.3, 2× Retina 3D Sprites)

Measured via `tools/measure_perf.py` (offscreen Qt harness):

- **Cold startup**: `0.11 s` (PRD target: `< 5 s`)
- **Idle CPU (3 s calm idle window)**: `0.42%` (PRD target: `< 2%`)
- **Peak RSS RAM**: `137.6 MB` (PRD target: `< 150 MB`)
- **Packaged macOS `.app` size**: `133 MB`

## Platform & Privacy Notes

- **Offline by default**: Zero network calls, telemetry, analytics, screen capture, or keyboard logging.
- **Full-screen apps & Spaces**: Baby Batman intentionally does not force itself above protected or exclusive full-screen windows.
- **Unsigned personal builds**: First launch of unsigned packaged builds may trigger macOS Gatekeeper (right-click -> Open) or Windows SmartScreen ("More info" -> "Run anyway").
- **Personal-use boundary**: Intended strictly for private personal use.
