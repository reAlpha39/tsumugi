"""`advhd.export_scripts`: each staged script rewritten by `ws2` with its translations, and checked.

Every script here is built by hand; none comes from a game.
"""

from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.advhd import export as advhd_export, ws2
from app.engines.advhd.adapter import AdvhdAdapter
from app.engines.base import ExportMessage, StaleExport, promote_source
from app.engines.kirikiri import scn
from tests.engines.advhd.helpers import advhd_game, build_ws2, message, name
from tests.engines.advhd.test_import import dump

REL = "Rio1/01_00.ws2"
REL_B = "Rio1/02_00.ws2"
ENTRIES = [("少女", "「おはよう」\r\n朝"), (None, "%XS20「{茜:あかね}だ」"), ("<@FIRNAME>", "「行こう」")]
SCENE_A = build_ws2(name("%LC少女"), message("「おはよう」\\n朝%K%P"), message("%XS20「{茜:あかね}だ」"),
                    name("<@FIRNAME>"), message("「行こう」"))
SCENE_B = build_ws2(message("夜になった。%K"))


@pytest.fixture
def workdir(tmp_path):
    """`source/` as the import leaves it."""
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": SCENE_B}})
    work = tmp_path / "w"
    AdvhdAdapter(load_settings()).import_scripts(
        game, dump(tmp_path, {REL: SCENE_A, REL_B: SCENE_B}), work, {}, frozenset(), None)
    promote_source(work)
    return work


def export(workdir: Path, out: Path, messages: dict[str, list[ExportMessage]], reader: str | None = "cp932-3") -> list[Path]:
    return advhd_export.export_scripts(workdir, messages, out, reader)


def translated(ordinal: int, body: str, speaker: str | None = None) -> ExportMessage:
    return ExportMessage(ordinal, scn.entry_hash(*ENTRIES[ordinal]), speaker, body)


def shown(path: Path) -> list[tuple[str | None, str]]:
    return [(e.name.shown if e.name else None, e.message.shown) for e in ws2.read(path.read_bytes(), "cp932-3").entries]


def test_writes_each_translated_script_and_no_other(tmp_path, workdir):
    out = tmp_path / "build/scripts"
    assert export(workdir, out, {REL: [translated(0, "Good\r\nmorning.")], REL_B: []}) == [out / REL]
    assert sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()) == [REL]
    assert shown(out / REL) == [("少女", "Good \r\nmorning."), *ENTRIES[1:]]  # the space the last letter needs


def test_a_project_imported_before_needs_no_new_import(tmp_path, workdir):
    """Its `source/` still holds VNTextPatch's JSON, and its lines the hash of the raw entry: the script is what is
    read, and the hash still fits."""
    (workdir / "source" / f"{REL}.json").write_text('[{"message": "something else"}]', encoding="utf-8")
    out = tmp_path / "build/scripts"
    export(workdir, out, {REL: [translated(0, "Good morning.")]})
    assert shown(out / REL)[0] == ("少女", "Good morning.")


def test_ruby_is_dropped_and_a_code_comes_back(tmp_path, workdir):
    out = tmp_path / "build/scripts"
    export(workdir, out, {REL: [translated(1, '[T0]"Akane《あかね》"')]})
    assert shown(out / REL)[1] == (None, '%XS20"Akane"')


@pytest.mark.parametrize("reader, heart", [("cp932-3", "\ue63e"), ("utf16-3", "❤")])
def test_a_heart_is_written_the_way_the_game_stores_it(tmp_path, reader, heart):
    source = build_ws2(name("少女"), message(f"「あっ{heart}」"), reader=reader)
    target = tmp_path / "w/source" / REL
    target.parent.mkdir(parents=True)
    target.write_bytes(source)
    line = ExportMessage(0, scn.entry_hash("少女", f"「あっ{heart}」"), None, '"Ah❤"')
    (path,) = export(tmp_path / "w", tmp_path / "out", {REL: [line]}, reader)
    assert ws2.read(path.read_bytes(), reader).entries[0].message.shown == f'"Ah{heart}"'
    assert (b"\xf8\x9f" if reader == "cp932-3" else "❤".encode("utf-16-le")) in path.read_bytes()


@pytest.mark.parametrize("typed", ["one\ntwo", "one\r\ntwo", "one\rtwo"])
def test_a_typed_line_break_becomes_the_games(tmp_path, workdir, typed):
    """Enter in the editor, or a model's `\\n`, stores a bare LF."""
    out = tmp_path / "build/scripts"
    export(workdir, out, {REL: [translated(0, typed)]})
    assert shown(out / REL)[0] == ("少女", "one \r\ntwo")


