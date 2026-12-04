# Changelog

## Unreleased

### Graph paper
- Dark paper behind every graph (`"background"`) and a grid in the song's colour (`"grid"`): a line on every beat and every half octave, brighter octaves, and a faint band on every other bar (`"bar"`, default 4 beats). The beat lines and bands scroll with the music; the playhead line and section labels match.
- Axis numbers are the grid colour mixed toward white, so they stay readable.
- Every bundled song has its own palette: dusk sand, cave copper, rust, amber, violet, teal, steel, navy and graphite for the tutorials. Curves that were too dark on the new paper are lighter.
- The player's page takes the song's colours, and the desmos.com console script sets the background too.
- `stats` warns when a curve's contrast with the background is under 3. `new --style dune/interstellar` starts with a matching paper.

## 0.3.0 — 2026-12-02

### Clip-style graphs
- Graphs now look like the @measure_plan clip: on top only `t`, helpers, one line per voice, one `y = […]` line and one `tone(…)` line. Arrakis went from 81 expressions in 5 open folders to 10 lines plus one collapsed `settings` folder.
- Melodies are lists of semitones read at the playhead (`P_name`), with rests as `0/0`. A held note is a plain number, and a phrase that repeats inside its loop is written once.
- Drums are written like the clip's kick, from the time since the last hit (`h_name`). A once-per-bar drum is just a clock, and swung beats get grid cells that start on the late hits.
- Envelopes and glides read note start/end times from lists (`S_name`, `E_name`) instead of one piecewise branch per note. Glides longer than a grid step are no longer cut short.
- All voices play through one `tone()` list. Harmonics live in per-voice `H`/`W`/`C` lists joined with `join()`.
- Shorter formulas: `-1` for an octave down, `e^(…)` without a `1`, `0.125x` and `1-0.125(x-64)` in dynamics, no condition for a voice that plays in every section, touching sections merged.
- `"curves": "voice"` gives one coloured line per voice; `"note": "top"` keeps the explanation above the lines (the tutorials use it).
- Mute sliders are gone: set a voice's gain to 0. A `muted` voice isn't drawn.

### Tools
- `explain SONG [--all]` prints the graph's lines as plain text, the way the clip reads (`make explain SONG=name`).
- `new --style clip`: a hand-written starter with two clocks and four short formulas.
- Lint: long voice lines, unused helpers. `stats` reports how many lines sit on top. `watch` prints lint warnings on every save.
- Input checks: colours must be `#rrggbb`, `gain` 0–1, `muted` true/false, and `window`/`bpm`/`time_scale`/`length` positive.

### Player
- Play also unmutes Desmos (it starts every graph muted), and the header wraps in narrow windows.
- ⚙ settings button, R to restart, the song's description under the header, a remembered live-reload checkbox, and a song list that is never stale.

### Songs and docs
- New: `harvester` (Dune-style) and `slingshot` (Interstellar-style), both written by hand in `latex` + `helpers`, and tutorial 6, "write it by hand, like the clip".
- Cookbook section on writing voices like the clip. CI also runs on Python 3.13.

## 0.2.0 — 2026-11-23

### Composing
- Note names (`A3`, `Bb2`), scale degrees in a `key` (`^1 ^b2 ^5'`), chord symbols (`[A3m]`, `[F3maj7]`) and ghost notes (`A3?`).
- `seq` tracker strings and `hits` drum grids alongside `latex` and `notes`.
- Chords split into one voice per note, with the gain shared between them. `arp` / `arp_step` arpeggiate them.
- ADSR envelopes (`env`), harmonic timbres (`timbre`), `detune`, `glide`, `vibrato`, `transpose`, `swing`, `offset`.
- `dynamics` automation, `sections` with per-voice `in`, and a playhead that loops at the end of the song.
- `shepard` voice kind for endless rises and falls.
- Drum presets: `kick`, `taiko`, `tom`, `tick`. Timbres: `organ`, `full_organ`, `reed`, `hollow`, `brass`.

### Tools
- `new --style basic|dune|interstellar`, `serve`, `watch`, `stats [--strict]`, `import-midi`, `build --check`.
- Lint warnings for out-of-range frequencies, too many `tone()` calls, clipping risk per section, and phrases that enter mid-phrase.
- Unknown keys get a "did you mean" hint. Bad JSON, sections, vibrato and dynamics give clear errors.
- MIDI import: dependency-free SMF reader, polyphony split into lanes, quantize, GM drums turned into `hits`.

### Player
- Song picker from `build/index.json`, play/pause (Space), restart, beat/section readout, copy-for-desmos.com, remembers the last song, live reload that keeps the playhead.

### Songs
- New original pieces: `arrakis`, `sietch` (Dune-style), `event_horizon`, `tesseract`, `docking` (Interstellar-style), and five tutorials.
- All songs load in Desmos with zero expression errors.

### Infrastructure
- CI runs tests on Python 3.9, 3.11 and 3.12, checks that `build/` is current, and prints the song report.

## 0.1.0

- First version: song JSON → Desmos state, `dune_one` transcription, local player.
