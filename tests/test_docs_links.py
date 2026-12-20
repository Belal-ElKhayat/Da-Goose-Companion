"""Docs link check: relative links and images in repository markdown must resolve.

Scans the top-level docs plus the sound-pack docs and verifies that every
relative link target (paths only, anchors and external URLs are skipped)
points to an existing file.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

LINK_RE = re.compile(r"\]\(([^)]*)\)")
EXTERNAL_PREFIXES = ("http://", "https://", "mailto:")


def _md_files() -> list[Path]:
    files = sorted(ROOT.glob("*.md"))
    files.extend(sorted(ROOT.glob("assets/sounds/*.md")))
    return files


def _link_targets(text: str) -> list[str]:
    targets: list[str] = []
    for match in LINK_RE.finditer(text):
        raw = match.group(1).strip()
        if raw.startswith("<") and raw.endswith(">"):
            raw = raw[1:-1]
        else:
            parts = raw.split()
            if not parts:
                continue
            raw = parts[0]
        if not raw or raw.startswith(EXTERNAL_PREFIXES) or raw.startswith("#"):
            continue
        targets.append(raw)
    return targets


def test_docs_relative_links_exist() -> None:
    files = _md_files()
    assert files, "no markdown files found"
    checked = 0
    for md in files:
        text = md.read_text(encoding="utf-8")
        for target in _link_targets(text):
            path = (md.parent / target.split("#", 1)[0]).resolve()
            assert path.exists(), f"{md}: broken relative link {target}"
            checked += 1
    assert checked > 0, "no relative links were checked"
