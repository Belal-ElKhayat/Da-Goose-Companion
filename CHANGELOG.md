# Changelog

All notable changes to Da Goose Companion are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [1.1.0] — 2026-12-20

First stable release. See the per-section notes below for everything that changed since the beta snapshot.

### Added
- Versioned single source of truth (`da_goose.__version__`) and packaged `da_goose/` layout with `python -m da_goose`, `main.py`, and a `da-goose` GUI script.
- First-run privacy & AI consent dialog (versioned) with Google Gemini data-use disclosures; declining keeps local features working and disables AI peeking/auto-peek.
- Windows DPAPI encryption for the Gemini API key (`gemini_api_key_enc`), with legacy plaintext migration.
- Tabbed, resizable Settings dialog with Test Key button, editable curated model list, capture mode (monitor under cursor vs active window), "Never capture" exclusions, per-keyword thresholds, allowlist, snooze controls, opt-in Boss Chase rampage, volume slider, Start with Windows toggle, tray notification toggle, Open Log Folder, and consent review.
- About dialog, Check for Updates (GitHub Releases API with version comparison), single-instance lock, rotating file logging with crash hooks, atomic config saves with corrupt-config backup, and config schema migrations.
- New modules: `constants`, `dialogs`, `logging_setup`, `secure_storage`, `updater`, `win_utils`; `da_goose/data/scold_quips.json` quip file; `focus` (pure Pomodoro model), `achievements`, `daily_stats`, `daily_stats_report`, and `onboarding` (not yet wired into the UI).
- Doomscroll Guard: per-keyword thresholds, allowlist, snoozed state persisted to config with in-app guard indicator pill, snooze 15/60 min and clear snooze menu items.
- Fullscreen-app pause (configurable), sleep/resume and lock/unlock/RDP session handling via native Windows event filter, paused render loop while hidden/asleep.
- Multi-monitor and taskbar-edge aware anchoring (top/bottom/left/right, auto-hide, centered taskbar, saved position clamping).
- Session-aware UI: tray right-click and goose right-click share one live menu; tray icon gracefully degrades when no system tray is available.
- Bundled sound pack: 19 mono 44.1 kHz 16-bit WAV clips in `assets/sounds/default/` (groups `honk`, `honk_happy`, `honk_short`, `honk_angry`, `gosling_peep`, `thud_tackle`, `capture_blip`) derived from three owner-supplied CC0 Freesound recordings, plus a user override pack at `%APPDATA%\DaGooseCompanion\sounds\`; unsupplied groups fall back to the bundled pack, and missing or unreadable groups fall back to synthesized sounds.
- Procedural sound engine upgrades: master volume (0–100%) stored in config, cached WAV bytes pre-generated off the GUI thread, rate limiting/anti-overlap, silent failure when disabled/non-Windows, nasal/reedy goose honks with pitch glides and three subtle variants per honk, shared DC removal/edge fades/loudness normalization, and a new capture blip.
- Production packaging: `main.spec` with app icon (`assets/da_goose.ico`), Windows version metadata (`assets/version_info.txt`), bundled `da_goose/data/*.json`; Inno Setup installer script with uninstaller and optional desktop/startup entries.
- Repository docs & automation: rewritten README, PRIVACY.md, SECURITY.md, CHANGELOG.md, CONTRIBUTING.md, issue templates, GitHub Actions CI and tagged release workflow with optional Authenticode signing and `SHA256SUMS.txt`; approved skins gallery and social preview plus objectively checked 2x UI screenshots (Settings tabs, About, consent dialog, right-click menu) captured by `tools/make_readme_visuals.py` on the real Windows Qt platform.
- Pytest suite covering config, secure storage, keyword matching/thresholds, Gemini request/response parsing, sound synthesis, anchoring, update version checks, and speech timing.

### Changed
- Project identity unified as Da Goose Companion; package renamed from the legacy beta layout.
- Trademark-safe label renames: "Goose Heist" (was a game-title reference), "Maximum Goose Overdrive" (was an anime reference), and "Neon Cyberpunk" skin (was a game-title reference). README now states exact counts: **22** idle animations and **11** skins.
- Doomscroll Guard scold reminders now repeat every 20 seconds without automatically leaving the chair; the Boss Chase rampage that closes the distraction window is **opt-in** and off by default (configurable delay, default 60 s).
- Tray notifications are **off by default** and can be enabled in Settings; notifications only fire for enabled events.
- Gemini models audited and updated to `gemini-3.8-flash` (default), `gemini-3.6-flash`, `gemini-3.5-flash-lite`, and `gemini-helium`; retired 1.5/2.0/2.5 IDs migrate automatically.
- Gemini requests now use system instructions plus prompt-injection guardrails, `maxOutputTokens=512`, filter thinking parts, handle `promptFeedback`/`finishReason`, and retry 429/5xx/network errors with backoff.
- Screen capture now uses the monitor under the cursor (or active window in active-window mode) on the GUI thread and passes bytes to the worker thread; manual peeks have a short cooldown and an audible/visible capture indicator.
- Settings persistence fixes: default config is deep-copied, scale slider rounding works, and `goose_scale` is applied consistently in window size, bubble layout, and paint scaling.
- Sounds are centrally configured at startup and after settings save; honk settings now include volume, caching, rate limiting, and safer playback.
- Assets use lowercase, URL-safe filenames; the stale `main_preview.png` and unapproved generated visuals were removed, and the README embeds the approved skins gallery, social preview, and checked 2x UI screenshots.
- Requirements split into runtime (`requirements.txt`: PyQt6 only) and dev (`requirements-dev.txt`), with packaging/lint/type/test configuration in `pyproject.toml`.

### Fixed
- Monitor setup race and shutdown cleanup: background threads are stopped cleanly from both close and exit paths.
- Fullscreen detection no longer deadlocks when the goose hides itself; the monitor keeps watching so the goose returns when fullscreen exits.
- Taskbar anchoring no longer assumes a primary bottom taskbar; saved positions are clamped per monitor.
- Bare `except:` and `print()` calls removed in favor of logging and defensive error handling.
- Window monitor uses word-boundary, browser-aware keyword matching instead of naive substring matches; allowlisted titles are ignored.
- Scale slider no longer fails to re-open at the saved size; DPAPI key changes do not leak plaintext into config files.
- Tray-absent environments no longer crash on startup or notifications.

### Security
- API key encrypted at rest with Windows DPAPI; never placed in URLs or logs.
- AI capture exclusions checked before grabbing; AI auto-peek gated by current consent.
- Prompt-injection guardrails in every Gemini request; response text sanitized/truncated defensively.
- Release pipeline supports optional Authenticode signing and publishes SHA-256 checksums; see CONTRIBUTING.md for code-signing and VirusTotal verification guidance.
