"""Capture and objectively verify the README UI screenshots.

Only real widget renders of the shipped PyQt6 dialogs/menu are produced:
``SettingsDialog`` (one shot per tab), ``AboutDialog``, ``FirstRunConsentDialog``
and the shared right-click ``QMenu``.  They are grabbed with ``QWidget.grab()``
on the real Windows Qt platform (the script refuses to run on ``offscreen`` or
any non-Windows platform), at 2x scale via ``QT_SCALE_FACTOR=2``.  Each panel is
placed on a clean solid dark background with padding and a soft shadow.

Every generated image must pass these automated gates (the script exits
non-zero if any check fails):

* non-blank (grayscale standard deviation and colour-count thresholds);
* exact expected output size (widget size at 2x + padding) and <= 4 MB;
* subject (including shadow) fully inside the frame with a clear margin;
* solid clean background on the outer border;
* no clipped text in labels, buttons, checkboxes, tabs, combos, text areas,
  group boxes or menu actions (required size/scroll range checks);
* readable WCAG contrast (>= 3.0:1) between every text widget's foreground and
  background pixels;
* no personal data (no API key, no username, no private/user home path) in the
  rendered widget text or in the saved PNG.

The approved ``assets/skins-gallery.png`` and ``assets/social-preview.png`` are
intentionally NOT generated here and are left untouched.

Usage::

    .\\venv\\Scripts\\python.exe tools\\make_readme_visuals.py
    .\\venv\\Scripts\\python.exe tools\\make_readme_visuals.py --only menu about
    .\\venv\\Scripts\\python.exe tools\\make_readme_visuals.py --list
"""

from __future__ import annotations

import argparse
import getpass
import os
import re
import shutil
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

# Must be configured before Qt creates the QApplication/platform integration.
os.environ.pop("QT_QPA_PLATFORM", None)
os.environ["QT_SCALE_FACTOR"] = "2"

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat  # noqa: E402
from PyQt6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PyQt6.QtGui import QFontMetrics, QImage, QTextDocument  # noqa: E402
from PyQt6.QtWidgets import (  # noqa: E402
    QAbstractButton,
    QAbstractScrollArea,
    QApplication,
    QComboBox,
    QGroupBox,
    QLabel,
    QLineEdit,
    QMenu,
    QTabBar,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QWidget,
)

ASSETS = ROOT / "assets"
SHOTS = ASSETS / "screenshots"

SCALE = 2
BG = (15, 17, 23)  # clean solid dark background (#0F1117)
PAD = 72  # physical px around the widget panel
MARGIN = 16  # guaranteed clear margin from non-background pixels to the frame edge
CORNER_RADIUS = 24  # physical px (~12 logical px) panel corners
SHADOW_BLUR = 14
SHADOW_DX = 0
SHADOW_DY = 8
SHADOW_OPACITY = 170

MIN_STDDEV = 8.0
MIN_DISTINCT_GREY = 16
MIN_CONTRAST = 3.0
MAX_FILE_BYTES = 4 * 1024 * 1024

API_KEY_RE = re.compile(r"AIza[0-9A-Za-z_\-]{20,}")
PRIVATE_PATH_RE = re.compile(
    r"(?i)(?:[A-Za-z]:\\Users\\[^\\\s\"'<>]+|/home/[^/\s\"'<>]+|/Users/[^/\s\"'<>]+)"
)

_APP: QApplication | None = None
_TEMP_DIRS: list[Path] = []


class VisualCheckError(RuntimeError):
    """Raised when any objective visual gate fails."""


def _fail(label: str, problems: list[str]) -> None:
    joined = "\n  - ".join(problems)
    raise VisualCheckError(f"visual checks failed for {label}:\n  - {joined}")


# ---------------------------------------------------------------------------
# Qt / PIL helpers
# ---------------------------------------------------------------------------
def _app() -> QApplication:
    global _APP
    if _APP is None:
        _APP = QApplication.instance() or QApplication([])
        platform = _APP.platformName()
        if platform != "windows":
            raise VisualCheckError(
                f"real Windows Qt platform required for screenshots, got {platform!r}"
            )
        screen = _APP.primaryScreen()
        if screen is None or screen.devicePixelRatio() < SCALE:
            raise VisualCheckError(
                "Qt did not apply the 2x scale factor "
                f"(devicePixelRatio={screen.devicePixelRatio() if screen else None})"
            )
    return _APP


