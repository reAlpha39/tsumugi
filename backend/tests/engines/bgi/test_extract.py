import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.engines.bgi.adapter import BGI_MAGIC
from app.engines.bgi.extract import SYSTEM_ARCHIVES, Script, extract_scripts, is_script_archive, read_one
from app.engines.kirikiri.scn import VNTEXTPATCH

FIXTURES = Path(__file__).parents[2] / "fixtures/bgi"
FAKE_GARBRO = Path(__file__).parents[2] / "fake_garbro.py"
FAKE_VNTEXTPATCH = Path(__file__).parents[2] / "fake_bgi_vntextpatch.py"

SCENE_A = (FIXTURES / "scene_a.bgi").read_bytes()
SCENE_B = (FIXTURES / "scene_b.bgi").read_bytes()
SCRIPT_MAGIC = b"BurikoCompiledScript"
EMPTY_SCRIPT = SCRIPT_MAGIC + b"EMPTY"  # the fake reads this and finds no strings
BROKEN_SCRIPT = SCRIPT_MAGIC + b"CRASH"  # the fake reports the disassembler crash the real tool reports
# `read_one` renames its copy to `script.bgi`, so a call is identified by what it was given.
BYTES = {SCENE_A: "scene_a", SCENE_B: "scene_b", EMPTY_SCRIPT: "empty", BROKEN_SCRIPT: "broken"}


