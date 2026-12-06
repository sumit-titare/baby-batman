"""Offline sound effects player with instant mute toggle and graceful degradation."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, Optional

from PySide6.QtCore import QObject, QUrl

try:
    from PySide6.QtMultimedia import QMediaDevices, QSoundEffect
except Exception:  # pragma: no cover - optional multimedia backend
    QMediaDevices = None  # type: ignore[assignment]
    QSoundEffect = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)


class SoundManager(QObject):
    """Plays bundled offline WAV effects; stays completely silent when muted or unavailable."""

    EFFECT_FILES = {
        "landing": "landing.wav",
        "hop": "hop.wav",
        "chirp": "chirp.wav",
        "batarang": "batarang.wav",
        "yawn": "yawn.wav",
    }

    def __init__(
        self,
        sfx_dir: Path,
        muted: bool = False,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._sfx_dir = sfx_dir
        self._muted = bool(muted)
        self._effects: Dict[str, object] = {}
        self._load_effects()

    def _load_effects(self) -> None:
        if QSoundEffect is None or not self._sfx_dir.exists():
            return
        if QMediaDevices is not None:
            try:
                if not QMediaDevices.audioOutputs():
                    return
            except Exception:
                return
        for key, filename in self.EFFECT_FILES.items():
            path = self._sfx_dir / filename
            if not path.exists():
                continue
            try:
                effect = QSoundEffect(self)
                effect.setSource(QUrl.fromLocalFile(str(path)))
                effect.setVolume(0.45)
                self._effects[key] = effect
            except Exception as exc:  # pragma: no cover - platform audio quirk
                logger.debug("Skipping SFX %s (%s)", key, exc)

    @property
    def muted(self) -> bool:
        return self._muted

    def set_muted(self, muted: bool) -> None:
        self._muted = bool(muted)
        if self._muted:
            self.stop_all()

    def play(self, event_name: Optional[str]) -> None:
        if self._muted or not event_name:
            return
        effect = self._effects.get(event_name)
        if effect is None:
            return
        try:
            effect.play()  # type: ignore[attr-defined]
        except Exception:  # pragma: no cover
            pass

    def stop_all(self) -> None:
        for effect in self._effects.values():
            try:
                effect.stop()  # type: ignore[attr-defined]
            except Exception:  # pragma: no cover
                pass
