"""Turn a song file (JSON) into a Desmos Graphing Calculator state.

Model (same as the @measure_plan demo):
  * x is time. A ticker advances the playhead variable t.
  * Each voice is a function v_name(x) returning pitch in OCTAVES relative
    to the base frequency B (so 1/12 = one semitone, 7/12 = a fifth).
  * One y = [...] line draws every voice's curve scrolling past the playhead,
    and one tone() line plays them all: tone(B * 2^F(t) * K, G(t)), where
    F, K and G are lists (pitch, harmonic multiple, gain) with an entry per
    partial of each voice.
  * Phrases are written like you'd write them by hand: a list of semitones
    read at the playhead (P_name), drums as time since the last hit (h_name).
  * Where a voice is undefined (a piecewise with no matching branch), it is
    silent and nothing is drawn — that's how rhythm/gating works.

Voice kinds: `latex` (raw expression in x), `notes` ([start, dur, pitch]),
`seq` (tracker string), `hits` (drum grid). See README for every option.
"""

from __future__ import annotations

import difflib
import json
import math
import re
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from .music import (
    DRUMS,
    ENVELOPES,
    TIMBRES,
    Hit,
    Note,
    arpeggiate,
    SongError,
    base_frequency,
    parse_hits,
    parse_key,
    parse_notes,
    parse_seq,
    resolve_preset,
)

NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*$")
COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
PLAYHEAD_ID = "playhead"  # stable id so players can seek with setExpression
TICK_MS = 50  # ticker step; Desmos fires roughly every 20ms at best
BACKGROUND = "#16120d"  # graph paper: a dark, warm desert night
GRID = "#c89a55"  # beat and pitch lines, and the bar bands
RESERVED_HELPERS = {"t", "x", "y", "B", "S", "L", "e", "F", "K", "G"}  # F, K, G feed tone()
KINDS = ("latex", "notes", "seq", "hits", "shepard")
SONG_KEYS = {"title", "description", "curves", "note", "base", "base_hz", "key", "bpm", "time_scale", "window",
             "length", "sections", "helpers", "voices", "comment", "background", "grid", "bar"}
VOICE_KEYS = set(KINDS) | {"name", "key", "step", "loop", "offset", "in", "env", "timbre", "detune",
                           "glide", "vibrato", "transpose", "swing", "arp", "arp_step", "dynamics", "drum", "gain", "muted", "color", "comment"}


def _check_keys(obj: dict, allowed: set, where: str) -> None:
    for k in obj:
        if k not in allowed:
            close = difflib.get_close_matches(k, sorted(allowed), n=1)
            hint = f" — did you mean '{close[0]}'?" if close else ""
            raise SongError(f"unknown key '{k}' in {where}{hint}")


def _fmt(n: float) -> str:
    """Number -> compact LaTeX-safe literal."""
    n = float(n)
    if n.is_integer():
        return str(int(n))
    out = f"{n:.6f}".rstrip("0").rstrip(".")
    return out if out not in ("0", "-0") else "0"


def _frac(num: float, den: int = 12) -> str:
    return f"\\frac{{{_fmt(num)}}}{{{den}}}"


def _octaves(semis: float) -> str:
    """Semitones -> octaves the way you'd write them: -1 for an octave down, else n/12."""
    return _fmt(semis / 12) if float(semis / 12).is_integer() else _frac(semis)


def _plus(a: str, b: str) -> str:
    """a + b, written a-1 rather than a+-1."""
    if b.startswith("\\frac{-"):
        return f"{a}-\\frac{{{b[7:]}"
    return f"{a}{b}" if b.startswith("-") else f"{a}+{b}"


def _clock(loop: float | None, offset: float = 0) -> str:
    x = f"x-{_fmt(offset)}" if offset else "x"
    if loop:
        return f"\\operatorname{{mod}}\\left({x},{_fmt(loop)}\\right)"
    return f"\\left({x}\\right)" if offset else "x"


def _piecewise(branches: list[str]) -> str:
    return "\\left\\{" + ",".join(branches) + "\\right\\}"


def _min(*terms: str) -> str:
    return "\\min\\left(" + ",".join(terms) + "\\right)"


# --- event -> LaTeX ---------------------------------------------------------

def _adsr(u: str, start: float, end: float, env: dict) -> str:
    return _adsr_from(f"{u}-{_fmt(start)}", f"{_fmt(end)}-{u}", env)


def _adsr_from(since: str, until: str, env: dict) -> str:
    """ADSR shape from 'time since the note started' and 'time until it ends'."""
    a, d, s, r = (float(env.get(k, dv)) for k, dv in (("a", 0), ("d", 0), ("s", 1), ("r", 0)))
    terms = ["1"]
    if a > 0:
        terms.append(f"\\frac{{{since}}}{{{_fmt(a)}}}")
    if s < 1:
        if d > 0:
            terms.append(
                f"\\max\\left({_fmt(s)},1-\\frac{{{_fmt(1 - s)}\\left({since}-{_fmt(a)}\\right)}}{{{_fmt(d)}}}\\right)"
            )
        else:
            terms.append(_fmt(s))
    if r > 0:
        terms.append(f"\\frac{{{until}}}{{{_fmt(r)}}}")
    return terms[0] if len(terms) == 1 else _min(*terms)


