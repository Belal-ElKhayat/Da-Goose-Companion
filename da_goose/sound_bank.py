"""File-backed goose sound bank with bundled default pack and user overrides.

Layout
------
* Bundled pack: ``assets/sounds/default/*.wav`` (also bundled inside the
  PyInstaller executable through :func:`da_goose.resources.resource_path`).
* User pack: ``%APPDATA%\\DaGooseCompanion\\sounds\\*.wav``.

WAV filenames are grouped by prefix: trailing ``_NN`` numbering is stripped,
so ``honk_01.wav``..``honk_06.wav`` form group ``honk``, while
``honk_happy.wav``, ``gosling_peep_01.wav``, ``thud_tackle.wav`` and
``capture_blip.wav`` are groups of their own.

When the ``user`` pack is selected, a user group replaces the bundled group
with the same prefix as a whole (for example a user ``honk_*.wav`` set takes
over ``honk``); groups the user has not supplied still come from the bundled
pack.  Missing or unreadable groups are reported and callers fall back to the
synthesized sounds in :mod:`da_goose.sound_effects`.

Playback prefers a small pool of ``QSoundEffect`` voices (QtMultimedia) so
short honks can overlap; when QtMultimedia is unavailable it falls back to
``SoundFX.play_wav_bytes_async`` (winsound).  Every failure is swallowed and
logged, never raised to the GUI.
"""

from __future__ import annotations

import logging
import random
import threading
import time
import wave
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from .logging_setup import get_app_dir
from .resources import resource_path

log = logging.getLogger("da_goose.sound_bank")

PACK_DEFAULT = "default"
PACK_USER = "user"
VALID_PACKS = (PACK_DEFAULT, PACK_USER)

#: Tiny per-play volume variation so repeated honks never sound stamped out.
VOLUME_VARIATION = (0.88, 1.0)


def normalize_pack(pack: object) -> str:
    value = str(pack or "").strip().lower()
    return value if value in VALID_PACKS else PACK_DEFAULT


def bundled_sounds_dir() -> Path:
    """Return the bundled default sound pack directory (frozen-aware)."""
    return resource_path("assets", "sounds", "default")


def user_sounds_dir() -> Path:
    """Return the per-user override sound folder."""
    return get_app_dir() / "sounds"


def ensure_user_sounds_dir() -> Path:
    """Create (if needed) and return the user override sound folder."""
    path = user_sounds_dir()
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError:
        log.debug("Could not create user sound folder %s", path, exc_info=True)
    return path


def group_for_stem(stem: str) -> str:
    """Group a WAV stem by removing a trailing ``_NN`` variant number."""
    head, sep, tail = stem.rpartition("_")
    if sep and tail.isdigit():
        return head.lower()
    return stem.lower()


def scan_sound_dir(directory: Path | None) -> dict[str, list[Path]]:
    """Return ``{group: [wav paths sorted by name]}`` for one folder."""
    groups: dict[str, list[Path]] = {}
    if directory is None:
        return groups
    try:
        if not directory.is_dir():
            return groups
        entries = sorted(directory.iterdir(), key=lambda p: p.name.casefold())
    except OSError:
        log.debug("Could not scan sound folder %s", directory, exc_info=True)
        return groups
    for path in entries:
        try:
            if not path.is_file() or path.suffix.lower() != ".wav":
                continue
        except OSError:
            continue
        group = group_for_stem(path.stem)
        groups.setdefault(group, []).append(path)
    return groups


def build_pack_groups(
    pack: object,
    bundled_dir: Path | None,
    user_dir: Path | None,
) -> dict[str, list[Path]]:
    """Merge bundled and user groups according to ``pack``.

    ``default`` ignores the user folder entirely.  ``user`` replaces a bundled
    group whenever the user folder defines the same prefix and keeps bundled
    groups the user has not overridden.
    """
    merged = scan_sound_dir(bundled_dir)
    if normalize_pack(pack) == PACK_USER:
        merged.update(scan_sound_dir(user_dir))
    return dict(sorted(merged.items()))


def validate_wav_file(path: Path) -> bool:
    """Cheap header check that ``path`` is a short 16-bit PCM WAV."""
    try:
        with wave.open(str(path), "rb") as reader:
            channels = reader.getnchannels()
            width = reader.getsampwidth()
            rate = reader.getframerate()
            frames = reader.getnframes()
    except Exception:
        return False
    if channels not in (1, 2) or width != 2:
        return False
    if not (8000 <= rate <= 192000):
        return False
    if frames < 64:
        return False
    duration = frames / float(rate)
    return 0.01 <= duration <= 5.0


