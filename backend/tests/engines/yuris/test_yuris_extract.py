"""Yu-ris extraction: the archives read with our own reader, then one VNTextPatch call per script."""

from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.base import ImportFailed
from app.engines.yuris.extract import extract_scripts
from tests.fakes import fake_ybn
from tests.helpers.ypf import build_ypf, fake_run

YSC = b"YSCM" + b"\x00" * 8  # the command list every scenario needs beside it
ENTRIES = [{"message": "こんにちは"}, {"name": "少女", "message": "「え？」"}]


def game(tmp_path, files, *, name="data.ypf", subfolder="pac"):
    g = tmp_path / "game"
    (g / subfolder).mkdir(parents=True, exist_ok=True)
    (g / "game.exe").write_bytes(b"MZ")
    build_ypf(g / subfolder / name, files)
    return g


def extract(g, tmp_path, excluded=frozenset(), run=fake_run, log=None):
    return extract_scripts(load_settings(), g, excluded, tmp_path / "work", log or (lambda _: None), run)


def test_extracts_each_script_with_its_entries(tmp_path):
    g = game(tmp_path, {
        "ysbin/ysc.ybn": YSC,
        "ysbin/yst00001.ybn": fake_ybn(ENTRIES),
        "ysbin/yst00002.ybn": fake_ybn([{"message": "二"}]),
        "ysbin/yst_list.ybn": YSC,
    })
    got = extract(g, tmp_path)
    # The engine files are not story: only the scenarios are extracted, and ysc is kept as the command list.
    assert sorted(got.scripts) == ["ysbin/yst00001.ybn", "ysbin/yst00002.ybn"]
    assert got.scripts["ysbin/yst00001.ybn"] == fake_ybn(ENTRIES)
    assert got.entries == {"ysbin/yst00001.ybn": ENTRIES, "ysbin/yst00002.ybn": [{"message": "二"}]}
    assert got.command_list == ("ysbin/ysc.ybn", YSC)
    assert got.unreadable == []


def test_an_empty_script_has_no_entries_and_is_not_unreadable(tmp_path):
    """108 of the test game's 188 scenarios hold no WORD command: menus and config, not story."""
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn(ENTRIES),
                        "ysbin/yst00002.ybn": fake_ybn([])})
    got = extract(g, tmp_path)
    assert got.entries["ysbin/yst00002.ybn"] == []
    assert "ysbin/yst00002.ybn" in got.scripts
    assert got.unreadable == []


def test_a_name_in_two_archives_is_taken_from_the_later_one(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn([{"message": "data"}])})
    build_ypf(g / "pac" / "update1.ypf", {"ysbin/yst00001.ybn": fake_ybn([{"message": "update"}])})
    assert extract(g, tmp_path).entries == {"ysbin/yst00001.ybn": [{"message": "update"}]}


def test_update_wins_over_a_later_alphabetical_archive(tmp_path):
    """The engine loads updateN last, so a name in `zz.ypf` too must come from `update1.ypf`."""
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn([{"message": "data"}])})
    build_ypf(g / "pac" / "update1.ypf", {"ysbin/yst00001.ybn": fake_ybn([{"message": "update"}])})
    build_ypf(g / "pac" / "zz.ypf", {"ysbin/yst00001.ybn": fake_ybn([{"message": "zz"}])})
    assert extract(g, tmp_path).entries == {"ysbin/yst00001.ybn": [{"message": "update"}]}


def test_an_archive_after_data_wins(tmp_path):
    """`data.ypf` is loaded first, so anything else overrides it, alphabetically."""
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn([{"message": "data"}])})
    build_ypf(g / "pac" / "zz.ypf", {"ysbin/yst00001.ybn": fake_ybn([{"message": "zz"}])})
    assert extract(g, tmp_path).entries == {"ysbin/yst00001.ybn": [{"message": "zz"}]}


