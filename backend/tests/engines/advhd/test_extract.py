"""AdvHD extraction: our reader unpacks the script archives, then one VNTextPatch call per script."""

import json
from pathlib import Path

import pytest

from app.engines.advhd.extract import extract_scripts
from app.engines.base import ImportFailed
from tests.engines.advhd.helpers import advhd_game, build_arc

FIXTURES = Path(__file__).parents[2] / "fixtures/advhd"
SCENE_A = (FIXTURES / "scene_a.ws2").read_bytes()
SCENE_B = (FIXTURES / "scene_b.ws2").read_bytes()
SCENE_C = (FIXTURES / "scene_c.ws2").read_bytes()  # accepted by cp932-1 and cp932-3, which read it differently
SCENE_D = (FIXTURES / "scene_d.ws2").read_bytes()  # accepted by utf16-2 only
SCENE_E = (FIXTURES / "scene_e.ws2").read_bytes()  # no text, accepted by utf16-1 only
SCENE_G = (FIXTURES / "scene_g.ws2").read_bytes()  # accepted by cp932-1 and utf16-1
SCENE_H = (FIXTURES / "scene_h.ws2").read_bytes()  # cp932-1 and cp932-3; the first reads 3 entries, the second 2
SCENE_I = (FIXTURES / "scene_i.ws2").read_bytes()  # accepted by utf16-1 and utf16-2
EMPTY = b"\x16\x00\x00\x64EMPTY"
BROKEN = b"\x00\x01not a script"
ENTRIES_A = json.loads((FIXTURES / "scene_a.json").read_text(encoding="utf-8"))
ENTRIES_C3 = json.loads((FIXTURES / "scene_c.json").read_text(encoding="utf-8"))
ENTRIES_G = json.loads((FIXTURES / "scene_g.json").read_text(encoding="utf-8"))
ENTRIES_H1 = json.loads((FIXTURES / "scene_h.cp932-1.json").read_text(encoding="utf-8"))


def test_each_script_is_read_and_keyed_by_its_archive(tools, tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}, "Chip0.arc": {"a.png": b"png"}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
    assert sorted(got.scripts) == ["Rio1/01_00.ws2"]
    assert got.entries == {"Rio1/01_00.ws2": ENTRIES_A}
    assert got.unreadable == []
    assert [p.name for p in got.archives] == ["Rio1.arc"]


def test_a_script_the_tool_cannot_read_is_reported_not_written(tools, tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": BROKEN}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
    assert sorted(got.scripts) == ["Rio1/01_00.ws2"]
    assert got.unreadable == ["Rio1/02_00.ws2"]


def test_a_script_with_no_text_keeps_its_bytes_and_gets_no_entries(tools, tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"CG_PAGE.ws2": EMPTY, "01_00.ws2": SCENE_A}})  # A decides the reader
    got = extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
    assert got.entries["Rio1/CG_PAGE.ws2"] == []
    assert got.scripts["Rio1/CG_PAGE.ws2"] == EMPTY


def test_the_same_name_in_two_archives_is_kept_twice_and_logged(tools, tmp_path):
    """Whether the later archive overrides the earlier in game is unmeasured, so neither copy is dropped."""
    logged = []
    game = advhd_game(tmp_path, {"Rio.arc": {"CG_PAGE.ws2": SCENE_A}, "Rio1.arc": {"CG_PAGE.ws2": SCENE_B}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", logged.append, tools.run)
    assert sorted(got.scripts) == ["Rio/CG_PAGE.ws2", "Rio1/CG_PAGE.ws2"]
    assert [m for m in logged if "CG_PAGE.ws2" in m and "Rio.arc" in m and "Rio1.arc" in m]


def test_read_from_picks_the_file_each_archive_is_read_from(tools, tmp_path):
    """While our patch is installed the game's archive is English, so the extraction must read the backup beside it."""
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    original = build_arc({"01_00.ws2": SCENE_B})
    (game / "Rio1.arc.tsumugi-orig").write_bytes(original)
    (game / "Rio1.arc").write_bytes(build_arc({"01_00.ws2": SCENE_A}))  # the patch, English

    def read_from(archive: Path) -> Path:
        return archive.with_name(archive.name + ".tsumugi-orig")

    got = extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run, read_from)
    assert got.scripts == {"Rio1/01_00.ws2": SCENE_B}
    assert got.originals == {"Rio1": original}


def test_two_script_archives_with_one_stem_fail_the_run(tools, tmp_path):
    """Both would land in dump/Rio/, so one would silently overwrite the other."""
    from app.engines.base import ImportFailed
    game = advhd_game(tmp_path, {"Rio.arc": {"a.ws2": SCENE_A}})
    (game / "data").mkdir()
    (game / "data" / "Rio.arc").write_bytes(build_arc({"b.ws2": SCENE_B}))
    with pytest.raises(ImportFailed, match="two script archives named Rio"):
        extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)


