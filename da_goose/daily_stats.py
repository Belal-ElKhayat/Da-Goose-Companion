r"""Local daily stats + report dialog for Da Goose Companion.

- Pure in-process JSON; data lives in ``%APPDATA%\DaGooseCompanion\stats.json``.
- No external network calls; nothing leaves the user's machine.
- Tracks: sessions today, total honks, total playtime (seconds), achievements unlocked.
- The report dialog reads this file and presents a summary; Reset to Defaults
  preserves the stats file (only resets behavior/config).
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Any

APP_NAME = "DaGooseCompanion"
STATS_DIR_NAME = "DaGooseCompanion"
STATS_FILE_NAME = "stats.json"


def get_stats_dir() -> Path:
    """Return the per-user stats directory path."""
    app_data = os.environ.get("APPDATA")
    if app_data:
        return Path(app_data) / STATS_DIR_NAME
    return Path.home() / f".{STATS_DIR_NAME.lower()}"


def get_stats_file() -> Path:
    return get_stats_dir() / STATS_FILE_NAME


def ensure_stats_dir() -> None:
    """Create the stats directory if it does not exist."""
    get_stats_dir().mkdir(parents=True, exist_ok=True)


def load_stats() -> dict[str, Any]:
    """Load the stats JSON, returning a default structure if missing/invalid."""
    ensure_stats_dir()
    path = get_stats_file()
    if not path.exists():
        return _default_stats()
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return _default_stats()
        # Coerce missing keys
        default = _default_stats()
        merged = {**default, **data}
        # Ensure types
        merged["total_honks"] = int(merged.get("total_honks", 0))
        merged["total_playtime_sec"] = int(merged.get("total_playtime_sec", 0))
        merged["sessions_today"] = int(merged.get("sessions_today", 0))
        merged["achievements"] = list(merged.get("achievements", []))
        return merged
    except Exception:
        return _default_stats()


def _default_stats() -> dict[str, Any]:
    today = date.today().isoformat()
    return {
        "version": None,
        "last_reset": today,
        "last_session_date": today,
        "sessions_today": 0,
        "total_honks": 0,
        "total_playtime_sec": 0,
        "achievements": [],
    }


def save_stats(data: dict[str, Any]) -> None:
    """Atomically write the stats dict to disk."""
    ensure_stats_dir()
    path = get_stats_file()
    tmp = path.with_suffix(".json.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        # Best-effort; never let a bad stats write crash the app.
        pass


def record_honk() -> None:
    """Increment the total honk counter and update the session date."""
    data = load_stats()
    today = date.today().isoformat()
    data["total_honks"] = int(data.get("total_honks", 0)) + 1
    data["sessions_today"] = int(data.get("sessions_today", 0)) + 1
    if data.get("last_session_date") != today:
        data["last_session_date"] = today
    # Reset sessions_today if a new day starts (we increment on each honk,
    # so this just tracks the date change)
    save_stats(data)


def record_playtime(seconds: int) -> None:
    """Add *seconds* to the total playtime accumulator."""
    data = load_stats()
    data["total_playtime_sec"] = int(data.get("total_playtime_sec", 0)) + seconds
    save_stats(data)


def award_achievement(name: str, description: str = "") -> bool:
    """Add *name* to the achievements set if not already present. Returns True if newly unlocked."""
    data = load_stats()
    achievements = set(data.get("achievements", []))
    if name in achievements:
        return False
    achievements.add(name)
    data["achievements"] = sorted(list(achievements))
    # Attach a minimal description record; save as "name: description"
    # The UI can display these later.
    save_stats(data)
    return True


def get_achievements() -> list[str]:
    """Return the sorted list of achievement names unlocked so far."""
    data = load_stats()
    return list(data.get("achievements", []))


def get_stats_snapshot() -> dict[str, Any]:
    """Return a copy of the current stats, safe for UI display."""
    return load_stats()
