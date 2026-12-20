"""Offscreen smoke tests for the overlay, menus, guard, roaming flows and pause logic."""

import time

from PyQt6.QtCore import QPoint
from PyQt6.QtWidgets import QMenu

from da_goose.config_manager import ConfigManager
from da_goose.roaming import RoamState, RoamTrigger
from da_goose.sound_effects import SoundFX


def _menu_texts(menu: QMenu) -> list[str]:
    texts: list[str] = []
    for action in menu.actions():
        if action.text():
            texts.append(action.text())
        if action.menu() is not None:
            texts.extend(_menu_texts(action.menu()))
    return texts


def _advance_until(g, predicate, now, *, max_steps=3000, dt=0.05):
    """Step the pure roaming update loop without waiting for real timers."""
    for _ in range(max_steps):
        g._step_roaming(now, dt)
        g._sync_painter_offset()
        now += dt
        if predicate():
            return now
    raise AssertionError(f"condition not reached (state={g._roam.state})")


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

        # Full-monitor overlay geometry: the overlay covers the current
        # screen and only the virtual 320x270 stage is scaled.
        screen = g._screen
        assert screen is not None
        assert g.geometry() == screen.geometry()
        overlay_geo = g.geometry()
        assert (g._stage_w, g._stage_h) == (320, 270)
        assert g._track is not None and g._track.stage_w == 320 and g._track.stage_h == 270
        assert g._home_local.x() + g._stage_w <= g.width()
        # compute_anchor intentionally overlaps the taskbar edge by ~5px.
        assert -5 <= g._home_local.y() and g._home_local.y() + g._stage_h <= g.height() + 10

        # Click-through mask: home stage is inside the mask, empty corners are not.
        mask = g.mask()
        assert not mask.isEmpty()
        gx, gy = g._home_ground_local()
        assert mask.contains(QPoint(int(gx), int(gy - 60)))
        assert not mask.contains(QPoint(1, g.height() - 2))
        hit_global = g.mapToGlobal(QPoint(int(gx), int(gy - 60)))
        assert g._is_hit_global(hit_global.x(), hit_global.y()) is True
        miss_global = g.mapToGlobal(QPoint(1, g.height() - 2))
        assert g._is_hit_global(miss_global.x(), miss_global.y()) is False

        # Scale updates the stage track without resizing the overlay window.
        cfg.set("goose_scale", 1.3)
        g._apply_scale_layout()
        assert g.geometry() == overlay_geo
        assert (g._stage_w, g._stage_h) == (416, 351)
        assert g._track is not None
        assert (g._track.stage_w, g._track.stage_h) == (416, 351)
        assert g._home_local.x() + g._stage_w <= g.width()
        assert -5 <= g._home_local.y() and g._home_local.y() + g._stage_h <= g.height() + 10
        cfg.set("goose_scale", 1.0)
        g._apply_scale_layout()
        assert g.geometry() == overlay_geo
        assert (g._stage_w, g._stage_h) == (320, 270)

        # Guard scold/snooze flow and indicator state.
        g._on_scold("YouTube", 5, "Honk! Back to work.")
        assert g._doomscroll_active is True
        assert g.painter_engine.expression == "talking"
        assert "Back to work" in g.speech_bubble._full_text
        g._refresh_hit_mask()
        assert g.mask().contains(QPoint(8, 8))  # guard badge is inside mask
        g._snooze_guard(15)
        assert cfg.is_doomscroll_snoozed() is True
        assert g.monitor.is_snoozed() is True
        assert g._doomscroll_active is False
        g._clear_snooze()
        assert cfg.is_doomscroll_snoozed() is False
        assert g.monitor.is_snoozed() is False
        assert g._guard_badge_text() == ""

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

        # System lock/suspend pauses timers and monitor; resume restarts them.
        g._on_system_pause()
        assert not g.anim_timer.isActive()
        assert not g.phys_timer.isActive()
        assert g.monitor._paused is True
        g._on_system_resume()
        assert g.anim_timer.isActive()
        assert g.phys_timer.isActive()
        assert g.monitor._paused is False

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


