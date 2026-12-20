"""Shared application constants."""

from __future__ import annotations

# Curated list of multimodal Gemini API models verified against
# https://ai.google.dev/gemini-api/docs/models (checked December 2026).
# Users can also type a custom model ID in Settings if Google publishes a new one.
GEMINI_MODELS: list[tuple[str, str]] = [
    ("Gemini 3.8 Flash (Recommended)", "gemini-3.8-flash"),
    ("Gemini 3.6 Flash", "gemini-3.6-flash"),
    ("Gemini 3.5 Flash-Lite (Fastest / Cheapest)", "gemini-3.5-flash-lite"),
    ("Gemini Helium", "gemini-helium"),
]
DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"

# Retired / deprecated IDs that should be migrated on upgrade.
RETIRED_MODEL_REPLACEMENTS: dict[str, str] = {
    "gemini-1.5-flash": "gemini-3.8-flash",
    "gemini-1.5-pro": "gemini-3.8-flash",
    "gemini-1.0-pro": "gemini-3.8-flash",
    "gemini-2.0-flash": "gemini-3.8-flash",
    "gemini-2.0-flash-lite": "gemini-3.8-flash",
    # gemini-2.5-flash is deprecated and now routes to 3.5-flash-lite; migrate
    # explicitly so the UI shows a supported model.
    "gemini-2.5-flash": "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite": "gemini-3.5-flash-lite",
    "gemini-2.5-pro": "gemini-3.8-flash",
}

# Bump when the privacy/consent text changes materially.
AI_CONSENT_VERSION = 1
