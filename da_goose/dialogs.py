"""About and first-run privacy/consent dialogs for Da Goose Companion."""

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

from . import APP_NAME, RELEASES_URL, REPO_URL, __version__
from .constants import AI_CONSENT_VERSION
from .resources import resource_path

DIALOG_STYLE = """
QDialog { background:#1A1C23; color:#E2E8F0; font-family:'Segoe UI',system-ui,sans-serif; font-size:13px; }
QLabel { color:#CBD5E0; }
QLabel#headerTitle { color:#F8FAFC; font-size:17px; font-weight:700; }
QLabel#headerSub { color:#94A3B8; font-size:12px; }
QLabel#versionPill { background:#2A2E3A; color:#FFD23F; border:1px solid #3F4658;
                     border-radius:9px; padding:3px 9px; font-size:11px; font-weight:700; }
QLabel#muted { color:#8B95A7; font-size:11px; }
QFrame#headerCard { background:#20242E; border:1px solid #2F3542; border-radius:10px; }
QTextBrowser { background:#16181F; border:1px solid #374151; border-radius:8px; color:#E2E8F0; padding:10px; }
QPushButton { background:#2D3748; border:1px solid #4A5568; border-radius:6px; color:#F7FAFC;
              padding:8px 16px; font-weight:600; min-height:18px; }
QPushButton:hover { background:#3C4758; border-color:#718096; }
QPushButton:pressed { background:#252D3B; }
QPushButton:focus { border:1px solid #FFD23F; }
QPushButton#primaryBtn { background:#FFD23F; color:#1A202C; border:none; }
QPushButton#primaryBtn:hover { background:#FFE066; }
QPushButton#primaryBtn:focus { border:1px solid #FFFFFF; }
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


class FirstRunConsentDialog(QDialog):
    """Explains screen capture + Gemini data flow and records consent."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.granted = False
        self.setWindowTitle(f"{APP_NAME} — Privacy & AI Consent")
        self.setWindowIcon(dialog_icon())
        self.setModal(True)
        self.resize(620, 590)
        self.setMinimumSize(520, 460)
        self.setStyleSheet(DIALOG_STYLE)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        root.addWidget(
            _header_card(
                f"Welcome to {APP_NAME}",
                "A quick, plain-language look at what stays local and what optional AI peeking sends.",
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
            lambda: QDesktopServices.openUrl(QUrl(f"{REPO_URL}/blob/main/PRIVACY.md"))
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

        # Explicit tab order for keyboard users: read -> privacy -> decline -> enable.
        self.setTabOrder(browser, privacy_btn)
        self.setTabOrder(privacy_btn, decline)
        self.setTabOrder(decline, enable)
        enable.setFocus()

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
        self.setWindowIcon(dialog_icon())
        self.setFixedSize(480, 390)
        self.setStyleSheet(DIALOG_STYLE)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 18)
        root.setSpacing(12)

        root.addWidget(
            _header_card(
                APP_NAME,
                "A mischievous desktop goose companion for your Windows taskbar.",
                show_version=True,
            )
        )

        blurb = QLabel(
            "Procedurally drawn in memory with PyQt6 vector paths — 11 skins, 22 idle animations, "
            "a roaming taskbar goose, and a bundled sound pack (plus a hand-tamed synth fallback)."
        )
        blurb.setWordWrap(True)
        root.addWidget(blurb)

        info = QLabel(
            f"Version {__version__} · Windows 10/11 · Python 3.10+\n"
            "Privacy: no telemetry. Optional AI peeks use your own Gemini API key — see PRIVACY.md.\n"
            "License: MIT — see LICENSE in the repository.\n"
            "Sound credits: thanks to Freesound contributors jahjahjahjah, ChunaawChika09 and "
            "wjoojoo (CC0) — see assets/sounds/LICENSES.md."
        )
        info.setObjectName("muted")
        info.setWordWrap(True)
        info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        root.addWidget(info)

        links = QHBoxLayout()
        links.setSpacing(8)
        github = QPushButton("GitHub Repository")
        github.setToolTip("Open the source repository")
        github.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(REPO_URL)))
        links.addWidget(github)
        releases = QPushButton("Latest Release")
        releases.setToolTip("Open the latest release notes and downloads")
        releases.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(RELEASES_URL)))
        links.addWidget(releases)
        links.addStretch()
        root.addLayout(links)

        root.addStretch()
        close_row = QHBoxLayout()
        close_row.addStretch()
        close_btn = QPushButton("Close")
        close_btn.setObjectName("primaryBtn")
        close_btn.setDefault(True)
        close_btn.clicked.connect(self.accept)
        close_row.addWidget(close_btn)
        root.addLayout(close_row)

        self.setTabOrder(github, releases)
        self.setTabOrder(releases, close_btn)
        close_btn.setFocus()
