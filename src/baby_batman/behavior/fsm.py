"""Pure-Python finite-state machine for Baby Batman's autonomous & interactive behavior."""

from __future__ import annotations

import random
from dataclasses import dataclass
from enum import Enum
from typing import Dict, Optional

from baby_batman.behavior.personality import PersonalityProfile, get_personality_profile
from baby_batman.settings.models import PetSettings


class PetState(str, Enum):
    LAUNCH = "launch"
    IDLE = "idle"
    WALK = "walk"
    RUN = "run"
    JUMP = "jump"
    BATARANG = "batarang"
    SLEEP = "sleep"
    DRAG = "drag"
    HAPPY = "happy"
    SURPRISED = "surprised"
    PAUSED = "paused"
    HIDDEN = "hidden"


MOVING_STATES = frozenset({PetState.WALK, PetState.RUN, PetState.JUMP})
ACTIVE_TICK_MS = 33  # ~30 FPS for crisp motion and reactions
IDLE_TICK_MS = 125   # ~8 FPS in calm idle/sleep for <2% CPU


@dataclass(frozen=True)
class Bounds:
    x: int
    y: int
    width: int
    height: int

    @property
    def left(self) -> int:
        return self.x

    @property
    def top(self) -> int:
        return self.y

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height


@dataclass(frozen=True)
class TickResult:
    state_changed: bool
    old_state: PetState
    new_state: PetState
    sfx_event: Optional[str] = None
    launch_batarang: bool = False
    recommended_tick_ms: int = ACTIVE_TICK_MS


ONE_SHOT_DURATIONS: Dict[PetState, float] = {
    PetState.LAUNCH: 0.65,
    PetState.JUMP: 0.60,
    PetState.HAPPY: 0.85,
    PetState.SURPRISED: 0.55,
    PetState.BATARANG: 1.15,
}

BASE_WALK_SPEED_PX_PER_SEC = 76.0
BASE_RUN_SPEED_PX_PER_SEC = 158.0


