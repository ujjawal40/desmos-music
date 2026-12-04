import json

import pytest
from conftest import ROOT, latexes
from conftest import load_song as load
from conftest import one_voice as song

from desmos_music.build import SongError, build_state, notes_to_latex


def get(ls, prefix):
    return next(l for l in ls if l.startswith(prefix))


def test_dune_builds():
    state = build_state(load("dune_one.json"))
    latex = latexes(state)
    assert get(latex, "v_{kick}").endswith("1.5e^{-14h\\left(x\\right)}-2.1\\right\\}")
    assert sum("\\operatorname{tone}" in l for l in latex) == 1
    assert get(latex, "K=") == "K=\\left[1,1,1,1,1,1\\right]"
    assert state["expressions"]["ticker"]["handlerLatex"].startswith("t\\to")


def test_ids_unique():
    state = build_state(load("dune_one.json"))
    ids = [e["id"] for e in state["expressions"]["list"]]
    assert len(ids) == len(set(ids))


def test_notes_latex():
    out = notes_to_latex([[0, 1, 0], [1, 1, 7]], loop=2)
    assert "\\frac{7}{12}" in out and "\\operatorname{mod}" in out


def test_rejects_duplicate_voice():
    with pytest.raises(SongError):
        build_state({"title": "x", "voices": [{"name": "a", "latex": "0"}, {"name": "a", "latex": "1"}]})


def test_rejects_bad_helper():
    with pytest.raises(SongError):
        build_state({"title": "x", "helpers": {"t": "0"}, "voices": [{"name": "a", "latex": "0"}]})


# --- generator features --------------------------------------------------------

def test_chord_splits_into_voices_and_shares_gain():
    ls = latexes(build_state(song(seq="A3+C4+E4:4")))
    assert any(l.startswith("v_{a1}") for l in ls) and any(l.startswith("v_{a3}") for l in ls)
    assert get(ls, "G\\left(x\\right)").count("0.3333\\cdot g_{a}") == 3  # sine: no lists
    assert not any(l.startswith("m_{") for l in ls)  # no mute sliders any more


def test_timbre_adds_partials():
    ls = latexes(build_state(song(latex="0", timbre="organ")))
    assert get(ls, "H_{a}") == "H_{a}=\\left[1,2,4\\right]"
    assert get(ls, "K=") == "K=H_{a}"  # join() needs two arguments, so one voice is used as is
    assert get(ls, "F\\left(x\\right)") == "F\\left(x\\right)=v_{a}\\left(x\\right)+C_{a}"
    two = song(latex="0", timbre="organ")
    two["voices"].append({"name": "b", "latex": "1"})
    assert get(latexes(build_state(two)), "K=") == "K=\\operatorname{join}\\left(H_{a},1\\right)"


def test_envelope_and_dynamics_in_gain():
    ls = latexes(build_state(song(seq="A3 C4", env="pluck", dynamics=[[0, 0], [4, 1]])))
    assert any(l.startswith("a_{a}") and "\\min" in l for l in ls)
    assert any(l.startswith("d_{a}") for l in ls)
    gain = get(ls, "G\\left(x\\right)")
    assert "a_{a}\\left(x\\right)" in gain and "d_{a}\\left(x\\right)" in gain


def test_sections_gate_voice_and_loop_ticker():
    s = song(seq="A3", **{"in": "b"})
    s["sections"] = [["a", 0, 8], ["b", 8, 16]]
    state = build_state(s)
    ls = latexes(state)
    assert "8\\le x<16" in get(ls, "v_{a}")
    assert not any(l.startswith("p_{a}") for l in ls)  # one span: written inline
    assert "mod" in state["expressions"]["ticker"]["handlerLatex"]
    with pytest.raises(SongError):
        build_state({**s, "voices": [{"name": "a", "seq": "A3", "in": "nope"}]})


def test_drums_read_time_since_last_hit_from_a_list():
    ls = latexes(build_state(song(hits="X.x.", step=0.25, drum="taiko")))
    assert get(ls, "O_{a}") == "O_{a}=\\left[0,0,0.5,0.5\\right]"
    assert get(ls, "A_{a}") == "A_{a}=\\left[1,1,0.6,0.6\\right]"
    assert get(ls, "v_{a}").startswith("v_{a}\\left(x\\right)=\\left\\{h_{a}\\left(x\\right)<")


def test_swung_drum_cells_start_on_the_late_hits():
    ls = latexes(build_state(song(hits="XxX.", step=0.5, swing=0.6)))
    assert get(ls, "O_{a}") == "O_{a}=\\left[0,0.6,1,1\\right]"
    assert "\\ge 0.6:2,1" in get(ls, "h_{a}")


