"""Speech Bubble Widget for Da Goose Companion.
Animated speech bubble with auto-sizing, soft shadow, light/dark/high-contrast
themes, punctuation-aware typewriter reveal, eased fade and auto-dismiss.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PyQt6.QtCore import QRect, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import QWidget

TAIL_H = 12.0
PAD_X = 14.0
PAD_Y = 12.0
MIN_BUBBLE_W = 170
MAX_BUBBLE_W = 300
MIN_BUBBLE_H = 86
FADE_TICKS = 12
FADE_INTERVAL_MS = 16

VALID_THEMES = ("dark", "light", "high_contrast")


def _calc_read_duration(text: str, ai_response: bool = False) -> float:
    """
    Returns how many seconds to display the bubble.
    AI responses get extra time since they're longer and more interesting.
    Rule of thumb: average reading speed ~200 words/min = 3.3 words/sec.
    We halve that for safety (1.65 words/sec), then add 2.5s buffer.
    """
    words = len(text.split())
    base = words / 1.65 + 2.5
    if ai_response:
        # Minimum 8 seconds, max 22 seconds for AI text
        return max(8.0, min(22.0, base))
    else:
        # Regular quips: minimum 4s, max 14s
        return max(4.0, min(14.0, base))


def normalize_theme(name: str | None) -> str:
    """Return a supported bubble theme key (falls back to dark)."""
    key = str(name or "dark").strip().lower()
    return key if key in VALID_THEMES else "dark"


def ease_out_quad(t: float) -> float:
    """Smooth ease-out curve on [0, 1]."""
    t = max(0.0, min(1.0, float(t)))
    return 1.0 - (1.0 - t) * (1.0 - t)


def char_hold_ticks(ch: str) -> int:
    """Extra typewriter ticks to linger after punctuation (smoother reading)."""
    if not ch:
        return 0
    if ch in ".!?…":
        return 4
    if ch in ",;:—":
        return 2
    return 0


def bubble_size_for_text(font: QFont, text: str) -> tuple[int, int]:
    """Measure a compact bubble size (width, height) for ``text``."""
    fm = QFontMetrics(font)
    cleaned = (text or "").strip() or " "
    lines = cleaned.split("\n") or [" "]
    longest = max(fm.horizontalAdvance(line) for line in lines)
    inner_w = int(math.ceil(longest)) + 6
    width = max(MIN_BUBBLE_W, min(MAX_BUBBLE_W, inner_w + int(PAD_X * 2)))
    text_w = max(40, width - int(PAD_X * 2))
    text_h = 0
    for line in lines:
        rect = fm.boundingRect(
            QRect(0, 0, text_w, 4000),
            int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignLeft),
            line,
        )
        text_h += max(fm.height(), rect.height())
    height = max(MIN_BUBBLE_H, int(math.ceil(text_h + PAD_Y * 2 + TAIL_H + 12)))
    return int(width), int(height)


@dataclass(frozen=True)
class BubblePalette:
    top: tuple[int, int, int, int]
    bottom: tuple[int, int, int, int]
    border: tuple[int, int, int, int]
    text: tuple[int, int, int, int]
    accent: tuple[int, int, int, int]
    shadow: int
    pen_width: float


THEME_PALETTES: dict[str, BubblePalette] = {
    "dark": BubblePalette(
        top=(40, 44, 60, 246),
        bottom=(22, 24, 34, 246),
        border=(255, 255, 255, 72),
        text=(246, 248, 255, 255),
        accent=(255, 210, 63, 255),
        shadow=80,
        pen_width=1.3,
    ),
    "light": BubblePalette(
        top=(255, 255, 255, 250),
        bottom=(241, 243, 248, 250),
        border=(71, 85, 105, 120),
        text=(24, 30, 44, 255),
        accent=(217, 119, 6, 255),
        shadow=46,
        pen_width=1.3,
    ),
    "high_contrast": BubblePalette(
        top=(0, 0, 0, 255),
        bottom=(0, 0, 0, 255),
        border=(255, 230, 0, 255),
        text=(255, 255, 255, 255),
        accent=(255, 230, 0, 255),
        shadow=0,
        pen_width=2.4,
    ),
}


class SpeechBubble(QWidget):
    text_typing_finished = pyqtSignal()  # type: ignore[call-arg]
    bubble_dismissed = pyqtSignal()  # type: ignore[call-arg]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self._full_text = ""
        self._displayed_text = ""
        self._char_index = 0
        self._is_visible = False
        self._opacity = 0.0
        self._fade_progress = 0.0
        self._is_ai_response = False
        self._theme_name = "dark"
        self._type_hold = 0

        self._type_timer = QTimer(self)
        self._type_timer.timeout.connect(self._on_type_tick)

        self._dismiss_timer = QTimer(self)
        self._dismiss_timer.setSingleShot(True)
        self._dismiss_timer.timeout.connect(self.hide_bubble)

        self._fade_timer = QTimer(self)
        self._fade_timer.timeout.connect(self._on_fade_tick)
        self._fade_target = 0.0
        self._duration_sec = 5.0

        self._font = QFont("Segoe UI", 10, QFont.Weight.DemiBold)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        w, h = bubble_size_for_text(self._font, "WHAACK!")
        self.setFixedSize(w, h)

    @property
    def is_bubble_visible(self) -> bool:
        """Public read-only visibility state (used by the main window)."""
        return self._is_visible

    @property
    def theme_name(self) -> str:
        return self._theme_name

    def set_theme(self, name: str | None):
        """Switch palette: ``dark``, ``light`` or ``high_contrast``."""
        self._theme_name = normalize_theme(name)
        self.update()

    def _resize_for_text(self, text: str):
        w, h = bubble_size_for_text(self._font, text)
        if (self.width(), self.height()) != (w, h):
            self.setFixedSize(w, h)

    def say(self, text: str, duration_sec: float | None = None,
            speed_ms: int = 26, ai_response: bool = False):
        """
        Display text with typewriter effect.
        Pass ai_response=True for Gemini replies to get generous read time.
        """
        self._type_timer.stop()
        self._dismiss_timer.stop()

        self._full_text = (text or "").strip()
        self._displayed_text = ""
        self._char_index = 0
        self._type_hold = 0
        self._is_ai_response = ai_response
        self._resize_for_text(self._full_text)

        if duration_sec is None:
            self._duration_sec = _calc_read_duration(self._full_text, ai_response)
        else:
            self._duration_sec = max(0.5, float(duration_sec))

        was_hidden = not self._is_visible or self._opacity <= 0.0
        self._is_visible = True
        if was_hidden:
            self._fade_progress = 0.0
            self._opacity = 0.0
        self._fade_target = 1.0
        self._fade_timer.start(FADE_INTERVAL_MS)
        self._type_timer.start(max(8, int(speed_ms)))
        self.update()

    def hide_bubble(self):
        self._type_timer.stop()
        self._dismiss_timer.stop()
        self._fade_target = 0.0
        if self._is_visible:
            self._fade_timer.start(FADE_INTERVAL_MS)
        else:
            self._opacity = 0.0
            self._fade_progress = 0.0
            self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self._char_index < len(self._full_text):
                # Instant reveal
                self._char_index = len(self._full_text)
                self._displayed_text = self._full_text
                self._type_hold = 0
                self._type_timer.stop()
                self.text_typing_finished.emit()
                self._dismiss_timer.start(int(self._duration_sec * 1000))
                self.update()
            else:
                self.hide_bubble()
            event.accept()
        else:
            super().mousePressEvent(event)

    def _on_type_tick(self):
        if self._type_hold > 0:
            self._type_hold -= 1
            return
        if self._char_index < len(self._full_text):
            ch = self._full_text[self._char_index]
            self._char_index += 1
            self._displayed_text = self._full_text[:self._char_index]
            self._type_hold = char_hold_ticks(ch)
            self.update()
            if self._char_index >= len(self._full_text):
                self._type_timer.stop()
                self.text_typing_finished.emit()
                self._dismiss_timer.start(int(self._duration_sec * 1000))
        else:
            self._type_timer.stop()
            self.text_typing_finished.emit()
            self._dismiss_timer.start(int(self._duration_sec * 1000))

    def _on_fade_tick(self):
        step = 1.0 / FADE_TICKS
        if self._fade_target > self._fade_progress:
            self._fade_progress = min(1.0, self._fade_progress + step)
        elif self._fade_target < self._fade_progress:
            self._fade_progress = max(0.0, self._fade_progress - step)
        self._opacity = ease_out_quad(self._fade_progress) if self._fade_target > 0 else ease_out_quad(self._fade_progress)
        if abs(self._fade_progress - self._fade_target) < 1e-9:
            self._fade_progress = self._fade_target
            self._opacity = ease_out_quad(self._fade_target)
            self._fade_timer.stop()
            if self._fade_target <= 0.0:
                self._is_visible = False
                self.bubble_dismissed.emit()
        self.update()

    def paintEvent(self, event):
        if not self._is_visible or self._opacity <= 0.0:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setOpacity(self._opacity)

        palette = THEME_PALETTES[normalize_theme(self._theme_name)]
        w, h = float(self.width()), float(self.height())
        box = QRectF(6.0, 5.0, w - 12.0, h - 5.0 - 4.0 - TAIL_H)
        radius = 16.0

        # Soft multi-layer shadow
        shadow_alpha = palette.shadow
        if shadow_alpha > 0:
            painter.setPen(Qt.PenStyle.NoPen)
            for dy, grow, factor in ((3.0, 2.0, 0.45), (2.0, 0.8, 0.75)):
                alpha = max(0, int(shadow_alpha * factor))
                painter.setBrush(QBrush(QColor(0, 0, 0, alpha)))
                painter.drawRoundedRect(
                    box.adjusted(-grow, -grow + dy, grow, grow + dy),
                    radius + grow,
                    radius + grow,
                )

        # Body + tail
        tx = w * 0.60
        body = QPainterPath()
        body.addRoundedRect(box, radius, radius)
        tail = QPainterPath()
        tail.moveTo(tx - 11.0, box.bottom() - 1.0)
        tail.lineTo(tx, h - 4.0)
        tail.lineTo(tx + 7.0, box.bottom() - 1.0)
        tail.closeSubpath()
        full = body.united(tail)

        grad = QLinearGradient(box.topLeft(), box.bottomLeft())
        grad.setColorAt(0.0, QColor(*palette.top))
        grad.setColorAt(1.0, QColor(*palette.bottom))
        if self._is_ai_response:
            border = QColor(*palette.accent)
            border.setAlpha(170)
        else:
            border = QColor(*palette.border)
        pen = QPen(border, palette.pen_width)
        painter.setPen(pen)
        painter.setBrush(QBrush(grad))
        painter.drawPath(full)

        # Subtle top sheen (not in high-contrast mode)
        if self._theme_name != "high_contrast":
            sheen = QLinearGradient(box.topLeft(), box.topLeft() + QRectF(0, 0, 0, box.height() * 0.45).bottomLeft())
            sheen.setColorAt(0.0, QColor(255, 255, 255, 26))
            sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(sheen))
            painter.drawRoundedRect(
                QRectF(box.x() + 2.0, box.y() + 2.0, box.width() - 4.0, box.height() * 0.42),
                radius - 2.0,
                radius - 2.0,
            )

        # Text
        painter.setFont(self._font)
        painter.setPen(QColor(*palette.text))
        inner = box.adjusted(PAD_X, PAD_Y - 1.0, -PAD_X, -PAD_Y + 1.0)
        painter.drawText(
            inner,
            int(
                Qt.AlignmentFlag.AlignLeft
                | Qt.AlignmentFlag.AlignVCenter
                | Qt.TextFlag.TextWordWrap
            ),
            self._displayed_text,
        )
        # Typing caret while text is still revealing
        if self._char_index < len(self._full_text) and self._displayed_text:
            fm = QFontMetrics(self._font)
            last_line_w = fm.horizontalAdvance(self._displayed_text.rsplit("\n", 1)[-1])
            # Only draw a tiny caret near the left edge when typing starts;
            # full layout-position tracking would require QTextLayout.
            caret_x = min(inner.right() - 4.0, inner.left() + min(last_line_w, inner.width() - 6.0) + 2.0)
            caret_y = inner.bottom() - fm.descent() - 3.0
            painter.setPen(QPen(QColor(*palette.accent), 2.0))
            painter.drawLine(int(caret_x), int(caret_y - 9), int(caret_x), int(caret_y))
        painter.end()
