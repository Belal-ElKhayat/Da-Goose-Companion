"""Pure focus/Pomodoro + break reminder module for Da Goose Companion.

- Timeboxed work sessions (default 25 min) with short breaks (5 min).
- No OS-level hotkeys (privacy/local only).
- Calls a callback on each second tick so the UI can update a progress bar.
- Completely local: no network calls, no persisted state beyond what the
  Settings dialog writes to config.json.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum


class PomodoroState(Enum):
    IDLE = "idle"        # not in a session
    WORK = "work"        # in a work interval
    SHORT_BREAK = "short_break"  # break between work intervals
    LONG_BREAK = "long_break"    # break after N work intervals


@dataclass
class PomodoroConfig:
    work_sec: int = 25 * 60       # 25 minutes
    short_break_sec: int = 5 * 60   # 5 minutes
    long_break_sec: int = 15 * 60   # 15 minutes
    long_interval: int = 4         # every 4 work intervals trigger a long break
    cycles: int = 0              # 0 means run indefinitely


@dataclass
class PomodoroTick:
    """Emitted on each second tick so the UI can update a progress bar."""
    elapsed: int          # seconds elapsed in current interval
    total: int            # seconds total for current interval
    state: PomodoroState
    cycle: int            # which cycle # (1-indexed)


class PomodoroModel:
    """Pure logic — no Qt imports at the model level (callbacks are plain functions)."""

    def __init__(self, config: PomodoroConfig | None = None, on_tick: Callable[[PomodoroTick], None] | None = None):
        self._config = config or PomodoroConfig()
        self._on_tick = on_tick
        self._state: PomodoroState = PomodoroState.IDLE
        self._cycle = 0
        self._interval_start: float = 0.0
        self._elapsed_in_interval: float = 0.0
        self._work_intervals_completed = 0

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Begin a new work interval (or resume from pause)."""
        if self._state == PomodoroState.IDLE or self._state == PomodoroState.LONG_BREAK:
            self._cycle += 1
            self._state = PomodoroState.WORK
            self._interval_start = time.monotonic()
            self._elapsed_in_interval = 0.0
        elif self._state in (
            PomodoroState.WORK,
            PomodoroState.SHORT_BREAK,
            PomodoroState.LONG_BREAK,
        ):
            # already running — just ensure timestamps are fresh
            pass
        self._notify()

    def pause(self) -> None:
        """Pause the current interval; elapsed time is remembered."""
        if self._state in (PomodoroState.WORK, PomodoroState.SHORT_BREAK, PomodoroState.LONG_BREAK):
            self._elapsed_in_interval = time.monotonic() - self._interval_start
            self._state = PomodoroState.IDLE
        self._notify()

    def resume(self) -> None:
        """Resume a paused interval."""
        if self._state == PomodoroState.IDLE:
            self._interval_start = time.monotonic() - self._elapsed_in_interval
            self.start()
        self._notify()

    def skip_current(self) -> None:
        """Force-end the current interval and move to the next state."""
        self._state = PomodoroState.IDLE
        self._advance_cycle()
        self._notify()

    def get_state(self) -> tuple[PomodoroState, int, int]:
        """Return (state, elapsed_sec, total_sec) for the UI."""
        return self._state, int(self._elapsed_in_interval), self._total_for_current()

    def _total_for_current(self) -> int:
        if self._state == PomodoroState.WORK:
            return self._config.work_sec
        if self._state == PomodoroState.SHORT_BREAK:
            return self._config.short_break_sec
        return self._config.long_break_sec

    def _advance_cycle(self) -> None:
        """Move from the current interval to the next state."""
        was_long = self._state == PomodoroState.LONG_BREAK
        if not was_long and self._cycle >= self._config.long_interval:
            self._state = PomodoroState.LONG_BREAK
        elif self._state == PomodoroState.LONG_BREAK:
            self._cycle = 0
            self._state = PomodoroState.WORK
        elif self._state in (PomodoroState.WORK, PomodoroState.SHORT_BREAK):
            # transition to next state
            if self._state == PomodoroState.WORK:
                self._work_intervals_completed += 1
                if self._work_intervals_completed >= self._config.long_interval and not was_long:
                    self._state = PomodoroState.LONG_BREAK
                else:
                    self._state = PomodoroState.SHORT_BREAK
            else:
                # short break → work
                self._state = PomodoroState.WORK
                self._work_intervals_completed = 0
        self._notify()

    def _notify(self) -> None:
        if self._on_tick is not None:
            try:
                tick = PomodoroTick(
                    elapsed=int(self._elapsed_in_interval),
                    total=self._total_for_current(),
                    state=self._state,
                    cycle=self._cycle,
                )
                self._on_tick(tick)
            except Exception:
                pass
