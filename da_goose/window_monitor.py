"""Anti-Doomscroll Active Window Monitor for Da Goose Companion.

Monitors foreground window titles and process names on Windows using the Win32
API (ctypes) to detect distraction sites and scold the user after a configured
threshold.  Matching uses browser-process filtering, word-boundary matching and
an optional allowlist so incidental mentions (e.g. "youtube" in a document
title) do not trigger false alarms.
"""

from __future__ import annotations

import ctypes
import json
import logging
import os
import random
import re
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QThread, pyqtSignal

log = logging.getLogger("da_goose.window_monitor")

# Browsers/titles are matched only when the foreground app is a browser or the
# process itself is the distraction app (e.g. TikTok.exe).
BROWSER_PROCESSES = {
    "chrome", "msedge", "firefox", "brave", "opera", "vivaldi", "arc",
    "chromium", "waterfox", "librewolf", "iexplore", "safari", "zen",
}

GW_HWNDNEXT = 2
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080


def _load_scold_quips() -> dict[str, list[str]]:
    path = Path(__file__).with_name("data") / "scold_quips.json"
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            cleaned = {str(k).lower(): [str(q) for q in v if isinstance(q, str)] for k, v in data.items()}
            if cleaned.get("default"):
                return cleaned
    except Exception:
        log.warning("Could not load scold_quips.json; using built-in fallback", exc_info=True)
    return {
        "default": [
            "Honk! You've been distracted on '{site}' for {mins} minutes straight. Didn't you have work?",
            "I'm judging you. Hard. Step away from '{site}' and finish your task!",
        ]
    }


SCOLD_QUIPS: dict[str, list[str]] = _load_scold_quips()


def keyword_matches(keyword: str, text: str) -> bool:
    """Word-boundary match so 'reddit' doesn't match 'redditor' unexpectedly."""
    kw = keyword.lower().strip()
    if not kw:
        return False
    haystack = text.lower()
    if "." in kw or "/" in kw or " " in kw:
        pattern = r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])"
    else:
        pattern = r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])"
    return re.search(pattern, haystack) is not None


def matches_distraction(
    title: str,
    process: str,
    keywords: list[str],
    allowlist: list[str] | None = None,
) -> str | None:
    """Return the matched keyword for the active window, or None.

    ``process`` is a lower-case executable name without ``.exe`` (empty if
    unknown, in which case title matching is still allowed for portability).
    """
    if not title:
        return None
    title_lower = title.lower()
    for allowed in allowlist or []:
        token = str(allowed).strip().lower()
        if token and token in title_lower:
            return None

    proc = (process or "").strip().lower()
    if proc.endswith(".exe"):
        proc = proc[:-4]

    for raw_kw in keywords:
        kw = str(raw_kw).lower().strip()
        if not kw or not keyword_matches(kw, title):
            continue
        if proc:
            # Only treat the title as a distraction when a real browser is in
            # front, or the foreground process itself is the named app.
            proc_matches = keyword_matches(kw, proc) or kw in proc
            if proc not in BROWSER_PROCESSES and not proc_matches:
                continue
        return kw
    return None


def parse_keyword_thresholds(value: Any) -> dict[str, int]:
    """Normalize per-keyword threshold overrides into ``{keyword: minutes}``."""
    if isinstance(value, dict):
        out: dict[str, int] = {}
        for k, v in value.items():
            try:
                mins = int(float(v))
            except (TypeError, ValueError):
                continue
            if str(k).strip() and 1 <= mins <= 240:
                out[str(k).strip().lower()] = mins
        return out
    return {}


def parse_comma_list(raw: str) -> list[str]:
    text = raw.replace("\n", ",")
    seen: set[str] = set()
    out: list[str] = []
    for item in (p.strip() for p in text.split(",")):
        key = item.lower()
        if item and key not in seen:
            seen.add(key)
            out.append(item)
    return out


def parse_thresholds_text(raw: str) -> dict[str, int]:
    """Parse 'youtube=5, tiktok=3' into {'youtube': 5, 'tiktok': 3}."""
    overrides: dict[str, Any] = {}
    for chunk in raw.replace("\n", ",").split(","):
        chunk = chunk.strip()
        if not chunk or "=" not in chunk:
            continue
        key, _sep, value = chunk.partition("=")
        key = key.strip().lower()
        if not key:
            continue
        try:
            minutes = int(float(value.strip()))
        except ValueError:
            continue
        if 1 <= minutes <= 240:
            overrides[key] = minutes
    return parse_keyword_thresholds(overrides)


