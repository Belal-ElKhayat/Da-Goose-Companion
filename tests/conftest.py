"""Shared pytest configuration: forces headless Qt before any GUI imports."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    """Session-wide QApplication for offscreen GUI smoke tests."""
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture(autouse=True)
def _reset_sound_fx():
    """Keep sound-engine class state isolated between tests."""
    from da_goose.sound_bank import SoundBank
    from da_goose.sound_effects import SoundFX

    saved_backend = SoundBank._backend
    SoundBank.reset_state()
    SoundFX._playing = False
    SoundFX._last_play = 0.0
    SoundFX._last_play_by_key.clear()
    SoundFX.configure(True, 0.7, "default")
    yield
    SoundFX._playing = False
    SoundFX._last_play = 0.0
    SoundFX._last_play_by_key.clear()
    SoundFX.configure(True, 0.7, "default")
    SoundBank._backend = saved_backend
    SoundBank.reset_state()
