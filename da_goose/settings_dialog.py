"""Settings Dialog for Da Goose Companion."""

from __future__ import annotations

import logging

from PyQt6.QtCore import QSize, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .ai_worker import GeminiKeyTestWorker
from .config_manager import ConfigManager
from .constants import AI_CONSENT_VERSION, DEFAULT_GEMINI_MODEL, GEMINI_MODELS
from .dialogs import FirstRunConsentDialog, dialog_icon
from .goose_painter import SKINS
from .sound_effects import SoundFX
from .win_utils import is_autostart_enabled, set_autostart
from .window_monitor import format_thresholds_text, parse_comma_list, parse_thresholds_text

log = logging.getLogger("da_goose.settings")

# Keep standalone key-test threads alive after a dialog closes so Qt never
# destroys a running QThread.
_ACTIVE_KEY_TESTS: set[GeminiKeyTestWorker] = set()

STYLE = """
QDialog { background:#1A1C23; color:#E2E8F0; font-family:'Segoe UI',system-ui,sans-serif; font-size:13px; }
QTabWidget::pane { border:1px solid #2D3748; border-radius:8px; background:#21252F; top:-1px; }
QTabBar::tab { background:#1A1C23; color:#A0AEC0; padding:8px 16px; border:1px solid #2D3748;
               border-bottom:none; border-top-left-radius:6px; border-top-right-radius:6px; margin-right:4px; }
QTabBar::tab:selected { background:#21252F; color:#FFD23F; font-weight:bold; border-bottom:2px solid #FFD23F; }
QGroupBox { border:1px solid #323B4E; border-radius:8px; margin-top:14px; padding:14px; font-weight:600; color:#E2E8F0; }
QGroupBox::title { subcontrol-origin:margin; left:12px; padding:0 6px; color:#FFD23F; }
QLabel { color:#CBD5E0; }
QLineEdit, QSpinBox, QComboBox, QTextEdit {
    background:#16181F; border:1px solid #374151; border-radius:6px;
    padding:6px 10px; color:#F9FAFB; selection-background-color:#FFD23F; selection-color:#111827; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QTextEdit:focus { border:1px solid #FFD23F; }
QComboBox QAbstractItemView { background:#16181F; color:#F9FAFB; selection-background-color:#374151; }
QPushButton { background:#2D3748; border:1px solid #4A5568; border-radius:6px;
              color:#F7FAFC; padding:7px 16px; font-weight:600; }
QPushButton:hover { background:#3C4758; border-color:#718096; }
QPushButton:focus { border:1px solid #FFD23F; }
QPushButton:disabled { color:#718096; background:#20242E; }
QPushButton#primaryBtn { background:#FFD23F; color:#1A202C; border:none; }
QPushButton#primaryBtn:hover { background:#FFE066; }
QPushButton#primaryBtn:focus { border:1px solid #FFFFFF; }
QPushButton#eyeBtn { padding:0px; }
QFrame#settingsHeader { background:#20242E; border:1px solid #2F3542; border-radius:10px; }
QLabel#settingsTitle { color:#F8FAFC; font-size:16px; font-weight:700; }
QLabel#settingsSub { color:#94A3B8; font-size:11px; }
QLabel#versionPill { background:#2A2E3A; color:#FFD23F; border:1px solid #3F4658;
                     border-radius:9px; padding:3px 9px; font-size:11px; font-weight:700; }
QCheckBox { color:#E2E8F0; spacing:8px; }
QCheckBox::indicator { width:18px; height:18px; border-radius:4px; border:1px solid #4A5568; background:#16181F; }
QCheckBox::indicator:checked { background:#FFD23F; border-color:#FFD23F; }
QScrollArea { background:transparent; border:none; }
QScrollArea > QWidget > QWidget { background:transparent; }
QSlider::groove:horizontal { height:6px; background:#2D3748; border-radius:3px; }
QSlider::sub-page:horizontal { background:#FFD23F; border-radius:3px; }
QSlider::handle:horizontal { background:#FFD23F; width:16px; margin:-5px 0; border-radius:8px; }
"""


def _scroll_tab(content: QWidget) -> QScrollArea:
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QScrollArea.Shape.NoFrame)
    scroll.setWidget(content)
    return scroll


