"""Extraction: every `.ast` entry of the game's `.pfs` archives, read one script per VNTextPatch call."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from app.engines.artemis.extract import Extracted, extract_scripts, read_one
from app.engines.artemis.adapter import read_entries
from app.engines.base import ImportFailed
from tests.engines.artemis.helpers import SCENE_A, SCENE_B, artemis_game, parse, render

GARBAGE = b"garbage"


def game(tmp_path: Path, tools, archives: dict[str, dict[str, bytes]]) -> Path:
    return artemis_game(tmp_path / "game", archives=archives, plan=tools.plan)


def extract(tmp_path: Path, tools, folder: Path, run=None) -> tuple[Extracted, list[str]]:
    log: list[str] = []
    found = extract_scripts(tools.settings, folder, tmp_path / "work", log.append, run or tools.run)
    return found, log


def test_reads_every_ast_one_call_each(tmp_path, tools):
    folder = game(
        tmp_path,
        tools,
        {
            "game.pfs": {
                r"script\scene_a.ast": render(SCENE_A),
                r"script\scene_b.ast": render(SCENE_B),
                r"system\ui.asb": b"\x00asb",
                r"image\bg.png": b"\x89PNG",
            }
        },
    )
    found, log = extract(tmp_path, tools, folder)
    assert list(found.scripts) == ["script/scene_a.ast", "script/scene_b.ast"]
    assert found.entries == {"script/scene_a.ast": SCENE_A, "script/scene_b.ast": SCENE_B}
    assert found.unreadable == []
    # one `.ast` per call: `extractlocal` is all-or-nothing, so one bad script must cost only itself
    assert [len(call) for call in tools.calls] == [1, 1]
    assert tools.garbro == [[r"script\scene_a.ast", r"script\scene_b.ast"]]
    assert "Skipped 1 engine scripts (.asb) in game.pfs" in log


def test_the_scripts_bytes_come_back_as_written(tmp_path, tools):
    folder = game(tmp_path, tools, {"game.pfs": {r"script\scene_a.ast": render(SCENE_A)}})
    found, _ = extract(tmp_path, tools, folder)
    assert found.scripts["script/scene_a.ast"] == render(SCENE_A)


def test_a_stub_is_read_as_empty(tmp_path, tools):
    folder = game(tmp_path, tools, {"game.pfs": {r"script\stub.ast": render([])}})
    found, log = extract(tmp_path, tools, folder)
    assert list(found.scripts) == ["script/stub.ast"]
    assert found.entries == {"script/stub.ast": []}
    assert found.unreadable == []
    assert "Extracted 1 scripts from game.pfs" in log  # read, and not an error, though it holds no text


def test_an_unreadable_script_costs_only_itself(tmp_path, tools):
    folder = game(
        tmp_path,
        tools,
        {"game.pfs": {r"script\scene_a.ast": render(SCENE_A), r"script\broken.ast": GARBAGE}},
    )
    found, log = extract(tmp_path, tools, folder)
    assert list(found.scripts) == ["script/scene_a.ast"]
    assert found.unreadable == ["script/broken.ast"]
    assert (
        'VNTextPatch could not read script/broken.ast: No "=" found after attribute name' in log
    )


def test_unsafe_names_are_refused(tmp_path, tools):
    folder = game(
        tmp_path,
        tools,
        {
            "game.pfs": {
                r"..\x.ast": render(SCENE_A),
                r"C:\x.ast": render(SCENE_B),
                r"script\scene_a.ast": render(SCENE_A),
            }
        },
    )
    log: list[str] = []
    with pytest.raises(ImportFailed) as failed:
        extract_scripts(tools.settings, folder, tmp_path / "work", log.append, tools.run)
    assert failed.value.reason == r"could not read any story script: ..\x.ast, C:\x.ast"  # nothing safe was left
    assert r"Skipped game.pfs: unsafe entry name ..\x.ast" in log
    assert not (tmp_path / "x.ast").exists()
    assert not (tmp_path / "work").exists() or not list((tmp_path / "work").glob("x.ast"))
    assert tools.calls == []


def test_unsafe_names_refuse_the_whole_archive(tmp_path, tools):
    folder = game(
        tmp_path,
        tools,
        {"game.pfs": {r"script\scene_a.ast": render(SCENE_A), r"..\x.ast": render(SCENE_B)}},
    )
    log: list[str] = []
    with pytest.raises(ImportFailed) as failed:
        extract_scripts(tools.settings, folder, tmp_path / "work", log.append, tools.run)
    assert failed.value.reason == r"could not read any story script: ..\x.ast"
    assert r"Skipped game.pfs: unsafe entry name ..\x.ast" in log
    assert tools.calls == []  # the safe script beside it is never read either
    assert not (tmp_path / "x.ast").exists()


def test_later_archive_wins(tmp_path, tools):
    folder = game(
        tmp_path,
        tools,
        {
            "a.pfs": {r"script\scene_a.ast": render(SCENE_A)},
            "b.pfs": {r"script\scene_a.ast": render(SCENE_B), r"Script\SCENE_A.ast": render([])},
        },
    )
    found, log = extract(tmp_path, tools, folder)
    # names differing only in case are the same rel, so one script survives: the last listed in the last archive
    assert list(found.scripts) == ["Script/SCENE_A.ast"]
    assert found.entries == {"Script/SCENE_A.ast": []}
    assert "Script/SCENE_A.ast in b.pfs replaces script/scene_a.ast from an earlier archive" in log


def test_a_script_a_later_archive_supplies_is_not_unreadable(tmp_path, tools):
    # the owner must not be told a scene failed while it is in the project: a failed archive is reported only for
    # the rels nothing else supplied (the rule bgi/extract.py:180 follows)
    folder = game(
        tmp_path,
        tools,
        {"a.pfs": {r"script\scene_a.ast": render(SCENE_A)}, "b.pfs": {r"script\scene_a.ast": render(SCENE_B)}},
    )
    plan = json.loads(tools.plan.read_text())
    plan["a.pfs"]["extract_exit"] = 1
    tools.plan.write_text(json.dumps(plan))
    found, log = extract(tmp_path, tools, folder)
    assert list(found.scripts) == ["script/scene_a.ast"]
    assert found.entries == {"script/scene_a.ast": SCENE_B}
    assert found.unreadable == []
    assert "Could not extract a.pfs; its 1 scripts are reported unread" in log


def test_a_link_a_later_archive_supplies_is_not_unreadable(tmp_path, tools):
    victim = tmp_path / "victim.ast"
    victim.write_bytes(render(SCENE_A))
    folder = game(
        tmp_path,
        tools,
        {
            "a.pfs": {r"script\scene_a.ast": {"symlink": str(victim)}},
            "b.pfs": {r"script\scene_a.ast": render(SCENE_B)},
        },
    )
    try:
        (tmp_path / "probe").symlink_to(victim)
    except OSError:
        pytest.skip("no symlinks here")
    found, _ = extract(tmp_path, tools, folder)
    assert found.entries == {"script/scene_a.ast": SCENE_B}
    assert found.unreadable == []


def test_unlistable_archive_is_reported(tmp_path, tools):
    folder = game(tmp_path, tools, {"game.pfs": {r"script\scene_a.ast": render(SCENE_A)}})
    tools.plan.write_text(json.dumps({"game.pfs": "unknown"}))
    log: list[str] = []
    with pytest.raises(ImportFailed) as failed:
        extract_scripts(tools.settings, folder, tmp_path / "work", log.append, tools.run)
    assert failed.value.reason == "could not read any story script: game.pfs"
    assert "Could not list game.pfs; its scripts are reported unread" in log


def test_no_ast_at_all_fails(tmp_path, tools):
    folder = game(tmp_path, tools, {"game.pfs": {r"system\ui.asb": b"\x00asb", r"image\bg.png": b"\x89PNG"}})
    log: list[str] = []
    with pytest.raises(ImportFailed) as failed:
        extract_scripts(tools.settings, folder, tmp_path / "work", log.append, tools.run)
    assert failed.value.reason == "no story scripts (.ast or scenario/*.lua) in the game's .pfs archives"
    assert "Skipped game.pfs: no story scripts" in log


def test_nothing_readable_fails(tmp_path, tools):
    folder = game(
        tmp_path,
        tools,
        {"game.pfs": {r"script\a.ast": GARBAGE, r"script\b.ast": GARBAGE}},
    )
    with pytest.raises(ImportFailed) as failed:
        extract_scripts(tools.settings, folder, tmp_path / "work", lambda _m: None, tools.run)
    assert failed.value.reason == "could not read any story script: script/a.ast, script/b.ast"


def test_a_listed_entry_garbro_did_not_write_is_reported(tmp_path, tools):
    folder = game(
        tmp_path,
        tools,
        {"game.pfs": {r"script\scene_a.ast": render(SCENE_A), r"script\gone.ast": {"missing": True}}},
    )
    found, log = extract(tmp_path, tools, folder)
    assert list(found.scripts) == ["script/scene_a.ast"]
    assert found.unreadable == ["script/gone.ast"]
    assert r"Skipped game.pfs/script\gone.ast: GARbro wrote no file for it" in log


def test_a_listed_entry_garbro_wrote_as_a_link_is_reported(tmp_path, tools):
    victim = tmp_path / "victim.ast"
    victim.write_bytes(render(SCENE_B))
    folder = game(
        tmp_path,
        tools,
        {"game.pfs": {r"script\scene_a.ast": render(SCENE_A), r"script\link.ast": {"symlink": str(victim)}}},
    )
    try:
        (tmp_path / "probe").symlink_to(victim)
    except OSError:
        pytest.skip("no symlinks here")
    found, log = extract(tmp_path, tools, folder)
    assert list(found.scripts) == ["script/scene_a.ast"]
    assert found.unreadable == ["script/link.ast"]
    assert r"Skipped game.pfs/script\link.ast: it is a link" in log


def test_a_script_garbro_could_not_extract_is_reported(tmp_path, tools):
    folder = game(
        tmp_path,
        tools,
        {"game.pfs": {r"script\scene_a.ast": render(SCENE_A), r"script\scene_b.ast": render(SCENE_B)}},
    )
    plan = json.loads(tools.plan.read_text())
    plan["game.pfs"]["extract_exit"] = 1
    tools.plan.write_text(json.dumps(plan))
    log: list[str] = []
    with pytest.raises(ImportFailed) as failed:
        extract_scripts(tools.settings, folder, tmp_path / "work", log.append, tools.run)
    # an archive that will not come out must not look like one with nothing in it
    assert failed.value.reason == "could not read any story script: script/scene_a.ast, script/scene_b.ast"
    assert "Could not extract game.pfs; its 2 scripts are reported unread" in log
    assert tools.calls == []


def test_read_one_rules(tmp_path, tools):
    work = tmp_path / "ゲーム フォルダ"  # a work path with a space and Japanese is passed through intact
    assert read_one(tools.settings, "script/a.ast", render(SCENE_A), work, tools.run) == (SCENE_A, "")
    assert read_one(tools.settings, "script/a.ast", render([]), work, tools.run) == ([], "")
    assert read_one(tools.settings, "script/a.ast", GARBAGE, work, tools.run) == (
        None,
        'No "=" found after attribute name',
    )
    assert work.is_dir()


def test_read_one_takes_the_json_over_the_exit_code(tmp_path, tools):
    # a JSON only exists if the tool parsed the script, so exit 1 with a readable JSON is still a read
    def run(command, cwd):
        Path(command[3]).mkdir(parents=True, exist_ok=True)
        (Path(command[3]) / "a.json").write_text(json.dumps([{"message": "m"}]), encoding="utf-8")
        return 1, ["boom"]

    assert read_one(tools.settings, "script/a.ast", render(SCENE_A), tmp_path / "work", run) == (
        [{"message": "m"}],
        "",
    )


def test_read_one_reports_a_json_that_is_not_a_list(tmp_path, tools):
    def run(command, cwd):
        if "extractlocal" in command:
            Path(command[3]).mkdir(parents=True, exist_ok=True)
            (Path(command[3]) / "a.json").write_text('{"message": "a"}', encoding="utf-8")
            return 0, []
        return tools.run(command, cwd)

    assert read_one(tools.settings, "script/a.ast", render(SCENE_A), tmp_path / "work", run) == (
        None,
        "VNTextPatch wrote a JSON that cannot be read",
    )


def test_read_one_reports_a_tool_that_could_not_run(tmp_path, tools):
    # exit 0 with no JSON and no `Total lines` is not a read: VNTextPatch says nothing was parsed
    def run(command, cwd):
        return 0, ["", "  "]

    assert read_one(tools.settings, "script/a.ast", render(SCENE_A), tmp_path / "work", run) == (
        None,
        "VNTextPatch could not read it",
    )


@pytest.mark.parametrize(
    "content",
    [
        [{"message": "a"}],
        [{"name": "鈴芽", "message": "a"}],
        [{"names": ["鈴芽", "少女"], "message": "a"}],
        [{"name": "鈴芽", "message": "a"}, {"message": "b"}],
        [],
    ],
)
def test_read_entries_accepts_valid_shapes(tmp_path, content):
    path = tmp_path / "a.json"
    path.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
    assert read_entries(path) == content


def test_read_entries_accepts_a_bom(tmp_path):
    path = tmp_path / "a.json"
    path.write_text(json.dumps([{"message": "a"}]), encoding="utf-8-sig")
    assert read_entries(path) == [{"message": "a"}]


@pytest.mark.parametrize(
    "content",
    [
        [{"names": [], "message": "a"}],
        [{"names": [1], "message": "a"}],
        [{"names": ["鈴芽", 1], "message": "a"}],
        [{"names": [""], "message": "a"}],
        [{"name": "", "message": "a"}],
        [{"name": "鈴芽", "names": ["鈴芽"], "message": "a"}],
        [{"name": "鈴芽"}],
        [{"message": 1}],
        [{"message": "a"}, "b"],
        {"message": "a"},
        "not json",
        "",
    ],
)
def test_read_entries_refuses_an_invalid_shape(tmp_path, content):
    path = tmp_path / "a.json"
    path.write_text(content if isinstance(content, str) else json.dumps(content, ensure_ascii=False), encoding="utf-8")
    assert read_entries(path) is None


def test_read_entries_refuses_a_missing_file(tmp_path):
    assert read_entries(tmp_path / "nope.json") is None


def test_fake_names_round_trip_through_a_comma():
    # Task 8 writes English names into the second slot, so a name holding a comma must survive render -> parse
    entries = [
        {"name": "Suzume, elder", "message": "a"},
        {"names": ["鈴芽", "Suzume, the elder"], "message": "b"},
    ]
    assert parse(render(entries)) == entries


def test_fake_insertlocal_refuses_a_slot_change(tmp_path):
    # VNTextPatch refuses a change in the slot count by writing an empty file and saying so; Task 8 guards against it
    script_dir, json_dir, out_dir = tmp_path / "script", tmp_path / "json", tmp_path / "out"
    for folder in (script_dir, json_dir, out_dir):
        folder.mkdir()
    (script_dir / "a.ast").write_bytes(render([{"name": "鈴芽", "message": "a"}]))
    (json_dir / "a.json").write_text(
        json.dumps([{"names": ["鈴芽", "Suzume"], "message": "a"}], ensure_ascii=False), encoding="utf-8"
    )
    done = subprocess.run(
        [sys.executable, str(Path(__file__).parents[2] / "fake_artemis_vntextpatch.py"),
         "insertlocal", str(script_dir), str(json_dir), str(out_dir)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    assert done.returncode == 0
    assert "Translation type mismatch" in done.stdout
    assert (out_dir / "a.ast").read_bytes() == b""
