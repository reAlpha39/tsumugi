"""AdvHD extraction: our reader unpacks the script archives. No tool runs and no script is judged."""

import pytest

from app.engines.advhd.extract import extract_scripts
from app.engines.base import ImportFailed
from tests.engines.advhd.helpers import advhd_game, build_arc, build_ws2, message

SCENE_A = build_ws2(message("「おはよう」"))
SCENE_B = build_ws2(message("「こんばんは」"))
DAMAGED = SCENE_A[:-9]  # cut short


def extract(game, log=lambda _: None, **kwargs):
    return extract_scripts(game, log, **kwargs)


def test_each_script_is_unpacked_and_keyed_by_its_archive(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}, "Chip0.arc": {"a.png": b"png"}})
    got = extract(game)
    assert got.scripts == {"Rio1/01_00.ws2": SCENE_A}
    assert [p.name for p in got.archives] == ["Rio1.arc"]
    assert got.originals == {"Rio1": (game / "Rio1.arc").read_bytes()}


def test_a_damaged_script_is_unpacked_like_any_other(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": DAMAGED}})
    assert extract(game).scripts == {"Rio1/01_00.ws2": DAMAGED}


def test_the_same_name_in_two_archives_is_kept_twice_and_logged(tmp_path):
    """Whether the later archive overrides the earlier in game is unmeasured, so neither copy is dropped."""
    logged = []
    game = advhd_game(tmp_path, {"Rio.arc": {"CG_PAGE.ws2": SCENE_A}, "Rio1.arc": {"CG_PAGE.ws2": SCENE_B}})
    got = extract(game, logged.append)
    assert sorted(got.scripts) == ["Rio/CG_PAGE.ws2", "Rio1/CG_PAGE.ws2"]
    assert [m for m in logged if "CG_PAGE.ws2" in m and "Rio.arc" in m and "Rio1.arc" in m]


def test_read_from_picks_the_file_each_archive_is_read_from(tmp_path):
    """While our patch is installed the game's archive is English, so the extraction must read the backup beside it."""
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    original = build_arc({"01_00.ws2": SCENE_B})
    (game / "Rio1.arc.tsumugi-orig").write_bytes(original)
    got = extract(game, read_from=lambda p: p.with_name(p.name + ".tsumugi-orig"))
    assert got.scripts == {"Rio1/01_00.ws2": SCENE_B}
    assert got.originals == {"Rio1": original}


def test_an_archive_that_cannot_be_unpacked_fails_the_run(tmp_path):
    """The file read may be the backup, whose index the check of the game's own archive never saw."""
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    (game / "Rio1.arc.tsumugi-orig").write_bytes(build_arc({"01_00.ws2": SCENE_B})[:-5])
    with pytest.raises(ImportFailed, match="runs past the end") as failed:
        extract(game, read_from=lambda p: p.with_name(p.name + ".tsumugi-orig"))
    assert failed.value.relative_path == "Rio1.arc"


def test_a_known_archive_with_a_broken_header_fails_the_run(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    (game / "Rio.arc").write_bytes(b"junk")
    with pytest.raises(ImportFailed) as failed:
        extract(game, known=frozenset({"Rio.arc"}))
    assert failed.value.relative_path == "Rio.arc"


def test_two_script_archives_with_one_stem_fail_the_run(tmp_path):
    """Both would land in dump/Rio/, so one would silently overwrite the other."""
    game = advhd_game(tmp_path, {"Rio.arc": {"a.ws2": SCENE_A}})
    (game / "data").mkdir()
    (game / "data" / "Rio.arc").write_bytes(build_arc({"b.ws2": SCENE_B}))
    with pytest.raises(ImportFailed, match="two script archives named Rio"):
        extract(game)


def test_an_entry_name_that_escapes_the_folder_is_refused(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"..\\evil.ws2": SCENE_A}})
    with pytest.raises(ImportFailed, match="unsafe"):
        extract(game)


def test_an_archive_with_no_script_fails_the_run(tmp_path):
    game = advhd_game(tmp_path, {"Chip0.arc": {"a.png": b"png"}})
    with pytest.raises(ImportFailed, match="no .ws2"):
        extract(game)


def test_two_entries_of_one_archive_that_map_to_one_key_fail_the_run(tmp_path):
    """A backslash and a slash name the same path on Windows, so one script would silently replace the other."""
    backslash = chr(92)
    game = advhd_game(tmp_path, {"Rio1.arc": {f"a{backslash}b.ws2": SCENE_A, "a/b.ws2": SCENE_B}})
    with pytest.raises(ImportFailed) as failed:
        extract(game)
    assert "b.ws2" in failed.value.reason and "a/b.ws2" in failed.value.reason


def test_two_entries_differing_only_in_case_are_refused_by_the_reader(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"A.ws2": SCENE_A, "a.ws2": SCENE_B}})
    with pytest.raises(ImportFailed, match="appears twice"):
        extract(game)


@pytest.mark.parametrize("name", ["a./b.ws2", "a /b.ws2", "a/b. /c.ws2"])
def test_a_path_segment_ending_in_a_dot_or_a_space_is_unsafe(tmp_path, name):
    """Win32 strips a trailing dot or space from a part, so `a./b.ws2` and `a/b.ws2` are one file to the filesystem."""
    game = advhd_game(tmp_path, {"Rio1.arc": {name: SCENE_A}})
    with pytest.raises(ImportFailed, match="unsafe"):
        extract(game)


@pytest.mark.parametrize("name", [".ws2", "d/.ws2"])
def test_an_entry_named_only_ws2_is_not_a_script(tmp_path, name):
    """`Path('.ws2').suffix` is '', so a dotfile is not a script to the reader; the walk must agree."""
    game = advhd_game(tmp_path, {"Rio.arc": {name: SCENE_A}, "Rio1.arc": {name: SCENE_A, "01_00.ws2": SCENE_B}})
    got = extract(game)
    assert sorted(got.scripts) == ["Rio1/01_00.ws2"]
    assert [p.name for p in got.archives] == ["Rio1.arc"]