def _temp_config():
    from da_goose.config_manager import ConfigManager

    path = Path(tempfile.mkdtemp(prefix="dagoose-visuals-"))
    _TEMP_DIRS.append(path)
    return ConfigManager(path)


def _cleanup_temp_dirs() -> None:
    while _TEMP_DIRS:
        shutil.rmtree(_TEMP_DIRS.pop(), ignore_errors=True)


def _pixmap_to_pil(pixmap) -> Image.Image:
    qimg = pixmap.toImage().convertToFormat(QImage.Format.Format_RGBA8888)
    ptr = qimg.bits()
    ptr.setsize(qimg.sizeInBytes())
    return Image.frombytes("RGBA", (qimg.width(), qimg.height()), bytes(ptr))


def _grab_widget(widget: QWidget) -> Image.Image:
    """Grab a shown widget at 2x on the real Windows platform."""
    app = _app()
    widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    widget.show()
    app.processEvents()
    pixmap = widget.grab()
    if pixmap.isNull():
        raise VisualCheckError(f"QWidget.grab() returned a null pixmap for {widget!r}")
    if abs(pixmap.devicePixelRatio() - SCALE) > 0.01:
        raise VisualCheckError(
            f"expected a {SCALE}x grab, got devicePixelRatio={pixmap.devicePixelRatio()}"
        )
    expected = (widget.width() * SCALE, widget.height() * SCALE)
    if (pixmap.width(), pixmap.height()) != expected:
        raise VisualCheckError(
            f"grab size {pixmap.width()}x{pixmap.height()} != expected {expected[0]}x{expected[1]}"
        )
    return _pixmap_to_pil(pixmap)


def _composite_and_save(widget_img: Image.Image, out_path: Path) -> None:
    """Place the widget grab on a solid dark backdrop with padding + soft shadow."""
    ww, wh = widget_img.size
    width, height = ww + 2 * PAD, wh + 2 * PAD
    canvas = Image.new("RGBA", (width, height), BG + (255,))

    alpha = widget_img.getchannel("A")
    amin, _amax = alpha.getextrema()
    if amin == 0:
        # Transparent pixels already exist (e.g. rounded menu): use them as the shape.
        mask = alpha
        layer = widget_img
    else:
        mask = Image.new("L", (ww, wh), 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            [0, 0, ww - 1, wh - 1], radius=CORNER_RADIUS, fill=255
        )
        layer = widget_img.copy()
        layer.putalpha(mask)

    shadow_mask = Image.new("L", (width, height), 0)
    shadow_mask.paste(mask, (PAD + SHADOW_DX, PAD + SHADOW_DY))
    shadow_mask = shadow_mask.filter(ImageFilter.GaussianBlur(SHADOW_BLUR))
    shadow_alpha = shadow_mask.point(lambda v: int(v * SHADOW_OPACITY / 255))
    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    shadow.putalpha(shadow_alpha)
    canvas = Image.alpha_composite(canvas, shadow)
    canvas.paste(layer, (PAD, PAD), layer)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, "PNG", optimize=True)
    print(
        f"  wrote {out_path.relative_to(ROOT).as_posix():<46} "
        f"{width}x{height}  {out_path.stat().st_size / 1024.0:6.1f} KiB"
    )


# ---------------------------------------------------------------------------
# Text collection + clipping checks
# ---------------------------------------------------------------------------
def _visible_text_widgets(top: QWidget) -> list[QWidget]:
    widgets: list[QWidget] = []
    for w in [top, *top.findChildren(QWidget)]:
        if w is not top and not w.isVisible():
            continue
        if isinstance(
            w,
            (QLabel, QAbstractButton, QComboBox, QLineEdit, QGroupBox, QTabBar, QTextEdit, QTextBrowser),
        ):
            widgets.append(w)
    return widgets


