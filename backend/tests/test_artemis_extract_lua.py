"""The Artemis extraction's Lua pass: `scenario/*.lua` entries come out of GARbro and are parsed in-process, beside the
`.ast` ones, into the same `Extracted` dicts, so the job stages `<rel>` + `<rel>.json` for both kinds.

The fixtures are the invented `.lua` the reader's own tests use; no text here is from a game.
"""

import json

import pytest

from app.artemis_extract import _write_stage
from app.engines.artemis.extract import Extracted, extract_scripts
from app.engines.base import ImportFailed
from tests.engines.artemis.conftest import tools  # noqa: F401  the fakes live with the Artemis tests
from tests.engines.artemis.helpers import SCENE_A, artemis_game, render
from tests.engines.artemis.test_lua_scenario import ANN, _block, _file, _tags

LUMP = "root.pfs.002"
ONE = _file(_block(1, text="one", tags=_tags(ANN)), _block(2, text="two"))  # a named message and a narration
ONE_ENTRIES = [{"name": "Ann", "message": "one"}, {"message": "two"}]
# a scenario by name and by bytes, but a quoted message is outside the grammar
OUTSIDE = b'scenario["a"] = {\r\n[1] = {\r\n["text"] = {"one"},\r\n},\r\n}\r\n'
LABEL = b'labels = {\r\n["a"] = 1,\r\n}\r\n'  # the game's own `scenario/label.lua` is a label index, not a script


def game(tmp_path, tools, archives: dict[str, dict[str, bytes]]):
    return artemis_game(tmp_path / "game", archives=archives, plan=tools.plan)


def extract(tmp_path, tools, folder) -> tuple[Extracted, list[str]]:
    log: list[str] = []
    return extract_scripts(tools.settings, folder, tmp_path / "work", log.append, tools.run), log


def test_a_scenario_lua_is_extracted_and_parsed_without_a_tool(tmp_path, tools):
    folder = game(tmp_path, tools, {LUMP: {r"scenario\01\a.lua": ONE}})
    found, log = extract(tmp_path, tools, folder)
    assert list(found.scripts) == ["scenario/01/a.lua"]
    assert found.scripts["scenario/01/a.lua"] == ONE  # the raw bytes, for the export to write back into
    assert found.entries == {"scenario/01/a.lua": ONE_ENTRIES}
    assert found.unreadable == []
    assert tools.calls == []  # no VNTextPatch call: the Lua pass parses in-process
    assert "Extracted 1 scripts from root.pfs.002" in log


def test_a_system_lua_beside_it_is_not_extracted(tmp_path, tools):
    # `system/csv.lua` is Lua in the same archive, and it is not a scenario: it must never be staged
    folder = game(tmp_path, tools, {LUMP: {r"scenario\01\a.lua": ONE, r"system\csv.lua": b"csv = {}\r\n"}})
    found, _ = extract(tmp_path, tools, folder)
    assert list(found.scripts) == ["scenario/01/a.lua"]
    assert tools.garbro == [[r"scenario\01\a.lua"]]


def test_a_lua_the_reader_refuses_costs_only_itself(tmp_path, tools):
    folder = game(tmp_path, tools, {LUMP: {r"scenario\01\a.lua": ONE, r"scenario\01\bad.lua": OUTSIDE}})
    found, log = extract(tmp_path, tools, folder)
    assert list(found.scripts) == ["scenario/01/a.lua"]
    assert found.entries == {"scenario/01/a.lua": ONE_ENTRIES}
    assert found.unreadable == ["scenario/01/bad.lua"]
    assert "The Lua reader could not read scenario/01/bad.lua" in " ".join(log)


def test_label_lua_is_skipped_and_not_reported_unreadable(tmp_path, tools):
    folder = game(tmp_path, tools, {LUMP: {r"scenario\label.lua": LABEL, r"scenario\01\a.lua": ONE}})
    found, log = extract(tmp_path, tools, folder)
    assert list(found.scripts) == ["scenario/01/a.lua"]
    assert found.unreadable == []
    assert "Skipped scenario/label.lua: not a scenario table" in log


def test_label_lua_alone_fails_naming_it(tmp_path, tools):
    # nothing readable at all must say what it looked at, not import an empty project
    folder = game(tmp_path, tools, {LUMP: {r"scenario\label.lua": LABEL}})
    with pytest.raises(ImportFailed) as failed:
        extract(tmp_path, tools, folder)
    assert failed.value.reason == "could not read any story script: scenario/label.lua"


def test_a_lua_holding_no_blocks_is_a_stub(tmp_path, tools):
    stub = b'scenario["a"] = {\r\n}\r\n'
    folder = game(tmp_path, tools, {LUMP: {r"scenario\01\empty.lua": stub}})
    found, _ = extract(tmp_path, tools, folder)
    assert list(found.scripts) == ["scenario/01/empty.lua"]  # read, and not an error, though it holds no text
    assert found.entries == {"scenario/01/empty.lua": []}
    assert found.unreadable == []


def test_an_archive_with_neither_ast_nor_lua_is_skipped_not_failed(tmp_path, tools):
    folder = game(
        tmp_path,
        tools,
        {"media.pfs": {r"image\bg.png": b"\x89PNG"}, LUMP: {r"scenario\01\a.lua": ONE}},
    )
    found, log = extract(tmp_path, tools, folder)
    assert list(found.scripts) == ["scenario/01/a.lua"]
    assert found.unreadable == []
    assert "Skipped media.pfs: no story scripts" in log


def test_a_game_with_both_kinds_stages_both(tmp_path, tools):
    folder = game(
        tmp_path,
        tools,
        {LUMP: {r"script\scene_a.ast": render(SCENE_A), r"scenario\01\a.lua": ONE}},
    )
    found, _ = extract(tmp_path, tools, folder)
    assert list(found.scripts) == ["scenario/01/a.lua", "script/scene_a.ast"]
    assert found.entries == {"scenario/01/a.lua": ONE_ENTRIES, "script/scene_a.ast": SCENE_A}
    assert [len(call) for call in tools.calls] == [1]  # only the `.ast` goes through VNTextPatch
    assert tools.garbro == [[r"script\scene_a.ast", r"scenario\01\a.lua"]]


def test_a_lua_a_later_archive_supplies_wins(tmp_path, tools):
    other = _file(_block(1, text="three"))
    folder = game(tmp_path, tools, {"a.pfs": {r"scenario\01\a.lua": ONE}, "b.pfs": {r"scenario\01\a.lua": other}})
    found, log = extract(tmp_path, tools, folder)
    assert found.entries == {"scenario/01/a.lua": [{"message": "three"}]}
    assert "scenario/01/a.lua in b.pfs replaces scenario/01/a.lua from an earlier archive" in log


def test_the_stage_writes_a_lua_beside_its_sidecar(tmp_path):
    # the job's folder layout is the same for both kinds: `<rel>` and `<rel>.json` at the entry's own path
    got = Extracted({"scenario/01/a.lua": ONE}, {"scenario/01/a.lua": ONE_ENTRIES}, [])
    _write_stage(tmp_path / "stage", got)
    assert (tmp_path / "stage/scenario/01/a.lua").read_bytes() == ONE
    written = (tmp_path / "stage/scenario/01/a.lua.json").read_text(encoding="utf-8")
    assert json.loads(written) == ONE_ENTRIES
