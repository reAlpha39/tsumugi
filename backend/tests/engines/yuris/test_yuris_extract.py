"""Yu-ris extraction: the archives and each script read with our own readers."""

import pytest

from app.engines.base import ImportFailed
from app.engines.yuris.extract import extract_scripts
from tests.helpers.ybn import build_ybn, build_ysc, story, var
from tests.helpers.ypf import build_ypf

YSC = build_ysc()  # the command list every scenario needs beside it
ENTRIES = [{"message": "こんにちは"}, {"name": "少女", "message": "「え？」"}]


def game(tmp_path, files, *, name="data.ypf", subfolder="pac"):
    g = tmp_path / "game"
    (g / subfolder).mkdir(parents=True, exist_ok=True)
    (g / "game.exe").write_bytes(b"MZ")
    build_ypf(g / subfolder / name, files)
    return g


def extract(g, excluded=frozenset(), log=None):
    return extract_scripts(g, excluded, log or (lambda _: None))


def test_extracts_each_script_with_its_entries(tmp_path):
    g = game(tmp_path, {
        "ysbin/ysc.ybn": YSC,
        "ysbin/yst00001.ybn": story(ENTRIES),
        "ysbin/yst00002.ybn": story([{"message": "二"}]),
        "ysbin/yst_list.ybn": YSC,
    })
    got = extract(g)
    # The engine files are not story: only the scenarios are extracted, and ysc is kept as the command list.
    assert sorted(got.scripts) == ["ysbin/yst00001.ybn", "ysbin/yst00002.ybn"]
    assert got.scripts["ysbin/yst00001.ybn"] == story(ENTRIES)
    assert got.entries == {"ysbin/yst00001.ybn": ENTRIES, "ysbin/yst00002.ybn": [{"message": "二"}]}
    assert got.command_list == ("ysbin/ysc.ybn", YSC)
    assert got.unreadable == []


def test_an_empty_script_has_no_entries_and_is_not_unreadable(tmp_path):
    """108 of the test game's 188 scenarios hold no WORD command: menus and config, not story."""
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": story(ENTRIES),
                        "ysbin/yst00002.ybn": story([])})
    got = extract(g)
    assert got.entries["ysbin/yst00002.ybn"] == []
    assert "ysbin/yst00002.ybn" in got.scripts
    assert got.unreadable == []


