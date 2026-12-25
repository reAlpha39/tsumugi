from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines import ADAPTERS, detect
from app.engines.advhd.adapter import AdvhdAdapter
from app.engines.base import ExportMessage, ImportFailed, StaleExport, promote_source
from app.engines.import_log import ImportCancelled
from app.engines.nscripter2.adapter import NScripter2Adapter
from app.engines.tyranoscript import build, english
from app.engines.tyranoscript.adapter import META_FILE, TyranoScriptAdapter
from app.engines.tyranoscript.electron import CHECKED
from app.engines.tyranoscript.game_files import MARKER
from tests.engines.tyranoscript.helpers import make_electron_exe, write_game
from tests.engines.tyranoscript.test_game_files import patched

CONFIG = ";defaultFontSize=24 // size\n;defaultLineSpacing=8\n".encode()
CHARAS = '[chara_new name="zi" jname="ジク"]\n[chara_new name="t" jname="  "]\n'
TITLE = (CHARAS + '[position layer="message0" left=20 top=500 width=1240 height=200]\n'
         '[position layer=message0 margint="45" marginl="50" marginr="70" marginb="60"]\n').encode()
FILES = {
    "data/system/Config.tjs": CONFIG,
    "data/scenario/title.ks": TITLE,
    "data/scenario/a.ks": b"\xff\xfe" + '#zi\r\n「やあ」[r]　ねえ\r\n[l][cm]\r\n#t\r\n朝だ。\r\n[l][cm]\r\n'.encode("utf-16-le"),
    "data/scenario/sub/a.ks": '#ジク\nどれ？[l]\n[glink text="はい" target=*x][s]\n#村人\n……[l]\n'.encode(),
    "data/scenario/menu.ks": b"stray\n[s]\n",
}
BOX_GUARD = "the game does not say how big its text box is; check Settings > Text box"


def make_game(folder: Path, change: Mapping[str, bytes | None] = {}) -> Path:
    """`change` replaces files of the archive; None removes one."""
    files = {**FILES, **change}
    return write_game(folder, {name: data for name, data in files.items() if data is not None})


def run(game: Path, workdir: Path, **kw):
    return TyranoScriptAdapter(load_settings()).import_scripts(game, None, workdir, {}, frozenset(), None, **kw)


def lines(result) -> dict[str, list[tuple[str, str | None, str]]]:
    return {f.relative_path: [(m.line_type, m.speaker_raw, m.source_raw) for m in f.messages] for f in result.files}


def record(workdir: Path) -> dict:
    return json.loads((workdir / "source.new" / META_FILE).read_text(encoding="utf-8"))


def guards(result) -> list[str]:
    return [e["message"] for e in result.events if e["kind"] == "guard"]


def test_a_game_that_checks_its_archive_is_refused(tmp_path):
    game = make_game(tmp_path / "game")
    (game / "game.exe").write_bytes(make_electron_exe())
    with pytest.raises(ImportFailed) as failed:
        run(game, tmp_path)
    assert failed.value.reason == CHECKED
    assert failed.value.events[-1]["message"] == CHECKED
    assert not (tmp_path / "source.new").exists()


def test_the_import(tmp_path):
    game = make_game(tmp_path / "game")
    result = run(game, tmp_path)

    assert [f.relative_path for f in result.files] == ["a.ks", "sub_a.ks"]
    assert lines(result) == {
        "a.ks": [("dialogue", "ジク", "「やあ」[r]　ねえ"), ("narration", None, "朝だ。")],
        "sub_a.ks": [("dialogue", "ジク", "どれ？"), ("choice", None, "はい"), ("dialogue", "村人", "……")],
    }
    assert [m.ordinal for m in result.files[1].messages] == [0, 1, 2]
    assert result.files[0].source_sha256 == hashlib.sha256(FILES["data/scenario/a.ks"]).hexdigest()
    first = result.files[0].messages[0]
    assert first.source_hash == hashlib.sha256("zi\0「やあ」[r]　ねえ".encode()).hexdigest()
    assert result.unreadable == []
    assert result.needs_unencrypted_dll is False

    stage = tmp_path / "source.new"
    staged = {"a.ks": "a.ks", "first.ks": "first.ks", "menu.ks": "menu.ks", "sub_a.ks": "sub/a.ks",
              "title.ks": "title.ks"}
    assert sorted(p.name for p in stage.iterdir()) == [*staged, META_FILE]
    for name, path in staged.items():  # `first.ks` is the made-up engine's own
        assert (stage / name).read_bytes() == FILES.get(f"data/scenario/{path}", b"[s]\n")
    archive = (game / "resources/app.asar").read_bytes()
    assert record(tmp_path) == {
        "size": len(archive),
        "sha256": hashlib.sha256(archive).hexdigest(),
        "font_size": 24,
        "scripts": {name: f"data/scenario/{path}" for name, path in staged.items()},
    }

    assert result.events[0]["message"] == "reading resources/app.asar"
    assert [e["message"] for e in result.events if e["kind"] == "info" and e["message"].endswith("村人")]
    assert not any("ジク" in e["message"] for e in result.events)
    assert result.events[-1]["message"] == "imported 2 script(s), 5 line(s)"
    assert result.events[-1]["decision"] is True
    assert guards(result) == []


