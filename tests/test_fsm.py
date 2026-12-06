"""Unit tests for PetStateMachine transitions, overrides, bounds, and sleep exclusivity."""

from __future__ import annotations

import random

from baby_batman.behavior.fsm import Bounds, PetState, PetStateMachine
from baby_batman.settings.models import PetSettings


def _make_fsm(
    personality: str = "curious",
    sleep_timeout_sec: int = 30,
    bounds: Bounds = Bounds(0, 0, 800, 600),
    seed: int = 42,
) -> PetStateMachine:
    settings = PetSettings(personality=personality, sleep_timeout_sec=sleep_timeout_sec)
    return PetStateMachine(settings=settings, bounds=bounds, pet_width=128, pet_height=128, rng=random.Random(seed))


def test_launch_transitions_to_idle() -> None:
    fsm = _make_fsm()
    assert fsm.state == PetState.LAUNCH
    fsm.tick(0.35)
    assert fsm.state == PetState.LAUNCH
    res = fsm.tick(0.35)
    assert res.state_changed is True
    assert fsm.state == PetState.IDLE


def _finish_launch(fsm: PetStateMachine) -> None:
    fsm.tick(0.40)
    fsm.tick(0.40)
    assert fsm.state == PetState.IDLE


def test_click_triggers_reaction_and_wakes_sleep() -> None:
    fsm = _make_fsm(sleep_timeout_sec=15)
    _finish_launch(fsm)
    # Advance until sleep triggers
    for _ in range(40):
        fsm.tick(0.5)
        if fsm.state == PetState.SLEEP:
            break
    assert fsm.state == PetState.SLEEP
    assert fsm.is_moving is False

    # Sleeping pet never moves
    old_x, old_y = fsm.x, fsm.y
    fsm.tick(0.5)
    assert (fsm.x, fsm.y) == (old_x, old_y)
    assert fsm.state == PetState.SLEEP

    # Click wakes pet immediately
    res = fsm.on_click()
    assert res.state_changed is True
    assert fsm.state == PetState.SURPRISED
    assert res.sfx_event == "chirp"


def test_drag_overrides_movement_and_clamps_to_usable_bounds() -> None:
    fsm = _make_fsm(bounds=Bounds(0, 25, 1000, 700))
    _finish_launch(fsm)
    fsm._transition(PetState.RUN, duration=5.0)
    assert fsm.is_moving is True

    res = fsm.on_drag_start()
    assert res.state_changed is True
    assert fsm.state == PetState.DRAG

    # Attempt dragging outside screen edges
    fsm.on_drag_move(-500.0, -200.0)
    assert fsm.x == 0.0
    assert fsm.y == 25.0

    fsm.on_drag_move(5000.0, 5000.0)
    assert fsm.x == 1000 - 128
    assert fsm.y == 725 - 128

    end_res = fsm.on_drag_end()
    assert end_res.state_changed is True
    assert fsm.state == PetState.LAUNCH
    assert end_res.sfx_event == "landing"


def test_horizontal_patrol_turns_at_edges() -> None:
    fsm = _make_fsm(bounds=Bounds(100, 0, 300, 400))
    _finish_launch(fsm)
    fsm.x = 260.0
    fsm.facing_right = True
    fsm._transition(PetState.RUN, duration=10.0)

    # Walk into right wall (right=400, pet_width=128 -> max_x=272)
    fsm.tick(0.5)
    assert fsm.x <= 272.0
    assert fsm.facing_right is False

    # Walk into left wall (left=100)
    fsm.x = 105.0
    fsm.tick(0.5)
    assert fsm.x >= 100.0
    assert fsm.facing_right is True


def test_display_geometry_shrink_recovers_position() -> None:
    fsm = _make_fsm(bounds=Bounds(0, 0, 1920, 1080))
    fsm.x = 1750.0
    fsm.y = 952.0
    fsm.update_bounds(Bounds(0, 25, 1024, 700))
    assert 0 <= fsm.x <= 1024 - 128
    assert 25 <= fsm.y <= 725 - 128


def test_pause_and_hide_stop_autonomous_motion_and_timers() -> None:
    fsm = _make_fsm()
    _finish_launch(fsm)
    fsm._transition(PetState.WALK, duration=5.0)
    x_before = fsm.x

    p_res = fsm.pause()
    assert fsm.state == PetState.PAUSED
    assert p_res.recommended_tick_ms == 0

    fsm.tick(0.5)
    assert fsm.x == x_before
    assert fsm.state == PetState.PAUSED

    r_res = fsm.resume()
    assert fsm.state == PetState.IDLE
    assert r_res.recommended_tick_ms > 0

    h_res = fsm.hide()
    assert fsm.state == PetState.HIDDEN
    assert h_res.recommended_tick_ms == 0

    s_res = fsm.show()
    assert fsm.state == PetState.IDLE
    assert s_res.recommended_tick_ms > 0


def test_batarang_state_emits_launch_signal_once() -> None:
    fsm = _make_fsm()
    fsm._transition(PetState.BATARANG)
    launches = 0
    for _ in range(15):
        res = fsm.tick(0.1)
        if res.launch_batarang:
            launches += 1
            assert res.sfx_event == "batarang"
    assert launches == 1
    assert fsm.state == PetState.IDLE


def test_lazy_personality_sleeps_sooner_than_playful() -> None:
    lazy = _make_fsm(personality="lazy", sleep_timeout_sec=100)
    playful = _make_fsm(personality="playful", sleep_timeout_sec=100)
    assert lazy.effective_sleep_timeout < playful.effective_sleep_timeout