def notes_to_latex(notes: list, loop: float | None, base_hz: float = 220, glide: float = 0) -> str:
    """[[start, duration, pitch], ...] -> Desmos piecewise in octaves.

    With `loop`, time wraps every `loop` units so the phrase repeats.
    """
    evs = parse_notes(notes, base_hz)
    return _melody_latex([(n.start, n.end, n.pitches[0]) for n in evs], _clock(loop), glide)


def _cond(u: str, start: float, end: float) -> str:
    return f"{_fmt(start)}\\le {u}<{_fmt(end)}"


def _melody_latex(evs: list[tuple], u: str, glide: float) -> str:
    branches = []
    prev = None
    for start, end, p, *_ in evs:
        body = _frac(p)
        if glide > 0 and prev is not None and abs(prev[1] - start) < 1e-9 and prev[2] != p:
            q = prev[2]
            ramp = f"\\frac{{{u}-{_fmt(start)}}}{{{_fmt(glide)}}}"
            body = f"{_frac(q)}+{_frac(p - q)}{_min('1', ramp)}"
        branches.append(f"{_cond(u, start, end)}:{body}")
        prev = (start, end, p)
    return _piecewise(branches)


def _melody_env_latex(evs: list[tuple], u: str, env: dict) -> str:
    branches = []
    for s, e, _, amp in evs:
        shape = _adsr(u, s, e, env)
        if amp != 1:
            shape = _fmt(amp) if shape == "1" else f"{_fmt(amp)}{shape}"
        branches.append(f"{_cond(u, s, e)}:{shape}")
    return _piecewise(branches)


def _ramp(level: float, slope: float, t0: float) -> str:
    """level + slope·(x - t0), written the short way: 0.125x, 1-0.125(x-64)."""
    x = "x" if t0 == 0 else f"\\left(x-{_fmt(t0)}\\right)"
    term = f"{_fmt(abs(slope))}{x}" if abs(slope) != 1 else x
    if level == 0:
        return term if slope > 0 else f"-{term}"
    return f"{_fmt(level)}{'+' if slope > 0 else '-'}{term}"


def _dynamics_latex(points: list) -> str:
    pts = sorted((float(a), float(b)) for a, b in points)
    if not pts:
        raise SongError("dynamics needs at least one [time, level] point")
    branches = [f"x<{_fmt(pts[0][0])}:{_fmt(pts[0][1])}"]
    for (t0, l0), (t1, l1) in zip(pts, pts[1:]):
        if t1 <= t0:
            continue
        slope = (l1 - l0) / (t1 - t0)
        body = _fmt(l0) if slope == 0 else _ramp(l0, slope, t0)
        branches.append(f"x<{_fmt(t1)}:{body}")
    branches.append(_fmt(pts[-1][1]))
    return _piecewise(branches)


# --- song -> tracks ---------------------------------------------------------

MAX_GRID = 256  # longest note list we write; longer phrases fall back to piecewise
UNDEF = "\\frac{0}{0}"  # a rest: Desmos treats it as undefined, so the tone is silent


@dataclass
class Track:
    """One sounding line: one pitch function, one or more entries in the tone list."""
    name: str            # subscript for v_/a_
    ctrl: str            # subscript for g_/d_ (shared by chord voices)
    pitch: str           # LaTeX in x, octaves vs B
    amp: str | None      # LaTeX in x, 0..1 envelope
    color: str
    share: float = 1.0   # chord voices split the voice's gain
    partials: list = field(default_factory=list)  # [(multiple, cents, weight)]
    data: list = field(default_factory=list)      # [latex] note lists / helpers it needs


def _partials(v: dict) -> list:
    amps = resolve_preset(v.get("timbre", "sine"), TIMBRES, "timbre")
    if not isinstance(amps, list) or not amps or any(a < 0 for a in amps):
        raise SongError(f"voice '{v['name']}': timbre must be a preset name or list of amplitudes")
    parts = [(k + 1, 0.0, float(a)) for k, a in enumerate(amps) if a > 0]
    detune = float(v.get("detune", 0))
    if detune:
        parts.append((1, detune, parts[0][2] * 0.8))
    total = sum(p[2] for p in parts)
    return [(m, c, w / total) for m, c, w in parts]


