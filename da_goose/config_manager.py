"""Configuration Manager for Da Goose Companion.

- Deep-copies defaults so mutable values can never leak between instances.
- Atomic JSON writes (temp file + fsync + os.replace).
- Corrupt config files are backed up to ``config.json.bak`` before falling back.
- Version-based migrations for legacy beta configs.
- API keys are encrypted with Windows DPAPI (see :mod:`da_goose.secure_storage`).
"""

from __future__ import annotations

import json
import logging
import os
import time
from copy import deepcopy
from pathlib import Path
from typing import Any

from . import __version__
from .constants import DEFAULT_GEMINI_MODEL, RETIRED_MODEL_REPLACEMENTS
from .logging_setup import get_app_dir
from .secure_storage import protect_secret, unprotect_secret

log = logging.getLogger("da_goose.config")

DEFAULT_CONFIG: dict[str, Any] = {
    "version": __version__,
    "goose_skin": "classic",
    "goose_scale": 1.0,
    "always_on_top": True,
    "sound_enabled": True,
    "sound_volume": 0.7,
    "sound_pack": "default",  # "default" (bundled) or "user" (APPDATA override pack)
    "chair_enabled": True,
    "bubble_theme": "dark",  # "dark" | "light" | "high_contrast"
    "seasonal_enabled": True,  # subtle festive hats in December / on app birthday
    # AI Settings
    "gemini_api_key_enc": "",
    "gemini_model": DEFAULT_GEMINI_MODEL,
    "ai_personality": "witty",
    "ai_auto_peek_interval": 0,
    "ai_consent_version": 0,
    "ai_consent_granted": False,
    "ai_capture_mode": "full_screen",  # full_screen | active_window
    "ai_excluded_apps": [],
    "ai_manual_cooldown_seconds": 10,
    "tray_notifications": False,
    # Anti-Doomscroll
    "doomscroll_enabled": True,
    "doomscroll_threshold_minutes": 10,
    "doomscroll_keyword_thresholds": {},  # {"youtube": 5, ...}
    "doomscroll_allowlist": [],
    "doomscroll_keywords": [
        "youtube", "tiktok", "reddit", "twitter", "x.com",
        "instagram", "facebook", "netflix", "twitch",
        "9gag", "pinterest", "bilibili",
    ],
    "doomscroll_boss_chase_enabled": False,  # opt-in: goose leaves chair & runs to the distraction window
    "allow_window_close": False,  # explicit opt-in: rampage may send WM_CLOSE to the distraction window
    "doomscroll_rampage_delay_seconds": 60,
    "doomscroll_snooze_until": 0.0,
    "pause_in_fullscreen": True,
    "roaming_mode": "near",  # "off" | "near" | "whole"
    "roaming_activity": 65,  # 0-100: stroll frequency and waddle speed
    "last_x_position": None,
}