def test_glide_and_offset():
    ls = latexes(build_state(song(seq="A3 E4", glide=0.2, offset=4)))
    assert "b_{a}" in get(ls, "v_{a}") and "D_{a}" in get(ls, "v_{a}")
    assert get(ls, "D_{a}") == "D_{a}=\\left[0,-7\\right]"
    assert "x-4" in get(ls, "i_{a}")


def test_no_backslash_command_mashups():
    import re
    for f in sorted((ROOT / "songs").glob("*.json")):
        for l in latexes(build_state(json.loads(f.read_text()))):
            assert not re.search(r"\\cdot[a-zA-Z]", l), l


@pytest.mark.parametrize("name", [p.name for p in sorted((ROOT / "songs").glob("*.json"))])
def test_every_song_builds(name):
    state = build_state(load(name))
    ids = [e["id"] for e in state["expressions"]["list"]]
    assert len(ids) == len(set(ids))


def test_section_missing_end_is_a_song_error():
    s = song(seq="A3")
    s["sections"] = [{"name": "a", "start": 0}]
    with pytest.raises(SongError, match="needs 'start' and 'end'"):
        build_state(s)


def test_voices_must_be_a_list_of_objects():
    with pytest.raises(SongError, match="list"):
        build_state({"title": "x", "voices": {"a": 1}})
    with pytest.raises(SongError, match="object"):
        build_state({"title": "x", "voices": ["A3"]})


def test_unknown_voice_key_suggests_fix():
    with pytest.raises(SongError, match="did you mean 'timbre'"):
        build_state(song(latex="0", timber="organ"))


def test_unknown_song_key_suggests_fix():
    s = song(latex="0")
    s["bmp"] = 90
    with pytest.raises(SongError, match="did you mean 'bpm'"):
        build_state(s)


def test_song_key_enables_degrees_and_voice_key_overrides():
    s = song(seq="^1 ^3")
    s["key"] = "A3 minor"
    assert get(latexes(build_state(s)), "P_{a}") == "P_{a}=\\left[0,3\\right]"
    s["voices"][0]["key"] = "A3 major"
    assert get(latexes(build_state(s)), "P_{a}") == "P_{a}=\\left[0,4\\right]"


def test_transpose_shifts_any_voice_kind():
    for kind in ({"latex": "0"}, {"seq": "A3"}, {"hits": "x"}):
        v = next(l for l in latexes(build_state(song(transpose=-12, **kind))) if l.startswith("v_{a}"))
        assert v.endswith("-1")
    v = get(latexes(build_state(song(latex="0", transpose=-5))), "v_{a}")
    assert v.endswith("0-\\frac{5}{12}")
    assert get(latexes(build_state(song(latex="0", transpose=7))), "v_{a}").endswith("0+\\frac{7}{12}")


def test_ghost_notes_get_an_amplitude_curve_even_without_env():
    ls = latexes(build_state(song(seq="A3 C4?")))
    assert get(ls, "V_{a}") == "V_{a}=\\left[1,0.5\\right]"
    assert get(ls, "a_{a}") == "a_{a}\\left(x\\right)=V_{a}\\left[i_{a}\\left(x\\right)\\right]"
    assert not any(l.startswith("S_{a}") for l in ls)  # no envelope: no note times needed


def test_arp_voice_is_monophonic():
    ls = latexes(build_state(song(seq="[A3m]:4 [F3]:4", arp="updown", arp_step=0.5)))
    assert any(l.startswith("v_{a}") for l in ls)
    assert not any(l.startswith("v_{a1}") for l in ls)


def test_shepard_tone_layers():
    ls = latexes(build_state(song(shepard={"layers": 3, "period": 6})))
    layers = [l for l in ls if l.startswith("v_{a")]
    assert len(layers) == 3 and "\\frac{x}{6}+0.333333" in layers[1]
    assert sum(l.startswith("a_{a") and "\\sin" in l for l in ls) == 3
    with pytest.raises(SongError, match="direction"):
        build_state(song(shepard={"direction": "sideways"}))


def test_playhead_has_stable_id():
    state = build_state(song(seq="A3"))
    t = next(e for e in state["expressions"]["list"] if e.get("latex") == "t=0")
    assert t["id"] == "playhead"


@pytest.mark.parametrize("bad", [{"vibrato": [3]}, {"vibrato": "fast"}, {"dynamics": [[0]]}, {"dynamics": 5}])
def test_malformed_options_are_song_errors(bad):
    with pytest.raises(SongError):
        build_state(song(seq="A3", **bad))


# --- clip-style layout --------------------------------------------------------