def test_events_are_streamed(tmp_path):
    seen: list[dict] = []
    result = run(make_game(tmp_path / "game"), tmp_path, on_event=seen.append)
    assert seen == result.events


def test_a_message_over_two_lines_is_one_line(tmp_path):
    result = run(make_game(tmp_path / "game", {"data/scenario/a.ks": "あ\nい[l]\n".encode()}), tmp_path)
    assert lines(result)["a.ks"] == [("narration", None, "あい")]
    assert guards(result) == []


def test_two_scripts_that_would_share_a_name(tmp_path):
    result = run(make_game(tmp_path / "game", {"data/scenario/SUB_A.ks": "い[l]\n".encode()}), tmp_path)
    got = lines(result)
    assert sorted(got) == ["SUB_A.ks", "a.ks", "sub_a_2.ks"]
    assert got["SUB_A.ks"] == [("narration", None, "い")]
    assert len(got["sub_a_2.ks"]) == 3
    assert record(tmp_path)["scripts"]["sub_a_2.ks"] == "data/scenario/sub/a.ks"


def by_file(result) -> dict[str, list[tuple[int, str]]]:
    return {f.relative_path: [(m.ordinal, m.source_hash) for m in f.messages] for f in result.files}


@pytest.mark.parametrize("old, new, name", [
    ("data/scenario/sub_a.ks", "data/scenario/sub/a.ks", "sub_a.ks"),  # the newcomer sorts first
    ("data/scenario/sub/a.ks", "data/scenario/SUB_A.ks", "sub_a.ks"),
])
def test_a_script_keeps_its_name_when_another_is_added(tmp_path, old, new, name):
    change = {"data/scenario/sub/a.ks": None, old: "あ[l]\nい[l]\n".encode()}
    first = by_file(run(make_game(tmp_path / "game", change), tmp_path))
    promote_source(tmp_path)

    result = run(make_game(tmp_path / "game", {**change, new: "う[l]\n".encode()}), tmp_path)

    second = by_file(result)
    newcomer = f"{new.removeprefix('data/scenario/').replace('/', '_')[:-3]}_2.ks"
    assert second[name] == first[name]
    assert lines(result)[newcomer] == [("narration", None, "う")]
    assert record(tmp_path)["scripts"][name] == old
    promote_source(tmp_path)
    again = run(make_game(tmp_path / "game", {**change, new: "う[l]\n".encode()}), tmp_path)
    assert by_file(again) == second


@pytest.mark.parametrize("saved", [
    b"not json", b"\xff", pytest.param(b"[" * 100_000, id="deeply nested"), b"[]", b"{}", b'{"scripts": []}',
    b'{"scripts": {"sub_a.ks": "data/scenario/sub/a.ks", "q.ks": 1}}',
    b'{"scripts": {"../zz.ks": "data/scenario/sub/a.ks"}}',
    b'{"scripts": {"sub_a_2.ks": "data/scenario/sub/a.ks", "SUB_A_2.ks": "data/scenario/sub_a.ks"}}',
    *(json.dumps({"scripts": {name: "data/scenario/a.ks"}}).encode()  # names no import could have given
      for name in ("\0.ks", "\ud800.ks", "x" * 300 + ".ks", "a_12345.ks", "A.ks")),
])
def test_a_previous_record_that_makes_no_sense_counts_as_none(tmp_path, saved):
    (tmp_path / "source").mkdir()
    (tmp_path / "source" / META_FILE).write_bytes(saved)
    result = run(make_game(tmp_path / "game"), tmp_path)
    assert [f.relative_path for f in result.files] == ["a.ks", "sub_a.ks"]


