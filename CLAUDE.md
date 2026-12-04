# CLAUDE.md — context for Claude Code

## What this project is
A toolkit for making music **as Desmos graphs**, in the style of @measure_plan's viral clip (https://x.com/measure_plan/status/2122781804641804530, Nov 17 2026). In that clip he composes Dune-style music on a graphing calculator. The owner explicitly does **not** want a regular audio synth or DAW. The output must stay a Desmos graph where you can see the curves and hear them with `tone()`.

## What the original clip shows (read off the screen; the audio wasn't heard)
```
h = frac(x/2)          w = frac(x/8)
kick = { 1.5e^(-14h) - 2.1   if h < 0.3 }
high = { 19/12 - (w-0.5)/6   if w > 0.5 }
y = { kick, -1 + 3w²/12, 7/12 - w/12, -1, high }
```
Our reading of it is that `y` is pitch in octaves (that's why the denominators are 12). The clip has 6 sections, and only the first was transcribed. Desmos has no `frac`, so we use `mod(·,1)`.

## Layout
- `songs/*.json` — song definitions (the source of truth)
- `desmos_music/music.py` — note names, scales/degrees, chord symbols, arpeggiator, `seq`/`hits` parsers, presets (ENVELOPES, TIMBRES, DRUMS). No LaTeX here.
- `desmos_music/stats.py` — `song_stats` and `lint` (frequency range, tone count, gain per section, phrase alignment, long voice lines, unused helpers)
- `desmos_music/pretty.py` — `latex_to_text`: Desmos LaTeX → plain text, used by `explain` and the long-line lint
- `desmos_music/midi.py` — dependency-free MIDI → song importer
- `docs/COOKBOOK.md` — sound recipes; `tests/test_docs.py` builds every snippet
- `desmos_music/build.py` — song → Desmos state JSON (`build_state`): voices → Tracks → LaTeX
- `desmos_music/__main__.py` — CLI: build (`--check`), `new --style` (basic/clip/dune/interstellar), `serve`, `watch`, `stats`, `explain`, `import-midi`
- `build/` — generated output: `<song>.json` (state), `<song>.console.js` (`Calc.setState(...)` to paste on desmos.com), `index.json` (song list for the player)
- Songs: `dune_one` (clip transcription), `arrakis`/`sietch` (original Dune-style), `event_horizon`/`tesseract`/`docking` (original Interstellar-style), `harvester`/`slingshot` (original, hand-written in `latex` + `helpers` like the clip), `tutorial_1..6`. Bundled pieces are original compositions *in the style of* those scores; don't transcribe the copyrighted film themes.
- `web/index.html` — local player using the Desmos API (demo key)
- `tests/` — pytest

## Verified facts
- The generated `dune_one` state loads on desmos.com/calculator with **zero expression errors** (checked through `Calc.expressionAnalysis`), and it renders like the clip.
- Desmos's `tone(freq, gain)` accepts 20–20000 Hz, with gain usually 0–1 (up to 10 at low frequencies).
- The ticker **does not** provide `dt`. `t→t+S·dt/1000` parsed `dt` as `d·t`. Use a fixed step (`TICK_MS` in build.py).
- Function definitions get plotted unless `hidden: true` is set. Graphs need `squareAxes: false`, or the y-range is ignored.
- User-defined names: single letters, optionally with an alphanumeric subscript (`v_{kick}`).
- All 11 bundled songs load with zero expression errors in the local player (API v1.11, checked 2026-11-23). Probed values match (notes, glide, chord split, gating, envelopes), and the ticker wraps with `mod(t+…, length)`.
- Desmos `\min(a,b,c)` accepts multiple args. Never join LaTeX factors as `\cdot` + letter (`\cdotm` breaks); use `\cdot ` with a space.
- Piecewise takes the first matching branch, so drum hits are cut off at the next hit.
- **Graph layout must stay like the clip** (owner's request, 2026-12-02): on top only `t`, helpers, one `v_name(x)` line per track, one `y=[...]` line and one `tone(B·2^{F(t)}·K, G(t))` line; everything else in one collapsed `settings` folder. Collapsed folders still draw and sound.
- Desmos `join()` needs **at least two** arguments (`join(H_a)` is an error), and keeps list lengths stable: `join(W·f(x), …)` with `f` undefined still gives undefined entries in the right slots.
- `tone()` takes lists: one oscillator per entry, and an undefined entry (`0/0`) is silent on its own while the others play (checked via Web Audio gain nodes, 2026-12-02). Melodies are `P_name` lists of semitones; drums use `h_name` = time since the last hit, with swung grid cells starting on the late hits.
- The clip-style layout was checked against the old one in Desmos: identical pitch and tone frequency/gain for all 11 songs at ~500 samples each (2026-12-02).
- `calc.setState()` silently disconnects every `HelperExpression`. Re-create helpers after each setState (see `setGraph` in web/index.html).
- The playhead slider has the stable id `playhead`, so seek with `calc.setExpression({id: 'playhead', latex: 't=…'})`.
- Desmos starts every graph with tones **muted** (global speaker button `.dcg-global-mute-button.dcg-is-muted` above the expression list). It ignores `.click()`; dispatching pointerdown/mousedown/pointerup/mouseup unmutes it, and it stays unmuted across `setState`. The player does this inside the Play click so the browser lets audio start. Checked 2026-11-25: after one Play click the AudioContext is `running` and tone oscillators start (no human has listened yet).
- Checked 2026-12-02 in Desmos (API v1.11): all 14 bundled songs load with zero errors; the 11 older ones give identical pitch and F/K/G values to the first clip-style build at ~500 samples each; the cookbook's hand-written `latex` snippets parse. Lists inside helpers (`r(x)=[0,-4,-7,-5][c(x)]`) and list literals with expressions (`[0,m(x),7,12][…]`) work. Harvester plays through the player with the AudioContext running and no console errors.
- Background colour is a calculator setting, not graph state: `calc.updateSettings({backgroundColor, textColor})` (API v1.11). The build puts it in `index.json` (`paper`) and in the console script; saving the graph on desmos.com drops it. Grid line colour isn't a setting, so the grid is drawn as expressions in `settings` (`showGrid` stays false). `4[...]` parses as indexing, so write `4\cdot [...]`. Checked 2026-12-04: all 14 songs load in the player with their palettes and zero expression errors.
- `web/index.html` must fit a narrow window: the header wraps and `#calc` fills the rest. A fixed-height header pushed Play off-screen.

## Roadmap / ideas (not built yet)
- Transcribe sections 2–6 of the clip into more songs, or into sections of one song.
- Done in 0.2.0: see CHANGELOG.md.
- MIDI → song JSON importer.
- Playhead-follow viewport option (curves drawn up to a moving dot, as in the clip).
- Pushing to Desmos: saving a graph needs an account; for now the user pastes the console script.

## Conventions
- Pitch is always in octaves relative to `B`. Keep the generator pure (dict in, dict out) and test it.
- Keep what sits on top of the graph short and hand-readable (check with `python -m desmos_music explain`). Plumbing goes in the `settings` folder. Prefer plain numbers, clocks and short lists over long piecewises.
- After changing generated LaTeX, compare old vs new builds in Desmos (pitch, F/K/G at many sample points); unit tests alone missed the one-argument `join()` error.
- Run `python -m pytest -q` and `python -m desmos_music` (or `make check`) before committing. Bundled songs must be lint-clean (`stats`), except `dune_one`.