def test_a_name_in_two_archives_is_taken_from_the_later_one(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": story([{"message": "data"}])})
    build_ypf(g / "pac" / "update1.ypf", {"ysbin/yst00001.ybn": story([{"message": "update"}])})
    assert extract(g).entries == {"ysbin/yst00001.ybn": [{"message": "update"}]}


def test_update_wins_over_a_later_alphabetical_archive(tmp_path):
    """The engine loads updateN last, so a name in `zz.ypf` too must come from `update1.ypf`."""
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": story([{"message": "data"}])})
    build_ypf(g / "pac" / "update1.ypf", {"ysbin/yst00001.ybn": story([{"message": "update"}])})
    build_ypf(g / "pac" / "zz.ypf", {"ysbin/yst00001.ybn": story([{"message": "zz"}])})
    assert extract(g).entries == {"ysbin/yst00001.ybn": [{"message": "update"}]}


def test_an_archive_after_data_wins(tmp_path):
    """`data.ypf` is loaded first, so anything else overrides it, alphabetically."""
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": story([{"message": "data"}])})
    build_ypf(g / "pac" / "zz.ypf", {"ysbin/yst00001.ybn": story([{"message": "zz"}])})
    assert extract(g).entries == {"ysbin/yst00001.ybn": [{"message": "zz"}]}


@pytest.mark.parametrize("excluded", ["pac/update1.ypf", "update1.ypf", "PAC/UPDATE1.YPF"])
def test_an_excluded_archive_is_not_read(tmp_path, excluded):
    """The project's own installed patch must not be extracted as the game's script. `install_patch` records
    `pac/update1.ypf`, a relative path, so a comparison of bare basenames is what has to match it."""
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": story([{"message": "data"}])})
    build_ypf(g / "pac" / "update1.ypf", {"ysbin/yst00001.ybn": story([{"message": "ours"}])})
    got = extract(g, excluded=frozenset({excluded}))
    assert got.entries == {"ysbin/yst00001.ybn": [{"message": "data"}]}
    assert [a.name for a in got.archives] == ["data.ypf"]


def test_an_archive_that_is_not_excluded_is_read(tmp_path):
    """The passing side of the exclusion: the same slot, not ours, is the game's own update."""
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": story([{"message": "data"}])})
    build_ypf(g / "pac" / "update1.ypf", {"ysbin/yst00001.ybn": story([{"message": "theirs"}])})
    assert extract(g).entries == {"ysbin/yst00001.ybn": [{"message": "theirs"}]}


def test_archives_lists_only_those_that_held_scripts_in_read_order(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": story(ENTRIES)})
    build_ypf(g / "pac" / "cg.ypf", {"ycg/001.ycg": b"\x00" * 64})
    build_ypf(g / "pac" / "update1.ypf", {"ysbin/yst00002.ybn": story([{"message": "二"}])})
    got = extract(g)
    assert [a.name for a in got.archives] == ["data.ypf", "update1.ypf"]
    assert sorted(got.entries) == ["ysbin/yst00001.ybn", "ysbin/yst00002.ybn"]


def test_an_archive_read_is_logged_with_its_script_count(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": story(ENTRIES),
                        "ysbin/yst00002.ybn": story([])})
    lines = []
    extract(g, log=lines.append)
    assert lines == ["Read 2 scripts from data.ypf"]


@pytest.mark.parametrize("name", ["../evil.ybn", "a/../../evil.ybn", "/evil.ybn", "C:/evil.ybn",
                                  "a//b.ybn", "./x.ybn",
                                  "..\\..\\x.ybn", "a\\..\\..\\x.ybn", "..\\a/x.ybn", "\\x.ybn",
                                  "C:\\x.ybn"])  # a YPF's own separator is a backslash
def test_an_unsafe_entry_name_is_rejected(tmp_path, name):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, name: story(ENTRIES)})
    with pytest.raises(ImportFailed, match="unsafe"):
        extract(g)


def test_two_scripts_of_one_name_in_one_archive_cannot_both_be_extracted(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "a/x.ybn": story(ENTRIES), "b/x.ybn": story(ENTRIES)})
    with pytest.raises(ImportFailed, match="duplicate script name: x.ybn"):
        extract(g)


def test_a_script_with_no_values_is_read_and_empty(tmp_path):
    """Its commands cannot be decoded without a key, and there is no text to lose."""
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": story(ENTRIES),
                        "ysbin/yst00002.ybn": build_ybn([("RETURN", [])])})
    got = extract(g)
    assert got.entries["ysbin/yst00002.ybn"] == []
    assert got.unreadable == []


def test_an_unreadable_script_is_skipped_named_and_logged(tmp_path):
    """One bad script out of many must not cost the whole extraction."""
    g = game(tmp_path, {
        "ysbin/ysc.ybn": YSC,
        "ysbin/yst00001.ybn": story(ENTRIES),
        "ysbin/yst00002.ybn": story(ENTRIES)[:16],  # cut off inside the header
        "ysbin/yst00003.ybn": build_ybn([("GOSUB", []), ("LET", [var()])]),  # reads, but its entries do not
        "ysbin/yst00004.ybn": story([{"message": "三"}]),
    })
    lines = []
    got = extract(g, log=lines.append)
    assert sorted(got.scripts) == ["ysbin/yst00001.ybn", "ysbin/yst00004.ybn"]
    assert sorted(got.entries) == sorted(got.scripts)
    assert got.unreadable == ["ysbin/yst00002.ybn", "ysbin/yst00003.ybn"]
    assert "Could not read ysbin/yst00002.ybn: not a YSTB script" in lines
    assert "Could not read ysbin/yst00003.ybn: a call has no target" in lines


