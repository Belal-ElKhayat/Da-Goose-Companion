"""Main Companion Window — Da Goose Companion.
Features:
- Windows System Tray Integration (Hidden Icons Area ^) with QSystemTrayIcon (with right-click fallback)
- Doomscroll Guard with opt-in Boss Chase rampage mini-game (Angry WHAACK every 20s, gets off chair, run to click-close)
- 5 Chaos Modes: Goose Heist, Maximum Goose Overdrive, Gosling Parade, Honk Bomb, Goose DJ
- 11 Customizable Skins and 22 Procedural Idle Animations
- Multi-monitor / taskbar-edge aware anchoring, fullscreen & lock/suspend pause, DPAPI-protected AI peeks
"""

import logging
import math
import os
import random
import time

from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer, QUrl
from PyQt6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QCursor,
    QDesktopServices,
    QGuiApplication,
    QIcon,
    QImage,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRegion,
)
from PyQt6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon, QWidget

from . import APP_NAME, __version__
from .achievements import (
    check_and_award_first_honk,
    check_and_award_nap,
    set_achievement_unlocked_callback,
)
from .ai_worker import GeminiScreenPeekWorker, capture_desktop_thumbnail
from .config_manager import ConfigManager
from .constants import AI_CONSENT_VERSION
from .dialogs import AboutDialog
from .goose_painter import SKINS, GoosePainter
from .logging_setup import open_log_folder
from .roaming import (
    RAMPAGE_SPEED,
    RETURN_SPEED,
    SPRINT_SPEED,
    STEAL_SPEED,
    RoamMachine,
    RoamState,
    RoamTrack,
    RoamTrigger,
    activity_interval_range,
    advance_toward,
    bounds_for_mode,
    choose_steal_target,
    compute_roam_track,
    facing_for_delta,
    point_in_any_rect,
    walk_speed,
)
from .settings_dialog import SettingsDialog
from .sound_bank import SoundBank
from .sound_effects import SoundFX
from .speech_bubble import SpeechBubble
from .updater import UpdateCheckWorker
from .win_utils import (
    IS_WINDOWS,
    ClickThroughFilter,
    SystemEventFilter,
    TaskbarInfo,
    get_taskbar_info,
)
from .window_monitor import ForegroundInfo, WindowMonitorWorker

log = logging.getLogger("da_goose.window")

# Overlay geometry in design units (scaled by goose_scale when painting).
DESIGN_GOOSE_RECT = QRectF(85.0, 125.0, 150.0, 145.0)
DESIGN_GROUND_X = 160.0
DESIGN_GROUND_Y = 266.0
BUBBLE_W = 300
BUBBLE_H = 130

ROAM_QUIPS = [
    "Just stretching my webbed feet. Honk!",
    "Taskbar patrol! Everything looks suspiciously tidy.",
    "Waddle waddle... oh, hi human! 🪿",
    "Checking the perimeter for stray breadcrumbs.",
    "A brisk stroll along the taskbar. Very aerodynamic.",
]

SPRINT_QUIPS = [
    "ZOOM! Goose sprint mode engaged! 💨",
    "WHEEEEE! Watch the feathers fly!",
    "Cardio honk! WHAACK!",
]

