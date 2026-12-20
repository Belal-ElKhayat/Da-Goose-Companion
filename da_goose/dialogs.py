"""About and first-run privacy/consent dialogs for Da Goose Companion."""

from __future__ import annotations

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QFont
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from . import APP_NAME, RELEASES_URL, REPO_URL, __version__
from .constants import AI_CONSENT_VERSION

DIALOG_STYLE = """
QDialog { background:#1A1C23; color:#E2E8F0; font-family:'Segoe UI',system-ui,sans-serif; font-size:13px; }
QLabel { color:#CBD5E0; }
QTextBrowser { background:#16181F; border:1px solid #374151; border-radius:8px; color:#E2E8F0; padding:8px; }
QPushButton { background:#2D3748; border:1px solid #4A5568; border-radius:6px; color:#F7FAFC; padding:8px 16px; font-weight:600; }
QPushButton:hover { background:#3C4758; border-color:#718096; }
QPushButton#primaryBtn { background:#FFD23F; color:#1A202C; border:none; }
QPushButton#primaryBtn:hover { background:#FFE066; }
"""

CONSENT_HTML = """
<h3 style="color:#FFD23F; margin-top:0;">Before Da Goose peeks at your screen</h3>
<p>Da Goose Companion lives on your desktop and is designed to be transparent about privacy:</p>
<ul>
  <li><b>Local by default.</b> No analytics or telemetry is sent by this app. Settings live in
      <code>%APPDATA%\\DaGooseCompanion\\config.json</code>; rotating logs stay on your PC.</li>
  <li><b>Anti-Doomscroll Guard</b> reads the active window title and process name locally to spot
      distraction sites. Those titles are not stored or uploaded.</li>
  <li><b>AI Screen Peeker is optional.</b> It only runs when you ask for a peek (or enable Auto Peek).
      It captures a downscaled JPEG of your screen (or just the active window if you choose that mode)
      and sends it to Google's Gemini API using <b>your own API key</b>.</li>
  <li><b>Your API key</b> is encrypted at rest with Windows DPAPI and sent only to Google in the
      <code>x-goog-api-key</code> request header.</li>
  <li><b>Google's data handling:</b> Under the Gemini API Additional Terms (effective March 23, 2026),
      <b>unpaid/free-tier</b> API quota may be used to improve Google products and services, and human
      reviewers may read, annotate or process inputs and outputs. <b>Paid</b> quota is not used to improve
      Google products, but prompts and responses are logged briefly for abuse prevention. See
      <a href="https://ai.google.dev/gemini-api/terms">Google's Gemini API Additional Terms</a> and the
      project PRIVACY.md. Avoid capturing sensitive information, or add apps/titles to the exclusion list
      in Settings.</li>
</ul>
<p>You can change your mind later in <b>Preferences &rarr; AI Screen Peeker</b>.</p>
"""


class FirstRunConsentDialog(QDialog):
    """Explains screen capture + Gemini data flow and records consent."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.granted = False
        self.setWindowTitle(f"{APP_NAME} — Privacy & AI Consent")
        self.setModal(True)
        self.resize(600, 560)
        self.setMinimumSize(520, 460)
        self.setStyleSheet(DIALOG_STYLE)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setHtml(CONSENT_HTML)
        root.addWidget(browser, 1)

        privacy_btn = QPushButton("Read PRIVACY.md")
        privacy_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(f"{REPO_URL}/blob/main/PRIVACY.md")))
        root.addWidget(privacy_btn, alignment=Qt.AlignmentFlag.AlignLeft)

        buttons = QHBoxLayout()
        buttons.addStretch()
        decline = QPushButton("Continue without AI")
        decline.clicked.connect(self._decline)
        buttons.addWidget(decline)
        enable = QPushButton("I understand — enable AI features")
        enable.setObjectName("primaryBtn")
        enable.clicked.connect(self._accept)
        buttons.addWidget(enable)
        root.addLayout(buttons)

    def _accept(self):
        self.granted = True
        self.accept()

    def _decline(self):
        self.granted = False
        self.reject()


def consent_version_current() -> int:
    return AI_CONSENT_VERSION


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_NAME}")
        self.setFixedSize(460, 320)
        self.setStyleSheet(DIALOG_STYLE)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(10)

        title = QLabel(f"🪿 {APP_NAME} v{__version__}")
        title.setFont(QFont("Segoe UI", 15, QFont.Weight.Bold))
        title.setStyleSheet("color:#FFD23F;")
        root.addWidget(title)

        blurb = QLabel(
            "A mischievous AI-powered desktop goose that lives on your Windows taskbar.\n"
            "Procedurally drawn and voiced in memory — no sprite sheets, no bundled audio."
        )
        blurb.setWordWrap(True)
        root.addWidget(blurb)

        info = QLabel(
            f"Version: {__version__}\n"
            "Privacy: see PRIVACY.md (no telemetry; optional Gemini screen peeks use your own API key).\n"
            "License: see the repository for current license terms."
        )
        info.setWordWrap(True)
        info.setStyleSheet("color:#A0AEC0;")
        root.addWidget(info)

        links = QHBoxLayout()
        github = QPushButton("GitHub Repository")
        github.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(REPO_URL)))
        links.addWidget(github)
        releases = QPushButton("Latest Release")
        releases.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(RELEASES_URL)))
        links.addWidget(releases)
        links.addStretch()
        root.addLayout(links)

        root.addStretch()
        close_row = QHBoxLayout()
        close_row.addStretch()
        close_btn = QPushButton("Close")
        close_btn.setObjectName("primaryBtn")
        close_btn.clicked.connect(self.accept)
        close_row.addWidget(close_btn)
        root.addLayout(close_row)
