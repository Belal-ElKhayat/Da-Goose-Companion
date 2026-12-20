"""Application paths and logging setup for Da Goose Companion.

Logs are written to ``%APPDATA%\\DaGooseCompanion\\logs\\da_goose.log`` on Windows
(or ``~/.dagoosecompanion/logs`` elsewhere).  Logging never stores API keys or
screenshot data.
"""

from __future__ import annotations

import logging
import logging.handlers
import os
import sys
import threading
from pathlib import Path

from . import APP_ID

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_MAX_BYTES = 1_000_000
_BACKUP_COUNT = 3


def get_app_dir() -> Path:
    """Return the per-user application data directory."""
    app_data = os.environ.get("APPDATA")
    if app_data:
        return Path(app_data) / APP_ID
    return Path.home() / f".{APP_ID.lower()}"


def get_log_dir() -> Path:
    """Return the log directory, creating it if needed."""
    path = get_app_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_log_file() -> Path:
    return get_log_dir() / "da_goose.log"


def setup_logging(level: int = logging.INFO) -> Path:
    """Configure rotating file logging and install crash hooks.

    Safe to call more than once (for example from tests).
    """
    logger = logging.getLogger("da_goose")
    logger.setLevel(level)
    logger.propagate = False

    log_file = get_log_file()
    if not any(isinstance(h, logging.handlers.RotatingFileHandler) for h in logger.handlers):
        handler = logging.handlers.RotatingFileHandler(
            log_file,
            maxBytes=_MAX_BYTES,
            backupCount=_BACKUP_COUNT,
            encoding="utf-8",
        )
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        handler.setLevel(level)
        logger.addHandler(handler)

    _install_excepthooks()
    return log_file


def _install_excepthooks() -> None:
    log = logging.getLogger("da_goose.crash")

    def _sys_hook(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        log.critical("Unhandled exception", exc_info=(exc_type, exc_value, exc_tb))

    def _thread_hook(args: threading.ExceptHookArgs):
        exc = args.exc_value
        if exc is None:
            return
        log.critical(
            "Unhandled exception in thread %r",
            getattr(args.thread, "name", "?"),
            exc_info=(args.exc_type, exc, args.exc_traceback),
        )

    sys.excepthook = _sys_hook
    threading.excepthook = _thread_hook


def open_log_folder() -> Path | None:
    """Open the log directory in the OS file manager (best-effort)."""
    path = get_log_dir()
    try:
        if sys.platform == "win32":
            os.startfile(str(path))
        else:
            import subprocess

            subprocess.Popen(["xdg-open", str(path)])
    except Exception:  # pragma: no cover - platform/file manager dependent
        logging.getLogger("da_goose").exception("Could not open log folder: %s", path)
    return path
