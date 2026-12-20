"""Tests for procedural WAV synthesis, caching, volume and playback guards."""

import io
import math
import struct
import threading
import time
import wave

from da_goose import sound_effects as se
from da_goose.sound_effects import SoundFX, _finalize_samples


def _decode_wav(wav_bytes: bytes) -> tuple[int, int, int, tuple[int, ...]]:
    with wave.open(io.BytesIO(wav_bytes), "rb") as w:
        channels = w.getnchannels()
        width = w.getsampwidth()
        rate = w.getframerate()
        frames = w.getnframes()
        values = struct.unpack(f"<{frames}h", w.readframes(frames))
    return channels, width, rate, values


def test_honk_and_effect_wavs_are_valid_and_clean():
    names = [
        "get_whaack_loud",
        "get_whaack_warble",
        "get_peep_gosling",
        "get_capture_wav",
    ]
    for name in names:
        wav_bytes = getattr(SoundFX, name)()
        channels, width, rate, values = _decode_wav(wav_bytes)
        assert channels == 1
        assert width == 2
        assert rate == se.SAMPLE_RATE
        assert len(values) > 500
        peak = max(abs(v) for v in values) / 32768.0
        rms = math.sqrt(sum((v / 32768.0) ** 2 for v in values) / len(values))
        dc = abs(sum(values) / len(values)) / 32768.0
        assert peak <= se.DEFAULT_PEAK_CAP + 0.01
        assert rms > 0.02
        assert dc < 0.01
        # Fade in/out keeps the first/last samples close to zero.
        assert abs(values[0]) <= 600
        assert abs(values[-1]) <= 600


def test_honk_variants_differ_and_are_cached():
    first = SoundFX.get_whaack_loud()
    variants = SoundFX._variants["whaack_loud"]
    assert len(variants) == 3
    assert len(set(variants)) == 3
    assert first in variants
    # Repeated calls pick from the same cached variant list; fixed effects are
    # returned as identical cached bytes.
    assert all(SoundFX.get_whaack_loud() in variants for _ in range(5))
    assert SoundFX._variants["whaack_loud"] is variants
    assert SoundFX.get_capture_wav() is SoundFX.get_capture_wav()


def test_finalize_samples_removes_dc_and_fades():
    raw = [0.25 + 0.2 * math.sin(i * 0.1) for i in range(2205)]
    out = _finalize_samples(raw, sample_rate=22050, target_rms=0.17, peak_cap=0.92)
    assert abs(sum(out) / len(out)) < 1e-3
    assert abs(out[0]) < 0.01 and abs(out[-1]) < 0.01
    assert max(abs(s) for s in out) <= 0.92 + 1e-9
    assert _finalize_samples([], 22050) == []


def test_volume_scaling_and_cache():
    original = SoundFX.get_whaack_loud()
    SoundFX.configure(True, 1.0)
    assert SoundFX._scale_wav_volume("voltest", original) is original

    SoundFX.configure(True, 0.5)
    half = SoundFX._scale_wav_volume("voltest", original)
    _, _, _, orig_vals = _decode_wav(original)
    _, _, _, half_vals = _decode_wav(half)
    assert len(half_vals) == len(orig_vals)
    assert max(abs(v) for v in half_vals) <= max(abs(v) for v in orig_vals) // 2 + 2
    assert max(abs(v) for v in half_vals) > 100
    assert SoundFX._scale_wav_volume("voltest", original) is half

    SoundFX.configure(True, 0.0)
    assert SoundFX._scale_wav_volume("voltest", original) == b""


def test_playback_respects_disabled_and_rate_limits(monkeypatch):
    wav_bytes = SoundFX.get_capture_wav()
    started = threading.Event()
    release = threading.Event()
    calls: list[bytes] = []

    class FakeWinsound:
        SND_MEMORY = 0x0004

        @staticmethod
        def PlaySound(data, flags):
            calls.append(data)
            started.set()
            release.wait(2.0)

    monkeypatch.setattr(se, "winsound", FakeWinsound)
    monkeypatch.setattr(se, "HAS_WINSOUND", True)

    SoundFX.configure(False, 0.7)
    assert SoundFX.play_wav_bytes_async(wav_bytes, key="capture") is False
    assert calls == []

    SoundFX.configure(True, 0.7)
    SoundFX._playing = False
    SoundFX._last_play = 0.0
    SoundFX._last_play_by_key.clear()
    assert SoundFX.play_wav_bytes_async(wav_bytes, key="capture") is True
    assert started.wait(2.0)
    # While the first sound is still playing, a second request is dropped.
    assert SoundFX.play_wav_bytes_async(wav_bytes, key="capture") is False
    release.set()
    deadline = time.monotonic() + 2.0
    while SoundFX._playing and time.monotonic() < deadline:
        time.sleep(0.01)
    assert SoundFX._playing is False
    assert len(calls) == 1

    # Per-key rate limiting blocks an immediate replay even after finishing.
    SoundFX._playing = False
    assert SoundFX.play_wav_bytes_async(wav_bytes, key="capture", min_interval=5.0) is False
    assert len(calls) == 1