def test_layout_is_a_few_lines_plus_one_closed_folder():
    state = build_state(load("arrakis.json"))
    items = state["expressions"]["list"]
    top = [e for e in items if "folderId" not in e]
    folders = [e for e in items if e["type"] == "folder"]
    assert len(folders) == 1 and folders[0]["collapsed"]
    voices = len(load("arrakis.json")["voices"])
    assert len(top) == voices + 4  # t, the voices, y, tone, settings folder
    assert [e["latex"][:2] for e in top if e["type"] == "expression"][-2:] == ["y=", "\\o"]


def test_melody_is_a_list_of_semitones_with_rests():
    ls = latexes(build_state(song(seq="A3 . C4:2", step=0.5)))
    assert get(ls, "P_{a}") == "P_{a}=\\left[0,\\frac{0}{0},3,3,3,3\\right]"
    assert "\\operatorname{floor}\\left(2\\operatorname{mod}" in get(ls, "v_{a}")


def test_off_grid_notes_fall_back_to_piecewise():
    ls = latexes(build_state(song(notes=[[0, 0.1234, "A3"], [0.1234, 1, "C4"]])))
    assert "\\le x<" in get(ls, "v_{a}") and not any(l.startswith("P_{a}") for l in ls)


def test_touching_sections_merge_and_split_ones_use_a_helper():
    s = song(latex="0", **{"in": ["a", "b"]})
    s["sections"] = [["a", 0, 8], ["b", 8, 16], ["c", 16, 24]]
    assert "0\\le x<16" in get(latexes(build_state(s)), "v_{a}")
    s["voices"][0]["in"] = ["a", "c"]
    ls = latexes(build_state(s))
    assert get(ls, "p_{a}") and "16\\le x<24:p_{a}" in get(ls, "v_{a}")


def test_muted_voice_has_zero_gain():
    s = song(latex="0", muted=True)
    s["voices"].append({"name": "b", "latex": "1"})
    ls = latexes(build_state(s))
    assert "g_{a}=0" in ls
    assert "v_{a}" not in get(ls, "y=") and "v_{b}" in get(ls, "y=")  # not drawn either


def test_held_note_is_just_a_number():
    ls = latexes(build_state(song(seq="A2:4")))
    assert get(ls, "v_{a}") == "v_{a}\\left(x\\right)=-1"
    assert get(latexes(build_state(song(seq="C4:4"))), "v_{a}").endswith("\\frac{3}{12}")
    assert not any(l.startswith("P_{a}") for l in ls)


def test_repeating_phrase_is_written_once():
    ls = latexes(build_state(song(seq="A3 C4 A3 C4 A3 C4", step=0.5)))
    assert get(ls, "P_{a}") == "P_{a}=\\left[0,3\\right]"
    assert "\\operatorname{mod}\\left(x,1\\right)" in get(ls, "v_{a}")


def test_repeating_beat_is_written_once():
    ls = latexes(build_state(song(hits="X.x. X.x. X.x.", step=0.25)))
    assert get(ls, "O_{a}") == "O_{a}=\\left[0,0,0.5,0.5\\right]"
    assert "\\operatorname{mod}\\left(x,1\\right)" in get(ls, "h_{a}")


def test_one_hit_per_bar_needs_no_lists():
    ls = latexes(build_state(song(hits="X...", step=0.5)))
    assert get(ls, "h_{a}") == "h_{a}\\left(x\\right)=\\operatorname{mod}\\left(x,2\\right)"
    assert not any(l.startswith("O_{a}") for l in ls)


def test_equal_hits_need_no_loudness_list():
    ls = latexes(build_state(song(hits="x.x..x..", step=0.25)))
    assert get(ls, "O_{a}") and not any(l.startswith("A_{a}") for l in ls)
    assert get(ls, "a_{a}").startswith("a_{a}\\left(x\\right)=0.6\\max")


def test_voice_in_every_section_has_no_condition():
    s = song(latex="0", **{"in": ["a", "b"]})
    s["sections"] = [["a", 0, 8], ["b", 8, 16]]
    assert get(latexes(build_state(s)), "v_{a}") == "v_{a}\\left(x\\right)=0"


def test_curves_can_be_one_coloured_line_per_voice():
    s = {"title": "x", "base": "A3", "curves": "voice", "voices": [
        {"name": "a", "seq": "A3+C4", "color": "#111111"}, {"name": "b", "latex": "0", "color": "#222222"}]}
    lines = [e for e in build_state(s)["expressions"]["list"]
             if e.get("latex", "").startswith("y=") and "folderId" not in e]

    assert [e["color"] for e in lines] == ["#111111", "#222222"]
    assert lines[0]["latex"].startswith("y=\\left[v_{a1}") and lines[1]["latex"].startswith("y=v_{b}")
    with pytest.raises(SongError, match="curves"):
        build_state({**s, "curves": "rainbow"})


