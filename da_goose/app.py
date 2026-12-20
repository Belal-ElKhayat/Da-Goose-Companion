"""Da Goose Companion — Main entry point."""

from __future__ import annotations

import logging
import signal
import sys

from PyQt6.QtCore import QLockFile, QStandardPaths, Qt, QTimer
from PyQt6.QtWidgets import QApplication, QMessageBox

from . import APP_ID, APP_NAME, ORG_NAME, __version__
from .config_manager import ConfigManager
from .constants import AI_CONSENT_VERSION
from .dialogs import FirstRunConsentDialog
from .goose_window import GooseWindow, create_tray_icon
from .logging_setup import setup_logging
from .sound_bank import SoundBank
from .sound_effects import SoundFX

log = logging.getLogger("da_goose.app")


def _acquire_single_instance_lock() -> QLockFile | None:
    """Return a held QLockFile if this is the only running copy, else None."""
    temp_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.TempLocation) or "."
    lock = QLockFile(f"{temp_dir}/{APP_ID}.lock")
    lock.setStaleLockTime(30_000)
    if lock.tryLock(200):
        return lock
    return None


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(ORG_NAME)
    app.setWindowIcon(create_tray_icon())

    # IMPORTANT: False prevents Qt from terminating the app when modal dialogs (Settings) close!
    # Explicit exit is handled cleanly via right-click menu -> Exit Da Goose.
    app.setQuitOnLastWindowClosed(False)

    log_file = setup_logging()
    log.info("Starting %s v%s", APP_NAME, __version__)

    lock = _acquire_single_instance_lock()
    if lock is None:
        log.info("Another instance is already running; exiting")
        QMessageBox.information(
            None,
            APP_NAME,
            "Da Goose is already running on your taskbar or in the system tray!",
        )
        return 0

    # Allow Ctrl+C to kill the app from terminal
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    pulse = QTimer()
    pulse.start(400)
    pulse.timeout.connect(lambda: None)

    config = ConfigManager()

    # First-run privacy / AI consent dialog. Declining keeps the goose and the
    # local doomscroll guard working while AI screen peeking stays disabled.
    try:
        consent_version = int(config.get("ai_consent_version", 0) or 0)
    except (TypeError, ValueError):
        consent_version = 0
    if consent_version < AI_CONSENT_VERSION:
        dialog = FirstRunConsentDialog()
        dialog.exec()
        config.set("ai_consent_version", AI_CONSENT_VERSION, auto_save=False)
        config.set("ai_consent_granted", bool(dialog.granted), auto_save=False)
        if not dialog.granted:
            config.set("ai_auto_peek_interval", 0, auto_save=False)
        config.save()
        log.info(
            "First-run AI consent %s (version %d)",
            "granted" if dialog.granted else "declined",
            AI_CONSENT_VERSION,
        )

    SoundFX.configure(
        bool(config.get("sound_enabled", True)),
        float(config.get("sound_volume", 0.7)),
        config.get("sound_pack", "default"),
    )
    SoundFX.preload_async()
    SoundBank.preload_async()

    goose = GooseWindow(config)
    QTimer.singleShot(0, SoundBank.warm_up)
    app.aboutToQuit.connect(goose._cleanup)
    goose.show()

    rc = app.exec()
    goose._cleanup()
    lock.unlock()
    log.info("Da Goose exiting with code %s (log: %s)", rc, log_file)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
