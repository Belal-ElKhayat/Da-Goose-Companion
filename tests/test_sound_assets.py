"""Objective audio QA, manifest coverage and release-gate tests for sound assets."""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _load_tool(name: str):
    path = ROOT / "tools" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


mgs = _load_tool("make_goose_sounds")
gate = _load_tool("check_release_ready")

SOUND_DIR = ROOT / "assets" / "sounds"
SOURCE_DIR = SOUND_DIR / "source"
DEFAULT_DIR = SOUND_DIR / "default"
LICENSES = SOUND_DIR / "LICENSES.md"


def test_sources_are_configured_by_role_and_present():
    config = mgs.load_config()
    assert config.roles == {
        "normal": ["Goose-Honk.mp3"],
        "angry": ["204337__wjoojoo__cibolo_geese09.wav"],
        "gosling": ["581153__chunaawchika09__baby-goose.aiff"],
    }
    for files in config.roles.values():
        for filename in files:
            assert (SOURCE_DIR / filename).is_file(), f"missing source {filename}"
    normal_meta = config.sources["Goose-Honk.mp3"].meta
    assert "CC0" in normal_meta["license"]
    assert normal_meta["author"] == "jahjahjahjah"
    assert "805297" in normal_meta["url"]
    # Source 2 and 3 attribution is filled from the owner-confirmed Freesound pages.
    for filename, suffix, author in (
        ("204337__wjoojoo__cibolo_geese09.wav", "204337", "wjoojoo"),
        ("581153__chunaawchika09__baby-goose.aiff", "581153", "ChunaawChika09"),
    ):
        meta = config.sources[filename].meta
        joined = " ".join(str(meta.get(k, "")) for k in ("author", "license", "url"))
        assert "TO BE FILLED BY OWNER" not in joined
        assert meta["author"] == author
        assert "CC0" in meta["license"]
        assert suffix in meta["url"]
        assert meta["url"].startswith("https://freesound.org/")


def test_config_validation_requires_known_assigned_sources_and_windows(tmp_path):
    raw = json.loads((ROOT / "tools" / "sound_sources.json").read_text(encoding="utf-8"))
    raw["roles"]["angry"] = ["missing.wav"]
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(raw), encoding="utf-8")
    try:
        mgs.load_config(bad)
    except ValueError as exc:
        assert "missing.wav" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("unknown source reference should be rejected")

    raw = json.loads((ROOT / "tools" / "sound_sources.json").read_text(encoding="utf-8"))
    raw["sources"]["204337__wjoojoo__cibolo_geese09.wav"]["extraction"]["windows"] = [
        {"start": 3.0, "end": 2.0}
    ]
    bad2 = tmp_path / "bad2.json"
    bad2.write_text(json.dumps(raw), encoding="utf-8")
    try:
        mgs.load_config(bad2)
    except ValueError as exc:
        assert "invalid window" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("invalid extraction window should be rejected")


def test_inspect_all_three_sources_measures_each_role():
    config = mgs.load_config()
    recordings = mgs.discover_sources(SOURCE_DIR, config)
    assert [r.role for r in recordings] == ["normal", "angry", "gosling"]
    by_role = {r.role: mgs.inspect_source(r) for r in recordings}

    normal = by_role["normal"]
    assert normal["active_regions"] == 1
    assert 0.5 <= normal["duration_s"] <= 0.8
    assert normal["peak_dbfs"] < -10.0
    assert normal["clipped_samples"] == 0

    angry = by_role["angry"]
    assert angry["active_regions"] >= 8  # multi-call field recording
    assert angry["duration_s"] > 10.0
    assert angry["channels"] == 2

    gosling = by_role["gosling"]
    assert gosling["active_regions"] >= 3
    assert 2.0 <= gosling["duration_s"] <= 3.0
    assert gosling["channels"] == 1
    # The .aiff is actually RIFF/WAVE PCM and must decode without clipping.
    assert gosling["bit_depth"] == 16
    assert gosling["clipped_samples"] == 0