def _section_gate(v: dict, sections: dict) -> list[tuple[float, float]] | None:
    """The spans a voice plays in, with touching spans merged (storm+worm -> one span)."""
    names = v.get("in")
    if names is None:
        return None
    if isinstance(names, str):
        names = [names]
    spans = []
    for n in names:
        if n not in sections:
            raise SongError(f"voice '{v['name']}' is in unknown section '{n}'")
        spans.append(sections[n])
    merged: list[list[float]] = []
    for a, b in sorted(spans):
        if merged and a <= merged[-1][1] + 1e-9:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [(a, b) for a, b in merged]


def _grid(times: list[float]) -> float | None:
    """Largest step that every time is a multiple of (1/96 resolution), or None."""
    fr = []
    for t in times:
        f = Fraction(t).limit_denominator(96)
        if abs(float(f) - t) > 1e-9:
            return None
        fr.append(f)
    den = 1
    for f in fr:
        den = den * f.denominator // math.gcd(den, f.denominator)
    g = 0
    for f in fr:
        g = math.gcd(g, int(f * den))
    return g / den if g else None


def _period(items: list) -> int:
    """Length of the shortest block that the list repeats (the whole list if none)."""
    n = len(items)
    for k in range(1, n):
        if n % k == 0 and all(items[i] == items[i % k] for i in range(n)):
            return k
    return n


def _index(u: str, s: float) -> str:
    """List index of the grid cell that time u falls in (Desmos lists start at 1)."""
    if s == 1:
        inner = u
    elif (1 / s).is_integer():
        inner = f"{_fmt(1 / s)}{u}"
    else:
        inner = f"\\frac{{{u}}}{{{_fmt(s)}}}"
    return f"\\operatorname{{floor}}\\left({inner}\\right)+1"


def _list(values) -> str:
    return "\\left[" + ",".join(UNDEF if v is None else _fmt(v) for v in values) + "\\right]"


def _melody_as_list(name: str, evs: list[tuple], loop, offset: float, glide: float,
                    env: dict | None = None):
    """Write a phrase the way you'd write it by hand: a list of semitones, one
    per grid step, read at the playhead (P_name). Note starts and ends (S_, E_)
    drive the envelope and glides. Returns (pitch, amp, data) or None."""
    if not evs:
        return None
    span = float(loop) if loop else max(e for _, e, *_ in evs)
    s = _grid([span] + [t for ev in evs for t in ev[:2]])
    if not s or span / s > MAX_GRID:
        return None
    n = round(span / s)
    cells: list = [None] * n  # (pitch, bend, start - cell, end - cell, loudness)
    prev = None
    for start, end, p, amp in evs:
        bend = 0.0
        if glide > 0 and prev is not None and abs(prev[1] - start) < 1e-9 and prev[2] != p:
            bend = prev[2] - p
        for k in range(round(start / s), min(n, round(end / s))):
            if cells[k] is None:  # first event wins, like a piecewise
                cells[k] = (p, bend, round(start - k * s, 9), round(end - k * s, 9), amp)
        prev = (start, end, p)
    if loop:  # a phrase that repeats inside its loop is written once
        k = _period(cells)
        cells, loop = cells[:k], k * s
    col = lambda j, k=0: [None if c is None else c[j] + (k * s if j in (2, 3) else 0) for k, c in enumerate(cells)]
    pitch, bend, starts, ends, loud = col(0), col(1), col(2), col(3), col(4)
    u = _clock(loop, offset)
    idx = _index(u, s)
    data: list = []
    glides = glide > 0 and any(bend)
    levels = {v for v in loud if v is not None}
    at = lambda lst: f"{lst}_{{{name}}}\\left[i_{{{name}}}\\left(x\\right)\\right]"
    since, until = f"{u}-{at('S')}", f"{at('E')}-{u}"
    shape = _adsr_from(since, until, env) if env else "1"
    timed = glides or shape != "1"  # something needs note start/end times
    if timed:
        data += [f"S_{{{name}}}={_list(starts)}", f"E_{{{name}}}={_list(ends)}"]
    if timed or len(levels) > 1:
        data.append(f"i_{{{name}}}\\left(x\\right)={idx}")

    if loop and None not in pitch and len(set(pitch)) == 1 and not glides:
        pitch_latex = _octaves(pitch[0])  # one held note: just a number, like v_drone = -1
    else:
        data.insert(0, f"P_{{{name}}}={_list(pitch)}")
        if glides:
            data.append(f"D_{{{name}}}={_list(bend)}")
            # b_name(x): how far the slide still has to go, 1 at the note start -> 0
            data.append(f"b_{{{name}}}\\left(x\\right)=\\max\\left(0,1-\\frac{{{since}}}{{{_fmt(glide)}}}\\right)")
            pitch_latex = f"\\frac{{{at('P')}+{at('D')}b_{{{name}}}\\left(x\\right)}}{{12}}"
        else:
            plain = at("P") if (timed or len(levels) > 1) else f"P_{{{name}}}\\left[{idx}\\right]"
            pitch_latex = f"\\frac{{{plain}}}{{12}}"

    amp = None
    if env is not None or levels != {1}:
        if len(levels) > 1:
            data.append(f"V_{{{name}}}={_list(loud)}")
            amp = at("V") if shape == "1" else f"{at('V')}{shape}"
        else:
            (lv,) = levels
            amp = shape if lv == 1 else (_fmt(lv) if shape == "1" else f"{_fmt(lv)}{shape}")
    return pitch_latex, amp, data


