"""Tests for Task C polish: speech bubble, seasonal touches, blinking, dialogs."""

from __future__ import annotations

import json

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QPushButton

from da_goose.config_manager import DEFAULT_CONFIG, ConfigManager
from da_goose.goose_painter import SKINS, GoosePainter
from da_goose.speech_bubble import (
    MAX_BUBBLE_W,
    MIN_BUBBLE_H,
    MIN_BUBBLE_W,
    SpeechBubble,
    bubble_size_for_text,
    char_hold_ticks,
    ease_out_quad,
    normalize_theme,
)


def test_speech_bubble_helpers():
    assert normalize_theme(None) == "dark"
    assert normalize_theme(" LIGHT ") == "light"
    assert normalize_theme("high_contrast") == "high_contrast"
    assert normalize_theme("neon") == "dark"
    assert ease_out_quad(0.0) == 0.0
    assert ease_out_quad(1.0) == 1.0
    assert 0.7 < ease_out_quad(0.5) < 0.8
    assert ease_out_quad(-3.0) == 0.0 and ease_out_quad(9.0) == 1.0
    assert char_hold_ticks(".") == 4
    assert char_hold_ticks("!") == 4
    assert char_hold_ticks(",") == 2
    assert char_hold_ticks("a") == 0
    assert char_hold_ticks("") == 0


def test_bubble_auto_size_tracks_text_length(qapp):
    font = QFont("Segoe UI", 10, QFont.Weight.DemiBold)
    short_w, short_h = bubble_size_for_text(font, "Honk!")
    long_w, long_h = bubble_size_for_text(font, "WHAACK! " * 40)
    assert MIN_BUBBLE_W <= short_w <= MAX_BUBBLE_W
    assert short_h >= MIN_BUBBLE_H
    assert long_w >= short_w
    assert long_h > short_h


def test_speech_bubble_typewriter_theme_and_fade(qapp):
    bubble = SpeechBubble()
    try:
        bubble.set_theme("high_contrast")
        assert bubble.theme_name == "high_contrast"
        bubble.set_theme("nonsense")
        assert bubble.theme_name == "dark"

        bubble.say("Honk! Back to work.", duration_sec=2.0, speed_ms=8)
        assert bubble.is_bubble_visible is True
        assert bubble._full_text == "Honk! Back to work."
        assert bubble.width() >= MIN_BUBBLE_W and bubble.height() >= MIN_BUBBLE_H
        for _ in range(300):
            if bubble._displayed_text == bubble._full_text:
                break
            bubble._on_type_tick()
        assert bubble._displayed_text == "Honk! Back to work."
        # Clicking while typing reveals all; hiding fades out smoothly.
        bubble.hide_bubble()
        bubble._fade_timer.stop()
        assert bubble._is_visible is True  # fading out, not instantly gone
        for _ in range(40):
            bubble._on_fade_tick()
            if not bubble.is_bubble_visible:
                break
        assert bubble.is_bubble_visible is False
        assert bubble._opacity == 0.0
    finally:
        bubble._type_timer.stop()
        bubble._dismiss_timer.stop()
        bubble._fade_timer.stop()
        bubble.deleteLater()


def test_painter_blinking_and_reduced_motion():
    pe = GoosePainter("classic")
    pe.next_blink_time = 0.0
    pe.update_animation(0.01)
    assert pe.is_blinking is True
    for _ in range(30):
        pe.update_animation(0.02)
        if not pe.is_blinking:
            break
    assert pe.is_blinking is False
    assert pe.blink_progress == 0.0
    assert pe.next_blink_time > 0.0

    # Reduced motion stops ambient chair swivel and spinning.
    pe.reduce_motion = True
    pe.chair_angle = 30.0
    pe.spin_chair(80.0)
    pe.update_animation(0.02)
    assert pe.is_spinning is False
    for _ in range(120):
        pe.update_animation(0.02)
    assert abs(pe.chair_angle) < 1.0


def test_seasonal_hats_are_pure_and_skins_stay_distinct():
    pe = GoosePainter("classic")
    assert pe.seasonal_hat_kind((12, 20)) == "party"
    assert pe.seasonal_hat_kind((12, 31)) == "party"
    assert pe.seasonal_hat_kind((1, 1)) == "party"
    assert pe.seasonal_hat_kind((12, 10)) == "santa"
    assert pe.seasonal_hat_kind((7, 4)) is None
    pe.seasonal_enabled = False
    assert len(SKINS) == 11
    # Every skin keeps its own palette/accessory identity.
    assert len({(v["body"], v["accessory"], v["chair_cushion"]) for v in SKINS.values()}) == 11
    assert len({v["name"] for v in SKINS.values()}) == 11


def test_dialogs_polished_headers_and_defaults(qapp):
    from da_goose.dialogs import AboutDialog, FirstRunConsentDialog

    about = AboutDialog()
    try:
        assert "About" in about.windowTitle()
        assert about.width() >= 460
        labels = [b.text() for b in about.findChildren(QPushButton)]
        assert "GitHub Repository" in labels
        assert "Close" in labels
    finally:
        about.deleteLater()

    dlg = FirstRunConsentDialog()
    try:
        assert dlg.granted is False
        assert dlg.windowTitle().endswith("Privacy & AI Consent")
        assert dlg.minimumWidth() >= 500
        labels = [b.text() for b in dlg.findChildren(QPushButton)]
        assert any("Continue without AI" in t for t in labels)
        assert any("enable AI features" in t for t in labels)
    finally:
        dlg.deleteLater()


def test_config_appearance_defaults_migration_and_reset(tmp_path):
    assert DEFAULT_CONFIG["bubble_theme"] == "dark"
    assert DEFAULT_CONFIG["seasonal_enabled"] is True
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    (raw_dir / "config.json").write_text(
        json.dumps({"bubble_theme": "weird", "seasonal_enabled": 0}),
        encoding="utf-8",
    )
    cfg = ConfigManager(raw_dir)
    assert cfg.get("bubble_theme") == "dark"
    assert cfg.get("seasonal_enabled") is False

    cfg.set("goose_skin", "ninja")
    cfg.set("sound_enabled", False)
    cfg.set("seasonal_enabled", False)
    cfg.set("roaming_mode", "whole")
    cfg.set("doomscroll_keywords", ["custom"])
    cfg.set("last_x_position", 1234)
    cfg.set_api_key("secret-key")
    cfg.set("ai_consent_version", 99)
    cfg.set("ai_consent_granted", True)
    cfg.set("gemini_api_key_enc", cfg.get("gemini_api_key_enc"))
    before_key = cfg.get_api_key()
    cfg.reset_to_defaults()
    assert cfg.get("goose_skin") == "classic"
    assert cfg.get("sound_enabled") is True
    assert cfg.get("seasonal_enabled") is True
    assert cfg.get("roaming_mode") == "near"
    assert cfg.get("doomscroll_keywords") == DEFAULT_CONFIG["doomscroll_keywords"]
    assert cfg.get("last_x_position") == 1234
    assert cfg.get_api_key() == before_key
    assert cfg.get("ai_consent_version") == 99
    assert cfg.get("ai_consent_granted") is True
    reloaded = ConfigManager(raw_dir)
    assert reloaded.get("goose_skin") == "classic"
    assert reloaded.get_api_key() == before_key


def test_tray_icon_renders(qapp):
    from da_goose.goose_window import create_tray_icon

    icon = create_tray_icon()
    assert not icon.isNull()
    pix = icon.pixmap(64, 64)
    assert not pix.isNull()
    assert pix.width() >= 16
    assert Qt.GlobalColor.transparent is not None
