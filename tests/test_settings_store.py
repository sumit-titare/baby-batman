"""Tests for PetSettings validation, atomic persistence, and corrupt recovery."""

from __future__ import annotations

import json
from pathlib import Path

from baby_batman.settings.models import (
    MAX_SCALE_PERCENT,
    MIN_SCALE_PERCENT,
    SCHEMA_VERSION,
    PetSettings,
)
from baby_batman.settings.store import SettingsStore


def test_missing_file_returns_defaults(tmp_path: Path) -> None:
    store = SettingsStore(path=tmp_path / "settings.json")
    loaded = store.load()
    assert loaded == PetSettings()
    assert store.last_load_recovered is False


def test_save_and_reload_round_trip(tmp_path: Path) -> None:
    store = SettingsStore(path=tmp_path / "nested" / "settings.json")
    custom = PetSettings(
        name="Mini Bruce",
        suit_palette="blue_gray",
        cape_variant="long",
        cape_color="royal_blue",
        accessory="both",
        scale_percent=115,
        personality="playful",
        movement_speed=1.4,
        activity_frequency=1.75,
        sleep_timeout_sec=180,
        always_on_top=False,
        muted=True,
        launch_at_startup=True,
    )
    saved = store.save(custom)
    assert saved == custom

    raw = json.loads(store.path.read_text(encoding="utf-8"))
    assert raw["schema_version"] == SCHEMA_VERSION
    assert store.load() == custom


def test_out_of_range_and_invalid_values_are_clamped(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "name": "   ",
                "suit_palette": "neon_rainbow",
                "cape_variant": "wings",
                "cape_color": "pink",
                "accessory": "batmobile",
                "scale_percent": 999,
                "personality": "chaotic",
                "movement_speed": -5.0,
                "activity_frequency": 99.0,
                "sleep_timeout_sec": 1,
                "always_on_top": "yes",
                "muted": 123,
                "launch_at_startup": "true",
            }
        ),
        encoding="utf-8",
    )

    loaded = SettingsStore(path=path).load()
    assert loaded.name == "Batbaby"
    assert loaded.suit_palette == "classic"
    assert loaded.cape_variant == "classic"
    assert loaded.cape_color == "midnight"
    assert loaded.accessory == "utility_belt"
    assert loaded.scale_percent == MAX_SCALE_PERCENT
    assert loaded.personality == "curious"
    assert loaded.movement_speed == 0.5
    assert loaded.activity_frequency == 2.0
    assert loaded.sleep_timeout_sec == 15
    assert loaded.always_on_top is True
    assert loaded.muted is False
    assert loaded.launch_at_startup is False

    low = PetSettings(scale_percent=10).normalized()
    assert low.scale_percent == MIN_SCALE_PERCENT


def test_corrupt_json_recovers_to_defaults_and_backs_up(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("{corrupt json!!!", encoding="utf-8")

    store = SettingsStore(path=path)
    loaded = store.load()
    assert loaded == PetSettings()
    assert store.last_load_recovered is True
    assert (tmp_path / "settings.json.corrupt").exists()
    # Clean defaults were persisted back safely
    assert json.loads(path.read_text(encoding="utf-8"))["name"] == "Batbaby"


def test_reset_restores_defaults(tmp_path: Path) -> None:
    store = SettingsStore(path=tmp_path / "settings.json")
    store.save(PetSettings(name="Gotham Kid", muted=True, scale_percent=75))
    reset_val = store.reset()
    assert reset_val == PetSettings()
    assert store.load() == PetSettings()