class ConfigManager:
    def __init__(self, config_dir: str | None = None):
        if config_dir is None:
            self.config_dir = get_app_dir()
        else:
            self.config_dir = Path(config_dir)

        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.config_file = self.config_dir / "config.json"
        self.backup_file = self.config_dir / "config.json.bak"
        self._config = self._load()

    # ------------------------------------------------------------------
    # Load / save
    # ------------------------------------------------------------------
    def _load(self) -> dict[str, Any]:
        if not self.config_file.exists():
            return deepcopy(DEFAULT_CONFIG)

        try:
            with open(self.config_file, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("config root must be a JSON object")
        except Exception as exc:
            log.error("Could not read config (%s); backing up to %s and using defaults", exc, self.backup_file)
            try:
                if self.config_file.exists():
                    self.backup_file.write_bytes(self.config_file.read_bytes())
            except Exception:
                log.exception("Could not write config backup")
            return deepcopy(DEFAULT_CONFIG)

        merged = deepcopy(DEFAULT_CONFIG)
        merged.update(data)
        changed = self._migrate(merged)
        if changed:
            self._config = merged
            self.save()
            log.info("Migrated configuration to %s", __version__)
        return merged

    def _migrate(self, cfg: dict[str, Any]) -> bool:
        """Apply idempotent version-based migrations. Returns True if changed."""
        changed = False
        old_version = str(cfg.get("version", "0.0.0"))

        # Legacy key names / identity cleanup
        if "duck_scale" in cfg:
            cfg["goose_scale"] = cfg.pop("duck_scale")
            changed = True
        try:
            scale = float(cfg.get("goose_scale", 1.0))
        except (TypeError, ValueError):
            scale = 1.0
        scale = max(0.8, min(1.4, scale))
        if cfg.get("goose_scale") != scale:
            cfg["goose_scale"] = scale
            changed = True

        # Move legacy plaintext API key to DPAPI-encrypted storage.
        legacy_key = cfg.pop("gemini_api_key", None)
        if legacy_key:
            if not cfg.get("gemini_api_key_enc"):
                cfg["gemini_api_key_enc"] = protect_secret(str(legacy_key).strip())
            changed = True
        if "gemini_api_key" in cfg:
            del cfg["gemini_api_key"]
            changed = True

        model = str(cfg.get("gemini_model", DEFAULT_GEMINI_MODEL))
        if model in RETIRED_MODEL_REPLACEMENTS:
            cfg["gemini_model"] = RETIRED_MODEL_REPLACEMENTS[model]
            changed = True

        # Clamp/repair value types that could crash later code.
        if not isinstance(cfg.get("doomscroll_keywords"), list):
            cfg["doomscroll_keywords"] = list(DEFAULT_CONFIG["doomscroll_keywords"])
            changed = True
        if not isinstance(cfg.get("doomscroll_allowlist"), list):
            cfg["doomscroll_allowlist"] = []
            changed = True
        if not isinstance(cfg.get("doomscroll_keyword_thresholds"), dict):
            cfg["doomscroll_keyword_thresholds"] = {}
            changed = True
        if not isinstance(cfg.get("ai_excluded_apps"), list):
            cfg["ai_excluded_apps"] = []
            changed = True
        if cfg.get("ai_capture_mode") not in ("full_screen", "active_window"):
            cfg["ai_capture_mode"] = "full_screen"
            changed = True
        try:
            vol = float(cfg.get("sound_volume", 0.7))
        except (TypeError, ValueError):
            vol = 0.7
        vol = max(0.0, min(1.0, vol))
        if cfg.get("sound_volume") != vol:
            cfg["sound_volume"] = vol
            changed = True

        pack = str(cfg.get("sound_pack", "default") or "default").strip().lower()
        if pack not in ("default", "user"):
            pack = "default"
        if cfg.get("sound_pack") != pack:
            cfg["sound_pack"] = pack
            changed = True

        # Roaming / Boss Chase safety settings
        roam_mode = str(cfg.get("roaming_mode", "near") or "near").strip().lower()
        if roam_mode not in ("off", "near", "whole"):
            roam_mode = "near"
        if cfg.get("roaming_mode") != roam_mode:
            cfg["roaming_mode"] = roam_mode
            changed = True
        try:
            activity = int(cfg.get("roaming_activity", 65))
        except (TypeError, ValueError):
            activity = 65
        activity = max(0, min(100, activity))
        if cfg.get("roaming_activity") != activity:
            cfg["roaming_activity"] = activity
            changed = True
        # Close permission must be an explicit boolean True; anything else
        # (missing, string "false", legacy junk) fails closed to False.
        allow_close = cfg.get("allow_window_close") is True
        if cfg.get("allow_window_close") is not allow_close:
            cfg["allow_window_close"] = allow_close
            changed = True

        # Appearance / accessibility safety settings
        bubble_theme = str(cfg.get("bubble_theme", "dark") or "dark").strip().lower()
        if bubble_theme not in ("dark", "light", "high_contrast"):
            bubble_theme = "dark"
        if cfg.get("bubble_theme") != bubble_theme:
            cfg["bubble_theme"] = bubble_theme
            changed = True
        seasonal = cfg.get("seasonal_enabled", True)
        if not isinstance(seasonal, bool):
            seasonal = bool(seasonal)
            cfg["seasonal_enabled"] = seasonal
            changed = True

        if old_version != __version__ or cfg.get("version") != __version__:
            cfg["version"] = __version__
            changed = True
        return changed

    def save(self) -> bool:
        """Atomically write the config to disk. Never leaves a partial file."""
        tmp_file = self.config_file.with_suffix(".json.tmp")
        try:
            payload = json.dumps(self._config, indent=4, ensure_ascii=False)
            with open(tmp_file, "w", encoding="utf-8", newline="\n") as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_file, self.config_file)
            return True
        except Exception:
            log.exception("Could not save config to %s", self.config_file)
            try:
                if tmp_file.exists():
                    tmp_file.unlink()
            except Exception:
                log.debug("Could not remove temporary config file", exc_info=True)
            return False

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    def get(self, key: str, default: Any = None) -> Any:
        return self._config.get(key, default)

    def set(self, key: str, value: Any, auto_save: bool = True) -> None:
        self._config[key] = value
        if auto_save:
            self.save()

    def update(self, new_data: dict[str, Any], auto_save: bool = True) -> None:
        self._config.update(new_data)
        if auto_save:
            self.save()

    @property
    def all(self) -> dict[str, Any]:
        return deepcopy(self._config)

    # ------------------------------------------------------------------
    # API key helpers (DPAPI at rest)
    # ------------------------------------------------------------------
    def get_api_key(self) -> str:
        token = self._config.get("gemini_api_key_enc", "")
        if token:
            return unprotect_secret(str(token))
        # Very old configs may still have plaintext if migration did not save.
        return str(self._config.get("gemini_api_key", "") or "")

    def set_api_key(self, api_key: str, auto_save: bool = True) -> None:
        cleaned = (api_key or "").strip()
        self._config["gemini_api_key_enc"] = protect_secret(cleaned)
        self._config.pop("gemini_api_key", None)
        if auto_save:
            self.save()

    def has_api_key(self) -> bool:
        return bool(self.get_api_key().strip())

    # ------------------------------------------------------------------
    # Doomscroll snooze helpers
    # ------------------------------------------------------------------
    def is_doomscroll_snoozed(self) -> bool:
        try:
            return time.time() < float(self._config.get("doomscroll_snooze_until", 0) or 0)
        except (TypeError, ValueError):
            return False

    def snooze_doomscroll(self, minutes: int) -> float:
        until = time.time() + max(1, int(minutes)) * 60
        self.set("doomscroll_snooze_until", until)
        return until

    def clear_doomscroll_snooze(self) -> None:
        if self._config.get("doomscroll_snooze_until"):
            self.set("doomscroll_snooze_until", 0.0)

    def reset_to_defaults(self) -> None:
        """Restore default preferences while keeping secrets and consent intact.

        The encrypted API key, AI consent record, and last dragged position are
        preserved so resetting appearance/behavior never silently deletes a key
        or revokes/forges consent.
        """
        preserved = {
            key: deepcopy(self._config.get(key, DEFAULT_CONFIG[key]))
            for key in (
                "gemini_api_key_enc",
                "ai_consent_version",
                "ai_consent_granted",
                "last_x_position",
            )
        }
        fresh = deepcopy(DEFAULT_CONFIG)
        fresh.update(preserved)
        fresh["version"] = __version__
        self._config = fresh
        self.save()
