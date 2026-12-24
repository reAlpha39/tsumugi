import hashlib
import json
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines import ADAPTERS, detect
from app.engines.base import ImportFailed
from app.engines.catsystem2.adapter import CatSystem2Adapter
from app.engines.import_log import ImportCancelled
from app.engines.nscripter2.adapter import META_FILE, NOT_BUILT, NScripter2Adapter
from tests.engines.nscripter2.helpers import ROOT, SYSTEM, UI, script, write_game

SCENES = script("@s00", "　朝だ。", "[鮎/10000]「おはよう」", "@s01", 'select "行く",@a,"やめる",@b', "あ\\nい", "　夜だ。")
HEART_RULE = 'str=str:replace("〓","❤")'


def make_game(folder, change=None, loose=None):
    """`change` replaces files of the archive; None removes one."""
    files = {"root.lua": ROOT, "system.lua": SYSTEM, "00.txt": UI, "02.txt": SCENES, **(change or {})}
    return write_game(folder, {"00.ns2": {k: v for k, v in files.items() if v is not None}}, loose)


def run(game, workdir, **kw):
    return NScripter2Adapter(load_settings()).import_scripts(game, None, workdir, {}, frozenset(), None, **kw)


def sources(result):
    return [m.source_raw for f in result.files for m in f.messages]


def record(workdir):
    return json.loads((workdir / "source.new" / META_FILE).read_text(encoding="utf-8"))


def snapshot(folder):
    return {p.name: p.read_bytes() for p in folder.iterdir()}


def test_a_game_is_detected_after_catsystem2(tmp_path):
    assert isinstance(detect(load_settings(), make_game(tmp_path / "game")), NScripter2Adapter)
    assert ADAPTERS.index(NScripter2Adapter) == ADAPTERS.index(CatSystem2Adapter) + 1


def test_each_scene_is_a_file_with_its_lines(tmp_path):
    result = run(make_game(tmp_path / "game"), tmp_path)
    got = [(f.relative_path, [(m.ordinal, m.line_type, m.speaker_raw, m.source_raw) for m in f.messages])
           for f in result.files]
    assert got == [
        ("02_s00", [(0, "narration", None, "朝だ。"), (1, "dialogue", "鮎", "「おはよう」")]),
        ("02_s01", [(0, "choice", None, "行く"), (1, "choice", None, "やめる"), (3, "narration", None, "夜だ。")]),
    ]
    assert result.files[0].source_sha256 == hashlib.sha256(SCENES).hexdigest()
    assert result.unreadable == []
    guard = [e for e in result.events if e["kind"] == "guard"]
    assert [e["message"] for e in guard] == [
        "left out 1 line(s), which stay Japanese: 02.txt line 6: unknown code in 'あ\\\\nい'"
    ]
    assert guard[0]["data"]["left_out"] == ["02.txt line 6: unknown code in 'あ\\\\nい'"]
    assert result.events[0]["message"] == "reading 00.ns2"
    assert result.events[-1]["message"] == "imported 2 scene(s), 5 line(s)"
    assert result.events[-1]["decision"] is True


def test_only_twenty_left_out_lines_are_named(tmp_path):
    result = run(make_game(tmp_path / "game", {"02.txt": script("　朝だ。", *["あ\\nい"] * 22)}), tmp_path)
    guard = next(e for e in result.events if e["kind"] == "guard")
    assert guard["message"].startswith("left out 22 line(s)") and guard["message"].endswith(", and 2 more")
    assert guard["message"].count("02.txt line ") == 20 and len(guard["data"]["left_out"]) == 22


def test_the_hash_covers_the_tag_and_the_raw_text(tmp_path):
    def hashes(name, data):
        result = run(make_game(tmp_path / name, {"02.txt": data}), tmp_path / f"{name}-work")
        return [m.source_hash for f in result.files for m in f.messages]

    before = hashes("a", SCENES)
    assert before[1] == hashlib.sha256("鮎/10000\0「おはよう」".encode()).hexdigest()
    revoiced = hashes("b", SCENES.replace(b"10000", b"10001"))
    assert [x == y for x, y in zip(before, revoiced)] == [True, False, True, True, True]
    assert hashes("c", script("; note") + SCENES) == before


def test_the_import_stages_what_build_needs(tmp_path):
    game = make_game(tmp_path / "game")
    before = snapshot(game)
    run(game, tmp_path)
    stage = tmp_path / "source.new"
    assert sorted(p.name for p in stage.iterdir()) == sorted(["02.txt", "system.lua", META_FILE])
    assert (stage / "02.txt").read_bytes() == SCENES and (stage / "system.lua").read_bytes() == SYSTEM
    assert record(tmp_path) == {
        "box": [30, 5],
        "archives": [{"name": "00.ns2", "size": (game / "00.ns2").stat().st_size}],
        "loose": {},
        "origins": {"02.txt": "00.ns2", "system.lua": "00.ns2"},
    }
    assert snapshot(game) == before


