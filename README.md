# Da Goose Companion

> A mischievous desktop goose companion that lives on your Windows taskbar: it roams, steals your shiny things, watches for doomscrolling, and can optionally ask a Google Gemini peek at your screen — with your consent.

**Version 1.1.0** · Windows 10/11 · Python 3.10+

![Da Goose Companion](assets/Untitled.png)
![Version](assets/badge-version.svg)

Da Goose Companion is a local-first Windows desktop app. The goose is drawn procedurally (PyQt6 vector paths, no sprite sheets) and sits on a swivel chair on your taskbar. It has 22 idle animations, 11 skins, five chaos modes, a Doomscroll Guard that inspects window titles/processes locally, a bundled sound pack with a user override folder, and an optional AI Screen Peeker that sends a downscaled JPEG of your screen to Google Gemini only when you trigger a peek or enable Auto Peek.

## ✨ Features

### 🎨 11 Skins, 22 Idle Animations

When left alone, the goose cycles through 22 hand-coded idle animations: `spaghetti`, `phone_scroll`, `boba`, `juggle`, `yawn_stretch`, `ramen`, `rubiks_cube`, `coin_flip`, `guitar`, `bubblegum`, `polaroid`, `magnifying_glass`, `pushups`, `fidget_spinner`, `deal_with_it`, `hula_hoop`, `watch_check`, `binoculars`, `pizza`, `laser_chase`, `magic_rabbit`, and `sneeze`.

There are 11 skins: classic, smoking, coder, cooker, detective, ninja, king, duck, cyberpunk, wizard, and coffee. See the [skins gallery](assets/skins-gallery.png).

### ⚡ Five Chaos Modes

- **🔔 Goose Heist: Steal Something!** — the goose sprints off with a bell, key, mug, scissors, or cursor pointer; click it to snatch the item back.
- **🔥 Maximum Goose Overdrive!** — click the goose rapidly (8× within ~2 s) to build a combo and trigger a rage aura, laser eyes, and turbo chair spin.
- **🐣 Call Baby Goslings** — four fluffy goslings march behind Mama Goose.
- **💣 Drop Honk Mine** — a ticking comical honk landmine; detonating it goes **BOOM!** with a massive bass explosion.
- **🎧 Goose DJ Beat** — goose wears glowing DJ headphones and stands on a turntable mixing deck.

### 🛡️ Doomscroll Guard

The guard watches the active window title and process name locally (no screenshots) to spot distraction sites such as YouTube, TikTok, Reddit, X/Twitter, Twitch, and more.

- Per-keyword time thresholds (e.g. `youtube=5, tiktok=3`) plus a global default.
- Allowlist words so study, docs, or lecture windows are never scolded.
- Browser-aware, word-boundary keyword matching (it checks the foreground process for browsers; non-browser apps only match their own process name).
- Snooze for 15 or 60 minutes from the right-click/tray menu or Settings; the goose shows a small "Guard snoozed" / "GUARD ACTIVE" pill.
- While the doomscroll timer runs, the goose shows escalating `WHAACK WACK!` reminders every 20 seconds.
- Optional **Boss Chase rampage** (off by default, opt-in in Settings): after a configurable delay the goose hops off the chair, runs across the taskbar, and closes the distraction window unless you tackle it.
- A heuristic meeting-app detector exists; while a meeting/video app is in the foreground, the guard pauses so the goose doesn't pester someone in a call.
- Pauses automatically while a fullscreen app is active (configurable).

### 🤖 Optional AI Screen Peeker (Google Gemini)

- Ask Da Goose for a playful remark about your screen from the right-click/tray menu, or enable Auto Peek on an interval.
- **Full-screen mode** captures the monitor under your cursor; **Active window mode** crops to the foreground window. Both are downscaled JPEGs captured in memory on the GUI thread and never written to disk.
- Exclude sensitive apps/titles (e.g. `1Password, KeePass, banking`) from capture in Settings.
- Test Key button validates your API key and model with a tiny request.
- Model list verified against Google's Gemini API docs in December 2026: `gemini-3.8-flash` (default), `gemini-3.6-flash`, `gemini-3.5-flash-lite`, and `gemini-helium`; retired beta model IDs are migrated automatically, and you can type a custom model ID.
- Prompt-injection guardrails are appended to every request; responses are parsed defensively (thinking parts filtered, `maxOutputTokens` capped, retries with backoff on transient errors).
- Requires explicit first-run privacy consent (versioned). Declining keeps the goose, skins, chaos modes, sounds, and Doomscroll Guard working offline; AI features stay disabled until you accept consent in Settings.

