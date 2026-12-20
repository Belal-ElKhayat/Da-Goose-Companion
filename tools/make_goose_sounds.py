#!/usr/bin/env python3
"""Build Da Goose Companion's bundled sound pack from source recordings.

The script is stdlib-only for DSP and WAV writing.  Source roles map to one or
more recordings in ``tools/sound_sources.json``; adding another recording to a
role is a configuration-only change.  Non-PCM primaries (for example the
owner-supplied MP3) are decoded with the development-only ``ffmpeg`` executable
into a sibling ``<stem>-master.wav`` cache (committed for reproducible builds)
or, when already a 16-bit WAV under any extension, read directly.  Runtime
playback never needs ffmpeg or any audio library beyond QtMultimedia/winsound.

Usage
-----
    python tools/make_goose_sounds.py            # generate default pack
    python tools/make_goose_sounds.py --check    # verify committed WAVs
    python tools/make_goose_sounds.py --inspect  # A1 source measurements
    python tools/make_goose_sounds.py --print-manifest

The license/attribution table lives in ``assets/sounds/LICENSES.md`` (release
gate: ``tools/check_licenses.py``) and recipes are in
``assets/sounds/README.md``.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import shutil
import struct
import subprocess
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SAMPLE_RATE = 44100
PEAK_CEILING_DB = -1.2  # normalization leaves headroom below the -1 dBFS gate
PEAK_CEILING = 10.0 ** (PEAK_CEILING_DB / 20.0)
EDGE_PAD_MS = 5.0  # guaranteed silence at both ends (clicks/pops guard)
FADE_IN_MS = 3.0
FADE_OUT_MS = 5.0

#: Common loudness target.  Every group is matched to this base plus a small,
#: documented offset; angry honks are deliberately +2 dB, peeps -4 dB, etc.
BASE_RMS_DB = -17.0
GROUP_RMS_OFFSET_DB: dict[str, float] = {
    "honk": 0.0,
    "honk_short": -2.0,
    "honk_happy": 0.0,
    "honk_angry": 2.0,  # deliberate +2 dB vs the common target
    "gosling_peep": -4.0,  # deliberate -4 dB: soft babies
    "thud_tackle": 0.0,
    "capture_blip": -4.0,  # soft UI indicator
}
GROUP_RMS_DB: dict[str, float] = {
    group: BASE_RMS_DB + offset for group, offset in GROUP_RMS_OFFSET_DB.items()
}

# QA duration windows per group (seconds, including the 5 ms edge pads).
GROUP_DURATION_RANGE: dict[str, tuple[float, float]] = {
    "honk": (0.10, 0.45),
    "honk_short": (0.06, 0.28),
    "honk_angry": (0.10, 0.65),
    "honk_happy": (0.06, 0.28),
    "gosling_peep": (0.04, 0.24),
    "thud_tackle": (0.12, 0.55),
    "capture_blip": (0.05, 0.28),
}

# RMS tolerance around the group target in QA (dB).
GROUP_RMS_TOLERANCE_DB = 1.2
# Max allowed RMS spread inside one family (dB).
GROUP_RMS_SPREAD_DB = 0.8

AUDIO_EXTENSIONS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".opus", ".aiff", ".aif"}
DEFAULT_CONFIG = Path(__file__).resolve().parent / "sound_sources.json"

#: Rotating conservative shifts for gosling peeps (-2..+3 semitones).
GOSLING_PITCH_SHIFTS = (0.0, -1.5, 2.0, 1.0, -2.0, 2.5)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
@dataclass
class SourceConfig:
    name: str
    role: str
    windows: list[tuple[float, float]]
    meta: dict[str, str]


@dataclass
class PackConfig:
    roles: dict[str, list[str]]
    sources: dict[str, SourceConfig]


def load_config(path: Path = DEFAULT_CONFIG) -> PackConfig:
    """Load ``role -> [source files]`` mapping and source metadata."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    roles_raw = raw.get("roles")
    sources_raw = raw.get("sources")
    if not isinstance(roles_raw, dict) or not isinstance(sources_raw, dict):
        raise ValueError(f"{path}: expected 'roles' and 'sources' objects")
    roles: dict[str, list[str]] = {}
    for role, files in roles_raw.items():
        if not isinstance(files, list) or not all(isinstance(f, str) for f in files):
            raise ValueError(f"{path}: role '{role}' must be a list of filenames")
        roles[str(role)] = list(files)
    sources: dict[str, SourceConfig] = {}
    for name, meta in sources_raw.items():
        if not isinstance(meta, dict):
            raise ValueError(f"{path}: source '{name}' metadata must be an object")
        extraction = meta.get("extraction", {"mode": "auto"})
        windows: list[tuple[float, float]] = []
        if isinstance(extraction, dict) and extraction.get("mode") == "windows":
            for win in extraction.get("windows", []):
                start = float(win["start"])
                end = float(win["end"])
                if end <= start:
                    raise ValueError(f"{path}: source '{name}' has an invalid window")
                windows.append((start, end))
        sources[str(name)] = SourceConfig(
            name=str(name),
            role="",
            windows=windows,
            meta={str(k): str(v) for k, v in meta.items() if isinstance(v, (str, int, float))},
        )
    for role, files in roles.items():
        for filename in files:
            if filename not in sources:
                raise ValueError(f"{path}: role '{role}' references unknown source '{filename}'")
            sources[filename].role = role
    assigned = {f for files in roles.values() for f in files}
    for name in sources:
        if name not in assigned:
            raise ValueError(f"{path}: source '{name}' is not assigned to any role")
    return PackConfig(roles=roles, sources=sources)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------
@dataclass
class SourceRecording:
    name: str
    role: str
    master_path: Path
    samples: list[float]
    sample_rate: int
    channels: int = 1
    width: int = 2
    header_rate: int = SAMPLE_RATE
    meta: dict[str, str] = field(default_factory=dict)


@dataclass
class GeneratedClip:
    filename: str
    group: str
    samples: list[float]
    method: str
    source_name: str = "synthesized"
    source_role: str = "synthesized"
    source_ref: str = ""


@dataclass
class QaResult:
    filename: str
    group: str
    ok: bool
    problems: list[str] = field(default_factory=list)
    measurements: dict[str, float] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Basic WAV I/O
