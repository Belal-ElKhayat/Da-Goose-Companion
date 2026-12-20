"""Onboarding dialog for Da Goose Companion - shows first-run tips and feature highlights."""

from __future__ import annotations

from PyQt6.QtCore import QSize, Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QIcon
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
)

from . import APP_NAME, REPO_URL, __version__
from .resources import resource_path

DIALOG_STYLE = """\
QDialog { background:#1A1C23; color:#E2E8F0; font-family:'Segoe UI',system-ui,sans-serif; font-size:13px; }
QLabel { color:#CBD5E0; }
QLabel#headerTitle { color:#F8FAFC; font-size:17px; font-weight:700; }
QLabel#headerSub { color:#94A3B8; font-size:12px; }
QPushButton { background:#2D3748; border:1px solid #4A5568; border-radius:6px; color:#F7FAFC; padding:6px 12px; font-weight:600; min-height:18px; }
QPushButton:hover { background:#3C4758; border-color:#718096; }
QPushButton:focus { border:1px solid #FFD23F; }
"""

INTRO_HTML = f"""\
<h3 style="color:#FFD23F; margin-top:0;">Welcome to {APP_NAME}!</h3>\
<p>I'm your friendly desktop goose. I live on your taskbar and love to amuse you — or gently nudge you back to work.</p>\
<ul>\
  <li><b>Roaming.</b> I can walk around your screens, stay near the chair, or wander the whole desktop.</li>\
  <li><b>Chaos Modes.</b> Heist, DJ, Honk Bomb, Rage, and more — toggle from the tray menu.</li>\
  <li><b>Doomscroll Guard.</b> I'll alert you if you spend too long on distraction sites. Optional window close.</li>\
  <li><b>Skins.</b> 11 styles from Classic to Cyberpunk — change in the tray menu or Settings.</li>\
  <li><b>Sounds.</b> A growing pack of goose honks, gosling peeps, and custom user recordings.</li>\
  <li><b>Focus.</b> Pomodoro-style work timer with break reminders.</li>\
  <li><b>AI Peek.</b> Optional screen capture with your own Gemini key — nothing is sent without your consent.</li>\
</ul>\
"""

CONSENT_HTML = f"""\
<h3 style="color:#FFD23F; margin-top:0;">Privacy & AI Consent</h3>\
<p>Da Goose Companion is local-first. No analytics or telemetry is ever sent.</p>\
<p><b>AI Screen Peeker</b> is optional. When enabled, it captures a downscaled JPEG of your screen and sends it to Google's Gemini API using <b>your own API key</b>. Captured images are never stored or logged by the app.</p>\
<p>Your API key is encrypted at rest with Windows DPAPI. See <a href="%{REPO_URL}/blob/main/PRIVACY.md">PRIVACY.md</a> for details.</p>\
"""


def dialog_icon() -> QIcon:
    """Load the app icon from bundled resources (harmless if missing)."""
    path = resource_path("assets", "da_goose.ico")
    if path.exists():
        return QIcon(str(path))
    return QIcon()


def _header_card(title: str, subtitle: str, *, show_version: bool = False) -> QFrame:
    """Shared polished dialog header: app icon, title/subtitle, optional version pill."""
    card = QFrame()
    card.setObjectName("headerCard")
    row = QHBoxLayout(card)
    row.setContentsMargins(14, 12, 14, 12)
    row.setSpacing(12)

    icon_label = QLabel()
    icon = dialog_icon()
    pixmap = icon.pixmap(QSize(44, 44))
    if not pixmap.isNull():
        icon_label.setPixmap(pixmap)
        icon_label.setFixedSize(48, 48)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(icon_label)

    text_col = QVBoxLayout()
    text_col.setSpacing(2)
    title_label = QLabel(title)
    title_label.setObjectName("headerTitle")
    title_label.setWordWrap(True)
    text_col.addWidget(title_label)
    sub_label = QLabel(subtitle)
    sub_label.setObjectName("headerSub")
    sub_label.setWordWrap(True)
    text_col.addWidget(sub_label)
    row.addLayout(text_col, 1)

    if show_version:
        pill = QLabel(f"v{__version__}")
        pill.setObjectName("versionPill")
        pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pill.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        row.addWidget(pill, 0, Qt.AlignmentFlag.AlignTop)
    return card


class OnboardingDialog(QDialog):
    """Shows first-run tips and feature highlights. Modeless — the user can close it anytime."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} — Onboarding")
        self.setWindowIcon(dialog_icon())
        self.setModal(False)
        self.resize(560, 480)
        self.setMinimumSize(500, 420)
        self.setStyleSheet(DIALOG_STYLE)
        self.setWindowFlags(
            self.windowFlags()
            & ~Qt.WindowType.WindowContextHelpButtonHint
            | Qt.WindowType.WindowStaysOnTopHint
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        root.addWidget(
            _header_card(
                f"Welcome to {APP_NAME}",
                "A quick look at what I can do and how to get the most out of me.",
                show_version=True,
            )
        )

        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setHtml(INTRO_HTML)
        browser.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        root.addWidget(browser, 1)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        skip = QPushButton("Skip")
        skip.setToolTip("Close onboarding and show this again from the tray menu")
        skip.clicked.connect(self.reject)
        footer.addWidget(skip)
        enable = QPushButton("Got it — stop showing")
        enable.setDefault(True)
        enable.clicked.connect(self.accept)
        footer.addWidget(enable)
        footer.addStretch()
        root.addLayout(footer)

        self.setTabOrder(browser, skip)
        self.setTabOrder(skip, enable)
        enable.setFocus()


class PrivacyConsentDialog(QDialog):
    """Dialog that records AI consent (similar to the first-run consent but standalone)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.granted = False
        self.setWindowTitle(f"{APP_NAME} — AI Consent")
        self.setWindowIcon(dialog_icon())
        self.setModal(True)
        self.resize(620, 520)
        self.setMinimumSize(520, 460)
        self.setStyleSheet(DIALOG_STYLE)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        root.addWidget(
            _header_card(
                "Before Da Goose peeks at your screen",
                "Da Goose Companion lives on your desktop and is designed to be transparent about privacy:",
                show_version=True,
            )
        )

        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setHtml(CONSENT_HTML)
        browser.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        root.addWidget(browser, 1)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        privacy_btn = QPushButton("Read PRIVACY.md")
        privacy_btn.setToolTip("Open the privacy guide in your browser")
        privacy_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(
                QUrl(f"{REPO_URL}/blob/main/PRIVACY.md")
            )
        )
        footer.addWidget(privacy_btn)
        footer.addStretch()

        decline = QPushButton("Continue without AI")
        decline.setToolTip("Keep the goose, guard, skins and sounds; AI peeking stays off until you opt in")
        decline.clicked.connect(self._decline)
        footer.addWidget(decline)

        enable = QPushButton("I understand — enable AI features")
        enable.setObjectName("primaryBtn")
        enable.setToolTip("Record consent for AI Screen Peeker (you can change this later)")
        enable.setDefault(True)
        enable.clicked.connect(self._accept)
        footer.addWidget(enable)

        root.addLayout(footer)

        self.setTabOrder(browser, privacy_btn)
        self.setTabOrder(privacy_btn, decline)
        self.setTabOrder(decline, enable)
        enable.setFocus()

    def _accept(self):
        self.granted = True
        from .config_manager import ConfigManager

        cfg = ConfigManager()
        cfg.set("ai_consent_version", cfg.get("ai_consent_version", 0) + 1)
        cfg.set("ai_consent_granted", True)
        cfg.save()
        self.accept()

    def _decline(self):
        self.granted = False
        self.reject()