def test_a_name_the_last_import_gave_is_kept(tmp_path):
    (tmp_path / "source").mkdir()
    saved = json.dumps({"scripts": {"sub_a_2.ks": "data/scenario/sub/a.ks"}})
    (tmp_path / "source" / META_FILE).write_text(saved, encoding="utf-8")
    result = run(make_game(tmp_path / "game"), tmp_path)
    assert [f.relative_path for f in result.files] == ["a.ks", "sub_a_2.ks"]


def test_a_later_import_reads_the_scripts_in_the_order_a_first_one_does(tmp_path):
    run(make_game(tmp_path / "game"), tmp_path)
    promote_source(tmp_path)
    game = make_game(tmp_path / "game", {"data/scenario/0.ks": '[chara_new name="zi" jname="NEW"]\nう[l]\n'.encode()})

    again, fresh = run(game, tmp_path), run(game, tmp_path / "fresh")

    assert [f.relative_path for f in again.files] == [f.relative_path for f in fresh.files]
    assert lines(again) == lines(fresh)
    assert lines(again)["a.ks"][0][1] == "NEW"


def test_a_script_name_cannot_reach_another_folder_or_drive(tmp_path):
    change = {"data/scenario/..\\x.ks": "あ[l]\n".encode(), "data/scenario/c:x.ks": "い[l]\n".encode()}
    got = lines(run(make_game(tmp_path / "game", change), tmp_path))
    assert got[".._x.ks"] == [("narration", None, "あ")]
    assert got["c_x.ks"] == [("narration", None, "い")]


def test_a_choice_that_reads_as_a_tag_is_left_out_and_named(tmp_path):
    a = 'あ[l]\n[glink text="[はい]" target=*x]\n'.encode()
    result = run(make_game(tmp_path / "game", {"data/scenario/a.ks": a}), tmp_path)
    assert [m.source_raw for m in result.files[0].messages] == ["あ"]
    (guard,) = guards(result)
    assert "a.ks line 2" in guard


def test_the_scripts_own_declaration_of_a_name_wins(tmp_path):
    z = '[chara_new name="zi" jname="ジク改"]\n#zi\nう[l]\n'.encode()
    got = lines(run(make_game(tmp_path / "game", {"data/scenario/z.ks": z}), tmp_path))
    assert got["z.ks"] == [("dialogue", "ジク改", "う")]
    assert got["a.ks"][0][1] == "ジク"


def test_one_bad_script_does_not_stop_the_rest(tmp_path):
    result = run(make_game(tmp_path / "game", {"data/scenario/b.ks": "あ[l]\n".encode("cp932")}), tmp_path)
    assert result.unreadable == ["b.ks"]
    assert not (tmp_path / "source.new" / "b.ks").exists()
    assert "b.ks" not in record(tmp_path)["scripts"]
    assert any("b.ks" in message for message in guards(result))
    assert sorted(lines(result)) == ["a.ks", "sub_a.ks"]


def test_a_line_the_tag_code_would_misread_is_left_out(tmp_path):
    result = run(make_game(tmp_path / "game", {"data/scenario/a.ks": "_;あ[l]い[[x]]う[l]え[l]\n".encode()}), tmp_path)
    assert [(m.ordinal, m.source_raw) for m in result.files[0].messages] == [(2, "え")]
    (guard,) = guards(result)
    assert guard.count("a.ks line 1") == 2


def test_text_the_engine_runs_as_code_is_left_out(tmp_path):
    a = '&f.x[l]あ[r]%y[l][glink text="&f.あ"]い[l]\n'.encode()
    result = run(make_game(tmp_path / "game", {"data/scenario/a.ks": a}), tmp_path)
    assert [(m.ordinal, m.source_raw) for m in result.files[0].messages] == [(3, "い")]
    (guard,) = guards(result)
    assert guard.count("a.ks line 1") == 3


def test_text_that_is_not_imported_is_counted(tmp_path):
    other = '[ptext text="題名"]\n[mtext text="章"]\n[macro name="m"]\nあ\n[endmacro]\n'.encode()
    result = run(make_game(tmp_path / "game", {"data/scenario/other.ks": other}), tmp_path)
    assert any(e["kind"] == "info" and e["message"].startswith("3 piece(s) of Japanese") for e in result.events)
    assert "other.ks" not in lines(result)


