"""Small, safely guarded Windows platform helpers.

Every Windows-specific call is guarded so the module imports cleanly on any
platform (useful for tests/CI).
"""

from __future__ import annotations

import ctypes
import logging
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from PyQt6.QtCore import QAbstractNativeEventFilter, QByteArray

log = logging.getLogger("da_goose.win_utils")

IS_WINDOWS = sys.platform == "win32"

# Taskbar edges from SHAppBarMessage(ABM_GETTASKBARPOS)
ABE_LEFT = 0
ABE_TOP = 1
ABE_RIGHT = 2
ABE_BOTTOM = 3

# Shell appbar messages/states
ABM_GETSTATE = 0x00000004
ABM_GETTASKBARPOS = 0x00000005
ABS_AUTOHIDE = 0x0000001
ABS_ALWAYSONTOP = 0x0000002

# Power / session notifications
WM_POWERBROADCAST = 0x0218
WM_WTSSESSION_CHANGE = 0x02B1
PBT_APMSUSPEND = 0x0004
PBT_APMRESUMESUSPEND = 0x0007
PBT_APMRESUMEAUTOMATIC = 0x0012
WTS_CONSOLE_CONNECT = 0x1
WTS_CONSOLE_DISCONNECT = 0x2
WTS_REMOTE_CONNECT = 0x3
WTS_REMOTE_DISCONNECT = 0x4
WTS_SESSION_LOCK = 0x7
WTS_SESSION_UNLOCK = 0x8
NOTIFY_FOR_THIS_SESSION = 0

# Mouse hit-testing for the click-through roaming overlay
WM_NCHITTEST = 0x0084
HTTRANSPARENT = -1

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "DaGooseCompanion"


@dataclass
class TaskbarInfo:
    edge: int = ABE_BOTTOM
    autohide: bool = False
    thickness: int = 0


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class _APPBARDATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("hWnd", ctypes.c_void_p),
        ("uCallbackMessage", ctypes.c_uint),
        ("uEdge", ctypes.c_uint),
        ("rc", _RECT),
        ("lParam", ctypes.c_ssize_t),
    ]


def get_taskbar_info() -> TaskbarInfo:
    """Return taskbar edge, auto-hide state and thickness (best-effort)."""
    info = TaskbarInfo()
    if not IS_WINDOWS:
        return info
    try:
        shell32 = ctypes.windll.shell32
        shell32.SHAppBarMessage.restype = ctypes.c_size_t
        user32 = ctypes.windll.user32
        abd = _APPBARDATA()
        abd.cbSize = ctypes.sizeof(_APPBARDATA)
        if shell32.SHAppBarMessage(ABM_GETTASKBARPOS, ctypes.byref(abd)):
            info.edge = int(abd.uEdge)
            rect = abd.rc
            w = max(0, int(rect.right - rect.left))
            h = max(0, int(rect.bottom - rect.top))
            info.thickness = h if info.edge in (ABE_TOP, ABE_BOTTOM) else w
        state = shell32.SHAppBarMessage(ABM_GETSTATE, ctypes.byref(abd))
        info.autohide = bool(int(state) & ABS_AUTOHIDE)
        # Fallback thickness from the Shell_TrayWnd if appbar didn't report one.
        if info.thickness <= 0:
            hwnd = user32.FindWindowW("Shell_TrayWnd", None)
            if hwnd:
                rect = _RECT()
                if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                    w = int(rect.right - rect.left)
                    h = int(rect.bottom - rect.top)
                    info.thickness = h if info.edge in (ABE_TOP, ABE_BOTTOM) else w
    except Exception:
        log.debug("Could not read taskbar info", exc_info=True)
    return info


def clamp(value: int, low: int, high: int) -> int:
    if high < low:
        high = low
    return max(low, min(high, value))


