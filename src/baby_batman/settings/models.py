"""Typed settings model with validation, clamping, and schema versioning."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, Tuple

SCHEMA_VERSION = 1

SUIT_PALETTES: Tuple[str, ...] = ("classic", "blue_gray", "stealth")
CAPE_VARIANTS: Tuple[str, ...] = ("classic", "long", "short")
CAPE_COLORS: Tuple[str, ...] = ("midnight", "royal_blue", "crimson", "charcoal")
ACCESSORIES: Tuple[str, ...] = ("utility_belt", "teddy_bear", "both", "none")
PERSONALITIES: Tuple[str, ...] = ("playful", "curious", "protective", "lazy")

MIN_SCALE_PERCENT = 50
MAX_SCALE_PERCENT = 125
MIN_MOVEMENT_SPEED = 0.5
MAX_MOVEMENT_SPEED = 2.0
MIN_ACTIVITY_FREQUENCY = 0.25
MAX_ACTIVITY_FREQUENCY = 2.0
MIN_SLEEP_TIMEOUT_SEC = 15
MAX_SLEEP_TIMEOUT_SEC = 900
MIN_CLIPBOARD_ITEMS = 5
MAX_CLIPBOARD_ITEMS = 100
MAX_NAME_LENGTH = 32


def _clamp_int(value: Any, default: int, low: int, high: int) -> int:
    try:
        iv = int(round(float(value)))
    except (TypeError, ValueError):
        return default
    return max(low, min(high, iv))


def _clamp_float(value: Any, default: float, low: float, high: float) -> float:
    try:
        fv = float(value)
    except (TypeError, ValueError):
        return default
    if fv != fv:  # NaN guard
        return default
    return max(low, min(high, fv))


def _pick_choice(value: Any, allowed: Tuple[str, ...], default: str) -> str:
    if isinstance(value, str) and value in allowed:
        return value
    return default


def _coerce_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    return default


def _sanitize_name(value: Any, default: str = "Batbaby") -> str:
    if not isinstance(value, str):
        return default
    cleaned = value.strip()
    if not cleaned:
        return default
    return cleaned[:MAX_NAME_LENGTH]


@dataclass
class PetSettings:
    name: str = "Batbaby"
    suit_palette: str = "classic"
    cape_variant: str = "classic"
    cape_color: str = "midnight"
    accessory: str = "utility_belt"
    scale_percent: int = 100
    personality: str = "curious"
    movement_speed: float = 1.0
    activity_frequency: float = 1.0
    sleep_timeout_sec: int = 120
    always_on_top: bool = True
    muted: bool = False
    launch_at_startup: bool = False
    clipboard_enabled: bool = True
    clipboard_max_items: int = 25

    def normalized(self) -> "PetSettings":
        return PetSettings(
            name=_sanitize_name(self.name),
            suit_palette=_pick_choice(self.suit_palette, SUIT_PALETTES, "classic"),
            cape_variant=_pick_choice(self.cape_variant, CAPE_VARIANTS, "classic"),
            cape_color=_pick_choice(self.cape_color, CAPE_COLORS, "midnight"),
            accessory=_pick_choice(self.accessory, ACCESSORIES, "utility_belt"),
            scale_percent=_clamp_int(self.scale_percent, 100, MIN_SCALE_PERCENT, MAX_SCALE_PERCENT),
            personality=_pick_choice(self.personality, PERSONALITIES, "curious"),
            movement_speed=round(
                _clamp_float(self.movement_speed, 1.0, MIN_MOVEMENT_SPEED, MAX_MOVEMENT_SPEED), 2
            ),
            activity_frequency=round(
                _clamp_float(
                    self.activity_frequency, 1.0, MIN_ACTIVITY_FREQUENCY, MAX_ACTIVITY_FREQUENCY
                ),
                2,
            ),
            sleep_timeout_sec=_clamp_int(
                self.sleep_timeout_sec, 120, MIN_SLEEP_TIMEOUT_SEC, MAX_SLEEP_TIMEOUT_SEC
            ),
            always_on_top=_coerce_bool(self.always_on_top, True),
            muted=_coerce_bool(self.muted, False),
            launch_at_startup=_coerce_bool(self.launch_at_startup, False),
            clipboard_enabled=_coerce_bool(self.clipboard_enabled, True),
            clipboard_max_items=_clamp_int(
                self.clipboard_max_items, 25, MIN_CLIPBOARD_ITEMS, MAX_CLIPBOARD_ITEMS
            ),
        )

    def to_dict(self) -> Dict[str, Any]:
        payload = asdict(self.normalized())
        payload["schema_version"] = SCHEMA_VERSION
        return payload

    @classmethod
    def from_dict(cls, raw: Any) -> "PetSettings":
        if not isinstance(raw, dict):
            return cls()
        defaults = cls()
        return cls(
            name=raw.get("name", defaults.name),
            suit_palette=raw.get("suit_palette", defaults.suit_palette),
            cape_variant=raw.get("cape_variant", defaults.cape_variant),
            cape_color=raw.get("cape_color", defaults.cape_color),
            accessory=raw.get("accessory", defaults.accessory),
            scale_percent=raw.get("scale_percent", defaults.scale_percent),
            personality=raw.get("personality", defaults.personality),
            movement_speed=raw.get("movement_speed", defaults.movement_speed),
            activity_frequency=raw.get("activity_frequency", defaults.activity_frequency),
            sleep_timeout_sec=raw.get("sleep_timeout_sec", defaults.sleep_timeout_sec),
            always_on_top=raw.get("always_on_top", defaults.always_on_top),
            muted=raw.get("muted", defaults.muted),
            launch_at_startup=raw.get("launch_at_startup", defaults.launch_at_startup),
            clipboard_enabled=raw.get("clipboard_enabled", defaults.clipboard_enabled),
            clipboard_max_items=raw.get("clipboard_max_items", defaults.clipboard_max_items),
        ).normalized()

    def appearance_key(self) -> Tuple[str, str, str, str, int]:
        norm = self.normalized()
        return (
            norm.suit_palette,
            norm.cape_variant,
            norm.cape_color,
            norm.accessory,
            norm.scale_percent,
        )