def _collect_visible_texts(top: QWidget) -> list[tuple[str, str]]:
    texts: list[tuple[str, str]] = []

    def add(kind: str, value: str | None) -> None:
        if value:
            texts.append((kind, value))

    for w in _visible_text_widgets(top):
        if isinstance(w, QLabel):
            text = w.text()
            if text and (
                w.textFormat() == Qt.TextFormat.RichText
                or (w.textFormat() == Qt.TextFormat.AutoText and "<" in text)
            ):
                doc = QTextDocument()
                doc.setHtml(text)
                add("QLabel", doc.toPlainText())
            else:
                add("QLabel", text)
        elif isinstance(w, QGroupBox):
            add("QGroupBox", w.title())
        elif isinstance(w, QAbstractButton):
            add(type(w).__name__, w.text())
        elif isinstance(w, QComboBox):
            add("QComboBox", w.currentText())
            for i in range(w.count()):
                add("QComboBoxItem", w.itemText(i))
        elif isinstance(w, QLineEdit):
            add("QLineEdit", w.text())
            add("QLineEditPlaceholder", w.placeholderText())
        elif isinstance(w, QTextEdit):
            add(type(w).__name__, w.toPlainText())
            add("TextPlaceholder", w.placeholderText())
    if isinstance(top, QMenu):
        stack = [top]
        while stack:
            menu = stack.pop()
            for action in menu.actions():
                if not action.isSeparator():
                    add("QMenu", action.text())
                submenu = action.menu()
                if submenu is not None and submenu not in stack:
                    stack.append(submenu)
    return texts


