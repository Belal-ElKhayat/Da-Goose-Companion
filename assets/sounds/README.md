# Bundled Sound Pack

`assets/sounds/default/` holds 19 lightweight mono 44.1 kHz 16-bit WAV clips
generated reproducibly from three owner-supplied source recordings by
`tools/make_goose_sounds.py` (stdlib-only DSP).  See `LICENSES.md` for the
attribution/license manifest and measured source properties.

## Layout

- `assets/sounds/source/` — committed copies of the master recordings used
  for generation (the owner's originals at `assets/sounds/` top level remain
  untouched).  `Goose-Honk-master.wav` is the decoded 44.1 kHz mono cache for
  the MP3; regenerate with dev-only `ffmpeg` via `--inspect`/generation if
  deleted.
- `assets/sounds/default/` — bundled pack copied by `main.spec` into the
  PyInstaller onefile executable at `assets/sounds/default/`.
- `%APPDATA%\DaGooseCompanion\sounds\` — optional user override pack.  Any
  `*.wav` matching a group prefix (trailing `_NN` ignored) overrides that
  whole group; unsupplied groups fall back to the bundled pack, and missing or
  unreadable groups fall back to the synthesized sounds in
  `da_goose/sound_effects.py` with a logged warning.
- `tools/sound_sources.json` — `role -> [source files]` mapping plus per-source
  extraction windows and attribution metadata.  Adding another recording to a
  role only requires a config edit.
- `tools/check_release_ready.py` — release gate (pending license placeholders
  fail the build; manifest coverage and audio QA are checked).

## Regenerating / checking

```powershell
.\.venv\Scripts\python.exe tools\make_goose_sounds.py --inspect       # A1 source measurements
.\.venv\Scripts\python.exe tools\make_goose_sounds.py                 # regenerate default pack
.\.venv\Scripts\python.exe tools\make_goose_sounds.py --check         # objective QA on WAVs
.\.venv\Scripts\python.exe tools\make_goose_sounds.py --print-manifest
.\.venv\Scripts\python.exe tools\check_release_ready.py               # release gate
```

Decoding non-PCM sources (the MP3) needs `ffmpeg` on `PATH` only at generation
time; runtime playback uses QtMultimedia (`QSoundEffect` pool) with a
`winsound` fallback and never shells out.

## Loudness targets

All groups share a common target of **-17 dBFS RMS** plus a small, deliberate,
documented offset (peak capped at -1.2 dBFS during generation; QA gate at
-1 dBFS):

| Group | Offset | Target RMS | Purpose |
|-------|--------|------------|---------|
| `honk` | 0 dB | -17 dBFS | normal chatter/greeting honks |
| `honk_happy` | 0 dB | -17 dBFS | friendly greet |
| `honk_short` | -2 dB | -19 dBFS | quiet idle chatter |
| `honk_angry` | **+2 dB** | -15 dBFS | deliberately louder scold/rampage honks |
| `gosling_peep` | **-4 dB** | -21 dBFS | deliberately soft baby peeps |
| `thud_tackle` | 0 dB | -17 dBFS | tackle impact |
| `capture_blip` | -4 dB | -21 dBFS | soft UI indicator |

## Recipes

- **normal role** (`Goose-Honk.mp3`, CC0): one auto-trimmed active honk
  (HP 100 Hz, light gate) yields:
  - `honk_01..06.wav` — pitch -3.0, -1.5, +1.0, +2.0, +3.0 st plus a
    near-original pitch `honk_03` (HP 100/120 Hz).
  - `honk_short_01..03.wav` — trimmed bodies (62–82%), HP 130 Hz + LP
    5.5–7.0 kHz, upset -2 dB.
  - `honk_happy.wav` — pitch +4.0 st, trimmed 82%, HP 160 Hz, LP 8.0 kHz.
  - `thud_tackle.wav` — derived low honk layer (-12 st, trim 85%, HP 45 Hz,
    LP 450 Hz, mix 0.32) plus synthesized thud/noise burst (mix 0.85).  If it
    does not sound right on listening, the runtime synth `play_thud` fallback
    remains available.
- **angry role** (`204337__wjoojoo__cibolo_geese09.wav`): clean single call
  extracted from the multi-call field recording at **2.97–3.42 s** (mono
  downmix, light trim/normalize) yields `honk_angry_01..04.wav`:
  - `_01` soft tanh limiter (drive 1.25), pitch -2.0 st, HP 90 Hz, LP 8 kHz
  - `_02` soft tanh limiter, near-original pitch, HP 90 Hz + gentle gate
  - `_03` soft tanh limiter, pitch +2.0 st, HP 90 Hz, LP 8 kHz
  - `_04` double-honk layering: two trimmed copies (0 st / +0.75 st) overlapped
    ~25 ms, soft tanh limiter, HP 90 Hz, LP 8 kHz
  - No pitched-down normal honk is used for the angry role.
- **gosling role** (`581153__chunaawchika09__baby-goose.aiff`, actually
  16-bit PCM WAV data): three clean single peeps extracted at
  0.975–1.215 s, 1.295–1.525 s, 1.625–1.855 s; HP 250 Hz, trim 88%, LP 9 kHz,
  shifts 0 / -1.5 / +2.0 st.  The old +8–12 st plan was dropped.
- **`capture_blip.wav`** — synthesized two-tone indicator (not derived from
  any recording).

## Skipped / fallback

- **`honk_long`** — deliberately skipped: no clean long take exists, and
  stretching a single short call causes artifacts.  Documented rather than
  shipped.
- Runtime synth fallbacks in `da_goose/sound_effects.py` remain for non-honk
  events (wing flap, footsteps, bell, explosion, chomp, UI ticks, errors)
  and for any missing/failed WAV group.  The old recorded-WHAACK names are
  kept as synthesized fallbacks only.

## Event map (runtime)

| Event | SoundBank group / fallback |
|-------|----------------------------|
| idle chatter | `honk_short` → synth |
| scold / doomscroll | `honk_angry` → synth |
| rampage start / turn honks | `honk_angry` → synth |
| tackle | `thud_tackle` + `honk_angry` → synth |
| steal | `honk_angry` + synth bell |
| capture / UI blip | `capture_blip` → synth |
| goslings | `gosling_peep` → synth |
| explosion | synth (flagged: no derived clip) |
| DJ rhythmic honk | `honk_short`/`honk` → synth |
| greet | `honk_happy` → synth |
| nap / wake | soft `honk_short` / synth |
| feed | synth chomp |

## Human listening checklist

Objective QA (duration, peak, RMS, DC, edge silence, clipping, family spread)
passes for all 19 clips, but the following deserve human ears before release:

- [ ] `honk_angry_01..04.wav` — confirm the extracted 2.97–3.42 s call is
      indeed an angry goose, background field noise/SMR is acceptable, and
      the double-honk (`_04`) is not muddy.
- [ ] `gosling_peep_01..03.wav` — confirm the extracted calls are gosling
      peeps (not adult honks/other birds), pitch shifts sound natural, and
      volume is soft rather than inaudible.
- [ ] `honk_short_01..03.wav` and `honk_happy.wav` — confirm +4 st happy is
      not cartoonish and short trims do not click.
- [ ] `thud_tackle.wav` — confirm the low honk layer + synth thud mix is
      acceptable; otherwise switch to synth-only fallback.
- [ ] Confirm loudness balance in-app (angry +2 dB, peeps -4 dB).
