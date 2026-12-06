# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Baby Batman (macOS .app bundle + Windows .exe)."""

from pathlib import Path
import sys

ROOT = Path(SPECPATH).resolve().parent
ENTRY = ROOT / "src" / "baby_batman" / "main.py"
ASSETS = ROOT / "assets"
ICONS = ASSETS / "icons"

block_cipher = None

# Exclude heavy unused Qt modules to keep bundle size small and startup fast
EXCLUDES = [
    "PySide6.QtWebEngine",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtQuick",
    "PySide6.QtQml",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtGraphs",
    "PySide6.QtPdf",
    "PySide6.QtBluetooth",
    "PySide6.QtNfc",
    "PySide6.QtPositioning",
    "PySide6.QtSensors",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "tkinter",
    "PIL",
    "numpy",
]

datas = [
    (str(ASSETS / "sprites"), "assets/sprites"),
    (str(ASSETS / "sfx"), "assets/sfx"),
    (str(ASSETS / "icons"), "assets/icons"),
]

mac_icns = ICONS / "app_icon.icns"
win_ico = ICONS / "app_icon.ico"
icon_file = None
if sys.platform == "darwin" and mac_icns.exists():
    icon_file = str(mac_icns)
elif sys.platform == "win32" and win_ico.exists():
    icon_file = str(win_ico)

a = Analysis(
    [str(ENTRY)],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

if sys.platform == "darwin":
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="BabyBatman",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        icon=icon_file,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.zipfiles,
        a.datas,
        strip=False,
        upx=False,
        name="BabyBatman",
    )
    app = BUNDLE(
        coll,
        name="Baby Batman.app",
        icon=icon_file,
        bundle_identifier="com.personal.babybatman",
        info_plist={
            "CFBundleName": "Baby Batman",
            "CFBundleDisplayName": "Baby Batman",
            "CFBundleShortVersionString": "0.2.0",
            "CFBundleVersion": "0.2.0",
            "LSUIElement": True,  # Menu-bar companion without Dock clutter
            "NSHighResolutionCapable": True,
        },
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.zipfiles,
        a.datas,
        [],
        name="BabyBatman",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        icon=icon_file,
    )
