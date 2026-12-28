"""Which Yu-ris scripts lead to which."""

import json
import struct

from app.engines.yuris.script_flow import read_flow
from tests.helpers.ybn import build_ybn, build_ysc, const, jump, text, var
from tests.helpers.ypf import build_ypf

NAMES = ("WORD", "RETURNCODE", "GOSUB", "GO", "LET", "IF", "ELSE", "IFBLEND", "IFEND", "LOOP", "RETURN", "END")
SCENE = [("WORD", [text("「やあ」")]), ("RETURN", [])]


def _flow(tmp_path, labels: dict[str, tuple[int, int]], scripts: dict[int, list]) -> dict[int, list[int]]:
    """The links of a game whose labels are {name: (script, command)}; `yst00001.ybn` is script 1."""
    (tmp_path / "ysc.ybn").write_bytes(build_ysc(NAMES))
    for number, commands in scripts.items():
        (tmp_path / f"yst{number:05}.ybn").write_bytes(build_ybn(commands, names=NAMES))
    rows = b"".join(bytes([len(name)]) + name.encode() + struct.pack("<IIHH", 0, command, script, 0)
                    for name, (script, command) in labels.items())
    build_ypf(tmp_path / "ysbin.ypf", {"ysbin/ysl.ybn": struct.pack("<4sII256I", b"YSLB", 500, len(labels), *[0] * 256) + rows})
    (tmp_path / "archives.json").write_text(json.dumps({"archives": [str(tmp_path / "ysbin.ypf")]}), encoding="utf-8")
    return read_flow(tmp_path, {number: f"yst{number:05}.ybn" for number in scripts})


def test_scenes_a_script_calls_follow_each_other_and_an_engine_call_is_none(tmp_path):
    labels = {"a": (2, 0), "b": (3, 0), "fade": (4, 0)}
    main = [("GOSUB", [const("#a")]), ("GOSUB", [const("#fade")]), ("GOSUB", [const("#b")]), ("END", [])]
    assert _flow(tmp_path, labels, {1: main, 2: SCENE, 3: SCENE, 4: [("RETURN", [])]}) == {1: [2], 2: [3]}


def test_a_scene_that_comes_back_to_the_label_behind_the_jump_is_followed_by_the_next(tmp_path):
    labels = {"a": (2, 0), "b": (3, 0), "_es.lbl.1": (1, 1)}
    main = [("GO", [const("#a")]), ("GO", [const("#b")]), ("GO", [const("#a")])]
    assert _flow(tmp_path, labels, {1: main, 2: SCENE, 3: SCENE}) == {1: [2], 2: [3]}


def test_the_branches_of_a_condition_are_a_fork(tmp_path):
    labels = {"a": (2, 0), "b": (3, 0), "c": (4, 0), "d": (5, 0)}
    main = [("GOSUB", [const("#a")]), ("IF", [var(), jump(4), jump(6)]), ("GOSUB", [const("#b")]),
            ("IFBLEND", []), ("ELSE", []), ("GOSUB", [const("#c")]), ("IFEND", []), ("GOSUB", [const("#d")]), ("END", [])]
    assert _flow(tmp_path, labels, {1: main, **dict.fromkeys(range(2, 6), SCENE)}) == {
        1: [2], 2: [3, 4], 3: [5], 4: [5]}


def test_a_label_a_choice_keeps_is_a_way_on(tmp_path):
    main = [("LET", [const("#a")]), ("LET", [const("#b")]), ("GO", [var()])]
    assert _flow(tmp_path, {"a": (2, 0), "b": (3, 0)}, {1: main, 2: SCENE, 3: SCENE}) == {1: [2, 3]}


def test_a_list_no_script_goes_to_is_not_played(tmp_path):
    main = [("GO", [const("#a")]), ("GOSUB", [const("#b")]), ("GOSUB", [const("#a")]), ("END", [])]
    labels = {"a": (2, 0), "b": (3, 0), "test_all": (1, 1)}
    assert _flow(tmp_path, labels, {1: main, 2: SCENE, 3: SCENE}) == {1: [2]}
    started = {4: [("GO", [const("#test_all")])]}
    assert _flow(tmp_path, labels, {1: main, 2: SCENE, 3: SCENE, **started}) == {1: [2, 3], 3: [2], 4: [1]}


def test_a_game_that_cannot_be_read_has_no_links(tmp_path):
    assert read_flow(tmp_path, {1: "yst00001.ybn"}) == {}
    assert _flow(tmp_path, {"a": (2, 0)}, {1: [("GO", [const("#a")])], 2: SCENE}) == {1: [2]}
    (tmp_path / "yst00001.ybn").write_bytes(b"broken")
    assert read_flow(tmp_path, {1: "yst00001.ybn", 2: "yst00002.ybn", 3: "yst00003.ybn"}) == {}