class PetStateMachine:
    """Finite-state behavior engine with strict priority rules and local idle tracking."""

    def __init__(
        self,
        settings: PetSettings,
        bounds: Bounds,
        pet_width: int = 128,
        pet_height: int = 128,
        rng: Optional[random.Random] = None,
    ) -> None:
        self._rng = rng or random.Random()
        self.settings = settings.normalized()
        self.profile: PersonalityProfile = get_personality_profile(self.settings.personality)
        self.bounds = bounds
        self.pet_width = max(16, int(pet_width))
        self.pet_height = max(16, int(pet_height))

        # Start perched near bottom-center of usable display area
        self.x: float = float(bounds.left + max(0, (bounds.width - self.pet_width) // 2))
        self.y: float = float(bounds.bottom - self.pet_height)
        self.facing_right: bool = True

        self.state: PetState = PetState.LAUNCH
        self.state_elapsed: float = 0.0
        self.state_duration: float = ONE_SHOT_DURATIONS[PetState.LAUNCH]
        self.local_idle_sec: float = 0.0

        self._batarang_fired_in_state: bool = False
        self._state_before_pause: PetState = PetState.IDLE
        self._state_before_hide: PetState = PetState.IDLE
        self._jump_base_y: float = self.y

        self._clamp_position()

    @property
    def is_moving(self) -> bool:
        return self.state in MOVING_STATES

    @property
    def is_sleeping(self) -> bool:
        return self.state == PetState.SLEEP

    @property
    def is_paused(self) -> bool:
        return self.state == PetState.PAUSED

    @property
    def is_hidden(self) -> bool:
        return self.state == PetState.HIDDEN

    @property
    def effective_sleep_timeout(self) -> float:
        return max(10.0, self.settings.sleep_timeout_sec * self.profile.sleep_timeout_multiplier)

    def recommended_tick_ms(self) -> int:
        if self.state in (PetState.PAUSED, PetState.HIDDEN):
            return 0
        if self.state in (PetState.IDLE, PetState.SLEEP):
            return IDLE_TICK_MS
        return ACTIVE_TICK_MS

    def apply_settings(
        self,
        settings: PetSettings,
        pet_width: Optional[int] = None,
        pet_height: Optional[int] = None,
    ) -> None:
        self.settings = settings.normalized()
        self.profile = get_personality_profile(self.settings.personality)
        if pet_width is not None:
            self.pet_width = max(16, int(pet_width))
        if pet_height is not None:
            self.pet_height = max(16, int(pet_height))
        self._clamp_position()

    def update_bounds(
        self,
        bounds: Bounds,
        pet_width: Optional[int] = None,
        pet_height: Optional[int] = None,
    ) -> None:
        """Update usable screen geometry and recover pet position safely inside bounds."""
        old_bottom_gap = self.bounds.bottom - (self.y + self.pet_height)
        self.bounds = bounds
        if pet_width is not None:
            self.pet_width = max(16, int(pet_width))
        if pet_height is not None:
            self.pet_height = max(16, int(pet_height))
        # Keep grounded pets anchored to bottom edge when display height changes
        if abs(old_bottom_gap) <= 6 and self.state != PetState.DRAG:
            self.y = float(bounds.bottom - self.pet_height)
        self._clamp_position()
        self._jump_base_y = min(self._jump_base_y, float(bounds.bottom - self.pet_height))

    def _clamp_position(self) -> None:
        max_x = max(self.bounds.left, self.bounds.right - self.pet_width)
        max_y = max(self.bounds.top, self.bounds.bottom - self.pet_height)
        self.x = max(float(self.bounds.left), min(float(max_x), self.x))
        self.y = max(float(self.bounds.top), min(float(max_y), self.y))

    def _transition(self, target: PetState, duration: Optional[float] = None) -> PetState:
        old = self.state
        self.state = target
        self.state_elapsed = 0.0
        self._batarang_fired_in_state = False
        if duration is not None:
            self.state_duration = duration
        elif target in ONE_SHOT_DURATIONS:
            self.state_duration = ONE_SHOT_DURATIONS[target]
        elif target == PetState.IDLE:
            freq = max(0.25, self.settings.activity_frequency)
            low = self.profile.idle_min_sec / freq
            high = self.profile.idle_max_sec / freq
            self.state_duration = self._rng.uniform(low, high)
        elif target in (PetState.WALK, PetState.RUN):
            self.state_duration = self._rng.uniform(
                self.profile.move_min_sec, self.profile.move_max_sec
            )
        else:
            self.state_duration = 0.0

        if target == PetState.JUMP:
            self._jump_base_y = self.y
        return old

    # --- Direct user commands & interactions (highest priority overrides) ---

    def on_click(self) -> TickResult:
        """Handle direct click on Baby Batman (wakes from sleep or triggers happy/surprised)."""
        if self.state in (PetState.HIDDEN, PetState.PAUSED, PetState.DRAG):
            return TickResult(False, self.state, self.state, recommended_tick_ms=self.recommended_tick_ms())

        self.local_idle_sec = 0.0
        if self.state == PetState.SLEEP:
            old = self._transition(PetState.SURPRISED)
            return TickResult(True, old, self.state, sfx_event="chirp", recommended_tick_ms=self.recommended_tick_ms())

        next_state = PetState.SURPRISED if self._rng.random() < 0.28 else PetState.HAPPY
        old = self._transition(next_state)
        return TickResult(True, old, self.state, sfx_event="chirp", recommended_tick_ms=self.recommended_tick_ms())

    def on_drag_start(self) -> TickResult:
        if self.state == PetState.HIDDEN:
            return TickResult(False, self.state, self.state, recommended_tick_ms=0)
        self.local_idle_sec = 0.0
        old = self._transition(PetState.DRAG)
        return TickResult(True, old, self.state, recommended_tick_ms=self.recommended_tick_ms())

    def on_drag_move(self, x: float, y: float) -> None:
        if self.state != PetState.DRAG:
            return
        self.local_idle_sec = 0.0
        self.x = x
        self.y = y
        self._clamp_position()

    def on_drag_end(self) -> TickResult:
        if self.state != PetState.DRAG:
            return TickResult(False, self.state, self.state, recommended_tick_ms=self.recommended_tick_ms())
        self.local_idle_sec = 0.0
        self._clamp_position()
        # Gently snap onto bottom edge if released within 24px of taskbar/dock
        bottom_y = float(self.bounds.bottom - self.pet_height)
        if abs(self.y - bottom_y) <= 24:
            self.y = bottom_y
        old = self._transition(PetState.LAUNCH, duration=0.45)
        return TickResult(True, old, self.state, sfx_event="landing", recommended_tick_ms=self.recommended_tick_ms())

    def pause(self) -> TickResult:
        if self.state in (PetState.PAUSED, PetState.HIDDEN):
            return TickResult(False, self.state, self.state, recommended_tick_ms=self.recommended_tick_ms())
        self._state_before_pause = self.state if self.state != PetState.DRAG else PetState.IDLE
        old = self._transition(PetState.PAUSED)
        return TickResult(True, old, self.state, recommended_tick_ms=0)

    def resume(self) -> TickResult:
        if self.state != PetState.PAUSED:
            return TickResult(False, self.state, self.state, recommended_tick_ms=self.recommended_tick_ms())
        self.local_idle_sec = 0.0
        old = self._transition(PetState.IDLE)
        return TickResult(True, old, self.state, recommended_tick_ms=self.recommended_tick_ms())

    def hide(self) -> TickResult:
        if self.state == PetState.HIDDEN:
            return TickResult(False, self.state, self.state, recommended_tick_ms=0)
        self._state_before_hide = self.state if self.state != PetState.DRAG else PetState.IDLE
        old = self._transition(PetState.HIDDEN)
        return TickResult(True, old, self.state, recommended_tick_ms=0)

    def show(self) -> TickResult:
        if self.state != PetState.HIDDEN:
            return TickResult(False, self.state, self.state, recommended_tick_ms=self.recommended_tick_ms())
        self.local_idle_sec = 0.0
        self._clamp_position()
        target = PetState.PAUSED if self._state_before_hide == PetState.PAUSED else PetState.IDLE
        old = self._transition(target)
        return TickResult(True, old, self.state, recommended_tick_ms=self.recommended_tick_ms())

    def wake(self) -> TickResult:
        if self.state != PetState.SLEEP:
            return TickResult(False, self.state, self.state, recommended_tick_ms=self.recommended_tick_ms())
        self.local_idle_sec = 0.0
        old = self._transition(PetState.SURPRISED)
        return TickResult(True, old, self.state, sfx_event="chirp", recommended_tick_ms=self.recommended_tick_ms())

    # --- Simulation Tick ---

    def tick(self, dt: float) -> TickResult:
        """Advance autonomous state machine by `dt` seconds."""
        dt = max(0.0, min(0.5, float(dt)))
        old = self.state

        if self.state in (PetState.PAUSED, PetState.HIDDEN, PetState.DRAG):
            return TickResult(False, old, self.state, recommended_tick_ms=self.recommended_tick_ms())

        self.state_elapsed += dt

        # Local-only inactivity counter (never captures keystrokes)
        if self.state != PetState.SLEEP:
            self.local_idle_sec += dt

        # One-shot states return cleanly to IDLE
        if self.state == PetState.LAUNCH:
            if self.state_elapsed >= self.state_duration:
                self._transition(PetState.IDLE)
                return TickResult(True, old, self.state, recommended_tick_ms=self.recommended_tick_ms())
            return TickResult(False, old, self.state, recommended_tick_ms=self.recommended_tick_ms())

        if self.state in (PetState.HAPPY, PetState.SURPRISED):
            if self.state_elapsed >= self.state_duration:
                self._transition(PetState.IDLE)
                return TickResult(True, old, self.state, recommended_tick_ms=self.recommended_tick_ms())
            return TickResult(False, old, self.state, recommended_tick_ms=self.recommended_tick_ms())

        if self.state == PetState.BATARANG:
            launch_now = False
            sfx: Optional[str] = None
            if not self._batarang_fired_in_state and self.state_elapsed >= 0.20:
                self._batarang_fired_in_state = True
                launch_now = True
                sfx = "batarang"
            if self.state_elapsed >= self.state_duration:
                self._transition(PetState.IDLE)
                return TickResult(
                    True,
                    old,
                    self.state,
                    sfx_event=sfx,
                    launch_batarang=launch_now,
                    recommended_tick_ms=self.recommended_tick_ms(),
                )
            return TickResult(
                False,
                old,
                self.state,
                sfx_event=sfx,
                launch_batarang=launch_now,
                recommended_tick_ms=self.recommended_tick_ms(),
            )

        if self.state == PetState.JUMP:
            progress = min(1.0, self.state_elapsed / max(0.1, self.state_duration))
            # Parabolic hop arc + subtle forward motion
            arc = 4.0 * progress * (1.0 - progress)
            hop_height = min(44.0, self.pet_height * 0.35)
            self.y = self._jump_base_y - arc * hop_height
            step_speed = BASE_WALK_SPEED_PX_PER_SEC * 0.75 * self.settings.movement_speed
            self._advance_horizontal(step_speed * dt)
            self._clamp_position()
            if self.state_elapsed >= self.state_duration:
                self.y = self._jump_base_y
                self._clamp_position()
                self._transition(PetState.IDLE)
                return TickResult(
                    True,
                    old,
                    self.state,
                    sfx_event="landing",
                    recommended_tick_ms=self.recommended_tick_ms(),
                )
            return TickResult(False, old, self.state, recommended_tick_ms=self.recommended_tick_ms())

        if self.state in (PetState.WALK, PetState.RUN):
            base_speed = BASE_RUN_SPEED_PX_PER_SEC if self.state == PetState.RUN else BASE_WALK_SPEED_PX_PER_SEC
            speed = base_speed * self.settings.movement_speed
            self._advance_horizontal(speed * dt)
            if self.state_elapsed >= self.state_duration:
                self._transition(PetState.IDLE)
                return TickResult(True, old, self.state, recommended_tick_ms=self.recommended_tick_ms())
            return TickResult(False, old, self.state, recommended_tick_ms=self.recommended_tick_ms())

        if self.state == PetState.SLEEP:
            # Sleep and movement never run simultaneously
            return TickResult(False, old, self.state, recommended_tick_ms=self.recommended_tick_ms())

        # IDLE state: check sleep timeout first, then roll next autonomous behavior
        if self.local_idle_sec >= self.effective_sleep_timeout:
            self._transition(PetState.SLEEP)
            return TickResult(
                True,
                old,
                self.state,
                sfx_event="yawn",
                recommended_tick_ms=self.recommended_tick_ms(),
            )

        if self.state_elapsed >= self.state_duration:
            chosen = self._choose_next_autonomous_state()
            if chosen in (PetState.WALK, PetState.RUN) and self._rng.random() < 0.35:
                self.facing_right = not self.facing_right
            self._transition(chosen)
            sfx = "hop" if chosen == PetState.JUMP else None
            return TickResult(
                chosen != old,
                old,
                self.state,
                sfx_event=sfx,
                recommended_tick_ms=self.recommended_tick_ms(),
            )

        return TickResult(False, old, self.state, recommended_tick_ms=self.recommended_tick_ms())

    def _advance_horizontal(self, distance: float) -> None:
        direction = 1.0 if self.facing_right else -1.0
        self.x += direction * distance
        min_x = float(self.bounds.left)
        max_x = float(max(self.bounds.left, self.bounds.right - self.pet_width))
        if self.x <= min_x:
            self.x = min_x
            self.facing_right = True
        elif self.x >= max_x:
            self.x = max_x
            self.facing_right = False

    def _choose_next_autonomous_state(self) -> PetState:
        p = self.profile
        freq = max(0.25, self.settings.activity_frequency)
        # Higher activity frequency lowers idle weight relative to movement/flourish
        idle_w = p.idle_weight / freq
        choices = [
            (PetState.WALK, p.walk_weight),
            (PetState.RUN, p.run_weight),
            (PetState.JUMP, p.jump_weight),
            (PetState.BATARANG, p.batarang_weight),
            (PetState.IDLE, idle_w),
        ]
        total = sum(w for _, w in choices)
        pick = self._rng.uniform(0.0, total)
        acc = 0.0
        for st, w in choices:
            acc += w
            if pick <= acc:
                return st
        return PetState.IDLE