def format_thresholds_text(overrides: Any) -> str:
    parsed = parse_keyword_thresholds(overrides)
    return ", ".join(f"{key}={minutes}" for key, minutes in sorted(parsed.items()))


@dataclass
class ForegroundInfo:
    title: str = ""
    hwnd: int = 0
    pid: int = 0
    process: str = ""
    class_name: str = ""
    left: int = 0
    top: int = 0
    right: int = 0
    bottom: int = 0

    @property
    def has_rect(self) -> bool:
        return self.right > self.left and self.bottom > self.top


class WindowPoller:
    """Safely retrieves active window metadata using the Win32 API."""

    def __init__(self):
        self.is_windows = sys.platform == "win32"
        self.user32 = None
        self.kernel32 = None
        if self.is_windows:
            try:
                from ctypes import wintypes

                self.user32 = ctypes.WinDLL("user32", use_last_error=True)
                self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                self.user32.GetForegroundWindow.restype = wintypes.HWND
                self.user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
                self.user32.GetWindowTextLengthW.restype = ctypes.c_int
                self.user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
                self.user32.GetWindowTextW.restype = ctypes.c_int
                self.user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
                self.user32.GetWindowThreadProcessId.restype = wintypes.DWORD
                self.user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
                self.user32.GetWindowRect.restype = wintypes.BOOL
                self.user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
                self.user32.GetClassNameW.restype = ctypes.c_int
                self.user32.IsWindowVisible.argtypes = [wintypes.HWND]
                self.user32.IsWindowVisible.restype = wintypes.BOOL
                self.user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
                self.user32.GetWindow.restype = wintypes.HWND
                self.user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
                self.user32.PostMessageW.restype = wintypes.BOOL
                self.user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
                self.user32.MonitorFromWindow.restype = wintypes.HANDLE
                self.kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
                self.kernel32.OpenProcess.restype = wintypes.HANDLE
                self.kernel32.QueryFullProcessImageNameW.argtypes = [
                    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
                ]
                self.kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
                self.kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
                self.kernel32.CloseHandle.restype = wintypes.BOOL
            except Exception:
                log.exception("Could not initialise Win32 window APIs")
                self.is_windows = False

    def get_foreground_window(self) -> int:
        if not self.is_windows or not self.user32:
            return 0
        try:
            return int(self.user32.GetForegroundWindow() or 0)
        except Exception:
            return 0

    def _get_title(self, hwnd: int) -> str:
        if not self.is_windows or not self.user32 or not hwnd:
            return ""
        try:
            length = int(self.user32.GetWindowTextLengthW(hwnd))
            if length <= 0:
                return ""
            buff = ctypes.create_unicode_buffer(length + 1)
            self.user32.GetWindowTextW(hwnd, buff, length + 1)
            return buff.value
        except Exception:
            return ""

    def get_active_window_title(self) -> str:
        """Returns the active window title, or empty string on failure."""
        return self._get_title(self.get_foreground_window())

    def get_active_window_title_and_handle(self) -> tuple[str, int]:
        if not self.is_windows or not self.user32:
            return "", 0
        try:
            hwnd = int(self.user32.GetForegroundWindow() or 0)
            if not hwnd:
                return "", 0
            return self._get_title(hwnd), hwnd
        except Exception:
            return "", 0

    def get_process_name(self, hwnd: int) -> str:
        """Return lower-case process basename without '.exe' for an HWND."""
        if not self.is_windows or not self.kernel32 or not self.user32 or not hwnd:
            return ""
        try:
            from ctypes import wintypes

            pid = wintypes.DWORD(0)
            self.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not pid.value:
                return ""
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            handle = self.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
            if not handle:
                return ""
            try:
                buf = ctypes.create_unicode_buffer(1024)
                size = wintypes.DWORD(1024)
                if not self.kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                    return ""
                name = Path(buf.value).name.lower()
                if name.endswith(".exe"):
                    name = name[:-4]
                return name
            finally:
                self.kernel32.CloseHandle(handle)
        except Exception:
            return ""

    def _get_class_name(self, hwnd: int) -> str:
        if not self.is_windows or not self.user32 or not hwnd:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(256)
            if self.user32.GetClassNameW(hwnd, buf, 256):
                return buf.value
        except Exception:
            pass
        return ""

    def _get_pid(self, hwnd: int) -> int:
        if not self.is_windows or not self.user32 or not hwnd:
            return 0
        try:
            from ctypes import wintypes

            pid = wintypes.DWORD(0)
            self.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            return int(pid.value)
        except Exception:
            return 0

    def get_foreground_info(self, exclude_pid: int | None = None) -> ForegroundInfo:
        """Return metadata for the foreground window.

        If ``exclude_pid`` matches the foreground process (e.g. our own app or
        its popup menu), walk the Z-order to find the next visible titled window
        from another process so capture/matching targets the real app.
        """
        if not self.is_windows or not self.user32:
            return ForegroundInfo()
        try:
            from ctypes import wintypes

            hwnd = int(self.user32.GetForegroundWindow() or 0)
            if not hwnd:
                return ForegroundInfo()
            if exclude_pid is not None and self._get_pid(hwnd) == exclude_pid:
                candidate = hwnd
                for _ in range(30):
                    candidate = int(self.user32.GetWindow(candidate, GW_HWNDNEXT) or 0)
                    if not candidate:
                        break
                    if self._get_pid(candidate) == exclude_pid:
                        continue
                    if not self.user32.IsWindowVisible(candidate):
                        continue
                    title = self._get_title(candidate)
                    if not title:
                        continue
                    hwnd = candidate
                    break

            title = self._get_title(hwnd)
            pid = self._get_pid(hwnd)
            rect = wintypes.RECT()
            if not self.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                rect = wintypes.RECT()
            return ForegroundInfo(
                title=title,
                hwnd=hwnd,
                pid=pid,
                process=self.get_process_name(hwnd),
                class_name=self._get_class_name(hwnd),
                left=int(rect.left),
                top=int(rect.top),
                right=int(rect.right),
                bottom=int(rect.bottom),
            )
        except Exception:
            log.debug("get_foreground_info failed", exc_info=True)
            return ForegroundInfo()

    def is_fullscreen_window(self, info: ForegroundInfo) -> bool:
        """Best-effort check whether a foreground window covers its monitor."""
        if not self.is_windows or not self.user32 or not info.hwnd or not info.has_rect:
            return False
        if info.class_name in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            return False
        try:
            from ctypes import wintypes

            class _MONITORINFO(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD),
                    ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD),
                ]

            MONITOR_DEFAULTTONEAREST = 2
            monitor = self.user32.MonitorFromWindow(info.hwnd, MONITOR_DEFAULTTONEAREST)
            if not monitor:
                return False
            mi = _MONITORINFO()
            mi.cbSize = ctypes.sizeof(_MONITORINFO)
            if not self.user32.GetMonitorInfoW(monitor, ctypes.byref(mi)):
                return False
            mon = mi.rcMonitor
            return (
                info.left <= mon.left + 2
                and info.top <= mon.top + 2
                and info.right >= mon.right - 2
                and info.bottom >= mon.bottom - 2
            )
        except Exception:
            return False

    def close_foreground_window(self) -> bool:
        """Close the foreground distraction window safely through the Win32 API."""
        return self.close_window(self.get_foreground_window())

    def close_window(self, hwnd: int) -> bool:
        if not self.is_windows or not self.user32 or not hwnd:
            return False
        try:
            WM_CLOSE = 0x0010
            return bool(self.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0))
        except Exception:
            return False