def test_default_pack_contains_expected_generated_files_and_passes_audio_qa():
    config = mgs.load_config()
    recordings = mgs.discover_sources(SOURCE_DIR, config)
    clips = mgs.build_pack(recordings, config)
    assert len(clips) == 19
    expected = {
        "honk_01.wav",
        "honk_02.wav",
        "honk_03.wav",
        "honk_04.wav",
        "honk_05.wav",
        "honk_06.wav",
        "honk_short_01.wav",
        "honk_short_02.wav",
        "honk_short_03.wav",
        "honk_happy.wav",
        "honk_angry_01.wav",
        "honk_angry_02.wav",
        "honk_angry_03.wav",
        "honk_angry_04.wav",
        "gosling_peep_01.wav",
        "gosling_peep_02.wav",
        "gosling_peep_03.wav",
        "thud_tackle.wav",
        "capture_blip.wav",
    }
    assert {c.filename for c in clips} == expected
    actual = {p.name for p in DEFAULT_DIR.glob("*.wav")}
    assert actual == expected
    assert not (DEFAULT_DIR / "honk_long.wav").exists()

    # Source role usage: real angry/gosling recordings are primaries.
    by_name = {c.filename: c for c in clips}
    for i in range(1, 7):
        assert by_name[f"honk_0{i}.wav"].source_role == "normal"
    for i in range(1, 5):
        assert by_name[f"honk_angry_0{i}.wav"].source_role == "angry"
    for i in range(1, 4):
        assert by_name[f"gosling_peep_0{i}.wav"].source_role == "gosling"
    assert by_name["capture_blip.wav"].source_role == "synthesized"
    # Angry/gosling variants must not be derived from the normal honk.
    assert "Goose-Honk" not in by_name["honk_angry_01.wav"].method
    assert "Goose-Honk" not in by_name["gosling_peep_01.wav"].method
    # Double-honk recipe is present.
    assert "double-honk" in by_name["honk_angry_04.wav"].method.lower()

    results = mgs.check_pack(DEFAULT_DIR)
    failures = [r for r in results if not r.ok]
    assert failures == [], "\n".join(f"{r.filename}: {r.problems}" for r in failures)
    # 19 per-file checks, no family spread failures.
    assert len([r for r in results if not r.filename.endswith("(family)")]) == 19


def test_loudness_offsets_are_deliberate_and_documented():
    # Base target -17 dBFS; angry deliberately +2 dB, gosling peeps -4 dB.
    assert mgs.GROUP_RMS_DB["honk"] == -17.0
    assert mgs.GROUP_RMS_DB["honk_happy"] == -17.0
    assert mgs.GROUP_RMS_DB["honk_short"] == -19.0
    assert mgs.GROUP_RMS_DB["honk_angry"] == -15.0
    assert mgs.GROUP_RMS_DB["gosling_peep"] == -21.0
    assert mgs.GROUP_RMS_DB["capture_blip"] == -21.0

    measured = {}
    for name in (
        "honk_01.wav",
        "honk_short_01.wav",
        "honk_happy.wav",
        "honk_angry_01.wav",
        "gosling_peep_01.wav",
        "thud_tackle.wav",
        "capture_blip.wav",
    ):
        result = mgs.analyze_wav_file(DEFAULT_DIR / name)
        assert result.ok, result.problems
        measured[name] = result.measurements
        assert result.measurements["peak_dbfs"] <= -1.0 + 0.001
        assert result.measurements["head_peak"] <= 2
        assert result.measurements["tail_peak"] <= 2
        assert result.measurements["dc"] <= 0.0005
    assert abs(measured["honk_angry_01.wav"]["rms_dbfs"] - -15.0) <= 0.05
    assert abs(measured["gosling_peep_01.wav"]["rms_dbfs"] - -21.0) <= 0.05
    assert (
        measured["honk_angry_01.wav"]["rms_dbfs"]
        - measured["gosling_peep_01.wav"]["rms_dbfs"]
        - 6.0
    ) == pytest.approx(0.0, abs=0.1)