def test_a_reimport_gives_the_same_hashes_and_a_change_does_not(tmp_path):
    def hashes(name: str, change: Mapping[str, bytes] = {}) -> list[str]:
        result = run(make_game(tmp_path / name, change), tmp_path / f"{name}-work")
        return [m.source_hash for m in result.files[0].messages]

    a = '#zi\nあ[l]\n'
    before = hashes("one", {"data/scenario/a.ks": a.encode()})
    assert hashes("two", {"data/scenario/a.ks": a.encode()}) == before
    assert hashes("three", {"data/scenario/a.ks": a.replace("あ", "い").encode()}) != before
    assert hashes("four", {"data/scenario/a.ks": a.replace("#zi", "#t").encode()}) != before
    jname = {"data/scenario/a.ks": a.encode(), "data/scenario/title.ks": TITLE.replace("ジク".encode(), "ジ".encode())}
    assert hashes("five", jname) == before


def test_a_game_without_a_box_says_so(tmp_path):
    game = make_game(tmp_path / "game", {"data/scenario/title.ks": CHARAS.encode()})
    result = run(game, tmp_path)
    assert guards(result) == [BOX_GUARD]
    assert record(tmp_path)["font_size"] is None
    assert TyranoScriptAdapter(load_settings()).starting_values(game) == {}


def test_starting_values(tmp_path):
    adapter = TyranoScriptAdapter(load_settings())
    game = make_game(tmp_path / "game", {"data/scenario/b.ks": "あ".encode("cp932")})
    assert adapter.starting_values(game) == {
        "chars_per_line": 90, "lines_per_box": 3, "parser_config": {"bgi_default_font_size": 24},
    }
    (game / "resources/app.asar").write_bytes(b"junk")
    assert adapter.starting_values(game) == {}


@pytest.mark.parametrize("change, reason", [
    ({"data/scenario/a.ks": None, "data/scenario/sub/a.ks": None}, "no script with any Japanese text found"),
    ({MARKER: b'{"original_sha256": "x"}'}, "is a Tsumugi patch"),
])
def test_an_import_that_cannot_work_says_why(tmp_path, change, reason):
    (tmp_path / "source").mkdir()
    (tmp_path / "source/old.ks").write_bytes(b"old")
    (tmp_path / "source.new").mkdir()
    with pytest.raises(ImportFailed, match=reason) as failed:
        run(make_game(tmp_path / "game", change), tmp_path)
    assert [e["kind"] for e in failed.value.events].count("failed") == 1
    assert failed.value.events[-1]["kind"] == "failed"
    assert not (tmp_path / "source.new").exists()
    assert [(p.name, p.read_bytes()) for p in (tmp_path / "source").iterdir()] == [("old.ks", b"old")]


def test_a_script_that_cannot_be_staged_fails_the_import(tmp_path):
    name = f"data/scenario/{'x' * 300}.ks"  # longer than a file name may be
    with pytest.raises(ImportFailed, match="cannot stage the import"):
        run(make_game(tmp_path / "game", {name: "あ[l]\n".encode()}), tmp_path)
    assert not (tmp_path / "source.new").exists()


def test_a_macro_defined_in_another_script_ends_a_message(tmp_path):
    change = {
        "data/scenario/title.ks": TITLE + b'[macro name="lr"][l][r][endmacro]\n',
        "data/scenario/a.ks": "あ[lr]い[lr]\n".encode(),
    }
    result = run(make_game(tmp_path / "game", change), tmp_path)
    assert [m.source_raw for m in result.files[0].messages] == ["あ", "い"]


def test_stop_leaves_nothing(tmp_path):
    with pytest.raises(ImportCancelled):
        run(make_game(tmp_path / "game"), tmp_path, cancelled=lambda: True)
    assert not (tmp_path / "source.new").exists()


@pytest.mark.parametrize("after", [1, 2, 6])  # before a script, and before the record
def test_stop_partway_leaves_nothing(tmp_path, after):
    polls: list[int] = []

    def cancelled() -> bool:
        polls.append(1)
        return len(polls) > after

    with pytest.raises(ImportCancelled):
        run(make_game(tmp_path / "game"), tmp_path, cancelled=cancelled)
    assert not (tmp_path / "source.new").exists()


def test_an_import_over_our_patch_reads_and_records_the_original(tmp_path):
    game = make_game(tmp_path / "game")
    original = (game / "resources/app.asar").read_bytes()
    before = lines(run(game, tmp_path / "before"))
    patched(game, original)
    result = run(game, tmp_path)
    assert result.events[0]["message"] == "reading resources/app.asar.tsumugi-orig"
    assert lines(result) == before
    saved = record(tmp_path)
    assert (saved["size"], saved["sha256"]) == (len(original), hashlib.sha256(original).hexdigest())