STEAL_TAUNTS = [
    "Nyeh heh heh! Your {item} is mine now! 🪿",
    "Can't catch me! I've got your {item}!",
    "Finders keepers, human! This {item} is evidence now.",
    "*shakes {item} triumphantly* WHAACK!",
]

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
    """Generates an in-memory 64x64 polished goose icon for tray/menus."""
    img = QImage(64, 64, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(0, 0, 0, 0))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    # Warm rounded badge with subtle vertical gradient and inner highlight
    bg = QLinearGradient(0, 3, 0, 61)
    bg.setColorAt(0.0, QColor("#FFC15E"))
    bg.setColorAt(1.0, QColor("#F08A24"))
    p.setPen(QPen(QColor("#9A4E0A"), 2.0))
    p.setBrush(QBrush(bg))
    p.drawEllipse(QRectF(3, 3, 58, 58))
    p.setPen(QPen(QColor(255, 255, 255, 90), 1.4))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QRectF(7, 7, 50, 50))

    # Soft contact/drop shadow behind the goose head
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 35))
    p.drawEllipse(QRectF(15, 16, 34, 35))

    # Classic long-necked goose silhouette
    outline = QPen(QColor("#2B3440"), 2.2)
    outline.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(outline)
    p.setBrush(QBrush(QColor("#FFFFFF")))
    body = QPainterPath()
    body.moveTo(16.0, 54.0)
    body.cubicTo(17.0, 44.0, 23.0, 40.0, 24.0, 30.0)
    body.cubicTo(23.0, 19.0, 29.0, 12.0, 39.0, 12.0)
    body.cubicTo(49.0, 12.0, 53.0, 22.0, 47.0, 30.0)
    body.cubicTo(43.0, 36.0, 37.0, 34.0, 35.0, 40.0)
    body.cubicTo(34.0, 46.0, 34.0, 51.0, 34.0, 54.0)
    body.closeSubpath()
    p.drawPath(body)

    # Cheek blush
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 170, 166, 150))
    p.drawEllipse(QRectF(27, 27, 9, 5))

    # Orange bill with highlight + smiling crease
    bill = QPainterPath()
    bill.moveTo(44.0, 22.5)
    bill.cubicTo(52.0, 21.5, 58.5, 24.5, 59.0, 28.0)
    bill.cubicTo(57.0, 32.0, 50.0, 32.5, 43.5, 30.5)
    bill.closeSubpath()
    p.setPen(QPen(QColor("#8C3B08"), 1.6))
    p.setBrush(QBrush(QColor("#F97316")))
    p.drawPath(bill)
    p.setPen(QPen(QColor(255, 255, 255, 130), 1.2))
    p.drawLine(QPointF(48.5, 25.2), QPointF(55.0, 26.0))

    # Beady eye with catchlight
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(QColor("#111827")))
    p.drawEllipse(QRectF(36.5, 19.5, 5.6, 5.6))
    p.setBrush(QBrush(QColor("#FFFFFF")))
    p.drawEllipse(QRectF(37.6, 20.4, 2.0, 2.0))
    # Tiny brow for personality
    p.setPen(QPen(QColor("#2B3440"), 1.4))
    p.drawLine(QPointF(36.0, 17.5), QPointF(41.5, 17.0))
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

        # Borderless, translucent, always-on-top full-monitor overlay.  Empty
        # areas are click-through via ClickThroughFilter; WindowDoesNotAcceptFocus
        # keeps keyboard focus on whatever the user is actually working on.
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        if self.cfg.get("always_on_top", True):
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowTitle(APP_NAME)

        # Master Vector Painter Engine
        self.painter_engine = GoosePainter(skin_key=self.cfg.get("goose_skin", "classic"))
        self.painter_engine.on_idle_action_started = self._on_idle_action_speech
        self.painter_engine.seasonal_enabled = bool(self.cfg.get("seasonal_enabled", True))

        # Speech bubble
        self.speech_bubble = SpeechBubble(self)
        self.speech_bubble.set_theme(self.cfg.get("bubble_theme", "dark"))
        self.speech_bubble.setGeometry(10, 10, BUBBLE_W, BUBBLE_H)
        self.speech_bubble.text_typing_finished.connect(self._on_speech_finished)
        self.speech_bubble.bubble_dismissed.connect(self._on_bubble_dismissed)

        # Full-work-area transparent overlay state.  The overlay covers the
        # current monitor; empty areas are click-through via ClickThroughFilter.
        self._scale = 1.0
        self._stage_w = 320
        self._stage_h = 270
        self._home_local = QPointF(0.0, 0.0)
        self._track: RoamTrack | None = None
        self._screen = None
        self._taskbar: TaskbarInfo | None = None
        self._anchoring = False
        self._click_filter: ClickThroughFilter | None = None
        self._last_anchor_offscreen = False
        self._last_mask_key: tuple[tuple[int, int, int, int], ...] | None = None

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

        # Roaming state machine & navigation
        self._roam = RoamMachine()
        self._roam_x = 0.0
        self._roam_target_x = 0.0
        self._roam_pause_until = 0.0
        self._next_roam_time = time.time() + 25.0
        self._steal_target_x = 0.0
        self._theft_pause_until = 0.0
        self._chase_target_x = 0.0
        self._chase_target_info: ForegroundInfo | None = None
        self._chase_attack_started = 0.0
        self._last_peck_honk = 0.0
        self._last_anim_tick = time.time()
        self._pending_nap = False

        # Doomscroll Escalation & Rampage Chase State
        self._doomscroll_active = False
        self._doomscroll_start_time = 0.0
        self._doomscroll_last_warning_time = 0.0
        self._doomscroll_target_site = ""
        self._rampage_active = False
        self._rampage_start_time = 0.0
        self._rampage_close_attempted = False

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

        # Achievements toast callback — show tray notifications when milestones are hit

        def _on_achievement(name: str, desc: str) -> None:
            if not (self.cfg.get("tray_notifications", False) and QSystemTrayIcon.supportsMessages() and self.tray_icon is not None):
                return
            try:
                self.tray_icon.showMessage(
                    "Achievement Unlocked!",
                    f"{name}: {desc}",
                    QSystemTrayIcon.MessageIcon.Information,
                    4000,
                )
            except Exception:
                pass

        set_achievement_unlocked_callback(_on_achievement)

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
        self._install_click_through()
        self._schedule_next_roam()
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
            self._reanchor_here()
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
        check_and_award_first_honk()
        self.say(f"WHAACK! {skin_name} is on duty on your taskbar!", duration_sec=5.0)

    def _current_screen(self, *, prefer_cursor: bool = False):
        if prefer_cursor:
            screen = QGuiApplication.screenAt(QCursor.pos())
            if screen is not None:
                return screen
        if self._screen is not None:
            try:
                if self._screen in QGuiApplication.screens():
                    return self._screen
            except Exception:
                log.debug("Could not enumerate screens", exc_info=True)
        probe = self.mapToGlobal(
            QPoint(
                int(round(self._home_local.x() + self._stage_w / 2.0)),
                int(round(self._home_local.y() + self._stage_h / 2.0)),
            )
        )
        screen = QGuiApplication.screenAt(probe)
        if screen is not None:
            return screen
        screen = QGuiApplication.screenAt(self.geometry().center())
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

    def _reanchor_here(self, *, prefer_cursor: bool = False):
        """Re-fit the overlay while keeping the home stage at its current x."""
        prev_left = self._home_screen_x() if self._track is not None else None
        self._anchor(preserve_x=prev_left, prefer_cursor=prefer_cursor)

    def _on_screen_changed(self):
        if self._anchoring or self._is_dragging:
            return
        self._reanchor_here()
        self._recover_after_layout_change()

    def _stage_scale(self) -> float:
        try:
            return max(0.8, min(1.4, float(self.cfg.get("goose_scale", 1.0))))
        except (TypeError, ValueError):
            return 1.0

    def _stage_size(self) -> tuple[int, int]:
        scale = self._stage_scale()
        return max(240, int(round(320 * scale))), max(200, int(round(270 * scale)))

    def _home_screen_x(self) -> int:
        return int(round(self.x() + self._home_local.x()))

    def _apply_scale_layout(self):
        """Update the virtual stage size and re-anchor without resizing the overlay."""
        prev_left = self._home_screen_x() if self._track is not None else None
        self._scale = self._stage_scale()
        self._stage_w, self._stage_h = self._stage_size()
        if self._track is not None:
            self._anchor(preserve_x=prev_left)
        else:
            self._position_bubble()
            self._refresh_hit_mask()
            self.update()

    def _roaming_mode(self) -> str:
        mode = str(self.cfg.get("roaming_mode", "near") or "near").strip().lower()
        return mode if mode in ("off", "near", "whole") else "near"

    def _roaming_activity(self) -> int:
        try:
            return max(0, min(100, int(self.cfg.get("roaming_activity", 65))))
        except (TypeError, ValueError):
            return 65

    def _anchor(self, preserve_x: int | None = None, *, prefer_cursor: bool = False):
        """Fit the overlay to the current monitor and anchor the home chair."""
        screen = self._current_screen(prefer_cursor=prefer_cursor)
        if not screen:
            return

        if preserve_x is not None:
            saved_x: int | None = int(preserve_x)
        else:
            saved = self.cfg.get("last_x_position")
            try:
                saved_x = int(saved) if saved is not None else None
            except (TypeError, ValueError):
                saved_x = None
        self._apply_track(screen, saved_x, refresh_taskbar=True)

    def _apply_track(
        self,
        screen,
        stage_x: int | None,
        *,
        refresh_taskbar: bool = False,
    ) -> bool:
        """Cover ``screen`` with the overlay and place the home stage at ``stage_x``.

        Returns True when an off-chair goose or its target was outside the new
        work area before being clamped (used to send it home after a monitor or
        resolution change).
        """
        geo = screen.geometry()
        avail = screen.availableGeometry()
        if refresh_taskbar or self._taskbar is None or screen != self._screen:
            taskbar = get_taskbar_info()
        else:
            taskbar = self._taskbar
        self._scale = self._stage_scale()
        self._stage_w, self._stage_h = self._stage_size()

        track = compute_roam_track(
            geo.x(),
            geo.y(),
            avail.x(),
            avail.y(),
            avail.x() + avail.width(),
            avail.y() + avail.height(),
            self._stage_w,
            self._stage_h,
            taskbar,
            stage_x,
            self._roaming_mode(),
        )
        self._screen = screen
        self._taskbar = taskbar
        self._track = track
        self._anchoring = True
        try:
            if self.geometry() != geo:
                self.setGeometry(geo)
        finally:
            self._anchoring = False
        self._home_local = QPointF(
            float(track.stage_left - geo.x()), float(track.stage_top - geo.y())
        )
        self._target_x = float(track.stage_left)

        was_outside = False
        if self._roam.off_chair:
            lo = min(track.work_min_x, track.home_x)
            hi = max(track.work_max_x, track.home_x)
            probes = [self._roam_x, self._roam_target_x]
            if self._roam.state == RoamState.CARRYING:
                probes.append(self._steal_target_x)
            if self._roam.state in (RoamState.RUNNING, RoamState.CHASING):
                probes.append(self._chase_target_x)
            for value in probes:
                if value < lo or value > hi or value < geo.left() or value > geo.right():
                    was_outside = True
                    break
            self._roam_x = self._clamp_roam_x(self._roam_x)
            self._roam_target_x = self._clamp_roam_x(self._roam_target_x)
            self._chase_target_x = self._clamp_roam_x(self._chase_target_x)
            self._steal_target_x = self._clamp_roam_x(self._steal_target_x)
        self._last_anchor_offscreen = was_outside
        self._sync_painter_offset()
        self._position_bubble()
        self._refresh_hit_mask()
        self.update()
        return was_outside

    # ------------------------------------------------------------------
    # CLICK-THROUGH OVERLAY
    # ------------------------------------------------------------------
    def _install_click_through(self):
        self._click_filter = None
        app = QApplication.instance()
        if app is not None and IS_WINDOWS:
            try:
                event_filter = ClickThroughFilter(self)
                app.installNativeEventFilter(event_filter)
                self._click_filter = event_filter
            except Exception:
                log.exception("Could not install click-through filter; using a window mask fallback")
        self._refresh_hit_mask()

    def _remove_click_through(self):
        if self._click_filter is None:
            return
        app = QApplication.instance()
        if app is not None:
            try:
                app.removeNativeEventFilter(self._click_filter)
            except Exception:
                log.debug("Could not remove click-through filter", exc_info=True)
        self._click_filter = None

    def _home_ground_local(self) -> tuple[float, float]:
        s = self._scale
        return (
            self._home_local.x() + DESIGN_GROUND_X * s,
            self._home_local.y() + DESIGN_GROUND_Y * s,
        )

    def _home_hit_rect_local(self) -> tuple[float, float, float, float]:
        s = self._scale
        gx, gy = self._home_ground_local()
        return (gx - 60.0 * s, gy - 195.0 * s, 130.0 * s, 220.0 * s)

    def _is_home_hit_local(self, x: float, y: float) -> bool:
        return point_in_any_rect(x, y, [self._home_hit_rect_local()])

    def _guard_badge_text(self) -> str:
        if self.monitor is None:
            return ""
        try:
            snoozed = self.monitor.is_snoozed()
        except Exception:
            snoozed = False
        if snoozed:
            try:
                mins = self.monitor.snooze_remaining_minutes()
            except Exception:
                mins = 0
            return f"Guard snoozed ({mins}m)"
        if self._doomscroll_active:
            return "GUARD ACTIVE"
        return ""

    def _hit_rects(self) -> list[tuple[float, float, float, float]]:
        """Overlay-local rectangles that are painted / receive mouse input.

        These rectangles drive the window mask, which is also what makes the
        rest of the full-monitor overlay reliably click-through to other
        processes on Windows.  Keep them padded around every painted element
        (home stage, roaming goose, bubble shadow, guard badge) so nothing is
        clipped.
        """
        s = self._scale
        pe = self.painter_engine
        rects: list[tuple[float, float, float, float]] = []
        # Home stage (chair + seated goose).  Keep a tight rect normally and
        # widen it while wide props/animations (goslings, sneeze, crumbs, ...)
        # are on screen so the mask never clips painted pixels.
        hx, hy = self._home_local.x(), self._home_local.y()
        wide = bool(
            pe.current_idle_action
            or pe.goslings_active
            or pe.honk_bomb_active
            or pe.is_super_rage
            or pe.is_dj_mode
            or pe.active_crumbs
        )
        if wide:
            rects.append((hx + 6.0 * s, hy + 42.0 * s, 314.0 * s, 252.0 * s))
        else:
            rects.append((hx + 95.0 * s, hy + 55.0 * s, 155.0 * s, 231.0 * s))
        # Off-chair/sprinting goose (measured: runs reach ~109 design units
        # either side of the ground point and 15 below it, incl. stolen item).
        if self._roam.off_chair:
            gx, gy = self._goose_ground_local()
            rects.append((gx - 118.0 * s, gy - 162.0 * s, 262.0 * s, 196.0 * s))
        # Maximum Overdrive draws laser eyes far to the goose's right.
        if pe.is_super_rage:
            gx, gy = self._goose_ground_local()
            rects.append((gx - 70.0 * s, gy - 155.0 * s, 600.0 * s, 195.0 * s))
        if self.speech_bubble.is_bubble_visible:
            g = self.speech_bubble.geometry()
            rects.append(
                (
                    float(g.x() - 8),
                    float(g.y() - 8),
                    float(g.width() + 16),
                    float(g.height() + 16),
                )
            )
        if self._guard_badge_text():
            rects.append((2.0, 0.0, 260.0, 32.0))
        return rects

    def _is_hit_local(self, x: float, y: float) -> bool:
        return point_in_any_rect(x, y, self._hit_rects())

    def _is_hit_global(self, global_x: int, global_y: int) -> bool:
        """Used by ClickThroughFilter to decide if a screen point hits the goose."""
        local = self.mapFromGlobal(QPoint(int(global_x), int(global_y)))
        return self._is_hit_local(float(local.x()), float(local.y()))

    def _refresh_hit_mask(self):
        """Apply the click-through window mask, updating only when changed."""
        key_rects: list[tuple[int, int, int, int]] = []
        for rx, ry, rw, rh in self._hit_rects():
            x = int(math.floor(rx))
            y = int(math.floor(ry))
            w = max(1, int(math.ceil(rx + rw)) - x)
            h = max(1, int(math.ceil(ry + rh)) - y)
            key_rects.append((x, y, w, h))
        key = tuple(key_rects)
        if key == self._last_mask_key:
            return
        self._last_mask_key = key
        region = QRegion()
        for x, y, w, h in key_rects:
            region = region.united(QRegion(x, y, w, h))
        try:
            self.setMask(region)
        except Exception:
            log.debug("Could not apply click-through hit mask", exc_info=True)

    # ------------------------------------------------------------------
    # ROAMING NAVIGATION HELPERS
    # ------------------------------------------------------------------
    def _home_ground_x(self) -> float:
        if self._track is not None:
            return self._track.home_x
        return float(self.x() + self._home_local.x() + self._stage_w / 2.0)

    def _goose_ground_local(self) -> tuple[float, float]:
        gy = self._home_local.y() + DESIGN_GROUND_Y * self._scale
        if self._roam.off_chair:
            return self._roam_x - self.x(), gy
        return self._home_local.x() + DESIGN_GROUND_X * self._scale, gy

    def _clamp_roam_x(self, x: float) -> float:
        if self._track is None:
            return float(x)
        lo = min(self._track.work_min_x, self._track.home_x)
        hi = max(self._track.work_max_x, self._track.home_x)
        return max(lo, min(hi, float(x)))

    def _steal_bounds(self) -> tuple[float, float]:
        if self._track is None:
            home = self._home_ground_x()
            return home, home
        track = self._track
        mode = self._roaming_mode()
        if mode == "off":
            mode = "near"
        return bounds_for_mode(mode, track.home_x, track.work_min_x, track.work_max_x)

    def _sync_painter_offset(self):
        """Mirror the roaming position into the painter's off-chair offset."""
        pe = self.painter_engine
        pe.is_off_chair = self._roam.off_chair
        if not pe.is_off_chair:
            pe.goose_off_x = 0.0
            pe.goose_off_y = 0.0
            pe.is_pecking = False
            return
        scale = max(0.1, self._scale)
        pe.goose_off_x = (self._roam_x - self._home_ground_x()) / scale
        pe.goose_off_y = 0.0

    def _face_target(self, target_x: float):
        direction = facing_for_delta(target_x - self._roam_x)
        if direction:
            self.painter_engine.sprint_dir = direction

    def _schedule_next_roam(self, now: float | None = None):
        now = time.time() if now is None else now
        if self._roaming_mode() == "off" or self._roaming_activity() <= 0:
            self._next_roam_time = now + 9999.0
            return
        low, high = activity_interval_range(self._roaming_activity())
        self._next_roam_time = now + random.uniform(low, high)

    def _recover_after_layout_change(self):
        """Return a roaming goose home if a monitor/DPI change left it off-screen."""
        if not self._roam.off_chair or self._track is None:
            return
        off = self._last_anchor_offscreen
        track = self._track
        geo = self._screen.geometry() if self._screen is not None else None
        lo = min(track.work_min_x, track.home_x)
        hi = max(track.work_max_x, track.home_x)
        if self._roam_x < lo or self._roam_x > hi or self._roam_target_x < lo or self._roam_target_x > hi:
            off = True
        if geo is not None and (self._roam_x < geo.left() or self._roam_x > geo.right()):
            off = True
        if off:
            self._send_home(trigger=RoamTrigger.INTERRUPT, cancel_rampage=True)
        self._sync_painter_offset()
        self._refresh_hit_mask()

    def _position_bubble(self):
        """Keep the speech bubble tail pointing at the goose's head."""
        bubble = getattr(self, "speech_bubble", None)
        if bubble is None:
            return
        scale = self._scale
        bw = max(1, bubble.width())
        bh = max(1, bubble.height())
        gx, gy = self._goose_ground_local()
        if self.painter_engine.is_off_chair:
            facing = self.painter_engine.sprint_dir or 1.0
            head_x = gx + 26.0 * scale * facing
        else:
            head_x = gx + 16.0 * scale
        head_top = gy - 122.0 * scale
        tip_x = head_x
        tip_y = head_top - 8.0
        # Tail tip is drawn at (60% width, height - 4).
        x = int(round(tip_x - 0.6 * bw))
        y = int(round(tip_y - (bh - 4)))
        max_x = max(8, self.width() - bw - 8)
        max_y = max(8, self.height() - bh - 8)
        x = max(8, min(max_x, x))
        y = max(8, min(max_y, y))
        target = QRect(x, y, bw, bh)
        if bubble.geometry() != target:
            bubble.setGeometry(target)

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
            self._reanchor_here()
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
                    self._reanchor_here()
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
        dt = max(0.01, min(0.12, now - self._last_anim_tick))
        self._last_anim_tick = now

        # Inactivity sleep check (only while sitting on the chair)
        if (
            self._roam.state == RoamState.HOME_ON_CHAIR
            and not self._manually_sleeping
            and self.painter_engine.expression not in ("talking", "judging")
            and now - self._last_interaction > self._sleep_threshold
            and self.painter_engine.expression != "sleeping"
        ):
            self.painter_engine.set_expression("sleeping")
            self._roam.trigger(RoamTrigger.NAP)

        # Slow the render loop while sleeping (idle performance), full speed when awake.
        sleeping = self._roam.state == RoamState.SLEEPING or self.painter_engine.expression == "sleeping"
        desired_interval = 90 if sleeping else 28
        if self.anim_timer.interval() != desired_interval:
            self.anim_timer.setInterval(desired_interval)

        # Smooth tilt angle decay back to 0
        if not self._is_dragging and abs(self.painter_engine.tilt_angle) > 0.1:
            self.painter_engine.tilt_angle *= 0.88

        self._update_doomscroll(now)
        self._step_roaming(now, dt)
        self._sync_painter_offset()
        if self.speech_bubble.is_bubble_visible:
            self._position_bubble()
        self._refresh_hit_mask()

        self.painter_engine.update_animation(dt=dt)
        self.update()

    # ------------------------------------------------------------------
    # DOOMSCROLL ESCALATION & RAMPAGE CHASE
    # ------------------------------------------------------------------
    def _rampage_delay_secs(self) -> float:
        try:
            return max(10.0, float(self.cfg.get("doomscroll_rampage_delay_seconds", 60)))
        except (TypeError, ValueError):
            return 60.0

    def _boss_chase_enabled(self) -> bool:
        return bool(self.cfg.get("doomscroll_boss_chase_enabled", False))

    def _close_windows_allowed(self) -> bool:
        return bool(self.cfg.get("allow_window_close", False))

    def _pester_duration_secs(self) -> float:
        return 4.5 if self._close_windows_allowed() else 6.5

    def _update_doomscroll(self, now: float):
        if not self._doomscroll_active:
            return
        elapsed = now - self._doomscroll_start_time
        boss_chase = self._boss_chase_enabled()
        rampage_delay = self._rampage_delay_secs()

        if boss_chase and elapsed >= rampage_delay:
            if not self._rampage_active:
                self._begin_rampage(now)
            return

        # Phase 1: Angry "WHAACK! WACK!" every 20 seconds
        if now - self._doomscroll_last_warning_time >= 20.0:
            self._doomscroll_last_warning_time = now
            SoundFX.play_scold()
            self.painter_engine.spin_chair(30.0)
            if boss_chase:
                remaining_secs = max(0, int(rampage_delay - elapsed))
                message = (
                    f"WHAACK WACK! Doomscrolling {self._doomscroll_target_site}! "
                    f"{remaining_secs}s before I get off this chair! 🪿"
                )
            else:
                message = (
                    f"WHAACK WACK! Doomscrolling {self._doomscroll_target_site}! "
                    f"Close that tab before I lose my patience! 🪿"
                )
            self.say(message, duration_sec=7.0)

    def _rampage_target_x(self) -> float:
        info = self._chase_target_info
        if info is not None and info.has_rect:
            cx = (float(info.left) + float(info.right)) / 2.0
        else:
            cx = self._home_ground_x() + 220.0
        return self._clamp_roam_x(cx)

    def _begin_rampage(self, now: float) -> bool:
        state = self._roam.state
        if state in (RoamState.CARRYING, RoamState.CHASING):
            return False
        if state == RoamState.SLEEPING:
            self._manually_sleeping = False
            self.painter_engine.set_expression("idle")
            self._roam.trigger(RoamTrigger.WAKE)
            state = self._roam.state
        if state == RoamState.HOME_ON_CHAIR:
            if self._roam.trigger(RoamTrigger.START_CHASE) != RoamState.RUNNING:
                return False
            self._roam_x = self._home_ground_x()
        elif state in (RoamState.WALKING, RoamState.RETURNING):
            if self._roam.trigger(RoamTrigger.START_CHASE) != RoamState.RUNNING:
                return False
        elif state != RoamState.RUNNING:
            return False
        self._rampage_active = True
        self._rampage_start_time = now
        self._rampage_close_attempted = False
        self._chase_attack_started = 0.0
        self._last_peck_honk = 0.0
        self._chase_target_x = self._rampage_target_x()
        self._roam_target_x = self._chase_target_x
        self._roam_pause_until = 0.0
        self._theft_pause_until = 0.0
        self.painter_engine.is_pecking = False
        self._face_target(self._chase_target_x)
        self._sync_painter_offset()
        SoundFX.play_scold()
        self.say("THAT'S IT! GETTING OFF THE CHAIR! CLICK ME TO STOP ME! 🪿💨", duration_sec=8.0)
        self._notify(
            "GOOSE RAMPAGE! 🪿",
            "Da Goose hopped off the chair to chase your doomscroll window! Catch it!",
            QSystemTrayIcon.MessageIcon.Warning,
            4000,
        )
        return True

    # ------------------------------------------------------------------
    # ROAMING UPDATE LOOP
    # ------------------------------------------------------------------
    def _can_start_wander(self, now: float) -> bool:
        if self._roaming_mode() == "off" or self._roaming_activity() <= 0:
            return False
        if self._rampage_active or self._doomscroll_active or self._is_dragging:
            return False
        if self.painter_engine.expression != "idle":
            return False
        if self.speech_bubble.is_bubble_visible:
            return False
        return now >= self._next_roam_time

    def _start_wander(self, now: float):
        if self._track is None:
            self._schedule_next_roam(now)
            return
        home = self._home_ground_x()
        low, high = self._track.min_x, self._track.max_x
        if high - low < 40.0:
            self._schedule_next_roam(now)
            return
        sides: list[tuple[float, float]] = []
        if home - low >= 50.0:
            sides.append((low, home - 50.0))
        if high - home >= 50.0:
            sides.append((home + 50.0, high))
        if not sides:
            self._schedule_next_roam(now)
            return
        a, b = random.choice(sides)
        target = random.uniform(a, b)
        sprint = random.random() < 0.18
        trigger = RoamTrigger.SPRINT if sprint else RoamTrigger.WANDER
        if self._roam.trigger(trigger) not in (RoamState.RUNNING, RoamState.WALKING):
            self._schedule_next_roam(now)
            return
        self._roam_x = home
        self._roam_target_x = target
        self._roam_pause_until = 0.0
        self.painter_engine.is_pecking = False
        self._face_target(target)
        self._sync_painter_offset()

    def _arrive_home(self):
        if self._roam.state == RoamState.RETURNING:
            self._roam.trigger(RoamTrigger.ARRIVE_HOME)
        self._rampage_active = False
        self._rampage_close_attempted = False
        self.painter_engine.is_pecking = False
        self._roam_x = self._home_ground_x()
        self._roam_target_x = self._roam_x
        self._roam_pause_until = 0.0
        self._theft_pause_until = 0.0
        self._sync_painter_offset()
        if self._pending_nap:
            self._pending_nap = False
            self._nap()
            return
        self._schedule_next_roam()
        if self.painter_engine.stolen_item is not None and not self.speech_bubble.is_bubble_visible:
            item = self.painter_engine.stolen_item
            self.say(
                f"Home sweet chair! Your {item} stays with me... click me to get it back! 🪿",
                duration_sec=4.5,
            )

    def _clear_rampage(self, *, clear_doomscroll: bool = True):
        """Drop rampage attack flags without touching the roaming state."""
        self._rampage_active = False
        self._rampage_close_attempted = False
        self.painter_engine.is_pecking = False
        if clear_doomscroll:
            self._doomscroll_active = False
            self._chase_target_info = None

    def _send_home(self, *, trigger: RoamTrigger = RoamTrigger.INTERRUPT, cancel_rampage: bool = True) -> bool:
        """Route an off-chair goose back to the chair through RETURNING."""
        if cancel_rampage:
            had_rampage = self._rampage_active
            self._clear_rampage(clear_doomscroll=had_rampage)
        if not self._roam.off_chair:
            return False
        self._roam.trigger(trigger)
        if self._roam.off_chair and self._roam.state != RoamState.RETURNING:
            self._roam.trigger(RoamTrigger.INTERRUPT)
        self._roam_target_x = self._home_ground_x()
        self._roam_pause_until = 0.0
        self._theft_pause_until = 0.0
        self.painter_engine.is_pecking = False
        self._sync_painter_offset()
        return self._roam.state == RoamState.RETURNING

    def _end_rampage(self):
        was_state = self._roam.state
        self._clear_rampage(clear_doomscroll=True)
        if was_state in (RoamState.RUNNING, RoamState.CHASING):
            self._send_home(cancel_rampage=False)
        if self.painter_engine.expression == "judging":
            self.painter_engine.set_expression("idle")
        self._roam_pause_until = 0.0
        self._theft_pause_until = 0.0
        self._sync_painter_offset()

    def _step_chasing(self, now: float, dt: float):
        self.painter_engine.is_pecking = True
        scale = max(0.1, self._scale)
        jitter = math.sin(now * 17.0) * 9.0 * scale
        self._roam_x = self._clamp_roam_x(self._chase_target_x + jitter)
        self.painter_engine.run_cycle += dt * 20.0
        if now - self._last_peck_honk >= 1.5:
            self._last_peck_honk = now
            if random.random() < 0.5:
                SoundFX.play_rampage()
            else:
                SoundFX.play_scold()
        if (
            self._close_windows_allowed()
            and not self._rampage_close_attempted
            and now - self._chase_attack_started >= 1.2
        ):
            self._rampage_close_attempted = True
            closed = False
            if self.monitor is not None:
                try:
                    closed = bool(self.monitor.close_active_window())
                except Exception:
                    log.debug("Could not close distraction window", exc_info=True)
                    closed = False
            if closed:
                self.painter_engine.is_pecking = False
                self.say("TOO SLOW! Window closed! You can stop me next time! 🪿", duration_sec=6.0)
                self._end_rampage()
                return
        if now - self._chase_attack_started >= self._pester_duration_secs():
            self.painter_engine.is_pecking = False
            if not self._close_windows_allowed():
                self.say("HMPH! I can't close it unless you allow me! Close that tab yourself! 🪿", duration_sec=6.0)
            elif self._rampage_close_attempted:
                self.say("Hmph! That window refused to close! You deal with it, human! 🪿", duration_sec=5.0)
            self._end_rampage()

    def _step_roaming(self, now: float, dt: float):
        """Advance the roaming state machine by ``dt`` seconds."""
        state = self._roam.state
        if state == RoamState.HOME_ON_CHAIR:
            if not self._manually_sleeping and self._can_start_wander(now):
                self._start_wander(now)
            return
        if state == RoamState.SLEEPING:
            return

        if state == RoamState.RUNNING and self._rampage_active:
            self.painter_engine.is_pecking = False
            target = self._chase_target_x
            new_x, arrived = advance_toward(self._roam_x, target, RAMPAGE_SPEED * dt)
            self._face_target(target)
            self._roam_x = self._clamp_roam_x(new_x)
            if arrived:
                if self._roam.trigger(RoamTrigger.BEGIN_ATTACK) == RoamState.CHASING:
                    self._chase_attack_started = now
                    self._last_peck_honk = now
                    self.painter_engine.is_pecking = True
                    SoundFX.play_rampage()
                    if self._close_windows_allowed():
                        self.say("WHAACK! I'M COMING FOR THAT WINDOW! 🪿💢", duration_sec=4.0)
                    else:
                        self.say("WHAACK! PECK PECK PECK! (I can't close it unless you allow me!) 🪿", duration_sec=5.0)
            return

        if state in (RoamState.WALKING, RoamState.RUNNING):
            self.painter_engine.is_pecking = False
            if self._roam_pause_until > 0.0:
                if now < self._roam_pause_until:
                    return
                self._roam_pause_until = 0.0
                self._roam.trigger(RoamTrigger.START_RETURN)
                self._roam_target_x = self._home_ground_x()
                return
            speed = SPRINT_SPEED if state == RoamState.RUNNING else walk_speed(self._roaming_activity())
            target = self._roam_target_x
            new_x, arrived = advance_toward(self._roam_x, target, speed * dt)
            self._face_target(target)
            self._roam_x = self._clamp_roam_x(new_x)
            if arrived:
                pause_high = 2.2 if state == RoamState.RUNNING else 3.8
                self._roam_pause_until = now + random.uniform(1.0, pause_high)
                if not self.speech_bubble.is_bubble_visible and random.random() < 0.45:
                    pool = SPRINT_QUIPS if state == RoamState.RUNNING else ROAM_QUIPS
                    self.say(random.choice(pool), duration_sec=3.5)
            return

        if state == RoamState.CARRYING:
            self.painter_engine.is_pecking = False
            if self._theft_pause_until > 0.0:
                if now < self._theft_pause_until:
                    return
                self._theft_pause_until = 0.0
                self._roam.trigger(RoamTrigger.START_RETURN)
                self._roam_target_x = self._home_ground_x()
                return
            target = self._steal_target_x
            new_x, arrived = advance_toward(self._roam_x, target, STEAL_SPEED * dt)
            self._face_target(target)
            self._roam_x = self._clamp_roam_x(new_x)
            if arrived:
                self._theft_pause_until = now + random.uniform(2.2, 3.4)
                if not self.speech_bubble.is_bubble_visible:
                    item = self.painter_engine.stolen_item or "treasure"
                    self.say(random.choice(STEAL_TAUNTS).format(item=item), duration_sec=4.0)
            return

        if state == RoamState.CHASING:
            self._step_chasing(now, dt)
            return

        if state == RoamState.RETURNING:
            self.painter_engine.is_pecking = False
            target = self._home_ground_x()
            speed = RETURN_SPEED if self.painter_engine.stolen_item is None else RETURN_SPEED * 0.85
            new_x, arrived = advance_toward(self._roam_x, target, speed * dt)
            self._face_target(target)
            self._roam_x = self._clamp_roam_x(new_x)
            if arrived or abs(self._roam_x - target) < 0.75:
                self._arrive_home()

    def _move_home_stage_x(self, tx_screen: float):
        """Slide the chair/home anchor horizontally on the current screen."""
        screen = self._screen or self._current_screen()
        if screen is None:
            return
        self._apply_track(screen, int(round(tx_screen)))

    def _physics_tick(self):
        if self._is_paused() or self._is_dragging or abs(self._vel_x) < 0.2:
            return
        screen = self._screen or self._current_screen()
        if not screen:
            return
        avail = screen.availableGeometry()
        min_x = float(avail.left())
        max_x = float(max(avail.left(), avail.right() - self._stage_w))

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

        self._move_home_stage_x(self._target_x)
        self._position_bubble()
        self._refresh_hit_mask()
        self.cfg.set("last_x_position", int(round(self._target_x)), auto_save=False)

    # ------------------------------------------------------------------
    # MOUSE EVENTS & TACKLE MECHANIC
    # ------------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent | None):
        if event is None:
            return
        if event.button() == Qt.MouseButton.LeftButton:
            now = time.time()
            self._touch()
            gp = event.globalPosition().toPoint()
            local = self.mapFromGlobal(gp)

            # TACKLE MINI-GAME: If goose is rampaging off chair, clicking tackles it!
            if self._rampage_active:
                self._tackle_goose()
                event.accept()
                return

            # Goose Heist: click goose to take back stolen item!
            if self.painter_engine.stolen_item is not None:
                self._retrieve_stolen_item()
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

            # A roaming goose cannot be dragged: poking it just gets a reaction.
            if self._roam.off_chair:
                SoundFX.play_random_whaack()
                if not self.speech_bubble.is_bubble_visible:
                    self.say(random.choice(POKE_QUIPS), duration_sec=3.5)
                event.accept()
                return

            # Only the chair / seated goose itself starts a drag; guard-badge
            # clicks or empty overlay corners must stay harmless.
            if not self._is_home_hit_local(float(local.x()), float(local.y())):
                event.accept()
                return

            # Normal Dragging (moves the home stage, not the overlay window).
            self._is_dragging = True
            home_global = QPoint(
                int(round(self.x() + self._home_local.x())),
                int(round(self.y() + self._home_local.y())),
            )
            self._drag_start = gp - home_global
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
            gp = event.globalPosition().toPoint()
            gx = event.globalPosition().x()
            dx = gx - self._last_mouse_x
            self._drag_distance += abs(dx)
            self._vel_x = dx * 0.8
            self._last_mouse_x = gx
            self.painter_engine.tilt_angle = max(-18.0, min(18.0, dx * 1.6))
            screen = QGuiApplication.screenAt(gp) or self._screen or QGuiApplication.primaryScreen()
            if screen is not None:
                stage_left = int(round(gp.x() - self._drag_start.x()))
                if screen != self._screen:
                    self._apply_track(screen, stage_left)
                else:
                    self._move_home_stage_x(stage_left)
                self._position_bubble()
                self._refresh_hit_mask()
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent | None):
        if event is None:
            return
        if event.button() == Qt.MouseButton.LeftButton and self._is_dragging:
            self._is_dragging = False
            pos = event.globalPosition().toPoint()
            stage_left = int(round(pos.x() - self._drag_start.x()))
            screen = QGuiApplication.screenAt(pos) or self._screen
            if screen is not None:
                self._apply_track(screen, stage_left)
            saved_x = int(self._track.stage_left) if self._track is not None else stage_left
            self.cfg.set("last_x_position", saved_x, auto_save=True)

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
        self._remove_click_through()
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
        """User tackled the rampaging goose! It waddles back home on its own."""
        self._touch()
        was_rampage = self._rampage_active
        if self.monitor is not None:
            self.monitor.reset_timer()
        self._clear_rampage(clear_doomscroll=True)
        if was_rampage or self._roam.off_chair:
            self._send_home(trigger=RoamTrigger.TACKLE, cancel_rampage=False)
        SoundFX.play_tackle()
        self.say("OOF! You tackled me! FINE! I'll waddle back... but close that doomscroll tab! 🪿", duration_sec=6.0)
        self.update()

    def _retrieve_stolen_item(self):
        """Clicking the goose takes back a stolen item and sends it home."""
        item = self.painter_engine.stolen_item
        if item is None:
            return
        if self.painter_engine.expression == "sleeping":
            self._wake()
        self.painter_engine.stolen_item = None
        if self._roam.off_chair:
            self._roam.trigger(RoamTrigger.TACKLE)
            if self._roam.off_chair and self._roam.state != RoamState.RETURNING:
                self._roam.trigger(RoamTrigger.INTERRUPT)
            self._roam_target_x = self._home_ground_x()
            self._roam_pause_until = 0.0
            self._theft_pause_until = 0.0
            direction = facing_for_delta(self._home_ground_x() - self._roam_x)
            if direction:
                self.painter_engine.sprint_dir = direction
            self.say(f"WHAACK! Fine, take your {item} back! I'm going home! 🪿", duration_sec=4.0)
        else:
            self.say(f"Fine! Take your {item} back! 🪿", duration_sec=4.0)
        SoundFX.play_random_whaack()
        self._sync_painter_offset()
        self.update()

    # ------------------------------------------------------------------
    # CHAOS MODES
    # ------------------------------------------------------------------
    def _steal_item(self):
        """Goose Heist: Goose runs off with a shiny object!"""
        self._touch()
        state = self._roam.state
        if state == RoamState.SLEEPING:
            self._wake()
            state = self._roam.state
        if state == RoamState.CARRYING:
            self.say("I'm already carrying loot! Click me if you want it back! 🪿", duration_sec=3.5)
            return
        if self._rampage_active or state == RoamState.CHASING:
            self.say("Busy chasing that tab! Heist later! 🪿💢", duration_sec=3.0)
            return
        if self.painter_engine.stolen_item is not None:
            item_now = self.painter_engine.stolen_item
            self.say(f"I already stole your {item_now}! Click me to get it back! 🪿", duration_sec=3.5)
            return

        home = self._home_ground_x()
        lo, hi = self._steal_bounds()
        scale = max(0.1, self._scale)
        if self._track is not None and hi - lo < 80.0 * scale:
            lo, hi = bounds_for_mode("whole", self._track.home_x, self._track.work_min_x, self._track.work_max_x)
        target = choose_steal_target(lo, hi, home)

        if state == RoamState.HOME_ON_CHAIR:
            self._roam_x = home
        elif state not in (RoamState.WALKING, RoamState.RUNNING, RoamState.RETURNING):
            return
        if self._roam.trigger(RoamTrigger.STEAL) != RoamState.CARRYING:
            return

        items = ["bell", "key", "mug", "scissors", "pointer"]
        item = random.choice(items)
        self.painter_engine.stolen_item = item
        self._steal_target_x = target
        self._theft_pause_until = 0.0
        self._roam_pause_until = 0.0
        self.painter_engine.is_pecking = False
        self._face_target(target)
        self._sync_painter_offset()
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
        self._position_bubble()
        self._refresh_hit_mask()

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
        if (
            self.painter_engine.expression in ("idle",)
            and not self._roam.off_chair
            and not self.speech_bubble.is_bubble_visible
        ):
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
        # Design-space coordinates: the crumb falls from above onto the goose's
        # beak at the home stage (painter transforms the stage by goose_scale).
        self.painter_engine.feed_crumb(196.0, 65.0, 230.0)
        QTimer.singleShot(260, SoundFX.play_chomp)
        QTimer.singleShot(420, lambda: self.say(random.choice(EAT_QUIPS), duration_sec=4.5))

    def _nap(self):
        self._touch()
        if self._roam.state == RoamState.SLEEPING:
            return
        if self._roam.off_chair:
            self._pending_nap = True
            self._clear_rampage(clear_doomscroll=True)
            if self._send_home(cancel_rampage=False):
                self.say("Waddle waddle... coming back to my chair for a nap! 😴", duration_sec=3.5)
            return
        if self._roam.trigger(RoamTrigger.NAP) != RoamState.SLEEPING:
            return
        self._pending_nap = False
        self._manually_sleeping = True
        self.painter_engine.set_expression("sleeping")
        self.speech_bubble.hide_bubble()
        SoundFX.play_nap()
        check_and_award_nap()
        if not self._is_paused():
            self.anim_timer.setInterval(90)

    def _wake(self):
        self._manually_sleeping = False
        self._pending_nap = False
        self._touch()
        if self._roam.state == RoamState.SLEEPING:
            self._roam.trigger(RoamTrigger.WAKE)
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

        # Remember which window caused the scolding so Boss Chase can run to it.
        try:
            if self.monitor is not None:
                info = self.monitor.poller.get_foreground_info(exclude_pid=os.getpid())
                if info is not None and info.has_rect:
                    self._chase_target_info = info
        except Exception:
            log.debug("Could not inspect foreground window for rampage target", exc_info=True)

        self.painter_engine.set_expression("judging")
        SoundFX.play_scold()
        self.say(quip, duration_sec=9.0)
        self.update()

    def _on_scold_clear(self):
        was_active = self._doomscroll_active or self._rampage_active
        was_rampage = self._rampage_active
        self._clear_rampage(clear_doomscroll=True)
        if was_rampage and self._roam.state in (RoamState.RUNNING, RoamState.CHASING):
            self._send_home(cancel_rampage=False)
        if self.painter_engine.expression == "judging":
            self.painter_engine.set_expression("idle")
            if was_active:
                self.say("Good job closing that tab! You're safe... for now. 🪿", duration_sec=4.5)
        self._sync_painter_offset()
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
        was_rampage = self._rampage_active
        self._clear_rampage(clear_doomscroll=True)
        if was_rampage and self._roam.state in (RoamState.RUNNING, RoamState.CHASING):
            self._send_home(cancel_rampage=False)
        if self.painter_engine.expression == "judging":
            self.painter_engine.set_expression("idle")
        self.say(f"🛡️ Doomscroll guard snoozed for {minutes} minutes. I'll look the other way... for now.", duration_sec=4.5)
        self._sync_painter_offset()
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
        self.painter_engine.seasonal_enabled = bool(self.cfg.get("seasonal_enabled", True))
        self.speech_bubble.set_theme(self.cfg.get("bubble_theme", "dark"))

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
        if self._roam.off_chair and not self._rampage_active and self._track is not None:
            mode = self._roaming_mode()
            in_bounds = self._track.min_x <= self._roam_x <= self._track.max_x
            if mode == "off" or self._roaming_activity() <= 0 or not in_bounds:
                self._send_home(cancel_rampage=False)
                self._schedule_next_roam()
        elif self._roam.state == RoamState.HOME_ON_CHAIR and not self._manually_sleeping:
            self._schedule_next_roam()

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
            self._last_mask_key = None
            self._refresh_hit_mask()
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        # Re-apply the click-through mask after show/hide or native window
        # recreation (setWindowFlag) in case the platform dropped it.
        self._last_mask_key = None
        self._refresh_hit_mask()

    def _exit(self):
        self._cleanup()
        self.close()
        QGuiApplication.quit()

    # ------------------------------------------------------------------
    # PAINT
    # ------------------------------------------------------------------
    def _paint_guard_indicator(self, painter: QPainter):
        text = self._guard_badge_text()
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
        """Paint the home stage (chair + seated goose) and roaming goose.

        The overlay itself spans the whole monitor; only the 320x270 design
        stage (scaled by ``goose_scale``) is drawn at the anchor position.
        Empty overlay areas are native click-through.
        """
        painter = QPainter(self)
        draw_chair = bool(self.cfg.get("chair_enabled", True))
        painter.save()
        painter.translate(self._home_local)
        painter.scale(self._scale, self._scale)
        self.painter_engine.paint(painter, DESIGN_GOOSE_RECT, draw_chair=draw_chair)
        painter.restore()
        self._paint_guard_indicator(painter)
