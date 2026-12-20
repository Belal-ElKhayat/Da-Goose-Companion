# Sound Licenses & Attribution

This file is the canonical license/attribution manifest for the bundled sound
pack in `assets/sounds/default/`.  The release gate (`python tools/check_release_ready.py`)
fails while any row below still contains `TO BE FILLED BY OWNER`.

> **Release status: NOT ready to release.**  Source recordings 2 and 3 still
> need their owner-confirmed source URL, author and license.  Do not ship a
> build until every `TO BE FILLED BY OWNER` row is replaced with verified facts
> and `tools/check_release_ready.py` exits 0.

## Source recordings

| # | File (in `assets/sounds/source/`) | Role | Origin / attribution | License | Notes |
|---|-----------------------------------|------|----------------------|---------|-------|
| 1 | `Goose-Honk.mp3` (decoded cache `Goose-Honk-master.wav`) | normal | "goose honk" by **jahjahjahjah** (owner: confirm exact spelling from the address-bar URL), uploaded 2025-05-10, <https://freesound.org/people/jahjahjahjah/sounds/805297/> | CC0 1.0 Universal (Public Domain Dedication) | Decoded to a committed 44.1 kHz mono 16-bit WAV cache with dev-only ffmpeg; runtime never needs ffmpeg. |
| 2 | `581153__chunaawchika09__baby-goose.aiff` | gosling | **TO BE FILLED BY OWNER: source URL / author / license** | **TO BE FILLED BY OWNER: source URL / author / license** | File is actually RIFF/WAVE 44.1 kHz mono 16-bit PCM despite the `.aiff` suffix; used unmodified as a source. Owner must confirm the gosling role and fill attribution. |
| 3 | `204337__wjoojoo__cibolo_geese09.wav` | angry | **TO BE FILLED BY OWNER: source URL / author / license** | **TO BE FILLED BY OWNER: source URL / author / license** | 44.1 kHz stereo 16-bit WAV, 12.675 s field recording (RIFF tags mention `artist: Brian Sorahan`, `date: 2013`; filename code `wjoojoo` differs — flag for owner). Assigned the angry role by elimination and by measured honk profile; **owner must confirm this is the angry recording**. |

The original owner-supplied recordings remain untouched and untracked at
`assets/sounds/` top level; copies used for packaged builds live in
`assets/sounds/source/` (plus the decoded `Goose-Honk-master.wav` cache).

### Source measurements (decoded mono mix, 44.1 kHz)

| Source | Duration | Peak | RMS | DC | Noise floor (p5, 20 ms frames) | Active regions > -34 dBFS |
|--------|----------|------|-----|----|--------------------------------|---------------------------|
| 1 `Goose-Honk.mp3` | 0.673 s | -21.6 dBFS | -40.0 dBFS | 0.000007 | -120.0 dBFS (gate) | 1 single honk (~0.18-0.28 s) |
| 2 `581153__chunaawchika09__baby-goose.aiff` | 2.604 s | -0.4 dBFS | -17.6 dBFS | -0.000000 | -78.8 dBFS | multiple peeps (0.04-0.18, 0.34-0.52, 0.68-0.86, 0.98-1.18, 1.32-1.50, 1.64-2.22 s); no clipped samples; peeps centered ~2.2-2.8 kHz |
| 3 `204337__wjoojoo__cibolo_geese09.wav` | 12.675 s | -1.9 dBFS (mono mix) | -25.2 dBFS | -0.000017 | -54.9 dBFS | multi-call field recording, 12 regions; clean single call extracted at 2.97-3.42 s (0.45 s, peak ~-5.9 dBFS, RMS ~-21 dBFS, SNR ~17 dB, dominant spectral peak ~975 Hz) |

Reproduce these numbers with `python tools/make_goose_sounds.py --inspect`.

## Derived sound manifest

