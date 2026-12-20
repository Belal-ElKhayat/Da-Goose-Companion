"""Pure roaming state machine and taskbar-track math for Da Goose Companion.

The window layer owns timers, painting and Qt events; everything in this
module is deterministic and Qt-free so the roaming rules can be unit tested
without a display or a running event loop.

Coordinates
-----------
Screen coordinates are Qt desktop logical pixels.  The "virtual stage" is the
classic 320x270 design box scaled by ``goose_scale``; :func:`compute_anchor`
places that stage for the current taskbar edge, and the goose's feet rest on
the stage's ground line (:data:`GROUND_Y_DESIGN`).  Roaming happens along that
ground line so the goose always appears to walk on the taskbar / floor line
computed for the monitor it is on, whichever edge the taskbar is docked to.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from enum import Enum
from typing import Any

from .win_utils import TaskbarInfo, compute_anchor

# Design-space stage (matches the historical 320x270 window).
STAGE_W = 320.0
STAGE_H = 270.0
GROUND_Y_DESIGN = STAGE_H - 4.0

# Roaming tuning.
NEAR_RANGE_PX = 220.0
WALK_SPEED_MIN = 30.0
WALK_SPEED_MAX = 58.0
SPRINT_SPEED = 120.0
STEAL_SPEED = 105.0
RETURN_SPEED = 88.0
RAMPAGE_SPEED = 230.0
ROAM_EDGE_MARGIN_RATIO = 0.14  # fraction of stage width kept clear at screen edges

VALID_ROAMING_MODES = ("off", "near", "whole")


class RoamState(str, Enum):
    """Explicit roaming states for the goose."""

    HOME_ON_CHAIR = "home_on_chair"
    WALKING = "walking"
    RUNNING = "running"
    CARRYING = "carrying"
    SLEEPING = "sleeping"
    CHASING = "chasing"
    RETURNING = "returning"


class RoamTrigger(str, Enum):
    """Events that can move the roaming state machine."""

    WANDER = "wander"
    SPRINT = "sprint"
    START_CHASE = "start_chase"
    BEGIN_ATTACK = "begin_attack"
    STEAL = "steal"
    START_RETURN = "start_return"
    ARRIVE_HOME = "arrive_home"
    TACKLE = "tackle"
    NAP = "nap"
    WAKE = "wake"
    INTERRUPT = "interrupt"
    RESET = "reset"


# Explicit transition table.  A trigger that is not listed for the current
# state is ignored (the state is unchanged).
_TRANSITIONS: dict[RoamState, dict[RoamTrigger, RoamState]] = {
    RoamState.HOME_ON_CHAIR: {
        RoamTrigger.WANDER: RoamState.WALKING,
        RoamTrigger.SPRINT: RoamState.RUNNING,
        RoamTrigger.START_CHASE: RoamState.RUNNING,
        RoamTrigger.STEAL: RoamState.CARRYING,
        RoamTrigger.NAP: RoamState.SLEEPING,
        RoamTrigger.RESET: RoamState.HOME_ON_CHAIR,
    },
    RoamState.WALKING: {
        RoamTrigger.SPRINT: RoamState.RUNNING,
        RoamTrigger.START_CHASE: RoamState.RUNNING,
        RoamTrigger.STEAL: RoamState.CARRYING,
        RoamTrigger.START_RETURN: RoamState.RETURNING,
        RoamTrigger.INTERRUPT: RoamState.RETURNING,
        RoamTrigger.TACKLE: RoamState.RETURNING,
        RoamTrigger.RESET: RoamState.HOME_ON_CHAIR,
    },
    RoamState.RUNNING: {
        RoamTrigger.BEGIN_ATTACK: RoamState.CHASING,
        RoamTrigger.STEAL: RoamState.CARRYING,
        RoamTrigger.START_RETURN: RoamState.RETURNING,
        RoamTrigger.INTERRUPT: RoamState.RETURNING,
        RoamTrigger.TACKLE: RoamState.RETURNING,
        RoamTrigger.RESET: RoamState.HOME_ON_CHAIR,
    },
    RoamState.CARRYING: {
        RoamTrigger.STEAL: RoamState.CARRYING,
        RoamTrigger.START_RETURN: RoamState.RETURNING,
        RoamTrigger.INTERRUPT: RoamState.RETURNING,
        RoamTrigger.TACKLE: RoamState.RETURNING,
        RoamTrigger.RESET: RoamState.HOME_ON_CHAIR,
    },
    RoamState.CHASING: {
        RoamTrigger.BEGIN_ATTACK: RoamState.CHASING,
        RoamTrigger.START_RETURN: RoamState.RETURNING,
        RoamTrigger.INTERRUPT: RoamState.RETURNING,
        RoamTrigger.TACKLE: RoamState.RETURNING,
        RoamTrigger.RESET: RoamState.HOME_ON_CHAIR,
    },
    RoamState.RETURNING: {
        RoamTrigger.START_CHASE: RoamState.RUNNING,
        RoamTrigger.STEAL: RoamState.CARRYING,
        RoamTrigger.START_RETURN: RoamState.RETURNING,
        RoamTrigger.INTERRUPT: RoamState.RETURNING,
        RoamTrigger.TACKLE: RoamState.RETURNING,
        RoamTrigger.ARRIVE_HOME: RoamState.HOME_ON_CHAIR,
        RoamTrigger.RESET: RoamState.HOME_ON_CHAIR,
    },
    RoamState.SLEEPING: {
        RoamTrigger.WAKE: RoamState.HOME_ON_CHAIR,
        RoamTrigger.RESET: RoamState.HOME_ON_CHAIR,
    },
}


def next_state(state: RoamState, trigger: RoamTrigger) -> RoamState:
    """Return the state reached from ``state`` by ``trigger`` (pure)."""
    return _TRANSITIONS.get(state, {}).get(trigger, state)


def is_off_chair(state: RoamState) -> bool:
    """True when the goose is physically away from its chair."""
    return state not in (RoamState.HOME_ON_CHAIR, RoamState.SLEEPING)


class RoamMachine:
    """Tiny mutable wrapper around :func:`next_state` for the main window."""

    def __init__(self, state: RoamState = RoamState.HOME_ON_CHAIR):
        self.state = state

    @property
    def off_chair(self) -> bool:
        return is_off_chair(self.state)

    @property
    def home(self) -> bool:
        return self.state in (RoamState.HOME_ON_CHAIR, RoamState.SLEEPING)

    def trigger(self, trigger: RoamTrigger) -> RoamState:
        self.state = next_state(self.state, trigger)
        return self.state


# ---------------------------------------------------------------------------
# Taskbar track math
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class RoamTrack:
    """Resolved walking track for the current monitor and taskbar edge.

    All coordinates are in screen (desktop logical) pixels.
    """

    home_x: float
    ground_y: float
    min_x: float
    max_x: float
    work_min_x: float
    work_max_x: float
    stage_left: int
    stage_top: int
    stage_w: int
    stage_h: int
    scale: float


def bounds_for_mode(
    mode: str,
    home_x: float,
    work_min_x: float,
    work_max_x: float,
    near_range: float = NEAR_RANGE_PX,
) -> tuple[float, float]:
    """Return the allowed feet-x range for a roaming mode.

    ``off`` pins the goose at home, ``near`` allows short strolls around the
    chair and ``whole`` covers the whole work-area width.  The home position
    is always inside the returned bounds.
    """
    low_work = min(work_min_x, work_max_x)
    high_work = max(work_min_x, work_max_x)
    home = max(low_work, min(high_work, float(home_x)))
    if mode == "off":
        return home, home
    if mode == "whole":
        return low_work, high_work
    lo = max(low_work, home - max(0.0, float(near_range)))
    hi = min(high_work, home + max(0.0, float(near_range)))
    return lo, hi


def compute_roam_track(
    screen_left: int,
    screen_top: int,
    avail_left: int,
    avail_top: int,
    avail_right: int,
    avail_bottom: int,
    stage_w: int,
    stage_h: int,
    taskbar: TaskbarInfo | None = None,
    saved_x: int | None = None,
    mode: str = "near",
    near_range: float = NEAR_RANGE_PX,
) -> RoamTrack:
    """Resolve the home ground point and walking bounds for a screen.

    The home anchor is computed with :func:`compute_anchor` so all four
    taskbar edges, auto-hide taskbars and multi-monitor work areas behave
    exactly like the seated goose.  The ground line is the stage's own floor
    line, which keeps the goose's feet visually planted on the taskbar/floor
    for every edge.
    """
    tx, ty = compute_anchor(
        screen_left,
        screen_top,
        avail_left,
        avail_top,
        avail_right,
        avail_bottom,
        stage_w,
        stage_h,
        taskbar,
        saved_x,
    )
    scale = max(0.1, float(stage_w) / STAGE_W)
    ground_y = float(ty + stage_h) - 4.0 * scale
    home_x = float(tx) + float(stage_w) / 2.0
    margin = STAGE_W * ROAM_EDGE_MARGIN_RATIO * scale
    work_min_x = min(float(avail_left) + margin, home_x)
    work_max_x = max(float(avail_right) - margin, home_x)
    min_x, max_x = bounds_for_mode(mode, home_x, work_min_x, work_max_x, near_range)
    return RoamTrack(
        home_x=home_x,
        ground_y=ground_y,
        min_x=min_x,
        max_x=max_x,
        work_min_x=work_min_x,
        work_max_x=work_max_x,
        stage_left=int(tx),
        stage_top=int(ty),
        stage_w=int(stage_w),
        stage_h=int(stage_h),
        scale=scale,
    )


# ---------------------------------------------------------------------------
# Motion & pacing helpers
# ---------------------------------------------------------------------------
def advance_toward(current: float, target: float, max_step: float) -> tuple[float, bool]:
    """Move ``current`` toward ``target`` by at most ``max_step``.

    Returns ``(new_value, arrived)``.  Overshoot is clamped onto the target so
    turnarounds are smooth and never jitter across the goal.
    """
    delta = float(target) - float(current)
    if abs(delta) <= 1e-9:
        return float(target), True
    if max_step <= 0.0 or abs(delta) <= float(max_step):
        return float(target), True
    return float(current) + math.copysign(float(max_step), delta), False


def facing_for_delta(delta: float, deadzone: float = 0.5) -> float:
    """Return +1.0 (right) / -1.0 (left) / 0.0 (no change needed)."""
    if delta > deadzone:
        return 1.0
    if delta < -deadzone:
        return -1.0
    return 0.0


def activity_interval_range(activity_level: int) -> tuple[float, float]:
    """Seconds between voluntary strolls for an activity level (0-100)."""
    level = max(0, min(100, int(activity_level)))
    low = max(6.0, 80.0 - 0.72 * level)
    high = max(low + 4.0, 150.0 - 1.34 * level)
    return low, high


def walk_speed(activity_level: int) -> float:
    """Waddle speed in screen pixels per second for an activity level."""
    level = max(0, min(100, int(activity_level)))
    return WALK_SPEED_MIN + (WALK_SPEED_MAX - WALK_SPEED_MIN) * level / 100.0


def choose_steal_target(
    low: float,
    high: float,
    home_x: float,
    rng: Any = None,
    min_run: float = 60.0,
) -> float:
    """Pick a getaway point for Goose Heist inside ``[low, high]``.

    The goose prefers the far half of the available range so the theft feels
    like an actual chase; if the range is too cramped on one side it uses the
    roomier side, and if there is no room at all it pins to the closest edge.
    Deterministic when passed a :class:`random.Random` instance.
    """
    if rng is None:
        rng = random
    lo, hi = sorted((float(low), float(high)))
    home = max(lo, min(hi, float(home_x)))
    left = home - lo
    right = hi - home
    options: list[tuple[float, float]] = []
    if left >= min_run:
        options.append((lo, home - min_run))
    if right >= min_run:
        options.append((home + min_run, hi))
    if not options:
        if left <= 0.0 and right <= 0.0:
            return home
        return lo if left >= right else hi
    a, b = rng.choice(options)
    span = b - a
    if span > 0.0:
        # Bias toward the far part of the chosen side (a proper getaway!).
        return float(rng.uniform(a + span * 0.25, b))
    return float(a)


# ---------------------------------------------------------------------------
# Hit testing helpers
# ---------------------------------------------------------------------------
def point_in_rect(x: float, y: float, rect: tuple[float, float, float, float]) -> bool:
    rx, ry, rw, rh = rect
    return rx <= x <= rx + rw and ry <= y <= ry + rh


def point_in_any_rect(x: float, y: float, rects: list[tuple[float, float, float, float]]) -> bool:
    return any(point_in_rect(x, y, rect) for rect in rects)