def test_each_line_keeps_the_font_size_it_is_drawn_at(tmp_path):
    a = '[font size=30]あ[l][cm]い[l][font size=45][glink text="う" target=*x]\n'.encode()
    result = run(make_game(tmp_path / "game", {"data/scenario/a.ks": a}), tmp_path)
    assert [m.font_size for m in result.files[0].messages] == [30, None, None]


def test_detection(tmp_path):
    assert isinstance(detect(load_settings(), make_game(tmp_path / "game")), TyranoScriptAdapter)
    assert ADAPTERS.index(NScripter2Adapter) < ADAPTERS.index(TyranoScriptAdapter) < ADAPTERS.index(AdvhdAdapter)


def imported_game(tmp_path: Path) -> dict[str, list[ExportMessage]]:
    """The game of `FILES` imported into `tmp_path`, and one English line of `sub_a.ks`."""
    result = run(make_game(tmp_path / "game"), tmp_path)
    promote_source(tmp_path)
    first = result.files[1].messages[0]
    return {"sub_a.ks": [ExportMessage(first.ordinal, first.source_hash, None, "Which?")]}


def export(tmp_path: Path, messages: dict[str, list[ExportMessage]]) -> Path:
    scripts = tmp_path / "build" / "scripts"
    TyranoScriptAdapter(load_settings()).export_scripts(tmp_path, {}, messages, scripts, names={"ジク": "Jikrid"})
    return scripts


def build_it(tmp_path: Path) -> Path:
    build_dir = tmp_path / "build"
    return TyranoScriptAdapter(load_settings()).build_patch(build_dir / "scripts", build_dir, tmp_path)


def test_build_writes_the_changed_scripts_and_the_record(tmp_path):
    messages = imported_game(tmp_path)
    scripts = export(tmp_path, messages)

    assert build_it(tmp_path) == scripts
    want = build.patch_files(tmp_path / "source", messages, {"ジク": "Jikrid"})
    assert sorted(want) == ["sub_a.ks", "title.ks"]
    assert {p.name: p.read_bytes() for p in scripts.iterdir()} == want
    assert (tmp_path / "build" / META_FILE).read_bytes() == (tmp_path / "source" / META_FILE).read_bytes()

    export(tmp_path, {})  # over the folder the last build left
    assert not scripts.exists()
    with pytest.raises(ValueError, match="^nothing to export$"):
        build_it(tmp_path)


def _stale(tmp_path, messages, monkeypatch):
    messages["sub_a.ks"] = [ExportMessage(0, "0", None, "Which?")]


def _no_record(tmp_path, messages, monkeypatch):
    (tmp_path / "source" / META_FILE).unlink()


def _broken_tag(tmp_path, messages, monkeypatch):
    messages["sub_a.ks"] = [ExportMessage(0, messages["sub_a.ks"][0].source_hash, None, "oh [no")]


def _reads_differently(tmp_path, messages, monkeypatch):
    monkeypatch.setattr(english, "message", lambda stored: (("text", "a[b"),))


@pytest.mark.parametrize(("spoil", "error"), [
    (_stale, StaleExport), (_no_record, RuntimeError), (_broken_tag, ValueError),
    (_reads_differently, RuntimeError),
], ids=["stale", "no record", "broken tag", "reads differently"])
def test_a_refused_export_leaves_no_folder(tmp_path, monkeypatch, spoil, error):
    messages = imported_game(tmp_path)
    scripts = export(tmp_path, messages)  # what the last build left
    spoil(tmp_path, messages, monkeypatch)
    with pytest.raises(error):
        export(tmp_path, messages)
    assert not scripts.exists()


def test_a_line_that_starts_with_a_value_is_imported_with_it(tmp_path):
    a = '[emb exp="f.name"]さん、おはよう[p]\n'.encode()
    result = run(make_game(tmp_path / "game", {"data/scenario/a.ks": a}), tmp_path)
    assert [m.source_raw for m in result.files[0].messages] == ['[emb exp="f.name"]さん、おはよう']
    assert guards(result) == []


def test_only_names_with_japanese_are_said_to_stay_japanese(tmp_path):
    a = "#box\nあ[l]\n#村人\nい[l]\n".encode()
    result = run(make_game(tmp_path / "game", {"data/scenario/a.ks": a, "data/scenario/sub/a.ks": None}), tmp_path)
    assert [e["data"] for e in result.events if "[chara_new]" in e["message"]] == [{"names": ["村人"]}]