### 🔊 Sounds: bundled pack + synthesized fallbacks

The default sound pack ships 19 mono 44.1 kHz 16-bit WAV clips (`assets/sounds/default/`) derived from three owner-supplied recordings: honks (6), a happy greet, short chatter, angry honks (4), gosling peeps (3), a tackle thud, and a capture blip. Missing or unreadable groups fall back to synthesized sounds in `da_goose/sound_effects.py`; events without recordings (explosion, bell, wing flap, footsteps, chomp, UI ticks) are synthesized. A master volume slider and per-sound rate limiting/anti-overlap apply. See [assets/sounds/README.md](assets/sounds/README.md) for the regeneration recipe.

### 🖥️ Windows Integration

- System tray icon (`^` hidden icons area): left-click toggles the goose, right-click opens the same menu as the goose itself.
- Multi-monitor and taskbar-edge aware anchoring (bottom, top, left, right, auto-hide, saved drag position clamped to the current monitor).
- Pauses animations, chatter, AI timers, and monitoring while windows are locked or the PC is suspended; re-anchors on resume/RDP reconnect.
- First-run privacy consent dialog, About dialog with version/links, Check for Updates (GitHub Releases), Open Log Folder, and a single-instance lock.
- Start with Windows toggle (HKCU Run key; no administrator rights required).
- API key encrypted at rest with Windows DPAPI and sent only in the `x-goog-api-key` header.
- Rotating log file at `%APPDATA%\DaGooseCompanion\logs\da_goose.log` plus crash hooks; atomic config writes and corrupt-config backup.

## 📸 Visuals

| Skins gallery | Social preview (1280x640) |
| :--- | :--- |
| ![Skins gallery](assets/skins-gallery.png) | ![Social preview](assets/social-preview.png) |

| Idle (speech bubble typing) | Roaming | Goose Heist (steal + return) |
| :--- | :--- | :--- |
| ![Idle animation GIF](assets/goose-idle.gif) | ![Roaming GIF](assets/goose-roam.gif) | ![Goose Heist GIF](assets/goose-heist.gif) |

Feature cards:

| AI Screen Peeker | Doomscroll Guard | Roaming & Goose Heist |
| :--- | :--- | :--- |
| ![AI Screen Peeker](assets/feature-cards/ai-screen-peeker.png) | ![Doomscroll Guard](assets/feature-cards/doomscroll-guard.png) | ![Roaming & Goose Heist](assets/feature-cards/roaming-goose-heist.png) |

| Skins & Animations | Sounds | Chaos Modes |
| :--- | :--- | :--- |
| ![Skins and Animations](assets/feature-cards/skins-and-animations.png) | ![Goose Sounds](assets/feature-cards/goose-sounds.png) | ![Chaos Modes](assets/feature-cards/chaos-modes.png) |

| Naps | Version badge |
| :--- | :--- |
| ![Quiet Nap](assets/feature-cards/quiet-nap.png) | ![Version badge](assets/badge-version.svg) |

## 🖼️ Screenshots

| Goose on the taskbar | Context menu |
| :--- | :--- |
| ![Da Goose on the taskbar](assets/screenshots/goose-on-taskbar.png) | ![Context menu](assets/screenshots/context-menu.png) |

| Settings: AI Screen Peeker | Settings: Doomscroll Guard |
| :--- | :--- |
| ![Settings: AI Screen Peeker](assets/screenshots/settings-ai.png) | ![Settings: Doomscroll Guard](assets/screenshots/settings-guard.png) |

| Settings: Appearance | About dialog |
| :--- | :--- |
| ![Settings: Appearance](assets/screenshots/settings-appearance.png) | ![About dialog](assets/screenshots/about-dialog.png) |

| First-run consent | Doomscroll Guard (legacy) |
| :--- | :--- |
| ![First-run consent dialog](assets/screenshots/consent-dialog.png) | ![Doomscroll Guard](assets/doomscroll_guard.png) |

| AI Screen Peeker (legacy) | Settings (legacy) |
| :--- | :--- |
| ![AI Screen Peeker](assets/screen_peeker.png) | ![Settings dialog](assets/settings_preview.png) |

## 📥 Installation

