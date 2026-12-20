# 🪿 Da Goose Companion

> A mischievous, AI-powered desktop goose companion that sits on a rotating swivel chair atop your Windows taskbar. Procedurally drawn with PyQt6 vector paths and voiced by an in-memory synthesis engine — no sprite sheets, no bundled audio files.

**Version 1.0.0** · Windows 10/11 · Python 3.10+

---

## ✨ Features

### 🎭 22 Procedural Idle Animations
When left alone, Da Goose cycles through 22 hand-coded animations: spaghetti snap, phone doomscroll, boba milk tea, juggling, yawn & stretch, ramen, Rubik's cube, coin flip, acoustic guitar, bubblegum pop, polaroid flash, magnifying glass, pushups, fidget spinner, deal with it, hula hoop, watch check, binoculars, pizza slice, laser chase, magic top hat bunny, and a huge sneeze. Each one has its own in-character quip.

### 🎨 11 Skins
Classic White Goose, Smoking Gray Goose, Coder Goose, Chef / Cooker Goose, Detective Goose, Ninja Goose, Royal King Goose, Classic Rubber Duck, Neon Cyberpunk, Wizard Goose, and Coffee Addict — each with its own dialogue pool and greeting.

### ⚡ Five Chaos Modes
- **🔔 Goose Heist: Steal Something!** — the goose sprints off with a bell, key, mug, scissors, or cursor pointer. Click it to snatch the item back.
- **🔥 Maximum Goose Overdrive!** — click the goose rapidly to build a combo and trigger a golden aura, laser eyes, turbo chair spin, and drumroll honks.
- **🐣 Call Baby Goslings** — four fluffy goslings march behind Mama Goose.
- **💣 Drop Honk Mine** — a ticking cartoon bomb that goes **BOOM!** with confetti.
- **🎧 Goose DJ Beat** — headphones, turntable deck, and a funky beat.

### 🛡️ Doomscroll Guard
The guard watches the active window title and process name locally (no screenshots) to spot distraction sites such as YouTube, TikTok, Reddit, X/Twitter, Twitch, and more.
- Per-keyword time thresholds (e.g. `youtube=5, tiktok=3`) plus a global default.
- Allowlist words so study, docs, or lecture windows are never scolded.
- Browser-aware, word-boundary keyword matching (it checks the foreground process for browsers; non-browser apps only match their own process name).
- Snooze for 15 or 60 minutes from the right-click/tray menu or Settings; the goose shows a small "Guard snoozed" / "GUARD ACTIVE" pill.
- Escalating `WHAACK WACK!` reminders every 20 seconds.
- Optional **Boss Chase rampage** (off by default, opt-in in Settings): after a configurable delay the goose hops off the chair, runs across the taskbar, and closes the distraction window unless you tackle it.
- Pauses automatically while a fullscreen app is active (configurable).

### 🤖 Optional AI Screen Peeker (Google Gemini)
- Ask Da Goose for a playful remark about your screen from the right-click/tray menu, or enable Auto Peek on an interval.
- **Full-screen mode** captures the monitor under your cursor; **Active window mode** crops to the foreground window. Both are downscaled JPEGs captured in memory on the GUI thread and never written to disk.
- Exclude sensitive apps/titles (e.g. `1Password, KeePass, banking`) from capture in Settings.
- Test Key button validates your API key and model with a tiny request.
- Model list verified against Google's Gemini API docs in December 2026: `gemini-3.8-flash` (default), `gemini-3.6-flash`, `gemini-3.5-flash-lite`, and `gemini-helium`; retired beta model IDs are migrated automatically, and you can type a custom model ID.
- Prompt-injection guardrails are appended to every request; responses are parsed defensively (thinking parts filtered, `maxOutputTokens` capped, retries with backoff on transient errors).
- Requires explicit first-run privacy consent (versioned). Declining keeps the goose, skins, chaos modes, sounds, and Doomscroll Guard working offline; AI features stay disabled until you accept consent in Settings.

