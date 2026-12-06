"""Atomic versioned JSON persistence with resilient recovery."""

from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path

from baby_batman.platform.paths import get_settings_path
from baby_batman.settings.models import PetSettings

logger = logging.getLogger(__name__)


class SettingsStore:
    """Loads, validates, and atomically writes PetSettings JSON."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or get_settings_path()
        self.last_load_recovered: bool = False

    def load(self) -> PetSettings:
        """Load settings from disk, recovering safely from missing or corrupt files."""
        self.last_load_recovered = False
        if not self.path.exists():
            return PetSettings()

        try:
            raw_text = self.path.read_text(encoding="utf-8")
            parsed = json.loads(raw_text)
            if not isinstance(parsed, dict):
                raise ValueError("Settings root must be a JSON object")
            return PetSettings.from_dict(parsed)
        except Exception as exc:
            logger.warning("Corrupt settings at %s (%s); recovering with defaults.", self.path, exc)
            self.last_load_recovered = True
            self._backup_corrupt_file()
            defaults = PetSettings()
            try:
                self.save(defaults)
            except OSError:
                pass
            return defaults

    def save(self, settings: PetSettings) -> PetSettings:
        """Atomically persist normalized settings JSON to disk."""
        normalized = settings.normalized()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(normalized.to_dict(), indent=2, sort_keys=True) + "\n"

        fd, tmp_name = tempfile.mkstemp(
            prefix=".settings-",
            suffix=".tmp",
            dir=str(self.path.parent),
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, self.path)
        except Exception:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        return normalized

    def reset(self) -> PetSettings:
        """Reset stored settings back to defaults and save atomically."""
        defaults = PetSettings()
        return self.save(defaults)

    def _backup_corrupt_file(self) -> None:
        corrupt_path = self.path.with_suffix(self.path.suffix + ".corrupt")
        try:
            os.replace(self.path, corrupt_path)
        except OSError:
            pass