class SettingsDialog(QDialog):
    settings_applied = pyqtSignal()  # type: ignore[call-arg]

    def __init__(self, config_manager: ConfigManager, parent=None):
        super().__init__(parent)
        self.cfg = config_manager
        self._test_worker: GeminiKeyTestWorker | None = None
        self._consent_granted = self._consent_is_current()
        self.setWindowTitle("Da Goose Companion — Settings")
        self.setWindowIcon(dialog_icon())
        self.resize(660, 720)
        self.setMinimumSize(570, 560)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.setStyleSheet(STYLE)
        self._build_ui()
        self._load()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 14)
        root.setSpacing(12)

        header = QFrame()
        header.setObjectName("settingsHeader")
        header_row = QHBoxLayout(header)
        header_row.setContentsMargins(12, 10, 12, 10)
        header_row.setSpacing(12)
        icon_label = QLabel()
        pixmap = dialog_icon().pixmap(QSize(40, 40))
        if not pixmap.isNull():
            icon_label.setPixmap(pixmap)
            icon_label.setFixedSize(44, 44)
            icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            header_row.addWidget(icon_label)
        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        title = QLabel("Da Goose Companion Preferences")
        title.setObjectName("settingsTitle")
        title_col.addWidget(title)
        subtitle = QLabel(f"Shape the goose, guard, sounds and focus tools · v{__version__}")
        subtitle.setObjectName("settingsSub")
        title_col.addWidget(subtitle)
        header_row.addLayout(title_col, 1)
        version_pill = QLabel(f"v{__version__}")
        version_pill.setObjectName("versionPill")
        header_row.addWidget(version_pill, 0, Qt.AlignmentFlag.AlignTop)
        root.addWidget(header)

        tabs = QTabWidget()

        # ---- AI TAB ----
        ai_w = QWidget()
        ai_l = QVBoxLayout(ai_w)
        ai_l.setContentsMargins(14, 14, 14, 14)
        ai_l.setSpacing(10)

        ai_box = QGroupBox("Google Gemini API")
        ai_form = QFormLayout(ai_box)
        ai_form.setSpacing(10)

        key_row = QHBoxLayout()
        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key.setPlaceholderText("Paste your Gemini API key (aistudio.google.com)…")
        key_row.addWidget(self.api_key, 1)
        self.eye_btn = QPushButton("👁️")
        self.eye_btn.setObjectName("eyeBtn")
        self.eye_btn.setFixedWidth(38)
        self.eye_btn.setToolTip("Show or hide the API key")
        self.eye_btn.clicked.connect(self._toggle_key)
        key_row.addWidget(self.eye_btn)
        self.test_btn = QPushButton("Test Key")
        self.test_btn.setToolTip("Test the entered API key and model with a tiny request")
        self.test_btn.clicked.connect(self._test_key)
        key_row.addWidget(self.test_btn)
        ai_form.addRow("API Key:", key_row)

        self.test_status = QLabel("")
        self.test_status.setWordWrap(True)
        self.test_status.setStyleSheet("color:#718096; font-size:11px;")
        ai_form.addRow("", self.test_status)

        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        for label, model_id in GEMINI_MODELS:
            self.model_combo.addItem(f"{model_id}", model_id)
            self.model_combo.setItemData(self.model_combo.count() - 1, label, Qt.ItemDataRole.ToolTipRole)
        model_line_edit = self.model_combo.lineEdit()
        if model_line_edit is not None:
            model_line_edit.setPlaceholderText(DEFAULT_GEMINI_MODEL)
        ai_form.addRow("AI Model:", self.model_combo)

        self.personality_combo = QComboBox()
        self.personality_combo.addItem("Witty & Cheeky (Default)", "witty")
        self.personality_combo.addItem("Unapologetically Sarcastic", "sarcastic")
        self.personality_combo.addItem("Cute & Wholesome", "wholesome")
        self.personality_combo.addItem("Pedantic Nerd", "nerd")
        ai_form.addRow("Personality:", self.personality_combo)

        self.peek_combo = QComboBox()
        self.peek_combo.addItem("Disabled (Manual Only)", 0)
        self.peek_combo.addItem("Every 5 min", 5)
        self.peek_combo.addItem("Every 10 min", 10)
        self.peek_combo.addItem("Every 20 min", 20)
        self.peek_combo.addItem("Every 30 min", 30)
        ai_form.addRow("Auto Peek:", self.peek_combo)

        self.capture_combo = QComboBox()
        self.capture_combo.addItem("Entire monitor under cursor", "full_screen")
        self.capture_combo.addItem("Active window only (more private)", "active_window")
        ai_form.addRow("Capture Mode:", self.capture_combo)

        self.excluded_text = QTextEdit()
        self.excluded_text.setMaximumHeight(64)
        self.excluded_text.setPlaceholderText("e.g. 1Password, KeePass, banking, private")
        ai_form.addRow("Never capture:", self.excluded_text)
        ai_l.addWidget(ai_box)

        consent_box = QGroupBox("Privacy & Consent")
        consent_l = QVBoxLayout(consent_box)
        self.consent_status = QLabel("")
        self.consent_status.setWordWrap(True)
        consent_l.addWidget(self.consent_status)
        consent_row = QHBoxLayout()
        self.consent_btn = QPushButton("Review privacy & AI consent…")
        self.consent_btn.clicked.connect(self._open_consent)
        consent_row.addWidget(self.consent_btn)
        consent_row.addStretch()
        consent_l.addLayout(consent_row)

        privacy_note = QLabel(
            "Screenshots are sent to Google's Gemini API only when you peek or enable Auto Peek. "
            "<b>Free-tier Gemini quota may be used to improve Google products and may be reviewed by humans</b>; "
            "paid quota is not used for training. "
            "<a href='https://ai.google.dev/gemini-api/terms' style='color:#FFD23F;'>Gemini API terms</a> · "
            "<a href='https://github.com/Belal-ElKhayat/Da-Goose-Companion/blob/main/PRIVACY.md' style='color:#FFD23F;'>Privacy guide</a>. "
            "Your API key is stored with Windows DPAPI encryption."
        )
        privacy_note.setWordWrap(True)
        privacy_note.setOpenExternalLinks(True)
        privacy_note.setStyleSheet("color:#718096; font-size:11px;")
        consent_l.addWidget(privacy_note)
        ai_l.addWidget(consent_box)
        ai_l.addStretch()
        tabs.addTab(_scroll_tab(ai_w), "🤖 AI Screen Peeker")

        # ---- DOOMSCROLL TAB ----
        ds_w = QWidget()
        ds_l = QVBoxLayout(ds_w)
        ds_l.setContentsMargins(14, 14, 14, 14)
        ds_l.setSpacing(10)

        ds_box = QGroupBox("Distraction Guard")
        ds_form = QFormLayout(ds_box)
        ds_form.setSpacing(10)
        self.doom_cb = QCheckBox("Enable Anti-Doomscroll Monitor")
        ds_form.addRow(self.doom_cb)
        self.doom_spin = QSpinBox()
        self.doom_spin.setRange(1, 120)
        self.doom_spin.setSuffix(" minutes")
        ds_form.addRow("Scold After:", self.doom_spin)

        self.boss_cb = QCheckBox("Goose rampage: leave the chair and close the distraction window (opt-in)")
        self.boss_cb.toggled.connect(self._sync_boss_controls)
        ds_form.addRow(self.boss_cb)
        self.boss_delay_spin = QSpinBox()
        self.boss_delay_spin.setRange(30, 300)
        self.boss_delay_spin.setSingleStep(10)
        self.boss_delay_spin.setSuffix(" seconds")
        ds_form.addRow("Rampage After:", self.boss_delay_spin)
        self.allow_close_cb = QCheckBox("Allow the goose to actually close the distraction window")
        self.allow_close_cb.setToolTip(
            "OFF (default): the goose only runs over, pecks and pesters the distracting window.\n"
            "ON: after ~1.2s of pecking the goose may send a close request to THAT window only."
        )
        self.allow_close_cb.toggled.connect(self._sync_boss_controls)
        ds_form.addRow(self.allow_close_cb)
        self.allow_close_warn = QLabel("")
        self.allow_close_warn.setWordWrap(True)
        ds_form.addRow("", self.allow_close_warn)
        self.snooze_lbl = QLabel("")
        ds_form.addRow("Snooze:", self.snooze_lbl)
        self.clear_snooze_btn = QPushButton("Clear Snooze")
        self.clear_snooze_btn.clicked.connect(self._clear_snooze)
        ds_form.addRow("", self.clear_snooze_btn)
        ds_l.addWidget(ds_box)

        kw_box = QGroupBox("Monitored Window Keywords")
        kw_l = QVBoxLayout(kw_box)
        self.kw_text = QTextEdit()
        self.kw_text.setPlaceholderText("youtube, reddit, twitter, tiktok…")
        self.kw_text.setMaximumHeight(78)
        kw_l.addWidget(self.kw_text)
        kw_l.addWidget(QLabel("Comma-separated. Matched only in browsers or the matching app process."))
        ds_l.addWidget(kw_box)

        kw_rules_box = QGroupBox("Per-Keyword Thresholds")
        kw_rules_l = QVBoxLayout(kw_rules_box)
        self.thresholds_edit = QLineEdit()
        self.thresholds_edit.setPlaceholderText("youtube=5, tiktok=3  (minutes; blank = default)")
        kw_rules_l.addWidget(self.thresholds_edit)
        kw_rules_l.addWidget(QLabel("Override the default timeout for specific keywords."))
        ds_l.addWidget(kw_rules_box)

        allow_box = QGroupBox("Allowlist (never scold)")
        allow_l = QVBoxLayout(allow_box)
        self.allow_text = QTextEdit()
        self.allow_text.setMaximumHeight(64)
        self.allow_text.setPlaceholderText("e.g. study, lecture, tutorial, docs")
        allow_l.addWidget(self.allow_text)
        allow_l.addWidget(QLabel("If a window title contains any allowlisted text, the guard ignores it."))
        ds_l.addWidget(allow_box)

        self.fullscreen_cb = QCheckBox("Pause goose animations & alerts while a fullscreen app is active")
        ds_l.addWidget(self.fullscreen_cb)
        ds_l.addStretch()
        tabs.addTab(_scroll_tab(ds_w), "🛡️ Doomscroll Guard")

        # ---- APPEARANCE TAB ----
        ap_w = QWidget()
        ap_l = QVBoxLayout(ap_w)
        ap_l.setContentsMargins(14, 14, 14, 14)
        ap_l.setSpacing(10)

        look_box = QGroupBox("Goose Visuals")
        look_form = QFormLayout(look_box)
        look_form.setSpacing(10)

        self.skin_combo = QComboBox()
        for key, val in SKINS.items():
            self.skin_combo.addItem(val["name"], key)
        look_form.addRow("Goose Skin:", self.skin_combo)

        self.chair_cb = QCheckBox("Show Rotating Swivel Chair")
        look_form.addRow(self.chair_cb)

        self.bubble_theme_combo = QComboBox()
        self.bubble_theme_combo.addItem("Dark bubble (default)", "dark")
        self.bubble_theme_combo.addItem("Light bubble", "light")
        self.bubble_theme_combo.addItem("High contrast (accessibility)", "high_contrast")
        self.bubble_theme_combo.setToolTip(
            "Speech bubble palette. High contrast uses a black background, yellow border and white text."
        )
        look_form.addRow("Speech bubble:", self.bubble_theme_combo)

        self.seasonal_cb = QCheckBox("Subtle seasonal touches (festive hats in December & on the goose's birthday)")
        self.seasonal_cb.setToolTip(
            "Small Santa/party hat on the seated goose during December, New Year's and the app's birthday (Dec 20)."
        )
        look_form.addRow(self.seasonal_cb)

        sl_row = QHBoxLayout()
        self.scale_sl = QSlider(Qt.Orientation.Horizontal)
        self.scale_sl.setRange(8, 14)
        self.scale_sl.setValue(10)
        self.scale_lbl = QLabel("100%")
        self.scale_lbl.setMinimumWidth(42)
        self.scale_sl.valueChanged.connect(lambda v: self.scale_lbl.setText(f"{v * 10}%"))
        sl_row.addWidget(self.scale_sl)
        sl_row.addWidget(self.scale_lbl)
        look_form.addRow("Size:", sl_row)
        ap_l.addWidget(look_box)

        roam_box = QGroupBox("Roaming & Movement")
        roam_form = QFormLayout(roam_box)
        roam_form.setSpacing(10)
        self.roam_mode_combo = QComboBox()
        self.roam_mode_combo.addItem("Stay on the chair (off)", "off")
        self.roam_mode_combo.addItem("Near the chair (short strolls)", "near")
        self.roam_mode_combo.addItem("Whole screen (taskbar patrol)", "whole")
        self.roam_mode_combo.setToolTip(
            "How far the goose may wander off its chair along the taskbar/floor line.\n"
            "Roaming pauses while a fullscreen app is active or Windows is locked."
        )
        roam_form.addRow("Roaming:", self.roam_mode_combo)
        roam_row = QHBoxLayout()
        self.roam_activity_sl = QSlider(Qt.Orientation.Horizontal)
        self.roam_activity_sl.setRange(0, 100)
        self.roam_activity_sl.setToolTip("Higher = more frequent strolls and a faster waddle.")
        self.roam_activity_lbl = QLabel("65%")
        self.roam_activity_lbl.setMinimumWidth(42)
        self.roam_activity_sl.valueChanged.connect(
            lambda v: self.roam_activity_lbl.setText(f"{int(v)}%")
        )
        roam_row.addWidget(self.roam_activity_sl)
        roam_row.addWidget(self.roam_activity_lbl)
        roam_form.addRow("Activity:", roam_row)
        ap_l.addWidget(roam_box)

        sound_box = QGroupBox("Sound")
        sound_form = QFormLayout(sound_box)
        sound_form.setSpacing(10)
        self.sound_cb = QCheckBox("Enable Sound Effects")
        self.sound_cb.toggled.connect(self._sync_sound_controls)
        sound_form.addRow(self.sound_cb)
        vol_row = QHBoxLayout()
        self.volume_sl = QSlider(Qt.Orientation.Horizontal)
        self.volume_sl.setRange(0, 100)
        self.volume_lbl = QLabel("70%")
        self.volume_lbl.setMinimumWidth(42)
        self.volume_sl.valueChanged.connect(lambda v: self.volume_lbl.setText(f"{v}%"))
        vol_row.addWidget(self.volume_sl)
        vol_row.addWidget(self.volume_lbl)
        self.test_sound_btn = QPushButton("Test Honk")
        self.test_sound_btn.setToolTip("Play a greeting honk with the current volume and sound pack")
        self.test_sound_btn.clicked.connect(self._test_sound)
        vol_row.addWidget(self.test_sound_btn)
        sound_form.addRow("Volume:", vol_row)

        pack_row = QHBoxLayout()
        self.pack_combo = QComboBox()
        self.pack_combo.addItem("Bundled default pack", "default")
        self.pack_combo.addItem("My override folder (APPDATA)", "user")
        self.pack_combo.setToolTip(
            "User pack reads WAV files from %APPDATA%\\DaGooseCompanion\\sounds\\ and\n"
            "falls back to bundled sounds for groups you have not supplied."
        )
        pack_row.addWidget(self.pack_combo, 1)
        self.open_sounds_btn = QPushButton("Open Folder")
        self.open_sounds_btn.setToolTip("Open the user sound override folder")
        self.open_sounds_btn.clicked.connect(self._open_sounds_folder)
        pack_row.addWidget(self.open_sounds_btn)
        sound_form.addRow("Sound pack:", pack_row)
        ap_l.addWidget(sound_box)

        window_box = QGroupBox("Window & Startup")
        window_form = QFormLayout(window_box)
        window_form.setSpacing(10)
        self.top_cb = QCheckBox("Always on Top")
        window_form.addRow(self.top_cb)
        self.autostart_cb = QCheckBox("Start Da Goose with Windows")
        window_form.addRow(self.autostart_cb)
        self.notify_cb = QCheckBox("Show Windows tray notifications (AI replies & alerts)")
        window_form.addRow(self.notify_cb)
        ap_l.addWidget(window_box)
        ap_l.addStretch()
        tabs.addTab(_scroll_tab(ap_w), "🎨 Appearance")

        root.addWidget(tabs, 1)

        # Bottom actions
        btns = QHBoxLayout()
        reset_btn = QPushButton("Reset to Defaults")
        reset_btn.setToolTip(
            "Restore default preferences. Your API key, AI consent choice and saved\n"
            "taskbar position are kept."
        )
        reset_btn.clicked.connect(self._reset_defaults)
        btns.addWidget(reset_btn)
        logs_btn = QPushButton("Open Log Folder")
        logs_btn.setToolTip("Open the rotating local log directory")
        logs_btn.clicked.connect(self._open_logs)
        btns.addWidget(logs_btn)
        btns.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setToolTip("Discard changes (Esc)")
        cancel.clicked.connect(self.reject)
        btns.addWidget(cancel)
        save = QPushButton("Save & Apply")
        save.setObjectName("primaryBtn")
        save.setToolTip("Save preferences and apply them immediately")
        save.setDefault(True)
        save.clicked.connect(self._save)
        btns.addWidget(save)
        root.addLayout(btns)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _consent_is_current(self) -> bool:
        try:
            version = int(self.cfg.get("ai_consent_version", 0) or 0)
        except (TypeError, ValueError):
            version = 0
        return version >= AI_CONSENT_VERSION and bool(self.cfg.get("ai_consent_granted", False))

    def _toggle_key(self):
        if self.api_key.echoMode() == QLineEdit.EchoMode.Password:
            self.api_key.setEchoMode(QLineEdit.EchoMode.Normal)
            self.eye_btn.setText("🔒")
        else:
            self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
            self.eye_btn.setText("👁️")

    def _sync_boss_controls(self):
        boss_on = self.boss_cb.isChecked()
        self.boss_delay_spin.setEnabled(boss_on)
        self.allow_close_cb.setEnabled(boss_on)
        allow = boss_on and self.allow_close_cb.isChecked()
        if allow:
            self.allow_close_warn.setText(
                "⚠️ The goose may send a close request to the distracting window after "
                "pecking it. Unsaved work in that window could be lost."
            )
            self.allow_close_warn.setStyleSheet("color:#F6AD55; font-size:11px;")
        else:
            self.allow_close_warn.setText(
                "Safe mode: the goose only pesters the distracting window and never closes it."
            )
            self.allow_close_warn.setStyleSheet("color:#718096; font-size:11px;")

    def _sync_sound_controls(self):
        enabled = self.sound_cb.isChecked()
        self.volume_sl.setEnabled(enabled)
        self.test_sound_btn.setEnabled(enabled)
        self.pack_combo.setEnabled(enabled)
        self.open_sounds_btn.setEnabled(enabled)

    def _open_consent(self):
        dlg = FirstRunConsentDialog(self)
        if dlg.exec():
            self._consent_granted = True
            self.cfg.set("ai_consent_version", AI_CONSENT_VERSION, auto_save=False)
            self.cfg.set("ai_consent_granted", True, auto_save=False)
            self.cfg.set("ai_auto_peek_interval", self.peek_combo.currentData(), auto_save=False)
        else:
            self._consent_granted = False
            self.cfg.set("ai_consent_version", AI_CONSENT_VERSION, auto_save=False)
            self.cfg.set("ai_consent_granted", False, auto_save=False)
        self._update_consent_label()

    def _update_consent_label(self):
        if self._consent_granted:
            self.consent_status.setText("Status: ✅ AI Screen Peeker consent granted.")
            self.consent_status.setStyleSheet("color:#68D391;")
        else:
            self.consent_status.setText("Status: ⛔ AI peeking is disabled until you review and grant consent.")
            self.consent_status.setStyleSheet("color:#F6AD55;")

    def _reset_defaults(self):
        reply = QMessageBox.question(
            self,
            "Reset preferences?",
            "Restore all preferences to their defaults?\n\n"
            "Your encrypted API key, AI consent choice and saved taskbar position are kept.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self.cfg.reset_to_defaults()
        SoundFX.configure(
            bool(self.cfg.get("sound_enabled", True)),
            float(self.cfg.get("sound_volume", 0.7)),
            self.cfg.get("sound_pack", "default"),
        )
        self._consent_granted = self._consent_is_current()
        self._load()
        self.settings_applied.emit()

    def _open_logs(self):
        from .logging_setup import open_log_folder

        open_log_folder()

    def _clear_snooze(self):
        self.cfg.clear_doomscroll_snooze()
        parent = self.parent()
        if parent is not None and hasattr(parent, "monitor"):
            try:
                parent.monitor.cancel_snooze()
            except Exception:
                log.debug("Could not clear monitor snooze", exc_info=True)
        self.snooze_lbl.setText("Not snoozed")

    def _open_sounds_folder(self):
        from .sound_bank import ensure_user_sounds_dir

        path = ensure_user_sounds_dir()
        try:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        except Exception:
            log.debug("Could not open user sounds folder", exc_info=True)

    def _test_sound(self):
        pack = self.pack_combo.currentData() or "default"
        SoundFX.configure(self.sound_cb.isChecked(), self.volume_sl.value() / 100.0, pack)
        SoundFX.play_greet()

    def _test_key(self):
        key = self.api_key.text().strip()
        model = self.model_combo.currentText().strip() or DEFAULT_GEMINI_MODEL
        if not key:
            self.test_status.setText("Enter a Gemini API key first.")
            self.test_status.setStyleSheet("color:#F6AD55; font-size:11px;")
            return
        if self._test_worker is not None and self._test_worker.isRunning():
            return
        self.test_btn.setEnabled(False)
        self.test_status.setText(f"Testing key with {model}…")
        self.test_status.setStyleSheet("color:#A0AEC0; font-size:11px;")
        worker = GeminiKeyTestWorker(key, model, parent=None)
        self._test_worker = worker
        _ACTIVE_KEY_TESTS.add(worker)
        worker.result.connect(self._on_test_result)
        worker.finished.connect(lambda w=worker: _ACTIVE_KEY_TESTS.discard(w))
        worker.start()

    def _on_test_result(self, ok: bool, message: str):
        self.test_btn.setEnabled(True)
        self.test_status.setText(("✅ " if ok else "❌ ") + message)
        self.test_status.setStyleSheet(
            "color:#68D391; font-size:11px;" if ok else "color:#FC8181; font-size:11px;"
        )

    # ------------------------------------------------------------------
    # Load / save
    # ------------------------------------------------------------------
    def _load(self):
        c = self.cfg
        self.api_key.setText(c.get_api_key())
        model = c.get("gemini_model", DEFAULT_GEMINI_MODEL)
        idx = self.model_combo.findData(model)
        if idx >= 0:
            self.model_combo.setCurrentIndex(idx)
        else:
            self.model_combo.setEditText(model)

        p = c.get("ai_personality", "witty")
        self.personality_combo.setCurrentIndex(max(0, self.personality_combo.findData(p)))

        pk = c.get("ai_auto_peek_interval", 0)
        peek_idx = self.peek_combo.findData(pk)
        if peek_idx < 0 and pk:
            self.peek_combo.addItem(f"Every {pk} min", pk)
            peek_idx = self.peek_combo.findData(pk)
        self.peek_combo.setCurrentIndex(max(0, peek_idx))

        mode = c.get("ai_capture_mode", "full_screen")
        self.capture_combo.setCurrentIndex(max(0, self.capture_combo.findData(mode)))
        self.excluded_text.setPlainText(", ".join(c.get("ai_excluded_apps", [])))
        self._update_consent_label()

        self.doom_cb.setChecked(c.get("doomscroll_enabled", True))
        self.doom_spin.setValue(int(c.get("doomscroll_threshold_minutes", 10)))
        self.boss_cb.setChecked(bool(c.get("doomscroll_boss_chase_enabled", False)))
        self.boss_delay_spin.setValue(int(c.get("doomscroll_rampage_delay_seconds", 60)))
        self.allow_close_cb.setChecked(bool(c.get("allow_window_close", False)))
        self._sync_boss_controls()
        if c.is_doomscroll_snoozed():
            remaining = max(1, int((float(c.get("doomscroll_snooze_until", 0)) - __import__("time").time()) // 60) + 1)
            self.snooze_lbl.setText(f"Snoozed for ~{remaining} more min")
            self.clear_snooze_btn.setEnabled(True)
        else:
            self.snooze_lbl.setText("Not snoozed")
            self.clear_snooze_btn.setEnabled(False)
        self.kw_text.setPlainText(", ".join(c.get("doomscroll_keywords", [])))
        self.allow_text.setPlainText(", ".join(c.get("doomscroll_allowlist", [])))
        self.thresholds_edit.setText(format_thresholds_text(c.get("doomscroll_keyword_thresholds", {})))
        self.fullscreen_cb.setChecked(bool(c.get("pause_in_fullscreen", True)))

        skin = c.get("goose_skin", "classic")
        si = self.skin_combo.findData(skin)
        self.skin_combo.setCurrentIndex(si if si >= 0 else 0)
        self.chair_cb.setChecked(c.get("chair_enabled", True))
        bubble_theme = str(c.get("bubble_theme", "dark") or "dark").strip().lower()
        bti = self.bubble_theme_combo.findData(bubble_theme)
        self.bubble_theme_combo.setCurrentIndex(bti if bti >= 0 else 0)
        self.seasonal_cb.setChecked(bool(c.get("seasonal_enabled", True)))

        scale = max(8, min(14, round(float(c.get("goose_scale", 1.0)) * 10)))
        self.scale_sl.setValue(scale)
        self.scale_lbl.setText(f"{scale * 10}%")

        roam_mode = str(c.get("roaming_mode", "near") or "near").strip().lower()
        roam_idx = self.roam_mode_combo.findData(roam_mode)
        self.roam_mode_combo.setCurrentIndex(roam_idx if roam_idx >= 0 else 1)
        try:
            roam_activity = max(0, min(100, int(c.get("roaming_activity", 65))))
        except (TypeError, ValueError):
            roam_activity = 65
        self.roam_activity_sl.setValue(roam_activity)
        self.roam_activity_lbl.setText(f"{roam_activity}%")

        self.sound_cb.setChecked(c.get("sound_enabled", True))
        vol = max(0, min(100, round(float(c.get("sound_volume", 0.7)) * 100)))
        self.volume_sl.setValue(vol)
        self.volume_lbl.setText(f"{vol}%")
        pack = c.get("sound_pack", "default")
        pack_idx = self.pack_combo.findData(pack)
        self.pack_combo.setCurrentIndex(pack_idx if pack_idx >= 0 else 0)
        self._sync_sound_controls()

        self.top_cb.setChecked(c.get("always_on_top", True))
        self.autostart_cb.setChecked(is_autostart_enabled())
        self.notify_cb.setChecked(bool(c.get("tray_notifications", False)))

    def _save(self):
        keywords = parse_comma_list(self.kw_text.toPlainText())
        allowlist = parse_comma_list(self.allow_text.toPlainText())
        excluded = parse_comma_list(self.excluded_text.toPlainText())
        thresholds = parse_thresholds_text(self.thresholds_edit.text())
        model = self.model_combo.currentText().strip() or DEFAULT_GEMINI_MODEL
        auto_peek = int(self.peek_combo.currentData() or 0)

        if auto_peek > 0 and not self._consent_granted:
            reply = QMessageBox.question(
                self,
                "AI consent required",
                "Auto Peek sends screenshots to Google Gemini. Review and grant AI consent before enabling Auto Peek.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self._open_consent()
            if not self._consent_granted:
                auto_peek = 0
                self.peek_combo.setCurrentIndex(0)

        # API key is encrypted at rest; never saved as plaintext.
        self.cfg.set_api_key(self.api_key.text().strip(), auto_save=False)
        self.cfg.update({
            "gemini_model": model,
            "ai_personality": self.personality_combo.currentData(),
            "ai_auto_peek_interval": auto_peek,
            "ai_capture_mode": self.capture_combo.currentData(),
            "ai_excluded_apps": excluded,
            "ai_consent_version": AI_CONSENT_VERSION,
            "ai_consent_granted": self._consent_granted,
            "doomscroll_enabled": self.doom_cb.isChecked(),
            "doomscroll_threshold_minutes": self.doom_spin.value(),
            "doomscroll_boss_chase_enabled": self.boss_cb.isChecked(),
            "doomscroll_rampage_delay_seconds": self.boss_delay_spin.value(),
            "allow_window_close": bool(self.allow_close_cb.isChecked()),
            "doomscroll_keywords": keywords,
            "doomscroll_allowlist": allowlist,
            "doomscroll_keyword_thresholds": thresholds,
            "pause_in_fullscreen": self.fullscreen_cb.isChecked(),
            "roaming_mode": self.roam_mode_combo.currentData() or "near",
            "roaming_activity": int(self.roam_activity_sl.value()),
            "goose_skin": self.skin_combo.currentData(),
            "chair_enabled": self.chair_cb.isChecked(),
            "bubble_theme": self.bubble_theme_combo.currentData() or "dark",
            "seasonal_enabled": self.seasonal_cb.isChecked(),
            "goose_scale": round(self.scale_sl.value() / 10.0, 1),
            "sound_enabled": self.sound_cb.isChecked(),
            "sound_volume": round(self.volume_sl.value() / 100.0, 2),
            "sound_pack": self.pack_combo.currentData() or "default",
            "always_on_top": self.top_cb.isChecked(),
            "tray_notifications": self.notify_cb.isChecked(),
        }, auto_save=False)
        self.cfg.save()

        want_autostart = self.autostart_cb.isChecked()
        if want_autostart != is_autostart_enabled():
            if not set_autostart(want_autostart):
                log.warning("Could not update Start with Windows setting")
                QMessageBox.warning(
                    self,
                    "Start with Windows",
                    "Windows did not allow updating the startup entry. You can add Da Goose manually in Task Manager → Startup Apps.",
                )

        SoundFX.configure(
            self.cfg.get("sound_enabled", True),
            self.cfg.get("sound_volume", 0.7),
            self.cfg.get("sound_pack", "default"),
        )
        self.accept()
        self.settings_applied.emit()
