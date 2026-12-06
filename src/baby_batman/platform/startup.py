"""OS-specific optional startup launch registration (disabled by default)."""

from __future__ import annotations

import logging
import plistlib
import sys
from pathlib import Path
from typing import List

logger = logging.getLogger(__name__)

MACOS_AGENT_LABEL = "com.personal.babybatman"
WINDOWS_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
WINDOWS_VALUE_NAME = "BabyBatman"


def _launch_command() -> List[str]:
    """Build the command arguments used to launch Baby Batman on login."""
    if getattr(sys, "frozen", False):
        return [str(Path(sys.executable).resolve())]
    return [str(Path(sys.executable).resolve()), "-m", "baby_batman.main"]


def macos_launch_agent_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{MACOS_AGENT_LABEL}.plist"


def set_launch_at_startup(enabled: bool) -> bool:
    """Enable or disable launch-at-startup for the current OS. Returns success status."""
    try:
        if sys.platform == "darwin":
            return _set_macos_startup(enabled)
        if sys.platform == "win32":
            return _set_windows_startup(enabled)
        return True
    except Exception as exc:
        logger.warning("Failed to update startup launch setting (%s): %s", enabled, exc)
        return False


def is_launch_at_startup_enabled() -> bool:
    try:
        if sys.platform == "darwin":
            return macos_launch_agent_path().exists()
        if sys.platform == "win32":
            return _is_windows_startup_enabled()
        return False
    except Exception:
        return False


def _set_macos_startup(enabled: bool) -> bool:
    plist_path = macos_launch_agent_path()
    if not enabled:
        plist_path.unlink(missing_ok=True)
        return True

    plist_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "Label": MACOS_AGENT_LABEL,
        "ProgramArguments": _launch_command(),
        "RunAtLoad": True,
        "KeepAlive": False,
        "ProcessType": "Interactive",
    }
    with plist_path.open("wb") as handle:
        plistlib.dump(payload, handle)
    return True


def _set_windows_startup(enabled: bool) -> bool:
    import winreg  # type: ignore[import-not-found]

    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        WINDOWS_RUN_KEY,
        0,
        winreg.KEY_SET_VALUE,
    ) as key:
        if enabled:
            cmd = " ".join(f'"{part}"' for part in _launch_command())
            winreg.SetValueEx(key, WINDOWS_VALUE_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, WINDOWS_VALUE_NAME)
            except FileNotFoundError:
                pass
    return True


def _is_windows_startup_enabled() -> bool:
    import winreg  # type: ignore[import-not-found]

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            WINDOWS_RUN_KEY,
            0,
            winreg.KEY_QUERY_VALUE,
        ) as key:
            winreg.QueryValueEx(key, WINDOWS_VALUE_NAME)
            return True
    except FileNotFoundError:
        return False
