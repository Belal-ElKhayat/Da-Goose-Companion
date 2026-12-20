"""Tests for ConfigManager migrations/saves and DPAPI secret storage."""

import base64
import json
import time

from da_goose import __version__
from da_goose.config_manager import DEFAULT_CONFIG, ConfigManager
from da_goose.secure_storage import DPAPI_PREFIX, PLAIN_PREFIX, protect_secret, unprotect_secret


def test_defaults_are_deep_copied(tmp_path):
    a = ConfigManager(tmp_path / "a")
    b = ConfigManager(tmp_path / "b")
    a._config["doomscroll_keywords"].append("example")
    assert "example" not in b.get("doomscroll_keywords")
    assert "example" not in DEFAULT_CONFIG["doomscroll_keywords"]
    assert DEFAULT_CONFIG["doomscroll_boss_chase_enabled"] is False
    assert DEFAULT_CONFIG["tray_notifications"] is False
    assert DEFAULT_CONFIG["sound_pack"] == "default"
    assert DEFAULT_CONFIG["roaming_mode"] == "near"
    assert DEFAULT_CONFIG["roaming_activity"] == 65
    assert DEFAULT_CONFIG["allow_window_close"] is False


def test_save_load_roundtrip_atomic(tmp_path):
    cfg = ConfigManager(tmp_path)
    cfg.set("goose_scale", 1.2)
    cfg.set("goose_skin", "ninja")
    assert not cfg.config_file.with_suffix(".json.tmp").exists()
    reloaded = ConfigManager(tmp_path)
    assert reloaded.get("goose_scale") == 1.2
    assert reloaded.get("goose_skin") == "ninja"
    assert reloaded.get("version") == __version__


def test_corrupt_config_backs_up_and_uses_defaults(tmp_path):
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text("{not valid json", encoding="utf-8")
    cfg = ConfigManager(tmp_path)
    assert cfg.get("goose_skin") == "classic"
    assert (tmp_path / "config.json.bak").read_text(encoding="utf-8") == "{not valid json"


def test_legacy_migration(tmp_path):
    legacy = {
        "version": "0.9.0",
        "duck_scale": 1.3,
        "gemini_api_key": "legacy-secret-key",
        "gemini_model": "gemini-1.5-flash",
        "sound_volume": 4.2,
        "ai_capture_mode": "weird",
        "doomscroll_keywords": "not-a-list",
        "doomscroll_allowlist": None,
        "doomscroll_keyword_thresholds": [],
        "ai_excluded_apps": "bad",
    }
    (tmp_path / "config.json").write_text(json.dumps(legacy), encoding="utf-8")
    cfg = ConfigManager(tmp_path)

    assert cfg.get("goose_scale") == 1.3
    assert "duck_scale" not in cfg.all
    assert cfg.get_api_key() == "legacy-secret-key"
    assert cfg.get("gemini_model") == "gemini-3.8-flash"
    assert cfg.get("sound_volume") == 1.0
    assert cfg.get("ai_capture_mode") == "full_screen"
    assert isinstance(cfg.get("doomscroll_keywords"), list)
    assert cfg.get("doomscroll_allowlist") == []
    assert cfg.get("doomscroll_keyword_thresholds") == {}
    assert cfg.get("ai_excluded_apps") == []
    assert cfg.get("sound_pack") == "default"
    assert cfg.get("version") == __version__

    raw = (tmp_path / "config.json").read_text(encoding="utf-8")
    assert "legacy-secret-key" not in raw
    assert "gemini_api_key" not in json.loads(raw)
    assert cfg.get("gemini_api_key_enc")


def test_roaming_config_migration_clamps_and_close_permission_fails_closed(tmp_path):
    cases = [
        ({"roaming_mode": "WEIRD", "roaming_activity": 500, "allow_window_close": "false"}, "near", 100, False),
        ({"roaming_mode": " OFF ", "roaming_activity": -5}, "off", 0, False),
        ({"roaming_mode": "whole", "roaming_activity": "abc", "allow_window_close": True}, "whole", 65, True),
        ({"roaming_mode": None, "roaming_activity": None, "allow_window_close": 1}, "near", 65, False),
    ]
    for i, (raw, mode, activity, allow_close) in enumerate(cases):
        d = tmp_path / f"c{i}"
        d.mkdir()
        (d / "config.json").write_text(json.dumps(raw), encoding="utf-8")
        cfg = ConfigManager(d)
        assert cfg.get("roaming_mode") == mode
        assert cfg.get("roaming_activity") == activity
        assert cfg.get("allow_window_close") is allow_close
        # Migration result is persisted and reloads identically.
        assert ConfigManager(d).get("roaming_mode") == mode


def test_sound_pack_config_migration_clamps_and_preserves_user(tmp_path):
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "config.json").write_text(json.dumps({"sound_pack": "weird-pack"}), encoding="utf-8")
    assert ConfigManager(bad).get("sound_pack") == "default"

    good = tmp_path / "good"
    good.mkdir()
    (good / "config.json").write_text(json.dumps({"sound_pack": "USER"}), encoding="utf-8")
    assert ConfigManager(good).get("sound_pack") == "user"


def test_api_key_encrypted_at_rest(tmp_path):
    cfg = ConfigManager(tmp_path)
    cfg.set_api_key("super-secret-gemini-key")
    raw = cfg.config_file.read_text(encoding="utf-8")
    assert "super-secret-gemini-key" not in raw
    assert cfg.get_api_key() == "super-secret-gemini-key"
    assert cfg.has_api_key() is True
    cfg.set_api_key("")
    assert cfg.get_api_key() == ""
    assert cfg.has_api_key() is False


def test_snooze_helpers(tmp_path):
    cfg = ConfigManager(tmp_path)
    assert cfg.is_doomscroll_snoozed() is False
    until = cfg.snooze_doomscroll(15)
    assert until > time.time()
    assert cfg.is_doomscroll_snoozed() is True
    cfg.clear_doomscroll_snooze()
    assert cfg.is_doomscroll_snoozed() is False


def test_secure_storage_roundtrip_and_tokens():
    token = protect_secret("abc-123-🪿")
    assert token.startswith(DPAPI_PREFIX) or token.startswith(PLAIN_PREFIX)
    assert "abc-123" not in token
    assert unprotect_secret(token) == "abc-123-🪿"
    assert protect_secret("") == ""
    assert unprotect_secret("") == ""
    # Legacy plaintext values still decode for migration fallback.
    assert unprotect_secret("raw-legacy-key") == "raw-legacy-key"
    # Bad tokens fail closed (return empty) without raising.
    assert unprotect_secret("dpapi:!!!not-valid-base64") == ""
    assert unprotect_secret("plain:" + base64.b64encode(b"ok").decode()) == "ok"
