# Contributing to Da Goose Companion

Thanks for helping make the goose more stable and more annoying (in a good way).

## Development setup

```powershell
git clone https://github.com/Belal-ElKhayat/Da-Goose-Companion.git
cd Da-Goose-Companion
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

Run the app from source with `python main.py` (or `python -m da_goose`).

## Checks before opening a PR

```powershell
python -m ruff check .
python -m ruff check . --fix        # optional auto-fixes
python -m mypy da_goose
$env:QT_QPA_PLATFORM = "offscreen"
python -m pytest
python -m PyInstaller --noconfirm main.spec   # packaging smoke test
```

CI runs these on Windows with Python 3.12 and 3.13.

## Code style & architecture

- Python 3.10+ syntax, type hints throughout, `from __future__ import annotations`.
- Keep Windows-only calls guarded so modules import and tests run on non-Windows CI/dev machines.
- Never rewrite working code just to change style; keep diffs focused.
- Preserve the goose's humor and personality in quips/dialogue; don't sanitize it into corporate oatmeal.
- No heavy runtime dependencies — only PyQt6 is required at runtime. Goose sounds come from the bundled pack (`assets/sounds/default/`) or a user override pack; synthesized fallbacks in `da_goose/sound_effects.py` are used for missing/failed groups and for events that have no recording.
- Never log or persist API keys, screenshots, or raw window titles. Use `da_goose.secure_storage` for secrets and `logging.getLogger("da_goose.*")` for logs.
- Data files belong in `da_goose/data/` and must be declared in `pyproject.toml` package data and `main.spec` datas.
- Keep the version in sync across `da_goose/__init__.py`, `assets/version_info.txt`, and `installer/DaGooseCompanion.iss`.

### Where things live
- `da_goose/goose_window.py` — window, tray/context menu, timers, pause/anchoring, AI peek orchestration.
- `da_goose/goose_painter.py` — vector art and idle/chaos animation state machine.
- `da_goose/window_monitor.py` — foreground window metadata, keyword matching, thresholds/allowlist, doomscroll state.
- `da_goose/settings_dialog.py`, `dialogs.py` — Preferences, consent, About.
- `da_goose/ai_worker.py` — GUI-thread capture, Gemini request/response helpers, workers.
- `da_goose/sound_effects.py` — pure synthesis helpers + cached/rate-limited Windows playback.
- `da_goose/config_manager.py`, `secure_storage.py`, `constants.py`, `logging_setup.py`, `updater.py`, `win_utils.py` — supporting logic.

## Tests

Add pure-logic tests where possible (config migrations, matching, Gemini parsing, synthesis validation, anchor math, version comparison). QThread/UI smoke tests should work with `QT_QPA_PLATFORM=offscreen`. Avoid live network calls and real API keys in tests.

## Commits & PRs

- Small, logical commits; explain the "why" in the message.
- Update `CHANGELOG.md` under the current version section for user-visible changes.
- Include screenshots/GIFs for visual changes.
- By contributing you agree your contributions are licensed under the repository's license terms (see [LICENSE](LICENSE)).

## Release process

1. Bump `__version__` in `da_goose/__init__.py`, `assets/version_info.txt` (`filevers`/`prodvers`/version strings), and `installer/DaGooseCompanion.iss` (`MyAppVersion`).
2. Update `CHANGELOG.md` and `da_goose/constants.py` if model IDs or consent text changed (bump `AI_CONSENT_VERSION` when consent/data-use text changes materially).
3. Run the full check suite above; manually smoke-test on Windows (see manual test notes below).
4. Commit, then push a tag `vX.Y.Z`. The `Release` workflow verifies the tag matches `da_goose.__version__`, runs lint/type/tests, builds the executable and Inno Setup installer, generates `SHA256SUMS.txt`, and publishes a GitHub Release.
5. Download the release assets and verify install/uninstall + checksums before announcing.

### Release signing & verification

**Code signing (strongly recommended for public releases).** Windows SmartScreen warns on unsigned PyInstaller executables. Obtain an Authenticode code-signing certificate (OV or EV, from a trusted CA) and either:

- **CI signing (recommended):** add repository secrets `WINDOWS_CERT_PFX_BASE64` (base64 of your `.pfx`) and `WINDOWS_CERT_PASSWORD`. The release workflow's optional step uses `signtool.exe sign /fd SHA256 /tr ...` with a DigiCert RFC 3161 timestamp and skips itself when the secrets are absent. Treat the `.pfx` and password as high-value secrets; rotate/revoke if exposed and restrict workflow permissions to trusted branches/tags.
- **Local signing:**

  ```powershell
  & "$env:ProgramFiles(x86)\Windows Kits\10\bin\<version>\x64\signtool.exe" sign `
    /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 `
    /f path\to\cert.pfx /p $env:CERT_PASSWORD dist\DaGooseCompanion.exe
  Get-AuthenticodeSignature dist\DaGooseCompanion.exe | Format-List Status, SignerCertificate
  ```

  Rebuild the installer after signing the EXE so it packages the signed binary.

**Checksums.** The release workflow publishes `SHA256SUMS.txt` covering the portable EXE and installer. To verify or regenerate locally:

```powershell
Get-FileHash -Algorithm SHA256 dist\DaGooseCompanion-v1.1.0-portable.exe, installer\Output\DaGooseCompanion-Setup-1.1.0.exe |
  ForEach-Object { "$($_.Hash.ToLower())  $(Split-Path $_.Path -Leaf)" }
```

**VirusTotal / false positives.** Unsigned PyInstaller single-file apps sometimes trip a few heuristic engines.

- After signing, upload the final `DaGooseCompanion.exe` and installer to https://www.virustotal.com/ for a community scan and link the scan in the release notes if helpful.
- **Only upload release binaries.** Never upload `config.json`, logs, screenshots, or anything containing your API key.
- If an engine flags the build, use VirusTotal's false-positive contact or the vendor's submission form, include the SHA-256 and signing certificate details, and consider submitting the PyInstaller bootloader false-positive report upstream.
- Do not claim "100% clean" on VirusTotal; report the scan result as-is.

### Manual test checklist (Windows)

Run through these before tagging a release; automated tests can't cover everything:

- [ ] Fresh install and first-run consent dialog (accept and decline paths).
- [ ] Upgrade from a beta `config.json` (plaintext key migration, scale, retired model).
- [ ] Tray icon, tray menu parity, notifications on/off, tray-unavailable fallback.
- [ ] Multi-monitor with taskbar on bottom/top/left/right, auto-hide, display scale 100%/125%/150%, drag across monitors.
- [ ] Fullscreen app/game pauses goose and restores it afterward; lock/unlock, sleep/resume.
- [ ] Doomscroll Guard scolds, snoozes, allowlist, per-keyword threshold, opt-in Boss Chase closes/tackle flow.
- [ ] AI Test Key and manual/auto peek with consent, exclusions, active-window mode; listen for capture blip.
- [ ] Sound listening pass at multiple volumes; verify no pops/clipping and rate limiting under rapid clicks.
- [ ] Start with Windows, Check for Updates, About, Open Log Folder, single-instance message, clean exit/uninstall (user data retained).