def test_every_script_unreadable_fails_naming_the_first(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": b"junk"})
    with pytest.raises(ImportFailed, match=r"yst00001\.ybn.*no script could be read: not a YSTB script"):
        extract(g)


def test_a_bad_command_list_fails_naming_it(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC[:2], "ysbin/yst00001.ybn": story(ENTRIES)})
    with pytest.raises(ImportFailed, match="not a command list") as e:
        extract(g)
    assert e.value.relative_path == "ysbin/ysc.ybn"


def test_a_game_without_a_command_list_fails(tmp_path):
    """Every scenario is read through ysc.ybn, so without it nothing can be extracted."""
    g = game(tmp_path, {"ysbin/yst00001.ybn": story(ENTRIES)})
    with pytest.raises(ImportFailed, match=r"no ysc\.ybn"):
        extract(g)


def test_a_game_without_scripts_fails(tmp_path):
    g = game(tmp_path, {"ycg/001.ycg": b"\x00" * 64})
    with pytest.raises(ImportFailed, match=r"no \.ybn scripts found"):
        extract(g)


def test_an_unreadable_archive_is_a_named_failure(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": story(ENTRIES)})
    broken = build_ypf(g / "pac" / "update2.ypf", {"ysbin/yst00001.ybn": story(ENTRIES)})
    broken.write_bytes(broken.read_bytes()[:40])
    with pytest.raises(ImportFailed, match="cannot read archive"):
        extract(g)


@pytest.mark.parametrize("name, data", [
    ("op.ypf", b"\x00\x00\x01\xba" + b"\x21" * 60),  # a video, as euphoria names its films
    ("._data.ypf", b"\x00\x05\x16\x07" + b"\x00" * 60),  # what macOS leaves beside a copied file
])
def test_a_ypf_that_is_no_archive_is_skipped_and_logged(tmp_path, name, data):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": story(ENTRIES)})
    (g / "pac" / name).write_bytes(data)
    lines = []
    got = extract(g, log=lines.append)
    assert got.entries == {"ysbin/yst00001.ybn": ENTRIES}
    assert [a.name for a in got.archives] == ["data.ypf"]
    assert f"Skipped {name}: it is not a YPF archive" in lines


def test_a_story_kept_in_txt_files_fails_and_says_so(tmp_path):
    """Its `.ybn` files hold only menu text, so an import of them would look finished without the story."""
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": story(ENTRIES)}, name="bn.ypf")
    build_ypf(g / "pac" / "sc.ypf", {"scenario/1_01.txt": b"text", "scenario/1_02.txt": b"text"}, version=500)
    with pytest.raises(ImportFailed) as failure:
        extract(g)
    assert failure.value.relative_path == "sc.ypf"
    assert failure.value.reason == "the story is in 2 .txt files (scenario/), which Tsumugi cannot read"


def test_a_txt_file_outside_the_scenario_folder_does_not_stop_the_import(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": story(ENTRIES)})
    build_ypf(g / "pac" / "vo.ypf", {"voice/ori/list.txt": b"text"})
    assert extract(g).entries == {"ysbin/yst00001.ybn": ENTRIES}


def test_each_archive_holding_a_script_is_read_once(tmp_path, monkeypatch):
    """A 187-script archive must be parsed once, not once per script."""
    import app.engines.yuris.extract as module

    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": story(ENTRIES),
                        "ysbin/yst00002.ybn": story(ENTRIES), "ysbin/yst00003.ybn": story(ENTRIES)})
    build_ypf(g / "pac" / "update1.ypf", {"ysbin/yst00004.ybn": story(ENTRIES), "ysbin/yst00005.ybn": story(ENTRIES)})
    build_ypf(g / "pac" / "cg.ypf", {"cg/a.png": b"png"})  # holds no script: never read whole
    reads = []
    real = module.read_ypf
    monkeypatch.setattr(module, "read_ypf", lambda archive: reads.append(archive.name) or real(archive))
    got = extract(g)
    assert sorted(got.scripts) == [f"ysbin/yst0000{n}.ybn" for n in range(1, 6)]
    assert sorted(reads) == ["data.ypf", "update1.ypf"]
