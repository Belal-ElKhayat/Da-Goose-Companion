"""Achievements state and toasts for Da Goose Companion.

- Pure logic; no UI imports at the model level.
- Awards are tracked in ``daily_stats.py`` (JSON local store).
- The goose window can call ``award()`` when milestones are reached;
  the UI (tray/toast or status bar) can observe the achievement list.
"""

from __future__ import annotations

from collections.abc import Callable

from .daily_stats import award_achievement

#: Callback invoked when a new achievement is unlocked.
#  The UI can set this to show a toast, update a tray tip, etc.
_on_achievement_unlock: Callable[[str, str], None] | None = None


def set_achievement_unlocked_callback(callback: Callable[[str, str], None] | None) -> None:
    """Register a callback that fires when a new achievement is unlocked.

    *callback* receives ``(achievement_name, description)``.
    """
    global _on_achievement_unlock
    _on_achievement_unlock = callback


def award(name: str, description: str = "") -> bool:
    """Grant *achievement*; returns True if it was newly unlocked.

    Side-effect: if ``_on_achievement_unlock`` is set, it fires.
    """
    newly = award_achievement(name, description)
    if newly and _on_achievement_unlock is not None:
        try:
            _on_achievement_unlock(name, description)
        except Exception:
            pass
    return newly


# --- Milestone helpers (call these from goose_window or roaming) ---

def check_and_award_first_honk() -> bool:
    """Award the 'First Honk' achievement the very first time the user honks."""
    return award("First Honk", "Play your first goose honk")


def check_and_award_ten_honks() -> bool:
    """Award the 'Chatty Goose' achievement after 10 honks total."""
    from .daily_stats import load_stats
    data = load_stats()
    total = int(data.get("total_honks", 0))
    if total >= 10:
        # Guard: only award once
        achievements = set(data.get("achievements", []))
        if "Chatty Goose" not in achievements:
            return award("Chatty Goose", "Honk 10 times total")
    return False


def check_and_award_first_roam() -> bool:
    """Award the 'Wanderer' achievement the first time the goose leaves the chair."""
    return award("Wanderer", "Roam off the chair for the first time")


def check_and_award_long_roam(seconds: int) -> bool:
    """Award the 'Road Rager' achievement if the goose roams continuously for *seconds*."""
    from .daily_stats import load_stats
    data = load_stats()
    # We store the longest single roam duration in the stats under a key;
    # for simplicity we just check if the parameter exceeds 5 minutes.
    if seconds >= 300 and "Road Rager" not in set(data.get("achievements", [])):
        return award("Road Rager", f"Roam continuously for {seconds // 60} minutes")
    return False


def check_and_award_nap() -> bool:
    """Award the 'Sleepy Goose' achievement when the goose naps."""
    return award("Sleepy Goose", "Take a nap on the chair")
