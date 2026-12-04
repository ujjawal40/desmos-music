import json

from desmos_music.__main__ import main


def test_new_scaffolds_a_buildable_song(in_tmp):
    assert main(["new", "demo"]) == 0
    song = json.loads((in_tmp / "songs" / "demo.json").read_text())
    assert song["title"] == "demo"
    assert main([]) == 0
    assert (in_tmp / "build" / "demo.json").exists()


def test_new_refuses_to_overwrite(in_tmp):
    assert main(["new", "demo"]) == 0
    assert main(["new", "demo"]) == 1


def test_build_writes_manifest_and_console_script(in_tmp):
    main(["new", "one"])
    main(["new", "two"])
    assert main([]) == 0
    index = json.loads((in_tmp / "build" / "index.json").read_text())
    assert [e["name"] for e in index] == ["one", "two"]
    js = (in_tmp / "build" / "one.console.js").read_text()
    assert js.splitlines()[1].startswith("Calc.setState(")
    assert js.splitlines()[2] == 'Calc.updateSettings({"backgroundColor": "#16120d", "textColor": "#e1c7a2"});'


def test_bad_song_exits_nonzero(in_tmp, capsys):
    (in_tmp / "songs").mkdir()
    (in_tmp / "songs" / "bad.json").write_text('{"title": "x", "voices": [{"name": "a"}]}')
    assert main([]) == 1
    assert "needs exactly one of" in capsys.readouterr().err


def test_no_songs_is_an_error(in_tmp):
    assert main([]) == 1


def test_invalid_json_reports_line(in_tmp, capsys):
    (in_tmp / "songs").mkdir()
    (in_tmp / "songs" / "bad.json").write_text('{"title": "x",\n "voices": [,]}')
    assert main([]) == 1
    assert "line 2" in capsys.readouterr().err


def test_stats_command(in_tmp, capsys):
    main(["new", "demo"])
    assert main(["stats"]) == 0
    out = capsys.readouterr().out
    assert "tones" in out and "drone" in out


def test_import_midi(in_tmp, capsys):
    from test_midi import note_track, smf
    (in_tmp / "My Tune.mid").write_bytes(smf(note_track("lead", [(0, 480, 69)])))
    assert main(["import-midi", "My Tune.mid"]) == 0
    assert (in_tmp / "songs" / "my_tune.json").exists()
    assert main(["import-midi", "My Tune.mid"]) == 1
    assert main(["import-midi", "My Tune.mid", "--force"]) == 0
    assert main([]) == 0
    (in_tmp / "junk.mid").write_bytes(b"nope")
    assert main(["import-midi", "junk.mid"]) == 1


def test_rebuild_changed_only_rebuilds_edited_songs(in_tmp):
    import os

    from desmos_music.__main__ import rebuild_changed
    main(["new", "a"])
    main(["new", "b"])
    seen = {}
    assert len(rebuild_changed(seen)) == 2
    assert rebuild_changed(seen) == []
    song = in_tmp / "songs" / "b.json"
    st = song.stat()
    os.utime(song, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))
    assert [p.name for p in rebuild_changed(seen)] == ["b.json"]


def test_manifest_lists_sections_and_length(in_tmp):
    main(["new", "demo"])
    main([])
    entry = json.loads((in_tmp / "build" / "index.json").read_text())[0]
    assert entry["length"] == 48
    assert [s["name"] for s in entry["sections"]] == ["intro", "main"]


def test_new_styles_build_and_lint_clean(in_tmp):
    from desmos_music.stats import lint
    for style in ("basic", "dune", "interstellar"):
        assert main(["new", style, "--style", style]) == 0
        song = json.loads((in_tmp / "songs" / f"{style}.json").read_text())
        assert lint(song) == [], style
    assert main([]) == 0


def test_check_detects_stale_build(in_tmp):
    main(["new", "demo"])
    assert main(["--check"]) == 1
    main([])
    assert main(["--check"]) == 0
    song = in_tmp / "songs" / "demo.json"
    song.write_text(song.read_text().replace('"bpm": 72', '"bpm": 90'))
    assert main(["--check"]) == 1


def test_stats_prints_sections(in_tmp, capsys):
    main(["new", "demo"])
    main(["stats"])
    assert "intro 0–16 → main 16–48" in capsys.readouterr().out


def test_version_matches_pyproject():
    import re

    from conftest import ROOT

    import desmos_music
    pyproject = (ROOT / "pyproject.toml").read_text()
    assert re.search(r'^version = "(.+)"', pyproject, re.M).group(1) == desmos_music.__version__


def test_explain_prints_the_lines_as_text(capsys):
    from conftest import ROOT
    assert main(["explain", str(ROOT / "songs" / "dune_one.json")]) == 0
    out = capsys.readouterr().out
    assert "h(x) = mod(x/2, 1)" in out and "tone(B·2^F(t)·K, G(t))" in out
    assert "B = 220" not in out  # settings hidden by default
    assert main(["explain", "--all", str(ROOT / "songs" / "dune_one.json")]) == 0
    assert "B = 220" in capsys.readouterr().out


def test_manifest_carries_the_description():
    from conftest import ROOT
    from desmos_music.__main__ import manifest_entry
    e = manifest_entry(ROOT / "songs" / "arrakis.json")
    assert e["description"].startswith("Original piece")
    assert set(e["paper"]) == {"backgroundColor", "textColor"}



def test_new_clip_style_is_hand_written_and_lint_clean(in_tmp):
    from desmos_music.stats import lint
    assert main(["new", "mine", "--style", "clip"]) == 0
    song = json.loads((in_tmp / "songs" / "mine.json").read_text())
    assert set(song["helpers"]) == {"h", "w"} and all("latex" in v for v in song["voices"])
    assert lint(song) == []


def test_explain_reports_a_broken_song(in_tmp, capsys):
    (in_tmp / "bad.json").write_text('{"title": "x", "voices": [{"name": "a", "latex": "0", "gain": 3}]}')
    assert main(["explain", "bad.json"]) == 1
    assert "gain must be a number from 0 to 1" in capsys.readouterr().err


def test_watch_prints_lint_warnings_for_changed_songs(in_tmp, capsys):
    from desmos_music.__main__ import rebuild_changed
    (in_tmp / "songs").mkdir()
    (in_tmp / "songs" / "low.json").write_text(
        '{"title": "x", "base": "A3", "voices": [{"name": "a", "latex": "-5"}]}')
    rebuild_changed({})
    assert "! low.json: voice 'a' reaches" in capsys.readouterr().out


def test_new_styles_come_with_their_own_paper(in_tmp):
    for style, bg in (("interstellar", "#0b111b"), ("dune", "#1a130b")):
        assert main(["new", style, "--style", style]) == 0
        assert json.loads((in_tmp / "songs" / f"{style}.json").read_text())["background"] == bg