def test_each_script_is_its_own_tool_call(tools, tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"a.ws2": SCENE_A, "b.ws2": SCENE_B}})
    extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
    assert len([c for c in tools.calls if "extractlocal" in c]) == 2


def test_a_run_that_reads_nothing_is_an_import_failure(tools, tmp_path):
    from app.engines.base import ImportFailed
    game = advhd_game(tmp_path, {"Rio1.arc": {"a.ws2": BROKEN}})
    with pytest.raises(ImportFailed, match="could not read"):
        extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)


def test_an_entry_name_that_escapes_the_folder_is_refused(tools, tmp_path):
    from app.engines.base import ImportFailed
    game = advhd_game(tmp_path, {"Rio1.arc": {"..\\evil.ws2": SCENE_A}})
    with pytest.raises(ImportFailed, match="unsafe"):
        extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)


def test_an_archive_with_no_script_fails_the_run(tools, tmp_path):
    from app.engines.base import ImportFailed
    game = advhd_game(tmp_path, {"Chip0.arc": {"a.png": b"png"}})
    with pytest.raises(ImportFailed, match="no .ws2"):
        extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)


def test_two_entries_of_one_archive_that_map_to_one_key_fail_the_run(tools, tmp_path):
    """A backslash and a slash name the same path on Windows, so one script would silently replace the other."""
    backslash = chr(92)
    game = advhd_game(tmp_path, {"Rio1.arc": {f"a{backslash}b.ws2": SCENE_A, "a/b.ws2": SCENE_B}})
    with pytest.raises(ImportFailed) as failed:
        extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
    assert "b.ws2" in failed.value.reason and "a/b.ws2" in failed.value.reason


def test_two_entries_differing_only_in_case_are_refused_by_the_reader(tools, tmp_path):
    """`arc._index` already refuses a repeated name case-insensitively, so `script_archives` drops the archive and the
    run fails on finding no script at all rather than on the clash."""
    game = advhd_game(tmp_path, {"Rio1.arc": {"A.ws2": SCENE_A, "a.ws2": SCENE_B}})
    with pytest.raises(ImportFailed, match="no .ws2 scripts found"):
        extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)


@pytest.mark.parametrize("name", ["a./b.ws2", "a /b.ws2", "a/b. /c.ws2"])
def test_a_path_segment_ending_in_a_dot_or_a_space_is_unsafe(tools, tmp_path, name):
    """Win32 strips a trailing dot or space from a part, so `a./b.ws2` and `a/b.ws2` are one file to the filesystem."""
    game = advhd_game(tmp_path, {"Rio1.arc": {name: SCENE_A}})
    with pytest.raises(ImportFailed, match="unsafe"):
        extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)


@pytest.mark.parametrize("name", [".ws2", "d/.ws2"])
def test_an_entry_named_only_ws2_is_not_a_script(tools, tmp_path, name):
    """`Path('.ws2').suffix` is '', so a dotfile is not a script to the reader; the walk must agree."""
    game = advhd_game(tmp_path, {"Rio1.arc": {name: SCENE_A, "01_00.ws2": SCENE_B}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
    assert sorted(got.scripts) == ["Rio1/01_00.ws2"]


# --- the game's reader (one pinned reader per game) ---


def _watching(tools):
    """A `run` that notes, for each call, the config it reads with (the pin) and where the tool sits."""
    seen = []

    def run(command, cwd):
        config = Path(command[0]).with_name("VNTextPatch.exe.config")
        seen.append((Path(command[0]), config.read_text(encoding="utf-8")))
        return tools.run(command, cwd)

    return seen, run


def _pinned_calls(seen, tools):
    bundled = tools.settings.tool_dir / "VNTextPatch" / "VNTextPatch.exe"
    return [(exe, text) for exe, text in seen if exe != bundled]


def test_the_game_reader_is_the_one_the_unambiguous_scripts_agree_on(tools, tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": SCENE_B}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
    assert got.reader == "cp932-3"


def test_a_script_whose_first_reader_differs_is_read_again_pinned(tools, tmp_path):
    logged = []
    seen, run = _watching(tools)
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": SCENE_C}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", logged.append, run)
    assert got.entries["Rio1/02_00.ws2"] == ENTRIES_C3  # three entries, where its first reader (cp932-1) read two
    assert got.entries["Rio1/01_00.ws2"] == ENTRIES_A
    pinned = _pinned_calls(seen, tools)
    assert len(pinned) == 1 and 'value="cp932-3"' in pinned[0][1]
    assert [m for m in logged if "cp932-3" in m and "02_00.ws2" in m]
    assert got.unreadable == []


def test_a_script_the_games_reader_cannot_read_keeps_its_first_read_and_is_named(tools, tmp_path):
    logged = []
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": SCENE_G}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", logged.append, tools.run)
    assert got.entries["Rio1/02_00.ws2"] == ENTRIES_G  # its cp932-1 read
    assert got.scripts["Rio1/02_00.ws2"] == SCENE_G
    assert got.unreadable == []
    assert got.originals["Rio1"]
    assert [m for m in logged if "02_00.ws2" in m and "cp932-1" in m and "Build" in m]


def test_scripts_that_name_two_readers_fail_naming_both(tools, tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": SCENE_D}})
    with pytest.raises(ImportFailed) as failed:
        extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
    reason = failed.value.reason
    assert "cp932-3" in reason and "utf16-2" in reason and "01_00.ws2" in reason and "02_00.ws2" in reason


def test_no_unambiguous_script_falls_back_to_the_first_shared_reader_and_says_so(tools, tmp_path):
    logged = []
    game = advhd_game(tmp_path, {"Rio1.arc": {"02_00.ws2": SCENE_C, "03_00.ws2": SCENE_H}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", logged.append, tools.run)
    assert got.reader == "cp932-1"  # the tool's own first choice among cp932-1 and cp932-3
    assert [m for m in logged if "cp932-1" in m and "not measured" in m and "02_00.ws2" in m and "03_00.ws2" in m]


def test_a_fallback_reader_is_never_a_later_one_than_the_tool_picks(tools, tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"02_00.ws2": SCENE_C, "04_00.ws2": SCENE_G}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
    assert got.reader == "cp932-1"


def test_no_shared_reader_among_the_scripts_with_text_fails_naming_them(tools, tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"02_00.ws2": SCENE_C, "05_00.ws2": SCENE_I}})
    with pytest.raises(ImportFailed) as failed:
        extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
    reason = failed.value.reason
    assert "02_00.ws2" in reason and "05_00.ws2" in reason and "cp932-1" in reason and "utf16-2" in reason
    assert list((tmp_path / "work").iterdir()) == []


def test_no_script_with_text_fails(tools, tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"06_00.ws2": EMPTY}})
    with pytest.raises(ImportFailed, match="no script with text"):
        extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)


