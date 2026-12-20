"""Sound engine for Da Goose Companion: file-backed bank + procedural fallbacks.

The primary sound source is the bundled WAV pack (and optional user override
pack) managed by :mod:`da_goose.sound_bank`: short recordings are preloaded
into a small ``QSoundEffect`` voice pool (or played through ``winsound`` when
QtMultimedia is unavailable) and respect the master enable/volume settings.

All remaining non-honk events (bell, explosion, chomp, ticks, footsteps, ...)
and any missing/failed WAV group fall back to the tamed in-memory synthesized
sounds below (``wave`` + ``struct``, played via ``winsound``).  Every generator
stays cached, volume-scaled, rate-limited and silent-safe when disabled.
"""

from __future__ import annotations

import io
import logging
import math
import random
import struct
import threading
import time
import wave
from collections.abc import Callable, Sequence

from .daily_stats import record_honk

try:
    import winsound

    HAS_WINSOUND = True
except ImportError:  # pragma: no cover - non-Windows
    winsound = None  # type: ignore[assignment]
    HAS_WINSOUND = False

from .sound_bank import PACK_DEFAULT, PlayStatus, SoundBank, normalize_pack

log = logging.getLogger("da_goose.sound")

SAMPLE_RATE = 22050
# Tamed synth fallback loudness (file-backed pack handles primary honks).
DEFAULT_TARGET_RMS = 0.15
DEFAULT_PEAK_CAP = 0.92


