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
    from da_goose.sound_effects import SoundFX

    SoundFX._playing = False
    SoundFX._last_play = 0.0
    SoundFX._last_play_by_key.clear()
    SoundFX.configure(True, 0.7)
    yield
    SoundFX._playing = False
    SoundFX._last_play = 0.0
    SoundFX._last_play_by_key.clear()
    SoundFX.configure(True, 0.7)
