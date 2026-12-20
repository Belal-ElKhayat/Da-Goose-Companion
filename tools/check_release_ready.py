#!/usr/bin/env python3
"""Release readiness gate for Da Goose Companion sound assets.

Checks (stdlib-only):

1. ``assets/sounds/LICENSES.md`` has no remaining ``TO BE FILLED`` placeholders.
2. Every bundled WAV in ``assets/sounds/default`` has a manifest row in
   ``LICENSES.md`` and vice versa.
3. Every WAV passes the objective QA in ``tools/make_goose_sounds.py``.

Exit code is 0 only when every check passes.  The project is deliberately
*not* release-ready while source recordings 2 and 3 lack owner-confirmed
license/attribution (see ``assets/sounds/LICENSES.md``).
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACEHOLDER = "TO BE FILLED BY OWNER"
MANIFEST_WAV_RE = re.compile(r"^\|\s*`([^`]+\.wav)`\s*\|", re.MULTILINE)


def find_pending_rows(text: str) -> list[str]:
    """Return lines of ``text`` that still contain the pending placeholder."""
    return [line.strip() for line in text.splitlines() if PLACEHOLDER in line]


def manifest_wav_names(text: str) -> set[str]:
    """WAV filenames with a row in the derived sound manifest table."""
    return set(MANIFEST_WAV_RE.findall(text))


def check_manifest_coverage(text: str, wav_dir: Path) -> list[str]:
    """Compare manifest rows with the WAV files present in ``wav_dir``."""
    wavs = {p.name for p in wav_dir.glob("*.wav")}
    listed = manifest_wav_names(text)
    problems: list[str] = []
    missing = sorted(wavs - listed)
    extra = sorted(listed - wavs)
    if missing:
        problems.append(f"WAVs missing from LICENSES.md manifest: {', '.join(missing)}")
    if extra:
        problems.append(f"LICENSES.md rows without a bundled WAV: {', '.join(extra)}")
    return problems


def check_audio_qa(wav_dir: Path) -> list[str]:
    """Run the generator's objective QA over ``wav_dir``."""
    spec = importlib.util.spec_from_file_location(
        "make_goose_sounds", Path(__file__).resolve().parent / "make_goose_sounds.py"
    )
    if spec is None or spec.loader is None:  # pragma: no cover - environment guard
        return ["cannot import tools/make_goose_sounds.py"]
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    problems: list[str] = []
    for result in module.check_pack(wav_dir):
        if not result.ok:
            problems.append(f"{result.filename}: {'; '.join(result.problems)}")
    return problems


def run_gate(root: Path = ROOT) -> list[str]:
    """Return a list of release-blocking problems (empty means ready)."""
    manifest_path = root / "assets" / "sounds" / "LICENSES.md"
    wav_dir = root / "assets" / "sounds" / "default"
    problems: list[str] = []
    if not manifest_path.is_file():
        return [f"missing manifest: {manifest_path}"]
    text = manifest_path.read_text(encoding="utf-8")
    pending = find_pending_rows(text)
    if pending:
        problems.append(
            f"{len(pending)} unresolved license/attribution row(s) contain "
            f"'{PLACEHOLDER}' in {manifest_path.name}"
        )
    if not wav_dir.is_dir():
        problems.append(f"missing sound pack directory: {wav_dir}")
    else:
        problems.extend(check_manifest_coverage(text, wav_dir))
        problems.extend(check_audio_qa(wav_dir))
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check whether sound assets are ready to release.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument(
        "--list-pending",
        action="store_true",
        help="Print every manifest line containing the pending placeholder",
    )
    args = parser.parse_args(argv)
    problems = run_gate(args.root)
    if args.list_pending:
        text = (args.root / "assets" / "sounds" / "LICENSES.md").read_text(encoding="utf-8")
        for line in find_pending_rows(text):
            print(line)
    if problems:
        print("RELEASE BLOCKED:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print("Release gate passed: licenses filled, manifest complete, audio QA green.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