# ---------------------------------------------------------------------------
# Pure synthesis helpers
# ---------------------------------------------------------------------------
def _smoothstep(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def _finalize_samples(
    samples: Sequence[float],
    sample_rate: int = SAMPLE_RATE,
    target_rms: float = DEFAULT_TARGET_RMS,
    peak_cap: float = DEFAULT_PEAK_CAP,
) -> list[float]:
    """Remove DC, fade edges and normalize loudness without clipping."""
    n = len(samples)
    if n == 0:
        return []
    data = [float(s) for s in samples]
    mean = sum(data) / n
    if abs(mean) > 1e-12:
        data = [s - mean for s in data]

    # Short edge fades guarantee zero start/end and remove clicks/pops.
    fade_in = max(1, min(n // 4, int(0.002 * sample_rate)))
    fade_out = max(1, min(n // 3, int(0.008 * sample_rate)))
    for i in range(fade_in):
        data[i] *= _smoothstep(i / fade_in)
    for i in range(fade_out):
        data[n - 1 - i] *= _smoothstep(i / fade_out)

    peak = max(abs(s) for s in data)
    if peak < 1e-9:
        return [0.0] * n
    rms = math.sqrt(sum(s * s for s in data) / n)
    target_rms = max(0.01, min(0.5, target_rms))
    peak_cap = max(0.05, min(0.98, peak_cap))
    gain = peak_cap / peak
    if rms > 1e-9:
        gain = min(gain, target_rms / rms)
    return [max(-peak_cap, min(peak_cap, s * gain)) for s in data]


def _create_wav_from_samples(
    samples: Sequence[float],
    sample_rate: int = SAMPLE_RATE,
    target_rms: float = DEFAULT_TARGET_RMS,
    peak_cap: float = DEFAULT_PEAK_CAP,
) -> bytes:
    final = _finalize_samples(samples, sample_rate, target_rms, peak_cap)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        int_samples = [int(max(-1.0, min(1.0, s)) * 32760) for s in final]
        data = struct.pack(f"<{len(int_samples)}h", *int_samples)
        wav_file.writeframes(data)
    return buf.getvalue()


def _honk_samples(
    *,
    duration: float,
    f_start: float,
    f_peak: float,
    f_end: float,
    peak_pos: float = 0.22,
    attack: float = 0.012,
    release: float = 0.025,
    nasal: float = 1.0,
    reed: float = 0.4,
    reed_freq: float = 70.0,
    vibrato_rate: float = 0.0,
    vibrato_cents: float = 0.0,
    drive: float = 1.8,
    noise: float = 0.025,
    harmonics: int = 12,
    variant: int = 1,
    seed: int = 1,
    sample_rate: int = SAMPLE_RATE,
) -> list[float]:
    """Synthesize one goose-like honk.

    A real goose honk is nasal and reedy: a strong pitch glide, harmonic
    energy shaped by nasal formants (~850 Hz, ~2300 Hz, ~3500 Hz), a fast
    amplitude "reed" flutter and a little breath noise.
    """
    # Subtle deterministic variation per variant (-1, 0, +1).
    shift = (variant - 1) * 0.035
    pitch_scale = 1.0 + shift
    duration_scale = 1.0 + (variant - 1) * 0.025
    dur = max(0.04, duration * duration_scale)
    num_samples = int(sample_rate * dur)
    rng = random.Random(seed * 7919 + variant * 104729)
    two_pi = 2.0 * math.pi
    phase = 0.0
    samples: list[float] = []

    for i in range(num_samples):
        t = i / sample_rate
        prog = t / dur

        # Smooth pitch glide: start -> nasal peak -> falling end.
        if prog < peak_pos:
            u = _smoothstep(prog / max(peak_pos, 1e-4))
            freq = f_start + (f_peak - f_start) * u
        else:
            u = _smoothstep((prog - peak_pos) / max(1.0 - peak_pos, 1e-4))
            freq = f_peak + (f_end - f_peak) * u
        freq *= pitch_scale
        if vibrato_rate > 0.0 and vibrato_cents:
            freq *= 2.0 ** ((vibrato_cents / 1200.0) * math.sin(two_pi * vibrato_rate * t))
        phase += two_pi * freq / sample_rate

        # Nasal/reedy harmonic stack shaped by formant resonances.
        value = 0.0
        for k in range(1, harmonics + 1):
            hf = k * freq
            if hf > sample_rate * 0.46:
                break
            formant = (
                1.0
                + nasal * 1.35 * math.exp(-((hf - 850.0) / 420.0) ** 2)
                + nasal * 0.80 * math.exp(-((hf - 2300.0) / 700.0) ** 2)
                + nasal * 0.35 * math.exp(-((hf - 3500.0) / 950.0) ** 2)
            )
            # Slightly roll off upper harmonics for a reedy rather than buzzy tone.
            amp = (1.0 / (k ** 1.12)) * formant
            value += amp * math.sin(k * phase + 0.11 * k * k)

        # Reed flutter (fast amplitude modulation) + slight subharmonic growl.
        if reed:
            flutter = math.sin(two_pi * reed_freq * t + 0.5 * math.sin(two_pi * reed_freq * 0.5 * t))
            value *= 1.0 + reed * 0.32 * flutter

        # Mild saturation adds honk-y edge without raw hard clipping.
        value = math.tanh(drive * value * 0.55)
        if noise:
            value += (rng.random() * 2.0 - 1.0) * noise * (0.4 + 0.6 * prog)

        env = _smoothstep(t / max(attack, 1e-4)) if t < attack else 1.0
        if t > dur - release:
            env *= _smoothstep((dur - t) / max(release, 1e-4))
        # Gentle body decay so the honk settles naturally.
        env *= 1.0 - 0.18 * prog
        samples.append(value * env)
    return samples


# Specs per honk family; _variant transforms them slightly for per-play variation.
# Durations are kept short and soft: these are fallbacks behind the WAV bank.
_HONK_SPECS: dict[str, dict] = {
    "whaack_loud": dict(duration=0.20, f_start=310, f_peak=590, f_end=380, peak_pos=0.20,
                        nasal=1.05, reed=0.45, reed_freq=72, drive=2.0, noise=0.028),
    "whaack_deep": dict(duration=0.22, f_start=175, f_peak=330, f_end=225, peak_pos=0.24,
                        nasal=0.85, reed=0.50, reed_freq=55, drive=1.8, noise=0.022),
    "whaack_high": dict(duration=0.145, f_start=520, f_peak=900, f_end=640, peak_pos=0.18,
                        nasal=1.15, reed=0.35, reed_freq=95, drive=1.6, noise=0.02),
    "whaack_staccato": dict(duration=0.095, f_start=420, f_peak=660, f_end=400, peak_pos=0.16,
                            nasal=1.0, reed=0.45, reed_freq=85, drive=2.1, noise=0.025,
                            attack=0.005, release=0.015),
    "whaack_warble": dict(duration=0.215, f_start=310, f_peak=540, f_end=360, peak_pos=0.22,
                          nasal=1.0, reed=0.50, reed_freq=65, drive=1.8, noise=0.025,
                          vibrato_rate=24.0, vibrato_cents=95.0),
    "whaack_scandalized": dict(duration=0.21, f_start=240, f_peak=760, f_end=640, peak_pos=0.72,
                               nasal=1.05, reed=0.35, reed_freq=75, drive=1.7, noise=0.02),
    "whaack_furious": dict(duration=0.21, f_start=480, f_peak=560, f_end=220, peak_pos=0.14,
                           nasal=1.1, reed=0.65, reed_freq=82, drive=3.0, noise=0.055),
    "whaack_trumpet": dict(duration=0.25, f_start=310, f_peak=490, f_end=430, peak_pos=0.22,
                           nasal=0.65, reed=0.25, reed_freq=60, drive=1.6, noise=0.018,
                           harmonics=16),
    "whaack_squeak": dict(duration=0.09, f_start=780, f_peak=1180, f_end=1040, peak_pos=0.45,
                          nasal=0.55, reed=0.20, reed_freq=110, drive=1.25, noise=0.015,
                          harmonics=8),
    "whaack_bass": dict(duration=0.24, f_start=85, f_peak=165, f_end=92, peak_pos=0.15,
                        nasal=0.50, reed=0.35, reed_freq=38, drive=2.1, noise=0.02,
                        harmonics=9),
}

# Keys are getter suffixes (``SoundFX.get_<key>``) so every entry resolves.
WHAACK_NAMES: list[tuple[str, str]] = [
    ("whaack_loud", "LOUD WHAACK!"),
    ("whaack_deep", "DEEP WHAACK!"),
    ("whaack_high", "SQUEAKY WHAACK!"),
    ("whaack_angry_double", "DOUBLE WHAACK!"),
    ("whaack_staccato", "PUNCHY WHACK!"),
    ("whaack_warble", "WARBLING WHA-A-CK!"),
    ("whaack_scandalized", "SCANDALIZED WHAACK?!"),
    ("whaack_furious", "FURIOUS WHAACK!"),
    ("whaack_trumpet", "TRUMPET HONK!"),
    ("whaack_squeak", "CLOWN SQUEAK!"),
    ("whaack_bass_boom", "BASS BOOM WHAACK!"),
]


class SoundFX:
    """Generates and plays dynamic sound effects with safe caching/limiting."""

    enabled: bool = True
    volume: float = 0.7
    sound_pack: str = PACK_DEFAULT

    _cached_wavs: dict[str, bytes] = {}
    _variants: dict[str, list[bytes]] = {}
    _volume_cache: dict[tuple[str, int], bytes] = {}
    _lock = threading.RLock()

    # Playback coordination
    _playing: bool = False
    _last_play: float = 0.0
    _last_play_by_key: dict[str, float] = {}
    MIN_GLOBAL_INTERVAL = 0.07
    MIN_KEY_INTERVAL = 0.12

    # ------------------------------------------------------------------
    # Configuration / caching / playback
    # ------------------------------------------------------------------
    @classmethod
    def configure(
        cls,
        enabled: bool,
        volume: float | None = None,
        sound_pack: object | None = None,
    ) -> None:
        """Apply user sound settings (called at startup and on settings save)."""
        cls.enabled = bool(enabled)
        if volume is not None:
            try:
                cls.volume = max(0.0, min(1.0, float(volume)))
            except (TypeError, ValueError):
                cls.volume = 0.7
        if sound_pack is not None:
            resolved = normalize_pack(sound_pack)
            if resolved != cls.sound_pack:
                cls.sound_pack = resolved
                SoundBank.invalidate()
            else:
                cls.sound_pack = resolved

    @classmethod
    def _create_wav(
        cls,
        samples: Sequence[float],
        sample_rate: int = SAMPLE_RATE,
        target_rms: float = DEFAULT_TARGET_RMS,
        peak_cap: float = DEFAULT_PEAK_CAP,
    ) -> bytes:
        return _create_wav_from_samples(samples, sample_rate, target_rms, peak_cap)

    @classmethod
    def _get_cached(cls, key: str, generator: Callable[[], bytes]) -> bytes:
        with cls._lock:
            cached = cls._cached_wavs.get(key)
        if cached is not None:
            return cached
        wav = generator()
        with cls._lock:
            existing = cls._cached_wavs.get(key)
            if existing is not None:
                return existing
            cls._cached_wavs[key] = wav
        return wav

    @classmethod
    def _get_variants(cls, key: str, builder: Callable[[int], bytes]) -> list[bytes]:
        with cls._lock:
            cached = cls._variants.get(key)
        if cached is not None:
            return cached
        variants = [builder(idx) for idx in range(3)]
        with cls._lock:
            existing = cls._variants.get(key)
            if existing is not None:
                return existing
            cls._variants[key] = variants
        return variants

    @classmethod
    def _scale_wav_volume(cls, key: str, wav_data: bytes) -> bytes:
        """Scale 16-bit PCM by the master volume, cached per volume percent."""
        pct = int(round(max(0.0, min(1.0, cls.volume)) * 100))
        if pct >= 100:
            return wav_data
        if pct <= 0:
            return b""
        cache_key = (key, pct)
        with cls._lock:
            cached = cls._volume_cache.get(cache_key)
        if cached is not None:
            return cached
        try:
            with wave.open(io.BytesIO(wav_data), "rb") as reader:
                channels = reader.getnchannels()
                width = reader.getsampwidth()
                rate = reader.getframerate()
                frames = reader.readframes(reader.getnframes())
            if width != 2:
                return wav_data
            count = len(frames) // 2
            values = struct.unpack(f"<{count}h", frames[: count * 2])
            factor = pct / 100.0
            scaled = [max(-32768, min(32767, int(v * factor))) for v in values]
            buf = io.BytesIO()
            with wave.open(buf, "wb") as writer:
                writer.setnchannels(channels)
                writer.setsampwidth(2)
                writer.setframerate(rate)
                writer.writeframes(struct.pack(f"<{len(scaled)}h", *scaled))
            result = buf.getvalue()
        except Exception:
            log.debug("Could not scale WAV volume; playing original", exc_info=True)
            return wav_data
        with cls._lock:
            if len(cls._volume_cache) > 128:
                cls._volume_cache.clear()
            cls._volume_cache[cache_key] = result
        return result

    @classmethod
    def play_wav_bytes_async(
        cls,
        wav_data: bytes,
        key: str | None = None,
        *,
        min_interval: float | None = None,
    ) -> bool:
        """Play WAV asynchronously; fail silently when disabled/non-Windows.

        Returns True when playback was scheduled.  A global anti-overlap guard
        and per-sound rate limit keep rapid triggers from spamming/cutting each
        other off.
        """
        if not HAS_WINSOUND or winsound is None or not wav_data:
            return False
        if not cls.enabled or cls.volume <= 0.0:
            return False

        now = time.monotonic()
        interval = cls.MIN_KEY_INTERVAL if min_interval is None else max(0.0, min_interval)
        with cls._lock:
            if cls._playing:
                return False
            if now - cls._last_play < cls.MIN_GLOBAL_INTERVAL:
                return False
            if key and now - cls._last_play_by_key.get(key, 0.0) < interval:
                return False
            cls._playing = True
            cls._last_play = now
            if key:
                cls._last_play_by_key[key] = now

        def _worker():
            try:
                data = cls._scale_wav_volume(key or "anon", wav_data)
                if data:
                    winsound.PlaySound(data, winsound.SND_MEMORY)
            except Exception:
                log.debug("Sound playback failed silently", exc_info=True)
            finally:
                with cls._lock:
                    cls._playing = False

        try:
            threading.Thread(target=_worker, daemon=True, name="DaGooseSound").start()
        except Exception:
            with cls._lock:
                cls._playing = False
            log.debug("Could not start sound thread", exc_info=True)
            return False
        return True

    @classmethod
    def preload(cls) -> None:
        """Generate and cache all sounds (safe to call from a background thread)."""
        cls.get_whaack_loud()
        cls.get_whaack_deep()
        cls.get_whaack_high()
        cls.get_whaack_angry_double()
        cls.get_whaack_staccato()
        cls.get_whaack_warble()
        cls.get_whaack_scandalized()
        cls.get_whaack_furious()
        cls.get_whaack_trumpet()
        cls.get_whaack_squeak()
        cls.get_whaack_bass_boom()
        cls.get_peep_gosling()
        cls.get_bell_ding()
        cls.get_explosion_boom()
        cls.get_chomp_wav()
        cls.get_lighter_wav()
        cls.get_snap_wav()
        cls.get_pop_wav()
        cls.get_dj_beat_wav()
        cls.get_keyboard_clack_wav()
        cls.get_sip_wav()
        cls.get_laser_blast_wav()
        cls.get_megaphone_wav()
        cls.get_capture_wav()

    @classmethod
    def preload_async(cls) -> None:
        """Pre-generate WAV bytes off the GUI thread at startup."""
        def _run():
            try:
                cls.preload()
            except Exception:
                log.debug("Sound preload failed", exc_info=True)

        try:
            threading.Thread(target=_run, daemon=True, name="DaGooseSoundPreload").start()
        except Exception:
            log.debug("Could not start sound preload thread", exc_info=True)

    # ------------------------------------------------------------------
    # Procedural "WHAACK!" honk synthesizers (varied per play)
    # ------------------------------------------------------------------
    @classmethod
    def _honk_variants(cls, kind: str, builder: Callable[[int], bytes]) -> list[bytes]:
        return cls._get_variants(kind, builder)

    @classmethod
    def _make_single_honk(cls, kind: str, variant: int) -> bytes:
        spec = dict(_HONK_SPECS[kind])
        stable_seed = sum((i + 1) * ord(ch) for i, ch in enumerate(kind)) % 9973 + 17
        samples = _honk_samples(variant=variant, seed=stable_seed, **spec)
        return cls._create_wav(samples)

    @classmethod
    def get_whaack_loud(cls) -> bytes:
        """Classic loud comical WHAACK! Strong nasal formant + descending glide."""
        variants = cls._honk_variants("whaack_loud", lambda v: cls._make_single_honk("whaack_loud", v))
        return random.choice(variants)

    @classmethod
    def get_whaack_deep(cls) -> bytes:
        """Deep, grumpy, authoritative WHAACK! Lower pitch with reedy growl."""
        variants = cls._honk_variants("whaack_deep", lambda v: cls._make_single_honk("whaack_deep", v))
        return random.choice(variants)

    @classmethod
    def get_whaack_high(cls) -> bytes:
        """High-pitched, startled squeaky WHAACK!"""
        variants = cls._honk_variants("whaack_high", lambda v: cls._make_single_honk("whaack_high", v))
        return random.choice(variants)

    @classmethod
    def get_whaack_angry_double(cls) -> bytes:
        """Rapid double fire: WHAACK-WHAACK!"""
        def build(variant: int) -> bytes:
            first = _honk_samples(
                duration=0.145, f_start=330, f_peak=610, f_end=400, peak_pos=0.22,
                nasal=0.95, reed=0.45, reed_freq=74, drive=1.9, noise=0.025,
                variant=variant, seed=211,
            )
            second = _honk_samples(
                duration=0.155, f_start=360, f_peak=660, f_end=430, peak_pos=0.22,
                nasal=1.05, reed=0.50, reed_freq=80, drive=2.0, noise=0.028,
                variant=variant, seed=307,
            )
            gap = [0.0] * int(0.035 * SAMPLE_RATE)
            return cls._create_wav(first + gap + second)
        variants = cls._honk_variants("whaack_double", build)
        return random.choice(variants)

    @classmethod
    def get_whaack_staccato(cls) -> bytes:
        """Ultra-fast, punchy WHACK!"""
        variants = cls._honk_variants("whaack_staccato", lambda v: cls._make_single_honk("whaack_staccato", v))
        return random.choice(variants)

    @classmethod
    def get_whaack_warble(cls) -> bytes:
        """Trembling, vibrating WHA-A-A-CK!"""
        variants = cls._honk_variants("whaack_warble", lambda v: cls._make_single_honk("whaack_warble", v))
        return random.choice(variants)

    @classmethod
    def get_whaack_scandalized(cls) -> bytes:
        """Ascending indignant WHAACK?! Like someone insulted its ancestors."""
        variants = cls._honk_variants("whaack_scandalized", lambda v: cls._make_single_honk("whaack_scandalized", v))
        return random.choice(variants)

    @classmethod
    def get_whaack_furious(cls) -> bytes:
        """Raspy, aggressive, overdriven WHAACK!"""
        variants = cls._honk_variants("whaack_furious", lambda v: cls._make_single_honk("whaack_furious", v))
        return random.choice(variants)

    @classmethod
    def get_whaack_trumpet(cls) -> bytes:
        """Majestic brass trumpet honk bugle!"""
        variants = cls._honk_variants("whaack_trumpet", lambda v: cls._make_single_honk("whaack_trumpet", v))
        return random.choice(variants)

    @classmethod
    def get_whaack_squeak(cls) -> bytes:
        """Tiny hilarious clown squeak honk."""
        variants = cls._honk_variants("whaack_squeak", lambda v: cls._make_single_honk("whaack_squeak", v))
        return random.choice(variants)

    @classmethod
    def get_whaack_bass_boom(cls) -> bytes:
        """Sub-bass heavy mega honk."""
        variants = cls._honk_variants("whaack_bass", lambda v: cls._make_single_honk("whaack_bass", v))
        return random.choice(variants)

    # ------------------------------------------------------------------
    # Other existing sounds (character preserved, now cached/finalized)
    # ------------------------------------------------------------------
    @classmethod
    def get_peep_gosling(cls) -> bytes:
        """Tiny cute baby gosling peep!"""
        def build() -> bytes:
            duration = 0.08
            num_samples = int(SAMPLE_RATE * duration)
            samples = []
            for i in range(num_samples):
                t = i / SAMPLE_RATE
                prog = t / duration
                freq = 1400.0 + math.sin(prog * math.pi) * 300.0
                val = math.sin(2.0 * math.pi * freq * t) * math.sin(math.pi * prog)
                samples.append(val * 0.85)
            return cls._create_wav(samples, target_rms=0.10)
        return cls._get_cached("peep_gosling", build)

    @classmethod
    def get_bell_ding(cls) -> bytes:
        """Chime / bell ding when stealing items or ringing bell."""
        def build() -> bytes:
            duration = 0.45
            num_samples = int(SAMPLE_RATE * duration)
            samples = []
            for i in range(num_samples):
                t = i / SAMPLE_RATE
                prog = t / duration
                val = (
                    0.50 * math.sin(2.0 * math.pi * 1580.0 * t)
                    + 0.30 * math.sin(2.0 * math.pi * 3160.0 * t)
                    + 0.20 * math.sin(2.0 * math.pi * 4740.0 * t)
                )
                samples.append(val * math.exp(-7.0 * prog) * 0.9)
            return cls._create_wav(samples)
        return cls._get_cached("bell_ding", build)

    @classmethod
    def get_explosion_boom(cls) -> bytes:
        """Honk bomb explosion boom!"""
        def build() -> bytes:
            duration = 0.55
            num_samples = int(SAMPLE_RATE * duration)
            rng = random.Random(4242)
            samples = []
            for i in range(num_samples):
                t = i / SAMPLE_RATE
                prog = t / duration
                freq = 120.0 * math.exp(-prog * 4.0)
                noise = (rng.random() * 2.0 - 1.0) * math.exp(-prog * 6.0) * 0.5
                val = math.sin(2.0 * math.pi * freq * t) * 0.6 + noise
                samples.append(val * math.exp(-3.5 * prog) * 0.98)
            return cls._create_wav(samples)
        return cls._get_cached("explosion", build)

    @classmethod
    def get_chomp_wav(cls) -> bytes:
        """Crunch / munch sound."""
        def build() -> bytes:
            duration = 0.14
            num_samples = int(SAMPLE_RATE * duration)
            samples = []
            for i in range(num_samples):
                t = i / SAMPLE_RATE
                prog = t / duration
                freq = 340.0 + math.sin(prog * math.pi * 3.5) * 160.0
                val = 0.65 * math.sin(2.0 * math.pi * freq * t) + 0.25 * math.sin(4.0 * math.pi * freq * t)
                samples.append(val * math.exp(-10.0 * prog) * 0.9)
            return cls._create_wav(samples)
        return cls._get_cached("chomp", build)

    @classmethod
    def get_lighter_wav(cls) -> bytes:
        """Zippo lighter click and hiss."""
        def build() -> bytes:
            duration = 0.18
            num_samples = int(SAMPLE_RATE * duration)
            rng = random.Random(777)
            samples = []
            for i in range(num_samples):
                t = i / SAMPLE_RATE
                prog = t / duration
                if prog < 0.2:
                    val = math.sin(2.0 * math.pi * 2800.0 * t) * math.exp(-prog * 40.0)
                else:
                    hiss = (rng.random() * 2.0 - 1.0) * 0.35
                    val = hiss * math.sin(math.pi * ((prog - 0.2) / 0.8))
                samples.append(val * 0.85)
            return cls._create_wav(samples)
        return cls._get_cached("lighter", build)

    @classmethod
    def get_snap_wav(cls) -> bytes:
        """Crisp dry snap sound (for breaking spaghetti!)."""
        def build() -> bytes:
            duration = 0.08
            num_samples = int(SAMPLE_RATE * duration)
            rng = random.Random(901)
            samples = []
            for i in range(num_samples):
                t = i / SAMPLE_RATE
                prog = t / duration
                noise = (rng.random() * 2.0 - 1.0) * math.exp(-prog * 45.0)
                tone = math.sin(2.0 * math.pi * 3200.0 * t) * math.exp(-prog * 35.0)
                samples.append((noise * 0.6 + tone * 0.4) * 0.95)
            return cls._create_wav(samples)
        return cls._get_cached("snap", build)

    @classmethod
    def get_pop_wav(cls) -> bytes:
        """Bubblegum pop sound!"""
        def build() -> bytes:
            duration = 0.10
            num_samples = int(SAMPLE_RATE * duration)
            samples = []
            for i in range(num_samples):
                t = i / SAMPLE_RATE
                prog = t / duration
                freq = 400.0 + (1.0 - prog) * 600.0
                val = math.sin(2.0 * math.pi * freq * t) * math.exp(-prog * 18.0)
                samples.append(val * 0.92)
            return cls._create_wav(samples)
        return cls._get_cached("pop", build)

    @classmethod
    def get_dj_beat_wav(cls) -> bytes:
        """Electronic 4-on-the-floor DJ dance beat: 808 kick, snare clap, hi-hats."""
        def build() -> bytes:
            duration = 1.60
            num_samples = int(SAMPLE_RATE * duration)
            rng = random.Random(1337)
            samples = [0.0] * num_samples
            for beat_idx, beat_t in enumerate([0.0, 0.4, 0.8, 1.2]):
                if beat_idx in (0, 2):
                    start_i = int(beat_t * SAMPLE_RATE)
                    kick_len = int(SAMPLE_RATE * 0.28)
                    for i in range(min(kick_len, num_samples - start_i)):
                        t = i / SAMPLE_RATE
                        freq = 160.0 * math.exp(-t * 22.0) + 48.0
                        samples[start_i + i] += math.sin(2.0 * math.pi * freq * t) * math.exp(-t * 12.0) * 0.75
                if beat_idx in (1, 3):
                    start_i = int(beat_t * SAMPLE_RATE)
                    snare_len = int(SAMPLE_RATE * 0.22)
                    for i in range(min(snare_len, num_samples - start_i)):
                        t = i / SAMPLE_RATE
                        noise = (rng.random() * 2.0 - 1.0) * math.exp(-t * 18.0)
                        body = math.sin(2.0 * math.pi * 210.0 * t) * math.exp(-t * 22.0)
                        samples[start_i + i] += (noise * 0.65 + body * 0.35) * 0.70
            for hat_idx in range(8):
                start_i = int(hat_idx * 0.20 * SAMPLE_RATE)
                hat_len = int(SAMPLE_RATE * 0.05)
                for i in range(min(hat_len, num_samples - start_i)):
                    t = i / SAMPLE_RATE
                    noise = (rng.random() * 2.0 - 1.0) * math.exp(-t * 85.0)
                    samples[start_i + i] += noise * 0.28
            return cls._create_wav(samples, target_rms=0.15)
        return cls._get_cached("dj_beat", build)

    @classmethod
    def get_keyboard_clack_wav(cls) -> bytes:
        """Crisp mechanical keyboard keypress clack."""
        def build() -> bytes:
            duration = 0.05
            num_samples = int(SAMPLE_RATE * duration)
            rng = random.Random(31415)
            pitch = 1400.0 + rng.uniform(-100, 100)
            samples = []
            for i in range(num_samples):
                t = i / SAMPLE_RATE
                noise = (rng.random() * 2.0 - 1.0) * math.exp(-t * 90.0)
                tone = math.sin(2.0 * math.pi * pitch * t) * math.exp(-t * 70.0)
                samples.append((noise * 0.6 + tone * 0.4) * 0.85)
            return cls._create_wav(samples, target_rms=0.09)
        return cls._get_cached("keyboard_clack", build)

    @classmethod
    def get_sip_wav(cls) -> bytes:
        """Liquid slurp/gulp sound for drinking coffee & boba."""
        def build() -> bytes:
            duration = 0.20
            num_samples = int(SAMPLE_RATE * duration)
            samples = []
            for i in range(num_samples):
                t = i / SAMPLE_RATE
                prog = t / duration
                freq = 550.0 - prog * 200.0 + math.sin(t * 80.0) * 80.0
                bubble = math.sin(2.0 * math.pi * freq * t)
                env = math.sin(prog * math.pi) * 0.85
                samples.append(bubble * env)
            return cls._create_wav(samples, target_rms=0.11)
        return cls._get_cached("sip", build)

    @classmethod
    def get_laser_blast_wav(cls) -> bytes:
        """Sci-fi turbo-goose beam blast charge."""
        def build() -> bytes:
            duration = 0.45
            num_samples = int(SAMPLE_RATE * duration)
            rng = random.Random(555)
            samples = []
            for i in range(num_samples):
                t = i / SAMPLE_RATE
                prog = t / duration
                freq = 2400.0 * math.exp(-prog * 6.5) + 90.0
                tone = math.sin(2.0 * math.pi * freq * t) + 0.4 * math.sin(4.0 * math.pi * freq * t)
                buzz = (rng.random() * 2.0 - 1.0) * 0.25 * (1.0 - prog)
                samples.append((tone + buzz) * math.exp(-prog * 3.8) * 0.95)
            return cls._create_wav(samples)
        return cls._get_cached("laser_blast", build)

    @classmethod
    def get_megaphone_wav(cls) -> bytes:
        """Loud overdriven megaphone honk with reverb echo."""
        def build() -> bytes:
            duration = 0.38
            num_samples = int(SAMPLE_RATE * duration)
            samples = []
            for i in range(num_samples):
                t = i / SAMPLE_RATE
                prog = t / duration
                freq = 680.0 + math.sin(t * 35.0) * 120.0
                tone = math.sin(2.0 * math.pi * freq * t)
                val = max(-0.85, min(0.85, tone * 2.4))
                samples.append(val * math.exp(-prog * 4.5) * 0.95)
            return cls._create_wav(samples)
        return cls._get_cached("megaphone", build)

    @classmethod
    def get_capture_wav(cls) -> bytes:
        """Soft two-tick camera shutter blip used as the screen-peek indicator."""
        def build() -> bytes:
            duration = 0.12
            num_samples = int(SAMPLE_RATE * duration)
            rng = random.Random(2718)
            samples = [0.0] * num_samples
            for start_t, freq, amp in ((0.0, 1480.0, 0.5), (0.055, 1180.0, 0.38)):
                start_i = int(start_t * SAMPLE_RATE)
                length = int(0.04 * SAMPLE_RATE)
                for i in range(min(length, num_samples - start_i)):
                    t = i / SAMPLE_RATE
                    prog = t / 0.04
                    click = (rng.random() * 2.0 - 1.0) * math.exp(-prog * 30.0) * 0.25
                    tone = math.sin(2.0 * math.pi * freq * t) * math.exp(-prog * 18.0)
                    samples[start_i + i] += (tone + click) * amp * math.sin(math.pi * prog)
            return cls._create_wav(samples, target_rms=0.08)
        return cls._get_cached("capture", build)

    # ------------------------------------------------------------------
    # Play helpers
    # ------------------------------------------------------------------
    @classmethod
    def _play_bank_event(cls, event: str, fallback: Callable[[], object]) -> bool:
        """Play a SoundBank event; synth fallback only when missing/failed.

        Returns True when the bank handled (or intentionally suppressed) the
        request, False when the synthesized fallback was invoked.
        """
        try:
            status = SoundBank.play_event(event)
        except Exception:
            log.debug("SoundBank event '%s' failed; using synth fallback", event, exc_info=True)
            status = PlayStatus.FAILED
        if status in (PlayStatus.DISABLED, PlayStatus.RATE_LIMITED):
            return True
        if status == PlayStatus.PLAYED:
            return True
        fallback()
        return False

    @classmethod
    def play_random_whaack(cls) -> str:
        """Plays a random honk: bank ``honk`` clip first, else 11 synth fallbacks."""
        try:
            status = SoundBank.play_event("honk")
        except Exception:
            log.debug("SoundBank honk failed; using synth fallback", exc_info=True)
            status = PlayStatus.FAILED
        if status in (PlayStatus.DISABLED, PlayStatus.RATE_LIMITED):
            return ""
        if status == PlayStatus.PLAYED:
            last = SoundBank.last_played_file
            return last.name if last is not None else "honk"
        key, name = random.choice(WHAACK_NAMES)
        getter = getattr(cls, f"get_{key}")
        cls.play_wav_bytes_async(getter(), key=key, min_interval=0.16)
        return name

    @classmethod
    def play_honk(cls) -> None:
        cls.play_random_whaack()
        record_honk()

    @classmethod
    def play_quack(cls) -> None:
        """Backwards-compatible alias for older callers."""
        cls.play_honk()

    @classmethod
    def play_greet(cls) -> None:
        """Friendly greeting honk (bank ``honk_happy``)."""
        cls._play_bank_event(
            "greet",
            lambda: cls.play_wav_bytes_async(cls.get_whaack_high(), key="greet", min_interval=0.4),
        )

    @classmethod
    def play_chatter(cls) -> None:
        """Soft idle chatter honk (bank ``honk_short``)."""
        cls._play_bank_event(
            "chatter",
            lambda: cls.play_wav_bytes_async(cls.get_whaack_high(), key="chatter", min_interval=0.8),
        )

    @classmethod
    def play_scold(cls) -> None:
        """Angry scold/rampage honk (bank ``honk_angry``)."""
        cls._play_bank_event(
            "scold",
            lambda: cls.play_wav_bytes_async(
                cls.get_whaack_angry_double(), key="scold", min_interval=0.3
            ),
        )

    @classmethod
    def play_rampage(cls) -> None:
        """Rampage start/turn honk (bank ``honk_angry``)."""
        cls._play_bank_event(
            "rampage",
            lambda: cls.play_wav_bytes_async(
                cls.get_whaack_furious(), key="rampage", min_interval=0.3
            ),
        )

    @classmethod
    def play_tackle(cls) -> None:
        """Tackle impact: ``thud_tackle`` + angry honk."""
        cls._play_bank_event(
            "tackle_thud",
            lambda: cls.play_wav_bytes_async(cls.get_whaack_bass_boom(), key="tackle_thud"),
        )
        cls._play_bank_event(
            "tackle_honk",
            lambda: cls.play_wav_bytes_async(
                cls.get_whaack_angry_double(), key="tackle_honk", min_interval=0.3
            ),
        )

    @classmethod
    def play_steal(cls) -> None:
        """Goose Heist: honk plus the synthesized bell chime."""
        cls._play_bank_event("steal", lambda: cls.play_random_whaack())
        cls.play_bell()

    @classmethod
    def play_nap(cls) -> None:
        """Soft sleepy honk (bank ``honk_short``)."""
        cls._play_bank_event(
            "nap",
            lambda: cls.play_wav_bytes_async(cls.get_whaack_squeak(), key="nap", min_interval=0.5),
        )

    @classmethod
    def play_wake(cls) -> None:
        """Waking honk (bank ``honk_short``/``honk``)."""
        cls._play_bank_event(
            "wake",
            lambda: cls.play_wav_bytes_async(cls.get_whaack_loud(), key="wake", min_interval=0.5),
        )

    @classmethod
    def play_chomp(cls) -> None:
        cls.play_wav_bytes_async(cls.get_chomp_wav(), key="chomp")

    @classmethod
    def play_lighter(cls) -> None:
        cls.play_wav_bytes_async(cls.get_lighter_wav(), key="lighter")

    @classmethod
    def play_bell(cls) -> None:
        cls.play_wav_bytes_async(cls.get_bell_ding(), key="bell")

    @classmethod
    def play_explosion(cls) -> None:
        """Honk bomb boom: synthesized (no derived clip exists)."""
        cls._play_bank_event(
            "explosion",
            lambda: cls.play_wav_bytes_async(cls.get_explosion_boom(), key="explosion"),
        )

    @classmethod
    def play_peep(cls) -> None:
        """Gosling peep (bank ``gosling_peep``)."""
        cls._play_bank_event(
            "gosling",
            lambda: cls.play_wav_bytes_async(cls.get_peep_gosling(), key="peep", min_interval=0.18),
        )

    @classmethod
    def play_snap(cls) -> None:
        cls.play_wav_bytes_async(cls.get_snap_wav(), key="snap")

    @classmethod
    def play_pop(cls) -> None:
        cls.play_wav_bytes_async(cls.get_pop_wav(), key="pop")

    @classmethod
    def play_dj_beat(cls) -> None:
        """DJ rhythmic honk when bank clips exist, else the synth 808 beat."""
        cls._play_bank_event(
            "dj",
            lambda: cls.play_wav_bytes_async(cls.get_dj_beat_wav(), key="dj_beat", min_interval=0.5),
        )

    @classmethod
    def play_keyboard_clack(cls) -> None:
        cls.play_wav_bytes_async(cls.get_keyboard_clack_wav(), key="keyboard", min_interval=0.35)

    @classmethod
    def play_sip(cls) -> None:
        cls.play_wav_bytes_async(cls.get_sip_wav(), key="sip")

    @classmethod
    def play_laser_blast(cls) -> None:
        cls.play_wav_bytes_async(cls.get_laser_blast_wav(), key="laser")

    @classmethod
    def play_megaphone(cls) -> None:
        cls.play_wav_bytes_async(cls.get_megaphone_wav(), key="megaphone")

    @classmethod
    def play_capture(cls) -> None:
        """Screen-peek capture indicator (bank ``capture_blip``)."""
        cls._play_bank_event(
            "capture",
            lambda: cls.play_wav_bytes_async(cls.get_capture_wav(), key="capture", min_interval=0.4),
        )
