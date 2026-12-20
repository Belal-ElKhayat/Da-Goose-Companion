"""Pure-logic tests for the roaming state machine, track math and pacing."""

from __future__ import annotations

import math
import random

import pytest

from da_goose.roaming import (
    GROUND_Y_DESIGN,
    NEAR_RANGE_PX,
    RAMPAGE_SPEED,
    RETURN_SPEED,
    SPRINT_SPEED,
    STEAL_SPEED,
    RoamMachine,
    RoamState,
    RoamTrigger,
    activity_interval_range,
    advance_toward,
    bounds_for_mode,
    choose_steal_target,
    compute_roam_track,
    facing_for_delta,
    is_off_chair,
    next_state,
    point_in_any_rect,
    point_in_rect,
    walk_speed,
)
from da_goose.win_utils import ABE_BOTTOM, ABE_LEFT, ABE_RIGHT, ABE_TOP, TaskbarInfo

ALL_STATES = list(RoamState)
ALL_TRIGGERS = list(RoamTrigger)


def test_roam_state_flags():
    for state in ALL_STATES:
        expected = state not in (RoamState.HOME_ON_CHAIR, RoamState.SLEEPING)
        assert is_off_chair(state) is expected
    m = RoamMachine()
    assert m.state == RoamState.HOME_ON_CHAIR
    assert m.home and not m.off_chair
    assert m.trigger(RoamTrigger.NAP) == RoamState.SLEEPING
    assert m.home and not m.off_chair
    assert m.trigger(RoamTrigger.WAKE) == RoamState.HOME_ON_CHAIR


def test_home_transitions():
    home = RoamState.HOME_ON_CHAIR
    assert next_state(home, RoamTrigger.WANDER) == RoamState.WALKING
    assert next_state(home, RoamTrigger.SPRINT) == RoamState.RUNNING
    assert next_state(home, RoamTrigger.START_CHASE) == RoamState.RUNNING
    assert next_state(home, RoamTrigger.STEAL) == RoamState.CARRYING
    assert next_state(home, RoamTrigger.NAP) == RoamState.SLEEPING
    assert next_state(home, RoamTrigger.RESET) == RoamState.HOME_ON_CHAIR
    for trigger in (
        RoamTrigger.BEGIN_ATTACK,
        RoamTrigger.START_RETURN,
        RoamTrigger.ARRIVE_HOME,
        RoamTrigger.TACKLE,
        RoamTrigger.WAKE,
        RoamTrigger.INTERRUPT,
    ):
        assert next_state(home, trigger) == home


def test_walking_transitions():
    state = RoamState.WALKING
    assert next_state(state, RoamTrigger.SPRINT) == RoamState.RUNNING
    assert next_state(state, RoamTrigger.START_CHASE) == RoamState.RUNNING
    assert next_state(state, RoamTrigger.STEAL) == RoamState.CARRYING
    for trigger in (RoamTrigger.START_RETURN, RoamTrigger.INTERRUPT, RoamTrigger.TACKLE):
        assert next_state(state, trigger) == RoamState.RETURNING
    for trigger in (
        RoamTrigger.WANDER,
        RoamTrigger.NAP,
        RoamTrigger.WAKE,
        RoamTrigger.ARRIVE_HOME,
        RoamTrigger.BEGIN_ATTACK,
    ):
        assert next_state(state, trigger) == state
    assert next_state(state, RoamTrigger.RESET) == RoamState.HOME_ON_CHAIR


def test_running_transitions():
    state = RoamState.RUNNING
    assert next_state(state, RoamTrigger.BEGIN_ATTACK) == RoamState.CHASING
    assert next_state(state, RoamTrigger.STEAL) == RoamState.CARRYING
    for trigger in (RoamTrigger.START_RETURN, RoamTrigger.INTERRUPT, RoamTrigger.TACKLE):
        assert next_state(state, trigger) == RoamState.RETURNING
    for trigger in (
        RoamTrigger.WANDER,
        RoamTrigger.SPRINT,
        RoamTrigger.START_CHASE,
        RoamTrigger.NAP,
        RoamTrigger.WAKE,
        RoamTrigger.ARRIVE_HOME,
    ):
        assert next_state(state, trigger) == state
    assert next_state(state, RoamTrigger.RESET) == RoamState.HOME_ON_CHAIR