def test_loose_files_are_recorded(tmp_path):
    result = run(make_game(tmp_path / "game", loose={"system.lua": SYSTEM, "root.lua": ROOT}), tmp_path)
    sha = {name: hashlib.sha256(data).hexdigest() for name, data in (("system.lua", SYSTEM), ("root.lua", ROOT))}
    assert record(tmp_path)["loose"] == sha
    assert record(tmp_path)["origins"] == {"02.txt": "00.ns2", "system.lua": "loose"}
    assert result.events[0]["message"] == "reading 00.ns2 and 2 loose file(s)"


def test_our_installed_files_are_not_read(tmp_path):
    game = make_game(tmp_path / "game", loose={"02.txt": b"english"})
    result = run(game, tmp_path, installed_files={"02.txt": hashlib.sha256(b"english").hexdigest()})
    assert sources(result)[0] == "朝だ。"
    assert "02.txt" not in record(tmp_path)["loose"]
    assert "skipped 02.txt: it is our own patch" in [e["message"] for e in result.events]


def test_a_script_that_cannot_be_decoded_is_reported(tmp_path):
    result = run(make_game(tmp_path / "game", {"03.txt": b"\x82\r\n"}), tmp_path)
    assert result.unreadable == ["03.txt"]
    assert [f.relative_path for f in result.files] == ["02_s00", "02_s01"]
    assert any(e["kind"] == "guard" and "03.txt: line 1 is not valid Shift-JIS" in e["message"] for e in result.events)


@pytest.mark.parametrize(("rule", "heart"), [(HEART_RULE, "♥"), (f"--{HEART_RULE}", "〓")])
def test_hearts_follow_root_lua(tmp_path, rule, heart):
    change = {"root.lua": ROOT + f"{rule}\r\n".encode(), "02.txt": script("好き〓")}
    assert sources(run(make_game(tmp_path / "game", change), tmp_path)) == [f"好き{heart}"]


@pytest.mark.parametrize(("change", "reason"), [
    ({"system.lua": None}, "no system.lua"),
    ({"root.lua": b"basic.utf8_flag=1\r\n"}, "UTF-8"),
    ({"02.txt": script("wait 10")}, "no script with any text found"),
])
def test_an_import_that_cannot_work_says_why(tmp_path, change, reason):
    (tmp_path / "source").mkdir()
    (tmp_path / "source" / "kept").write_bytes(b"old")
    with pytest.raises(ImportFailed, match=reason) as failure:
        run(make_game(tmp_path / "game", change), tmp_path)
    assert [e["kind"] for e in failure.value.events].count("failed") == 1
    assert failure.value.events[-1]["kind"] == "failed"
    assert not (tmp_path / "source.new").exists()
    assert snapshot(tmp_path / "source") == {"kept": b"old"}


def test_an_unknown_box_is_logged(tmp_path):
    result = run(make_game(tmp_path / "game", {"00.txt": script("wait 1")}), tmp_path)
    assert record(tmp_path)["box"] is None
    assert ("guard", "Build will refuse: the game's 00.txt does not say how big its text box is") in [
        (e["kind"], e["message"]) for e in result.events
    ]


def test_stop_leaves_nothing(tmp_path):
    with pytest.raises(ImportCancelled):
        run(make_game(tmp_path / "game"), tmp_path, cancelled=lambda: True)
    assert not (tmp_path / "source.new").exists()


@pytest.mark.parametrize("stop_at", [2, 4], ids=["before-a-script", "before-the-record"])
def test_stop_while_staging_leaves_source_as_it_was(tmp_path, stop_at):
    (tmp_path / "source").mkdir()
    (tmp_path / "source" / "kept").write_bytes(b"old")
    staged = []  # whether `source.new` was there at each poll: start, `00.txt`, `02.txt`, the record

    def cancelled():
        staged.append((tmp_path / "source.new").exists())
        return len(staged) == stop_at

    with pytest.raises(ImportCancelled):
        run(make_game(tmp_path / "game"), tmp_path, cancelled=cancelled)
    assert staged == [False, True, True, True][:stop_at]
    assert not (tmp_path / "source.new").exists()
    assert snapshot(tmp_path / "source") == {"kept": b"old"}


def test_a_stage_that_cannot_be_written_says_why(tmp_path, monkeypatch):
    def full(*_):
        raise OSError("disk full")

    game = make_game(tmp_path / "game")
    monkeypatch.setattr(Path, "write_bytes", full)
    with pytest.raises(ImportFailed) as failure:
        run(game, tmp_path)
    assert failure.value.reason == "cannot stage the import: disk full"
    assert not (tmp_path / "source.new").exists()


def test_part_one_does_not_build(tmp_path):
    adapter = NScripter2Adapter(load_settings())
    for call in (lambda: adapter.export_scripts(tmp_path, {}, {}, tmp_path / "out"),
                 lambda: adapter.build_patch(tmp_path, tmp_path, tmp_path),
                 lambda: adapter.install_patch(tmp_path, tmp_path, False, None, None)):
        with pytest.raises(RuntimeError, match=NOT_BUILT):
            call()
    assert adapter.uninstall_patch(tmp_path, None, None, False) is None