def _widget_text_fit_problems(top: QWidget) -> list[str]:
    """Geometry checks for clipped labels/buttons/tabs/menus/text areas."""
    problems: list[str] = []
    for w in _visible_text_widgets(top):
        if isinstance(w, QLabel):
            text = w.text()
            if not text:
                continue
            rich = w.textFormat() == Qt.TextFormat.RichText or (
                w.textFormat() == Qt.TextFormat.AutoText and "<" in text
            )
            if rich:
                doc = QTextDocument()
                doc.setDocumentMargin(0)
                doc.setDefaultFont(w.font())
                doc.setHtml(text)
                doc.setTextWidth(max(1, w.width()))
                needed_h = doc.size().height()
                if needed_h > w.height() + 1:
                    problems.append(
                        f"QLabel rich text clipped: {text[:42]!r} needs height "
                        f"{needed_h:.1f}, has {w.height()}"
                    )
                continue
            fm = QFontMetrics(w.font())
            if w.wordWrap():
                br = fm.boundingRect(
                    QRect(0, 0, max(1, w.width()), 100000),
                    int(Qt.TextFlag.TextWordWrap),
                    text,
                )
                if br.height() > w.height() + 1 or br.width() > w.width() + 1:
                    problems.append(
                        f"QLabel wrapped text clipped: {text[:42]!r} needs "
                        f"{br.width()}x{br.height()}, has {w.width()}x{w.height()}"
                    )
                longest = max((fm.horizontalAdvance(word) for word in text.split()), default=0)
                if longest > w.width() + 1:
                    problems.append(
                        f"QLabel word wider than widget: {text[:42]!r} word {longest}px > {w.width()}px"
                    )
            else:
                max_line = max(
                    (fm.horizontalAdvance(line) for line in text.split("\n")), default=0
                )
                need_h = fm.height() * max(1, text.count("\n") + 1)
                if max_line > w.width() + 1 or need_h > w.height() + 1:
                    problems.append(
                        f"QLabel text clipped: {text[:42]!r} needs {max_line}x{need_h}, "
                        f"has {w.width()}x{w.height()}"
                    )
        elif isinstance(w, QGroupBox):
            title = w.title()
            if title:
                tw = QFontMetrics(w.font()).horizontalAdvance(title)
                if tw > w.width() - 16:
                    problems.append(
                        f"QGroupBox title clipped: {title!r} {tw}px > {w.width() - 16}px"
                    )
        elif isinstance(w, QAbstractButton):
            text = w.text()
            if not text:
                continue
            fm = QFontMetrics(w.font())
            tw = max((fm.horizontalAdvance(line) for line in text.split("\n")), default=0)
            sh = w.sizeHint()
            if tw > w.width() - 4:
                problems.append(
                    f"{type(w).__name__} text clipped: {text!r} {tw}px > {w.width() - 4}px"
                )
            if sh.width() > w.width() + 2 or sh.height() > w.height() + 2:
                problems.append(
                    f"{type(w).__name__} below sizeHint: {text!r} hint "
                    f"{sh.width()}x{sh.height()}, has {w.width()}x{w.height()}"
                )
        elif isinstance(w, QTabBar):
            fm = QFontMetrics(w.font())
            for i in range(w.count()):
                rect = w.tabRect(i)
                tw = fm.horizontalAdvance(w.tabText(i))
                if tw > rect.width() - 6 or fm.height() > rect.height():
                    problems.append(
                        f"QTabBar tab clipped: {w.tabText(i)!r} text {tw}px, tab {rect.width()}px"
                    )
        elif isinstance(w, QComboBox):
            text = w.currentText()
            if text:
                tw = QFontMetrics(w.font()).horizontalAdvance(text)
                if tw > w.width() - 32:
                    problems.append(
                        f"QComboBox text clipped: {text!r} {tw}px > {w.width() - 32}px"
                    )
        elif isinstance(w, QLineEdit):
            for text in (w.text(), w.placeholderText()):
                if not text:
                    continue
                fm = QFontMetrics(w.font())
                tw = max((fm.horizontalAdvance(line) for line in text.split("\n")), default=0)
                if tw > w.width() - 6:
                    problems.append(
                        f"QLineEdit text clipped: {text!r} {tw}px > {w.width() - 6}px"
                    )
        elif isinstance(w, (QTextEdit, QTextBrowser)):
            if w.verticalScrollBar().maximum() > 0 or w.horizontalScrollBar().maximum() > 0:
                problems.append(
                    f"{type(w).__name__} content clipped/scrollable "
                    f"(v={w.verticalScrollBar().maximum()}, h={w.horizontalScrollBar().maximum()})"
                )
            placeholder = w.placeholderText() if isinstance(w, QTextEdit) else ""
            if placeholder and not w.toPlainText():
                fm = QFontMetrics(w.font())
                if fm.horizontalAdvance(placeholder) > w.viewport().width() - 4:
                    problems.append(
                        f"{type(w).__name__} placeholder clipped: {placeholder!r}"
                    )

    if isinstance(top, QMenu):
        fm = QFontMetrics(top.font())
        for action in top.actions():
            if action.isSeparator():
                continue
            text = action.text()
            rect = top.actionGeometry(action)
            if rect.isEmpty():
                problems.append(f"QMenu action has empty geometry: {text!r}")
                continue
            reserve = 34 + (18 if action.menu() is not None else 0)
            tw = fm.horizontalAdvance(text)
            if tw > rect.width() - reserve or fm.height() > rect.height():
                problems.append(
                    f"QMenu action text clipped: {text!r} {tw}px > {rect.width() - reserve}px"
                )

    # Every visible child should sit inside the grabbed top-level widget so the
    # screenshot does not crop any widget at the frame edge.
    for w in top.findChildren(QWidget):
        if not w.isVisible() or w.width() <= 0 or w.height() <= 0:
            continue
        if isinstance(w, QMenu):
            continue
        pos = w.mapTo(top, QPoint(0, 0))
        if (
            pos.x() < -1
            or pos.y() < -1
            or pos.x() + w.width() > top.width() + 1
            or pos.y() + w.height() > top.height() + 1
        ):
            problems.append(
                f"{type(w).__name__} outside the captured widget: "
                f"{pos.x()},{pos.y()} {w.width()}x{w.height()} vs {top.width()}x{top.height()}"
            )
    return problems


