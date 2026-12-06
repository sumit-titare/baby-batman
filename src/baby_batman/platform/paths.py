"""OS-specific application data directory helpers."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "BabyBatman"


def get_app_data_dir() -> Path:
    """Return the OS-native per-user application data directory."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / APP_DIR_NAME
        return Path.home() / "AppData" / "Roaming" / APP_DIR_NAME
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "baby-batman"


def get_settings_path() -> Path:
    return get_app_data_dir() / "settings.json"


def get_clipboard_history_path() -> Path:
    return get_app_data_dir() / "clipboard_history.json"
