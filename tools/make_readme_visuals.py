"""Generate the README visuals for Da Goose Companion, reproducibly.

Everything here is drawn with the project's own code: the goose art comes from
:class:`da_goose.goose_painter.GoosePainter`, the speech bubble from
:class:`da_goose.speech_bubble.SpeechBubble`, and the UI shots are real widget
renders of ``SettingsDialog``, ``AboutDialog``, ``FirstRunConsentDialog``, the
shared tray/right-click ``QMenu`` and the ``GooseWindow`` overlay.  No external
images, stock art or third-party characters are used.

Screenshots are taken with ``QWidget.grab()`` on the real Windows Qt platform
(never offscreen, which mis-renders fonts) with ``WA_DontShowOnScreen`` so no
window flashes on the desktop, then composited on a neutral illustrated
backdrop.  They are widget renders, not photographs of the owner's desktop.

Fonts: "Segoe UI" ships with Windows and is used for on-screen rendering only
(it is never redistributed).  No other fonts are required.

Usage::

    .\\venv\\Scripts\\python.exe tools\\make_readme_visuals.py
    .\\venv\\Scripts\\python.exe tools\\make_readme_visuals.py --only skins gallery
    .\\venv\\Scripts\\python.exe tools\\make_readme_visuals.py --list
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QRect, QRectF, Qt  # noqa: E402
from PyQt6.QtGui import (  # noqa: E402
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import QApplication, QMenu, QTabWidget  # noqa: E402

from da_goose.goose_painter import SKINS, GoosePainter  # noqa: E402
from da_goose.goose_window import DESIGN_GOOSE_RECT  # noqa: E402

ASSETS = ROOT / "assets"
SHOTS = ASSETS / "screenshots"
CARDS = ASSETS / "feature-cards"

GOLD = QColor("#FFD23F")
CREAM = QColor("#F6F2E7")
INK = QColor("#0B0D11")
SLATE = QColor("#141821")
MUTED = QColor("#8B95A7")

UI_FONT = "Segoe UI"
UI_FONT_SEMI = "Segoe UI Semibold"


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
_APP: QApplication | None = None


def _app() -> QApplication:
    # Hold a module-level reference: letting the QApplication wrapper be
    # garbage-collected while painters are alive crashes Qt.
    global _APP
    if _APP is None:
        _APP = QApplication.instance() or QApplication([])
    return _APP


def _image(w: int, h: int, fill: QColor | None = None) -> QImage:
    img = QImage(int(w), int(h), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(fill if fill is not None else Qt.GlobalColor.transparent)
    return img


def _painter(img: QImage) -> QPainter:
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    return p


def _save(img: QImage, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not img.save(str(path), "PNG"):
        raise RuntimeError(f"could not save {path}")
    kib = path.stat().st_size / 1024.0
    print(f"  wrote {path.relative_to(ROOT).as_posix():<48} {img.width()}x{img.height()}  {kib:6.1f} KiB")


def _grab(widget) -> QPixmap:
    """Render *widget* without showing it on the desktop (real Qt platform)."""
    widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    widget.show()
    _app().processEvents()
    pixmap = widget.grab()
    widget.hide()
    _app().processEvents()
    return pixmap


def _backdrop(p: QPainter, w: int, h: int) -> None:
    grad = QLinearGradient(0, 0, 0, h)
    grad.setColorAt(0.0, QColor("#1B2029"))
    grad.setColorAt(0.55, QColor("#13161C"))
    grad.setColorAt(1.0, QColor("#0B0D11"))
    p.fillRect(QRect(0, 0, w, h), QBrush(grad))
    glow = QRadialGradient(w * 0.5, h * 1.0, w * 0.6)
    glow.setColorAt(0.0, QColor(255, 210, 63, 30))
    glow.setColorAt(1.0, QColor(255, 210, 63, 0))
    p.fillRect(QRect(0, 0, w, h), QBrush(glow))


def _taskbar(p: QPainter, w: int, h: int, top: int) -> None:
    p.fillRect(QRect(0, top, w, h - top), QColor("#0A0C10"))
    p.setPen(QPen(QColor(255, 255, 255, 16), 1))
    p.drawLine(0, top, w, top)
    p.setPen(Qt.PenStyle.NoPen)
    x = w / 2.0 - 5 * 17.0
    for i, tint in enumerate(("#5B8DEF", "#57C785", "#E9B44C", "#E06C75", "#B07BE0")):
        color = QColor(tint)
        color.setAlpha(190)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(x + i * 34.0, top + (h - top) / 2.0 - 11.0, 22.0, 22.0), 5.0, 5.0)
    p.setPen(QColor(230, 236, 244, 190))
    p.setFont(QFont(UI_FONT, 9))
    p.drawText(QRect(w - 70, top, 60, h - top), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), "9:41")


def _stage(p: QPainter, pe: GoosePainter, x: float, y: float, *, scale: float = 1.0, draw_chair: bool = True) -> None:
    p.save()
    p.translate(x, y)
    p.scale(scale, scale)
    pe.paint(p, DESIGN_GOOSE_RECT, draw_chair=draw_chair)
    p.restore()


def _text_block(
    p: QPainter,
    x: float,
    y: float,
    w: float,
    text: str,
    font: QFont,
    color: QColor,
    *,
    align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft,
) -> float:
    p.setFont(font)
    p.setPen(color)
    fm = QFontMetrics(font)
    flags = int(Qt.TextFlag.TextWordWrap | align)
    rect = fm.boundingRect(QRect(0, 0, int(w), 4000), flags, text)
    p.drawText(QRectF(x, y, w, rect.height() + 4), flags, text)
    return float(rect.height())


def _to_pil(img: QImage):
    from PIL import Image

    img = img.convertToFormat(QImage.Format.Format_RGBA8888)
    ptr = img.bits()
    ptr.setsize(img.sizeInBytes())
    return Image.frombytes("RGBA", (img.width(), img.height()), bytes(ptr))


def _save_gif(frames: list[QImage], path: Path, duration_ms: int, colors: int = 64) -> None:
    from PIL import Image

    paletted = [
        _to_pil(frame).convert("P", palette=Image.Palette.ADAPTIVE, colors=colors)
        for frame in frames
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    paletted[0].save(
        path,
        save_all=True,
        append_images=paletted[1:],
        duration=duration_ms,
        loop=0,
        optimize=True,
        disposal=2,
    )
    kib = path.stat().st_size / 1024.0
    print(f"  wrote {path.relative_to(ROOT).as_posix():<48} {frames[0].width()}x{frames[0].height()}  {kib:6.1f} KiB  ({len(frames)} frames)")


def _temp_config():
    from da_goose.config_manager import ConfigManager

    return ConfigManager(tempfile.mkdtemp(prefix="dagoose-visuals-"))


# ---------------------------------------------------------------------------
# UI screenshots (real widget renders on the Windows Qt platform)
# ---------------------------------------------------------------------------
def _goose_window():
    from da_goose.goose_window import GooseWindow
    from da_goose.sound_effects import SoundFX

    SoundFX.configure(False, 0.0)
    cfg = _temp_config()
    cfg.set("seasonal_enabled", False, auto_save=False)  # evergreen shots
    return GooseWindow(cfg)


def make_goose_scene() -> None:
    app = _app()
    g = _goose_window()
    try:
        g.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        g.show()
        app.processEvents()
        g.say("WHAACK! Back to work, human. The tab won't close itself.", duration_sec=60)
        bubble = g.speech_bubble
        for _ in range(800):
            if bubble._displayed_text == bubble._full_text:
                break
            bubble._on_type_tick()
        bubble._opacity = 1.0
        bubble._fade_progress = 1.0
        bubble.update()
        app.processEvents()
        overlay = g.grab()
        stage = QRect(int(g._home_local.x()), int(g._home_local.y()), g._stage_w, g._stage_h)
        region = stage.united(bubble.geometry()).adjusted(-28, -18, 28, 12)
        region = region.intersected(QRect(0, 0, overlay.width(), overlay.height()))
        crop = overlay.copy(region)
    finally:
        g._cleanup()
        g.deleteLater()
        app.processEvents()

    w, h = 1280, 560
    img = _image(w, h)
    p = _painter(img)
    _backdrop(p, w, h)
    taskbar_top = h - 48
    _taskbar(p, w, h, taskbar_top)
    x = int(w / 2 - crop.width() / 2)
    y = int(taskbar_top + 5 - crop.height())
    p.drawPixmap(x, y, crop)
    p.end()
    _save(img, SHOTS / "goose-on-taskbar.png")


def make_menu() -> None:
    app = _app()
    g = _goose_window()
    try:
        menu = QMenu()
        g._rebuild_menu(menu, include_toggle=True)
        menu.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        menu.show()
        app.processEvents()
        pm = menu.grab()
        menu.hide()
    finally:
        g._cleanup()
        g.deleteLater()
        app.processEvents()

    w = pm.width() + 64
    h = pm.height() + 64
    img = _image(w, h)
    p = _painter(img)
    _backdrop(p, w, h)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 110))
    p.drawRoundedRect(QRectF(36, 36, pm.width(), pm.height()), 10, 10)
    p.drawPixmap(32, 32, pm)
    p.end()
    _save(img, SHOTS / "context-menu.png")


def make_settings() -> None:
    app = _app()
    from da_goose.settings_dialog import SettingsDialog

    dlg = SettingsDialog(_temp_config())
    try:
        dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        dlg.show()
        app.processEvents()
        tabs = dlg.findChild(QTabWidget)
        assert tabs is not None
        for index, name in enumerate(("settings-ai.png", "settings-guard.png", "settings-appearance.png")):
            tabs.setCurrentIndex(index)
            app.processEvents()
            _save(dlg.grab().toImage(), SHOTS / name)
    finally:
        dlg.hide()
        dlg.deleteLater()
        app.processEvents()


def make_dialogs() -> None:
    from da_goose.dialogs import AboutDialog, FirstRunConsentDialog

    for name, factory in (("about-dialog.png", AboutDialog), ("consent-dialog.png", FirstRunConsentDialog)):
        dlg = factory()
        try:
            _save(_grab(dlg).toImage(), SHOTS / name)
        finally:
            dlg.deleteLater()
            _app().processEvents()


# ---------------------------------------------------------------------------
# Skins gallery (2x supersampled renders through the real painter)
# ---------------------------------------------------------------------------
def make_skin_gallery() -> None:
    cols, rows = 4, 3
    cw, ch, label_h, pad = 300, 252, 30, 16
    w = pad + cols * (cw + pad)
    h = pad + rows * (ch + label_h + pad)
    img = _image(w, h)
    p = _painter(img)
    _backdrop(p, w, h)
    for index, (key, skin) in enumerate(SKINS.items()):
        row, col = divmod(index, cols)
        x = pad + col * (cw + pad)
        y = pad + row * (ch + label_h + pad)
        p.setPen(QPen(QColor(255, 255, 255, 22), 1))
        p.setBrush(QColor(255, 255, 255, 6))
        p.drawRoundedRect(QRectF(x, y, cw, ch), 14, 14)

        ss = 2  # render at 2x, downscale into the cell for crisp edges
        cell = _image(cw * ss, ch * ss)
        cp = _painter(cell)
        pe = GoosePainter(key)
        pe.breathing_time = 1.0
        pe.chair_angle = 0.0
        pe.seasonal_enabled = False  # show each skin's own identity, not the birthday hat
        s = min(cw / 320.0, ch / 270.0) * ss
        cp.translate((cw * ss - 320 * s) / 2.0, (ch * ss - 270 * s) / 2.0)
        cp.scale(s, s)
        pe.paint(cp, DESIGN_GOOSE_RECT, draw_chair=True)
        cp.end()
        p.drawImage(QRectF(x, y, cw, ch), cell)

        label = "".join(ch for ch in skin["name"] if ord(ch) < 128).strip()
        p.setFont(QFont(UI_FONT_SEMI, 11))
        p.setPen(QColor("#E7ECF3"))
        p.drawText(QRect(x, y + ch, cw, label_h), int(Qt.AlignmentFlag.AlignCenter), label)
    p.end()
    _save(img, ASSETS / "skins-gallery.png")


# ---------------------------------------------------------------------------
# Feature cards & social preview
# ---------------------------------------------------------------------------
def _card(
    name: str,
    title: str,
    caption: str,
    *,
    skin: str = "classic",
    pose: Callable[[GoosePainter], None] | None = None,
    w: int = 640,
    h: int = 400,
) -> None:
    img = _image(w, h)
    p = _painter(img)
    _backdrop(p, w, h)

    p.setPen(QPen(QColor(255, 255, 255, 20), 1))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(10.5, 10.5, w - 21, h - 21), 18, 18)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(GOLD)
    p.drawRoundedRect(QRectF(40, 38, 44, 5), 2.5, 2.5)

    p.setFont(QFont(UI_FONT_SEMI, 9))
    p.setPen(QColor(255, 210, 63, 210))
    p.drawText(QRect(40, 52, 320, 18), int(Qt.AlignmentFlag.AlignLeft), "DA GOOSE COMPANION")

    _text_block(p, 40, 78, 330, title, QFont(UI_FONT_SEMI, 21), CREAM)
    _text_block(p, 40, 168, 330, caption, QFont(UI_FONT, 11), QColor("#AEB8C6"))

    pe = GoosePainter(skin)
    pe.breathing_time = 1.0
    pe.chair_angle = 0.0
    pe.seasonal_enabled = False
    if pose is not None:
        pose(pe)
    _stage(p, pe, w - 300, h - 262, scale=0.92)

    p.setFont(QFont(UI_FONT, 8))
    p.setPen(QColor(139, 149, 167, 170))
    p.drawText(QRect(40, h - 42, w - 80, 16), int(Qt.AlignmentFlag.AlignLeft), "Windows 10/11  ·  PyQt6  ·  MIT License")
    p.end()
    _save(img, CARDS / name)


def make_cards() -> None:
    def heist(pe: GoosePainter) -> None:
        pe.stolen_item = "bell"

    def nap(pe: GoosePainter) -> None:
        pe.set_expression("sleeping")

    _card(
        "ai-screen-peeker.png",
        "AI Screen Peeker",
        "Ask the goose what it sees. Gemini reads a downscaled screenshot of your screen "
        "only when you peek (or enable Auto Peek) - never in the background.",
        skin="coder",
    )
    _card(
        "doomscroll-guard.png",
        "Doomscroll Guard",
        "Watches window titles, not your screen. Snooze it, allowlist your study tabs, "
        "and opt in to Boss Chase. Closing windows stays OFF by default.",
        skin="detective",
    )
    _card(
        "roaming-goose-heist.png",
        "Roaming & Goose Heist",
        "The goose hops off the chair and patrols the taskbar - or steals your shiny things. "
        "Click it to get them back.",
        pose=heist,
    )
    _card(
        "skins-and-animations.png",
        "11 Skins, 22 Idle Animations",
        "From Classic to Neon Cyberpunk, each skin with its own quips. Left alone, the goose "
        "cycles 22 hand-coded animations.",
        skin="cyberpunk",
    )
    _card(
        "goose-sounds.png",
        "Real Goose Sounds",
        "19 bundled clips from real recordings: honks, angry scolds, gosling peeps and a tackle "
        "thud. Volume slider, plus your own pack folder.",
        skin="coffee",
    )
    _card(
        "chaos-modes.png",
        "Chaos Modes",
        "Goose Heist, Maximum Goose Overdrive, Baby Goslings, Honk Bomb and Goose DJ Beat - "
        "one click each from the menu.",
        skin="king",
    )
    _card(
        "quiet-nap.png",
        "Naps Included",
        "Take a nap in the tray menu or let the goose doze after a while. Pauses in fullscreen "
        "apps, and on lock or suspend.",
        pose=nap,
    )


def make_social_preview() -> None:
    w, h = 1280, 640
    img = _image(w, h)
    p = _painter(img)
    _backdrop(p, w, h)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(GOLD)
    p.drawRoundedRect(QRectF(80, 118, 60, 6), 3, 3)

    p.setFont(QFont(UI_FONT_SEMI, 42))
    p.setPen(CREAM)
    p.drawText(QRect(76, 140, 620, 80), int(Qt.AlignmentFlag.AlignLeft), "Da Goose")
    p.drawText(QRect(76, 208, 620, 80), int(Qt.AlignmentFlag.AlignLeft), "Companion")

    _text_block(
        p, 80, 300, 520,
        "A mischievous desktop goose for your Windows taskbar: roaming, skins, chaos modes, real honks and an optional AI peek.",
        QFont(UI_FONT, 15), QColor("#B6C0CD"),
    )

    p.setFont(QFont(UI_FONT, 12))
    p.setPen(QColor("#8B95A7"))
    p.drawText(QRect(80, 470, 560, 24), int(Qt.AlignmentFlag.AlignLeft), "Windows 10/11  ·  Python 3.10+  ·  PyQt6  ·  MIT License")
    p.setPen(GOLD)
    p.setFont(QFont(UI_FONT_SEMI, 12))
    p.drawText(QRect(80, 500, 560, 24), int(Qt.AlignmentFlag.AlignLeft), "github.com/Belal-ElKhayat/Da-Goose-Companion")

    pe = GoosePainter("classic")
    pe.breathing_time = 1.0
    pe.chair_angle = 0.0
    pe.seasonal_enabled = False
    stage_x, stage_y, stage_scale = 760.0, 236.0, 1.35
    _stage(p, pe, stage_x, stage_y, scale=stage_scale)

    from da_goose.speech_bubble import SpeechBubble

    bubble = SpeechBubble()
    bubble.say("WHAACK! Star me and I'll stop stealing your cursor.", speed_ms=1)
    for _ in range(900):
        if bubble._displayed_text == bubble._full_text:
            break
        bubble._on_type_tick()
    bubble._opacity = 1.0
    bubble._fade_progress = 1.0
    bubble.update()
    head_x = stage_x + 176.0 * stage_scale
    p.drawPixmap(int(head_x - 0.6 * bubble.width()), 92, bubble.grab())
    p.end()
    _save(img, ASSETS / "social-preview.png")


# ---------------------------------------------------------------------------
# Animated GIFs
# ---------------------------------------------------------------------------
def make_idle_gif() -> None:
    from da_goose.speech_bubble import SpeechBubble

    w, h, frames = 480, 420, 42
    pe = GoosePainter("classic")
    bubble = SpeechBubble()
    bubble.say("WHAACK! Still debugging? I'll wait.", speed_ms=8)
    bubble._opacity = 1.0
    bubble._fade_progress = 1.0
    stage_x, stage_y = (w - 320) / 2.0, h - 270 - 6
    images: list[QImage] = []
    for _ in range(frames):
        pe.update_animation(1 / 12.0)
        bubble._on_type_tick()
        bubble.update()
        img = _image(w, h)
        p = _painter(img)
        _backdrop(p, w, h)
        _taskbar(p, w, h, h - 30)
        bx = int(stage_x + 176 - 0.6 * bubble.width())
        p.drawPixmap(bx, 8, bubble.grab())
        _stage(p, pe, stage_x, stage_y)
        p.end()
        images.append(img)
    _save_gif(images, ASSETS / "goose-idle.gif", 83)


def make_roam_gif() -> None:
    w, h, frames = 640, 260, 48
    pe = GoosePainter("classic")
    pe.is_off_chair = True
    images: list[QImage] = []
    half = frames // 2
    for i in range(frames):
        if i < half:
            t = i / half
            pe.goose_off_x = -230.0 + t * 460.0
            pe.sprint_dir = 1.0
        else:
            t = (i - half) / half
            pe.goose_off_x = 230.0 - t * 460.0
            pe.sprint_dir = -1.0
        pe.update_animation(1 / 15.0)
        img = _image(w, h)
        p = _painter(img)
        _backdrop(p, w, h)
        _taskbar(p, w, h, h - 54)
        _stage(p, pe, (w - 320) / 2.0, h - 270 - 8, draw_chair=False)
        p.end()
        images.append(img)
    _save_gif(images, ASSETS / "goose-roam.gif", 66)


def make_heist_gif() -> None:
    """Goose Heist: the goose runs off with your bell, then you click it back."""

    def finish_typing(bubble: SpeechBubble) -> None:
        for _ in range(400):
            if bubble._displayed_text == bubble._full_text:
                break
            bubble._on_type_tick()
        bubble._opacity = 1.0
        bubble._fade_progress = 1.0

    from da_goose.speech_bubble import SpeechBubble

    w, h, frames = 640, 260, 48
    pe = GoosePainter("classic")
    bubble = SpeechBubble()
    bubble.say("WHAACK! I stole your bell!", speed_ms=8)
    finish_typing(bubble)
    pe.stolen_item = "bell"
    pe.is_off_chair = True
    images: list[QImage] = []
    half = frames // 2
    heist_returned = False
    for i in range(frames):
        if i < half:
            t = i / half
            pe.goose_off_x = -230.0 + t * 460.0
            pe.sprint_dir = 1.0
        else:
            # Return: click the goose, it gives the bell back and sits home.
            if not heist_returned:
                heist_returned = True
                pe.is_off_chair = False
                pe.stolen_item = None
                pe.goose_off_x = 0.0
                pe.sprint_dir = -1.0
                bubble.say("WHAACK! Fine, take your bell back!", speed_ms=8)
                finish_typing(bubble)
        pe.update_animation(1 / 15.0)
        img = _image(w, h)
        p = _painter(img)
        _backdrop(p, w, h)
        _taskbar(p, w, h, h - 54)
        stage_x = (w - 320) / 2.0
        if bubble.is_bubble_visible:
            bx = int(stage_x + 176 - 0.6 * bubble.width())
            p.drawPixmap(bx, 8, bubble.grab())
        off = pe.is_off_chair
        _stage(p, pe, stage_x, h - 270 - 8, draw_chair=not off)
        p.end()
        images.append(img)
    _save_gif(images, ASSETS / "goose-heist.gif", 66)


# ---------------------------------------------------------------------------
# Version badge (SVG, version read from the package)
# ---------------------------------------------------------------------------
def make_version_badge() -> None:
    from da_goose import __version__

    label, value = "version", __version__
    lw, vw, h = 54, 44, 20
    w = lw + vw
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'role="img" aria-label="{label}: {value}">\n'
        f"  <title>{label}: {value}</title>\n"
        '  <linearGradient id="s" x2="0" y2="100%">\n'
        '    <stop offset="0" stop-color="#3A4150"/>\n'
        '    <stop offset="1" stop-color="#232833"/>\n'
        "  </linearGradient>\n"
        f'  <rect width="{w}" height="{h}" rx="4" fill="url(#s)"/>\n'
        f'  <rect x="{lw}" width="{vw}" height="{h}" rx="4" fill="#FFD23F"/>\n'
        f'  <rect x="{lw}" width="6" height="{h}" fill="#FFD23F"/>\n'
        f'  <g fill="#E8EDF4" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="10">\n'
        f'    <text x="{lw / 2}" y="14">{label}</text>\n'
        f'  </g>\n'
        f'  <g fill="#1A1C23" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" '
        f'font-size="10" font-weight="bold">\n'
        f'    <text x="{lw + vw / 2}" y="14">{value}</text>\n'
        f"  </g>\n"
        "</svg>\n"
    )
    path = ASSETS / "badge-version.svg"
    path.write_text(svg, encoding="utf-8")
    print(f"  wrote {path.relative_to(ROOT).as_posix():<48} {w}x{h}  {path.stat().st_size / 1024.0:6.1f} KiB")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
TASKS: dict[str, Callable[[], None]] = {
    "scene": make_goose_scene,
    "menu": make_menu,
    "settings": make_settings,
    "dialogs": make_dialogs,
    "skins": make_skin_gallery,
    "cards": make_cards,
    "social": make_social_preview,
    "idle": make_idle_gif,
    "roam": make_roam_gif,
    "heist": make_heist_gif,
    "badge": make_version_badge,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate README visuals with the app's own painter.")
    parser.add_argument("--only", nargs="+", choices=sorted(TASKS), help="generate just these visuals")
    parser.add_argument("--list", action="store_true", help="list the available visuals and exit")
    args = parser.parse_args(argv)
    if args.list:
        for name in sorted(TASKS):
            print(name)
        return 0
    _app()
    names = args.only or list(TASKS)
    for name in names:
        print(f"[{name}]")
        TASKS[name]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
