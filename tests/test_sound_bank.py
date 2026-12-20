"""Tests for the file-backed SoundBank, pack rules and SoundFX fallbacks."""

from __future__ import annotations

import math
import struct
import sys
import wave
from pathlib import Path

import pytest

from da_goose import resources, sound_bank
from da_goose.sound_bank import (
    PACK_DEFAULT,
    PACK_USER,
    PlayStatus,
    SoundBank,
    build_pack_groups,
    group_for_stem,
    normalize_pack,
    pick_next_file,
    scan_sound_dir,
    validate_wav_file,
)
from da_goose.sound_effects import WHAACK_NAMES, SoundFX


def _write_tone(path: Path, *, freq: float = 440.0, seconds: float = 0.05, rate: int = 44100) -> None:
    n = int(seconds * rate)
    frames = b"".join(
        struct.pack("<h", int(12000 * math.sin(2 * math.pi * freq * i / rate))) for i in range(n)
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(frames)


def test_group_for_stem_strips_only_numeric_suffix():
    assert group_for_stem("honk_01") == "honk"
    assert group_for_stem("honk_angry_04") == "honk_angry"
    assert group_for_stem("gosling_peep_01") == "gosling_peep"
    assert group_for_stem("honk_happy") == "honk_happy"
    assert group_for_stem("thud_tackle") == "thud_tackle"
    assert group_for_stem("MyCustom_7") == "mycustom"


def test_normalize_pack_falls_back_to_default():
    assert normalize_pack(None) == PACK_DEFAULT
    assert normalize_pack("") == PACK_DEFAULT
    assert normalize_pack("unknown") == PACK_DEFAULT
    assert normalize_pack("USER") == PACK_USER
    assert normalize_pack(" default ") == PACK_DEFAULT


def test_scan_and_build_pack_groups_user_overrides_whole_group(tmp_path):
    bundled = tmp_path / "bundled"
    user = tmp_path / "user"
    _write_tone(bundled / "honk_01.wav")
    _write_tone(bundled / "honk_02.wav")
    _write_tone(bundled / "gosling_peep_01.wav")
    _write_tone(bundled / "readme.txt")
    _write_tone(user / "honk_99.wav")

    scanned = scan_sound_dir(bundled)
    assert sorted(scanned) == ["gosling_peep", "honk"]
    assert [p.name for p in scanned["honk"]] == ["honk_01.wav", "honk_02.wav"]

    default_groups = build_pack_groups(PACK_DEFAULT, bundled, user)
    assert [p.name for p in default_groups["honk"]] == ["honk_01.wav", "honk_02.wav"]
    assert "gosling_peep" in default_groups

    user_groups = build_pack_groups(PACK_USER, bundled, user)
    # The user's honk set replaces the whole bundled group, but unsupplied
    # groups still come from the bundled pack.
    assert [p.name for p in user_groups["honk"]] == ["honk_99.wav"]
    assert [p.name for p in user_groups["gosling_peep"]] == ["gosling_peep_01.wav"]


def test_validate_wav_file_accepts_short_pcm_and_rejects_bad_files(tmp_path):
    good = tmp_path / "good.wav"
    _write_tone(good)
    assert validate_wav_file(good) is True

    junk = tmp_path / "junk.wav"
    junk.write_bytes(b"not a wav file at all")
    assert validate_wav_file(junk) is False
    assert validate_wav_file(tmp_path / "missing.wav") is False

    # Stereo is accepted, 8-bit is rejected.
    stereo = tmp_path / "stereo.wav"
    with wave.open(str(stereo), "wb") as writer:
        writer.setnchannels(2)
        writer.setsampwidth(2)
        writer.setframerate(44100)
        writer.writeframes(struct.pack("<hhhh", 0, 0, 1000, 1000) * 1000)
    assert validate_wav_file(stereo) is True

    eight_bit = tmp_path / "eight.wav"
    with wave.open(str(eight_bit), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(1)
        writer.setframerate(44100)
        writer.writeframes(b"\x80" * 4000)
    assert validate_wav_file(eight_bit) is False


def test_pick_next_file_never_repeats_previous_when_alternatives_exist(tmp_path):
    import random

    files = [tmp_path / f"honk_{i:02d}.wav" for i in (1, 2, 3)]
    rng = random.Random(7)
    previous = None
    for _ in range(50):
        choice = pick_next_file(files, previous, rng)
        assert choice.name != previous
        previous = choice.name
    assert pick_next_file([files[0]], files[0].name, rng) == files[0]
    assert pick_next_file(files, "honk_02.wav", rng).name in {"honk_01.wav", "honk_03.wav"}


def test_soundbank_selects_user_override_and_falls_back_to_bundled(tmp_path, monkeypatch):
    bundled = tmp_path / "bundled"
    user = tmp_path / "user"
    _write_tone(bundled / "honk_01.wav")
    _write_tone(bundled / "honk_02.wav")
    _write_tone(bundled / "gosling_peep_01.wav")
    _write_tone(user / "honk_01.wav")
    _write_tone(user / "capture_blip.wav")
    # Invalid user gosling file must be skipped and bundled one still used.
    (user / "gosling_peep_bad.wav").write_bytes(b"garbage")

    monkeypatch.setattr(sound_bank, "bundled_sounds_dir", lambda: bundled)
    monkeypatch.setattr(sound_bank, "user_sounds_dir", lambda: user)
    SoundBank.reset_state()

    # Default pack ignores the user folder.
    default_clips = {SoundBank.select_clip("honk", pack="default") for _ in range(12)}
    assert {p.name for p in default_clips} == {"honk_01.wav", "honk_02.wav"}

    # User pack overrides honk/capture groups and keeps bundled gosling fallback.
    honk_clip = SoundBank.select_clip("honk", pack="user")
    assert honk_clip is not None and honk_clip.parent == user and honk_clip.name == "honk_01.wav"
    assert SoundBank.select_clip("capture", pack="user") == user / "capture_blip.wav"
    assert SoundBank.select_clip("gosling", pack="user") == bundled / "gosling_peep_01.wav"
    assert SoundBank.select_clip("nonexistent", pack="user") is None


class _FakeBackend:
    def __init__(self) -> None:
        self.calls: list[tuple[Path, float]] = []
        self.warmed: list[Path] = []
        self.ok = True

    def play_file(self, path: Path, volume: float) -> bool:
        self.calls.append((path, volume))
        return self.ok

    def warm_up(self, files) -> None:
        self.warmed.extend(files)


def test_soundbank_play_event_volume_gating_rates_and_no_repeat(tmp_path, monkeypatch):
    bundled = tmp_path / "bundled"
    _write_tone(bundled / "honk_01.wav")
    _write_tone(bundled / "honk_02.wav")
    _write_tone(bundled / "honk_angry_01.wav")
    monkeypatch.setattr(sound_bank, "bundled_sounds_dir", lambda: bundled)
    backend = _FakeBackend()
    SoundBank.set_backend(backend)
    SoundBank.reset_state()

    # Disabled / zero volume does nothing and never touches the backend.
    SoundFX.configure(False, 0.7, "default")
    assert SoundBank.play_event("honk") == PlayStatus.DISABLED
    SoundFX.configure(True, 0.0, "default")
    assert SoundBank.play_event("honk") == PlayStatus.DISABLED
    assert backend.calls == []

    SoundFX.configure(True, 0.5, "default")
    assert SoundBank.play_event("honk") == PlayStatus.PLAYED
    first = backend.calls[0]
    assert first[0].name in {"honk_01.wav", "honk_02.wav"}
    assert 0.5 * sound_bank.VOLUME_VARIATION[0] <= first[1] <= 0.5 * sound_bank.VOLUME_VARIATION[1]

    # Immediate replay of the same event is rate-limited.
    assert SoundBank.play_event("honk") == PlayStatus.RATE_LIMITED
    assert len(backend.calls) == 1

    # Missing event group returns MISSING (logs once) and never raises.
    assert SoundBank.play_event("explosion") == PlayStatus.MISSING
    SoundBank.reset_state()
    # Advance event timer artificially to test non-repeating selection.
    backend.calls.clear()
    SoundBank._last_play_by_event.clear()
    picks = []
    for _ in range(8):
        SoundBank._last_play_by_event.clear()
        assert SoundBank.play_event("honk") == PlayStatus.PLAYED
        picks.append(backend.calls[-1][0].name)
    assert all(a != b for a, b in zip(picks, picks[1:], strict=False))
    assert set(picks) == {"honk_01.wav", "honk_02.wav"}

    # Backend failure is reported as FAILED, never raised.
    backend.ok = False
    SoundBank.reset_state()
    assert SoundBank.play_event("honk") == PlayStatus.FAILED


def test_soundbank_select_clip_missing_group_and_invalid_files_logged_once(tmp_path, monkeypatch, caplog):
    bundled = tmp_path / "bundled"
    bundled.mkdir()
    (bundled / "honk_01.wav").write_bytes(b"invalid")
    monkeypatch.setattr(sound_bank, "bundled_sounds_dir", lambda: bundled)
    SoundBank.reset_state()
    with caplog.at_level("WARNING", logger="da_goose.sound_bank"):
        assert SoundBank.select_clip("honk", pack="default") is None
        assert SoundBank.select_clip("honk", pack="default") is None
        assert sum("Skipping invalid sound file" in r.message for r in caplog.records) == 1


def test_soundfx_event_fallbacks_and_whaack_names_resolve(monkeypatch):
    calls: list[tuple[str, object]] = []

    def fake_play(cls, wav_data: bytes, key=None, *, min_interval=None):
        calls.append((key or "", wav_data))
        return True

    monkeypatch.setattr(SoundFX, "play_wav_bytes_async", classmethod(fake_play))
    monkeypatch.setattr(SoundBank, "play_event", classmethod(lambda cls, event, **kw: PlayStatus.MISSING))
    monkeypatch.setattr(
        SoundBank, "last_played_file", None
    )

    SoundFX.play_capture()
    SoundFX.play_peep()
    SoundFX.play_explosion()
    SoundFX.play_greet()
    SoundFX.play_chatter()
    SoundFX.play_scold()
    SoundFX.play_nap()
    SoundFX.play_wake()
    assert [key for key, _ in calls] == [
        "capture",
        "peep",
        "explosion",
        "greet",
        "chatter",
        "scold",
        "nap",
        "wake",
    ]
    assert all(isinstance(data, bytes) and len(data) > 100 for _, data in calls)

    # Disabled/rate-limited bank events must not trigger synth fallbacks.
    calls.clear()
    monkeypatch.setattr(SoundBank, "play_event", classmethod(lambda cls, event, **kw: PlayStatus.DISABLED))
    SoundFX.play_capture()
    SoundFX.play_scold()
    SoundFX.play_random_whaack()
    assert calls == []

    # Missing bank events fall back to the 11 synthesized WHAACK variants.
    monkeypatch.setattr(SoundBank, "play_event", classmethod(lambda cls, event, **kw: PlayStatus.MISSING))
    for key, label in WHAACK_NAMES:
        getter = getattr(SoundFX, f"get_{key}")
        assert callable(getter)
        assert isinstance(getter(), bytes) and len(getter()) > 500
        assert label
    assert len(WHAACK_NAMES) == 11
    assert not hasattr(SoundFX, "get_whaack_double")
    assert not hasattr(SoundFX, "get_whaack_bass")
    SoundFX.play_random_whaack()
    assert len(calls) == 1
    assert calls[0][0] in {k for k, _ in WHAACK_NAMES}


def test_soundfx_tackle_and_steal_use_bank_and_synth_layers(monkeypatch):
    events: list[str] = []

    def fake_play_event(cls, event, **kw):
        events.append(event)
        return PlayStatus.PLAYED

    synth: list[str] = []
    monkeypatch.setattr(SoundBank, "play_event", classmethod(fake_play_event))
    monkeypatch.setattr(
        SoundFX,
        "play_wav_bytes_async",
        classmethod(lambda cls, data, key=None, *, min_interval=None: synth.append(key or "") or True),
    )
    SoundFX.play_tackle()
    assert events == ["tackle_thud", "tackle_honk"]
    events.clear()
    SoundFX.play_steal()
    assert events == ["steal"]
    assert synth == ["bell"]


def test_resources_frozen_and_unfrozen_paths(monkeypatch, tmp_path):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert resources.is_frozen() is False
    assert resources.resource_base_dir() == Path(__file__).resolve().parent.parent

    meipass = tmp_path / "meipass"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(meipass), raising=False)
    assert resources.is_frozen() is True
    assert resources.resource_base_dir() == meipass
    assert resources.resource_path("assets", "sounds", "default") == meipass / "assets" / "sounds" / "default"

    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "DaGooseCompanion.exe"))
    assert resources.resource_base_dir() == tmp_path


@pytest.mark.parametrize("pack", ["default", "user"])
def test_soundbank_real_bundled_pack_groups(pack):
    # The repository ships the default pack; user pack still exposes every group
    # (falls back to bundled groups not supplied by the user).
    groups = SoundBank.groups(pack=pack)
    for expected in (
        "honk",
        "honk_short",
        "honk_happy",
        "honk_angry",
        "gosling_peep",
        "thud_tackle",
        "capture_blip",
    ):
        assert expected in groups and groups[expected], f"missing bundled group {expected}"
    assert len(groups["honk"]) == 6
    assert len(groups["honk_angry"]) == 4
    assert len(groups["gosling_peep"]) == 3
