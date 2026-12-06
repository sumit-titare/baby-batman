"""Personality behavior tuning profiles (weights, durations, sleep threshold)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class PersonalityProfile:
    name: str
    walk_weight: float
    run_weight: float
    jump_weight: float
    batarang_weight: float
    idle_weight: float
    idle_min_sec: float
    idle_max_sec: float
    move_min_sec: float
    move_max_sec: float
    sleep_timeout_multiplier: float


PERSONALITY_PROFILES: Dict[str, PersonalityProfile] = {
    "playful": PersonalityProfile(
        name="playful",
        walk_weight=0.28,
        run_weight=0.28,
        jump_weight=0.22,
        batarang_weight=0.14,
        idle_weight=0.08,
        idle_min_sec=1.2,
        idle_max_sec=3.0,
        move_min_sec=2.2,
        move_max_sec=5.0,
        sleep_timeout_multiplier=1.25,
    ),
    "curious": PersonalityProfile(
        name="curious",
        walk_weight=0.38,
        run_weight=0.16,
        jump_weight=0.16,
        batarang_weight=0.12,
        idle_weight=0.18,
        idle_min_sec=1.8,
        idle_max_sec=4.2,
        move_min_sec=2.0,
        move_max_sec=4.8,
        sleep_timeout_multiplier=1.0,
    ),
    "protective": PersonalityProfile(
        name="protective",
        walk_weight=0.32,
        run_weight=0.22,
        jump_weight=0.10,
        batarang_weight=0.20,
        idle_weight=0.16,
        idle_min_sec=1.6,
        idle_max_sec=3.6,
        move_min_sec=2.8,
        move_max_sec=6.0,
        sleep_timeout_multiplier=1.15,
    ),
    "lazy": PersonalityProfile(
        name="lazy",
        walk_weight=0.24,
        run_weight=0.05,
        jump_weight=0.06,
        batarang_weight=0.05,
        idle_weight=0.60,
        idle_min_sec=3.5,
        idle_max_sec=7.5,
        move_min_sec=1.5,
        move_max_sec=3.2,
        sleep_timeout_multiplier=0.65,
    ),
}


def get_personality_profile(name: str) -> PersonalityProfile:
    return PERSONALITY_PROFILES.get(name, PERSONALITY_PROFILES["curious"])