### 🔊 Procedural Sound Engine
Every honk and sound effect is synthesized in memory with `wave` + `struct` and played through Windows `winsound` (`SND_MEMORY`) — no audio files are shipped.
- Goose-like nasal, reedy honks with pitch glides, reed flutter, and subtle deterministic variation between plays.
- 11 named WHAACK styles (loud, deep, high squeak, angry double, staccato, warbling, scandalized, furious, trumpet honk, clown squeak, bass boom) plus gosling peep, bell ding, explosion, chomp, lighter, snap, pop, DJ beat, keyboard clack, sip, laser, megaphone, and capture blip.
- Master volume slider, click/pop fades, DC removal, peak-safe loudness normalization, cached WAV bytes pre-generated off the GUI thread, per-sound rate limiting and anti-overlap, and silent failure when disabled or on non-Windows platforms.

### 🖥️ Windows Integration
- System tray icon (`^` hidden icons area): left-click toggles the goose, right-click opens the same menu as the goose itself.
- Multi-monitor and taskbar-edge aware anchoring (bottom, top, left, right, auto-hide, saved drag position clamped to the current monitor).
- Pauses animations, chatter, AI timers, and monitoring while windows are locked or the PC is suspended; re-anchors on resume/RDP reconnect.
- First-run privacy consent dialog, About dialog with version/links, Check for Updates (GitHub Releases), Open Log Folder, and a single-instance lock.
- Start with Windows toggle (HKCU Run key; no administrator rights required).
- API key encrypted at rest with Windows DPAPI and sent only in the `x-goog-api-key` header.
- Rotating log file at `%APPDATA%\DaGooseCompanion\logs\da_goose.log` plus crash hooks; atomic config writes and corrupt-config backup.

---

## 📸 Screenshots

| Main companion | Doomscroll Guard |
| :--- | :--- |
| ![Da Goose on the taskbar](assets/main_preview.png) | ![Doomscroll Guard](assets/doomscroll_guard.png) |

| AI Screen Peeker | Settings |
| :--- | :--- |
| ![AI Screen Peeker](assets/screen_peeker.png) | ![Settings dialog](assets/settings_preview.png) |

---

## 📥 Installation

### Download the release (recommended)
Grab the latest installer or portable executable from the [Releases page](https://github.com/Belal-ElKhayat/Da-Goose-Companion/releases/latest):

- **Installer:** `DaGooseCompanion-Setup-1.0.0.exe` — installs per-user, creates Start Menu/optional desktop shortcuts, optional Start with Windows entry, and registers an uninstaller in Windows Settings → Apps.
- **Portable:** `DaGooseCompanion-v1.0.0-portable.exe` — a single windowed executable with no installation.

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
On first launch, Da Goose explains its local-only design and the optional Gemini screen-capture data flow. Choose:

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
| **Click rampaging goose** | Tackles the goose to stop it closing your window (when Boss Chase is enabled). |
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

Legacy beta configs are migrated on load: `duck_scale` → `goose_scale`, plaintext `gemini_api_key` → DPAPI `gemini_api_key_enc`, retired Gemini model IDs → supported models, and numeric values are clamped.

To reset the app, exit Da Goose and delete `%APPDATA%\DaGooseCompanion`.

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
assets/              Screenshots, icon, PyInstaller version info
installer/           Inno Setup script
tests/               Pytest suite for pure logic, config, parsing, sound synthesis, anchoring
.github/workflows/   CI (lint/type/test/PyInstaller smoke) and tagged release pipeline
main.py              Source-checkout launcher
```

The test suite runs headless with `QT_QPA_PLATFORM=offscreen` and covers config defaults/migrations/atomic saves, DPAPI round-trips, keyword matching/allowlists/thresholds, Gemini request building/response parsing/error classification, WAV synthesis validity and volume scaling, anchor math for all taskbar edges, update version comparison, and speech timing helpers. See [CONTRIBUTING.md](CONTRIBUTING.md) for the full dev workflow.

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

## 📄 Privacy, security & license

- [PRIVACY.md](PRIVACY.md) — what is stored locally, what is sent to Gemini/GitHub, and Google's data-use terms.
- [SECURITY.md](SECURITY.md) — how to report vulnerabilities privately and how API keys are protected.
- [CHANGELOG.md](CHANGELOG.md) — release history.
- [CONTRIBUTING.md](CONTRIBUTING.md) — development, testing, packaging, signing, and release process.
- License: no `LICENSE` file is currently present in this repository — check with the repository owner before redistributing or reusing the code.
