"""Da Goose Companion — Main entry point."""

import signal
import sys

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QApplication

from . import APP_NAME, ORG_NAME, __version__
from .config_manager import ConfigManager
from .goose_window import GooseWindow


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(ORG_NAME)

    # IMPORTANT: False prevents Qt from terminating the app when modal dialogs (Settings) close!
    # Explicit exit is handled cleanly via right-click menu -> Exit Da Goose.
    app.setQuitOnLastWindowClosed(False)

    # Allow Ctrl+C to kill the app from terminal
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    pulse = QTimer()
    pulse.start(400)
    pulse.timeout.connect(lambda: None)

    config = ConfigManager()
    goose = GooseWindow(config)
    goose.show()

    return app.exec()


if __name__ == "__main__":
    main()