def compute_anchor(
    screen_left: int,
    screen_top: int,
    avail_left: int,
    avail_top: int,
    avail_right: int,
    avail_bottom: int,
    win_w: int,
    win_h: int,
    taskbar: TaskbarInfo | None = None,
    saved_x: int | None = None,
) -> tuple[int, int]:
    """Pure helper computing the taskbar anchor position for a screen.

    Works with any taskbar edge, auto-hide taskbars, centered Windows 11
    taskbars and multi-monitor work areas.  ``avail_*`` is Qt's available
    geometry (excludes a visible taskbar).  ``saved_x`` is the user's dragged
    horizontal position (clamped to this monitor's work area).
    """
    tb = taskbar or TaskbarInfo()
    # With an auto-hidden taskbar Qt's availableGeometry often covers the full
    # screen; keep the goose clear of the hidden taskbar strip on that edge.
    hidden = tb.thickness if (tb.autohide and tb.thickness > 0) else 0

    # Defaults: bottom taskbar -> standing on the bottom right work area.
    default_x = avail_right - win_w - 90
    default_y = avail_bottom - win_h + 5 - hidden

    if tb.edge == ABE_TOP:
        default_y = avail_top - 5 + hidden
    elif tb.edge == ABE_LEFT:
        default_x = avail_left - 5 + hidden
    elif tb.edge == ABE_RIGHT:
        default_x = avail_right - win_w + 5 - hidden

    tx = default_x if saved_x is None else int(saved_x)
    max_x = max(avail_left, avail_right - win_w)
    tx = clamp(tx, avail_left, max_x)

    # Keep the window on the monitor while allowing the usual 5px overlap
    # against the taskbar edge so the goose looks seated on it.
    lowest_visible_y = min(screen_top, avail_top) - 5
    highest_top_y = max(avail_top - 5, avail_bottom - win_h + 5)
    ty = clamp(default_y, lowest_visible_y, highest_top_y)
    return int(tx), int(ty)


def is_autostart_enabled() -> bool:
    if not IS_WINDOWS:
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, RUN_VALUE_NAME)
            return True
    except FileNotFoundError:
        return False
    except OSError:
        log.debug("Could not read autostart registry value", exc_info=True)
        return False


