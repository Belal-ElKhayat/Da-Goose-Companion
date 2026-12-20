# Privacy Guide — Da Goose Companion

_Last updated: 2026-12-20 · Applies to Da Goose Companion v1.1.0_

Da Goose Companion is a local-first Windows desktop companion. It has **no analytics, no telemetry, no crash reporting service, and no advertising**. This page explains exactly what stays on your PC and what can leave it when you choose to use online features.

## 1. Data stored on your PC

| Data | Where | Notes |
| :--- | :--- | :--- |
| Preferences | `%APPDATA%\DaGooseCompanion\config.json` | Written atomically; a corrupt file is backed up to `config.json.bak` and replaced with defaults. |
| Gemini API key | `gemini_api_key_enc` in `config.json` | Encrypted with Windows DPAPI for the current Windows user and stored as a `dpapi:` token. It is never written in plaintext by v1.1.0. (If DPAPI is unavailable, e.g. a non-Windows development environment, a clearly marked `plain:` fallback is used; the shipped app is Windows-only.) |
| Logs | `%APPDATA%\DaGooseCompanion\logs\da_goose.log` (+ up to 3 rotated backups) | Rotating log, ~1 MB each. Logs never intentionally include API keys or screenshot contents. |
| Doomscroll Guard activity | In memory only | Window titles and process names are inspected locally each poll to match keywords; they are not stored to disk or uploaded. |
| Screenshots for AI peeks | In memory only | Captured as a downscaled JPEG on the GUI thread, passed to a background worker, and never written to disk by the app. |

You can remove all app data by exiting Da Goose and deleting `%APPDATA%\DaGooseCompanion`.

## 2. Network connections

Da Goose makes network requests in only two situations:

### A. AI Screen Peeker (optional, requires your consent and API key)
When you click **Ask Da Goose (AI Peek)** or enable **Auto Peek**, the app sends a request to Google's Gemini API:

- Endpoint: `https://generativelanguage.googleapis.com/v1beta/models/<your-model>:generateContent`
- Authentication: your API key in the `x-goog-api-key` HTTP header (not in the URL)
- Content sent:
  - a short system instruction describing the chosen personality plus prompt-injection security rules;
  - a downscaled JPEG screenshot (maximum width 850 px, JPEG quality 70):
    - **Full-screen mode** (default): the monitor under your cursor at that moment;
    - **Active window mode**: only the foreground window rectangle.
  - a short text prompt asking for a one- or two-sentence quip.
- Capture exclusions: apps/titles listed under **Never capture** in Settings are skipped before any screenshot is taken.
- Consent: AI features stay disabled until you accept the versioned consent dialog. Declining keeps the goose and all local features working. You can withdraw consent at any time in **Preferences → AI Screen Peeker**.

The app does not store screenshots or AI replies on disk beyond the transient speech bubble; the Windows tray notification (if enabled) shows a truncated reply.

**Google's handling of Gemini API data:** Google's Gemini API Additional Terms (https://ai.google.dev/gemini-api/terms) govern data sent to the API:

- **Unpaid / free-tier quota:** inputs and outputs may be used to improve Google products and services, and **human reviewers may read, annotate, or process** inputs and outputs.
- **Paid quota:** prompts and responses are not used to improve Google products, but are logged briefly for abuse prevention and security.
- Google's overall privacy practices: https://policies.google.com/privacy

This summary is provided for transparency and is not legal advice; review Google's current terms before sending sensitive screen content, and use capture exclusions or stay on the local-only features if that is a concern.

### B. Update check (only when you click Check for Updates)
The app requests `https://api.github.com/repos/Belal-ElKhayat/Da-Goose-Companion/releases/latest` with a `User-Agent` header (`DaGooseCompanion/<version>`). It sends no personal data. GitHub's privacy statement applies: https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement

No other network requests are made by the app.

## 3. What is never collected by the app
- No usage statistics, identifiers, or telemetry.
- No screen contents, keystrokes, clipboard contents, or window history are recorded.
- No API key is included in logs or issue templates; please redact keys before posting logs publicly.

## 4. Children and sensitive data
The app is a general desktop toy and is not directed at children. Do not send screenshots containing sensitive personal, financial, health, or confidential information to any third-party AI service. Use **Active window mode** and the **Never capture** list to reduce exposure.

## 5. Changes
When the consent text or data handling changes materially, the in-app consent version is bumped and you will be asked to review it again. This file is versioned in the public repository; see commit history for changes.