# ---------------------------------------------------------------------------
def read_wav_16bit(path: Path) -> tuple[int, int, list[float]]:
    """Return ``(sample_rate, channels, samples)`` with floats in [-1, 1]."""
    with wave.open(str(path), "rb") as reader:
        channels = reader.getnchannels()
        width = reader.getsampwidth()
        rate = reader.getframerate()
        frames = reader.getnframes()
        raw = reader.readframes(frames)
    if width != 2:
        raise ValueError(f"{path.name}: expected 16-bit PCM WAV, got {width * 8}-bit")
    count = len(raw) // 2
    values = struct.unpack(f"<{count}h", raw[: count * 2])
    samples = [v / 32768.0 for v in values]
    return rate, channels, samples


def downmix(samples: list[float], channels: int) -> list[float]:
    if channels <= 1:
        return list(samples)
    frames = len(samples) // channels
    return [
        sum(samples[i * channels : (i + 1) * channels]) / channels
        for i in range(frames)
    ]


def write_wav_mono16(path: Path, samples: list[float], sample_rate: int = SAMPLE_RATE) -> None:
    ints = [max(-32768, min(32767, int(round(s * 32768.0)))) for s in samples]
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(sample_rate)
        writer.writeframes(struct.pack(f"<{len(ints)}h", *ints))


