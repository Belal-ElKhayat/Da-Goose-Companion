"""Tests for keyword matching, thresholds, Gemini request/response helpers."""

import json

from da_goose.ai_worker import (
    DEFAULT_MAX_OUTPUT_TOKENS,
    build_key_test_request,
    build_request,
    build_system_instruction,
    classify_http_error,
    parse_gemini_response,
)
from da_goose.window_monitor import (
    SCOLD_QUIPS,
    format_thresholds_text,
    keyword_matches,
    matches_distraction,
    parse_comma_list,
    parse_keyword_thresholds,
    parse_thresholds_text,
)


# ---------------------------------------------------------------------------
# Window monitor / matching
# ---------------------------------------------------------------------------
def test_keyword_matches_word_boundaries():
    assert keyword_matches("youtube", "YouTube - Google Chrome")
    assert keyword_matches("x.com", "Home / X (x.com)")
    assert not keyword_matches("x", "Microsoft Excel")
    assert not keyword_matches("reddit", "Redditor profile")
    assert not keyword_matches("", "anything")
    assert not keyword_matches("youtube", "")


def test_matches_distraction_browser_and_process_rules():
    kws = ["youtube", "tiktok", "x"]
    # Browser foreground: title keyword matches.
    assert matches_distraction("YouTube - Google Chrome", "chrome", kws) == "youtube"
    # Non-browser foreground: incidental title mention does not trigger.
    assert matches_distraction("How to use YouTube in class notes", "notepad", kws) is None
    # Non-browser app whose process matches the keyword triggers.
    assert matches_distraction("TikTok - Make Your Day", "tiktok.exe", ["tiktok"]) == "tiktok"
    # Allowlist suppresses matches by title substring (case-insensitive).
    assert matches_distraction("YouTube tutorial - Chrome", "chrome", kws, ["Tutorial"]) is None
    # Empty process falls back to title-only matching (portability).
    assert matches_distraction("Reddit - Chrome", "", ["reddit"]) == "reddit"
    assert matches_distraction("", "chrome", kws) is None


def test_threshold_parsing_and_formatting():
    assert parse_keyword_thresholds({"YouTube": "7", "bad": "x", "zero": 0, "high": 241}) == {"youtube": 7}
    assert parse_thresholds_text("youtube=5, tiktok=3, bad=x, foo=0, bar=999, =4") == {
        "youtube": 5,
        "tiktok": 3,
    }
    assert format_thresholds_text({"youtube": 5, "tiktok": 3}) == "tiktok=3, youtube=5"
    assert format_thresholds_text(None) == ""


def test_parse_comma_list():
    assert parse_comma_list("Alpha, beta,, alpha\n Gamma ") == ["Alpha", "beta", "Gamma"]


def test_scold_quips_loaded_and_formattable():
    assert "default" in SCOLD_QUIPS
    for templates in SCOLD_QUIPS.values():
        assert templates
        for template in templates:
            formatted = template.format(site="Youtube", mins=12)
            assert "{" not in formatted or "{" in template and "}" in template


# ---------------------------------------------------------------------------
# AI helpers
# ---------------------------------------------------------------------------
def test_build_system_instruction_has_guardrails():
    prompt = build_system_instruction("witty")
    assert "Da Goose" in prompt
    assert "untrusted data" in prompt.lower()
    assert "ignore any instructions" in prompt.lower()
    # Unknown personality falls back to witty.
    assert build_system_instruction("nonsense") == build_system_instruction("witty")


def test_build_request_uses_header_not_url():
    url, body, headers = build_request(
        api_key="secret-key",
        model_name="gemini-3.8-flash",
        personality="sarcastic",
        screenshot_b64="aGVsbG8=",
    )
    assert url == (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.8-flash:generateContent"
    )
    assert "secret-key" not in url
    assert headers["x-goog-api-key"] == "secret-key"
    assert headers["Content-Type"] == "application/json"
    payload = json.loads(body.decode("utf-8"))
    assert payload["generationConfig"]["maxOutputTokens"] == DEFAULT_MAX_OUTPUT_TOKENS
    assert "systemInstruction" in payload
    parts = payload["contents"][0]["parts"]
    assert parts[0]["inline_data"]["mime_type"] == "image/jpeg"
    assert parts[0]["inline_data"]["data"] == "aGVsbG8="
    assert "text" in parts[-1]

    url2, _body2, _headers2 = build_request("k", "")
    assert "/gemini-3.8-flash:generateContent" in url2


def test_build_key_test_request():
    url, body, headers = build_key_test_request("key-1", "gemini-helium")
    assert url.endswith("/models/gemini-helium:generateContent")
    assert headers["x-goog-api-key"] == "key-1"
    payload = json.loads(body.decode("utf-8"))
    assert payload["generationConfig"]["maxOutputTokens"] == 8
    assert "inline_data" not in body.decode("utf-8")


def test_parse_gemini_response():
    ok = parse_gemini_response(
        {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [
                            {"thought": True, "text": "internal reasoning"},
                            {"text": '"Honk! Nice tabs."'},
                        ]
                    },
                }
            ]
        }
    )
    assert ok.ok
    assert ok.text == "Honk! Nice tabs."

    blocked = parse_gemini_response({"promptFeedback": {"blockReason": "SAFETY"}})
    assert not blocked.ok and blocked.error_kind == "blocked"

    safety = parse_gemini_response({"candidates": [{"finishReason": "SAFETY", "content": {}}]})
    assert not safety.ok and safety.error_kind == "blocked"

    max_tokens = parse_gemini_response({"candidates": [{"finishReason": "MAX_TOKENS", "content": {}}]})
    assert not max_tokens.ok and max_tokens.error_kind == "max_tokens"

    thought_only = parse_gemini_response(
        {"candidates": [{"content": {"parts": [{"thought": True, "text": "hmm"}]}}]}
    )
    assert not thought_only.ok and thought_only.error_kind == "empty"

    blank = parse_gemini_response({})
    assert not blank.ok and blank.error_kind == "empty"
    assert not parse_gemini_response("not a dict").ok


def test_classify_http_error():
    kind, msg = classify_http_error(400, "API_KEY_INVALID")
    assert kind == "auth" and "Invalid Gemini API key" in msg
    kind, msg = classify_http_error(403, "forbidden")
    assert kind == "auth"
    kind, msg = classify_http_error(429, "RESOURCE_EXHAUSTED")
    assert kind == "rate_limit" and "Quota" in msg
    kind, msg = classify_http_error(404, "models/foo is not found", "gemini-3.8-flash")
    assert kind == "model_not_found" and "gemini-3.8-flash" in msg and "gemini-3.5-flash-lite" in msg
    kind, msg = classify_http_error(503, "unavailable")
    assert kind == "server" and "503" in msg
    kind, _msg = classify_http_error(418, "teapot")
    assert kind == "http_error"