# ---------------------------------------------------------------------------
# Contrast checks (WCAG relative luminance from rendered pixels)
# ---------------------------------------------------------------------------
def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    def channel(value: int) -> float:
        c = value / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def _contrast_ratio(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    la, lb = _relative_luminance(a), _relative_luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _crop_contrast(crop: Image.Image) -> tuple[float, tuple[int, int, int], tuple[int, int, int]] | None:
    rgb = crop.convert("RGB")
    colors = rgb.getcolors(maxcolors=1_000_000)
    if colors is None:
        rgb = rgb.quantize(colors=128, method=Image.Quantize.MEDIANCUT).convert("RGB")
        colors = rgb.getcolors(maxcolors=1_000_000) or []
    if not colors:
        return None
    total = sum(count for count, _ in colors)
    bg_count, bg_color = max(colors, key=lambda item: item[0])
    min_count = max(2, total // 2000)
    best_ratio = 1.0
    best_fg = bg_color
    for count, color in colors:
        if color == bg_color or count < min_count:
            continue
        ratio = _contrast_ratio(color, bg_color)
        if ratio > best_ratio:
            best_ratio, best_fg = ratio, color
    return best_ratio, bg_color, best_fg


def _widget_contrast_problems(
    top: QWidget, widget_img: Image.Image
) -> tuple[list[str], float, str]:
    problems: list[str] = []
    min_ratio = 99.0
    min_widget = ""

    def check_region(name: str, logical_rect: QRect) -> None:
        nonlocal min_ratio, min_widget
        x = max(0, logical_rect.x() * SCALE)
        y = max(0, logical_rect.y() * SCALE)
        w = min(widget_img.width - x, logical_rect.width() * SCALE)
        h = min(widget_img.height - y, logical_rect.height() * SCALE)
        if w <= 0 or h <= 0:
            return
        result = _crop_contrast(widget_img.crop((x, y, x + w, y + h)))
        if result is None:
            return
        ratio, _bg, _fg = result
        if ratio < min_ratio:
            min_ratio, min_widget = ratio, name
        if ratio < MIN_CONTRAST:
            problems.append(
                f"low text contrast in {name}: {ratio:.2f}:1 (minimum {MIN_CONTRAST:.1f}:1)"
            )

    for w in _visible_text_widgets(top):
        if isinstance(w, QLabel):
            text = w.text()
            if not text:
                continue
            # Rich HTML labels: only verify contrast when visible text exists.
            pos = w.mapTo(top, QPoint(0, 0))
            check_region(f"QLabel {text[:32]!r}", QRect(pos, w.size()))
        elif isinstance(w, QGroupBox):
            if not w.title():
                continue
            pos = w.mapTo(top, QPoint(0, 0))
            # Group box title strip only (avoid unrelated child widgets' pixels).
            check_region(
                f"QGroupBox title {w.title()[:32]!r}",
                QRect(pos.x(), pos.y(), w.width(), min(w.height(), 26)),
            )
        elif isinstance(w, QAbstractButton):
            if not w.text():
                continue
            pos = w.mapTo(top, QPoint(0, 0))
            check_region(f"{type(w).__name__} {w.text()[:32]!r}", QRect(pos, w.size()))
        elif isinstance(w, QTabBar):
            for i in range(w.count()):
                pos = w.mapTo(top, QPoint(0, 0))
                check_region(f"Tab {w.tabText(i)!r}", w.tabRect(i).translated(pos))
        elif isinstance(w, QComboBox):
            if not w.currentText():
                continue
            pos = w.mapTo(top, QPoint(0, 0))
            check_region(f"QComboBox {w.currentText()[:32]!r}", QRect(pos, w.size()))
        elif isinstance(w, QLineEdit):
            text = w.text() or w.placeholderText()
            if not text:
                continue
            pos = w.mapTo(top, QPoint(0, 0))
            check_region(f"QLineEdit {text[:32]!r}", QRect(pos, w.size()))
        elif isinstance(w, (QTextEdit, QTextBrowser)):
            viewport = w.viewport()
            pos = viewport.mapTo(top, QPoint(0, 0))
            label = (w.toPlainText() or (w.placeholderText() if isinstance(w, QTextEdit) else ""))[:32]
            check_region(f"{type(w).__name__} {label!r}", QRect(pos, viewport.size()))
    if isinstance(top, QMenu):
        for action in top.actions():
            if action.isSeparator():
                continue
            check_region(f"QMenu {action.text()[:32]!r}", top.actionGeometry(action))
    return problems, min_ratio, min_widget


# ---------------------------------------------------------------------------
# Personal-data checks
# ---------------------------------------------------------------------------
def _forbidden_personal_strings() -> list[str]:
    candidates: list[str] = []
    try:
        home = str(Path.home())
        if len(home) > 3:
            candidates.append(home)
            candidates.append(home.replace("\\", "/"))
    except Exception:
        pass
    for env_key in ("USERPROFILE", "HOME"):
        value = os.environ.get(env_key)
        if value and len(value) > 3:
            candidates.append(value)
            candidates.append(value.replace("\\", "/"))
    for user in (getpass.getuser(), os.environ.get("USERNAME"), os.environ.get("USER")):
        if user and len(user) >= 3:
            candidates.append(user)
    # Deduplicate, prefer longer strings first.
    unique = sorted({item for item in candidates if item}, key=len, reverse=True)
    return unique


def _personal_data_problems(top: QWidget, saved_path: Path) -> list[str]:
    problems: list[str] = []
    texts = _collect_visible_texts(top)
    haystack = "\n".join(value for _, value in texts)
    for kind, value in texts:
        if API_KEY_RE.search(value):
            problems.append(f"API-key-like value rendered in {kind}: {value[:40]!r}")
    if PRIVATE_PATH_RE.search(haystack):
        problems.append("user/private filesystem path rendered in widget text")
    for needle in _forbidden_personal_strings():
        if needle.lower() in haystack.lower():
            # A username that is also a normal UI word is still worth surfacing.
            problems.append(f"personal value {needle!r} found in rendered widget text")

    raw = saved_path.read_bytes()
    for needle in _forbidden_personal_strings():
        encoded = needle.encode("utf-8", errors="ignore")
        if encoded and encoded in raw:
            problems.append(f"personal value {needle!r} found in saved PNG bytes")
    if API_KEY_RE.search(raw.decode("latin-1", errors="ignore")):
        problems.append("API-key-like string found in saved PNG bytes")

    try:
        with Image.open(saved_path) as im:
            info = {k: str(v) for k, v in im.info.items()}
        info_text = "\n".join(f"{k}={v}" for k, v in info.items())
        if API_KEY_RE.search(info_text):
            problems.append("API-key-like string in PNG metadata")
        for needle in _forbidden_personal_strings():
            if needle.lower() in info_text.lower():
                problems.append(f"personal value {needle!r} in PNG metadata")
    except Exception as exc:  # pragma: no cover - defensive
        problems.append(f"could not read saved PNG metadata: {exc}")
    return problems


# ---------------------------------------------------------------------------
# Saved-image checks: size, non-blank, background, margins, shadow
# ---------------------------------------------------------------------------
def _verify_saved_image(
    path: Path,
    widget_logical_size: tuple[int, int],
    label: str,
) -> list[str]:
    problems: list[str] = []
    expected_w = widget_logical_size[0] * SCALE + 2 * PAD
    expected_h = widget_logical_size[1] * SCALE + 2 * PAD
    if not path.is_file():
        return [f"missing output file {path}"]
    size_bytes = path.stat().st_size
    if size_bytes > MAX_FILE_BYTES:
        problems.append(f"file too large: {size_bytes} bytes > {MAX_FILE_BYTES}")
    with Image.open(path) as im:
        im.load()
        if im.format != "PNG":
            problems.append(f"expected PNG, got {im.format}")
        if im.size != (expected_w, expected_h):
            problems.append(
                f"wrong size {im.size[0]}x{im.size[1]}, expected {expected_w}x{expected_h}"
            )
        rgb = im.convert("RGB")
    width, height = rgb.size

    # 1) Non-blank: variance / unique grey levels.
    gray = rgb.convert("L")
    stddev = ImageStat.Stat(gray).stddev[0]
    distinct = sum(1 for count in gray.histogram() if count > 0)
    if stddev < MIN_STDDEV:
        problems.append(f"image looks blank: grayscale stddev {stddev:.2f} < {MIN_STDDEV}")
    if distinct < MIN_DISTINCT_GREY:
        problems.append(f"image has too few tones: {distinct} unique grey values")

    # 2) Clean solid dark background on the outer border band.
    bg_img = Image.new("RGB", (width, height), BG)
    for name, box in (
        ("top", (0, 0, width, MARGIN)),
        ("bottom", (0, height - MARGIN, width, height)),
        ("left", (0, 0, MARGIN, height)),
        ("right", (width - MARGIN, 0, width, height)),
    ):
        extrema = rgb.crop(box).getextrema()
        for channel, (lo, hi) in enumerate(extrema):
            if lo != BG[channel] or hi != BG[channel]:
                problems.append(
                    f"background not clean/solid in {name} margin: channel {channel} {lo}..{hi}"
                )
                break
    if sum(BG) / 3.0 > 60:
        problems.append("background is not dark")

    # 3) Subject (widget + shadow) fully inside frame with margin.
    diff = ImageChops.difference(rgb, bg_img)
    r, g, b = diff.split()
    maxdiff = ImageChops.lighter(ImageChops.lighter(r, g), b)
    subject_mask = maxdiff.point(lambda p: 255 if p > 3 else 0)
    bbox = subject_mask.getbbox()
    if bbox is None:
        problems.append("no visible subject pixels")
    else:
        left, top, right, bottom = bbox
        margins = (left, top, width - right, height - bottom)
        labels = ("left", "top", "right", "bottom")
        for side, value in zip(labels, margins, strict=True):
            if value < MARGIN:
                problems.append(
                    f"subject too close to {side} edge: margin {value}px < {MARGIN}px"
                )

    # 4) Soft shadow present outside the widget rectangle, inside the margins.
    wx, wy = PAD, PAD
    ww, wh = widget_logical_size[0] * SCALE, widget_logical_size[1] * SCALE
    shadow_zone = (wx + 8, wy + wh + 1, wx + ww - 8, min(height - MARGIN, wy + wh + SHADOW_BLUR * 3))
    if shadow_zone[3] > shadow_zone[1] and shadow_zone[2] > shadow_zone[0]:
        zone_mask = subject_mask.crop(shadow_zone)
        zone_diff = maxdiff.crop(shadow_zone)
        if zone_mask.histogram()[255] < 50 or zone_diff.getextrema()[1] <= 3:
            problems.append("soft shadow is missing or invisible below the widget")
    else:
        problems.append("shadow check zone is empty")

    print(
        f"  checked {label:<22} size={width}x{height} stddev={stddev:.1f} "
        f"tones={distinct} margin={margins if bbox else None}"
    )
    return problems


# ---------------------------------------------------------------------------
# Screenshot tasks
# ---------------------------------------------------------------------------
@dataclass
class ShotResult:
    widget_img: Image.Image
    logical_size: tuple[int, int]
    top: QWidget
    label: str
    out_name: str


def _verify_and_save(result: ShotResult) -> None:
    out_path = SHOTS / result.out_name
    _composite_and_save(result.widget_img, out_path)
    problems: list[str] = []

    fit_problems = _widget_text_fit_problems(result.top)
    problems.extend(fit_problems)

    contrast_problems, min_ratio, min_widget = _widget_contrast_problems(
        result.top, result.widget_img
    )
    problems.extend(contrast_problems)
    problems.extend(_personal_data_problems(result.top, out_path))
    problems.extend(_verify_saved_image(out_path, result.logical_size, result.label))
    if problems:
        _fail(result.label, problems)
    print(
        f"  passed {result.label:<23} text-fit=ok contrast-min={min_ratio:.2f}:1 "
        f"({min_widget[:36]}) privacy=ok"
    )


def _capture_settings_tab(tab_index: int, out_name: str) -> None:
    from da_goose.settings_dialog import SettingsDialog

    app = _app()
    cfg = _temp_config()
    dlg = SettingsDialog(cfg)
    try:
        dlg.resize(660, 720)
        dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        dlg.show()
        app.processEvents()
        tabs = dlg.findChild(QTabWidget)
        assert tabs is not None
        tabs.setCurrentIndex(tab_index)
        app.processEvents()
        scroll = tabs.widget(tab_index)
        assert scroll is not None
        for _ in range(30):
            maximum = scroll.verticalScrollBar().maximum() if isinstance(scroll, QAbstractScrollArea) else 0
            if maximum <= 0:
                break
            dlg.resize(dlg.width(), dlg.height() + max(1, maximum))
            app.processEvents()
        if isinstance(scroll, QAbstractScrollArea) and scroll.verticalScrollBar().maximum() > 0:
            raise VisualCheckError(
                f"settings tab {tab_index} still scrollable after resizing dialog"
            )
        if dlg.width() != 660 or dlg.height() < 720:
            raise VisualCheckError(
                f"unexpected settings dialog size {dlg.width()}x{dlg.height()}"
            )
        widget_img = _grab_widget(dlg)
        _verify_and_save(
            ShotResult(
                widget_img=widget_img,
                logical_size=(dlg.width(), dlg.height()),
                top=dlg,
                label=out_name.removesuffix(".png"),
                out_name=out_name,
            )
        )
    finally:
        dlg.hide()
        dlg.deleteLater()
        app.processEvents()


def make_settings_ai() -> None:
    _capture_settings_tab(0, "settings-ai.png")


def make_settings_guard() -> None:
    _capture_settings_tab(1, "settings-guard.png")


def make_settings_appearance() -> None:
    _capture_settings_tab(2, "settings-appearance.png")


def _capture_dialog(dialog_cls, out_name: str, expected_size: tuple[int, int] | None = None) -> None:
    app = _app()
    dlg = dialog_cls()
    try:
        if expected_size is not None and (dlg.width(), dlg.height()) != expected_size:
            raise VisualCheckError(
                f"{dialog_cls.__name__} size {dlg.width()}x{dlg.height()} != {expected_size}"
            )
        widget_img = _grab_widget(dlg)
        _verify_and_save(
            ShotResult(
                widget_img=widget_img,
                logical_size=(dlg.width(), dlg.height()),
                top=dlg,
                label=out_name.removesuffix(".png"),
                out_name=out_name,
            )
        )
    finally:
        dlg.hide()
        dlg.deleteLater()
        app.processEvents()


def make_about() -> None:
    from da_goose.dialogs import AboutDialog

    _capture_dialog(AboutDialog, "about-dialog.png", expected_size=(480, 390))


def make_consent() -> None:
    from da_goose.dialogs import FirstRunConsentDialog

    _capture_dialog(FirstRunConsentDialog, "consent-dialog.png", expected_size=(620, 590))


def make_menu() -> None:
    from da_goose.goose_window import GooseWindow
    from da_goose.sound_effects import SoundFX

    app = _app()
    SoundFX.configure(False, 0.0)
    cfg = _temp_config()
    goose = GooseWindow(cfg)
    try:
        goose.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        goose.show()
        app.processEvents()
        menu = QMenu()
        goose._rebuild_menu(menu, include_toggle=False)
        widget_img = _grab_widget(menu)
        if not (170 <= menu.width() <= 320 and 240 <= menu.height() <= 420):
            raise VisualCheckError(f"unexpected context menu size {menu.width()}x{menu.height()}")
        actions = [a for a in menu.actions() if not a.isSeparator()]
        if len(actions) < 10:
            raise VisualCheckError(f"context menu has too few actions: {len(actions)}")
        _verify_and_save(
            ShotResult(
                widget_img=widget_img,
                logical_size=(menu.width(), menu.height()),
                top=menu,
                label="context-menu",
                out_name="context-menu.png",
            )
        )
        menu.hide()
        menu.deleteLater()
        app.processEvents()
    finally:
        goose._cleanup()
        goose.deleteLater()
        app.processEvents()


TASKS: dict[str, Callable[[], None]] = {
    "about": make_about,
    "consent": make_consent,
    "menu": make_menu,
    "settings-ai": make_settings_ai,
    "settings-appearance": make_settings_appearance,
    "settings-guard": make_settings_guard,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Capture and verify README UI screenshots.")
    parser.add_argument("--only", nargs="+", choices=sorted(TASKS), help="generate just these shots")
    parser.add_argument("--list", action="store_true", help="list the available shots and exit")
    args = parser.parse_args(argv)
    if args.list:
        for name in sorted(TASKS):
            print(name)
        return 0
    try:
        _app()
        names = args.only or list(TASKS)
        for name in names:
            print(f"[{name}]")
            TASKS[name]()
    except VisualCheckError as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        _cleanup_temp_dirs()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