def test_roaming_steal_rampage_and_nap_flow(qapp, tmp_path):
    from da_goose.goose_window import GooseWindow

    SoundFX.configure(False, 0.0)
    cfg = ConfigManager(tmp_path)
    g = GooseWindow(cfg)
    now = 1000.0
    try:
        g.show()
        qapp.processEvents()
        g._next_roam_time = now + 99999.0  # keep automatic wandering out of this test
        home = g._home_ground_x()
        g._last_interaction = time.time()

        # ---- Goose Heist: run off with an item, taunt, waddle back ----
        g._steal_item()
        assert g._roam.state == RoamState.CARRYING
        item = g.painter_engine.stolen_item
        assert item is not None
        assert g.painter_engine.is_off_chair is True
        assert g.painter_engine.goose_off_x == 0.0
        target = g._steal_target_x
        assert g._track is not None
        assert g._track.work_min_x <= target <= g._track.work_max_x
        g._refresh_hit_mask()
        home_pt = QPoint(int(g._home_ground_local()[0]), int(g._home_ground_local()[1] - 60))
        roam_pt = QPoint(int(g._roam_x - g.x()), int(g._home_ground_local()[1] - 60))
        assert g.mask().contains(roam_pt)
        assert g.mask().contains(home_pt)

        now = _advance_until(g, lambda: g._theft_pause_until > 0.0, now)
        assert g._roam.state == RoamState.CARRYING
        assert abs(g._roam_x - target) < 1.0
        assert abs(g.painter_engine.goose_off_x - (g._roam_x - home)) < 1e-6

        now = _advance_until(
            g,
            lambda: g._theft_pause_until == 0.0 and g._roam.state == RoamState.RETURNING,
            now + 10.0,
            max_steps=20,
        )
        now = _advance_until(g, lambda: g._roam.state == RoamState.HOME_ON_CHAIR, now)
        assert g.painter_engine.stolen_item == item  # still stealable on the chair
        assert g.painter_engine.is_off_chair is False
        assert g._roam_x == g._home_ground_x()

        # Clicking the goose at home retrieves the item; no heist state remains.
        g._retrieve_stolen_item()
        assert g.painter_engine.stolen_item is None

        # Steal again then chase it down: clicking while off-chair sends it home.
        g._steal_item()
        assert g._roam.state == RoamState.CARRYING and g.painter_engine.stolen_item is not None
        now = _advance_until(g, lambda: abs(g._roam_x - g._home_ground_x()) > 25.0, now)
        g._retrieve_stolen_item()
        assert g.painter_engine.stolen_item is None
        assert g._roam.state == RoamState.RETURNING
        assert g._rampage_active is False
        now = _advance_until(g, lambda: g._roam.state == RoamState.HOME_ON_CHAIR, now)

        # A voluntary roamer is not sent home by scold-clear (only rampagers are).
        g._roam_x = home
        assert g._roam.trigger(RoamTrigger.WANDER) == RoamState.WALKING
        g._roam_target_x = g._clamp_roam_x(home + 120.0)
        g._roam_pause_until = 0.0
        g._sync_painter_offset()
        g._on_scold_clear()
        assert g._roam.state == RoamState.WALKING
        g._send_home(cancel_rampage=False)
        assert g._roam.state == RoamState.RETURNING
        now = _advance_until(g, lambda: g._roam.state == RoamState.HOME_ON_CHAIR, now)

        # ---- Boss Chase rampage: runs to window, pesters (never closes), returns ----
        g._on_scold("YouTube", 5, "Honk! Back to work.")
        assert g._doomscroll_active is True
        assert g._close_windows_allowed() is False  # default OFF
        assert g._begin_rampage(now) is True
        assert g._rampage_active is True
        assert g._roam.state == RoamState.RUNNING
        g._chase_target_x = g._clamp_roam_x(home + 70.0)
        g._roam_target_x = g._chase_target_x
        g._roam_x = home
        g._sync_painter_offset()
        now = _advance_until(g, lambda: g._roam.state == RoamState.CHASING, now, max_steps=30)
        assert g._rampage_active is True
        assert g.painter_engine.is_pecking is True
        now = _advance_until(g, lambda: g._roam.state == RoamState.RETURNING, now, max_steps=400)
        assert g._rampage_active is False
        assert g._doomscroll_active is False
        assert g.painter_engine.is_pecking is False
        now = _advance_until(g, lambda: g._roam.state == RoamState.HOME_ON_CHAIR, now)

        # Clicking (tackling) a rampaging goose always stops it and walks it home.
        g._on_scold("YouTube", 5, "Honk!")
        assert g._begin_rampage(now) is True
        g._roam_x = g._clamp_roam_x(home + 40.0)
        g._tackle_goose()
        assert g._rampage_active is False
        assert g._doomscroll_active is False
        assert g._roam.state == RoamState.RETURNING
        assert g._roam_x != g._home_ground_x()  # no teleport home
        now = _advance_until(g, lambda: g._roam.state == RoamState.HOME_ON_CHAIR, now)

        # ---- Nap: on-chair sleep and deferred nap when called off the chair ----
        g._nap()
        assert g._roam.state == RoamState.SLEEPING
        assert g.painter_engine.expression == "sleeping"
        assert g._manually_sleeping is True
        g._wake()
        assert g._roam.state == RoamState.HOME_ON_CHAIR
        assert g.painter_engine.expression == "idle"

        g._steal_item()
        assert g._roam.state == RoamState.CARRYING
        g._nap()
        assert g._pending_nap is True
        assert g._roam.state == RoamState.RETURNING
        now = _advance_until(g, lambda: g._roam.state == RoamState.SLEEPING, now)
        assert g._pending_nap is False
        assert g.painter_engine.expression == "sleeping"
        assert g._roam_x == g._home_ground_x()
        g._wake()
        g._retrieve_stolen_item()
        assert g.painter_engine.stolen_item is None

        # Roaming mode "off" keeps a voluntary walker home when settings apply.
        cfg.set("roaming_mode", "off")
        g._roam_x = home
        g._roam.trigger(RoamTrigger.WANDER)
        g._roam_target_x = g._clamp_roam_x(home + 60.0)
        g._apply_settings()
        assert g._roam.state == RoamState.RETURNING
        now = _advance_until(g, lambda: g._roam.state == RoamState.HOME_ON_CHAIR, now)
        assert g._roam_x == g._home_ground_x()
    finally:
        g._cleanup()
        SoundFX.configure(True, 0.7)