def test_carrying_transitions():
    state = RoamState.CARRYING
    assert next_state(state, RoamTrigger.STEAL) == RoamState.CARRYING
    for trigger in (RoamTrigger.START_RETURN, RoamTrigger.INTERRUPT, RoamTrigger.TACKLE):
        assert next_state(state, trigger) == RoamState.RETURNING
    for trigger in (
        RoamTrigger.WANDER,
        RoamTrigger.SPRINT,
        RoamTrigger.START_CHASE,
        RoamTrigger.BEGIN_ATTACK,
        RoamTrigger.NAP,
        RoamTrigger.WAKE,
        RoamTrigger.ARRIVE_HOME,
    ):
        assert next_state(state, trigger) == state
    assert next_state(state, RoamTrigger.RESET) == RoamState.HOME_ON_CHAIR


def test_chasing_transitions():
    state = RoamState.CHASING
    assert next_state(state, RoamTrigger.BEGIN_ATTACK) == RoamState.CHASING
    for trigger in (RoamTrigger.START_RETURN, RoamTrigger.INTERRUPT, RoamTrigger.TACKLE):
        assert next_state(state, trigger) == RoamState.RETURNING
    for trigger in (
        RoamTrigger.WANDER,
        RoamTrigger.SPRINT,
        RoamTrigger.START_CHASE,
        RoamTrigger.STEAL,
        RoamTrigger.NAP,
        RoamTrigger.WAKE,
        RoamTrigger.ARRIVE_HOME,
    ):
        assert next_state(state, trigger) == state
    assert next_state(state, RoamTrigger.RESET) == RoamState.HOME_ON_CHAIR


def test_returning_transitions():
    state = RoamState.RETURNING
    assert next_state(state, RoamTrigger.START_CHASE) == RoamState.RUNNING
    assert next_state(state, RoamTrigger.STEAL) == RoamState.CARRYING
    for trigger in (RoamTrigger.START_RETURN, RoamTrigger.INTERRUPT, RoamTrigger.TACKLE):
        assert next_state(state, trigger) == RoamState.RETURNING
    assert next_state(state, RoamTrigger.ARRIVE_HOME) == RoamState.HOME_ON_CHAIR
    for trigger in (
        RoamTrigger.WANDER,
        RoamTrigger.SPRINT,
        RoamTrigger.BEGIN_ATTACK,
        RoamTrigger.NAP,
        RoamTrigger.WAKE,
    ):
        assert next_state(state, trigger) == state
    assert next_state(state, RoamTrigger.RESET) == RoamState.HOME_ON_CHAIR


def test_sleeping_transitions():
    state = RoamState.SLEEPING
    assert next_state(state, RoamTrigger.WAKE) == RoamState.HOME_ON_CHAIR
    assert next_state(state, RoamTrigger.RESET) == RoamState.HOME_ON_CHAIR
    for trigger in ALL_TRIGGERS:
        if trigger in (RoamTrigger.WAKE, RoamTrigger.RESET):
            continue
        assert next_state(state, trigger) == state


def test_transition_table_is_total_and_deterministic():
    for state in ALL_STATES:
        for trigger in ALL_TRIGGERS:
            result = next_state(state, trigger)
            assert isinstance(result, RoamState)
            assert next_state(state, trigger) == result


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("off", (150.0, 150.0)),
        ("near", (0.0, 300.0)),
        ("whole", (0.0, 800.0)),
        ("weird-mode", (0.0, 300.0)),
    ],
)
def test_bounds_for_mode(mode, expected):
    assert bounds_for_mode(mode, 150.0, 0.0, 800.0, 150.0) == expected


def test_bounds_for_mode_clamps_to_work_area():
    # Home near the left edge: home is clamped into the work area, then the
    # near range is centered on that clamped home position.
    assert bounds_for_mode("near", 30.0, 50.0, 500.0, 220.0) == (50.0, 270.0)
    # Home near the right edge.
    assert bounds_for_mode("near", 480.0, 50.0, 500.0, 220.0) == (260.0, 500.0)
    # Reversed work bounds are normalised.
    assert bounds_for_mode("whole", 200.0, 800.0, 0.0) == (0.0, 800.0)
    # Home outside the work area is clamped inside.
    assert bounds_for_mode("near", -500.0, 0.0, 800.0, 100.0) == (0.0, 100.0)
    assert bounds_for_mode("off", 200.0, 0.0, 50.0) == (50.0, 50.0)
    assert bounds_for_mode("near", 300.0, 0.0, 800.0, -10.0) == (300.0, 300.0)


