# Cookbook: cinematic sounds from sine waves

`tone()` plays one sine wave. Everything below is built by stacking sines (timbre), shaping them over time (envelopes, dynamics), and moving pitch (glide, vibrato, latex curves). Copy a snippet into a song's `voices` and tweak it.

## Space-organ (Interstellar-style)

**Pipe-organ pedal drone.** Use a low root with the octave stops, plus a slight detune so it slowly beats:

```json
{"name": "pedal", "latex": "-1", "timbre": "organ", "detune": 7,
 "dynamics": [[0, 0], [12, 1]], "gain": 0.25}
```

`full_organ` adds the 3rd, 6th and 8th harmonics for a brighter, louder registration. Each harmonic is one more `tone()`, so use it on one voice, not every voice.

**Ticking clock.** Use a short high blip on each beat, accented once per bar:

```json
{"name": "tick", "hits": "X . x . x . x .", "step": 0.5, "drum": "tick", "gain": 0.12}
```

**Organ ostinato.** Write chord symbols and let the arpeggiator do the work. Eighth notes at 60–80 bpm sound right:

```json
{"name": "arp", "seq": "[A3m]:4 [F3]:4 [D3m]:4 [E3]:4", "arp": "pulse", "arp_step": 0.5,
 "env": "organ", "timbre": "organ", "gain": 0.25}
```

`pulse` alternates a moving line against the top note (0 3 1 3 2 3 1 3). For a calmer feel use `updown`.

**Slow swell.** A `pad` envelope on each chord, plus `dynamics` across the section:

```json
{"name": "pad", "seq": "[A3m]:8 [F3maj7]:8", "env": "pad", "timbre": "organ",
 "dynamics": [[48, 0], [56, 1]], "gain": 0.3}
```

## Desert epic (Dune-style)

**Scales.** `phrygian` (♭2) is the classic darkness. `phrygian_dominant` and `double_harmonic` add the augmented second that reads as "desert". Set it once on the song:

```json
"key": "D3 double_harmonic"
```

Then write melodies in degrees: `"^1:2 ^b2 ^1 ^7, ^1:4"`.

**War drums.** `taiko` is a long, low pitch-drop. Keep the pattern sparse and leave the gaps:

```json
{"name": "drums", "hits": "X . . x X . x .", "step": 0.5, "drum": "taiko", "gain": 0.6}
```

A little `swing` (0.55–0.6) makes it lurch rather than march.

**Throat chant.** Use a buzzy timbre low in the range, with slow slides and a slow wobble:

```json
{"name": "chant", "seq": "^1:3 ^b2 ^1:2 ^7,:2", "key": "D3 phrygian", "timbre": "brass",
 "env": "voice", "glide": 0.25, "vibrato": [1.5, 0.2], "gain": 0.25}
```

**Vocal wail.** Use a hollow (odd-harmonic) tone, high, with long glides and a wide vibrato. Glide only happens between notes that touch, so avoid rests inside a phrase:

```json
{"name": "wail", "seq": "D5:2 Eb5 D5 C5:2 Bb4 A4", "timbre": "hollow", "env": "voice",
 "glide": 0.18, "vibrato": [3, 0.35], "gain": 0.22}
```

## Tension

**Shepard tone.** It seems to rise forever, which is ideal under a build:

```json
{"name": "rise", "shepard": {"period": 8, "layers": 4, "low": -2, "span": 4}, "gain": 0.15}
```

**One-shot riser.** A latex voice that climbs across one section. In this example it climbs 2 octaves over 16 beats, from beat 48:

```json
{"name": "riser", "latex": "-1+\\frac{\\operatorname{mod}\\left(x,16\\right)}{8}", "in": "worm",
 "dynamics": [[48, 0], [62, 1], [64, 0]], "gain": 0.12}
```

**Braam / impact.** Use a loud low brass chord with a fast attack and long release, played once at a section start. A detune makes it rougher:

```json
{"name": "braam", "notes": [[32, 4, ["D2", "A2", "D3"]]], "timbre": "brass", "detune": 12,
 "env": {"a": 0.02, "d": 1.5, "s": 0.5, "r": 1.5}, "gain": 0.35}
```

## Mixing in Desmos

- Run `python -m desmos_music stats` and fix its warnings first. It flags clipping risk per section, out-of-range frequencies, and too many `tone()` calls.
- Drums cut through at about 2× the gain of sustained voices, because they're short.
- Chord voices split their gain across their notes automatically, so a 3-note pad at `gain: 0.3` is as loud as a single voice at 0.3.
- Above ~25 `tone()` calls the ticker can lag. Drop harmonics on inner voices first (`timbre: "sine"`).
- Desmos's ticker fires every ~50 ms, so anything shorter than ~0.1 s (at your bpm) may be skipped. Keep drum `len` and `arp_step` above that.
- Curves are drawn in the first voice's colour (or each voice's, with `"curves": "voice"`). On the dark paper, keep them light: `stats` warns below a contrast of 3.

## Graph paper

Each song sets its own paper. The grid has a line on every beat and every half octave (octaves brighter) and a faint band on every other bar; the beat lines and bands scroll with the music.

| mood | `background` | `grid` |
|---|---|---|
| desert dusk (Arrakis) | `#1a130b` | `#d4a259` |
| spice and rust (Harvester) | `#1b0f0a` | `#d0743c` |
| deep space (Event Horizon) | `#07070d` | `#8c7bd6` |
| teal void (Tesseract) | `#071316` | `#5fb3b3` |
| navy (Slingshot) | `#0b111b` | `#7fa3c8` |
| graphite (tutorials) | `#121417` | `#8fa3b8` |

`"bar": 3` makes the bands three beats wide, for music in 3/4.

## Write it like the clip

The clip doesn't use `seq` or `hits`. Every sound is one short formula in `x`, built from clocks that restart every beat or bar. You can write voices that way too, with a `latex` voice and optional `helpers` (see `python -m desmos_music new my_song --style clip`, `songs/harvester.json` and tutorial 6).

**A kick from a clock.** `mod(x,1)` restarts every beat, and `{… < 0.3: …}` keeps only the first 0.3 beats. `e^(−12·…)` makes the pitch drop fast:

```json
{"name": "kick", "latex": "\\left\\{\\operatorname{mod}\\left(x,1\\right)<0.3:1.5e^{-12\\operatorname{mod}\\left(x,1\\right)}-2.2\\right\\}", "gain": 0.6}
```

**A bass that steps through the bar.** `floor(4·mod(x/4, 1))` counts 0, 1, 2, 3 across a 4-beat bar:

```json
{"name": "steps", "latex": "-1+\\frac{2\\operatorname{floor}\\left(4\\operatorname{mod}\\left(\\frac{x}{4},1\\right)\\right)}{12}", "timbre": "organ", "gain": 0.2}
```

**A melody from a list.** Index a list of semitones with the beat number. This is what the generator writes for `seq` voices, and you can write it yourself:

```json
{"name": "tune", "latex": "\\frac{\\left[0,3,7,5,3,0,-2,0\\right]\\left[\\operatorname{floor}\\left(\\operatorname{mod}\\left(x,8\\right)\\right)+1\\right]}{12}", "timbre": "hollow", "gain": 0.2}
```

`python -m desmos_music explain songs/<song>.json` prints any song in this form, so you can read what the generator wrote and copy it.
