"""Frozen-aware resource paths for Da Goose Companion.

Development runs read assets from the repository root; PyInstaller bundles
them under ``sys._MEIPASS``.  Only small read-only assets belong here (never
config or logs).
"""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    """Return True when running inside a PyInstaller-style frozen app."""
    return bool(getattr(sys, "frozen", False))


def resource_base_dir() -> Path:
    """Return the directory that contains bundled resources."""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(str(meipass))
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_path(*parts: str) -> Path:
    """Return a path below the bundled resource root (may not exist)."""
    return resource_base_dir().joinpath(*parts)