# ---------------------------------------------------------------------------
# Pure-Python DSP helpers
# ---------------------------------------------------------------------------
def _smoothstep(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def _db_to_linear(db: float) -> float:
    return 10.0 ** (db / 20.0)


def _linear_to_db(value: float) -> float:
    return 20.0 * math.log10(value) if value > 0.0 else -120.0


def remove_dc(samples: list[float]) -> list[float]:
    if not samples:
        return []
    mean = sum(samples) / len(samples)
    return [s - mean for s in samples]


def resample_cubic(samples: list[float], step: float, out_len: int | None = None) -> list[float]:
    """Resample by ``step`` (output[j] = input[j * step]) using Catmull-Rom."""
    n = len(samples)
    if n == 0:
        return []
    if out_len is None:
        out_len = max(1, int(round((n - 1) / step)) + 1)

    def sample_at(index: int) -> float:
        return samples[index] if 0 <= index < n else 0.0

    out: list[float] = []
    for j in range(out_len):
        x = j * step
        i = int(math.floor(x))
        f = x - i
        p0 = sample_at(i - 1)
        p1 = sample_at(i)
        p2 = sample_at(i + 1)
        p3 = sample_at(i + 2)
        value = 0.5 * (
            2.0 * p1
            + (-p0 + p2) * f
            + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * f * f
            + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * f * f * f
        )
        out.append(value)
    return out


def pitch_shift(samples: list[float], semitones: float) -> list[float]:
    if abs(semitones) < 1e-6:
        return list(samples)
    step = 2.0 ** (semitones / 12.0)
    return resample_cubic(samples, step)


def biquad(
    samples: list[float],
    cutoff_hz: float,
    kind: str = "lowpass",
    q: float = 0.70710678,
    sample_rate: int = SAMPLE_RATE,
) -> list[float]:
    cutoff = max(20.0, min(cutoff_hz, sample_rate * 0.45))
    w0 = 2.0 * math.pi * cutoff / sample_rate
    alpha = math.sin(w0) / (2.0 * q)
    cos_w0 = math.cos(w0)
    if kind == "lowpass":
        b0 = (1.0 - cos_w0) / 2.0
        b1 = 1.0 - cos_w0
        b2 = b0
    elif kind == "highpass":
        b0 = (1.0 + cos_w0) / 2.0
        b1 = -(1.0 + cos_w0)
        b2 = b0
    else:  # pragma: no cover - programming error
        raise ValueError(f"unknown filter kind: {kind}")
    a0 = 1.0 + alpha
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha
    b0 /= a0
    b1 /= a0
    b2 /= a0
    a1 /= a0
    a2 /= a0

    x1 = x2 = y1 = y2 = 0.0
    out: list[float] = []
    for x in samples:
        y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1 = x1, x
        y2, y1 = y1, y
        out.append(y)
    return out


def fade_edges(
    samples: list[float],
    fade_in_ms: float = FADE_IN_MS,
    fade_out_ms: float = FADE_OUT_MS,
    sample_rate: int = SAMPLE_RATE,
) -> list[float]:
    if not samples:
        return []
    data = list(samples)
    n = len(data)
    fade_in = min(n, max(1, int(round(fade_in_ms * sample_rate / 1000.0))))
    fade_out = min(n, max(1, int(round(fade_out_ms * sample_rate / 1000.0))))
    for i in range(fade_in):
        data[i] *= _smoothstep(i / fade_in)
    for i in range(fade_out):
        data[n - 1 - i] *= _smoothstep(i / fade_out)
    data[0] = 0.0
    data[-1] = 0.0
    return data


def trim_body(samples: list[float], fraction: float) -> list[float]:
    """Take the first ``fraction`` of a clip and add a smooth release."""
    if not samples:
        return []
    fraction = max(0.15, min(1.0, fraction))
    body = list(samples[: max(1, int(round(len(samples) * fraction)))])
    release = max(1, min(len(body) // 2, int(round(len(body) * 0.32))))
    n = len(body)
    for i in range(release):
        body[n - 1 - i] *= _smoothstep(i / release)
    body[-1] = 0.0
    return body


def saturate(samples: list[float], drive: float) -> list[float]:
    """Peak-normalized tanh saturation (adds harmonics without hard clipping)."""
    if not samples:
        return []
    peak = max(abs(s) for s in samples)
    if peak < 1e-9:
        return list(samples)
    drive = max(0.1, drive)
    norm = math.tanh(drive)
    return [math.tanh(drive * (s / peak)) / norm for s in samples]


def gentle_gate(
    samples: list[float],
    sample_rate: int = SAMPLE_RATE,
    threshold_ratio: float = 0.14,
    ratio: float = 2.2,
    floor: float = 0.06,
) -> list[float]:
    """Mild downward expander that attenuates background noise between honks."""
    if not samples:
        return []
    peak = max(abs(s) for s in samples)
    if peak < 1e-9:
        return list(samples)
    threshold = peak * threshold_ratio
    attack = math.exp(-1.0 / (0.002 * sample_rate))
    release = math.exp(-1.0 / (0.025 * sample_rate))
    env = 0.0
    out: list[float] = []
    for s in samples:
        level = abs(s)
        coeff = attack if level > env else release
        env = coeff * env + (1.0 - coeff) * level
        if env >= threshold:
            gain = 1.0
        else:
            rel = max(1e-6, env / threshold)
            gain = floor + (1.0 - floor) * (rel ** (ratio - 1.0))
        out.append(s * gain)
    return out


def synth_thud(sample_rate: int = SAMPLE_RATE) -> list[float]:
    duration = 0.30
    n = int(duration * sample_rate)
    rng = random.Random(4242)
    out: list[float] = []
    phase = 0.0
    for i in range(n):
        t = i / sample_rate
        prog = t / duration
        freq = 118.0 * math.exp(-t * 7.5) + 42.0
        phase += 2.0 * math.pi * freq / sample_rate
        body = math.sin(phase) * math.exp(-prog * 5.2)
        noise = (rng.random() * 2.0 - 1.0) * math.exp(-t * 38.0) * (0.40 if t < 0.12 else 0.0)
        out.append(body * 0.85 + noise)
    return biquad(out, 1200.0, "lowpass", sample_rate=sample_rate)


def synth_peep(index: int, sample_rate: int = SAMPLE_RATE) -> list[float]:
    """Fallback soft gosling peep (rising chirp with a gentle harmonic)."""
    base = [1250.0, 1400.0, 1560.0][index % 3]
    duration = 0.085
    n = int(duration * sample_rate)
    out: list[float] = []
    phase = 0.0
    for i in range(n):
        t = i / sample_rate
        prog = t / duration
        freq = base * (0.88 + 0.26 * prog)
        phase += 2.0 * math.pi * freq / sample_rate
        env = math.sin(math.pi * prog) ** 1.3
        out.append((math.sin(phase) + 0.18 * math.sin(2.0 * phase)) * env)
    return biquad(out, 7000.0, "lowpass", sample_rate=sample_rate)


def synth_capture_blip(sample_rate: int = SAMPLE_RATE) -> list[float]:
    """Soft two-tone capture indicator (not derived from the recording)."""
    duration = 0.125
    n = int(duration * sample_rate)
    out = [0.0] * n
    for start_t, freq, amp in ((0.0, 1480.0, 0.55), (0.062, 1110.0, 0.45)):
        start = int(start_t * sample_rate)
        length = int(0.052 * sample_rate)
        for i in range(min(length, n - start)):
            t = i / sample_rate
            prog = i / length
            env = math.sin(math.pi * prog) ** 1.2
            tone = math.sin(2.0 * math.pi * freq * t) + 0.16 * math.sin(4.0 * math.pi * freq * t)
            out[start + i] += tone * env * amp
    return biquad(out, 5200.0, "lowpass", sample_rate=sample_rate)


def finalize_clip(
    samples: list[float],
    group: str,
    sample_rate: int = SAMPLE_RATE,
) -> list[float]:
    """DC-remove, fade, loudness-normalize, peak-cap and pad a clip."""
    if not samples:
        return []
    data = remove_dc(samples)
    data = fade_edges(data, FADE_IN_MS, FADE_OUT_MS, sample_rate)
    data = remove_dc(data)
    data = fade_edges(data, 1.5, 1.5, sample_rate)
    pad = int(round(EDGE_PAD_MS * sample_rate / 1000.0))
    padded_len = len(data) + 2 * pad
    rms = math.sqrt(sum(s * s for s in data) / max(1, padded_len))
    if rms < 1e-9:
        return [0.0] * padded_len
    target = _db_to_linear(GROUP_RMS_DB[group])
    gain = target / rms
    peak = max(abs(s) for s in data) * gain
    if peak > PEAK_CEILING:
        gain *= PEAK_CEILING / peak
    body = [max(-PEAK_CEILING, min(PEAK_CEILING, s * gain)) for s in data]
    body = remove_dc(body)
    return [0.0] * pad + body + [0.0] * pad


# ---------------------------------------------------------------------------
# Source discovery / inspection / extraction
# ---------------------------------------------------------------------------
def _decode_to_master(source: Path, master_path: Path) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(
            f"Cannot decode {source.name}: ffmpeg was not found and "
            f"{master_path.name} is missing. Install ffmpeg (dev-only) or "
            "provide a decoded 16-bit/44.1 kHz WAV master."
        )
    master_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(source), "-ac", "1", "-ar", str(SAMPLE_RATE),
        "-c:a", "pcm_s16le", str(master_path),
    ]
    subprocess.run(command, check=True)
    if not master_path.exists():
        raise RuntimeError(f"ffmpeg did not create {master_path.name}")


def load_master_samples(master_path: Path) -> tuple[int, list[float]]:
    rate, channels, samples = read_wav_16bit(master_path)
    mono = downmix(samples, channels)
    if rate != SAMPLE_RATE:
        mono = resample_cubic(mono, SAMPLE_RATE / rate)
        rate = SAMPLE_RATE
    return rate, mono


def _read_source_header(path: Path) -> tuple[int, int, int] | None:
    """Return ``(rate, channels, width_bytes)`` when the file is readable as WAV."""
    try:
        with wave.open(str(path), "rb") as reader:
            return reader.getframerate(), reader.getnchannels(), reader.getsampwidth()
    except Exception:
        return None


def discover_sources(
    source_dir: Path,
    config: PackConfig,
    *,
    auto_decode: bool = True,
) -> list[SourceRecording]:
    """Load every configured source recording (role order, role source order)."""
    if not source_dir.is_dir():
        raise FileNotFoundError(f"Source directory not found: {source_dir}")
    recordings: list[SourceRecording] = []
    seen: set[str] = set()
    for role, filenames in config.roles.items():
        for filename in filenames:
            if filename in seen:
                continue
            seen.add(filename)
            primary = source_dir / filename
            if not primary.is_file():
                raise FileNotFoundError(
                    f"Configured source '{filename}' (role '{role}') not found in {source_dir}"
                )
            sconfig = config.sources[filename]
            header = _read_source_header(primary)
            master_path = primary
            channels = 1
            width = 2
            header_rate = SAMPLE_RATE
            try:
                # Any 16-bit PCM WAV is readable directly regardless of suffix;
                # compressed/non-PCM primaries use a decoded master cache.
                rate, channels, samples = read_wav_16bit(primary)
                header_rate = rate
                width = 2
                mono = downmix(samples, channels)
                if rate != SAMPLE_RATE:
                    mono = resample_cubic(mono, SAMPLE_RATE / rate)
                    rate = SAMPLE_RATE
            except Exception:
                master_path = primary.with_name(f"{primary.stem}-master.wav")
                if not master_path.exists():
                    if not auto_decode:
                        raise FileNotFoundError(
                            f"Missing decoded master for {filename}: {master_path}"
                        ) from None
                    _decode_to_master(primary, master_path)
                rate, mono = load_master_samples(master_path)
            if header is not None:
                header_rate, channels, width = header
            else:
                channels = 1
            recordings.append(
                SourceRecording(
                    name=filename,
                    role=role,
                    master_path=master_path,
                    samples=mono,
                    sample_rate=rate,
                    channels=channels,
                    width=width,
                    header_rate=header_rate,
                    meta=dict(sconfig.meta),
                )
            )
    return recordings


def _frame_rms_db(samples: list[float], sample_rate: int, frame_ms: float = 20.0) -> list[tuple[float, float]]:
    window = max(1, int(sample_rate * frame_ms / 1000.0))
    frames: list[tuple[float, float]] = []
    for start in range(0, len(samples), window):
        chunk = samples[start : start + window]
        if not chunk:
            break
        rms = math.sqrt(sum(v * v for v in chunk) / len(chunk))
        frames.append((start / sample_rate, _linear_to_db(rms)))
    return frames


def find_active_regions(
    samples: list[float],
    sample_rate: int,
    *,
    threshold_db: float = -34.0,
    frame_ms: float = 20.0,
    min_gap_s: float = 0.08,
    min_dur_s: float = 0.06,
) -> list[tuple[float, float]]:
    """Return approximate active call regions above ``threshold_db`` RMS."""
    frames = _frame_rms_db(samples, sample_rate, frame_ms)
    step = frame_ms / 1000.0
    regions: list[tuple[float, float]] = []
    start: float | None = None
    last: float | None = None
    for t, level in frames:
        if level > threshold_db:
            if start is None:
                start = t
            last = t
        elif start is not None and last is not None and t - (last + step) >= min_gap_s:
            if (last + step) - start >= min_dur_s:
                regions.append((start, last + step))
            start = None
            last = None
    if start is not None and last is not None and (last + step) - start >= min_dur_s:
        regions.append((start, last + step))
    return regions


def inspect_source(recording: SourceRecording) -> dict[str, Any]:
    """A1-style measurements for one source recording (decoded mono mix)."""
    samples = remove_dc(recording.samples)
    n = len(samples)
    sr = recording.sample_rate
    peak = max((abs(s) for s in samples), default=0.0)
    rms = math.sqrt(sum(s * s for s in samples) / max(1, n))
    dc = sum(recording.samples) / max(1, n)
    frames = [level for _, level in _frame_rms_db(recording.samples, sr, 20.0)]
    floor = sorted(frames)[max(0, int(len(frames) * 0.05))] if frames else -120.0
    regions = find_active_regions(recording.samples, sr)
    clipped = sum(1 for s in recording.samples if abs(s) >= 0.999)
    return {
        "file": recording.name,
        "role": recording.role,
        "decoded": str(recording.master_path.name),
        "format": f"{recording.header_rate} Hz, {recording.channels} ch, {recording.width * 8}-bit",
        "sample_rate": sr,
        "channels": recording.channels,
        "bit_depth": recording.width * 8,
        "duration_s": n / float(sr),
        "peak_dbfs": _linear_to_db(peak),
        "rms_dbfs": _linear_to_db(rms),
        "dc": dc,
        "noise_floor_dbfs": floor,
        "clipped_samples": clipped,
        "active_regions": len(regions),
        "regions": [(round(a, 3), round(b, 3)) for a, b in regions],
    }


def extract_honk(samples: list[float], sample_rate: int = SAMPLE_RATE) -> list[float]:
    """Extract the single active honk, trimming quiet tail/noise aggressively."""
    if not samples:
        return []
    src = remove_dc(samples)
    peak = max((abs(s) for s in src), default=0.0)
    if peak < 1e-6:
        return []
    window = max(1, int(0.003 * sample_rate))
    threshold = peak * _db_to_linear(-18.0)
    active: list[int] = []
    for start in range(0, len(src), window):
        chunk = src[start : start + window]
        rms = math.sqrt(sum(s * s for s in chunk) / len(chunk))
        if rms > threshold:
            active.append(start)
    if not active:
        active = [0, max(0, len(src) - window)]
    start_sample = max(0, active[0] - int(0.006 * sample_rate))
    end_sample = min(len(src), active[-1] + window + int(0.012 * sample_rate))
    body = list(src[start_sample:end_sample])
    if not body:
        body = list(src)
    body = biquad(body, 100.0, "highpass", q=0.8, sample_rate=sample_rate)
    body = gentle_gate(body, sample_rate)
    body = fade_edges(body, 4.0, 10.0, sample_rate)
    peak = max((abs(s) for s in body), default=0.0)
    if peak > 1e-9:
        body = [s / peak for s in body]
    return body


def extract_window(
    samples: list[float],
    sample_rate: int,
    start_s: float,
    end_s: float,
) -> list[float]:
    """Slice one clean call from a multi-call recording and trim silent edges."""
    i0 = max(0, int(round(start_s * sample_rate)))
    i1 = min(len(samples), int(round(end_s * sample_rate)))
    segment = remove_dc(samples[i0:i1])
    if not segment:
        return []
    window = max(1, int(0.003 * sample_rate))
    peak = max((abs(s) for s in segment), default=0.0)
    if peak < 1e-6:
        return []
    threshold = peak * _db_to_linear(-26.0)
    active: list[int] = []
    for start in range(0, len(segment), window):
        chunk = segment[start : start + window]
        rms = math.sqrt(sum(s * s for s in chunk) / len(chunk))
        if rms > threshold:
            active.append(start)
    if not active:
        body = segment
    else:
        head = max(0, active[0] - int(0.004 * sample_rate))
        tail = min(len(segment), active[-1] + window + int(0.008 * sample_rate))
        body = segment[head:tail]
    body = remove_dc(body)
    peak = max((abs(s) for s in body), default=0.0)
    if peak > 1e-9:
        body = [s / peak for s in body]
    return body


def _extract_by_role(recording: SourceRecording, config: PackConfig) -> list[tuple[list[float], str]]:
    """Return ``[(clean_call_samples, extraction_note)]`` for one recording."""
    sconfig = config.sources[recording.name]
    sr = recording.sample_rate
    if sconfig.windows:
        calls: list[tuple[list[float], str]] = []
        for start, end in sconfig.windows:
            call = extract_window(recording.samples, sr, start, end)
            if call:
                calls.append((call, f"clean call {start:.2f}-{end:.2f} s"))
        return calls
    base = extract_honk(recording.samples, sr)
    if not base:
        return []
    return [(base, "auto-trimmed active honk")]


# ---------------------------------------------------------------------------
# Recipes
# ---------------------------------------------------------------------------
def _shift_and_shape(
    base: list[float],
    semitones: float,
    *,
    highpass_hz: float = 100.0,
    lowpass_hz: float | None = None,
    trim_fraction: float = 1.0,
    drive: float | None = None,
    gate: bool = False,
    sample_rate: int = SAMPLE_RATE,
) -> list[float]:
    data = pitch_shift(base, semitones)
    if trim_fraction < 0.999:
        data = trim_body(data, trim_fraction)
    if highpass_hz > 0:
        data = biquad(data, highpass_hz, "highpass", q=0.8, sample_rate=sample_rate)
    if gate:
        data = gentle_gate(data, sample_rate)
    if drive is not None:
        data = saturate(data, drive)
    if lowpass_hz is not None:
        data = biquad(data, lowpass_hz, "lowpass", sample_rate=sample_rate)
    return data


def _normal_variant_plans() -> list[dict[str, Any]]:
    """Recipes from the normal honk recording (one source -> 10 clips)."""
    return [
        # Generic honks: conservative -3..+3 semitone shifts.
        {"group": "honk", "kind": "pitch", "st": -3.0, "method": "pitch -3.0 st, HP 100 Hz"},
        {"group": "honk", "kind": "pitch", "st": -1.5, "method": "pitch -1.5 st, HP 100 Hz"},
        {"group": "honk", "kind": "pitch", "st": 0.0, "method": "HP 100 Hz + gentle gate (near-original pitch)"},
        {"group": "honk", "kind": "pitch", "st": 1.0, "method": "pitch +1.0 st, HP 100 Hz"},
        {"group": "honk", "kind": "pitch", "st": 2.0, "method": "pitch +2.0 st, HP 120 Hz"},
        {"group": "honk", "kind": "pitch", "st": 3.0, "method": "pitch +3.0 st, HP 120 Hz"},
        # Short/quieter chatter honks: trimmed body + soft low-pass.
        {"group": "honk_short", "kind": "short", "st": 0.0, "trim": 0.72, "lp": 6500.0,
         "method": "trim 72%, HP 130 Hz, LP 6.5 kHz, quiet"},
        {"group": "honk_short", "kind": "short", "st": 0.75, "trim": 0.62, "lp": 5500.0,
         "method": "pitch +0.75 st, trim 62%, HP 130 Hz, LP 5.5 kHz, quiet"},
        {"group": "honk_short", "kind": "short", "st": -0.5, "trim": 0.82, "lp": 7000.0,
         "method": "pitch -0.5 st, trim 82%, HP 130 Hz, LP 7.0 kHz, quiet"},
        # Happy greeting: a touch higher/shorter.
        {"group": "honk_happy", "kind": "happy", "st": 4.0, "trim": 0.82, "lp": 8000.0,
         "method": "pitch +4.0 st, trim 82%, HP 160 Hz, LP 8.0 kHz"},
    ]


def _angry_variant_plans() -> list[dict[str, Any]]:
    """Recipes from the real angry goose recording (one call -> 4 clips)."""
    return [
        {"group": "honk_angry", "kind": "angry", "st": -2.0, "lp": 8000.0,
         "method": "soft tanh limiter 1.25, pitch -2.0 st, HP 90 Hz, LP 8.0 kHz"},
        {"group": "honk_angry", "kind": "angry", "st": 0.0,
         "method": "soft tanh limiter 1.25, HP 90 Hz + gentle gate (real call, near-original pitch)"},
        {"group": "honk_angry", "kind": "angry", "st": 2.0, "lp": 8000.0,
         "method": "soft tanh limiter 1.25, pitch +2.0 st, HP 90 Hz, LP 8.0 kHz"},
        {"group": "honk_angry", "kind": "double",
         "method": "double-honk layering: two trimmed copies (+0/+0.75 st) overlapped ~25 ms, soft tanh limiter 1.25, HP 90 Hz, LP 8.0 kHz"},
    ]


def _build_double_honk(base: list[float], sample_rate: int = SAMPLE_RATE) -> list[float]:
    first = _shift_and_shape(
        base, 0.0, highpass_hz=90.0, lowpass_hz=8000.0, trim_fraction=0.52, sample_rate=sample_rate
    )
    second = _shift_and_shape(
        base, 0.75, highpass_hz=90.0, lowpass_hz=8000.0, trim_fraction=0.66, sample_rate=sample_rate
    )
    overlap = int(round(0.025 * sample_rate))
    start = max(0, len(first) - overlap)
    mixed_len = max(len(first), start + len(second))
    mixed = [0.0] * mixed_len
    for i, value in enumerate(first):
        mixed[i] += value
    for i, value in enumerate(second):
        if start + i < mixed_len:
            mixed[start + i] += value * 0.92
    return mixed


def _build_normal_clip(base: list[float], plan: dict[str, Any], sample_rate: int = SAMPLE_RATE) -> list[float]:
    kind = plan["kind"]
    if kind == "pitch":
        data = _shift_and_shape(
            base,
            float(plan.get("st", 0.0)),
            highpass_hz=120.0 if float(plan.get("st", 0.0)) >= 2.0 else 100.0,
            lowpass_hz=plan.get("lp"),
            gate=float(plan.get("st", 0.0)) == 0.0,
            sample_rate=sample_rate,
        )
    else:  # short / happy
        data = _shift_and_shape(
            base,
            float(plan.get("st", 0.0)),
            highpass_hz=130.0 if kind == "short" else 160.0,
            lowpass_hz=plan.get("lp"),
            trim_fraction=float(plan.get("trim", 1.0)),
            sample_rate=sample_rate,
        )
    return data


def _build_angry_clip(base: list[float], plan: dict[str, Any], sample_rate: int = SAMPLE_RATE) -> list[float]:
    # The real field recording has a high peak-to-RMS crest; a gentle tanh
    # soft limiter (drive 1.25) lets all angry clips reach the deliberate +2 dB
    # loudness target without exceeding the -1 dBFS peak ceiling.
    shaped = saturate(base, 1.25)
    if plan["kind"] == "double":
        return _build_double_honk(shaped, sample_rate)
    return _shift_and_shape(
        shaped,
        float(plan.get("st", 0.0)),
        highpass_hz=90.0,
        lowpass_hz=plan.get("lp"),
        gate=float(plan.get("st", 0.0)) == 0.0,
        sample_rate=sample_rate,
    )


def _build_gosling_clip(base: list[float], call_index: int, sample_rate: int = SAMPLE_RATE) -> tuple[list[float], float]:
    shift = GOSLING_PITCH_SHIFTS[call_index % len(GOSLING_PITCH_SHIFTS)]
    data = _shift_and_shape(
        base,
        shift,
        highpass_hz=200.0,
        lowpass_hz=9000.0,
        trim_fraction=0.88,
        sample_rate=sample_rate,
    )
    if len(data) < int(0.035 * sample_rate) or max((abs(s) for s in data), default=0.0) < 1e-4:
        return synth_peep(call_index, sample_rate), 0.0
    return data, shift


class _Namer:
    def __init__(self) -> None:
        self._counts: dict[str, int] = {}

    def next(self, group: str) -> str:
        self._counts[group] = self._counts.get(group, 0) + 1
        number = self._counts[group]
        if group in ("honk_happy", "thud_tackle") and number == 1:
            return f"{group}.wav"
        return f"{group}_{number:02d}.wav"


def build_pack(recordings: list[SourceRecording], config: PackConfig) -> list[GeneratedClip]:
    """Build all derived clips from the role-configured source recordings."""
    clips: list[GeneratedClip] = []
    namer = _Namer()
    calls_by_role: dict[str, list[tuple[SourceRecording, list[float], str]]] = {}
    for recording in recordings:
        extracted = _extract_by_role(recording, config)
        if not extracted:
            raise ValueError(f"Could not extract an active call from {recording.name}")
        for call, note in extracted:
            calls_by_role.setdefault(recording.role, []).append((recording, call, note))

    def src_ref(recording: SourceRecording, note: str) -> str:
        cache = ""
        if recording.master_path.name != recording.name:
            cache = f" (decoded master cache: {recording.master_path.name})"
        return f"{recording.name}: {note}{cache}"

    # --- normal role: every normal source yields the full normal plan set ---
    for recording, base, note in calls_by_role.get("normal", []):
        for plan in _normal_variant_plans():
            data = _build_normal_clip(base, plan, recording.sample_rate)
            clips.append(
                GeneratedClip(
                    filename=namer.next(plan["group"]),
                    group=plan["group"],
                    samples=finalize_clip(data, plan["group"], recording.sample_rate),
                    method=f"{plan['method']} [{note}]",
                    source_name=recording.name,
                    source_role="normal",
                    source_ref=src_ref(recording, note),
                )
            )

    # --- angry role: every extracted call yields the angry plan set ---
    for recording, base, note in calls_by_role.get("angry", []):
        for plan in _angry_variant_plans():
            data = _build_angry_clip(base, plan, recording.sample_rate)
            clips.append(
                GeneratedClip(
                    filename=namer.next(plan["group"]),
                    group=plan["group"],
                    samples=finalize_clip(data, plan["group"], recording.sample_rate),
                    method=f"{plan['method']} [{note}]",
                    source_name=recording.name,
                    source_role="angry",
                    source_ref=src_ref(recording, note),
                )
            )

    # --- gosling role: each extracted peep becomes one clean variant ---
    gosling_calls = calls_by_role.get("gosling", [])
    if not gosling_calls:
        for index in range(3):
            data = synth_peep(index)
            clips.append(
                GeneratedClip(
                    filename=namer.next("gosling_peep"),
                    group="gosling_peep",
                    samples=finalize_clip(data, "gosling_peep"),
                    method="synthesized peep fallback (no configured gosling call)",
                    source_name="synthesized",
                    source_role="synthesized",
                    source_ref="",
                )
            )
    else:
        for call_index, (recording, base, note) in enumerate(gosling_calls):
            shift = GOSLING_PITCH_SHIFTS[call_index % len(GOSLING_PITCH_SHIFTS)]
            data, actual_shift = _build_gosling_clip(base, call_index, recording.sample_rate)
            if actual_shift == 0.0 and shift != 0.0:
                method = "synthesized peep fallback (clean peep extraction too short)"
                source_name = "synthesized"
                source_role = "synthesized"
                ref = ""
            else:
                if abs(actual_shift) < 1e-6:
                    pitch_note = "HP 250 Hz, trim 88%, LP 9.0 kHz (near-original pitch)"
                else:
                    pitch_note = (
                        f"pitch {actual_shift:+.1f} st, HP 250 Hz, trim 88%, LP 9.0 kHz"
                    )
                method = f"{pitch_note} [{note}]"
                source_name = recording.name
                source_role = "gosling"
                ref = src_ref(recording, note)
            clips.append(
                GeneratedClip(
                    filename=namer.next("gosling_peep"),
                    group="gosling_peep",
                    samples=finalize_clip(data, "gosling_peep", recording.sample_rate),
                    method=method,
                    source_name=source_name,
                    source_role=source_role,
                    source_ref=ref,
                )
            )

    # --- tackle thud: low-passed normal-honk layer + synthesized thud/noise ---
    normal_calls = calls_by_role.get("normal", [])
    if normal_calls:
        recording, base, note = normal_calls[0]
        low_body = _shift_and_shape(
            base, -12.0, highpass_hz=45.0, lowpass_hz=450.0, trim_fraction=0.85,
            sample_rate=recording.sample_rate,
        )
        thud = synth_thud(recording.sample_rate)
        mix_len = max(len(low_body), len(thud))
        mixed = [0.0] * mix_len
        for i in range(mix_len):
            body = low_body[i] if i < len(low_body) else 0.0
            thump = thud[i] if i < len(thud) else 0.0
            mixed[i] = body * 0.32 + thump * 0.85
        clips.append(
            GeneratedClip(
                filename=namer.next("thud_tackle"),
                group="thud_tackle",
                samples=finalize_clip(mixed, "thud_tackle", recording.sample_rate),
                method=(
                    "normal honk layer: pitch -12.0 st, trim 85%, HP 45 Hz, LP 450 Hz (mix 0.32) + "
                    f"synthesized thud & noise burst (mix 0.85) [{note}]"
                ),
                source_name=recording.name,
                source_role="normal",
                source_ref=src_ref(recording, note),
            )
        )
    else:
        clips.append(
            GeneratedClip(
                filename=namer.next("thud_tackle"),
                group="thud_tackle",
                samples=finalize_clip(synth_thud(), "thud_tackle"),
                method="synthesized thud fallback (no normal honk source configured)",
                source_name="synthesized",
                source_role="synthesized",
                source_ref="",
            )
        )

    # --- capture blip: synthesized (not derived from any recording) ---
    clips.append(
        GeneratedClip(
            filename="capture_blip.wav",
            group="capture_blip",
            samples=finalize_clip(synth_capture_blip(), "capture_blip"),
            method="synthesized two-tone blip (not derived from any recording)",
            source_name="synthesized",
            source_role="synthesized",
            source_ref="",
        )
    )
    return clips


# ---------------------------------------------------------------------------
# QA (objective checks; used by generator and --check)
# ---------------------------------------------------------------------------
def group_from_filename(filename: str) -> str:
    stem = Path(filename).stem
    parts = stem.rsplit("_", 1)
    if len(parts) == 2 and parts[1].isdigit():
        return parts[0]
    return stem


def analyze_wav_file(path: Path) -> QaResult:
    """Validate one committed WAV against every objective quality gate."""
    name = path.name
    group = group_from_filename(name)
    problems: list[str] = []
    measurements: dict[str, float] = {}
    try:
        rate, channels, samples = read_wav_16bit(path)
    except Exception as exc:
        return QaResult(name, group, False, [f"unreadable WAV: {exc}"], measurements)
    if channels != 1:
        problems.append(f"channels={channels}, expected mono")
    if rate != SAMPLE_RATE:
        problems.append(f"sample_rate={rate}, expected {SAMPLE_RATE}")
    if group not in GROUP_RMS_DB:
        problems.append(f"unknown sound group '{group}'")
        return QaResult(name, group, False, problems, measurements)
    if len(samples) < 16:
        problems.append("clip too short")
        return QaResult(name, group, False, problems, measurements)

    ints = [int(round(s * 32768.0)) for s in samples]
    duration = len(samples) / float(rate)
    peak = max(abs(v) for v in ints) / 32768.0
    rms = math.sqrt(sum((v / 32768.0) ** 2 for v in ints) / len(ints))
    rms_db = _linear_to_db(rms)
    peak_db = _linear_to_db(peak)
    dc = abs(sum(ints) / len(ints)) / 32768.0
    max_delta = max((abs(ints[i + 1] - ints[i]) for i in range(len(ints) - 1)), default=0) / 32768.0

    pad_frames = int(round(EDGE_PAD_MS * rate / 1000.0))
    head = ints[:pad_frames]
    tail = ints[-pad_frames:] if pad_frames else []
    head_peak = max((abs(v) for v in head), default=0)
    tail_peak = max((abs(v) for v in tail), default=0)

    full_scale = [i for i, v in enumerate(ints) if abs(v) >= 32760]
    consecutive_clip = any(
        abs(ints[i]) >= 32760 and abs(ints[i + 1]) >= 32760 for i in range(len(ints) - 1)
    )

    low, high = GROUP_DURATION_RANGE[group]
    if not (low <= duration <= high):
        problems.append(f"duration {duration:.3f}s outside [{low}, {high}]")
    peak_gate = _db_to_linear(-1.0)
    if peak > peak_gate:
        problems.append(f"peak {peak_db:.2f} dBFS exceeds -1 dBFS gate")
    if peak < 0.05:
        problems.append(f"peak {peak_db:.1f} dBFS unexpectedly quiet")
    target_rms = GROUP_RMS_DB[group]
    if abs(rms_db - target_rms) > GROUP_RMS_TOLERANCE_DB:
        problems.append(f"RMS {rms_db:.2f} dBFS outside {target_rms:.1f}±{GROUP_RMS_TOLERANCE_DB} dB")
    if dc > 0.0005:
        problems.append(f"DC offset {dc:.6f} too high")
    if head_peak > 2 or tail_peak > 2:
        problems.append("first/last 5 ms are not silent")
    if max_delta > 0.60:
        problems.append(f"adjacent sample jump {max_delta:.3f} suggests a click")
    if full_scale or consecutive_clip:
        problems.append("clipped samples found")
    if rms < 0.03:
        problems.append("clip is effectively silent")

    measurements.update(
        duration_s=duration,
        peak_dbfs=peak_db,
        rms_dbfs=rms_db,
        rms_target_dbfs=target_rms,
        dc=dc,
        max_delta=max_delta,
        head_peak=head_peak,
        tail_peak=tail_peak,
    )
    return QaResult(name, group, not problems, problems, measurements)


def check_pack(out_dir: Path) -> list[QaResult]:
    wavs = sorted(out_dir.glob("*.wav"))
    results = [analyze_wav_file(path) for path in wavs]
    by_group: dict[str, list[float]] = {}
    for result in results:
        rms = result.measurements.get("rms_dbfs")
        if rms is not None and result.ok:
            by_group.setdefault(result.group, []).append(rms)
    for group, values in by_group.items():
        if len(values) > 1 and (max(values) - min(values)) > GROUP_RMS_SPREAD_DB:
            results.append(
                QaResult(
                    f"{group} (family)",
                    group,
                    False,
                    [f"loudness spread {max(values) - min(values):.2f} dB exceeds {GROUP_RMS_SPREAD_DB} dB"],
                )
            )
    return results


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _print_report(clips: list[GeneratedClip], results: list[QaResult]) -> None:
    by_name = {r.filename: r for r in results}
    print(f"Generated {len(clips)} WAV files:")
    print(f"{'file':<26} {'dur(s)':>7} {'RMS dBFS':>9} {'target':>7} {'peak dBFS':>10} {'DC':>9}  source")
    for clip in clips:
        result = by_name.get(clip.filename)
        if result is None or "duration_s" not in result.measurements:
            print(f"{clip.filename:<26} {'n/a':>7} {'n/a':>9} {'n/a':>7} {'n/a':>10} {'n/a':>9}  {clip.source_name}")
            continue
        m = result.measurements
        print(
            f"{clip.filename:<26} {m['duration_s']:>7.3f} {m['rms_dbfs']:>9.2f} "
            f"{m['rms_target_dbfs']:>7.1f} {m['peak_dbfs']:>10.2f} {m['dc']:>9.6f}  {clip.source_name}"
        )


def print_inspection(recordings: list[SourceRecording]) -> None:
    print(f"A1 source inspection ({len(recordings)} recording(s)):")
    for recording in recordings:
        info = inspect_source(recording)
        print("-" * 78)
        print(f"{info['file']}  [role: {info['role']}]")
        print(
            f"  format={info['format']} duration={info['duration_s']:.3f}s "
            f"decoded={info['decoded']}"
        )
        print(
            f"  peak={info['peak_dbfs']:.1f} dBFS rms={info['rms_dbfs']:.1f} dBFS "
            f"dc={info['dc']:.6f} noise_floor(p5)={info['noise_floor_dbfs']:.1f} dBFS "
            f"clipped_samples={info['clipped_samples']}"
        )
        calls = "single" if info["active_regions"] == 1 else "multi-call"
        print(f"  active regions > -34 dBFS: {info['active_regions']} ({calls}) {info['regions']}")
        if "TO BE FILLED" in recording.meta.get("license", ""):
            print("  license/author/url: TO BE FILLED BY OWNER: source URL / author / license")
        else:
            print(
                f"  license={recording.meta.get('license')} author={recording.meta.get('author')} "
                f"url={recording.meta.get('url')}"
            )


def _print_manifest(recordings: list[SourceRecording], clips: list[GeneratedClip]) -> None:
    metas = {r.name: r.meta for r in recordings}
    for clip in clips:
        if clip.source_name == "synthesized":
            print(
                f"| `{clip.filename}` | none — synthesized in `tools/make_goose_sounds.py` | "
                f"{clip.method} | Project code (see LICENSE; synthesized, no recording sample) | "
                "Da Goose Companion |"
            )
            continue
        meta = metas.get(clip.source_name, {})
        license_text = meta.get("license", "TO BE FILLED BY OWNER: source URL / author / license")
        author = meta.get("author", "TO BE FILLED BY OWNER")
        url = meta.get("url", "TO BE FILLED BY OWNER")
        derived = f"`source/{clip.source_ref}`"
        if "TO BE FILLED" in license_text or "TO BE FILLED" in author or "TO BE FILLED" in url:
            attribution = "TO BE FILLED BY OWNER"
            license_cell = "TO BE FILLED BY OWNER: source URL / author / license"
        else:
            attribution = f"Original by {author} — {url}"
            license_cell = f"{license_text} (inherited; modified: yes)"
        print(f"| `{clip.filename}` | {derived} | {clip.method} | {license_cell} | {attribution} |")


def generate(config: PackConfig, source_dir: Path, out_dir: Path) -> int:
    recordings = discover_sources(source_dir, config)
    print(
        "Configured roles: "
        + ", ".join(f"{role}={files}" for role, files in config.roles.items())
    )
    print(f"Loaded {len(recordings)} source recording(s): " + ", ".join(r.name for r in recordings))
    clips = build_pack(recordings, config)
    out_dir.mkdir(parents=True, exist_ok=True)
    expected = {clip.filename for clip in clips}
    for old in out_dir.glob("*.wav"):
        if old.name not in expected:
            old.unlink()
    for clip in clips:
        write_wav_mono16(out_dir / clip.filename, clip.samples)
    results = check_pack(out_dir)
    _print_report(clips, results)
    failures = [r for r in results if not r.ok]
    if failures:
        print("\nQA FAILURES:")
        for result in failures:
            print(f"  {result.filename}: {'; '.join(result.problems)}")
        return 1
    print(
        f"\nAll {len(clips)} clips passed QA: mono 44.1 kHz 16-bit, <= -1 dBFS peak, "
        "loudness-matched to base -17 dBFS (angry +2 dB, peeps -4 dB, short -2 dB), "
        "DC-free, 5 ms silent edges, click/clip-free."
    )
    print("Skipped: honk_long (no clean long take; single-call sources cannot stretch without artifacts).")
    print("Note: capture_blip is synthesized; thud_tackle mixes a derived low layer with synth thud/noise.")
    return 0


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Generate/check Da Goose companion sound pack.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--source-dir", type=Path, default=root / "assets" / "sounds" / "source")
    parser.add_argument("--out", type=Path, default=root / "assets" / "sounds" / "default")
    parser.add_argument("--check", action="store_true", help="Only run objective QA on existing WAVs")
    parser.add_argument("--inspect", action="store_true", help="Print A1 measurements for configured sources")
    parser.add_argument(
        "--print-manifest",
        action="store_true",
        help="Print markdown license manifest rows for the generated recipes",
    )
    args = parser.parse_args(argv)
    config = load_config(args.config)

    if args.check:
        wavs = sorted(args.out.glob("*.wav"))
        if not wavs:
            print(f"No WAVs found in {args.out}")
            return 1
        results = check_pack(args.out)
        passed = sum(1 for r in results if r.ok)
        for result in results:
            if not result.ok:
                print(f"FAIL {result.filename}: {'; '.join(result.problems)}")
        print(f"Checked {len(wavs)} WAV files in {args.out}: {passed}/{len(results)} checks passed.")
        return 0 if all(r.ok for r in results) else 1

    if args.inspect:
        recordings = discover_sources(args.source_dir, config)
        print_inspection(recordings)
        return 0

    if args.print_manifest:
        recordings = discover_sources(args.source_dir, config)
        clips = build_pack(recordings, config)
        _print_manifest(recordings, clips)
        return 0

    return generate(config, args.source_dir, args.out)


if __name__ == "__main__":
    raise SystemExit(main())