def _shortest_beat(hits: list[Hit], n: int, step: float, delay: float) -> tuple[list[Hit], int]:
    """The shortest block of steps that the hits repeat, and the hits inside it."""
    want = sorted((round(h.start, 9), h.amp) for h in hits)
    for k in range(1, n):
        if n % k or (delay and k % 2):
            continue
        span = k * step
        block = [h for h in hits if h.start < span - 1e-9]
        again = sorted((round(h.start + span * j, 9), h.amp) for j in range(n // k) for h in block)
        if again == want:
            return block, k
    return hits, n


def _drum_as_list(name: str, hits: list[Hit], loop, offset: float, step: float, drum: dict,
                  delay: float = 0):
    """A drum the way the clip writes its kick: h = time since the last hit,
    pitch = bottom + top·e^(-decay·h) while h < len. The hit times live in a list.

    With swing, every second grid cell starts `delay` late, so cells always
    begin exactly where a hit can land and h is never negative."""
    top, bottom, decay, ln = (float(drum[k]) for k in ("top", "bottom", "decay", "len"))
    span = float(loop) if loop else (max(h.start for h in hits) + ln if hits else step)
    n = math.ceil(span / step - 1e-9)
    if n > MAX_GRID:
        raise SongError(f"voice '{name}': drum pattern longer than {MAX_GRID} steps")
    if loop:  # a beat that repeats inside its loop is written once
        hits, n = _shortest_beat(hits, n, step, delay)
        loop = n * step
    cell = [k * step + (delay if k % 2 else 0) for k in range(n)]
    onset: list = [None] * n
    level: list = [None] * n
    for h in sorted(hits, key=lambda h: h.start):
        for k in range(n):
            if cell[k] >= h.start - 1e-9:
                onset[k], level[k] = h.start, h.amp
    u = _clock(loop, offset)
    if delay:
        pair = f"\\operatorname{{mod}}\\left({u},{_fmt(2 * step)}\\right)"
        pairs = u if 2 * step == 1 else f"\\frac{{{u}}}{{{_fmt(2 * step)}}}"
        idx = (f"2\\operatorname{{floor}}\\left({pairs}\\right)"
               f"+\\left\\{{{pair}\\ge {_fmt(step + delay)}:2,1\\right\\}}")
    else:
        idx = _index(u, step)
    hx = f"h_{{{name}}}\\left(x\\right)"
    fade = f"\\max\\left(0,1-\\frac{{{hx}}}{{{_fmt(ln)}}}\\right)"
    if loop and len(hits) == 1 and hits[0].start == 0:
        # one hit per bar: h is just the clock, like the clip's h = frac(x/2)
        data = [f"{hx}={u}"]
        amp = fade if hits[0].amp == 1 else f"{_fmt(hits[0].amp)}{fade}"
    else:
        data = [f"O_{{{name}}}={_list(onset)}"]
        levels = {h.amp for h in hits}
        if len(levels) == 1:  # every hit equally loud: no loudness list
            (lv,) = levels
            amp = fade if lv == 1 else f"{_fmt(lv)}{fade}"
        else:
            data.append(f"A_{{{name}}}={_list(level)}")
            amp = f"A_{{{name}}}\\left[{idx}\\right]{fade}"
        data.append(f"{hx}={u}-O_{{{name}}}\\left[{idx}\\right]")
    coef = "" if top == 1 else _fmt(top)  # e^(...) rather than 1e^(...)
    body = f"{_fmt(bottom)}+{coef}e^{{-{_fmt(decay)}{hx}}}" if top and decay else _fmt(bottom + top)
    pitch = f"\\left\\{{{hx}<{_fmt(ln)}:{body}\\right\\}}"
    return pitch, amp, data


def _tracks_for_voice(v: dict, base_hz: float, song_key=None) -> list[Track]:
    name, color = v["name"], v.get("color", "#f5a623")
    step = float(v.get("step", 1))
    offset = float(v.get("offset", 0))
    key = parse_key(v["key"]) if "key" in v else song_key
    glide = float(v.get("glide", 0))
    env = v.get("env")
    env_dict = resolve_preset(env, ENVELOPES, "envelope") if env is not None else None

    if "latex" in v:
        amp = env if isinstance(env, str) and env not in ENVELOPES else None
        return [Track(name, name, v["latex"], amp, color)]

    if "shepard" in v:
        return _shepard_tracks(v, offset)

    if "hits" in v:
        swing = float(v.get("swing", 0.5))
        hits, length = parse_hits(v["hits"], step, swing)
        loop = v.get("loop", length)
        drum = dict(resolve_preset(v.get("drum", "kick"), DRUMS, "drum"))
        for k in ("top", "bottom", "decay", "len"):
            drum.setdefault(k, DRUMS["kick"][k])
        pitch, amp, data = _drum_as_list(name, hits, loop, offset, step, drum, (swing - 0.5) * 2 * step)
        return [Track(name, name, pitch, amp, color, data=data)]

    if "seq" in v:
        notes, length = parse_seq(v["seq"], step, base_hz, key)
        loop = v.get("loop", length)
    else:
        notes = parse_notes(v["notes"], base_hz, key)
        loop = v.get("loop")

    if "arp" in v:
        notes = arpeggiate(notes, v["arp"], float(v.get("arp_step", 0.5)))
    width = max(len(n.pitches) for n in notes)
    u = _clock(loop, offset)
    tracks = []
    for i in range(width):
        evs = [(n.start, n.end, n.pitches[i], n.amp) for n in notes if len(n.pitches) > i]
        tname = name if width == 1 else f"{name}{i + 1}"
        custom = isinstance(env, str) and env not in ENVELOPES  # env given as raw LaTeX
        as_list = _melody_as_list(tname, evs, loop, offset, glide, None if custom else env_dict)
        if as_list:
            pitch, amp, data = as_list
        else:
            pitch, data, amp = _melody_latex(evs, u, glide), [], None
            if env_dict or any(e[3] != 1 for e in evs):
                amp = _melody_env_latex(evs, u, env_dict or {})
        if custom:
            amp = env
        tracks.append(Track(tname, name, pitch, amp, color, share=1 / width, data=data))
    return tracks


def _shepard_tracks(v: dict, offset: float) -> list[Track]:
    """Endless glissando: `layers` sines a fixed interval apart, each fading
    in at the bottom and out at the top, so the whole seems to rise forever."""
    cfg = {"period": 8, "layers": 4, "low": -2, "span": 4, "direction": "up", **v["shepard"]}
    n = int(cfg["layers"])
    if n < 2 or float(cfg["period"]) <= 0 or float(cfg["span"]) <= 0:
        raise SongError(f"voice '{v['name']}': shepard needs layers >= 2 and positive period/span")
    if cfg["direction"] not in ("up", "down"):
        raise SongError(f"voice '{v['name']}': shepard direction must be 'up' or 'down'")
    sign = "" if cfg["direction"] == "up" else "-"
    x = f"\\left(x-{_fmt(offset)}\\right)" if offset else "x"
    tracks = []
    for k in range(n):
        phase = (f"\\operatorname{{mod}}\\left({sign}\\frac{{{x}}}{{{_fmt(cfg['period'])}}}"
                 f"+{_fmt(k / n)},1\\right)")
        pitch = f"{_fmt(cfg['low'])}+{_fmt(cfg['span'])}{phase}"
        amp = f"\\sin\\left(\\pi{phase}\\right)^{{2}}"
        tracks.append(Track(f"{v['name']}{k + 1}", v["name"], pitch, amp,
                            v.get("color", "#f5a623"), share=2 / n))
    return tracks


def _sections(song: dict) -> dict:
    out = {}
    for s in song.get("sections", []):
        if isinstance(s, list):
            s = {"name": s[0], "start": s[1], "end": s[2]}
        n = s.get("name", "")
        if "start" not in s or "end" not in s:
            raise SongError(f"section '{n}' needs 'start' and 'end'")
        if not n or n in out:
            raise SongError(f"section names must be unique and non-empty ('{n}')")
        if float(s["end"]) <= float(s["start"]):
            raise SongError(f"section '{n}' ends before it starts")
        out[n] = (float(s["start"]), float(s["end"]))
    return out


def validate(song: dict) -> None:
    for key in ("title", "voices"):
        if key not in song:
            raise SongError(f"song is missing '{key}'")
    _check_keys(song, SONG_KEYS, "song")
    if song.get("curves", "one") not in ("one", "voice"):
        raise SongError(f"'curves' must be 'one' (the clip: one line) or 'voice' (a coloured line each), "
                        f"got {song['curves']!r}")
    for key in ("background", "grid"):
        if key in song and not COLOR_RE.match(str(song[key])):
            raise SongError(f"'{key}' must be a colour like #16120d, got {song[key]!r}")
    for key in ("window", "bpm", "time_scale", "length", "bar"):
        if key in song and not (_is_num(song[key]) and song[key] > 0):
            raise SongError(f"'{key}' must be a positive number, got {song[key]!r}")
    if song.get("note", "settings") not in ("top", "settings"):
        raise SongError(f"'note' must be 'top' or 'settings', got {song['note']!r}")
    helpers = song.get("helpers", {})
    for name in helpers:
        if len(name) != 1 or not name.isalpha() or name in RESERVED_HELPERS:
            raise SongError(
                f"helper '{name}' must be a single letter not in {sorted(RESERVED_HELPERS)}"
            )
    if not isinstance(song["voices"], list) or not song["voices"]:
        raise SongError("'voices' must be a non-empty list")
    seen = set()
    for v in song["voices"]:
        if not isinstance(v, dict):
            raise SongError(f"each voice must be an object, got {v!r}")
        name = v.get("name", "")
        _check_keys(v, VOICE_KEYS, f"voice '{name}'")
        if not NAME_RE.match(name):
            raise SongError(f"voice name '{name}' must be alphanumeric, starting with a letter")
        if name in seen:
            raise SongError(f"duplicate voice name '{name}'")
        seen.add(name)
        if sum(k in v for k in KINDS) != 1:
            raise SongError(f"voice '{name}' needs exactly one of {', '.join(KINDS)}")
        _check_pairs(v, "vibrato", name, single=True)
        _check_pairs(v, "dynamics", name)
        if "gain" in v and not (_is_num(v["gain"]) and 0 <= v["gain"] <= 1):
            raise SongError(f"voice '{name}': gain must be a number from 0 to 1, got {v['gain']!r}")
        if "muted" in v and not isinstance(v["muted"], bool):
            raise SongError(f"voice '{name}': muted must be true or false, got {v['muted']!r}")
        if "color" in v and not COLOR_RE.match(str(v["color"])):
            raise SongError(f"voice '{name}': color must look like #c47f1a, got {v['color']!r}")


def _is_num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _check_pairs(v: dict, key: str, name: str, single: bool = False) -> None:
    """vibrato = [a, b]; dynamics = [[a, b], ...] — numbers only."""
    if key not in v or v[key] is None:
        return
    val = v[key]
    pairs = [val] if single else val
    shape = "[rate, depth]" if single else "[[beat, level], ...]"
    ok = isinstance(pairs, list) and pairs and all(
        isinstance(p, list) and len(p) == 2 and all(_is_num(x) for x in p) for p in pairs)
    if not ok:
        raise SongError(f"voice '{name}': '{key}' must look like {shape}, got {val!r}")


class _Ids:
    def __init__(self):
        self.n = 0

    def __call__(self) -> str:
        self.n += 1
        return str(self.n)


def build_state(song: dict) -> dict:
    """Song -> Desmos state, laid out like the @measure_plan clip.

    On top, only the music: the playhead t, the song's helpers, one short line
    per voice, one y = [...] line that draws every curve and one tone() line
    that plays them all. Everything else (tempo, mix, note lists, envelopes)
    sits in a single collapsed "settings" folder at the bottom.
    """
    validate(song)
    base_hz = base_frequency(song)
    sections = _sections(song)
    length = song.get("length") or (max(e for _, e in sections.values()) if sections else None)
    speed = song.get("time_scale") or (song["bpm"] / 60 if "bpm" in song else 1)

    voices = song["voices"]
    song_key = parse_key(song["key"]) if "key" in song else None
    tracks_by_voice = [(v, _tracks_for_voice(v, base_hz, song_key)) for v in voices]
    all_names = [t.name for _, ts in tracks_by_voice for t in ts]
    if len(all_names) != len(set(all_names)):
        raise SongError(f"voice names collide after chord expansion: {all_names}")

    nid = _Ids()
    top: list[dict] = []
    settings: list[dict] = []
    fid = "settings"

    def expr(latex: str, where: list, **extra) -> None:
        e = {"type": "expression", "id": nid(), "latex": latex}
        if where is settings:
            e["folderId"] = fid
        e.update(extra)
        where.append(e)

    window = song.get("window", 8)
    color = voices[0].get("color", "#c47f1a")

    # --- On top: the music ----------------------------------------------
    expr("t=0", top, slider={"hardMin": True, "min": "0", "max": _fmt(length or 64)})
    top[-1]["id"] = PLAYHEAD_ID
    for name, latex in song.get("helpers", {}).items():
        expr(f"{name}\\left(x\\right)={latex}", top, hidden=True)

    curves, dots, freqs, mults, gains = [], [], [], [], []
    timbre_lists: set = set()

    def lst(items: list[str]) -> str:
        return "\\left[" + ",".join(items) + "\\right]"

    for v, tracks in tracks_by_voice:
        n = v["name"]
        gate = _section_gate(v, sections)
        if gate and length and len(gate) == 1 and gate[0][0] <= 0 and gate[0][1] >= length:
            gate = None  # plays in every section: no condition needed
        vib = v.get("vibrato")
        if v.get("dynamics"):
            expr(f"d_{{{n}}}\\left(x\\right)={_dynamics_latex(v['dynamics'])}", settings, hidden=True)
        for tr in tracks:
            for d in tr.data:
                expr(d, settings, hidden=True)
            body = tr.pitch
            if v.get("transpose"):
                body = _plus(body, _octaves(float(v["transpose"])))
            if vib:
                rate, depth = vib
                body = f"{body}+{_frac(depth)}\\sin\\left({_fmt(2 * rate)}\\pi x\\right)"
            if gate and len(gate) == 1:
                (a, b), = gate
                body = _piecewise([f"{_cond('x', a, b)}:{body}"])
            elif gate:
                expr(f"p_{{{tr.name}}}\\left(x\\right)={body}", settings, hidden=True)
                body = _piecewise([f"{_cond('x', a, b)}:p_{{{tr.name}}}\\left(x\\right)" for a, b in gate])
            expr(f"v_{{{tr.name}}}\\left(x\\right)={body}", top, hidden=True)
            if tr.amp:
                expr(f"a_{{{tr.name}}}\\left(x\\right)={tr.amp}", settings, hidden=True)
            if not v.get("muted"):  # a muted voice stays defined but isn't drawn
                curves.append((n, tr.color, f"v_{{{tr.name}}}\\left(x+t\\right)"))
                dots.append((n, tr.color, f"v_{{{tr.name}}}\\left(t\\right)"))
            # One entry per track in each of F, K and G. A voice with several
            # harmonics gets its lists in settings: H (multiples), W (weights)
            # and C (pitch offsets, for detune), shared by its chord tracks.
            parts = _partials(v)
            f = f"v_{{{tr.name}}}\\left(x\\right)"
            gain = [f"g_{{{n}}}"]
            if tr.amp:
                gain.append(f"a_{{{tr.name}}}\\left(x\\right)")
            if v.get("dynamics"):
                gain.append(f"d_{{{n}}}\\left(x\\right)")
            if len(parts) == 1:
                (mult, cents, weight), = parts
                freqs.append(f"{f}+{_fmt(cents / 1200)}" if cents else f)
                mults.append(str(mult))
                weight *= tr.share
                if abs(weight - 1) > 1e-9:
                    gain.insert(0, _fmt(round(weight, 4)))
            else:
                if n not in timbre_lists:
                    timbre_lists.add(n)
                    expr(f"H_{{{n}}}={lst([str(m) for m, _, _ in parts])}", settings)
                    expr(f"W_{{{n}}}={lst([_fmt(round(w * tr.share, 4)) for _, _, w in parts])}", settings)
                    expr(f"C_{{{n}}}={lst([_fmt(c / 1200) for _, c, _ in parts])}", settings)
                freqs.append(f"{f}+C_{{{n}}}")
                mults.append(f"H_{{{n}}}")
                gain.insert(0, f"W_{{{n}}}")
            gains.append("\\cdot ".join(gain))

    def joined(items: list[str]) -> str:
        """join(...) when some voice has harmonic lists, else a plain [ ... ]."""
        if timbre_lists and len(items) == 1:
            return items[0]  # Desmos' join() needs at least two arguments
        if timbre_lists:
            return "\\operatorname{join}\\left(" + ",".join(items) + "\\right)"
        return lst(items)

    def one(items: list[str]) -> str:
        return items[0] if len(items) == 1 else lst(items)

    if song.get("curves", "one") == "voice":  # one coloured line per voice
        groups = {}
        for n, c, latex in curves:
            groups.setdefault(n, (c, []))[1].append(latex)
        for c, items in groups.values():
            expr(f"y={one(items)}\\left\\{{-L<x<0\\right\\}}", top, color=c, lineWidth="3")
    else:  # the clip: every curve from one line
        expr(f"y={lst([c for _, _, c in curves])}\\left\\{{-L<x<0\\right\\}}", top,
             color=color, lineWidth="3")
    expr("\\operatorname{tone}\\left(B\\cdot2^{F\\left(t\\right)}\\cdot K,G\\left(t\\right)\\right)", top)

    # --- Settings: tempo, mix and the plumbing behind the lines above -----
    plan = ""
    if sections:
        plan = "\nSections: " + " → ".join(f"{s} ({_fmt(a)}–{_fmt(b)})" for s, (a, b) in sections.items())
    note = {"type": "text", "id": nid(),
            "text": f"{song['title']}\n{song.get('description', '')}{plan}\n"
                    "Press ▶ on the ticker, then click the speaker icon above the list "
                    "to unmute (Desmos starts muted)."}
    if song.get("note", "settings") == "top":  # tutorials: the explanation comes first
        top.insert(0, note)
        head = []
    else:
        head = [note]
    expr(f"B={_fmt(round(base_hz, 4))}", head,
         slider={"hardMin": True, "hardMax": True, "min": "55", "max": "880"})
    expr(f"S={_fmt(round(speed, 4))}", head,
         slider={"hardMin": True, "min": "0.25", "max": _fmt(max(4, round(speed * 2, 2))), "step": "0.05"})
    expr(f"L={_fmt(window)}", head, slider={"hardMin": True, "min": "1", "max": "32"})
    for v in voices:
        expr(f"g_{{{v['name']}}}={0 if v.get('muted') else _fmt(v.get('gain', 0.3))}", head,
             slider={"hardMin": True, "hardMax": True, "min": "0", "max": "1", "step": "0.01"})
    for e in head:
        e["folderId"] = fid
    settings[:0] = head
    expr(f"F\\left(x\\right)={joined(freqs)}", settings, hidden=True)
    expr(f"K={joined(mults)}", settings)
    expr(f"G\\left(x\\right)={joined(gains)}", settings, hidden=True)
    if song.get("curves", "one") == "voice":
        groups = {}
        for n, c, latex in dots:
            groups.setdefault(n, (c, []))[1].append(latex)
        for c, items in groups.values():
            expr(f"\\left(0,{one(items)}\\right)", settings, color=c, pointSize="12")
    else:
        expr(f"\\left(0,{lst([d for _, _, d in dots])}\\right)", settings, color=color, pointSize="12")
    # The grid, drawn by hand so it can take the song's colour. The beat lines
    # scroll with the music, like the curves.
    grid = theme(song)["grid"]
    expr("x=\\left[-L...1\\right]-\\operatorname{mod}\\left(t,1\\right)", settings,
         color=grid, lineWidth="1", lineOpacity="0.18")
    expr("y=\\frac{\\left[-7...8\\right]-0.5}{2}", settings, color=grid, lineWidth="1", lineOpacity="0.15")
    expr("y=\\left[-4...4\\right]", settings, color=grid, lineWidth="1.5", lineOpacity="0.4")
    bar = _fmt(song.get("bar", 4))  # a faint band on every other bar
    expr(f"\\operatorname{{mod}}\\left(x+t,2\\cdot {bar}\\right)<{bar}", settings,
         color=grid, fillOpacity="0.07", lineOpacity="0")
    expr("x=0", settings, color=grid, lineStyle="DASHED", lineOpacity="0.6")
    for sname, (a, _) in sections.items():
        expr(f"\\left({_fmt(a)}-t,2.6\\right)", settings, color=grid, label=sname,
             showLabel=True, pointSize="6")

    folder = {"type": "folder", "id": fid, "title": "settings", "collapsed": True}
    step = _fmt(TICK_MS / 1000)
    handler = (f"t\\to\\operatorname{{mod}}\\left(t+{step}S,{_fmt(length)}\\right)"
               if length else f"t\\to t+{step}S")
    return {
        "version": 11,
        "randomSeed": "desmos-music",
        "graph": {
            "viewport": {"xmin": -window - 0.5, "xmax": 1.5, "ymin": -3, "ymax": 3},
            "showGrid": False,
            "squareAxes": False,
        },
        "expressions": {
            "list": top + [folder] + settings,
            "ticker": {
                "handlerLatex": handler,
                "minStepLatex": str(TICK_MS),
                "open": True,
                "playing": False,
            },
        },
    }


def theme(song: dict) -> dict:
    """Colours for the graph paper (Desmos' backgroundColor and textColor)."""
    return {"background": song.get("background", BACKGROUND), "grid": song.get("grid", GRID)}


def mix(a: str, b: str, amount: float) -> str:
    """Blend two #rrggbb colours: 0 gives a, 1 gives b."""
    ca, cb = (int(a[i:i + 2], 16) for i in (1, 3, 5)), (int(b[i:i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{round(x + (y - x) * amount):02x}" for x, y in zip(ca, cb))


def paper(song: dict) -> dict:
    """theme() as Desmos calculator settings. Axis numbers are the grid colour,
    lightened so they stay readable on the dark paper."""
    th = theme(song)
    return {"backgroundColor": th["background"], "textColor": mix(th["grid"], "#ffffff", 0.45)}


def tone_count(song: dict) -> int:

    """How many oscillators the tone() list asks Desmos for."""
    base_hz = base_frequency(song)
    song_key = parse_key(song["key"]) if "key" in song else None
    return sum(len(_tracks_for_voice(v, base_hz, song_key)) * len(_partials(v)) for v in song["voices"])


def load_song(song_path: Path) -> dict:
    try:
        song = json.loads(Path(song_path).read_text())
    except json.JSONDecodeError as e:
        raise SongError(f"invalid JSON at line {e.lineno}, column {e.colno}: {e.msg}") from None
    if not isinstance(song, dict):
        raise SongError("a song file must contain a JSON object")
    return song


def build_file(song_path: Path, out_dir: Path) -> list[Path]:
    song = load_song(song_path)
    state = build_state(song)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(song_path).stem
    state_json = json.dumps(state, indent=2, ensure_ascii=False)
    json_path = out_dir / f"{stem}.json"
    json_path.write_text(state_json)
    console_path = out_dir / f"{stem}.console.js"
    console_path.write_text(
        "// Paste into the browser console on https://www.desmos.com/calculator\n"
        f"Calc.setState({json.dumps(state, ensure_ascii=False)});\n"
        f"Calc.updateSettings({json.dumps(paper(song))});\n"

    )
    return [json_path, console_path]
