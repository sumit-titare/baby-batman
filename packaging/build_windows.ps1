$ErrorActionPreference = "Stop"

$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $Root

Write-Host "1/2 Regenerating assets..."
& ".venv\Scripts\python.exe" tools\generate_sprites.py
& ".venv\Scripts\python.exe" tools\generate_sfx.py
& ".venv\Scripts\python.exe" tools\generate_icons.py

Write-Host "2/2 Building BabyBatman.exe with PyInstaller..."
$env:PYINSTALLER_CONFIG_DIR = Join-Path $Root "build\.pyinstaller-cache"
& ".venv\Scripts\pyinstaller.exe" --noconfirm --clean packaging\baby_batman.spec

Write-Host "Done: $Root\dist\BabyBatman.exe"
