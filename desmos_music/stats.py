"""Static facts about a song: duration, tone count, pitch/frequency ranges."""

from __future__ import annotations

from .build import _partials, _sections, build_state, tone_count
from .music import (
    DRUMS,
    arpeggiate,
    base_frequency,
    parse_hits,
    parse_key,
    parse_notes,
    parse_seq,
    resolve_preset,
)


def _kind(v: dict) -> str:
    return next(k for k in ("latex", "notes", "seq", "hits", "shepard") if k in v)


def _range(v: dict, base_hz: float, song_key) -> tuple[float, float] | None:
    """Pitch range in semitones vs B, or None when it can't be known statically."""
    key = parse_key(v["key"]) if "key" in v else song_key
    kind = _kind(v)
    if kind in ("seq", "notes"):
        if kind == "seq":
            notes, _ = parse_seq(v["seq"], float(v.get("step", 1)), base_hz, key)
        else:
            notes = parse_notes(v["notes"], base_hz, key)
        if "arp" in v:
            notes = arpeggiate(notes, v["arp"], float(v.get("arp_step", 0.5)))
        ps = [p for n in notes for p in n.pitches]
        lo, hi = min(ps), max(ps)
    elif kind == "hits":
        d = dict(DRUMS["kick"])
        d.update(resolve_preset(v.get("drum", "kick"), DRUMS, "drum"))
        parse_hits(v["hits"], float(v.get("step", 1)))
        ends = (12 * d["bottom"], 12 * (d["bottom"] + d["top"]))
        lo, hi = min(ends), max(ends)
    elif kind == "shepard":
        cfg = {"low": -2, "span": 4, **v["shepard"]}
        lo, hi = 12 * cfg["low"], 12 * (cfg["low"] + cfg["span"])
    else:
        try:
            lo = hi = 12 * float(v["latex"])
        except ValueError:
            return None
    t = float(v.get("transpose", 0))
    vib = float(v["vibrato"][1]) if v.get("vibrato") else 0
    return lo + t - vib, hi + t + vib


def _gain_by_section(song: dict, sections: dict) -> dict:
    """Section name -> gains of the unmuted voices playing in it ('' = no sections)."""
    out = {}
    for name in sections or [""]:
        out[name] = []
        for v in song["voices"]:
            ins = v.get("in")
            ins = [ins] if isinstance(ins, str) else ins
            if not v.get("muted") and (ins is None or name in ins):
                out[name].append(float(v.get("gain", 0.3)))
    return out


def _loop_length(v: dict, base_hz: float) -> float | None:
    if "loop" in v:
        return float(v["loop"]) or None
    step = float(v.get("step", 1))
    if "seq" in v:
        return parse_seq(v["seq"], step, base_hz, parse_key("C4"))[1]
    if "hits" in v:
        return parse_hits(v["hits"], step)[1]
    return None


def song_stats(song: dict) -> dict:
    state = build_state(song)  # validates
    base_hz = base_frequency(song)
    sections = _sections(song)
    length = song.get("length") or (max(e for _, e in sections.values()) if sections else None)
    speed = song.get("time_scale") or (song["bpm"] / 60 if "bpm" in song else 1)
    song_key = parse_key(song["key"]) if "key" in song else None
    voices = []
    for v in song["voices"]:
        rng = _range(v, base_hz, song_key)
        parts = _partials(v)
        hz = None
        if rng:
            top_mult = max(m * 2 ** (c / 1200) for m, c, _ in parts)
            hz = (base_hz * 2 ** (rng[0] / 12), base_hz * 2 ** (rng[1] / 12) * top_mult)
        voices.append({
            "name": v["name"], "kind": _kind(v), "gain": float(v.get("gain", 0.3)),
            "semitones": rng, "hz": hz,
        })
    return {
        "title": song["title"],
        "base_hz": base_hz,
        "length_beats": length,
        "seconds": length / speed if length else None,
        "tones": tone_count(song),
        "expressions": len(state["expressions"]["list"]),
        "top_lines": sum(1 for e in state["expressions"]["list"] if "folderId" not in e and e["type"] != "folder"),
        "voices": voices,
        "sections": [{"name": n, "start": a, "end": b} for n, (a, b) in sections.items()],
    }


MAX_TONES = 32
MAX_GAIN = 1.8
MAX_LINE = 120  # characters of plain text; the clip's lines are all far shorter
MIN_CONTRAST = 3.0  # WCAG's floor for graphics; below it a curve fades into the paper


def contrast(a: str, b: str) -> float:
    """WCAG contrast ratio between two #rrggbb colours (1 to 21)."""
    def lum(c: str) -> float:
        ch = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in ch)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def lint(song: dict) -> list[str]:
    """Warnings about things that build fine but will probably sound wrong."""
    st = song_stats(song)
    warns = []
    for v in st["voices"]:
        if v["hz"] and (v["hz"][0] < 20 or v["hz"][1] > 20000):
            warns.append(f"voice '{v['name']}' reaches {v['hz'][0]:.0f}–{v['hz'][1]:.0f} Hz; "
                         "Desmos tone() only plays 20–20000 Hz")
    sections = _sections(song)
    for name, gains in _gain_by_section(song, sections).items():
        loud = sum(gains)
        if loud > MAX_GAIN:
            where = f"in section '{name}'" if name else "with everything playing"
            warns.append(f"unmuted voice gains add up to {loud:.2f} {where}; above {MAX_GAIN} it may clip")
    for v in song["voices"]:
        loop = _loop_length(v, st["base_hz"])
        names = v.get("in", [])
        names = [names] if isinstance(names, str) else names
        playing_until = {sections[n][1] for n in names}
        for name in names:
            start = sections[name][0]
            if any(abs(start - end) < 1e-9 for end in playing_until):
                continue  # carries straight on from the previous section
            into = (start - float(v.get("offset", 0))) % loop if loop else 0
            if 1e-9 < into < loop - 1e-9:
                warns.append(f"voice '{v['name']}' enters section '{name}' {into:g} beats into its "
                             f"{loop:g}-beat phrase; set \"offset\": {start:g} to start it from the top")
    helpers = song.get("helpers", {})
    used_in = [v.get("latex", "") + str(v.get("env", "")) for v in song["voices"]] + list(helpers.values())
    for name, own in helpers.items():
        call = f"{name}\\left("
        if not any(call in text for text in used_in if text is not own):
            warns.append(f"helper '{name}' is never used")
    from .build import theme
    from .pretty import latex_to_text
    paper = theme(song)["background"]
    for e in build_state(song)["expressions"]["list"]:
        if "folderId" not in e and e.get("latex", "").startswith("y="):
            ratio = contrast(e["color"], paper)
            if ratio < MIN_CONTRAST:
                warns.append(f"curve colour {e['color']} is hard to see on the background {paper} "
                             f"(contrast {ratio:.1f}, aim for {MIN_CONTRAST:g}+); pick a lighter colour")
        latex = e.get("latex", "")
        if "folderId" not in e and latex.startswith("v_"):
            text = latex_to_text(latex)
            if len(text) > MAX_LINE:
                name = text.split("(")[0]
                warns.append(f"{name} is {len(text)} characters long; move parts of it into a "
                             "helper to keep the graph readable like the clip")
    if st["tones"] > MAX_TONES:
        warns.append(f"{st['tones']} tones in tone(); above ~{MAX_TONES} playback may stutter "
                     "(use simpler timbres or fewer voices)")
    return warns
