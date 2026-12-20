"""Daily stats report dialog for Da Goose Companion.

Reads the local stats JSON and presents a summary. Purely local — no network calls.
"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from . import APP_NAME, __version__
from .daily_stats import get_achievements, get_stats_snapshot
from .dialogs import dialog_icon

DIALOG_STYLE = """\
QDialog { background:#1A1C23; color:#E2E8F0; font-family:'Segoe UI',system-ui,sans-serif; font-size:13px; }
QLabel { color:#CBD5E0; }
QLabel#title { color:#F8FAFC; font-size:16px; font-weight:700; }
QLabel#muted { color:#8B95A7; font-size:11px; }
QPushButton { background:#2D3748; border:1px solid #4A5568; border-radius:6px; color:#F7FAFC; padding:6px 12px; font-weight:600; min-height:18px; }
QPushButton:hover { background:#3C4758; border-color:#718096; }
"""

def _title_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("title")
    return lbl


def _muted_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("muted")
    return lbl


class StatsReportDialog(QDialog):
    """Shows a summary of the user's daily stats and achievements."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} — Stats Report")
        self.setWindowIcon(dialog_icon())
        self.setFixedSize(400, 360)
        self.setStyleSheet(DIALOG_STYLE)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 18)
        root.setSpacing(12)

        # Header
        root.addWidget(_title_label(f"{APP_NAME} — Stats Report"))

        # Stats snapshot
        data = get_stats_snapshot()

        # Version / date
        ver = data.get("version") or __version__
        root.addWidget(_muted_label(f"Version {ver}"))

        today = data.get("last_session_date") or "—"
        root.addWidget(_muted_label(f"Last session: {today}"))

        # Honks
        honks = data.get("total_honks", 0)
        root.addWidget(_muted_label(f"Total honks: {honks}"))

        # Playtime
        playtime_sec = data.get("total_playtime_sec", 0)
        mins = playtime_sec // 60
        root.addWidget(_muted_label(f"Total playtime: {mins} min"))

        # Sessions today
        sessions = data.get("sessions_today", 0)
        root.addWidget(_muted_label(f"Sessions today: {sessions}"))

        # Achievements
        achies = get_achievements()
        achies_text = ", ".join(achies) if achies else "None yet"
        root.addWidget(_muted_label(f"Achievements: {achies_text}"))

        root.addStretch()

        # Buttons
        btns = QHBoxLayout()
        close_btn = QPushButton("Close")
        close_btn.setDefault(True)
        close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        root.addLayout(btns)

        self.setTabOrder(close_btn, close_btn)  # single-button tab order