def test_both_kinds_of_break_in_one_message_stay_one_each(tmp_path, workdir):
    out = tmp_path / "build/scripts"
    export(workdir, out, {REL: [translated(0, "one\r\ntwo\nthree\n\nfour")]})
    assert shown(out / REL)[0] == ("少女", "one \r\ntwo \r\nthree \r\n \r\nfour")


@pytest.mark.parametrize("speaker", ["Sho\nujo", "Sho\r\nujo"])
def test_a_line_break_in_a_speaker_name_is_refused(tmp_path, workdir, speaker):
    with pytest.raises(RuntimeError, match=r"^Rio1/01_00\.ws2: .*line break"):
        export(workdir, tmp_path / "build/scripts", {REL: [translated(0, "Morning.", speaker=speaker)]})


def test_a_speaker_replaces_the_name_and_a_macro_name_stays(tmp_path, workdir):
    """`<@FIRNAME>` is the game's own substitution: the line has no speaker, so the macro survives."""
    out = tmp_path / "build/scripts"
    export(workdir, out, {REL: [translated(0, "Morning.", speaker="Shoujo"), translated(2, "Let's go.")]})
    assert shown(out / REL)[0] == ("Shoujo", "Morning.")
    assert shown(out / REL)[2] == ("<@FIRNAME>", "Let's go.")


@pytest.mark.parametrize("stale", [ExportMessage(0, "0" * 40, None, "x"), ExportMessage(9, "0" * 40, None, "x")])
def test_a_changed_source_is_stale(tmp_path, workdir, stale):
    with pytest.raises(StaleExport) as failed:
        export(workdir, tmp_path / "build/scripts", {REL: [stale]})
    assert failed.value.relative_path == REL


def test_a_script_that_fails_its_check_is_refused_by_name(tmp_path, workdir, monkeypatch):
    def refuse(*_):
        raise ws2.Ws2Error("an address moved")

    monkeypatch.setattr(ws2, "check", refuse)
    with pytest.raises(RuntimeError, match=r"^Rio1/01_00\.ws2: an address moved"):
        export(workdir, tmp_path / "build/scripts", {REL: [translated(0, "Good morning.")]})
    assert not (tmp_path / "build/scripts" / REL).exists()


@pytest.mark.parametrize("break_it", ["letter", "gone"])
def test_a_script_that_cannot_be_written_is_a_refusal_naming_it(tmp_path, workdir, break_it):
    """A `RuntimeError`, which the build route answers with 424 and the message."""
    if break_it == "gone":
        (workdir / "source" / REL).unlink()
    with pytest.raises(RuntimeError, match=r"^Rio1/01_00\.ws2: "):
        export(workdir, tmp_path / "build/scripts", {REL: [translated(0, "I ♥ you.")]})


def test_a_build_refused_on_its_second_script_leaves_nothing_to_install(tmp_path, workdir):
    """A previous build's archive and record go, and no script of the refused build is written."""
    out = tmp_path / "build/scripts"
    (out / "arc").mkdir(parents=True)
    (out / "arc/Rio1.arc").write_bytes(b"old")
    (out / "advhd-build.json").write_text("{}", encoding="utf-8")
    with pytest.raises(StaleExport):
        export(workdir, out, {REL: [translated(0, "Good morning.")], REL_B: [ExportMessage(0, "0" * 40, None, "x")]})
    assert not [p for p in out.rglob("*") if p.is_file()]


@pytest.mark.parametrize("reader", [None, "", "cp932-9"])
def test_no_reader_says_import_again(tmp_path, workdir, reader):
    out = tmp_path / "build/scripts"
    with pytest.raises(RuntimeError, match="import the game again"):
        export(workdir, out, {REL: [translated(0, "Good morning.")]}, reader=reader)
    assert not out.exists()


def test_a_script_the_stored_reader_cannot_read_is_refused_by_name(tmp_path, workdir):
    with pytest.raises(RuntimeError, match=r"^Rio1/01_00\.ws2: "):
        export(workdir, tmp_path / "build/scripts", {REL: [translated(0, "Good morning.")]}, reader="utf16-3")


def test_nothing_translated_is_nothing_to_export(tmp_path, workdir):
    """A `ValueError`, so the build route answers 409 `nothing_to_export`, with or without a reader."""
    with pytest.raises(ValueError, match="nothing to export"):
        export(workdir, tmp_path / "build/scripts", {REL: [], REL_B: []}, reader=None)