def test_licenses_manifest_covers_every_wav_and_has_source_metadata():
    text = LICENSES.read_text(encoding="utf-8")
    wavs = {p.name for p in DEFAULT_DIR.glob("*.wav")}
    assert gate.check_manifest_coverage(text, DEFAULT_DIR) == []
    listed = gate.manifest_wav_names(text)
    assert listed == wavs
    # All three source recordings are documented by filename with their filled
    # owner-confirmed attribution; no pending placeholder remains.
    for filename in (
        "Goose-Honk.mp3",
        "204337__wjoojoo__cibolo_geese09.wav",
        "581153__chunaawchika09__baby-goose.aiff",
    ):
        assert filename in text
    assert "CC0" in text
    assert gate.PLACEHOLDER not in text
    for author in ("jahjahjahjah", "ChunaawChika09", "wjoojoo"):
        assert author in text
    assert "freesound.org/people/" in text
    for sound_id in ("805297", "581153", "204337"):
        assert sound_id in text


def test_release_gate_blocks_pending_rows_and_passes_when_filled(tmp_path):
    manifest = (
        "# Test manifest\n\n"
        "| File | Derived from | Method | License | Attribution |\n"
        "|------|--------------|--------|---------|-------------|\n"
    )
    wav_rows = "".join(
        f"| `{p.name}` | test | recipe | CC0 | author |\n" for p in sorted(DEFAULT_DIR.glob("*.wav"))
    )
    pending_manifest = manifest + "| source x | y | z | TO BE FILLED BY OWNER: source URL / author / license | x |\n" + wav_rows
    assert len(gate.find_pending_rows(pending_manifest)) == 1
    assert gate.find_pending_rows(manifest + wav_rows) == []

    root = tmp_path / "root"
    shutil.copytree(DEFAULT_DIR, root / "assets" / "sounds" / "default")
    manifest_path = root / "assets" / "sounds" / "LICENSES.md"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)

    manifest_path.write_text(pending_manifest, encoding="utf-8")
    problems = gate.run_gate(root)
    assert any("unresolved license/attribution" in p for p in problems)

    filled_manifest = manifest + wav_rows
    manifest_path.write_text(filled_manifest, encoding="utf-8")
    assert gate.run_gate(root) == []
    assert gate.main(["--root", str(root)]) == 0

    # Missing manifest row is caught.
    manifest_path.write_text(manifest + wav_rows.replace("| `capture_blip.wav` | test | recipe | CC0 | author |\n", ""), encoding="utf-8")
    problems = gate.run_gate(root)
    assert any("missing from LICENSES.md manifest" in p for p in problems)

    # Extra manifest row without a bundled WAV is caught.
    extra = manifest + wav_rows + "| `ghost.wav` | test | recipe | CC0 | author |\n"
    manifest_path.write_text(extra, encoding="utf-8")
    problems = gate.run_gate(root)
    assert any("rows without a bundled WAV" in p for p in problems)

    # Corrupted WAV is caught by audio QA.
    manifest_path.write_text(filled_manifest, encoding="utf-8")
    (root / "assets" / "sounds" / "default" / "honk_01.wav").write_bytes(b"broken")
    problems = gate.run_gate(root)
    assert any("honk_01.wav" in p for p in problems)


def test_print_manifest_produces_one_row_per_clip(capsys):
    config = mgs.load_config()
    recordings = mgs.discover_sources(SOURCE_DIR, config)
    clips = mgs.build_pack(recordings, config)
    mgs._print_manifest(recordings, clips)
    out = capsys.readouterr().out
    rows = [line for line in out.splitlines() if line.startswith("| `")]
    assert len(rows) == 19
    for clip in clips:
        assert any(f"`{clip.filename}`" in row for row in rows)
