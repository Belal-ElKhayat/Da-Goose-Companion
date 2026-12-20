"""Main Companion Window — Da Goose Companion.
Features:
- Windows System Tray Integration (Hidden Icons Area ^) with QSystemTrayIcon (with right-click fallback)
- Doomscroll Guard with opt-in Boss Chase rampage mini-game (Angry WHAACK every 20s, gets off chair, run to click-close)
- 5 Chaos Modes: Goose Heist, Maximum Goose Overdrive, Gosling Parade, Honk Bomb, Goose DJ
- 11 Customizable Skins and 22 Procedural Idle Animations
- Multi-monitor / taskbar-edge aware anchoring, fullscreen & lock/suspend pause, DPAPI-protected AI peeks
"""

import logging
import os
import random
import time

from PyQt6.QtCore import QPoint, QRectF, Qt, QTimer, QUrl
from PyQt6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QCursor,
    QDesktopServices,
    QGuiApplication,
    QIcon,
    QImage,
    QMouseEvent,
    QPainter,
    QPixmap,
)
from PyQt6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon, QWidget

from . import APP_NAME, __version__
from .ai_worker import GeminiScreenPeekWorker, capture_desktop_thumbnail
from .config_manager import ConfigManager
from .constants import AI_CONSENT_VERSION
from .dialogs import AboutDialog
from .goose_painter import SKINS, GoosePainter
from .logging_setup import open_log_folder
from .settings_dialog import SettingsDialog
from .sound_bank import SoundBank
from .sound_effects import SoundFX
from .speech_bubble import SpeechBubble
from .updater import UpdateCheckWorker
from .win_utils import SystemEventFilter, compute_anchor, get_taskbar_info
from .window_monitor import ForegroundInfo, WindowMonitorWorker

log = logging.getLogger("da_goose.window")

IDLE_QUIPS = [
    "Honk! Just keeping your taskbar warm and aerodynamic.",
    "Did you know? Geese fly in V-formation to reduce air resistance. Very efficient.",
    "Hydrate, un-hunch your shoulders, and touch grass—in that order.",
    "I'm watching your code. No pressure. Honk.",
    "If you feed me a breadcrumb, I'll keep quiet about your browser history.",
    "Every great programmer has an equally great desk companion.",
    "*quietly judges your open tabs*",
    "Peace was never an option... but high productivity is! 🪿",
    "Honk! I may look peaceful on this chair, but my honk reaches 120 decibels.",
    "Your monitor has great resolution. Makes my feathers look sharp.",
]

SKIN_QUIPS = {
    "classic": IDLE_QUIPS,
    "smoking": [
        "*takes a slow drag* Another day, another unhandled exception.",
        "They told me geese shouldn't smoke. I honked at them.",
        "*sighs in gray plumage* Coding is stressful today.",
        "Watching you debug is hard work. *puffs smoke*",
        "*exhales a perfect smoke ring* Keep going, human.",
        "I've seen legacy codebases that would turn any bird's feathers gray.",
        "*flicks lighter* Got a flame? Debugging is cold out here on the taskbar.",
        "Back in my pond, we didn't have async/await. We had patience.",
    ],
    "coder": [
        "git commit -m 'Fixed everything. Probably.' 💻",
        "Rubber goose debugging: explain the algorithm to me step by step.",
        "Stack Overflow is my true co-author. Honk.",
        "Compiling... It worked on my machine, I swear!",
        "Refactoring in production. What could go wrong? *honk*",
        "Tabs vs spaces? Real geese use single-feather indentation.",
        "My mini vector laptop has 64GB of virtual RAM. Peak specs.",
        "404: Motivation not found. Retrying in 5 seconds.",
        "I don't always test my code, but when I do, I do it in production.",
    ],
    "duck": [
        "Squeak! The legendary Rubber Duck is ready for debugging!",
        "*squeeeeeak* Walk me through your loops, I'm all ears.",
        "Float mode activated! Zero critical bugs detected so far.",
        "Bright yellow, squishy, and ready to listen. Squeak!",
        "Who needs complicated AI when you have a classic bath duck on your taskbar?",
        "Squeak squeak! That variable name is suspiciously ambiguous.",
    ],
    "cooker": [
        "WHAACK! This code is RAW! Where's the lamb sauce?! 🍳",
        "Chef Goose says: season your functions with pinch of salt and comments!",
        "Simmering the backend API... exquisite flavor profile.",
        "Don't rush the build! Good code needs time to bake in the oven.",
        "Order up! One hot, freshly-served unit test pass!",
        "A 5-star Michelin commit right there. Delicious!",
    ],
    "detective": [
        "The magnifying glass reveals a suspicious null pointer at line 42. 🕵️",
        "Elementary, my friend: the culprit is always an off-by-one error.",
        "The case of the vanishing semicolons is almost solved...",
        "Trench coat on, fedora tilted. Justice for unhandled exceptions!",
        "I have deduced that you haven't stretched in the last hour.",
        "A footprint on the taskbar... could it be a rogue daemon process?",
    ],
    "ninja": [
        "Shhh... A stealth goose strikes in silence. *silent whaack* 🥷",
        "Vanishing into the shadows of your taskbar!",
        "My shurikens are vector-sharp and compile in zero milliseconds.",
        "A true master coder leaves no footprints in the git blame history.",
        "Shadow clone jutsu: 10 geese debugging simultaneously!",
        "Silent as a feather, deadly as a segfault.",
    ],
    "king": [
        "By royal decree of the Goose King, this pull request shall be merged! 👑",
        "Bow before the golden crown! All breadcrumbs belong to the throne.",
        "My kingdom for clean indentation and zero memory leaks!",
        "Royal plumage inspection: everything is magnificent.",
        "You may continue typing in our royal presence, mortal.",
        "We knight you: Sir Debugger of the Broken Taskbar!",
    ],
    "cyberpunk": [
        "Neural link synchronized. Visor HUD reading 100% wattage. ⚡",
        "Wake up samurai, we have legacy monolithic code to burn.",
        "Neon cyan glow on the taskbar. Chrome aesthetic to the max.",
        "Overclocking the Goose CPU to 5.2 GHz! *pulse*",
        "Cyber-wings deployed. Infiltrating the mainframe... Honk.",
        "High tech, low plumage. Let's breach the firewall.",
    ],
    "wizard": [
        "Hocus pocus, abracadabra, cast away the syntax errors! 🧙✨",
        "By the power of my starry hat, I grant you clean compilation!",
        "A wizard is never late with a release. He commits precisely when he means to.",
        "You shall not pass... without passing all the unit tests!",
        "Ancient goose alchemy: turning caffeine directly into working code.",
        "I sense great magic in this repository... or a massive memory leak.",
    ],
    "coffee": [
        "*CHUG* Espresso shot #4 kicking in! My wings are vibrating! ☕",
        "More coffee! The taskbar runs on dark roast!",
        "Decaf? We don't speak of such dark arts here. Double espresso please!",
        "My heart rate is synchronized with your typing speed!",
        "Coffee level: 100%. Productivity level: OVER 9000!",
        "Sleep is just an arbitrary interrupt. Drink more brew!",
    ],
}