def pick_next_file(
    files: Sequence[Path],
    previous_name: str | None,
    rng: random.Random,
) -> Path:
    """Choose a random file without repeating the previous one if possible."""
    if len(files) == 1:
        return files[0]
    candidates = [p for p in files if p.name.casefold() != (previous_name or "")]
    if not candidates:
        candidates = list(files)
    return rng.choice(candidates)


class PlayStatus(str, Enum):
    """Outcome of a sound-bank event request."""

    PLAYED = "played"
    DISABLED = "disabled"
    RATE_LIMITED = "rate_limited"
    MISSING = "missing"
    FAILED = "failed"


@dataclass(frozen=True)
class EventSpec:
    """Maps an app sound event to fallback-ordered clip groups."""

    groups: tuple[str, ...]
    min_interval: float = 0.16


#: Event -> clip groups.  The first group that has at least one valid WAV wins;
#: if none has one the caller plays its tamed synthesized fallback.
EVENT_SPECS: dict[str, EventSpec] = {
    "honk": EventSpec(("honk",), 0.14),
    "greet": EventSpec(("honk_happy", "honk"), 0.4),
    "chatter": EventSpec(("honk_short", "honk"), 0.8),
    "scold": EventSpec(("honk_angry", "honk"), 0.3),
    "rampage": EventSpec(("honk_angry", "honk"), 0.3),
    "tackle_thud": EventSpec(("thud_tackle",), 0.3),
    "tackle_honk": EventSpec(("honk_angry", "honk"), 0.3),
    "steal": EventSpec(("honk",), 0.3),
    "capture": EventSpec(("capture_blip",), 0.4),
    "gosling": EventSpec(("gosling_peep",), 0.18),
    "explosion": EventSpec(("explosion",), 0.5),
    "dj": EventSpec(("honk",), 0.36),
    "nap": EventSpec(("honk_short", "honk"), 0.5),
    "wake": EventSpec(("honk_short", "honk"), 0.5),
}


# ---------------------------------------------------------------------------
# Playback backends
# ---------------------------------------------------------------------------
class PlaybackBackend:
    """Minimal backend interface (pluggable for tests)."""

    def play_file(self, path: Path, volume: float) -> bool:
        raise NotImplementedError

    def warm_up(self, files: Sequence[Path]) -> None:
        return None


class QtSoundBackend(PlaybackBackend):
    """Plays WAV files through a small QSoundEffect pool (winsound fallback)."""

    POOL_SIZE = 4

    def __init__(self, pool_size: int = POOL_SIZE):
        self._pool_size = max(1, int(pool_size))
        self._players: list[Any] = []
        self._sources: list[str] = []
        self._next_voice = 0
        self._lock = threading.Lock()
        self._qt_unavailable = False

    @staticmethod
    def _in_gui_thread() -> bool:
        try:
            from PyQt6.QtCore import QCoreApplication, QThread

            app = QCoreApplication.instance()
            return app is not None and QThread.currentThread() is app.thread()
        except Exception:
            return False

    def _ensure_pool(self) -> bool:
        if self._players:
            return True
        if self._qt_unavailable or not self._in_gui_thread():
            return False
        try:
            from PyQt6.QtMultimedia import QSoundEffect
        except Exception:
            self._qt_unavailable = True
            log.info("QtMultimedia unavailable; sound bank will use winsound fallback")
            return False
        try:
            players = [QSoundEffect() for _ in range(self._pool_size)]
        except Exception:
            self._qt_unavailable = True
            log.warning("Could not create QSoundEffect pool; using winsound fallback", exc_info=True)
            return False
        with self._lock:
            self._players = players
            self._sources = [""] * len(players)
        return True

    def play_file(self, path: Path, volume: float) -> bool:
        if self._in_gui_thread():
            try:
                if self._ensure_pool() and self._play_qt(path, volume):
                    return True
            except Exception:
                log.debug("QSoundEffect playback failed for %s", path.name, exc_info=True)
        return self._play_winsound(path)

    def _play_qt(self, path: Path, volume: float) -> bool:
        from PyQt6.QtCore import QUrl
        from PyQt6.QtMultimedia import QSoundEffect

        with self._lock:
            if not self._players:
                return False
            index = next(
                (i for i, p in enumerate(self._players) if not p.isPlaying()),
                None,
            )
            if index is None:
                index = self._next_voice % len(self._players)
                self._next_voice = (index + 1) % len(self._players)
            player = self._players[index]
            source = str(path)
            if self._sources[index] != source:
                player.setSource(QUrl.fromLocalFile(source))
                self._sources[index] = source
        player.setVolume(max(0.0, min(1.0, float(volume))))
        player.play()
        try:
            if player.status() == QSoundEffect.Status.Error:
                log.warning("QSoundEffect could not load %s; trying winsound fallback", path.name)
                with self._lock:
                    self._sources[index] = ""
                return False
        except Exception:
            pass
        return True

    @staticmethod
    def _play_winsound(path: Path) -> bool:
        try:
            from .sound_effects import SoundFX

            return SoundFX.play_wav_bytes_async(path.read_bytes(), key=f"bank:{path.name}")
        except Exception:
            log.debug("Winsound fallback failed for %s", path.name, exc_info=True)
            return False

    def warm_up(self, files: Sequence[Path]) -> None:
        if not files or not self._in_gui_thread():
            return
        try:
            if not self._ensure_pool():
                return
            from PyQt6.QtCore import QUrl

            with self._lock:
                for index, path in enumerate(files[: len(self._players)]):
                    source = str(path)
                    if self._sources[index] != source:
                        self._players[index].setSource(QUrl.fromLocalFile(source))
                        self._sources[index] = source
        except Exception:
            log.debug("Sound bank warm-up failed", exc_info=True)