def test_compute_roam_track_bottom_taskbar():
    track = compute_roam_track(
        0, 0, 0, 0, 1920, 1040, 320, 270, TaskbarInfo(ABE_BOTTOM), None, "near"
    )
    assert (track.stage_left, track.stage_top) == (1510, 775)
    assert track.stage_w == 320 and track.stage_h == 270
    assert track.scale == 1.0
    assert track.home_x == 1670.0
    assert track.ground_y == 775 + 270 - 4.0
    assert track.ground_y == track.stage_top + track.stage_h - 4.0 * track.scale
    margin = 320.0 * 0.14
    assert track.work_min_x == pytest.approx(margin)
    assert track.work_max_x == pytest.approx(1920 - margin)
    assert track.min_x == 1450.0
    assert track.max_x == pytest.approx(1920 - margin)


def test_compute_roam_track_all_taskbar_edges():
    cases = [
        (ABE_BOTTOM, (0, 0, 1920, 1040), 1510, 775),
        (ABE_TOP, (0, 40, 1920, 1080), 1510, 35),
        (ABE_LEFT, (48, 0, 1920, 1080), 48, 815),
        (ABE_RIGHT, (0, 0, 1872, 1080), 1552, 815),
    ]
    for edge, (al, at, ar, ab), exp_x, exp_y in cases:
        track = compute_roam_track(
            0, 0, al, at, ar, ab, 320, 270, TaskbarInfo(edge), None, "near"
        )
        assert track.stage_left == exp_x
        assert track.stage_top == exp_y
        assert track.home_x == exp_x + 160.0
        assert track.ground_y == pytest.approx(exp_y + 270 - 4)
        assert track.min_x <= track.home_x <= track.max_x
        assert track.work_min_x <= track.min_x <= track.max_x <= track.work_max_x
        assert track.work_min_x == pytest.approx(al + 320 * 0.14)
        assert track.work_max_x == pytest.approx(ar - 320 * 0.14)


def test_compute_roam_track_modes_and_scaling():
    args = (0, 0, 0, 0, 1920, 1040)
    whole = compute_roam_track(*args, 320, 270, TaskbarInfo(ABE_BOTTOM), None, "whole")
    assert whole.min_x == whole.work_min_x
    assert whole.max_x == whole.work_max_x
    off = compute_roam_track(*args, 320, 270, TaskbarInfo(ABE_BOTTOM), 400, "off")
    assert off.min_x == off.max_x == off.home_x == 560.0

    scaled = compute_roam_track(
        *args, 416, 351, TaskbarInfo(ABE_BOTTOM), 400, "near"
    )
    assert scaled.scale == pytest.approx(416 / 320.0)
    assert scaled.stage_w == 416 and scaled.stage_h == 351
    assert scaled.stage_left == 400
    assert scaled.stage_top == 1040 - 351 + 5
    assert scaled.home_x == 400 + 208.0
    assert scaled.ground_y == pytest.approx(scaled.stage_top + 351 - 4.0 * (416 / 320.0))
    assert scaled.max_x - scaled.min_x <= 2 * NEAR_RANGE_PX + 1e-9


def test_compute_roam_track_clamps_saved_x_and_autohide():
    tight = compute_roam_track(
        0, 0, 0, 0, 1920, 1040, 320, 270, TaskbarInfo(ABE_BOTTOM), 99999, "whole"
    )
    assert tight.stage_left == 1600
    assert tight.max_x == pytest.approx(1920 - 320 * 0.14)
    auto = compute_roam_track(
        0, 0, 0, 0, 1920, 1080, 320, 270, TaskbarInfo(ABE_BOTTOM, True, 48), None, "near"
    )
    assert auto.stage_top == 767
    assert auto.ground_y == pytest.approx(767 + 270 - 4)
    assert auto.home_x == 1670.0


def test_motion_speeds_ordering():
    assert 0 < walk_speed(0) < walk_speed(50) < walk_speed(100)
    assert RETURN_SPEED < STEAL_SPEED < SPRINT_SPEED < RAMPAGE_SPEED
    assert GROUND_Y_DESIGN == 266.0


def test_advance_toward():
    assert advance_toward(10.0, 10.0, 5.0) == (10.0, True)
    assert advance_toward(10.0, 20.0, 4.0) == (14.0, False)
    assert advance_toward(10.0, 20.0, 10.0) == (20.0, True)
    assert advance_toward(10.0, 20.0, 99.0) == (20.0, True)
    assert advance_toward(20.0, 10.0, 4.0) == (16.0, False)
    assert advance_toward(20.0, 10.0, 10.0) == (10.0, True)
    assert advance_toward(5.0, 20.0, 0.0) == (20.0, True)
    assert advance_toward(5.0, 20.0, -3.0) == (20.0, True)
    x, arrived = advance_toward(5.0, 20.0, 1e-12)
    assert x > 5.0 and arrived is False
    # Never overshoots when approaching in small steps.
    x, arrived = 0.0, False
    for _ in range(30):
        x, arrived = advance_toward(x, 7.0, 0.5)
        assert x <= 7.0
    assert arrived and x == 7.0