def test_note_can_sit_on_top():
    s = song(latex="0")
    items = build_state(s)["expressions"]["list"]
    assert next(e for e in items if e["type"] == "text").get("folderId") == "settings"
    s["note"] = "top"
    assert build_state(s)["expressions"]["list"][0]["type"] == "text"
    with pytest.raises(SongError, match="'note'"):
        build_state({**s, "note": "side"})


def test_color_must_be_hex():
    with pytest.raises(SongError, match="color"):
        build_state(song(latex="0", color="orange"))


@pytest.mark.parametrize("key,bad", [("window", 0), ("bpm", "fast"), ("length", -4), ("time_scale", None)])
def test_song_numbers_must_be_positive(key, bad):
    s = song(latex="0")
    s[key] = bad
    with pytest.raises(SongError, match=key):
        build_state(s)


@pytest.mark.parametrize("bad", [{"gain": 1.5}, {"gain": "loud"}, {"gain": -0.1}, {"muted": "yes"}])
def test_gain_and_muted_are_checked(bad):
    with pytest.raises(SongError, match="gain|muted"):
        build_state(song(latex="0", **bad))


def test_envelope_reads_note_times_from_lists():
    ls = latexes(build_state(song(seq="A3 C4:2 .", env="pluck")))
    assert get(ls, "S_{a}") == "S_{a}=\\left[0,1,1,\\frac{0}{0}\\right]"
    assert get(ls, "E_{a}") == "E_{a}=\\left[1,3,3,\\frac{0}{0}\\right]"
    assert "S_{a}\\left[i_{a}" in get(ls, "a_{a}") and "\\le " not in get(ls, "a_{a}")


def test_glide_longer_than_a_step_is_not_cut_short():
    ls = latexes(build_state(song(seq="A3 E4:2", step=0.25, glide=0.4)))
    assert get(ls, "D_{a}") == "D_{a}=\\left[0" + ",-7" * 8 + "\\right]"  # the whole note glides


def test_dynamics_ramps_are_written_short():
    from desmos_music.build import _dynamics_latex
    d = _dynamics_latex([[0, 0], [8, 1], [64, 1], [72, 0]])
    assert "x<8:0.125x," in d and "x<72:1-0.125\\left(x-64\\right)" in d
    assert "+-" not in d and "0+" not in d


def test_glide_ramp_lives_in_a_helper():
    ls = latexes(build_state(song(seq="A3 E4", glide=0.2)))
    assert "b_{a}\\left(x\\right)" in get(ls, "v_{a}") and "\\max" not in get(ls, "v_{a}")
    assert get(ls, "b_{a}").startswith("b_{a}\\left(x\\right)=\\max\\left(0,1-")


def test_unit_drum_drop_has_no_coefficient():
    v = get(latexes(build_state(song(hits="x.x.", step=0.5, drum="tom"))), "v_{a}")
    assert "+e^{-6h_{a}" in v and "1e^" not in v


def test_song_colours_are_checked():
    from desmos_music.build import paper
    s = song(latex="0")
    assert paper(s) == {"backgroundColor": "#16120d", "textColor": "#e1c7a2"}
    assert paper({**s, "background": "#000000"})["backgroundColor"] == "#000000"
    for key, bad in (("background", "black"), ("grid", "#fff"), ("bar", 0)):
        with pytest.raises(SongError, match=key):
            build_state({**s, key: bad})


def paper_lines(state, colour="#c89a55"):
    return [e for e in state["expressions"]["list"] if e.get("color") == colour and e.get("folderId")]


def test_beat_lines_scroll_with_the_playhead():
    lines = paper_lines(build_state(song(latex="0")))
    assert "x=\\left[-L...1\\right]-\\operatorname{mod}\\left(t,1\\right)" in [e["latex"] for e in lines]


def test_pitch_lines_every_half_octave_with_stronger_octaves():
    lines = {e["latex"]: e for e in paper_lines(build_state(song(latex="0")))}
    half, octave = lines["y=\\frac{\\left[-7...8\\right]-0.5}{2}"], lines["y=\\left[-4...4\\right]"]
    assert float(octave["lineOpacity"]) > float(half["lineOpacity"])



def test_bar_bands_follow_the_bar_length():
    lines = [e["latex"] for e in paper_lines(build_state(song(latex="0")))]
    assert "\\operatorname{mod}\\left(x+t,2\\cdot 4\\right)<4" in lines
    lines = [e["latex"] for e in paper_lines(build_state({**song(latex="0"), "bar": 3}))]
    assert "\\operatorname{mod}\\left(x+t,2\\cdot 3\\right)<3" in lines


def test_mix_blends_colours():
    from desmos_music.build import mix
    assert mix("#000000", "#ffffff", 0) == "#000000"
    assert mix("#000000", "#ffffff", 1) == "#ffffff"
    assert mix("#204060", "#ffffff", 0.5) == "#90a0b0"