@pytest.mark.parametrize("excluded", ["pac/update1.ypf", "update1.ypf", "PAC/UPDATE1.YPF"])
def test_an_excluded_archive_is_not_read(tmp_path, excluded):
    """The project's own installed patch must not be extracted as the game's script. `install_patch` records
    `pac/update1.ypf`, a relative path, so a comparison of bare basenames is what has to match it."""
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn([{"message": "data"}])})
    build_ypf(g / "pac" / "update1.ypf", {"ysbin/yst00001.ybn": fake_ybn([{"message": "ours"}])})
    got = extract(g, tmp_path, excluded=frozenset({excluded}))
    assert got.entries == {"ysbin/yst00001.ybn": [{"message": "data"}]}
    assert [a.name for a in got.archives] == ["data.ypf"]


def test_an_archive_that_is_not_excluded_is_read(tmp_path):
    """The passing side of the exclusion: the same slot, not ours, is the game's own update."""
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn([{"message": "data"}])})
    build_ypf(g / "pac" / "update1.ypf", {"ysbin/yst00001.ybn": fake_ybn([{"message": "theirs"}])})
    assert extract(g, tmp_path).entries == {"ysbin/yst00001.ybn": [{"message": "theirs"}]}


def test_archives_lists_only_those_that_held_scripts_in_read_order(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn(ENTRIES)})
    build_ypf(g / "pac" / "cg.ypf", {"ycg/001.ycg": b"\x00" * 64})
    build_ypf(g / "pac" / "update1.ypf", {"ysbin/yst00002.ybn": fake_ybn([{"message": "二"}])})
    got = extract(g, tmp_path)
    assert [a.name for a in got.archives] == ["data.ypf", "update1.ypf"]
    assert sorted(got.entries) == ["ysbin/yst00001.ybn", "ysbin/yst00002.ybn"]


def test_an_archive_read_is_logged_with_its_script_count(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn(ENTRIES),
                        "ysbin/yst00002.ybn": fake_ybn([])})
    lines = []
    extract(g, tmp_path, log=lines.append)
    assert lines == ["Read 2 scripts from data.ypf"]


@pytest.mark.parametrize("name", ["../evil.ybn", "a/../../evil.ybn", "/evil.ybn", "C:/evil.ybn",
                                  "a//b.ybn", "./x.ybn",
                                  "..\\..\\x.ybn", "a\\..\\..\\x.ybn", "..\\a/x.ybn", "\\x.ybn",
                                  "C:\\x.ybn"])  # a YPF's own separator is a backslash
def test_an_unsafe_entry_name_is_rejected(tmp_path, name):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, name: fake_ybn(ENTRIES)})
    with pytest.raises(ImportFailed, match="unsafe"):
        extract(g, tmp_path)


def test_two_scripts_of_one_name_in_one_archive_cannot_both_be_extracted(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "a/x.ybn": fake_ybn(ENTRIES), "b/x.ybn": fake_ybn(ENTRIES)})
    with pytest.raises(ImportFailed, match="duplicate script name: x.ybn"):
        extract(g, tmp_path)


def test_vntextpatch_runs_once_per_script_with_ysc_beside_it(tmp_path):
    """ysc.ybn is the command list VNTextPatch reads from the script's own folder, and a batch call reports one
    total, so an empty script cannot be told from an unreadable one."""
    calls = []

    def recording(command, cwd):
        calls.append((command[1], sorted(p.name for p in Path(command[2]).iterdir())))
        return fake_run(command, cwd)

    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn(ENTRIES),
                        "ysbin/yst00002.ybn": fake_ybn([])})
    assert len(extract(g, tmp_path, run=recording).scripts) == 2
    assert calls == [("extractlocal", ["ysc.ybn", "yst00001.ybn"]), ("extractlocal", ["ysc.ybn", "yst00002.ybn"])]


def test_an_unreadable_script_is_skipped_named_and_logged(tmp_path):
    """VNTextPatch exits 0 with no JSON when it cannot read a script, so one unreadable file out of 194 must not
    cost the whole extraction: the rest are read and the skipped one is named."""
    g = game(tmp_path, {
        "ysbin/ysc.ybn": YSC,
        "ysbin/yst00001.ybn": fake_ybn(ENTRIES),
        "ysbin/yst00002.ybn": fake_ybn(ENTRIES)[:16],  # the magic, then a cut-off JSON
        "ysbin/yst00003.ybn": fake_ybn([{"message": "三"}]),
    })
    lines = []
    got = extract(g, tmp_path, log=lines.append)
    assert sorted(got.scripts) == ["ysbin/yst00001.ybn", "ysbin/yst00003.ybn"]
    assert sorted(got.entries) == sorted(got.scripts)
    assert got.unreadable == ["ysbin/yst00002.ybn"]
    assert any("ysbin/yst00002.ybn" in line and "Unable to read" in line for line in lines)