class WindowMonitorWorker(QThread):
    """Background worker thread polling active window metadata."""

    doomscroll_alert = pyqtSignal(str, int, str)  # type: ignore[call-arg]  # (site_name, minutes_elapsed, quip)
    doomscroll_cleared = pyqtSignal()  # type: ignore[call-arg]
    active_window_changed = pyqtSignal(str)  # type: ignore[call-arg]
    fullscreen_changed = pyqtSignal(bool)  # type: ignore[call-arg]

    def __init__(
        self,
        keywords: list[str],
        threshold_minutes: int = 10,
        check_interval_sec: float = 2.0,
        parent=None,
        keyword_thresholds: dict[str, Any] | None = None,
        allowlist: list[str] | None = None,
        enabled: bool = True,
        snooze_until: float = 0.0,
        pause_in_fullscreen: bool = True,
    ):
        super().__init__(parent)
        self.poller = WindowPoller()
        self.keywords = [str(k).lower().strip() for k in keywords if str(k).strip()]
        self.threshold_minutes = max(1, int(threshold_minutes))
        self.threshold_seconds = self.threshold_minutes * 60
        self.keyword_thresholds = parse_keyword_thresholds(keyword_thresholds)
        self.allowlist = [str(a).strip().lower() for a in (allowlist or []) if str(a).strip()]
        self.check_interval_sec = max(0.2, float(check_interval_sec))

        self._running = True
        self._enabled = bool(enabled)
        self._paused = False
        self._pause_in_fullscreen = bool(pause_in_fullscreen)
        self._fullscreen_active = False
        self._own_pid = os.getpid()
        self._stop_event = threading.Event()
        self._active_site: str | None = None
        self._doom_seconds = 0.0
        self._last_alert_time = 0.0
        self._alert_cooldown = 120.0
        self._in_alert_state = False
        self._doomscroll_hwnd = 0
        self._snooze_until = float(snooze_until or 0.0)

    # ------------------------------------------------------------------
    # Settings / control
    # ------------------------------------------------------------------
    def update_settings(
        self,
        keywords: list[str],
        threshold_minutes: int,
        enabled: bool,
        keyword_thresholds: dict[str, Any] | None = None,
        allowlist: list[str] | None = None,
        snooze_until: float | None = None,
        pause_in_fullscreen: bool | None = None,
    ):
        """Update monitor settings dynamically."""
        new_keywords = [str(k).lower().strip() for k in keywords if str(k).strip()]
        if new_keywords != self.keywords:
            self._doom_seconds = 0.0
            self._active_site = None
        self.keywords = new_keywords
        self.threshold_minutes = max(1, int(threshold_minutes))
        self.threshold_seconds = self.threshold_minutes * 60
        if keyword_thresholds is not None:
            self.keyword_thresholds = parse_keyword_thresholds(keyword_thresholds)
        if allowlist is not None:
            self.allowlist = [str(a).strip().lower() for a in allowlist if str(a).strip()]
        if snooze_until is not None:
            self._snooze_until = float(snooze_until or 0.0)
        if pause_in_fullscreen is not None:
            self._pause_in_fullscreen = bool(pause_in_fullscreen)
        self._enabled = bool(enabled)
        if not self._enabled and self._in_alert_state:
            self._in_alert_state = False
            self.doomscroll_cleared.emit()

    def set_paused(self, paused: bool):
        """Temporarily pause polling (e.g. fullscreen app, screen locked)."""
        self._paused = bool(paused)

    def snooze(self, minutes: int) -> float:
        until = time.time() + max(1, int(minutes)) * 60
        self._snooze_until = until
        self._doom_seconds = 0.0
        if self._in_alert_state:
            self._in_alert_state = False
            self.doomscroll_cleared.emit()
        return until

    def cancel_snooze(self):
        self._snooze_until = 0.0

    def set_snooze_until(self, until: float):
        self._snooze_until = float(until or 0.0)

    def is_snoozed(self) -> bool:
        return time.time() < self._snooze_until

    def snooze_remaining_minutes(self) -> int:
        return max(0, int((self._snooze_until - time.time()) // 60) + 1)

    def reset_timer(self):
        """Manually reset the doomscroll counter."""
        self._doom_seconds = 0.0
        self._active_site = None
        self._doomscroll_hwnd = 0
        if self._in_alert_state:
            self._in_alert_state = False
            self.doomscroll_cleared.emit()

    def close_active_window(self) -> bool:
        """Close the window that triggered the alert (never an arbitrary window)."""
        return self.poller.close_window(self._doomscroll_hwnd)

    def stop(self, timeout_ms: int = 1500):
        self._running = False
        self.requestInterruption()
        self._stop_event.set()
        if self.isRunning():
            if not self.wait(timeout_ms):
                log.warning("Window monitor thread did not stop within %d ms", timeout_ms)

    # ------------------------------------------------------------------
    # Polling loop
    # ------------------------------------------------------------------
    def _threshold_for(self, keyword: str) -> float:
        minutes = int(self.keyword_thresholds.get(keyword, self.threshold_minutes))
        return max(1, minutes) * 60.0

    def run(self):
        last_title = ""
        last_poll = time.time()
        while not self.isInterruptionRequested() and self._running:
            if self._stop_event.wait(self.check_interval_sec):
                break
            try:
                now = time.time()
                if not self._enabled or self._paused:
                    last_poll = now
                    continue
                if now < self._snooze_until:
                    if self._in_alert_state:
                        self._in_alert_state = False
                        self.doomscroll_cleared.emit()
                    last_poll = now
                    continue

                info = self.poller.get_foreground_info(exclude_pid=self._own_pid)
                title, hwnd = info.title, info.hwnd
                if title != last_title:
                    last_title = title
                    self.active_window_changed.emit(title)

                fullscreen = self.poller.is_fullscreen_window(info)
                if fullscreen != self._fullscreen_active:
                    self._fullscreen_active = fullscreen
                    self.fullscreen_changed.emit(fullscreen)
                if fullscreen and self._pause_in_fullscreen:
                    if self._in_alert_state:
                        self._in_alert_state = False
                        self.doomscroll_cleared.emit()
                    # If a meeting app is detected, also pause doomscroll so the goose
                    # doesn't pester someone in a call/meeting.
                    if self._enabled and self.is_meeting_app(info.title, info.process):
                        if self._in_alert_state:
                            self._in_alert_state = False
                            self.doomscroll_cleared.emit()
                    last_poll = now
                    continue

                process = info.process
                matched_keyword = matches_distraction(title, process, self.keywords, self.allowlist)
                delta = max(0.0, min(now - last_poll, self.check_interval_sec * 3))
                last_poll = now

                if matched_keyword:
                    if matched_keyword != self._active_site:
                        self._active_site = matched_keyword
                        self._doom_seconds = 0.0
                    self._doomscroll_hwnd = hwnd
                    self._doom_seconds += delta
                    threshold_seconds = self._threshold_for(matched_keyword)

                    if self._doom_seconds >= threshold_seconds:
                        if not self._in_alert_state or (now - self._last_alert_time >= self._alert_cooldown):
                            self._in_alert_state = True
                            self._last_alert_time = now
                            mins = max(1, int(self._doom_seconds // 60))
                            quip = self._pick_quip(matched_keyword, mins)
                            self.doomscroll_alert.emit(matched_keyword.capitalize(), mins, quip)
                else:
                    if self._doom_seconds > 0:
                        self._doom_seconds = max(0.0, self._doom_seconds - (delta * 0.5))
                    if self._doom_seconds <= 0:
                        self._active_site = None
                    current_threshold = self._threshold_for(self._active_site or "") if self._active_site else self.threshold_seconds
                    if self._in_alert_state and self._doom_seconds < (current_threshold * 0.7):
                        self._in_alert_state = False
                        self.doomscroll_cleared.emit()
            except Exception:
                log.exception("Window monitor poll failed")
                if self._stop_event.wait(2.0):
                    break

    def _pick_quip(self, site: str, mins: int) -> str:
        key = site.lower().strip()
        quips = SCOLD_QUIPS.get(key)
        templates = quips if quips else SCOLD_QUIPS.get("default", ["Honk! {mins} minutes on {site}!"])
        template = random.choice(templates)
        try:
            return template.format(site=key.capitalize(), mins=mins)
        except Exception:
            return f"Honk! {mins} minutes on {key}. Back to work!"

    def is_meeting_app(self, title: str, process: str) -> bool:
        """Heuristic: return True if the foreground window looks like a meeting/video app.

        Uses title and process name pattern matching. Pure logic, no external calls.
        """
        title_low = (title or "").lower()
        proc_low = (process or "").lower()
        meeting_keywords = (
            "teams", "zoom", "google meet", "meet now", "webex",
            "skype", "gotomeeting", "cisco", " Webex ", "hangouts",
        )
        meeting_titles = (
            "meeting", "call", "video", "conference", "hangout",
        )
        # Process name matches
        if any(k in proc_low for k in meeting_keywords):
            return True
        # Title matches
        if any(k in title_low for k in meeting_titles):
            return True
        # Common meeting/exclusion patterns
        if any(pattern in title_low for pattern in ("@", "call ", "audio ", "dial ")):
            return True
        return False