def set_autostart(enabled: bool, executable: str | None = None) -> bool:
    """Enable/disable launch at login for the current user (HKCU Run key)."""
    if not IS_WINDOWS:
        return False
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                if not executable:
                    if getattr(sys, "frozen", False):
                        executable = f'"{sys.executable}"'
                    else:
                        # pythonw.exe avoids a console window for source runs.
                        py = sys.executable
                        exe = py[:-4] + "w.exe" if py.lower().endswith("python.exe") else py
                        script = _project_main_script()
                        executable = f'"{exe}" "{script}"'
                winreg.SetValueEx(key, RUN_VALUE_NAME, 0, winreg.REG_SZ, executable)
            else:
                try:
                    winreg.DeleteValue(key, RUN_VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        log.exception("Could not update Start with Windows setting")
        return False


def _project_main_script() -> str:
    from pathlib import Path

    # da_goose/win_utils.py -> project root/main.py (source checkout)
    return str(Path(__file__).resolve().parent.parent / "main.py")


class SystemEventFilter(QAbstractNativeEventFilter):
    """Receives Windows power/session notifications without extra deps."""

    def __init__(
        self,
        on_suspend: Callable[[], None] | None = None,
        on_resume: Callable[[], None] | None = None,
        on_lock: Callable[[], None] | None = None,
        on_unlock: Callable[[], None] | None = None,
    ):
        super().__init__()
        self.on_suspend = on_suspend
        self.on_resume = on_resume
        self.on_lock = on_lock
        self.on_unlock = on_unlock
        self._registered_hwnd: int | None = None

    def register_session_notifications(self, hwnd: int) -> bool:
        if not IS_WINDOWS:
            return False
        try:
            result = ctypes.windll.wtsapi32.WTSRegisterSessionNotification(
                ctypes.c_void_p(int(hwnd)), NOTIFY_FOR_THIS_SESSION
            )
            if result:
                self._registered_hwnd = int(hwnd)
            return bool(result)
        except Exception:
            log.debug("WTSRegisterSessionNotification failed", exc_info=True)
            return False

    def unregister_session_notifications(self) -> None:
        if self._registered_hwnd is None or not IS_WINDOWS:
            return
        try:
            ctypes.windll.wtsapi32.WTSUnRegisterSessionNotification(
                ctypes.c_void_p(self._registered_hwnd)
            )
        except Exception:
            log.debug("WTSUnRegisterSessionNotification failed", exc_info=True)
        finally:
            self._registered_hwnd = None

    def _dispatch(self, message: int, wparam: int) -> None:
        try:
            if message == WM_POWERBROADCAST:
                if wparam == PBT_APMSUSPEND and self.on_suspend:
                    self.on_suspend()
                elif wparam in (PBT_APMRESUMESUSPEND, PBT_APMRESUMEAUTOMATIC) and self.on_resume:
                    self.on_resume()
            elif message == WM_WTSSESSION_CHANGE:
                if wparam in (WTS_SESSION_LOCK, WTS_CONSOLE_DISCONNECT, WTS_REMOTE_DISCONNECT):
                    if self.on_lock:
                        self.on_lock()
                elif wparam in (WTS_SESSION_UNLOCK, WTS_CONSOLE_CONNECT, WTS_REMOTE_CONNECT):
                    if self.on_unlock:
                        self.on_unlock()
        except Exception:  # pragma: no cover - defensive in native callback
            log.exception("System event callback failed")

    def nativeEventFilter(self, event_type, message):  # noqa: N802 (Qt API)
        if not IS_WINDOWS:
            return False, 0
        try:
            if isinstance(event_type, QByteArray):
                et = bytes(event_type)
            elif isinstance(event_type, (bytes, bytearray)):
                et = bytes(event_type)
            else:
                et = str(event_type).encode()
            if et not in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                return False, 0
            from ctypes import wintypes

            msg = wintypes.MSG.from_address(int(message))
            if msg.message in (WM_POWERBROADCAST, WM_WTSSESSION_CHANGE):
                self._dispatch(int(msg.message), int(msg.wParam))
        except Exception:
            log.debug("nativeEventFilter failed", exc_info=True)
        return False, 0


class ClickThroughFilter(QAbstractNativeEventFilter):
    """Makes empty areas of the full-screen goose overlay click-through.

    The overlay window exposes ``_is_hit_global(x, y)`` telling whether a
    screen point is over the goose, its chair or its speech bubble.  For every
    other point ``WM_NCHITTEST`` answers ``HTTRANSPARENT`` so mouse input
    reaches the windows underneath.  Any failure fails open (click-through)
    so a bug here can never make the desktop unclickable.
    """

    def __init__(self, window: Any):
        super().__init__()
        self._window = window

    def nativeEventFilter(self, event_type, message):  # noqa: N802 (Qt API)
        if not IS_WINDOWS:
            return False, 0
        try:
            if isinstance(event_type, (QByteArray, bytes, bytearray)):
                et = bytes(event_type)
            else:
                et = str(event_type).encode()
            if et not in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                return False, 0
            from ctypes import wintypes

            msg = wintypes.MSG.from_address(int(message))
            if int(msg.message) != WM_NCHITTEST:
                return False, 0
            lparam = int(msg.lParam)
            x = ctypes.c_short(lparam & 0xFFFF).value
            y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
        except Exception:
            return False, 0
        try:
            hwnd = int(self._window.winId())
            if int(msg.hWnd or 0) != hwnd:
                return False, 0
            if self._window._is_hit_global(int(x), int(y)):
                return False, 0
            return True, HTTRANSPARENT
        except Exception:
            log.debug("Click-through hit test failed; passing click through", exc_info=True)
            return True, HTTRANSPARENT
