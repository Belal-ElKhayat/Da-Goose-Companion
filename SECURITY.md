# Security Policy — Da Goose Companion

## Supported versions

| Version | Supported |
| :--- | :--- |
| 1.1.x | ✅ Current stable line |
| 1.0.x | ❌ No longer supported; upgrade to 1.1.x |
| < 1.0 (beta) | ❌ No longer supported; upgrade to 1.1.x |

## Reporting a vulnerability

Please **do not open a public GitHub issue** for security problems or leaked credentials.

1. Use GitHub's private vulnerability reporting:
   https://github.com/Belal-ElKhayat/Da-Goose-Companion/security/advisories/new
2. Describe the issue, steps to reproduce, affected version, and impact.
3. If you found a leaked API key in a log or screenshot, **revoke/rotate the key first** in Google AI Studio, then report how it was exposed (do not paste the live key).

This is a small volunteer project; reports are handled on a best-effort basis. Please allow time for a fix before public disclosure.

## Scope notes

- The Gemini API key is stored in `%APPDATA%\DaGooseCompanion\config.json` as a Windows DPAPI-protected token (`dpapi:` prefix, encrypted for the current Windows user). It is sent only in the `x-goog-api-key` request header to Google's Gemini API. Reading the token is possible for code running as your Windows user or as an administrator — that is the boundary DPAPI provides.
- Config and log files are stored under your user profile (`%APPDATA%\DaGooseCompanion`). Protect your Windows account accordingly.
- The app makes network requests only to the Gemini API (when you request a peek or enable Auto Peek) and to the GitHub Releases API (when you click Check for Updates). See [PRIVACY.md](PRIVACY.md).
- Release binaries are built by GitHub Actions from this repository. Code signing is optional and depends on maintainers configuring signing secrets; always verify the published `SHA256SUMS.txt` and only download releases from the official repository.
- Third-party dependencies: only PyQt6 at runtime. Report PyQt6/Qt vulnerabilities upstream as appropriate, and let us know if Da Goose's usage makes them exploitable here.

## Hardening tips for users

- Keep your Windows account and browser secure; anyone with access to your unlocked user session can use your configured API key through the app.
- Use a Gemini API key restricted to the Gemini API and monitor quota in Google AI Studio.
- Add sensitive applications (password managers, banking, private chat) to **Preferences → AI Screen Peeker → Never capture**.
- Prefer **Active window mode** for screen captures if you do not need full-screen context.
- Keep logs/issue reports free of personal information and API keys.
