"""Best-effort GitHub release update checker for Da Goose Companion."""

from __future__ import annotations

import json
import logging
import re
import urllib.request

from PyQt6.QtCore import QThread, pyqtSignal

from . import GITHUB_REPO, RELEASES_URL, __version__

log = logging.getLogger("da_goose.updater")

API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"


def parse_version(text: str) -> tuple[int, ...]:
    """Parse 'v1.2.3' / '1.2.3-beta' into a comparable integer tuple."""
    match = re.search(r"(\d+(?:\.\d+)*)", str(text or ""))
    if not match:
        return (0,)
    return tuple(int(part) for part in match.group(1).split("."))


def is_newer_version(latest: str, current: str = __version__) -> bool:
    a, b = list(parse_version(latest)), list(parse_version(current))
    length = max(len(a), len(b))
    a += [0] * (length - len(a))
    b += [0] * (length - len(b))
    return tuple(a) > tuple(b)


def parse_latest_release(data: object) -> tuple[str, str]:
    """Return ``(tag_name, html_url)`` from GitHub's release JSON."""
    if not isinstance(data, dict):
        raise ValueError("invalid release payload")
    tag = str(data.get("tag_name") or "").strip()
    url = str(data.get("html_url") or RELEASES_URL).strip()
    if not tag:
        raise ValueError("release has no tag_name")
    return tag, url


class UpdateCheckWorker(QThread):
    """Checks the latest GitHub release off the GUI thread."""

    #: (ok, message, url)
    result = pyqtSignal(bool, str, str)  # type: ignore[call-arg]

    def __init__(self, parent=None):
        super().__init__(parent)

    def run(self):
        try:
            req = urllib.request.Request(
                API_URL,
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": f"DaGooseCompanion/{__version__}",
                },
            )
            with urllib.request.urlopen(req, timeout=8) as response:
                data = json.loads(response.read(200_000).decode("utf-8"))
            tag, url = parse_latest_release(data)
            if is_newer_version(tag, __version__):
                self.result.emit(True, f"A newer version {tag} is available (you have v{__version__}).", url)
            else:
                self.result.emit(True, f"You're up to date on v{__version__}.", RELEASES_URL)
        except Exception as exc:
            log.info("Update check failed: %s", getattr(exc, "reason", exc))
            self.result.emit(False, "Could not check for updates right now. You can visit the releases page manually.", RELEASES_URL)
