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
EMPTY = b"\x16\x00\x00\x64EMPTY"
BROKEN = b"\x00\x01not a script"
ENTRIES_A = json.loads((FIXTURES / "scene_a.json").read_text(encoding="utf-8"))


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
    game = advhd_game(tmp_path, {"Rio1.arc": {"CG_PAGE.ws2": EMPTY}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
    assert got.entries == {"Rio1/CG_PAGE.ws2": []}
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