# ---------------------------------------------------------------------------
# Sound bank
# ---------------------------------------------------------------------------
class SoundBank:
    """Scans packs, selects non-repeating clips and plays them safely."""

    _lock = threading.RLock()
    _backend: PlaybackBackend = QtSoundBackend()
    _rng = random.Random()

    # Cached pack state
    _pack_key: tuple[Any, ...] | None = None
    _groups: dict[str, list[Path]] = {}
    _valid_cache: dict[Path, tuple[int, int, bool]] = {}

    # Playback coordination
    _last_play_by_event: dict[str, float] = {}
    _last_file_by_group: dict[str, str] = {}
    _logged_missing: set[tuple[str, str]] = set()
    _logged_invalid: set[tuple[str, int, int]] = set()
    last_played_file: Path | None = None
    last_played_volume: float = 0.0

    # ------------------------------------------------------------------
    # Configuration / test hooks
    # ------------------------------------------------------------------
    @classmethod
    def set_backend(cls, backend: PlaybackBackend) -> None:
        cls._backend = backend

    @classmethod
    def reset_state(cls) -> None:
        """Clear caches, timers and selection state (keeps backend choice)."""
        with cls._lock:
            cls._pack_key = None
            cls._groups = {}
            cls._valid_cache = {}
            cls._last_play_by_event = {}
            cls._last_file_by_group = {}
            cls._logged_missing = set()
            cls._logged_invalid = set()
            cls.last_played_file = None
            cls.last_played_volume = 0.0
        cls._rng = random.Random()

    @classmethod
    def invalidate(cls) -> None:
        """Force the next sound to rescan the pack folders."""
        with cls._lock:
            cls._pack_key = None

    @staticmethod
    def _master_enabled_and_volume() -> tuple[bool, float]:
        from .sound_effects import SoundFX

        try:
            volume = max(0.0, min(1.0, float(SoundFX.volume)))
        except (TypeError, ValueError):
            volume = 0.7
        return bool(SoundFX.enabled), volume

    @staticmethod
    def _current_pack() -> str:
        from .sound_effects import SoundFX

        return normalize_pack(getattr(SoundFX, "sound_pack", PACK_DEFAULT))

    # ------------------------------------------------------------------
    # Pack discovery / validation
    # ------------------------------------------------------------------
    @classmethod
    def _dir_stamp(cls, path: Path | None) -> tuple[int, int] | None:
        if path is None:
            return None
        try:
            stat = path.stat()
        except OSError:
            return None
        return (stat.st_mtime_ns, stat.st_size)

    @classmethod
    def _ensure_pack_locked(cls, pack: str, *, force: bool = False) -> dict[str, list[Path]]:
        bundled = bundled_sounds_dir()
        user = user_sounds_dir() if pack == PACK_USER else None
        key = (pack, str(bundled), str(user), cls._dir_stamp(bundled), cls._dir_stamp(user))
        if not force and cls._pack_key == key:
            return cls._groups

        raw_groups = build_pack_groups(pack, bundled, user)
        groups: dict[str, list[Path]] = {}
        for group, paths in raw_groups.items():
            valid = [p for p in paths if cls._is_valid(p)]
            if valid:
                groups[group] = valid
        cls._pack_key = key
        cls._groups = groups
        return groups

    @classmethod
    def _is_valid(cls, path: Path) -> bool:
        try:
            stat = path.stat()
        except OSError:
            return False
        stamp = (stat.st_mtime_ns, stat.st_size)
        cached = cls._valid_cache.get(path)
        if cached is not None and cached[:2] == stamp:
            return cached[2]
        ok = validate_wav_file(path)
        if len(cls._valid_cache) > 512:
            cls._valid_cache.clear()
        cls._valid_cache[path] = (stamp[0], stamp[1], ok)
        if not ok:
            log_id = (str(path), stamp[0], stamp[1])
            if log_id not in cls._logged_invalid:
                cls._logged_invalid.add(log_id)
                log.warning("Skipping invalid sound file: %s", path)
        return ok

    @classmethod
    def groups(cls, pack: object | None = None) -> dict[str, list[Path]]:
        """Return the validated ``{group: files}`` for ``pack`` (current if None)."""
        resolved = normalize_pack(pack) if pack is not None else cls._current_pack()
        with cls._lock:
            groups = cls._ensure_pack_locked(resolved)
            return {group: list(files) for group, files in groups.items()}

    @classmethod
    def preload_async(cls, pack: object | None = None) -> None:
        """Scan and validate the pack on a daemon thread."""
        resolved = normalize_pack(pack) if pack is not None else cls._current_pack()

        def _run() -> None:
            try:
                with cls._lock:
                    groups = cls._ensure_pack_locked(resolved, force=True)
                    summary = {group: len(files) for group, files in groups.items()}
                log.info("Sound pack '%s' ready: %s", resolved, summary)
            except Exception:
                log.debug("Sound bank preload failed", exc_info=True)

        try:
            threading.Thread(target=_run, daemon=True, name="DaGooseSoundBankPreload").start()
        except Exception:
            log.debug("Could not start sound bank preload thread", exc_info=True)

    @classmethod
    def warm_up(cls) -> None:
        """Ask the backend to preload representative clips (main thread)."""
        try:
            pack = cls._current_pack()
            with cls._lock:
                groups = cls._ensure_pack_locked(pack)
                files: list[Path] = []
                for group in (
                    "honk_happy",
                    "honk",
                    "honk_short",
                    "honk_angry",
                    "gosling_peep",
                    "capture_blip",
                    "thud_tackle",
                ):
                    group_files = groups.get(group)
                    if group_files and group_files[0] not in files:
                        files.append(group_files[0])
            cls._backend.warm_up(files)
        except Exception:
            log.debug("Sound bank warm-up failed", exc_info=True)

    # ------------------------------------------------------------------
    # Selection / playback
    # ------------------------------------------------------------------
    @classmethod
    def _select_for_event_locked(
        cls,
        event: str,
        groups: dict[str, list[Path]],
        pack: str,
    ) -> tuple[str, Path] | None:
        spec = EVENT_SPECS.get(event)
        if spec is None:
            log.warning("Unknown sound bank event: %s", event)
            return None
        for group in spec.groups:
            files = groups.get(group)
            if not files:
                continue
            clip = pick_next_file(files, cls._last_file_by_group.get(group), cls._rng)
            cls._last_file_by_group[group] = clip.name.casefold()
            return group, clip
        missing_key = (pack, event)
        if missing_key not in cls._logged_missing:
            cls._logged_missing.add(missing_key)
            log.info(
                "No sound files for event '%s' (tried groups: %s) in pack '%s'; using synthesized fallback",
                event,
                ", ".join(spec.groups),
                pack,
            )
        return None

    @classmethod
    def select_clip(cls, event: str, *, pack: object | None = None) -> Path | None:
        """Pick the next clip for ``event`` without rate limiting (for tests)."""
        resolved = normalize_pack(pack) if pack is not None else cls._current_pack()
        with cls._lock:
            groups = cls._ensure_pack_locked(resolved)
            selected = cls._select_for_event_locked(event, groups, resolved)
            return selected[1] if selected else None

    @classmethod
    def play_event(cls, event: str, *, pack: object | None = None) -> PlayStatus:
        """Play the best bank clip for ``event``; returns what happened."""
        try:
            enabled, master_volume = cls._master_enabled_and_volume()
            if not enabled or master_volume <= 0.0:
                return PlayStatus.DISABLED
            spec = EVENT_SPECS.get(event)
            if spec is None:
                log.warning("Unknown sound bank event: %s", event)
                return PlayStatus.MISSING
            resolved = normalize_pack(pack) if pack is not None else cls._current_pack()
            now = time.monotonic()
            with cls._lock:
                last = cls._last_play_by_event.get(event)
                if last is not None and now - last < spec.min_interval:
                    return PlayStatus.RATE_LIMITED
                groups = cls._ensure_pack_locked(resolved)
                selected = cls._select_for_event_locked(event, groups, resolved)
                if selected is None:
                    return PlayStatus.MISSING
                _group, clip = selected
                volume = master_volume * cls._rng.uniform(*VOLUME_VARIATION)
                cls._last_play_by_event[event] = now
                cls.last_played_file = clip
                cls.last_played_volume = volume
            played = cls._backend.play_file(clip, volume)
            return PlayStatus.PLAYED if played else PlayStatus.FAILED
        except Exception:
            log.debug("Sound bank playback failed for event %s", event, exc_info=True)
            return PlayStatus.FAILED