def test_a_failed_choice_writes_nothing_and_leaves_no_copy(tools, tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": SCENE_D}})
    with pytest.raises(ImportFailed):
        extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
    assert list((tmp_path / "work").iterdir()) == []


def test_a_script_with_no_text_does_not_vote(tools, tmp_path):
    """scene_e has no text and only utf16-1 reads it: were it a voter, it would name a second reader."""
    logged = []
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A, "03_00.ws2": SCENE_E}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", logged.append, tools.run)
    assert got.reader == "cp932-3"
    assert got.entries["Rio1/03_00.ws2"] == []
    assert got.unreadable == []


def test_a_missing_readers_line_fails_naming_the_dll(tools, tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    with pytest.raises(ImportFailed, match="VNTextPatch.Shared.dll") as failed:
        extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, lambda c, cwd: (0, ["Total lines: 3"]))
    assert failed.value.relative_path.endswith("01_00.ws2")


def test_the_pinned_copy_is_deleted_and_the_bundled_folder_is_untouched(tools, tmp_path):
    config = tools.settings.tool_dir / "VNTextPatch" / "VNTextPatch.exe.config"
    before = config.read_bytes()
    seen, run = _watching(tools)
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": SCENE_C}})
    extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, run)
    assert _pinned_calls(seen, tools)
    assert list((tmp_path / "work").iterdir()) == []
    assert config.read_bytes() == before


def test_the_pinned_copy_is_deleted_when_a_pinned_call_raises(tools, tmp_path):
    def run(command, cwd):
        if Path(command[0]).parent.parent.parent.parent == tmp_path / "work":  # the copy under the work folder
            raise OSError("boom")
        return tools.run(command, cwd)

    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": SCENE_C}})
    with pytest.raises(OSError, match="boom"):
        extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, run)
    assert list((tmp_path / "work").iterdir()) == []


def test_no_pinned_copy_is_made_when_every_script_already_used_the_games_reader(tools, tmp_path):
    seen, run = _watching(tools)
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": SCENE_B}})
    extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, run)
    assert len(seen) == 2 and _pinned_calls(seen, tools) == []



def test_a_pinned_read_with_fewer_entries_keeps_the_first_read_and_logs_both(tools, tmp_path):
    logged = []
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A, "07_00.ws2": SCENE_H}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", logged.append, tools.run)
    assert got.reader == "cp932-3"
    assert got.entries["Rio1/07_00.ws2"] == ENTRIES_H1  # three entries; the pinned cp932-3 read two
    assert [m for m in logged if "07_00.ws2" in m and "cp932-1" in m and "cp932-3" in m and "3" in m and "2" in m
            and "kept" in m]
    assert not [m for m in logged if m.startswith("Read again") and "07_00.ws2" in m]


def test_a_script_with_no_text_the_games_reader_cannot_read_is_not_said_to_refuse_a_build(tools, tmp_path):
    logged = []
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A, "03_00.ws2": SCENE_E}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", logged.append, tools.run)
    assert got.entries["Rio1/03_00.ws2"] == []
    assert not [m for m in logged if "refuse" in m]