def test_a_json_that_is_not_a_list_of_entries_leaves_its_script_unreadable(tmp_path):
    def odd(command, cwd):
        out = fake_run(command, cwd)
        if (Path(command[2]) / "yst00002.ybn").exists():
            (Path(command[3]) / "yst00002.json").write_text("[1, 2]", encoding="utf-8")
        return out

    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn(ENTRIES),
                        "ysbin/yst00002.ybn": fake_ybn(ENTRIES)})
    got = extract(g, tmp_path, run=odd)
    assert got.unreadable == ["ysbin/yst00002.ybn"] and list(got.entries) == ["ysbin/yst00001.ybn"]


def test_a_tool_that_fails_leaves_its_script_unreadable(tmp_path):
    """A hung tool is killed by the runner and reports -1; that script is skipped, not the whole run."""
    def hanging(command, cwd):
        return (-1, []) if "yst00002.ybn" in {p.name for p in Path(command[2]).iterdir()} else fake_run(command, cwd)

    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn(ENTRIES),
                        "ysbin/yst00002.ybn": fake_ybn(ENTRIES)})
    got = extract(g, tmp_path, run=hanging)
    assert got.unreadable == ["ysbin/yst00002.ybn"]
    assert list(got.scripts) == ["ysbin/yst00001.ybn"]


def test_a_bad_command_list_fails_naming_it(tmp_path):
    """A truncated `ysc.ybn` makes every script unreadable; the extraction must say so rather than read nothing."""
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC[:2], "ysbin/yst00001.ybn": fake_ybn(ENTRIES),
                        "ysbin/yst00002.ybn": fake_ybn(ENTRIES)})
    with pytest.raises(ImportFailed, match=r"yst00001\.ybn.*no script could be read") as e:
        extract(g, tmp_path)
    assert "Unable to read beyond the end of the stream. (ysc.ybn)" in e.value.reason
    assert "ysbin/ysc.ybn" in e.value.reason


def test_a_game_without_a_command_list_fails(tmp_path):
    """Every scenario is read through ysc.ybn, so without it nothing can be extracted."""
    g = game(tmp_path, {"ysbin/yst00001.ybn": fake_ybn(ENTRIES)})
    with pytest.raises(ImportFailed, match=r"no ysc\.ybn"):
        extract(g, tmp_path)


def test_a_game_without_scripts_fails(tmp_path):
    g = game(tmp_path, {"ycg/001.ycg": b"\x00" * 64})
    with pytest.raises(ImportFailed, match=r"no \.ybn scripts found"):
        extract(g, tmp_path)


def test_an_unreadable_archive_is_a_named_failure(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn(ENTRIES)})
    (g / "pac" / "update2.ypf").write_bytes(b"junk" * 32)
    with pytest.raises(ImportFailed, match="cannot read archive"):
        extract(g, tmp_path)


def test_each_archive_holding_a_script_is_read_once(tmp_path, monkeypatch):
    """A 187-script archive must be parsed once, not once per script."""
    import app.engines.yuris.extract as module

    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn(ENTRIES),
                        "ysbin/yst00002.ybn": fake_ybn(ENTRIES), "ysbin/yst00003.ybn": fake_ybn(ENTRIES)})
    build_ypf(g / "pac" / "update1.ypf", {"ysbin/yst00004.ybn": fake_ybn(ENTRIES), "ysbin/yst00005.ybn": fake_ybn(ENTRIES)})
    build_ypf(g / "pac" / "cg.ypf", {"cg/a.png": b"png"})  # holds no script: never read whole
    reads = []
    real = module.read_ypf
    monkeypatch.setattr(module, "read_ypf", lambda archive: reads.append(archive.name) or real(archive))
    got = extract(g, tmp_path)
    assert sorted(got.scripts) == [f"ysbin/yst0000{n}.ybn" for n in range(1, 6)]
    assert sorted(reads) == ["data.ypf", "update1.ypf"]