### Download the release (recommended)
Grab the latest installer or portable executable from the [Releases page](https://github.com/Belal-ElKhayat/Da-Goose-Companion/releases/latest):

- **Installer:** `DaGooseCompanion-Setup-1.1.0.exe` — installs per-user, creates Start Menu/optional desktop shortcuts, optional Start with Windows entry, and registers an uninstaller in Windows Settings → Apps.
- **Portable:** `DaGooseCompanion-v1.1.0-portable.exe` — a single windowed executable with no installation.

Release assets include `SHA256SUMS.txt` so you can verify your download with `Get-FileHash -Algorithm SHA256 <file>`.

> **SmartScreen note:** Builds are unsigned unless signed with a code-signing certificate. If Windows SmartScreen warns about an unknown publisher, verify the SHA-256 checksum from the release page before choosing "More info → Run anyway". See [CONTRIBUTING.md](CONTRIBUTING.md#release-signing--verification) for the signing setup.

### Requirements
- Windows 10 or Windows 11 (64-bit)
- A desktop session; the app lives in the notification area/taskbar
- Optional for AI features: a Google Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey)
- Only if running from source: Python 3.10+ (CI tests 3.12 and 3.13) and PyQt6

---

## 🚀 Quickstart from source

```powershell
git clone https://github.com/Belal-ElKhayat/Da-Goose-Companion.git
cd Da-Goose-Companion

py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# Run the app
python main.py
# or
python -m da_goose
```

You can also install it as a local package with `pip install -e .` and launch the `da-goose` GUI script.

### First run

On first launch, Da Goose shows the versioned privacy & AI consent dialog and explains its local-only design and the optional Gemini screen-capture data flow. Choose:

- **I understand — enable AI features** to allow AI peeks once you add an API key.
- **Continue without AI** to keep everything except AI peeking fully functional.

You can change this later in **Preferences → AI Screen Peeker → Review privacy & AI consent**.

---

## 🔑 AI setup & privacy

1. Open **Preferences → AI Screen Peeker** (right-click the goose or tray icon → Preferences).
2. Paste a Gemini API key, pick a model, optionally choose a personality, capture mode, Auto Peek interval, and an exclusion list.
3. Click **Test Key** to verify the key/model combination.
4. Click **Ask Da Goose (AI Peek)** in the menu whenever you want a quip.

**What leaves your PC:** only when you trigger a peek or enable Auto Peek, a downscaled JPEG of your screen (or the active window) is sent to Google's Gemini API using your API key. The key itself is stored DPAPI-encrypted in `%APPDATA%\DaGooseCompanion\config.json` and sent only in the `x-goog-api-key` header. Auto Peek requires consent and can be set to off. The "Check for Updates" action contacts GitHub's Releases API; nothing else phones home, and there is no analytics or telemetry.

**Google Gemini data handling:** under the Gemini API Additional Terms, **unpaid/free-tier** quota may be used to improve Google products and services, and human reviewers may read, annotate, or process inputs and outputs. **Paid** quota is not used to improve Google products, but prompts and responses are logged briefly for abuse prevention. See [Google's Gemini API Additional Terms](https://ai.google.dev/gemini-api/terms) and [PRIVACY.md](PRIVACY.md). Avoid capturing sensitive information, or add apps/titles to the exclusion list in Settings.

The Doomscroll Guard only reads the active window title and process name locally to match keywords. Those titles are never stored or uploaded.

---

## 🖱️ Controls & menus

| Action | Description |
| :--- | :--- |
| **Left click + drag** | Slide the goose along the taskbar; its chair swivels with parallax. |
| **Double click** | 360° chair spin + feed a breadcrumb. |
| **Single click** | Poke/pet reaction and chair swivel. |
| **Rapid clicking (8×)** | Triggers **Maximum Goose Overdrive** rage mode. |
| **Right click goose** | Shared menu: AI Peek, Spin, Feed, Chaos Modes, Skins, Nap/Wake, Doomscroll Guard, Preferences, About, Check for Updates, Open Log Folder, Exit. |
| **Tray icon left click** | Show or hide the goose. |
| **Tray icon right click** | Same menu plus Toggle/Show Da Goose at the top. |
| **Click rampaging goose** | Tackles the goose to stop it (Boss Chase rampage). |
| **Click goose holding an item** | Takes back the stolen bell, key, mug, scissors, or pointer. |
| **Close/EXIT** | Right-click → Exit Da Goose stops the monitor and background workers cleanly. |

### Preferences highlights
- **AI Screen Peeker:** API key (with show/hide and Test Key), editable model combo, personality, Auto Peek interval, capture mode, "Never capture" exclusions, consent review, privacy/data-use links.
- **Doomscroll Guard:** enable toggle, default threshold, opt-in Boss Chase + rampage delay, snooze status/clear, keywords, per-keyword thresholds, allowlist, pause-in-fullscreen.
- **Appearance:** skin, chair, size slider, sound enable/volume/Test Honk, Always on Top, Start with Windows, tray notifications (off by default), Open Log Folder.

---

## ⚙️ Configuration & data locations

| Item | Location |
| :--- | :--- |
| Settings (JSON, written atomically) | `%APPDATA%\DaGooseCompanion\config.json` |
| Corrupt-config backup | `%APPDATA%\DaGooseCompanion\config.json.bak` |
| Rotating logs (1 MB × 3 backups) | `%APPDATA%\DaGooseCompanion\logs\da_goose.log` |
| Encrypted API key | `gemini_api_key_enc` inside `config.json` (Windows DPAPI, current user) |
| Start with Windows entry | `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` value `DaGooseCompanion` |
| Daily stats (sessions today, total honks, playtime, achievements) | `%APPDATA%\DaGooseCompanion\stats.json` |
| User sound override pack | `%APPDATA%\DaGooseCompanion\sounds\` |

### Default configuration

Defaults come from `DEFAULT_CONFIG` in `da_goose/config_manager.py`:

| Setting | Default | Meaning |
| :--- | :--- | :--- |
| `goose_skin` | `classic` | Selected skin key. |
| `goose_scale` | `1.0` | Window/paint scale. |
| `always_on_top` | `true` | Keep the goose on top. |
| `chair_enabled` | `true` | Show the swivel chair. |
| `bubble_theme` | `dark` | `dark`, `light`, or `high_contrast`. |
| `seasonal_enabled` | `true` | Subtle festive hats in December / on the app's birthday. |
| `sound_enabled` | `true` | Master sound on/off. |
| `sound_volume` | `0.7` | Master volume (0–1). |
| `sound_pack` | `"default"` | `"default"` (bundled) or `"user"` (override pack). |
| `gemini_model` | `gemini-3.8-flash` | Curated model or custom ID. |
| `ai_personality` | `witty` | AI response personality. |
| `ai_auto_peek_interval` | `0` | Auto Peek interval in seconds (0 = off). |
| `ai_capture_mode` | `full_screen` | `full_screen` or `active_window`. |
| `ai_manual_cooldown_seconds` | `10` | Cooldown between manual peeks. |
| `doomscroll_enabled` | `true` | Guard on/off. |
| `doomscroll_threshold_minutes` | `10` | Default keyword time threshold. |
| `doomscroll_keywords` | *(list of 12 sites)* | Sites checked by keyword. |
| `doomscroll_keyword_thresholds` | `*(empty)*` | Per-site thresholds, e.g. `{"youtube": 5}`. |
| `doomscroll_allowlist` | `*(empty)*` | Window titles/processes never scolded. |
| `doomscroll_boss_chase_enabled` | `false` | Opt-in Boss Chase. |
| `doomscroll_rampage_delay_seconds` | `60` | Delay before Boss Chase leaves the chair. |
| `allow_window_close` | `false` | Opt-in: rampage may close the distraction window. |
| `pause_in_fullscreen` | `true` | Pause the guard/goose in fullscreen apps. |
| `roaming_mode` | `near` | `off`, `near`, or `whole`. |
| `roaming_activity` | `65` | 0–100 stroll frequency and waddle speed. |

Legacy beta configs are migrated on load: `duck_scale` → `goose_scale`, plaintext `gemini_api_key` → DPAPI `gemini_api_key_enc`, retired Gemini model IDs → supported models, and numeric values are clamped.

To reset the app, exit Da Goose and delete `%APPDATA%\DaGooseCompanion`.

---

## 🔊 Sound packs

- **Default (bundled):** `assets/sounds/default/` holds 19 WAV clips in the groups `honk`, `honk_happy`, `honk_short`, `honk_angry`, `gosling_peep`, `thud_tackle`, and `capture_blip`. They are derived from three owner-supplied recordings; see [assets/sounds/README.md](assets/sounds/README.md) and [assets/sounds/LICENSES.md](assets/sounds/LICENSES.md).
- **User override:** put `.wav` files in `%APPDATA%\DaGooseCompanion\sounds\`. A file overrides a whole group when its stem (trailing `_NN` variant number stripped) matches a group name; unsupplied groups fall back to the bundled pack, and missing or unreadable groups fall back to the synthesized sounds in `da_goose/sound_effects.py`.

---

## 🛠️ Building from source

```powershell
# Dev tools: PyInstaller, pytest, ruff, mypy
python -m pip install -r requirements-dev.txt

# Lint, type check, test
python -m ruff check .
python -m mypy da_goose
python -m pytest

# Build dist\DaGooseCompanion.exe (uses main.spec, icon and version metadata)
python -m PyInstaller --noconfirm main.spec

# Optional Windows installer (requires Inno Setup 6)
iscc installer\DaGooseCompanion.iss
```

The PyInstaller spec bundles `da_goose/data/scold_quips.json`, the app icon (`assets/da_goose.ico`), and Windows version metadata (`assets/version_info.txt`). Keep the version in `da_goose/__init__.py`, `assets/version_info.txt`, and `installer/DaGooseCompanion.iss` in sync.

---

## 🧪 Testing & project layout

```text
da_goose/            Application package (UI, painter, AI worker, monitor, sound, config, win utils)
da_goose/data/       Scold quips JSON loaded at runtime
assets/              Screenshots, icons, version info, README visuals
installer/           Inno Setup script
tests/               Pytest suite for pure logic, config, parsing, sound synthesis, anchoring
tools/              Visual generator and sound/release QA scripts
.github/workflows/   CI (lint/type/test/PyInstaller smoke) and tagged release pipeline
main.py              Source-checkout launcher
```

The test suite runs headless with `QT_QPA_PLATFORM=offscreen` and covers config defaults/migrations/atomic saves, DPAPI round-trips, keyword matching/allowlists/thresholds, Gemini request building/response parsing/error classification, WAV synthesis validity and volume scaling, anchor math for all taskbar edges, update version comparison, docs link checking, and speech timing helpers. See [CONTRIBUTING.md](CONTRIBUTING.md) for the full dev workflow.

---

## 🩺 Troubleshooting

| Symptom | Fix |
| :--- | :--- |
| "Da Goose is already running" | Only one instance is allowed; look for the goose on the taskbar or in the tray `^` overflow. |
| No tray icon | Some shells disable the tray; right-click the goose itself for the full menu. |
| AI peeks say consent is required | Open Preferences → AI Screen Peeker → Review privacy & AI consent and accept. |
| AI key test fails | Check that the key is valid for the selected model in Google AI Studio; try `gemini-3.8-flash` or `gemini-3.5-flash-lite`. Retired IDs are migrated automatically. |
| No sound | Check Preferences → Appearance → Enable Sound Effects and the volume slider; sound requires Windows `winsound`. |
| Goose in the wrong place after changing monitors/taskbar | It re-anchors on display/work-area changes and after you drag and drop it; reset via right-click → Doomscroll Guard/Preferences or move it once. |
| Guard didn't fire during a game/movie | Fullscreen apps pause the guard by default; turn off "Pause while a fullscreen app is active" in Preferences if desired. |
| Something crashed | Check `%APPDATA%\DaGooseCompanion\logs\da_goose.log` or use right-click → Open Log Folder. |
| SmartScreen warning | Expected for unsigned builds; verify `SHA256SUMS.txt` from the release and see CONTRIBUTING.md. |

---

## 🚧 Work in progress (partly implemented)

Some modules exist but are not wired into the UI yet:

- **Focus/Pomodoro** (`da_goose.focus`): a pure model with 25 min work, 5 min short break, and 15 min long breaks every 4 work intervals, with a per-second tick callback. No UI integration yet.
- **Achievements** (`da_goose.achievements`): defines First Honk, Chatty Goose, Wanderer, Road Rager, and Sleepy Goose. Today the First Honk (first honk) and Sleepy Goose (nap) milestones are awarded; the Chatty Goose (10 total honks), Wanderer, and Road Rager checks are defined but not yet triggered.
- **Daily stats** (`da_goose.daily_stats`, `da_goose.daily_stats_report`): a local `stats.json` (sessions today, total honks, total playtime, achievements) and a report dialog. Not surfaced in the UI yet.
- **Onboarding** (`da_goose.onboarding`): intro/consent dialogs exist, but the app currently shows the versioned first-run consent dialog instead.

---

## 📄 Privacy, security & license

- [PRIVACY.md](PRIVACY.md) — what is stored locally, what is sent to Gemini/GitHub, and Google's data-use terms.
- [SECURITY.md](SECURITY.md) — how to report vulnerabilities privately and how API keys are protected.
- [CHANGELOG.md](CHANGELOG.md) — release history.
- [CONTRIBUTING.md](CONTRIBUTING.md) — development, testing, packaging, signing, and release process.
- License: this project is MIT-licensed; see [LICENSE](LICENSE).
- Sound credits: see [assets/sounds/LICENSES.md](assets/sounds/LICENSES.md) (source attribution rows for two of the three recordings are still placeholders).