Every bundled file is mono 44.1 kHz 16-bit PCM WAV.  Recipes are implemented in
`tools/make_goose_sounds.py` and driven by `tools/sound_sources.json`
(role → source mapping).  `[auto-trimmed active honk]` / `[clean call ...]`
identify the extracted source call, not a plugin.

| File | Derived from | Method | License | Attribution |
|------|--------------|--------|---------|-------------|
| `honk_01.wav` | `source/Goose-Honk.mp3` (decoded master cache `Goose-Honk-master.wav`): auto-trimmed active honk | pitch -3.0 st, HP 100 Hz | CC0 1.0 Universal (inherited; modified: yes) | Original by jahjahjahjah — https://freesound.org/people/jahjahjahjah/sounds/805297/ |
| `honk_02.wav` | `source/Goose-Honk.mp3` (decoded master cache): auto-trimmed active honk | pitch -1.5 st, HP 100 Hz | CC0 1.0 Universal (inherited; modified: yes) | Original by jahjahjahjah — https://freesound.org/people/jahjahjahjah/sounds/805297/ |
| `honk_03.wav` | `source/Goose-Honk.mp3` (decoded master cache): auto-trimmed active honk | HP 100 Hz + gentle gate (near-original pitch) | CC0 1.0 Universal (inherited; modified: yes) | Original by jahjahjahjah — https://freesound.org/people/jahjahjahjah/sounds/805297/ |
| `honk_04.wav` | `source/Goose-Honk.mp3` (decoded master cache): auto-trimmed active honk | pitch +1.0 st, HP 100 Hz | CC0 1.0 Universal (inherited; modified: yes) | Original by jahjahjahjah — https://freesound.org/people/jahjahjahjah/sounds/805297/ |
| `honk_05.wav` | `source/Goose-Honk.mp3` (decoded master cache): auto-trimmed active honk | pitch +2.0 st, HP 120 Hz | CC0 1.0 Universal (inherited; modified: yes) | Original by jahjahjahjah — https://freesound.org/people/jahjahjahjah/sounds/805297/ |
| `honk_06.wav` | `source/Goose-Honk.mp3` (decoded master cache): auto-trimmed active honk | pitch +3.0 st, HP 120 Hz | CC0 1.0 Universal (inherited; modified: yes) | Original by jahjahjahjah — https://freesound.org/people/jahjahjahjah/sounds/805297/ |
| `honk_short_01.wav` | `source/Goose-Honk.mp3`: auto-trimmed active honk | trim 72%, HP 130 Hz, LP 6.5 kHz, quiet (-2 dB offset) | CC0 1.0 Universal (inherited; modified: yes) | Original by jahjahjahjah — https://freesound.org/people/jahjahjahjah/sounds/805297/ |
| `honk_short_02.wav` | `source/Goose-Honk.mp3`: auto-trimmed active honk | pitch +0.75 st, trim 62%, HP 130 Hz, LP 5.5 kHz, quiet (-2 dB offset) | CC0 1.0 Universal (inherited; modified: yes) | Original by jahjahjahjah — https://freesound.org/people/jahjahjahjah/sounds/805297/ |
| `honk_short_03.wav` | `source/Goose-Honk.mp3`: auto-trimmed active honk | pitch -0.5 st, trim 82%, HP 130 Hz, LP 7.0 kHz, quiet (-2 dB offset) | CC0 1.0 Universal (inherited; modified: yes) | Original by jahjahjahjah — https://freesound.org/people/jahjahjahjah/sounds/805297/ |
| `honk_happy.wav` | `source/Goose-Honk.mp3`: auto-trimmed active honk | pitch +4.0 st, trim 82%, HP 160 Hz, LP 8.0 kHz | CC0 1.0 Universal (inherited; modified: yes) | Original by jahjahjahjah — https://freesound.org/people/jahjahjahjah/sounds/805297/ |
| `honk_angry_01.wav` | `source/204337__wjoojoo__cibolo_geese09.wav`: clean call 2.97-3.42 s | soft tanh limiter 1.25, pitch -2.0 st, HP 90 Hz, LP 8.0 kHz (+2 dB offset) | TO BE FILLED BY OWNER: source URL / author / license | TO BE FILLED BY OWNER |
| `honk_angry_02.wav` | `source/204337__wjoojoo__cibolo_geese09.wav`: clean call 2.97-3.42 s | soft tanh limiter 1.25, HP 90 Hz + gentle gate (real call, near-original pitch, +2 dB offset) | TO BE FILLED BY OWNER: source URL / author / license | TO BE FILLED BY OWNER |
| `honk_angry_03.wav` | `source/204337__wjoojoo__cibolo_geese09.wav`: clean call 2.97-3.42 s | soft tanh limiter 1.25, pitch +2.0 st, HP 90 Hz, LP 8.0 kHz (+2 dB offset) | TO BE FILLED BY OWNER: source URL / author / license | TO BE FILLED BY OWNER |
| `honk_angry_04.wav` | `source/204337__wjoojoo__cibolo_geese09.wav`: clean call 2.97-3.42 s | double-honk layering: two trimmed copies (+0/+0.75 st) overlapped ~25 ms, soft tanh limiter 1.25, HP 90 Hz, LP 8.0 kHz (+2 dB offset) | TO BE FILLED BY OWNER: source URL / author / license | TO BE FILLED BY OWNER |
| `gosling_peep_01.wav` | `source/581153__chunaawchika09__baby-goose.aiff`: clean call 0.975-1.215 s | HP 250 Hz, trim 88%, LP 9.0 kHz (near-original pitch, -4 dB offset) | TO BE FILLED BY OWNER: source URL / author / license | TO BE FILLED BY OWNER |
| `gosling_peep_02.wav` | `source/581153__chunaawchika09__baby-goose.aiff`: clean call 1.295-1.525 s | pitch -1.5 st, HP 250 Hz, trim 88%, LP 9.0 kHz (-4 dB offset) | TO BE FILLED BY OWNER: source URL / author / license | TO BE FILLED BY OWNER |
| `gosling_peep_03.wav` | `source/581153__chunaawchika09__baby-goose.aiff`: clean call 1.625-1.855 s | pitch +2.0 st, HP 250 Hz, trim 88%, LP 9.0 kHz (-4 dB offset) | TO BE FILLED BY OWNER: source URL / author / license | TO BE FILLED BY OWNER |
| `thud_tackle.wav` | `source/Goose-Honk.mp3`: auto-trimmed active honk + synthesized thud/noise burst | normal honk layer: pitch -12.0 st, trim 85%, HP 45 Hz, LP 450 Hz (mix 0.32) + synthesized thud & noise burst (mix 0.85) | CC0 1.0 Universal (inherited; modified: yes) plus project code | Original honk by jahjahjahjah — https://freesound.org/people/jahjahjahjah/sounds/805297/ ; thud layer by Da Goose Companion |
| `capture_blip.wav` | none — synthesized in `tools/make_goose_sounds.py` | synthesized two-tone blip (not derived from any recording, -4 dB offset) | Project code (see LICENSE; synthesized, no recording sample) | Da Goose Companion |

## Synth fallbacks not derived from recordings

Runtime synth fallbacks in `da_goose/sound_effects.py` cover non-honk events
(wing flap, footsteps, bell, explosion, chomp, UI ticks) and are used
automatically when a WAV group is missing or fails to load.  The old
recorded-WHAACK names (`whaack_loud`, `whaack_soft`, `whaack_long`,
`whaack_bass`, etc.) are kept as synthesized fallbacks only.

## Release gate

```powershell
.\.venv\Scripts\python.exe tools\check_release_ready.py
```

- Exits non-zero while `LICENSES.md` contains `TO BE FILLED`.
- Also checks that all configured sources exist, the manifest has a row for
  every bundled WAV, and `python tools/make_goose_sounds.py --check` passes.
- Run from `CONTRIBUTING.md` / release checklist before tagging a release.