IDLE_ACTION_QUIPS = {
    "spaghetti": [
        "*CRACK!* Italian chefs are weeping. Perfectly snapped spaghetti! 🍝",
        "Snap! Breaking raw spaghetti is my favorite culinary crime.",
    ],
    "phone_scroll": [
        "Just checking GooseBook... 99+ notifications from the pond. 📱",
        "*scrolling* Hmm, duck memes are subpar today. Honk.",
    ],
    "boba": [
        "*slurp* Tapioca pearls are top-tier goose fuel. 🧋",
        "Mmm, brown sugar boba! Don't look at my vector calories.",
    ],
    "juggle": [
        "Look ma, no hands! Just vector wings juggling apples! 🍎",
        "Catch, toss, catch! Clumsiness is not in my codebase.",
    ],
    "yawn_stretch": [
        "*yaaawn* Coding is exhausting when you don't have opposable thumbs.",
        "*big stretch* Ahhh, wing cramps are the worst.",
    ],
    "ramen": [
        "*slurp* Authentic taskbar ramen! Extra noodles, no bugs. 🍜",
        "Careful! Don't spill the warm broth on the taskbar registry!",
    ],
    "rubiks_cube": [
        "Solving Rubik's cube in O(1)... and done. Next puzzle, please. 🎲",
        "Red, green, white... simple math for a big-brained goose.",
    ],
    "coin_flip": [
        "*flick* Heads: write unit tests. Tails: push straight to main! 🪙",
        "*ting* The coin of destiny has landed on heads!",
    ],
    "guitar": [
        "Anyway, here's 'Wonderwall' in WHAACK-major! 🎸🎶",
        "*strum strum* A little acoustic solo for your debugging session.",
    ],
    "bubblegum": [
        "*chew chew* Watch me blow the biggest vector bubble! 🎈",
        "*POP* ...right all over my feathers. Worth it.",
    ],
    "polaroid": [
        "*CLICK! FLASH!* Smile! Adding this to my Desk Hall of Fame! 📸",
        "Captured your focused coder face in crisp 4K vector!",
    ],
    "magnifying_glass": [
        "Elementary! The bug is located between the chair and keyboard. 🔍",
        "Investigating the suspicious lack of comments in your code...",
    ],
    "pushups": [
        "1... 2... 3! Gotta keep the wings swole for the next sprint! 💪",
        "Pushup time! No pain, no plumage gain!",
    ],
    "fidget_spinner": [
        "*whirrrrr* My dopamine receptors are thoroughly satisfied.",
        "Spin to win! Peak taskbar operational efficiency.",
    ],
    "deal_with_it": [
        "*puts on shades* Deal with it. Zero merge conflicts today. 😎",
        "🕶️ Too cool for unresolved compile errors.",
    ],
    "hula_hoop": [
        "Look at that centrifugal goose motion! Pure physics! ⭕",
        "Hula-hooping on an office chair: an official Olympic discipline.",
    ],
    "watch_check": [
        "Tick-tock. Is it lunch time or commit time yet? ⌚",
        "*taps watch* Exactly goose past four. Stay focused!",
    ],
    "binoculars": [
        "Scouting ahead... I see green passing test suites in your future! 🔭",
        "Scanning the horizon for incoming pull requests...",
    ],
    "pizza": [
        "*munch* Pizza slice on the clock. Best perk of being a desk pet! 🍕",
        "Pepperoni power! NOM NOM NOM.",
    ],
    "laser_chase": [
        "MUST... CATCH... THE RED DOT! WHAACK! 🔴",
        "That laser dot is taunting me! Get back here!",
    ],
    "magic_rabbit": [
        "Ta-da! Out of an empty top hat comes a floppy bunny! 🎩🐰",
        "A little stage magic to brighten your busy taskbar.",
    ],
    "sneeze": [
        "*ACHOOO!* WHAACK! Excuse me, floating dust particle.",
        "*sniff* Feather allergy? But I AM feathers!",
    ],
}

POKE_QUIPS = [
    "WHAACK! Hey, watch the feathers!",
    "Honk! That tickles!",
    "Poke me again and I'll steal your mouse cursor!",
    "Whaack! I'm on duty, no poking the goose!",
    "Boop! Beak sensor recalibrated.",
    "Did you need something or just admiring my plumage? *whaack*",
    "Honk! I'm a professional companion, not a stress ball!",
    "WHAACK! Keep your hands on the keyboard, human!",
    "Careful! My swivel chair is finely balanced!",
]

DRAG_QUIPS = [
    "Wheeeeeee! Taskbar sightseeing tour!",
    "Hold on to your feathers!",
    "Relocating to prime monitor real estate!",
    "WHAACK! Mind the velocity!",
    "Turbulence! Fasten your seatbelts!",
]

BOUNCE_QUIPS = [
    "BOING! Elastic goose physics!",
    "Oof! Hit the monitor border!",
    "WHAACK! Ricochet champion!",
    "Nice toss! 10/10 for trajectory.",
]

SKIN_SWITCH_GREETINGS = {
    "classic": "Clean white feathers and orange beak. Classic perfection! 🪿",
    "smoking": "*lights up* Ah... Back in business. What's the code damage today? 🚬",
    "coder": "Glasses on, vector laptop ready. Let's write some code! 💻",
    "duck": "Squeeeeak! Classic yellow bath duck on duty! 🦆",
    "cooker": "Chef Goose reporting to the kitchen! Bon appétit! 🍳",
    "detective": "The game is afoot! Let's solve these bugs! 🕵️",
    "ninja": "Stealth mode engaged. You won't even hear me honk. 🥷",
    "king": "The King has arrived! Sound the royal trumpets! 👑",
    "cyberpunk": "Cyber-visor online. Neon city awaits! ⚡",
    "wizard": "Starry robes equipped! Let the spellcraft begin! 🧙",
    "coffee": "CAFFEINE INJECTED! Let's GOOOOO! ☕",
}

EAT_QUIPS = [
    "NOM NOM NOM! 10/10 vector crumb.",
    "Honk! Delicious pixelated carbs!",
    "Energy restored. Plumage approved.",
    "Munch munch... exquisite breadcrumb, human.",
    "Crunch crunch! You are officially my favorite human.",
    "Breadcrumb absorbed! +50 Goose Stamina!",
]


def create_tray_icon() -> QIcon:
    """Generates an in-memory 64x64 cute goose icon for the Windows system tray."""
    img = QImage(64, 64, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(0, 0, 0, 0))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    # Background circle
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(QColor("#FFA04D")))
    p.drawEllipse(QRectF(2, 2, 60, 60))
    # Goose head silhouette
    p.setBrush(QBrush(QColor("#FFFFFF")))
    p.drawEllipse(QRectF(16, 12, 32, 32))
    # Orange beak
    p.setBrush(QBrush(QColor("#E67328")))
    p.drawRoundedRect(QRectF(38, 22, 18, 10), 3.0, 3.0)
    # Beady eye
    p.setBrush(QBrush(QColor("#111827")))
    p.drawEllipse(QRectF(32, 20, 5, 5))
    p.end()
    return QIcon(QPixmap.fromImage(img))