def test_facing_for_delta():
    assert facing_for_delta(10.0) == 1.0
    assert facing_for_delta(-10.0) == -1.0
    assert facing_for_delta(0.2) == 0.0
    assert facing_for_delta(-0.5) == 0.0
    assert facing_for_delta(0.51) == 1.0
    assert facing_for_delta(-0.51) == -1.0


def test_activity_interval_range_and_walk_speed():
    for level in (-20, 0, 25, 65, 100, 250):
        low, high = activity_interval_range(level)
        assert high >= low + 4.0
        assert low >= 6.0
    assert activity_interval_range(0) == (80.0, 150.0)
    assert activity_interval_range(100) == (8.0, 16.0)
    low65, high65 = activity_interval_range(65)
    assert low65 == pytest.approx(80.0 - 0.72 * 65)
    assert high65 == pytest.approx(150.0 - 1.34 * 65)
    assert activity_interval_range(200) == activity_interval_range(100)
    assert activity_interval_range(-10) == activity_interval_range(0)
    # Higher activity means shorter wait between strolls.
    assert activity_interval_range(80)[0] < activity_interval_range(20)[0]
    assert activity_interval_range(80)[1] < activity_interval_range(20)[1]

    assert walk_speed(0) == 30.0
    assert walk_speed(100) == pytest.approx(58.0)
    assert walk_speed(50) == pytest.approx(44.0)
    assert walk_speed(-5) == walk_speed(0)
    assert walk_speed(200) == walk_speed(100)
    assert walk_speed(75) == pytest.approx(51.0)


def test_choose_steal_target_stays_in_bounds_and_runs_away():
    for seed in range(40):
        rng = random.Random(seed)
        target = choose_steal_target(0.0, 500.0, 250.0, rng=rng, min_run=60.0)
        assert 0.0 <= target <= 500.0
        assert abs(target - 250.0) >= 60.0
    # A single side with room: always runs to that side.
    for seed in range(20):
        rng = random.Random(seed)
        target = choose_steal_target(100.0, 300.0, 110.0, rng=rng, min_run=80.0)
        assert 190.0 <= target <= 300.0
    # Prefers the far part of the selected side.
    targets = [
        choose_steal_target(0.0, 400.0, 100.0, rng=random.Random(seed), min_run=60.0)
        for seed in range(100)
    ]
    assert all(t <= 40.0 or t >= 160.0 for t in targets)
    assert any(t >= 160.0 for t in targets)
    # Reversed bounds and home outside bounds.
    target = choose_steal_target(600.0, 100.0, 900.0, rng=random.Random(4), min_run=20.0)
    assert 100.0 <= target <= 600.0
    assert abs(target - 600.0) >= 20.0


def test_choose_steal_target_cramped_or_no_room():
    assert choose_steal_target(100.0, 100.0, 100.0) == 100.0
    assert choose_steal_target(100.0, 140.0, 120.0) == 100.0
    assert choose_steal_target(100.0, 140.0, 130.0) == 100.0
    assert choose_steal_target(100.0, 140.0, 110.0) == 140.0
    assert choose_steal_target(100.0, 140.0, 110.0, min_run=60.0) == 140.0
    # Randomness is injectable/deterministic.
    a = choose_steal_target(0.0, 500.0, 250.0, rng=random.Random(7))
    b = choose_steal_target(0.0, 500.0, 250.0, rng=random.Random(7))
    assert a == b
    # Default RNG path is also valid.
    t = choose_steal_target(0.0, 500.0, 250.0)
    assert 0.0 <= t <= 500.0 and abs(t - 250.0) >= 60.0
    # Finite float result.
    assert math.isfinite(t)


def test_point_in_rect_helpers():
    rect = (10.0, 20.0, 30.0, 40.0)
    assert point_in_rect(10.0, 20.0, rect)
    assert point_in_rect(40.0, 60.0, rect)
    assert point_in_rect(25.0, 35.0, rect)
    assert not point_in_rect(9.99, 20.0, rect)
    assert not point_in_rect(40.01, 60.0, rect)
    assert not point_in_rect(25.0, 19.0, rect)
    assert not point_in_rect(25.0, 60.1, rect)
    rects = [(0.0, 0.0, 10.0, 10.0), rect]
    assert point_in_any_rect(25.0, 35.0, rects)
    assert point_in_any_rect(5.0, 5.0, rects)
    assert not point_in_any_rect(50.0, 50.0, rects)
    assert not point_in_any_rect(0.0, 0.0, [])