@pytest.fixture
def tools(tmp_path, monkeypatch):
    """GARbro and VNTextPatch replaced by fakes through the `run` callback; `calls` records the `.bgi` files each
    extractlocal call was given."""
    plan = tmp_path / "garbro-plan.json"
    plan.write_text("{}")
    monkeypatch.setenv("FAKE_GARBRO_PLAN", str(plan))
    monkeypatch.setenv("FAKE_VNTEXTPATCH_KNOWN", str(FIXTURES))
    calls = []

    def run(command, cwd):
        if "extractlocal" in command:
            given = [p.read_bytes() for p in Path(command[2]).glob("*.bgi")]
            calls.append([BYTES.get(data, "other") for data in given])
            done = subprocess.run(
                [sys.executable, str(FAKE_VNTEXTPATCH), *command[1:]],
                cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
        else:  # a GARbro call: the fake replaces the real exe in the command
            done = subprocess.run(
                [sys.executable, str(FAKE_GARBRO), *command[1:]],
                cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
            )
        return done.returncode, done.stdout.splitlines()

        # the real command builders resolve the exe under tool_dir; point them at the fakes so no real tool is needed
    tool_dir = tmp_path / "tools"
    (tool_dir / "GARbro").mkdir(parents=True)
    (tool_dir / "VNTextPatch").mkdir(parents=True)
    (tool_dir / "GARbro" / "GARbro.Console.exe").write_bytes(b"")
    (tool_dir / "VNTextPatch" / "VNTextPatch.exe").write_bytes(b"")
    return SimpleNamespace(plan=plan, calls=calls, run=run, settings=Settings(tool_dir=tool_dir))


def bgi_game(tmp_path: Path, tools, archives: dict[str, dict[str, bytes | dict]]) -> Path:
    """A game folder holding one BURIKO ARC20 archive per name, and the entries the fake GARbro reports for it."""
    game = tmp_path / "game"
    game.mkdir()
    plan = {}
    for name, entries in archives.items():
        (game / name).write_bytes(BGI_MAGIC + b"\x00" * 8)
        plan[name] = {"entries": {e: d if isinstance(d, dict) else list(d) for e, d in entries.items()}}
    tools.plan.write_text(json.dumps(plan))
    return game


def run(tmp_path: Path, tools, game: Path) -> tuple[dict[str, Script], list[str], list[str]]:
    log = []
    scripts, unreadable = extract_scripts(tools.settings, game, tmp_path / "work", log.append, tools.run)
    return scripts, unreadable, log


def test_only_archives_whose_first_entry_is_a_script_are_extracted(tmp_path, tools):
    game = bgi_game(
        tmp_path,
        tools,
        {
            "data01000.arc": {"scene_a": SCENE_A},
            "data02000.arc": {"bg01": b"CompressedBG___", "scene_b": SCENE_B},
        },
    )
    scripts, unreadable, _ = run(tmp_path, tools, game)
    assert sorted(scripts) == ["scene_a"]
    assert scripts["scene_a"].data == SCENE_A
    assert unreadable == []


def test_system_archives_are_skipped_by_name(tmp_path, tools):
    # its first entry is a script, so only the name keeps it out
    game = bgi_game(tmp_path, tools, {"system.arc": {"main": SCENE_A}})
    scripts, unreadable, _ = run(tmp_path, tools, game)
    assert (scripts, unreadable, tools.calls) == ({}, [], [])
    assert SYSTEM_ARCHIVES == frozenset({"system.arc", "sysprg.arc", "sysgrp.arc"})


def test_one_unreadable_script_does_not_lose_the_others(tmp_path, tools):
    game = bgi_game(tmp_path, tools, {"data01000.arc": {"scene_a": SCENE_A, "broken": BROKEN_SCRIPT, "scene_b": SCENE_B}})
    scripts, unreadable, _ = run(tmp_path, tools, game)
    assert sorted(scripts) == ["scene_a", "scene_b"]
    assert unreadable == ["broken"]


def test_the_unreadable_names_are_reported(tmp_path, tools):
    game = bgi_game(tmp_path, tools, {"data01000.arc": {"broken": BROKEN_SCRIPT, "scene_a": SCENE_A}})
    _, unreadable, log = run(tmp_path, tools, game)
    assert unreadable == ["broken"]
    assert "VNTextPatch could not read broken" in log


def test_each_script_is_read_in_its_own_vntextpatch_call(tmp_path, tools):
    # a batch aborts on the first script it cannot read and writes no JSON for any of them
    game = bgi_game(tmp_path, tools, {"data01000.arc": {"scene_a": SCENE_A, "scene_b": SCENE_B}})
    run(tmp_path, tools, game)
    assert tools.calls == [["scene_a"], ["scene_b"]]


def test_a_script_with_no_strings_returns_an_empty_list_not_none(tmp_path, tools):
    assert read_one(tools.settings, EMPTY_SCRIPT, tmp_path / "work", tools.run) == []
    assert read_one(tools.settings, BROKEN_SCRIPT, tmp_path / "work", tools.run) is None
    assert read_one(tools.settings, SCENE_A, tmp_path / "work", tools.run) == json.loads(
        (FIXTURES / "scene_a.json").read_text(encoding="utf-8")
    )


def test_a_script_with_no_strings_is_kept_and_is_not_unreadable(tmp_path, tools):
    game = bgi_game(tmp_path, tools, {"data01000.arc": {"flow": EMPTY_SCRIPT, "scene_a": SCENE_A}})
    scripts, unreadable, _ = run(tmp_path, tools, game)
    assert sorted(scripts) == ["flow", "scene_a"]
    assert unreadable == []


def test_duplicate_entry_names_are_resolved_by_the_later_archive(tmp_path, tools):
    game = bgi_game(tmp_path, tools, {"data01000.arc": {"scene": SCENE_A}, "data02000.arc": {"scene": SCENE_B}})
    scripts, _, _ = run(tmp_path, tools, game)
    assert {name: script.data for name, script in scripts.items()} == {"scene": SCENE_B}


def test_an_archive_garbro_cannot_read_is_reported_not_silently_skipped(tmp_path, tools):
    # "unknown format" is GARbro saying it cannot read the archive, not that it holds nothing
    game = bgi_game(tmp_path, tools, {"data01000.arc": {"scene_a": SCENE_A}})
    tools.plan.write_text(json.dumps({"data01000.arc": "unknown"}))
    scripts, unreadable, log = run(tmp_path, tools, game)
    assert scripts == {}
    assert unreadable == ["data01000.arc"]
    assert "Could not read data01000.arc; its entries are reported unread" in log


def test_an_unsafe_entry_name_skips_its_archive_and_writes_nothing_outside(tmp_path, tools):
    game = bgi_game(tmp_path, tools, {"data01000.arc": {"scene_a": SCENE_A, "../evil": SCENE_B}})
    scripts, _, log = run(tmp_path, tools, game)
    assert scripts == {}
    assert "Skipped data01000.arc: unsafe entry name ../evil" in log
    assert not (tmp_path / "evil").exists()


def test_entries_that_are_not_scripts_are_left_out_of_a_script_archive(tmp_path, tools):
    game = bgi_game(tmp_path, tools, {"data01000.arc": {"scene_a": SCENE_A, "voice01": b"OggS"}})
    scripts, unreadable, _ = run(tmp_path, tools, game)
    assert sorted(scripts) == ["scene_a"]
    assert unreadable == []


def test_a_listed_entry_garbro_did_not_write_is_reported_unread(tmp_path, tools):
    # GARbro listed it and exited 0 but wrote no file (a name decoded differently from the one on disk, say): the
    # entry sits in a script archive, so it may be a scene, and it must not vanish without a word
    game = bgi_game(tmp_path, tools, {"data01000.arc": {"scene_a": SCENE_A, "scene_b": {"missing": True}}})
    scripts, unreadable, log = run(tmp_path, tools, game)
    assert sorted(scripts) == ["scene_a"]
    assert unreadable == ["scene_b"]
    assert "Skipped data01000.arc/scene_b: GARbro wrote no file for it" in log


def test_a_script_archive_garbro_cannot_extract_is_reported_unread(tmp_path, tools):
    # an archive that will not come out must not look like one with nothing in it
    game = bgi_game(tmp_path, tools, {"data01000.arc": {"scene_a": SCENE_A, "scene_b": SCENE_B}})
    plan = json.loads(tools.plan.read_text())
    plan["data01000.arc"]["extract_exit"] = 1
    tools.plan.write_text(json.dumps(plan))
    scripts, unreadable, log = run(tmp_path, tools, game)
    # the probe's own extraction fails first, so the archive is reported by name: its entries were never listed
    assert (scripts, unreadable) == ({}, ["data01000.arc"])
    assert "Could not read data01000.arc; its entries are reported unread" in log


def test_is_script_archive_probes_only_the_first_entry(tmp_path, tools):
    game = bgi_game(tmp_path, tools, {"data01000.arc": {"scene_a": SCENE_A}, "data02000.arc": {"bg01": b"CompressedBG___"}})
    work = tmp_path / "work"
    assert is_script_archive(tools.settings, game / "data01000.arc", work, tools.run) is True
    assert is_script_archive(tools.settings, game / "data02000.arc", work, tools.run) is False


def test_a_malformed_sidecar_does_not_end_the_extraction(tmp_path, tools):
    # a crash mid-write leaves a partial JSON; that script is unread, the others still import
    def run(command, cwd):
        if "extractlocal" in command:
            given = [p.read_bytes() for p in Path(command[2]).glob("*.bgi")]
            if given and given[0] == SCENE_A:
                Path(command[3]).mkdir(parents=True, exist_ok=True)
                (Path(command[3]) / "script.json").write_text('{"name": "trunc', encoding="utf-8")
                return 0, []
        return tools.run(command, cwd)

    game = bgi_game(tmp_path, tools, {"data01000.arc": {"scene_a": SCENE_A, "scene_b": SCENE_B}})
    log = []
    scripts, unreadable = extract_scripts(tools.settings, game, tmp_path / "work", log.append, run)
    assert sorted(scripts) == ["scene_b"]
    assert unreadable == ["scene_a"]


def test_a_failed_archive_is_reported_by_name_even_when_another_archive_supplies_the_same_entry(tmp_path, tools):
    # the later archive wins the shared entry, but the earlier one still could not be read and must be named once
    game = bgi_game(tmp_path, tools, {"data01000.arc": {"scene": SCENE_A}, "data02000.arc": {"scene": SCENE_B}})
    plan = json.loads(tools.plan.read_text())
    plan["data01000.arc"]["extract_exit"] = 1
    tools.plan.write_text(json.dumps(plan))
    scripts, unreadable = extract_scripts(tools.settings, game, tmp_path / "work", lambda _m: None, tools.run)[:2]
    assert {name: script.data for name, script in scripts.items()} == {"scene": SCENE_B}
    assert unreadable == ["data01000.arc"]


def test_extract_scripts_returns_each_scripts_entries(tmp_path, tools):
    game = bgi_game(tmp_path, tools, {"data01000.arc": {"scene_a": SCENE_A, "flow": EMPTY_SCRIPT}})
    scripts, _, _ = run(tmp_path, tools, game)
    assert scripts["scene_a"].entries == json.loads((FIXTURES / "scene_a.json").read_text(encoding="utf-8"))
    assert scripts["scene_a"].entries  # a script with text has entries
    assert scripts["flow"].entries == []


def test_extract_scripts_does_not_log_each_readable_script(tmp_path, tools):
    game = bgi_game(tmp_path, tools, {"data01000.arc": {"scene_a": SCENE_A, "scene_b": SCENE_B}})
    _, _, log = run(tmp_path, tools, game)
    assert log and not [line for line in log if line.startswith("Read ")]
