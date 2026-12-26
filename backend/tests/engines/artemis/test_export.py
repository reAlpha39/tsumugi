"""`ArtemisAdapter.export_scripts`: the English text and second name written into the `.ast`, and nothing else.

The first name is the character's identity, so the export never writes it: a one-slot `{"鈴芽"}` becomes
`{"鈴芽","Suzume"}` and a two-slot keeps its slot one. Every scene here is invented text.
"""

import json
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.db.models import Line, Project
from app.engines.artemis.adapter import ArtemisAdapter, entry_hash, slots
from app.engines.artemis.ast_script import AstError, parse
from app.engines.base import ExportMessage, StaleExport, promote_source
from app.importer import apply_import
from app.patching import collect_exports
from app.projects import create_project
from tests.engines.artemis.helpers import SCENE_A, SCENE_B, ast_bytes

REL = "script/scene_a.ast"
REL_B = "script/scene_b.ast"


def hash_of(entries: list[dict], i: int) -> str:
    return entry_hash(entries[i])


def stage(workdir: Path, rel: str, data: bytes) -> list[dict]:
    """A script in `source/` with the sidecar an import would have stored for it; returns the entries."""
    entries = parse(data).entries()
    (workdir / "source" / rel).parent.mkdir(parents=True, exist_ok=True)
    (workdir / "source" / rel).write_bytes(data)
    (workdir / "source" / f"{rel}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    return entries


@pytest.fixture
def workdir(tmp_path):
    """`source/` as the import leaves it: each scene with its JSON sidecar beside it."""
    work = tmp_path / "w"
    stage(work, REL, ast_bytes(SCENE_A))
    stage(work, REL_B, ast_bytes(SCENE_B))
    return work


def export(workdir: Path, out: Path, messages: dict[str, list[ExportMessage]], names=None) -> list[Path]:
    return ArtemisAdapter(load_settings()).export_scripts(workdir, {}, messages, out, names=names)


def written(out: Path, rel: str = REL) -> list[dict]:
    return parse((out / rel).read_bytes()).entries()


def line(i: int, body: str, speaker: str | None = "Suzume") -> ExportMessage:
    """A translation of entry `i` of `SCENE_A`."""
    return ExportMessage(i, hash_of(SCENE_A, i), speaker, body)


def test_a_one_slot_speaker_gains_slot_two(tmp_path, workdir):
    msg = ExportMessage(1, hash_of(SCENE_A, 1), "Suzume", "Going home already?")
    out = tmp_path / "patch"
    assert export(workdir, out, {REL: [msg]}) == [out / REL]
    got = written(out)
    assert slots(got[1]) == ["鈴芽", "Suzume"]
    assert got[1]["message"] == "Going home already?"
    assert 'name={"鈴芽","Suzume"},' in (out / REL).read_text(encoding="utf-8")


def test_a_two_slot_speaker_keeps_slot_one_and_takes_the_glossary(tmp_path, workdir):
    msg = ExportMessage(2, hash_of(SCENE_A, 2), "Suzume", "Hey, wait!")
    out = tmp_path / "patch"
    export(workdir, out, {REL: [msg]}, names={"幼い鈴芽": "Girl"})
    got = written(out)
    assert slots(got[2]) == ["鈴芽", "Girl"]  # slot one byte for byte
    assert got[2]["message"] == "Hey, wait!"


def test_a_two_slot_speaker_with_no_english_keeps_the_japanese_and_warns(tmp_path, workdir, caplog):
    msg = ExportMessage(2, hash_of(SCENE_A, 2), "Suzume", "Hey, wait!")
    out = tmp_path / "patch"
    with caplog.at_level("WARNING"):
        export(workdir, out, {REL: [msg]})
    assert slots(written(out)[2]) == ["鈴芽", "幼い鈴芽"]
    assert f"{REL} line 2: slot 2 '幼い鈴芽' has no glossary entry or character; kept in Japanese" in caplog.messages


def test_a_padded_slot_two_still_finds_its_english(tmp_path, workdir):
    staged = [{**SCENE_A[2], "names": ["鈴芽", "幼い鈴芽 "]}]
    stage(workdir, REL, ast_bytes(staged))
    msg = ExportMessage(0, hash_of(staged, 0), "Suzume", "Hey, wait!")
    out = tmp_path / "patch"
    export(workdir, out, {REL: [msg]}, names={"幼い鈴芽": "Girl"})
    assert slots(written(out)[0]) == ["鈴芽", "Girl"]


def test_no_speaker_keeps_the_names(tmp_path, workdir):
    msg = ExportMessage(0, hash_of(SCENE_A, 0), None, "The wind was strong on the roof.")
    out = tmp_path / "patch"
    export(workdir, out, {REL: [msg]})
    assert written(out)[0] == {"message": "The wind was strong on the roof."}  # narration: no name table at all


def test_markup_goes_back(tmp_path, workdir):
    font = ExportMessage(0, hash_of(SCENE_B, 0), None, '[T0]Hmph![T1]')
    ruby = ExportMessage(3, hash_of(SCENE_A, 3), None, "Suzume turned around.《すずめ》")
    out = tmp_path / "patch"
    export(workdir, out, {REL_B: [font], REL: [ruby]})
    assert written(out, REL_B)[0]["message"] == '[exfont size="f4"]Hmph![exfont]'
    assert written(out, REL)[3]["message"] == "Suzume turned around."  # the reading would draw over English


def test_untouched_entries_keep_their_names_and_message(tmp_path, workdir):
    msg = ExportMessage(1, hash_of(SCENE_A, 1), "Suzume", "Going home already?")
    out = tmp_path / "patch"
    export(workdir, out, {REL: [msg]})
    got = written(out)
    assert got[0] == SCENE_A[0] and got[2:] == SCENE_A[2:]


@pytest.mark.parametrize("ordinal, source_hash", [
    (1, "0" * 40),  # the entry changed
    (len(SCENE_A), hash_of(SCENE_A, 1)),  # the entry is gone
    (-1, hash_of(SCENE_A, 1)),  # not an index, though the last entry matches it
])
def test_a_stale_source_refuses(tmp_path, workdir, ordinal, source_hash):
    with pytest.raises(StaleExport) as e:
        export(workdir, tmp_path / "patch", {REL: [ExportMessage(ordinal, source_hash, None, "Hi")]})
    assert e.value.relative_path == REL


def test_a_three_slot_table_is_refused_rather_than_cut_down_to_two(tmp_path, workdir):
    # the name box shows at most two slots, so a third would be dropped
    staged = [{**SCENE_A[2], "names": ["鈴芽", "幼い鈴芽", "鈴芽２"]}]
    stage(workdir, REL, ast_bytes(staged))
    out = tmp_path / "patch"
    with pytest.raises(RuntimeError, match=r"script/scene_a\.ast line 0: .*name box holds at most two"):
        export(workdir, out, {REL: [ExportMessage(0, hash_of(staged, 0), "Suzume", "Hey, wait!")]},
               names={"幼い鈴芽": "Girl"})
    assert not (out / REL).exists()


def test_an_untouched_three_slot_table_is_carried_through_whole(tmp_path, workdir):
    # it is not ours to write, so the refusal must not reach a table the export was never asked to change
    staged = [{"names": ["鈴芽", "少女", "鈴芽２"], "message": "「もう帰るの？」"}, *SCENE_A[1:]]
    stage(workdir, REL, ast_bytes(staged))
    out = tmp_path / "patch"
    export(workdir, out, {REL: [ExportMessage(1, hash_of(staged, 1), "Suzume", "Going home already?")]})
    assert slots(written(out)[0]) == ["鈴芽", "少女", "鈴芽２"]


def test_an_untouched_entry_whose_name_holds_a_backslash_is_left_alone(tmp_path, workdir):
    # it is not ours to write, so a build must neither fail on it nor change it
    staged = [{"name": "a\\b", "message": "「静かに」"}, *SCENE_A[1:]]
    stage(workdir, REL, ast_bytes(staged))
    out = tmp_path / "patch"
    export(workdir, out, {REL: [ExportMessage(1, hash_of(staged, 1), "Suzume", "Going home already?")]})
    assert slots(written(out)[0]) == ["a\\b"]


def test_out_dir_is_emptied_first(tmp_path, workdir):
    out = tmp_path / "patch"
    out.mkdir()
    (out / "stale.ast").write_bytes(b"old")
    export(workdir, out, {REL: [ExportMessage(1, hash_of(SCENE_A, 1), "Suzume", "Hi")]})
    assert sorted(p.relative_to(out).as_posix() for p in out.rglob("*.ast")) == [REL]


def test_a_file_with_no_messages_is_not_exported(tmp_path, workdir):
    out = tmp_path / "patch"
    assert export(workdir, out, {REL: [], REL_B: []}) == []
    assert list(out.iterdir()) == []


def test_a_missing_sidecar_is_a_runtime_error(tmp_path, workdir):
    (workdir / "source" / f"{REL}.json").unlink()
    with pytest.raises(RuntimeError, match=r"cannot read the script/scene_a\.ast sidecar"):
        export(workdir, tmp_path / "patch", {REL: [ExportMessage(1, hash_of(SCENE_A, 1), None, "Hi")]})


def test_a_changed_source_refuses(tmp_path, workdir):
    path = workdir / "source" / REL
    path.write_bytes(path.read_bytes().replace("屋上".encode(), "庭".encode()))  # not the line being exported
    with pytest.raises(StaleExport) as e:
        export(workdir, tmp_path / "patch", {REL: [line(1, "Hi")]})
    assert e.value.relative_path == REL


def test_a_name_with_a_quote_and_a_backslash_is_written(tmp_path, workdir):
    out = tmp_path / "patch"
    export(workdir, out, {REL: [line(1, "Hi", 'Su"zu\\me')]})
    assert slots(written(out)[1]) == ["鈴芽", 'Su"zu\\me']


def test_a_reading_only_translation_keeps_the_japanese_and_its_name(tmp_path, workdir, caplog):
    out = tmp_path / "patch"
    with caplog.at_level("WARNING"):
        assert export(workdir, out, {REL: [line(1, "《かえる》")]}) == [out / REL]
    assert (out / REL).read_bytes() == ast_bytes(SCENE_A)
    assert caplog.messages == [f"{REL} line 1: nothing left of the translation; kept in Japanese"]


def test_an_invisible_second_name_keeps_the_japanese(tmp_path, workdir, caplog):
    out = tmp_path / "patch"
    with caplog.at_level("WARNING"):
        export(workdir, out, {REL: [line(1, "Hi", "\u200b")]})
    assert written(out)[1] == {"name": "鈴芽", "message": "Hi"}
    assert caplog.messages == [f"{REL} line 1: the English name of '鈴芽' has no visible character; kept in Japanese"]


def test_an_english_name_of_only_spaces_keeps_the_japanese(tmp_path, workdir, caplog):
    out = tmp_path / "patch"
    with caplog.at_level("WARNING"):
        export(workdir, out, {REL: [line(1, "Going home?", "   ")]})
    assert slots(written(out)[1]) == ["鈴芽"]
    assert caplog.messages == [f"{REL} line 1: the English name of '鈴芽' has no visible character; kept in Japanese"]


def test_an_invisible_english_for_a_second_name_keeps_the_japanese(tmp_path, workdir, caplog):
    out = tmp_path / "patch"
    with caplog.at_level("WARNING"):
        export(workdir, out, {REL: [line(2, "Hi")]}, names={"幼い鈴芽": "\u200b"})
    assert slots(written(out)[2]) == ["鈴芽", "幼い鈴芽"]
    warning = f"{REL} line 2: the English name of '幼い鈴芽' has no visible character; kept in Japanese"
    assert caplog.messages == [warning]


def test_a_second_name_that_is_already_there_is_not_touched(tmp_path, workdir):
    data = ast_bytes([{"names": ["鈴芽", "Girl"], "message": "a"}]).replace(b'"Girl"', b"[[Girl]]")
    staged = stage(workdir, REL, data)
    out = tmp_path / "patch"
    msg = ExportMessage(0, hash_of(staged, 0), "Suzume", "Hi")
    export(workdir, out, {REL: [msg]}, names={"Girl": "Girl"})
    assert 'name={"鈴芽",[[Girl]]},'.encode() in (out / REL).read_bytes()


def test_a_font_tag_written_as_text_refuses(tmp_path, workdir):
    staged = stage(workdir, REL, ast_bytes([{"message": "PLACE"}]).replace(b"PLACE", b"[exfont]a"))
    out = tmp_path / "patch"
    with pytest.raises(RuntimeError, match=r"script/scene_a\.ast line 0: a font tag in the text itself"):
        export(workdir, out, {REL: [ExportMessage(0, hash_of(staged, 0), None, "[T0]a")]})
    assert not (out / REL).exists()


@pytest.mark.parametrize("msg", [line(1, "a\x07b"), line(1, "Hi", "Su\x07zu")], ids=["text", "name"])
def test_a_control_character_names_the_line(tmp_path, workdir, msg):
    out = tmp_path / "patch"
    with pytest.raises(RuntimeError, match=r"script/scene_a\.ast line 1: .*U\+0007"):
        export(workdir, out, {REL: [msg]})
    assert not (out / REL).exists()


def test_a_failed_check_writes_no_file(tmp_path, workdir, monkeypatch):
    def refuse(source, data, wanted):
        raise AstError("entry 2: not written as meant")

    monkeypatch.setattr("app.engines.artemis.adapter.check", refuse)
    out = tmp_path / "patch"
    with pytest.raises(RuntimeError, match=r"script/scene_a\.ast: entry 2: not written as meant"):
        export(workdir, out, {REL: [line(1, "Hi")]})
    assert not (out / REL).exists()


def test_an_unreadable_source_names_the_script(tmp_path, workdir):
    (workdir / "source" / REL).write_bytes(b"-- note")
    with pytest.raises(RuntimeError, match=r"script/scene_a\.ast: line 1: a comment"):
        export(workdir, tmp_path / "patch", {REL: [line(1, "Hi")]})


def test_a_choice_is_one_string(tmp_path, workdir):
    data = 'astver = 2.0\r\nast = {b0={select={ja={"行く","帰る"}}}}\r\n'.encode()
    staged = stage(workdir, REL, data)
    out = tmp_path / "patch"
    export(workdir, out, {REL: [ExportMessage(1, hash_of(staged, 1), None, "Go\nhome")]})
    assert (out / REL).read_bytes() == data.replace('"帰る"'.encode(), b'"Go home"')


def test_a_stored_font_tag_reaches_the_script(tmp_path):
    """From the database: the tags are `[T0]` and `[T1]`, and a literal `[` is `[[`."""
    folder = tmp_path / "dump"
    script = folder / REL_B
    script.parent.mkdir(parents=True)
    script.write_bytes(ast_bytes(SCENE_B))
    (folder / f"{REL_B}.json").write_text(json.dumps(SCENE_B, ensure_ascii=False), encoding="utf-8")
    ctx = create_project(load_settings(), title="artemis", game_path=tmp_path, extracted_dir=folder,
                         game_exe="game.exe", engine="artemis")
    artemis = ArtemisAdapter(load_settings())
    with ctx.Session() as db:
        apply_import(db, artemis.import_scripts(tmp_path, folder, ctx.dir, {}, frozenset(), None))
        db.commit()
    promote_source(ctx.dir)
    with ctx.Session() as db:
        first = db.query(Line).order_by(Line.ordinal).first()
        first.translation, first.status = "[T0]Hmph [[word]![T1]", "accepted"
        db.commit()
        messages = collect_exports(db, db.get_one(Project, ctx.slug), artemis)
    out = tmp_path / "patch"
    artemis.export_scripts(ctx.dir, {}, messages, out)
    assert b'{"exfont",size="f4"},\r\n"Hmph [word]!",\r\n{"exfont"},' in (out / REL_B).read_bytes()


def test_every_other_byte_stays(tmp_path, workdir):
    out = tmp_path / "patch"
    export(workdir, out, {REL: [line(1, "Going home already?")]})
    data = (out / REL).read_bytes()
    assert data.count(b'"Going home already?"') == 1 and data.count(b',"Suzume"') == 1
    put_back = data.replace(b'"Going home already?"', '"「もう帰るの？」"'.encode()).replace(b',"Suzume"', b"")
    assert put_back == ast_bytes(SCENE_A)
