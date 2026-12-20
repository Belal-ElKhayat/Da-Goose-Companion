"""Da Goose Companion — Main entry point."""

import signal
import sys
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QApplication

from config_manager import ConfigManager
from goose_window import GooseWindow


def main():
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("Da Goose Companion")
    app.setApplicationDisplayName("Da Goose Companion")
    app.setOrganizationName("DaGoose")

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

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
