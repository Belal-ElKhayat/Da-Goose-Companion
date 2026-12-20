"""Offscreen smoke tests for the main window, menus, guard and pause logic."""

from PyQt6.QtWidgets import QMenu

from da_goose.config_manager import ConfigManager
from da_goose.sound_effects import SoundFX


def _menu_texts(menu: QMenu) -> list[str]:
    texts: list[str] = []
    for action in menu.actions():
        if action.text():
            texts.append(action.text())
        if action.menu() is not None:
            texts.extend(_menu_texts(action.menu()))
    return texts


def test_window_smoke_menu_scale_guard_and_pause(qapp, tmp_path):
    from da_goose.goose_window import GooseWindow

    SoundFX.configure(False, 0.0)  # keep offscreen smoke silent
    cfg = ConfigManager(tmp_path)
    g = GooseWindow(cfg)
    try:
        g.show()
        qapp.processEvents()

        # Shared menu contents (tray and right-click use the same builder).
        menu = QMenu()
        g._rebuild_menu(menu, include_toggle=True)
        texts = _menu_texts(menu)
        joined = "\n".join(texts)
        for expected in (
            "Toggle / Show Da Goose",
            "Ask Da Goose (AI Peek)",
            "Goose Heist",
            "Maximum Goose Overdrive",
            "Goose DJ Beat",
            "Goose Skins (11)",
            "Snooze for 15 minutes",
            "Preferences",
            "About Da Goose",
            "Check for Updates",
            "Open Log Folder",
            "Exit Da Goose",
            "Neon Cyberpunk",
        ):
            assert expected in joined, expected

        # Scale is fully applied to window size.
        cfg.set("goose_scale", 1.3)
        g._apply_scale_layout()
        assert g.width() == 416
        assert g.height() == 351
        cfg.set("goose_scale", 1.0)
        g._apply_scale_layout()
        assert (g.width(), g.height()) == (320, 270)

        # Guard scold/snooze flow and indicator state.
        g._on_scold("YouTube", 5, "Honk! Back to work.")
        assert g._doomscroll_active is True
        assert g.painter_engine.expression == "talking"
        assert "Back to work" in g.speech_bubble._full_text
        g._snooze_guard(15)
        assert cfg.is_doomscroll_snoozed() is True
        assert g.monitor.is_snoozed() is True
        assert g._doomscroll_active is False
        g._clear_snooze()
        assert cfg.is_doomscroll_snoozed() is False
        assert g.monitor.is_snoozed() is False

        # Fullscreen pause: goose hides/timers stop, monitor keeps polling so it
        # can detect when fullscreen ends (regression guard).
        assert g.isVisible()
        g._on_fullscreen_changed(True)
        assert not g.isVisible()
        assert g._hidden_for_fullscreen is True
        assert not g.anim_timer.isActive()
        assert g.monitor._paused is False
        g._on_fullscreen_changed(False)
        assert g.isVisible()
        assert g._hidden_for_fullscreen is False
        assert g.anim_timer.isActive()

        # Exclusions and consent gate work before any capture.
        cfg.set("ai_excluded_apps", ["1Password", "banking"])
        assert g._is_capture_excluded("1Password - Vault", "1password") is True
        assert g._is_capture_excluded("My banking portal", "chrome") is True
        assert g._is_capture_excluded("Visual Studio Code", "code") is False
        assert g._consent_granted() is False

        # Settings apply path updates monitor/scale without errors.
        cfg.set("tray_notifications", True)
        cfg.set("pause_in_fullscreen", False)
        g._apply_settings()
        assert g.monitor._pause_in_fullscreen is False
        assert g._doomscroll_active is False
    finally:
        g._cleanup()
        assert g._cleanup() is None  # idempotent
        SoundFX.configure(True, 0.7)

    # Cleanup stopped the monitor thread.
    assert not g.monitor.isRunning()