class GooseWindow(QWidget):
    """The floating goose companion window anchored to the Windows taskbar."""

    def __init__(self, config_manager: ConfigManager):
        super().__init__()
        self.cfg = config_manager
        self._ai_worker: GeminiScreenPeekWorker | None = None
        self._update_worker: UpdateCheckWorker | None = None
        self._last_manual_peek = 0.0
        self._shutdown_done = False

        # Pause state: fullscreen app / session locked / suspended / hidden in tray
        self._fullscreen_active = False
        self._system_paused = False
        self._hidden_by_user = False
        self._hidden_for_fullscreen = False

        # Frameless, tool window, translucent background
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self.cfg.get("always_on_top", True):
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowTitle(APP_NAME)

        self.resize(320, 270)

        # Master Vector Painter Engine
        self.painter_engine = GoosePainter(skin_key=self.cfg.get("goose_skin", "classic"))
        self.painter_engine.on_idle_action_started = self._on_idle_action_speech

        # Speech bubble
        self.speech_bubble = SpeechBubble(self)
        self.speech_bubble.setGeometry(10, 10, 300, 130)
        self.speech_bubble.text_typing_finished.connect(self._on_speech_finished)
        self.speech_bubble.bubble_dismissed.connect(self._on_bubble_dismissed)

        # Drag & Physics
        self._is_dragging = False
        self._drag_start = QPoint()
        self._drag_distance = 0.0
        self._last_mouse_x = 0.0
        self._vel_x = 0.0
        self._target_x = 0.0
        self._friction = 0.90
        self._bounce = 0.55

        # Rapid Click Rage Combo
        self._click_timestamps: list[float] = []

        # Doomscroll Escalation & Rampage Chase State
        self._doomscroll_active = False
        self._doomscroll_start_time = 0.0
        self._doomscroll_last_warning_time = 0.0
        self._doomscroll_target_site = ""
        self._rampage_active = False
        self._rampage_speed = 7.0
        self._rampage_direction = 1.0
        self._rampage_start_time = 0.0
        self._rampage_close_attempted = False
        self._theft_direction = 1.0
        self._theft_speed = 5.5

        # Inactivity & Sleep
        self._last_interaction = time.time()
        self._manually_sleeping = False
        self._sleep_threshold = 180.0

        # Animation & Physics Timers
        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self._anim_tick)
        self.anim_timer.start(28)

        self.phys_timer = QTimer(self)
        self.phys_timer.timeout.connect(self._physics_tick)
        self.phys_timer.start(20)

        # Idle chatter timer - frequent spontaneous banter every 22-45s
        self.chatter_timer = QTimer(self)
        self.chatter_timer.timeout.connect(self._idle_chatter)
        self.chatter_timer.start(random.randint(22_000, 45_000))

        # AI timer (auto peek calls trigger_ai_peek with manual=False)
        self.ai_timer = QTimer(self)
        self.ai_timer.timeout.connect(self._auto_peek)
        self._update_ai_timer()

        # Anti-Doomscroll Monitor Worker
        self._init_monitor()

        # System Tray Icon (Hidden icons notification area ^)
        self._init_tray_icon()

        # System power/session notifications (suspend, resume, lock, RDP)
        self._install_system_event_filter()

        # Screen anchoring: watch every screen for work-area / DPI changes
        for screen in QGuiApplication.screens():
            self._watch_screen(screen)
        app = QGuiApplication.instance()
        if app is not None and hasattr(app, "screenAdded"):
            app.screenAdded.connect(self._watch_screen)
        if app is not None and hasattr(app, "primaryScreenChanged"):
            app.primaryScreenChanged.connect(lambda _s: self._on_screen_changed())

        self._apply_scale_layout()
        self._anchor(prefer_cursor=True)
        self._apply_pause_state()
        QTimer.singleShot(1000, self._greet)

    # ------------------------------------------------------------------
    # SYSTEM TRAY INTEGRATION (Hidden Icons Tray ^)
    # ------------------------------------------------------------------
    def _init_tray_icon(self):
        """Initializes the Windows system tray icon (hidden icons area ^)."""
        self.tray_icon: QSystemTrayIcon | None = None
        self.tray_menu: QMenu | None = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            log.warning("System tray is not available; use the goose right-click menu instead")
            return
        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setIcon(create_tray_icon())
        self.tray_icon.setToolTip(f"{APP_NAME} v{__version__} 🪿")
        tray_menu = QMenu()
        tray_menu.setStyleSheet(self.MENU_STYLE)
        tray_menu.aboutToShow.connect(lambda: self._rebuild_menu(tray_menu, include_toggle=True))
        self.tray_menu = tray_menu
        self._rebuild_menu(tray_menu, include_toggle=True)
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _add_action(self, menu: QMenu, text: str, slot) -> QAction:
        """Add a styled menu action (helper keeps type checkers happy)."""
        action = menu.addAction(text)
        if action is None:
            action = QAction(text, menu)
            menu.addAction(action)
        action.triggered.connect(slot)
        return action

    def _add_submenu(self, menu: QMenu, title: str) -> QMenu:
        submenu = QMenu(title, menu)
        submenu.setStyleSheet(self.MENU_STYLE)
        menu.addMenu(submenu)
        return submenu

    def _rebuild_menu(self, menu: QMenu, *, include_toggle: bool = False):
        """Builds the shared tray / right-click menu so both stay consistent."""
        menu.clear()
        menu.setStyleSheet(self.MENU_STYLE)
        if include_toggle:
            self._add_action(menu, "👁️ Toggle / Show Da Goose", self._toggle_show)
            menu.addSeparator()

        self._add_action(
            menu, "👁️ Ask Da Goose (AI Peek)", lambda _checked=False: self.trigger_ai_peek(manual=True)
        )
        self._add_action(menu, "🔄 Spin Swivel Chair!", self._spin)
        self._add_action(menu, "🍞 Feed Breadcrumb", self._feed)

        chaos_menu = self._add_submenu(menu, "⚡ Chaos Modes")
        self._populate_chaos_menu(chaos_menu)

        sk_menu = self._add_submenu(menu, "🎨 Goose Skins (11)")
        self._populate_skin_menu(sk_menu)

        menu.addSeparator()
        if self.painter_engine.expression == "sleeping":
            self._add_action(menu, "☀️ Wake Up!", self._wake)
        else:
            self._add_action(menu, "💤 Take a Nap", self._nap)

        ds_menu = self._add_submenu(menu, "🛡️ Doomscroll Guard")
        self._populate_guard_menu(ds_menu)

        menu.addSeparator()
        self._add_action(menu, "⚙️ Preferences...", self._settings)
        self._add_action(menu, "ℹ️ About Da Goose", self._show_about)
        self._add_action(menu, "⬆️ Check for Updates...", self._check_updates)
        self._add_action(menu, "📂 Open Log Folder", lambda _checked=False: open_log_folder())
        menu.addSeparator()
        self._add_action(menu, "❌ Exit Da Goose", self._exit)

    def _populate_chaos_menu(self, chaos_menu: QMenu):
        self._add_action(chaos_menu, "🔔 Goose Heist: Steal Something!", self._steal_item)
        self._add_action(chaos_menu, "🐣 Call Baby Goslings", self._toggle_goslings)
        self._add_action(chaos_menu, "💣 Drop Honk Mine", self._drop_honk_bomb)
        self._add_action(chaos_menu, "🔥 Maximum Goose Overdrive!", self._trigger_super_rage)
        self._add_action(chaos_menu, "🎧 Goose DJ Beat", self._toggle_dj_beat)

    def _populate_skin_menu(self, sk_menu: QMenu):
        cur = self.painter_engine.skin_key
        for key, val in SKINS.items():
            check = "✓ " if key == cur else "   "
            self._add_action(
                sk_menu, f"{check}{val['name']}", lambda _checked=False, k=key: self._change_skin(k)
            )

    def _populate_guard_menu(self, ds_menu: QMenu):
        is_on = bool(self.cfg.get("doomscroll_enabled", True))
        self._add_action(ds_menu, f"{'Disable' if is_on else 'Enable'} Guard", self._toggle_doom)
        self._add_action(ds_menu, "Reset Timer", lambda _checked=False: self.monitor.reset_timer())
        ds_menu.addSeparator()
        if self.monitor is not None and self.monitor.is_snoozed():
            mins = self.monitor.snooze_remaining_minutes()
            action = ds_menu.addAction(f"💤 Snoozed (~{mins} min left)")
            if action is not None:
                action.setEnabled(False)
            self._add_action(ds_menu, "Clear Snooze", self._clear_snooze)
        self._add_action(ds_menu, "Snooze for 15 minutes", lambda _checked=False: self._snooze_guard(15))
        self._add_action(ds_menu, "Snooze for 60 minutes", lambda _checked=False: self._snooze_guard(60))

    def _notify(self, title: str, message: str, icon=QSystemTrayIcon.MessageIcon.Information, ms: int = 4000):
        """Show a Windows tray notification when enabled and available."""
        if not self.cfg.get("tray_notifications", False):
            return
        if self.tray_icon is None or not QSystemTrayIcon.supportsMessages():
            return
        try:
            self.tray_icon.showMessage(title, message, icon, ms)
        except Exception:
            log.debug("Tray notification failed", exc_info=True)

    def _toggle_show(self):
        if self.isVisible():
            self._hidden_by_user = True
            self.hide()
        else:
            self._hidden_by_user = False
            self._hidden_for_fullscreen = False
            self.show()
            self._anchor()
        self._apply_pause_state()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._toggle_show()

    # ------------------------------------------------------------------
    # STARTUP & ANCHORING
    # ------------------------------------------------------------------
    def _greet(self):
        skin_name = self.painter_engine.skin.get("name", "Da Goose")
        SoundFX.play_greet()
        self.say(f"WHAACK! {skin_name} is on duty on your taskbar!", duration_sec=5.0)

    def _current_screen(self, *, prefer_cursor: bool = False):
        if prefer_cursor:
            screen = QGuiApplication.screenAt(QCursor.pos())
            if screen is not None:
                return screen
        center = self.frameGeometry().center()
        screen = QGuiApplication.screenAt(center)
        if screen is not None:
            return screen
        screen = QGuiApplication.screenAt(QCursor.pos())
        if screen is not None:
            return screen
        return QGuiApplication.primaryScreen()

    def _watch_screen(self, screen):
        if screen is None:
            return
        try:
            screen.availableGeometryChanged.connect(lambda _r=None: self._on_screen_changed())
            screen.geometryChanged.connect(lambda _r=None: self._on_screen_changed())
        except Exception:
            log.debug("Could not connect screen signals", exc_info=True)

    def _on_screen_changed(self):
        if not self._is_dragging:
            self._anchor()

    def _apply_scale_layout(self):
        """Resize window and bubble to match the configured goose scale."""
        try:
            scale = max(0.8, min(1.4, float(self.cfg.get("goose_scale", 1.0))))
        except (TypeError, ValueError):
            scale = 1.0
        width = max(240, int(round(320 * max(0.85, scale))))
        height = max(200, int(round(270 * max(0.85, scale))))
        if self.width() != width or self.height() != height:
            old_x, old_y = self.x(), self.y()
            self.resize(width, height)
            self.move(old_x, old_y)
        self.speech_bubble.setGeometry(10, 8, max(160, width - 20), 125)
        self.update()

    def _anchor(self, preserve_x: int | None = None, *, prefer_cursor: bool = False):
        screen = self._current_screen(prefer_cursor=prefer_cursor)
        if not screen:
            return
        avail = screen.availableGeometry()
        geo = screen.geometry()
        taskbar = get_taskbar_info()

        if preserve_x is not None:
            saved_x: int | None = int(preserve_x)
        else:
            saved = self.cfg.get("last_x_position")
            try:
                saved_x = int(saved) if saved is not None else None
            except (TypeError, ValueError):
                saved_x = None

        tx, ty = compute_anchor(
            geo.x(),
            geo.y(),
            avail.x(),
            avail.y(),
            avail.x() + avail.width(),
            avail.y() + avail.height(),
            self.width(),
            self.height(),
            taskbar,
            saved_x,
        )
        self.move(tx, ty)
        self._target_x = float(tx)

    # ------------------------------------------------------------------
    # PAUSE / SYSTEM EVENTS (fullscreen, lock, suspend, RDP, hidden)
    # ------------------------------------------------------------------
    def _install_system_event_filter(self):
        app = QApplication.instance()
        self._session_filter: SystemEventFilter | None = None
        if app is None:
            return
        event_filter = SystemEventFilter(
            on_suspend=self._on_system_pause,
            on_resume=self._on_system_resume,
            on_lock=self._on_system_pause,
            on_unlock=self._on_system_resume,
        )
        try:
            app.installNativeEventFilter(event_filter)
            event_filter.register_session_notifications(int(self.winId()))
            self._session_filter = event_filter
        except Exception:
            log.debug("Could not install system event filter", exc_info=True)

    def _remove_system_event_filter(self):
        if self._session_filter is None:
            return
        app = QApplication.instance()
        if app is not None:
            try:
                app.removeNativeEventFilter(self._session_filter)
            except Exception:
                log.debug("Could not remove system event filter", exc_info=True)
        self._session_filter.unregister_session_notifications()
        self._session_filter = None

    def _on_system_pause(self):
        self._system_paused = True
        self._apply_pause_state()

    def _on_system_resume(self):
        self._system_paused = False
        self._apply_pause_state()
        if self.isVisible():
            self._anchor()
        self._touch()

    def _on_fullscreen_changed(self, active: bool):
        active = bool(active)
        if active == self._fullscreen_active:
            return
        self._fullscreen_active = active
        if self.cfg.get("pause_in_fullscreen", True):
            if active:
                if self.isVisible():
                    self._hidden_for_fullscreen = True
                    self.hide()
            elif self._hidden_for_fullscreen:
                self._hidden_for_fullscreen = False
                if not self._hidden_by_user:
                    self.show()
                    self._anchor()
        self._apply_pause_state()

    def _is_paused(self) -> bool:
        return (
            self._system_paused
            or self._hidden_by_user
            or self._hidden_for_fullscreen
            or (self._fullscreen_active and bool(self.cfg.get("pause_in_fullscreen", True)))
        )

    def _apply_pause_state(self):
        paused = self._is_paused()
        if paused:
            self.anim_timer.stop()
            self.phys_timer.stop()
            self.chatter_timer.stop()
            self.ai_timer.stop()
        else:
            interval = 90 if self.painter_engine.expression == "sleeping" else 28
            if not self.anim_timer.isActive():
                self.anim_timer.start(interval)
            else:
                self.anim_timer.setInterval(interval)
            if not self.phys_timer.isActive():
                self.phys_timer.start(20)
            if not self.chatter_timer.isActive():
                self.chatter_timer.start(random.randint(22_000, 45_000))
            self._update_ai_timer()

        # Only pause monitoring for lock/suspend. Fullscreen is handled inside the
        # monitor itself so it can still detect when fullscreen ends.
        if self.monitor is not None:
            self.monitor.set_paused(self._system_paused)

    # ------------------------------------------------------------------
    # ANIMATION & PHYSICS TICKS
    # ------------------------------------------------------------------
    def _anim_tick(self):
        if self._is_paused():
            return
        now = time.time()

        # Inactivity Sleep check
        if not self._manually_sleeping and self.painter_engine.expression not in ("talking", "judging"):
            if now - self._last_interaction > self._sleep_threshold:
                if self.painter_engine.expression != "sleeping":
                    self.painter_engine.set_expression("sleeping")

        # Slow the render loop while sleeping (idle performance), full speed when awake.
        sleeping = self.painter_engine.expression == "sleeping"
        desired_interval = 90 if sleeping else 28
        if self.anim_timer.interval() != desired_interval:
            self.anim_timer.setInterval(desired_interval)

        # Smooth tilt angle decay back to 0
        if not self._is_dragging and abs(self.painter_engine.tilt_angle) > 0.1:
            self.painter_engine.tilt_angle *= 0.88

        # --------------------------------------------------------------
        # DOOMSCROLL ESCALATION & RAMPAGE CHASE SYSTEM
        # --------------------------------------------------------------
        if self.painter_engine.stolen_item is not None and not self._rampage_active:
            self.painter_engine.goose_off_x += self._theft_speed * self._theft_direction
            self.painter_engine.sprint_dir = self._theft_direction
            if self.painter_engine.goose_off_x > 105.0:
                self.painter_engine.goose_off_x = 105.0
                self._theft_direction = -1.0
            elif self.painter_engine.goose_off_x < -105.0:
                self.painter_engine.goose_off_x = -105.0
                self._theft_direction = 1.0

        if self._doomscroll_active:
            elapsed = now - self._doomscroll_start_time
            boss_chase = bool(self.cfg.get("doomscroll_boss_chase_enabled", False))
            try:
                rampage_delay = max(10.0, float(self.cfg.get("doomscroll_rampage_delay_seconds", 60)))
            except (TypeError, ValueError):
                rampage_delay = 60.0

            # Phase 1: Angry "WHAACK! WACK!" every 20 seconds
            if not boss_chase or elapsed < rampage_delay:
                if now - self._doomscroll_last_warning_time >= 20.0:
                    self._doomscroll_last_warning_time = now
                    SoundFX.play_scold()
                    self.painter_engine.spin_chair(30.0)
                    if boss_chase:
                        remaining_secs = max(0, int(rampage_delay - elapsed))
                        message = (
                            f"WHAACK WACK! Doomscrolling {self._doomscroll_target_site}! "
                            f"{remaining_secs}s before I get off the chair and close it! 🪿"
                        )
                    else:
                        message = (
                            f"WHAACK WACK! Doomscrolling {self._doomscroll_target_site}! "
                            f"Close that tab before I lose my patience! 🪿"
                        )
                    self.say(message, duration_sec=7.0)
            # Phase 2 (opt-in): RAMPAGE! Goose hops off the chair and runs to close the window!
            else:
                if not self._rampage_active:
                    self._rampage_active = True
                    self._rampage_start_time = now
                    self._rampage_close_attempted = False
                    self.painter_engine.is_off_chair = True
                    SoundFX.play_scold()
                    self.say("THAT'S IT! GETTING OFF THE CHAIR! CLICK ME TO STOP ME! 🪿💨", duration_sec=8.0)
                    self._notify(
                        "GOOSE RAMPAGE! 🪿",
                        "Da Goose hopped off the chair to click close on your doomscroll window! Catch it!",
                        QSystemTrayIcon.MessageIcon.Warning,
                        4000,
                    )

                # Move goose across taskbar
                self.painter_engine.goose_off_x += self._rampage_speed * self._rampage_direction
                # Boundary turn
                if self.painter_engine.goose_off_x > 90.0:
                    self._rampage_direction = -1.0
                    self.painter_engine.sprint_dir = -1.0
                    SoundFX.play_rampage()
                elif self.painter_engine.goose_off_x < -90.0:
                    self._rampage_direction = 1.0
                    self.painter_engine.sprint_dir = 1.0
                    SoundFX.play_rampage()

                if not self._rampage_close_attempted and now - self._rampage_start_time >= 4.0:
                    self._rampage_close_attempted = True
                    closed = self.monitor.close_active_window()
                    if closed:
                        self.say("TOO SLOW! Window closed! You can stop me next time! 🪿", duration_sec=6.0)
                        QTimer.singleShot(1500, self._return_rampaging_goose)

        self.painter_engine.update_animation(dt=self.anim_timer.interval() / 1000.0)
        self.update()

    def _physics_tick(self):
        if self._is_paused() or self._is_dragging or abs(self._vel_x) < 0.2:
            return
        screen = self._current_screen()
        if not screen:
            return
        avail = screen.availableGeometry()
        min_x, max_x = avail.left(), max(avail.left(), avail.right() - self.width())

        self._target_x += self._vel_x
        self._vel_x *= self._friction

        if self._target_x <= min_x:
            self._target_x = min_x
            self._vel_x = -self._vel_x * self._bounce
            self.painter_engine.tilt_angle = -12.0
            self.painter_engine.spin_chair(-20.0)
            if abs(self._vel_x) > 2.0:
                SoundFX.play_random_whaack()
            if abs(self._vel_x) > 3.0 and not self.speech_bubble.is_bubble_visible:
                self.say(random.choice(BOUNCE_QUIPS), duration_sec=3.0)
        elif self._target_x >= max_x:
            self._target_x = max_x
            self._vel_x = -self._vel_x * self._bounce
            self.painter_engine.tilt_angle = 12.0
            self.painter_engine.spin_chair(20.0)
            if abs(self._vel_x) > 2.0:
                SoundFX.play_random_whaack()
            if abs(self._vel_x) > 3.0 and not self.speech_bubble.is_bubble_visible:
                self.say(random.choice(BOUNCE_QUIPS), duration_sec=3.0)

        self.move(int(self._target_x), self.y())
        self.cfg.set("last_x_position", int(self._target_x), auto_save=False)

    # ------------------------------------------------------------------
    # MOUSE EVENTS & TACKLE MECHANIC
    # ------------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent | None):
        if event is None:
            return
        if event.button() == Qt.MouseButton.LeftButton:
            now = time.time()
            self._touch()

            # TACKLE MINI-GAME: If goose is rampaging off chair, clicking tackles it!
            if self._rampage_active:
                self._tackle_goose()
                event.accept()
                return

            # Goose Heist: click goose to take back stolen item!
            if self.painter_engine.stolen_item is not None:
                item = self.painter_engine.stolen_item
                self.painter_engine.stolen_item = None
                self.painter_engine.is_off_chair = False
                self.painter_engine.goose_off_x = 0.0
                SoundFX.play_random_whaack()
                self.say(f"Fine! Take your {item} back! 🪿", duration_sec=4.0)
                event.accept()
                return

            # Honk Bomb detonation on click!
            if self.painter_engine.honk_bomb_active:
                self._detonate_honk_bomb()
                event.accept()
                return

            # RAPID CLICK RAGE COMBO
            self._click_timestamps = [t for t in self._click_timestamps if now - t < 2.0]
            self._click_timestamps.append(now)
            combo = len(self._click_timestamps)

            if combo >= 8:
                self._trigger_super_rage()
            elif combo >= 2:
                SoundFX.play_random_whaack()
                self.painter_engine.spin_chair(25.0 * combo * 0.4)

            # Wake up if sleeping
            if self.painter_engine.expression == "sleeping":
                self._wake()

            # Normal Dragging
            self._is_dragging = True
            self._drag_start = event.globalPosition().toPoint() - self.pos()
            self._drag_distance = 0.0
            self._last_mouse_x = event.globalPosition().x()
            self._vel_x = 0.0
            event.accept()

        elif event.button() == Qt.MouseButton.RightButton:
            self._context_menu(event.globalPosition().toPoint())
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent | None):
        if event is None:
            return
        if self._is_dragging:
            gx = event.globalPosition().x()
            dx = gx - self._last_mouse_x
            self._drag_distance += abs(dx)
            self._vel_x = dx * 0.8
            self._last_mouse_x = gx
            self.painter_engine.tilt_angle = max(-18.0, min(18.0, dx * 1.6))
            nx = int(gx - self._drag_start.x())
            screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            if screen:
                a = screen.availableGeometry()
                nx = max(a.left(), min(a.right() - self.width(), nx))
            self.move(nx, self.y())
            self._target_x = float(nx)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent | None):
        if event is None:
            return
        if event.button() == Qt.MouseButton.LeftButton and self._is_dragging:
            self._is_dragging = False
            self.cfg.set("last_x_position", self.x(), auto_save=True)
            # Re-anchor to the taskbar on whichever monitor we were dropped on.
            self._anchor(preserve_x=self.x())

            # If user clicked without dragging -> Poke / Pet reaction!
            if self._drag_distance < 6.0 and not self._rampage_active:
                if self.painter_engine.expression != "sleeping":
                    self.painter_engine.spin_chair(random.choice([-15.0, 15.0]))
                    SoundFX.play_random_whaack()
                    self.say(random.choice(POKE_QUIPS), duration_sec=3.5)
            elif self._drag_distance > 120.0 and random.random() < 0.40:
                if not self.speech_bubble.is_bubble_visible:
                    self.say(random.choice(DRAG_QUIPS), duration_sec=3.0)

            event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent | None):
        if event is None:
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._spin()
            self._feed()
            event.accept()

    def _cleanup(self):
        """Stop threads/timers exactly once before the app exits."""
        if self._shutdown_done:
            return
        self._shutdown_done = True
        for timer in (self.anim_timer, self.phys_timer, self.chatter_timer, self.ai_timer):
            try:
                timer.stop()
            except Exception:
                pass
        self._remove_system_event_filter()
        if self.tray_icon is not None:
            try:
                self.tray_icon.hide()
            except Exception:
                pass
        if hasattr(self, "monitor") and self.monitor is not None:
            self.monitor.stop()
        for worker, cancel in (
            (self._ai_worker, True),
            (self._update_worker, False),
        ):
            if worker is None or not worker.isRunning():
                continue
            try:
                if cancel and hasattr(worker, "cancel"):
                    worker.cancel()
                if not worker.wait(1500):
                    log.warning("Background worker did not stop in time; terminating at exit")
                    worker.terminate()
                    worker.wait(500)
            except Exception:
                log.debug("Error while stopping background worker", exc_info=True)
        log.info("Goose window cleaned up")

    def closeEvent(self, event):
        self._cleanup()
        super().closeEvent(event)

    def _touch(self):
        self._last_interaction = time.time()
        self.painter_engine.notify_user_interaction()

    def _tackle_goose(self):
        """User tackled the rampaging goose!"""
        self._rampage_active = False
        self._doomscroll_active = False
        self._rampage_close_attempted = False
        self.monitor.reset_timer()
        self.painter_engine.is_off_chair = False
        self.painter_engine.goose_off_x = 0.0
        SoundFX.play_tackle()
        self.say("OOF! You tackled me! FINE! But close that doomscroll tab! 🪿", duration_sec=6.0)

    def _return_rampaging_goose(self):
        if not self._rampage_active:
            return
        self._rampage_active = False
        self._doomscroll_active = False
        self._rampage_close_attempted = False
        self.painter_engine.is_off_chair = False
        self.painter_engine.goose_off_x = 0.0

    # ------------------------------------------------------------------
    # CHAOS MODES
    # ------------------------------------------------------------------
    def _steal_item(self):
        """Goose Heist: Goose runs off with a shiny object!"""
        self._touch()
        items = ["bell", "key", "mug", "scissors", "pointer"]
        item = random.choice(items)
        self.painter_engine.trigger_steal_item(item)
        self._theft_direction = 1.0
        self.painter_engine.goose_off_x = 0.0
        SoundFX.play_steal()
        self.say(f"WHAACK! I stole your {item}! Click me if you want it back! 🪿💨", duration_sec=6.0)

    def _trigger_super_rage(self):
        """Maximum Goose Overdrive: turbo rage aura, laser eyes and rapid WHAACKs!"""
        self._touch()
        self.painter_engine.toggle_super_rage(True)
        SoundFX.play_scold()
        self.say("🔥 MAXIMUM GOOSE POWER! 10X COMBO ACTIVATED!! 🔥", duration_sec=5.0)

    def _toggle_goslings(self):
        """Toggles baby goslings marching parade."""
        self._touch()
        self.painter_engine.goslings_active = not self.painter_engine.goslings_active
        if self.painter_engine.goslings_active:
            SoundFX.play_peep()
            self.say("🐣 The baby goslings have arrived! Peep peep!", duration_sec=4.0)
        else:
            self.say("The goslings waddled home for a nap.", duration_sec=3.5)

    def _drop_honk_bomb(self):
        """Lays a comical honk landmine bomb."""
        self._touch()
        self.painter_engine.honk_bomb_active = True
        SoundFX.play_random_whaack()
        self.say("💣 *TICK-TOCK* Dropped a Honk Mine! Don't step on it!", duration_sec=4.5)

    def _detonate_honk_bomb(self):
        """Detonates the honk bomb with a massive bass explosion!"""
        self.painter_engine.honk_bomb_active = False
        SoundFX.play_explosion()
        self.painter_engine.spin_chair(80.0)
        self.say("💥 BOOOOM! WHAACK! That was loud!", duration_sec=4.5)

    def _toggle_dj_beat(self):
        """Toggles Goose DJ beat mode."""
        self._touch()
        self.painter_engine.is_dj_mode = not self.painter_engine.is_dj_mode
        if self.painter_engine.is_dj_mode:
            SoundFX.play_dj_beat()
            self.say("🎧 DJ GOOSE IN THE HOUSE! Drop the beat! 🪿🎶", duration_sec=5.0)
        else:
            self.say("DJ Goose signed off the decks.", duration_sec=3.0)

    # ------------------------------------------------------------------
    # SPEECH & EXPRESSIONS
    # ------------------------------------------------------------------
    def say(self, text: str, duration_sec: float | None = None, ai_response: bool = False):
        self._touch()
        self.painter_engine.set_expression("talking")
        self.speech_bubble.say(text, duration_sec=duration_sec, ai_response=ai_response)

    def _on_speech_finished(self):
        if self.painter_engine.expression == "talking":
            self.painter_engine.set_expression(
                "judging" if self._doomscroll_active else "idle"
            )

    def _on_bubble_dismissed(self):
        if self.painter_engine.expression == "talking":
            self.painter_engine.set_expression("idle")

    def _on_idle_action_speech(self, action: str):
        """Delivers contextual in-character dialogue matching the 22 idle actions."""
        if self._is_paused() or self._doomscroll_active or self._rampage_active or self.painter_engine.expression == "sleeping":
            return
        quips = IDLE_ACTION_QUIPS.get(action)
        if quips and not self.speech_bubble.is_bubble_visible:
            self.say(random.choice(quips), duration_sec=5.0)

    def _idle_chatter(self):
        """Spontaneous chatter picked dynamically from the equipped skin's dialogue pool."""
        if self._is_paused():
            return
        if self.painter_engine.expression in ("idle",) and not self.speech_bubble.is_bubble_visible:
            skin_key = self.painter_engine.skin_key
            pool = SKIN_QUIPS.get(skin_key, SKIN_QUIPS.get("classic", IDLE_QUIPS))
            SoundFX.play_chatter()
            self.say(random.choice(pool), duration_sec=6.0)
        # Re-arm chatter timer for frequent lively company (22 to 45 seconds)
        if not self._is_paused():
            self.chatter_timer.start(random.randint(22_000, 45_000))

    # ------------------------------------------------------------------
    # INTERACTIONS: SPIN, FEED, NAP
    # ------------------------------------------------------------------
    def _spin(self):
        self._touch()
        self.painter_engine.spin_chair(42.0)
        SoundFX.play_random_whaack()

    def _feed(self):
        self._touch()
        if self.painter_engine.expression == "sleeping":
            self._wake()
        cx = float(self.width() / 2.0 + 36.0)
        self.painter_engine.feed_crumb(cx, 65.0, float(self.height() - 40.0))
        QTimer.singleShot(260, SoundFX.play_chomp)
        QTimer.singleShot(420, lambda: self.say(random.choice(EAT_QUIPS), duration_sec=4.5))

    def _nap(self):
        self._manually_sleeping = True
        self.painter_engine.set_expression("sleeping")
        self.speech_bubble.hide_bubble()
        SoundFX.play_nap()
        if not self._is_paused():
            self.anim_timer.setInterval(90)

    def _wake(self):
        self._manually_sleeping = False
        self._touch()
        self.painter_engine.set_expression("idle")
        SoundFX.play_wake()

    # ------------------------------------------------------------------
    # AI SCREEN PEEKER (Gemini 3.8 Flash)
    # ------------------------------------------------------------------
    def _consent_granted(self) -> bool:
        try:
            version = int(self.cfg.get("ai_consent_version", 0) or 0)
        except (TypeError, ValueError):
            version = 0
        return version >= AI_CONSENT_VERSION and bool(self.cfg.get("ai_consent_granted", False))

    def _is_capture_excluded(self, title: str, process: str) -> bool:
        tokens = self.cfg.get("ai_excluded_apps", [])
        if not isinstance(tokens, list):
            return False
        title_low = (title or "").lower()
        proc_low = (process or "").lower()
        for raw in tokens:
            token = str(raw).strip().lower()
            if not token:
                continue
            if token in title_low or token in proc_low:
                return True
        return False

    def trigger_ai_peek(self, manual: bool = True):
        self._touch()
        if self._ai_worker is not None and self._ai_worker.isRunning():
            return
        if not self._consent_granted():
            self.say(
                "WHAACK! Review and accept AI privacy consent in Preferences before I peek at your screen!",
                duration_sec=6.0,
            )
            return
        if manual:
            try:
                cooldown = max(0.0, float(self.cfg.get("ai_manual_cooldown_seconds", 10)))
            except (TypeError, ValueError):
                cooldown = 10.0
            remaining = cooldown - (time.monotonic() - self._last_manual_peek)
            if self._last_manual_peek > 0 and remaining > 0:
                self.say(
                    f"Honk! Give me {int(remaining) + 1}s to catch my breath before another peek!",
                    duration_sec=3.0,
                )
                return

        api_key = self.cfg.get_api_key().strip()
        if not api_key:
            self.say("WHAACK! Add your Gemini API key in Preferences so I can roast your screen!", duration_sec=6.0)
            return

        foreground: ForegroundInfo
        try:
            foreground = self.monitor.poller.get_foreground_info(exclude_pid=os.getpid())
        except Exception:
            foreground = ForegroundInfo()
        if self._is_capture_excluded(foreground.title, foreground.process):
            label = foreground.title[:36] or foreground.process or "that window"
            self.say(f"Honk! I won't peek at '{label}' — it's on your no-peek list. 🛡️", duration_sec=5.0)
            return

        if manual:
            self._last_manual_peek = time.monotonic()

        # Visible + audible capture indicator (bubble already says we are peeking).
        SoundFX.play_capture()
        self.speech_bubble.say("Peeking at your screen... 👀", duration_sec=3.0)
        self.painter_engine.set_expression("talking")

        capture_mode = self.cfg.get("ai_capture_mode", "full_screen")
        region = foreground if capture_mode == "active_window" else None
        screenshot_b64 = capture_desktop_thumbnail(max_width=850, capture_mode=capture_mode, region=region)
        if not screenshot_b64:
            self._on_ai_err("Honk! I couldn't grab your screen. Try again in a second!")
            return

        worker = GeminiScreenPeekWorker(
            api_key=api_key,
            model_name=self.cfg.get("gemini_model", "gemini-3.8-flash"),
            personality=self.cfg.get("ai_personality", "witty"),
            screenshot_b64=screenshot_b64,
            parent=None,
        )
        self._ai_worker = worker
        worker.success.connect(self._on_ai_ok)
        worker.error.connect(self._on_ai_err)
        worker.start()

    def _auto_peek(self):
        if self._is_paused():
            return
        self.trigger_ai_peek(manual=False)

    def _on_ai_ok(self, text: str):
        SoundFX.play_random_whaack()
        self.say(text, ai_response=True)
        self._notify(
            "Da Goose Observed 👀",
            text[:100] + ("..." if len(text) > 100 else ""),
            QSystemTrayIcon.MessageIcon.Information,
            4000,
        )

    def _on_ai_err(self, msg: str):
        self.say(msg, duration_sec=7.0)

    def _update_ai_timer(self):
        try:
            mins = int(self.cfg.get("ai_auto_peek_interval", 0) or 0)
        except (TypeError, ValueError):
            mins = 0
        self.ai_timer.stop()
        if mins > 0 and not self._is_paused():
            # Auto peek only runs with current consent.
            if self._consent_granted():
                self.ai_timer.start(mins * 60 * 1000)

    # ------------------------------------------------------------------
    # ANTI-DOOMSCROLL MONITOR
    # ------------------------------------------------------------------
    def _init_monitor(self):
        self.monitor = WindowMonitorWorker(
            keywords=self.cfg.get("doomscroll_keywords", []),
            threshold_minutes=self.cfg.get("doomscroll_threshold_minutes", 10),
            check_interval_sec=2.0,
            parent=None,
            keyword_thresholds=self.cfg.get("doomscroll_keyword_thresholds", {}),
            allowlist=self.cfg.get("doomscroll_allowlist", []),
            enabled=bool(self.cfg.get("doomscroll_enabled", True)),
            snooze_until=float(self.cfg.get("doomscroll_snooze_until", 0.0) or 0.0),
            pause_in_fullscreen=bool(self.cfg.get("pause_in_fullscreen", True)),
        )
        self.monitor.doomscroll_alert.connect(self._on_scold)
        self.monitor.doomscroll_cleared.connect(self._on_scold_clear)
        self.monitor.fullscreen_changed.connect(self._on_fullscreen_changed)
        self.monitor.start()

    def _update_monitor_settings(self, *, enabled: bool | None = None):
        if self.monitor is None:
            return
        self.monitor.update_settings(
            self.cfg.get("doomscroll_keywords", []),
            self.cfg.get("doomscroll_threshold_minutes", 10),
            bool(self.cfg.get("doomscroll_enabled", True)) if enabled is None else bool(enabled),
            keyword_thresholds=self.cfg.get("doomscroll_keyword_thresholds", {}),
            allowlist=self.cfg.get("doomscroll_allowlist", []),
            snooze_until=float(self.cfg.get("doomscroll_snooze_until", 0.0) or 0.0),
            pause_in_fullscreen=bool(self.cfg.get("pause_in_fullscreen", True)),
        )

    def _on_scold(self, site: str, mins: int, quip: str):
        if self.monitor is not None and self.monitor.is_snoozed():
            return
        if not self._doomscroll_active:
            self._doomscroll_active = True
            self._doomscroll_start_time = time.time()
            self._doomscroll_last_warning_time = time.time()
            self._doomscroll_target_site = site
        else:
            self._doomscroll_target_site = site

        self.painter_engine.set_expression("judging")
        SoundFX.play_scold()
        self.say(quip, duration_sec=9.0)
        self.update()

    def _on_scold_clear(self):
        was_active = self._doomscroll_active or self._rampage_active
        self._doomscroll_active = False
        self._rampage_active = False
        self._rampage_close_attempted = False
        self.painter_engine.is_off_chair = False
        self.painter_engine.goose_off_x = 0.0
        if self.painter_engine.expression == "judging":
            self.painter_engine.set_expression("idle")
            if was_active:
                self.say("Good job closing that tab! You're safe... for now. 🪿", duration_sec=4.5)
        self.update()

    def _snooze_guard(self, minutes: int):
        minutes = max(1, int(minutes))
        if self.monitor is not None:
            # snooze() also resets the accumulated timer so the user gets a
            # fresh threshold once the snooze expires.
            until = self.monitor.snooze(minutes)
            self.cfg.set("doomscroll_snooze_until", until)
        else:
            self.cfg.snooze_doomscroll(minutes)
        self._doomscroll_active = False
        self._rampage_active = False
        self._rampage_close_attempted = False
        self.painter_engine.is_off_chair = False
        self.painter_engine.goose_off_x = 0.0
        if self.painter_engine.expression == "judging":
            self.painter_engine.set_expression("idle")
        self.say(f"🛡️ Doomscroll guard snoozed for {minutes} minutes. I'll look the other way... for now.", duration_sec=4.5)
        self.update()

    def _clear_snooze(self):
        self.cfg.clear_doomscroll_snooze()
        if self.monitor is not None:
            self.monitor.cancel_snooze()
        self.say("Guard back on duty! Honk. 👀", duration_sec=3.5)
        self.update()

    # ------------------------------------------------------------------
    # CONTEXT MENU
    # ------------------------------------------------------------------
    MENU_STYLE = """
        QMenu { background:#1E2028; color:#F3F4F6; border:1px solid #374151;
                border-radius:8px; padding:6px; font-family:'Segoe UI',sans-serif; font-size:13px; }
        QMenu::item { padding:7px 22px 7px 12px; border-radius:4px; }
        QMenu::item:selected { background:#374151; color:#FFD23F; }
        QMenu::separator { height:1px; background:#2D3748; margin:4px 6px; }
    """

    def _context_menu(self, pos: QPoint):
        menu = QMenu(self)
        self._rebuild_menu(menu, include_toggle=False)
        menu.exec(pos)

    def _change_skin(self, key: str):
        self.painter_engine.set_theme(key)
        self.cfg.set("goose_skin", key)
        SoundFX.play_random_whaack()
        greeting = SKIN_SWITCH_GREETINGS.get(key, f"WHAACK! Switched to {key} skin! 🪿")
        self.say(greeting, duration_sec=4.5)

    def _toggle_doom(self):
        new = not self.cfg.get("doomscroll_enabled", True)
        self.cfg.set("doomscroll_enabled", new)
        self._update_monitor_settings(enabled=new)
        self.say(f"Doomscroll guard {'enabled 👀' if new else 'disabled.'}", duration_sec=3.5)
        self.update()

    def _settings(self):
        dlg = SettingsDialog(self.cfg, self)
        dlg.settings_applied.connect(self._apply_settings)
        dlg.exec()

    def _show_about(self):
        AboutDialog(self).exec()

    def _check_updates(self):
        if self._update_worker is not None and self._update_worker.isRunning():
            return
        self.say("Checking GitHub for a newer goose... 🔎", duration_sec=3.0)
        worker = UpdateCheckWorker(parent=None)
        self._update_worker = worker
        worker.result.connect(self._on_update_result)
        worker.start()

    def _on_update_result(self, ok: bool, message: str, url: str):
        parent = self if self.isVisible() else None
        box = QMessageBox(parent)
        box.setWindowTitle(f"{APP_NAME} — Updates")
        box.setText(message)
        box.setIcon(QMessageBox.Icon.Information if ok else QMessageBox.Icon.Warning)
        open_btn = None
        if url:
            open_btn = box.addButton("Open Releases Page", QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Ok)
        box.exec()
        if open_btn is not None and box.clickedButton() is open_btn:
            QDesktopServices.openUrl(QUrl(url))

    def _apply_settings(self):
        new_skin = self.cfg.get("goose_skin", "classic")
        old_skin = self.painter_engine.skin_key
        self.painter_engine.set_theme(new_skin)
        if new_skin != old_skin:
            greeting = SKIN_SWITCH_GREETINGS.get(new_skin, f"WHAACK! Switched to {new_skin}! 🪿")
            self.say(greeting, duration_sec=4.5)

        old_pack = SoundFX.sound_pack
        SoundFX.configure(
            bool(self.cfg.get("sound_enabled", True)),
            float(self.cfg.get("sound_volume", 0.7)),
            self.cfg.get("sound_pack", "default"),
        )
        if SoundFX.sound_pack != old_pack:
            SoundBank.preload_async()
            QTimer.singleShot(0, SoundBank.warm_up)
        self._update_monitor_settings()
        self._update_ai_timer()

        self._apply_scale_layout()
        if self.isVisible() and not self._is_dragging:
            self._anchor(preserve_x=self.x())

        pause_fullscreen = bool(self.cfg.get("pause_in_fullscreen", True))
        if pause_fullscreen and self._fullscreen_active and self.isVisible() and not self._hidden_by_user:
            self._hidden_for_fullscreen = True
            self.hide()
        elif not pause_fullscreen and self._hidden_for_fullscreen:
            self._hidden_for_fullscreen = False
            if not self._hidden_by_user:
                self.show()
        self._apply_pause_state()

        topmost = bool(self.cfg.get("always_on_top", True))
        cur_top = bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        if cur_top != topmost:
            was_visible = self.isVisible()
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, topmost)
            if was_visible and not self._is_paused():
                self.show()
        self.update()

    def _exit(self):
        self._cleanup()
        self.close()
        QGuiApplication.quit()

    # ------------------------------------------------------------------
    # PAINT
    # ------------------------------------------------------------------
    def _paint_guard_indicator(self, painter: QPainter):
        if self.monitor is None:
            return
        text = ""
        try:
            snoozed = self.monitor.is_snoozed()
        except Exception:
            snoozed = False
        if snoozed:
            text = f"Guard snoozed ({self.monitor.snooze_remaining_minutes()}m)"
        elif self._doomscroll_active:
            text = "GUARD ACTIVE"
        if not text:
            return
        painter.save()
        font = painter.font()
        font.setPointSize(8)
        font.setBold(True)
        painter.setFont(font)
        width = painter.fontMetrics().horizontalAdvance(text) + 16
        rect = QRectF(8.0, 6.0, float(width), 20.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(20, 22, 30, 205))
        painter.drawRoundedRect(rect, 9.0, 9.0)
        painter.setPen(QColor("#FFD23F"))
        painter.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), text)
        painter.restore()

    def paintEvent(self, event):
        painter = QPainter(self)
        goose_rect = QRectF(
            (self.width() - 150.0) / 2.0,
            self.height() - 145.0,
            150.0,
            145.0
        )
        draw_chair = self.cfg.get("chair_enabled", True)
        try:
            scale = max(0.8, min(1.4, float(self.cfg.get("goose_scale", 1.0))))
        except (TypeError, ValueError):
            scale = 1.0
        painter.save()
        painter.translate(goose_rect.center())
        painter.scale(scale, scale)
        painter.translate(-goose_rect.center())
        self.painter_engine.paint(painter, goose_rect, draw_chair=draw_chair)
        painter.restore()
        self._paint_guard_indicator(painter)