def test_settings_dialog_roaming_and_close_controls(qapp, tmp_path):
    from da_goose.settings_dialog import SettingsDialog

    cfg = ConfigManager(tmp_path)
    cfg.update(
        {
            "roaming_mode": "whole",
            "roaming_activity": 80,
            "doomscroll_boss_chase_enabled": True,
            "allow_window_close": True,
        }
    )
    dlg = SettingsDialog(cfg)
    try:
        assert dlg.roam_mode_combo.currentData() == "whole"
        assert dlg.roam_activity_sl.value() == 80
        assert dlg.roam_activity_lbl.text() == "80%"
        assert dlg.allow_close_cb.isChecked() is True
        assert dlg.allow_close_cb.isEnabled() is True
        assert "may send a close request" in dlg.allow_close_warn.text()

        # Turning Boss Chase off greys the permission and restores safe wording.
        dlg.boss_cb.setChecked(False)
        assert dlg.allow_close_cb.isEnabled() is False
        assert dlg.boss_delay_spin.isEnabled() is False
        assert "never closes it" in dlg.allow_close_warn.text()

        dlg.boss_cb.setChecked(True)
        dlg.allow_close_cb.setChecked(False)
        dlg.roam_mode_combo.setCurrentIndex(dlg.roam_mode_combo.findData("off"))
        dlg.roam_activity_sl.setValue(30)
        dlg._save()
        assert cfg.get("roaming_mode") == "off"
        assert cfg.get("roaming_activity") == 30
        assert cfg.get("doomscroll_boss_chase_enabled") is True
        assert cfg.get("allow_window_close") is False

        # Defaults load safely for a fresh config.
        dlg2 = SettingsDialog(ConfigManager(tmp_path / "fresh"))
        try:
            assert dlg2.roam_mode_combo.currentData() == "near"
            assert dlg2.roam_activity_sl.value() == 65
            assert dlg2.allow_close_cb.isChecked() is False
            assert dlg2.boss_cb.isChecked() is False
        finally:
            dlg2.deleteLater()
    finally:
        dlg.deleteLater()
