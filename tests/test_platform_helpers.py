"""Tests for anchor math, update helpers, constants, speech timing, version sync."""

import re
from pathlib import Path

from da_goose import __version__
from da_goose.constants import (
    AI_CONSENT_VERSION,
    DEFAULT_GEMINI_MODEL,
    GEMINI_MODELS,
    RETIRED_MODEL_REPLACEMENTS,
)
from da_goose.speech_bubble import _calc_read_duration
from da_goose.updater import is_newer_version, parse_latest_release, parse_version
from da_goose.win_utils import (
    ABE_BOTTOM,
    ABE_LEFT,
    ABE_RIGHT,
    ABE_TOP,
    TaskbarInfo,
    clamp,
    compute_anchor,
    get_taskbar_info,
)


# ---------------------------------------------------------------------------
# Anchor math
# ---------------------------------------------------------------------------
def test_compute_anchor_all_taskbar_edges():
    assert compute_anchor(0, 0, 0, 0, 1920, 1040, 320, 270, TaskbarInfo(ABE_BOTTOM), None) == (1510, 775)
    assert compute_anchor(0, 0, 0, 40, 1920, 1080, 320, 270, TaskbarInfo(ABE_TOP), None) == (1510, 35)
    assert compute_anchor(0, 0, 48, 0, 1920, 1080, 320, 270, TaskbarInfo(ABE_LEFT), None) == (48, 815)
    assert compute_anchor(0, 0, 0, 0, 1872, 1080, 320, 270, TaskbarInfo(ABE_RIGHT), None) == (1552, 815)


def test_compute_anchor_autohide_and_saved_x_clamping():
    assert compute_anchor(
        0, 0, 0, 0, 1920, 1080, 320, 270, TaskbarInfo(ABE_BOTTOM, True, 48), None
    ) == (1510, 767)
    assert compute_anchor(0, 0, 0, 0, 1920, 1040, 320, 270, TaskbarInfo(ABE_BOTTOM), 99999) == (1600, 775)
    assert compute_anchor(0, 0, 0, 0, 1920, 1040, 320, 270, TaskbarInfo(ABE_BOTTOM), -500) == (0, 775)
    assert compute_anchor(0, 0, 0, 0, 1920, 1040, 320, 270, TaskbarInfo(ABE_BOTTOM), 400) == (400, 775)
    assert clamp(5, 10, 2) == 10


def test_get_taskbar_info_shape():
    info = get_taskbar_info()
    assert isinstance(info, TaskbarInfo)
    assert info.edge in (ABE_LEFT, ABE_TOP, ABE_RIGHT, ABE_BOTTOM)
    assert info.thickness >= 0


# ---------------------------------------------------------------------------
# Updater helpers
# ---------------------------------------------------------------------------
def test_version_helpers():
    assert parse_version("v1.2.3") == (1, 2, 3)
    assert parse_version("1.2.3-beta.1") == (1, 2, 3)
    assert parse_version("nonsense") == (0,)
    assert is_newer_version("v1.1.0", "1.0.0")
    assert not is_newer_version("v1.0.0", "1.0.0")
    assert not is_newer_version("1.0", "1.0.0")
    assert is_newer_version("1.0.1", "1.0")


def test_parse_latest_release():
    tag, url = parse_latest_release({"tag_name": "v1.2.0", "html_url": "https://example.test/rel"})
    assert tag == "v1.2.0"
    assert url == "https://example.test/rel"
    for bad in ({}, {"tag_name": ""}, "not a dict", None):
        try:
            parse_latest_release(bad)
        except ValueError:
            pass
        else:  # pragma: no cover - assertion helper
            raise AssertionError(f"expected ValueError for {bad!r}")


# ---------------------------------------------------------------------------
# Constants / branding / version sync
# ---------------------------------------------------------------------------
def test_model_constants():
    model_ids = [mid for _label, mid in GEMINI_MODELS]
    assert DEFAULT_GEMINI_MODEL in model_ids
    assert len(model_ids) == len(set(model_ids))
    assert set(RETIRED_MODEL_REPLACEMENTS.values()) <= set(model_ids)
    assert "gemini-1.5-flash" not in model_ids
    assert AI_CONSENT_VERSION >= 1


def test_release_version_files_in_sync():
    root = Path(__file__).resolve().parent.parent
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)

    version_parts = tuple(int(p) for p in __version__.split(".")) + (0,)
    version_info = root / "assets" / "version_info.txt"
    if version_info.exists():
        text = version_info.read_text(encoding="utf-8")
        match = re.search(r"filevers=\((\d+), (\d+), (\d+), (\d+)\)", text)
        assert match is not None
        assert tuple(int(g) for g in match.groups()) == version_parts
        assert f'StringStruct("ProductVersion", "{__version__}")' in text

    iss = root / "installer" / "DaGooseCompanion.iss"
    if iss.exists():
        text = iss.read_text(encoding="utf-8", errors="replace")
        assert f'#define MyAppVersion "{__version__}"' in text


def test_no_trademarked_or_outdated_strings():
    root = Path(__file__).resolve().parent.parent
    banned = [
        "Untitled Goose Theft",
        "Super Saiyan",
        "Cyberpunk 2077",
        "22+",
        "11+",
    ]
    paths = list((root / "da_goose").glob("*.py")) + [root / "README.md"]
    for path in paths:
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for term in banned:
            assert term not in text, f"{term!r} found in {path.name}"
    from da_goose.goose_painter import ALL_IDLE_ACTIONS, SKINS

    assert len(ALL_IDLE_ACTIONS) == 22
    assert len(SKINS) == 11


# ---------------------------------------------------------------------------
# Speech bubble timing
# ---------------------------------------------------------------------------
def test_read_duration_bounds():
    assert _calc_read_duration("", ai_response=False) == 4.0
    assert _calc_read_duration("Honk!", ai_response=True) == 8.0
    long_text = "word " * 120
    assert _calc_read_duration(long_text, ai_response=False) == 14.0
    assert _calc_read_duration(long_text, ai_response=True) == 22.0
    medium = "one two three four five six seven eight nine ten"
    assert 4.0 < _calc_read_duration(medium, ai_response=False) < 14.0
