"""The engine registry: which adapter class an engine name picks, and what Kirikiri answers about its scripts."""

import inspect
import json
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.config import load_settings
from app.db.models import Character, GlossaryEntry, Line, Project, ScriptFile
from app.engines import ADAPTERS, BY_ENGINE, extraction_refusal
from app.engines.artemis.adapter import ArtemisAdapter
from app.engines.advhd.adapter import AdvhdAdapter
from app.engines.bgi.adapter import BgiAdapter, wrap_bgi
from app.engines.catsystem2.adapter import CatSystem2Adapter
from app.engines.bgi.encoding import UnencodableText
from app.engines.base import ExportMessage, InstallResult, StaleExport
from app.engines.hibiki.adapter import HibikiAdapter
from app.engines.kirikiri.adapter import KirikiriAdapter
from app.engines.nscripter2.adapter import NScripter2Adapter
from app.engines.siglus.adapter import SiglusAdapter
from app.engines.tyranoscript.adapter import TyranoScriptAdapter
from app.engines.yuris.adapter import YurisAdapter
from app.patching import (
    _adapter,
    adapter_for,
    build,
    collect_exports,
    export_digest,
    install,
    patch_path,
    readiness,
    speaker_names,
    validate_encoding,
)
from app.projects import create_project
from app.queries import progress
from tests.conftest import import_sample
from tests.engines.bgi.helpers import bgi_script, font_call
from tests.engines.catsystem2.helpers import make_cst
from tests.fixtures import SAMPLE_KS


def test_adapter_for_picks_the_class_by_engine_name():
    assert adapter_for("kirikiri") is KirikiriAdapter


@pytest.mark.parametrize("engine", ["nope", "", None])
def test_an_unknown_or_missing_engine_falls_back_to_kirikiri(engine):
    assert adapter_for(engine) is KirikiriAdapter


def test_every_adapter_is_reachable_by_its_own_engine_name():  # a new engine that forgot to register is caught here
    assert {cls.engine_name() for cls in ADAPTERS} == set(BY_ENGINE)


def test_every_engine_but_kirikiri_refuses_kirikiri_extraction():  # a missing entry would fail open, allowing dump
    assert extraction_refusal("kirikiri") is None
    for cls in ADAPTERS:
        if cls is not KirikiriAdapter:
            assert extraction_refusal(cls.engine_name()), cls.__name__


def test_no_two_adapters_share_an_engine_name():  # the map would keep only the last of them, silently
    assert len({cls.engine_name() for cls in ADAPTERS}) == len(ADAPTERS)


def test_engine_name_is_a_classmethod_on_every_adapter():  # the registry calls it on the class, at import
    for cls in ADAPTERS:
        assert isinstance(inspect.getattr_static(cls, "engine_name"), classmethod), cls.__name__


def test_an_unknown_engine_name_is_logged(caplog):  # a hand-edited row must not silently build for Kirikiri
    with caplog.at_level("WARNING"):
        assert adapter_for("nope") is KirikiriAdapter
    assert "nope" in caplog.text and "Kirikiri" in caplog.text
    caplog.clear()
    with caplog.at_level("WARNING"):  # a missing engine is the ordinary case, not a surprise
        assert adapter_for(None) is KirikiriAdapter
    assert caplog.text == ""


@pytest.mark.parametrize("engine", ["nope", None])
def test_adapter_falls_back_to_kirikiri(engine):
    assert isinstance(_adapter(load_settings(), engine), KirikiriAdapter)


@pytest.mark.parametrize(("rel", "expected"), [
    ("scenario/a.ks.scn", True),
    ("scenario/A.KS.SCN", True),
    ("scenario/first.ks", False),
    ("scenario/a.ybn", False),
])
def test_kirikiri_sidecar_is_exactly_is_scn(rel, expected):
    assert KirikiriAdapter(load_settings()).is_sidecar(rel) is expected


def test_a_binary_sidecar_script_does_not_crash_the_export(db, project_ctx):
    """A .ybn entry is binary, so the region path would raise NotText; a sidecar must skip it."""

    class StubAdapter(KirikiriAdapter):  # stands in for the Yu-ris adapter until Task 5 lands
        @classmethod
        def engine_name(cls) -> str:
            return "yuris"

        def is_sidecar(self, rel: str) -> bool:
            return rel.endswith(".ybn")

    script = ScriptFile(relative_path="scenario/opening.ybn", source_sha256="x")
    db.add(script)
    db.flush()
    db.add(Line(file_id=script.id, ordinal=0, line_type="dialogue", source_raw="こんにちは", source_hash="h0",
                translation="Hello.", status="accepted"))
    db.flush()
    source = project_ctx.dir / "source/scenario/opening.ybn"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"YSTB\x00\x00\x00\x00\x01\x02")  # not KAG text: decode_script raises NotText

    messages = collect_exports(db, db.get_one(Project, project_ctx.slug), StubAdapter(load_settings()))
    assert [(m.ordinal, m.body) for m in messages["scenario/opening.ybn"]] == [(0, "Hello.")]


def test_kirikiri_patch_filename():
    assert KirikiriAdapter(load_settings()).patch_filename() == "patch.xp3"


def test_install_looks_for_the_engines_own_artefact_name(tmp_path, monkeypatch):
    """A build that holds patch.ypf installs instead of raising "build the patch first"."""
    calls = []

    class StubAdapter(KirikiriAdapter):  # stands in for the Yu-ris adapter until Task 5 lands
        @classmethod
        def engine_name(cls) -> str:
            return "yuris"

        def patch_filename(self) -> str:
            return "patch.ypf"

        def install_patch(self, patch, game_path, needs_dll, installed_name, installed_sha, installed_files=None):
            calls.append(patch.name)
            return InstallResult(name=patch.name, sha256="0", dll_installed=False)

    monkeypatch.setitem(BY_ENGINE, "yuris", StubAdapter)
    game = tmp_path / "g"
    game.mkdir()
    ctx = create_project(load_settings(), title="T", game_path=game, extracted_dir=None, game_exe=None, engine="yuris")
    (ctx.dir / "build").mkdir()
    (ctx.dir / "build" / "patch.ypf").write_bytes(b"YPF\x00")

    assert install(ctx, load_settings()).name == "patch.ypf"
    assert calls == ["patch.ypf"]


def test_install_still_refuses_a_missing_artefact(tmp_path):
    game = tmp_path / "g"
    game.mkdir()
    ctx = create_project(load_settings(), title="T", game_path=game, extracted_dir=None, game_exe=None)
    with pytest.raises(ValueError, match="build the patch first"):
        install(ctx, load_settings())


# --- the shared cp932 check, every engine's export step ------------------------------------------------

def msg(ordinal, body, speaker=None):
    return ExportMessage(ordinal, "0" * 40, speaker, body)


def test_a_translation_cp932_cannot_hold_names_the_file_and_the_line():
    """Xp3Pack and VNTextPatch both write an invalid byte pair for such a character and exit 0, so the build has to
    refuse it itself; the message names the file and the line, or the owner cannot find the text to fix."""
    with pytest.raises(UnencodableText, match=r"Shift-JIS cannot store.*scenario/first\.ks:1"):
        validate_encoding({"scenario/first.ks": [msg(0, "Fine"), msg(1, "An \u2014 em dash")]})


def test_a_speaker_cp932_cannot_hold_is_checked_too():
    """The speaker is written into the script as well, so it can corrupt the same way."""
    with pytest.raises(UnencodableText, match=r"scenario/first\.ks:1"):
        validate_encoding({"scenario/first.ks": [msg(1, "Fine", speaker="C\u00e9line")]})


@pytest.mark.parametrize("body", [
    "Plain ASCII.",
    "\u3055\u3093: an honorific, an ellipsis \u2026 and curly quotes \u201c\u201d",
    "One[r]Two",  # `[r]` is this export's break and is ASCII; the body around it must still be checked
])
def test_text_cp932_can_hold_passes(body):
    validate_encoding({"scenario/first.ks": [msg(0, body, speaker="Yui")]})


def test_the_check_is_caught_before_value_error_so_the_route_answers_422():
    """The route reads `ValueError` as "nothing to export" and answers 409, so its `UnencodableText` arm must come
    first or a real build failure would be reported as an empty build. `UnencodableText` is a `ValueError`, which
    makes that ordering load-bearing rather than incidental."""
    assert issubclass(UnencodableText, ValueError)
    source = Path("app/api/patch.py").read_text(encoding="utf-8")
    assert source.index("except UnencodableText") < source.index("except ValueError")


def test_every_adapter_declares_whether_its_scripts_are_cp932():
    """A new engine has to make the choice: inheriting the default silently would either ship corrupted text or
    refuse a perfectly good build (Kirikiri's `.ks` is UTF-16 LE and its `.scn` strings are UTF-8)."""
    for cls in ADAPTERS:
        assert "writes_cp932" in cls.__dict__, f"{cls.__name__} does not declare writes_cp932"
    assert KirikiriAdapter.writes_cp932() is False
    assert YurisAdapter.writes_cp932() is True
    assert ArtemisAdapter.writes_cp932() is False
    assert SiglusAdapter.writes_cp932() is True  # a `.ss` script is cp932 text
    assert HibikiAdapter.writes_cp932() is True  # a `.ks` is cp932 text
    assert CatSystem2Adapter.writes_cp932() is True  # a `.cst` string is cp932
    assert NScripter2Adapter.writes_cp932() is True  # a `NN.txt` script is cp932
    assert TyranoScriptAdapter.writes_cp932() is False  # a `.ks` is UTF-8 or UTF-16


def yuris_project(tmp_path, body):
    """A Yu-ris project with one accepted line in a scenario; `build` needs nothing else to reach the check."""
    game = tmp_path / "g"
    game.mkdir()
    ctx = create_project(load_settings(), title="Y", game_path=game, extracted_dir=None, game_exe=None,
                         engine="yuris")
    with ctx.Session() as db:
        script = ScriptFile(relative_path="ysbin/yst00001.ybn", source_sha256="x")
        db.add(script)
        db.flush()
        db.add(Line(file_id=script.id, ordinal=1, line_type="dialogue", source_raw="\u3042", source_hash="h1",
                    translation=body, status="accepted"))
        db.commit()
    return ctx


def yuris_bodies(ctx):
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        return [m.body for m in collect_exports(db, project, YurisAdapter(load_settings()))["ysbin/yst00001.ybn"]]


@pytest.mark.parametrize("translation,wrapped", [
    ("KOH_strt_010000000100_15one two three", "one two[r]three"),  # the code does not count towards the row
    ("one KOH_strt_010000000100_15", "one[r]KOH_strt_010000000100_15"),  # only a leading one is a voice code
])
def test_a_yuris_line_is_wrapped_without_its_voice_code(tmp_path, translation, wrapped):
    ctx = yuris_project(tmp_path, translation)
    with ctx.Session() as db:
        db.get_one(Project, ctx.slug).chars_per_line = 8
        db.commit()
    assert yuris_bodies(ctx) == [wrapped]


def test_a_yuris_line_carries_no_speaker_so_no_character_refuses_the_build(tmp_path, monkeypatch):
    """The game's own name list is what gets the English; a character it does not list must not refuse a build."""
    ctx = yuris_project(tmp_path, "Fine")
    with ctx.Session() as db:
        character = Character(name_jp="\u9234", given_en="S\u00f8ren")
        db.add(character)
        db.flush()
        db.scalars(select(Line)).one().character_id = character.id
        db.commit()
    monkeypatch.setattr(YurisAdapter, "export_scripts", lambda *a, **k: [])
    monkeypatch.setattr(YurisAdapter, "build_patch", lambda self, s, out, w: (out / "patch.ypf"))
    build(ctx, load_settings())


def test_a_yuris_digest_ignores_which_character_a_line_belongs_to(tmp_path):
    """Its messages carry no speaker, so nothing in the patch changes."""
    ctx = yuris_project(tmp_path, "Fine")
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        rin, suzu = Character(name_jp="\u9234", given_en="Rin"), Character(name_jp="\u9aa8", given_en="Suzu")
        db.add_all([rin, suzu])
        db.flush()
        line = db.scalars(select(Line)).one()
        line.character_id = rin.id
        db.flush()
        before = export_digest(db, project)
        line.character_id = suzu.id
        db.flush()
        assert export_digest(db, project) == before


@pytest.mark.parametrize("change", ["character", "name_list"])
def test_a_yuris_digest_follows_the_names_and_every_script(tmp_path, change):
    """The script with the name list may have no translated line."""
    ctx = yuris_project(tmp_path, "Fine")
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        character = Character(name_jp="\u9234", given_en="Rin")
        names = ScriptFile(relative_path="ysbin/yst00002.ybn", source_sha256="a")
        db.add_all([character, names])
        db.flush()
        before = export_digest(db, project)
        if change == "character":
            character.given_en = "Suzu"
        else:
            names.source_sha256 = "b"
        db.flush()
        assert export_digest(db, project) != before


def test_a_yuris_build_with_an_unencodable_translation_fails_naming_the_line(tmp_path, monkeypatch):
    """A cp932 engine's build has to refuse such a character before the export runs."""
    ctx = yuris_project(tmp_path, "An \u00e6 ligature")

    def never(adapter_self, workdir, config, messages, out_dir, names=None):
        raise AssertionError("the export ran with text cp932 cannot hold")

    monkeypatch.setattr(YurisAdapter, "export_scripts", never)
    with pytest.raises(UnencodableText, match=r"ysbin/yst00001\.ybn:1"):
        build(ctx, load_settings())


@pytest.mark.parametrize("failure", ["encoding", "export"])
def test_a_refused_build_removes_the_previous_patch(tmp_path, monkeypatch, failure):
    """A patch left in `build/` is what Install takes, so a build refused before it packs anything must not leave
    the last good one there: Install would ship the previous translation with nothing saying so."""
    ctx = yuris_project(tmp_path, "An \u00e6 ligature" if failure == "encoding" else "Fine")
    old = ctx.dir / "build" / "patch.ypf"
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_bytes(b"OLD")

    def stale(adapter_self, workdir, config, messages, out_dir, names=None):
        raise StaleExport("ysbin/yst00001.ybn")

    monkeypatch.setattr(YurisAdapter, "export_scripts", stale)
    with pytest.raises(UnencodableText if failure == "encoding" else StaleExport):
        build(ctx, load_settings())
    assert not old.exists()


def test_a_build_writes_an_em_dash_as_the_cp932_dash(tmp_path, monkeypatch):
    """A draft's `—` U+2014 would fail the check on every other line of a Japanese VN; the build exports `―` U+2015,
    which looks the same and Shift-JIS stores, instead of refusing."""
    ctx = yuris_project(tmp_path, "\u2014Spring.")
    seen = {}

    def export(adapter_self, workdir, config, messages, out_dir, names=None):
        seen.update(messages)
        out_dir.mkdir(parents=True, exist_ok=True)
        return []

    def pack(adapter_self, scripts_dir, out_dir, workdir):
        (out_dir / "patch.ypf").write_bytes(b"YPF")
        return out_dir / "patch.ypf"

    monkeypatch.setattr(YurisAdapter, "export_scripts", export)
    monkeypatch.setattr(YurisAdapter, "build_patch", pack)
    build(ctx, load_settings())
    assert [m.body for m in seen["ysbin/yst00001.ybn"]] == ["\u2015Spring."]


def test_a_yuris_build_with_text_cp932_can_hold_succeeds(tmp_path, monkeypatch):
    """Ellipsis, curly quotes and an honorific all encode, so an ordinary Yu-ris build must not start refusing
    them."""
    ctx = yuris_project(tmp_path, "\u2026\u201cNight\u201d \u3055\u3093")

    def export(adapter_self, workdir, config, messages, out_dir, names=None):
        out_dir.mkdir(parents=True, exist_ok=True)
        return []

    def pack(adapter_self, scripts_dir, out_dir, workdir):
        (out_dir / "patch.ypf").write_bytes(b"YPF")
        return out_dir / "patch.ypf"

    monkeypatch.setattr(YurisAdapter, "export_scripts", export)
    monkeypatch.setattr(YurisAdapter, "build_patch", pack)
    assert build(ctx, load_settings()).read_bytes() == b"YPF"


def test_a_kirikiri_build_with_a_character_only_cp932_refuses_succeeds(db, project_ctx, sample_game, monkeypatch):
    """Kirikiri writes a `.ks` as UTF-16 LE and a `.scn` string as UTF-8, so `\u00e9`, an em dash and an emoji are
    all valid in its patch. The cp932 check is for a cp932 engine only: dc5 exports 53 `.scn` lines holding `\u00e9`
    and they build today."""
    import_sample(project_ctx, sample_game)
    line = db.query(Line).filter(Line.ordinal == 5).one()  # a message body, not an attribute or a link pair
    line.translation, line.status = "Her fianc\u00e9s \u2014 \U0001f600", "accepted"
    db.commit()  # `build` opens its own session; an open write transaction would lock the database

    def pack(adapter_self, scripts_dir, out_dir, workdir):
        (out_dir / "patch.xp3").write_bytes(b"XP3")
        return out_dir / "patch.xp3"

    monkeypatch.setattr(KirikiriAdapter, "build_patch", pack)
    assert build(project_ctx, load_settings()).read_bytes() == b"XP3"


def test_collect_exports_does_not_wrap_siglus(db, project, project_ctx):
    """A Siglus body is a `.dat` string, not markup: `[r]` would be drawn as four characters, `NLI` is this engine's
    break and the export writes it, and the stored `[[` is undone here as it is for BGI (a `.dat` has no parser to
    undo it later). `a.ss` is a sidecar, so no staged source is read; the BGI adapter needs one, and gets it."""
    project.engine, project.chars_per_line = "siglus", 40
    (project_ctx.dir / "source").mkdir(parents=True, exist_ok=True)
    (project_ctx.dir / "source/a.ss").write_bytes(SAMPLE_KS.encode("cp932"))  # for the BGI adapter's own path
    script = ScriptFile(relative_path="a.ss", source_sha256="x")
    db.add(script)
    db.flush()
    db.add(Line(file_id=script.id, ordinal=0, line_type="dialogue", source_raw="あ", source_hash="h",
                translation="He said [[x]", status="accepted"))
    db.add(Line(file_id=script.id, ordinal=1, line_type="narration", source_raw="い", source_hash="i",
                translation="word " * 40, status="accepted"))
    db.flush()
    first, second = collect_exports(db, project, SiglusAdapter(load_settings()))["a.ss"]
    assert first.body == "He said [x]"
    assert second.body == "word " * 40  # unwrapped: no `[r]`, no `\r\n`, nothing shortened
    bgi = collect_exports(db, project, BgiAdapter(load_settings()))["a.ss"]
    assert "\r\n" in bgi[1].body  # the BGI path still wraps, so the branch is Siglus's own


def test_a_kirikiri_build_with_an_encodable_translation_still_succeeds(db, project_ctx, sample_game, monkeypatch):
    """Ellipsis, curly quotes and an honorific all encode, so an ordinary build must not start refusing them."""
    import_sample(project_ctx, sample_game)
    line = db.query(Line).filter(Line.ordinal == 5).one()
    line.translation, line.status = "\u2026\u201cNight\u201d \u3055\u3093", "accepted"
    db.commit()

    def pack(adapter_self, scripts_dir, out_dir, workdir):
        (out_dir / "patch.xp3").write_bytes(b"XP3")
        return out_dir / "patch.xp3"

    monkeypatch.setattr(KirikiriAdapter, "build_patch", pack)
    assert build(project_ctx, load_settings()).read_bytes() == b"XP3"


# --- what every engine declares about its message text and its extraction ------------------------------------------

def test_every_adapter_declares_plain_text_and_nothing_to_extract():
    """A new engine has to make both choices: inheriting the defaults silently would export its text the Kirikiri way,
    and would hand it whichever refusal happened to be last in the chain."""
    for cls in ADAPTERS:
        assert "plain_text" in cls.__dict__, f"{cls.__name__} does not declare plain_text"
        assert "nothing_to_extract" in cls.__dict__, f"{cls.__name__} does not declare nothing_to_extract"
    assert [cls.plain_text() for cls in (
        KirikiriAdapter, BgiAdapter, YurisAdapter, ArtemisAdapter, SiglusAdapter, HibikiAdapter,
        CatSystem2Adapter, NScripter2Adapter, TyranoScriptAdapter, AdvhdAdapter,
    )] == [False, True, False, True, True, False, True, True, False, True]
    own_wrapping = (SiglusAdapter, CatSystem2Adapter, TyranoScriptAdapter)  # these games wrap their own window
    assert [cls.wraps_text() for cls in ADAPTERS if cls not in own_wrapping] == [True] * (len(ADAPTERS) - 3)
    assert [cls.wraps_text() for cls in own_wrapping] == [False, False, False]


def test_an_artemis_export_is_plain_text(tmp_path):
    """An `.ast` message is plain text like BGI's: the `[[` escape is undone here and wrapped lines join with a real
    newline, not Kirikiri's `[r]`."""
    game = tmp_path / "g"
    game.mkdir()
    ctx = create_project(load_settings(), title="A", game_path=game, extracted_dir=None, game_exe=None,
                         engine="artemis")
    with ctx.Session() as db:
        script = ScriptFile(relative_path="script/a.ast", source_sha256="x")
        db.add(script)
        db.flush()
        db.add(Line(file_id=script.id, ordinal=0, line_type="message", source_raw="\u3042", source_hash="h0",
                    translation="a [[b] c", status="accepted"))  # `[[` is how a literal `[` is stored
        project = db.get_one(Project, ctx.slug)
        project.chars_per_line = 10
        db.commit()
        (message,) = collect_exports(db, project, ArtemisAdapter(load_settings()))["script/a.ast"]
        assert message.body == "a [b] c"

        line = db.query(Line).one()
        line.translation = "one two three four"
        db.commit()
        (wrapped,) = collect_exports(db, project, ArtemisAdapter(load_settings()))["script/a.ast"]
        assert wrapped.body == "one two\r\nthree four" and "[r]" not in wrapped.body


def test_collect_exports_wraps_a_hibiki_dialogue_but_not_a_choice(db, project):
    """A hibiki `.ks` is a sidecar read whole: a dialogue keeps the engine's `[r]` break (the export wraps it), while a
    choice line is a literal attribute value, so wrapping it with `[r]` or `\r\n` would be drawn as characters."""
    project.engine, project.chars_per_line = "hibiki", 10
    script = ScriptFile(relative_path="common.ks", source_sha256="x")
    db.add(script)
    db.flush()
    db.add(Line(file_id=script.id, ordinal=0, line_type="dialogue", source_raw="\u3042", source_hash="h0",
                translation="hello there my friend", status="accepted"))
    db.add(Line(file_id=script.id, ordinal=1, line_type="choice", source_raw="\u3044", source_hash="h1",
                translation="Buy [[x] now", status="accepted"))
    db.commit()

    dialogue, choice = collect_exports(db, project, HibikiAdapter(load_settings()))["common.ks"]
    assert "[r]" in dialogue.body and dialogue.body != "hello there my friend"
    assert choice.body == "Buy [x] now" and "\r\n" not in choice.body


def test_a_hibiki_build_routes_through_its_adapter_and_patch_dat(tmp_path, monkeypatch):
    """`patching.build` picks HibikiAdapter from `Project.engine`, writes its artefact at `build/patch.dat`
    (`patch_filename`), and hands the export a wrapped dialogue but an unwrapped choice."""
    game = tmp_path / "g"
    game.mkdir()
    ctx = create_project(load_settings(), title="H", game_path=game, extracted_dir=None, game_exe=None,
                         engine="hibiki")
    with ctx.Session() as db:
        script = ScriptFile(relative_path="common.ks", source_sha256="x")
        db.add(script)
        db.flush()
        db.add(Line(file_id=script.id, ordinal=0, line_type="dialogue", source_raw="\u3042", source_hash="h0",
                    translation="one two three four five", status="accepted"))
        db.add(Line(file_id=script.id, ordinal=1, line_type="choice", source_raw="\u3044", source_hash="h1",
                    translation="Pick [[a] door", status="accepted"))
        project = db.get_one(Project, ctx.slug)
        project.chars_per_line = 10
        db.commit()

    seen = {}

    def export(adapter_self, workdir, config, messages, out_dir, names=None):
        seen["messages"] = messages
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "common.ks").write_text("x", encoding="cp932")
        return [out_dir / "common.ks"]

    def pack(adapter_self, scripts_dir, out_dir, workdir):
        (out_dir / "patch.dat").write_bytes(b"DAT")
        return out_dir / "patch.dat"

    monkeypatch.setattr(HibikiAdapter, "export_scripts", export)
    monkeypatch.setattr(HibikiAdapter, "build_patch", pack)
    patch = build(ctx, load_settings())
    assert patch == ctx.dir / "build/patch.dat" and patch.read_bytes() == b"DAT"
    dialogue, choice = seen["messages"]["common.ks"]
    assert "[r]" in dialogue.body
    assert choice.body == "Pick [a] door"


# --- the Japanese-to-English name map the export receives ------------------------------------------------------------

def test_speaker_names_maps_characters_aliases_and_glossary(db):
    """An `.ast` script carries the speaker as a Japanese name, so the export needs the English for it. A character
    with no English is not in the map at all (mapping it to an empty string would blank a name box), and a glossary
    entry wins over a character's name for the same key: it is the owner's explicit rendering of a variant."""
    db.add_all([
        Character(name_jp="\u9234\u82bd", given_en="Suzume", aliases=["\u3059\u305a"]),  # 鈴芽 / すず
        Character(name_jp="\u5e78\u4ecb"),  # 幸介, no English name yet
        GlossaryEntry(source_term="\u5c11\u5973", target_term="Girl"),  # 少女
        GlossaryEntry(source_term="\u9234\u82bd", target_term="Suzu"),  # 鈴芽, an explicit rendering of the variant
    ])
    db.commit()
    assert speaker_names(db) == {"\u9234\u82bd": "Suzu", "\u3059\u305a": "Suzume", "\u5c11\u5973": "Girl"}


def test_speaker_names_skips_a_glossary_entry_with_no_target(db):
    """A blank target is not a rendering, so it must not blank out a character's own English name."""
    db.add_all([
        Character(name_jp="\u9234\u82bd", given_en="Suzume"),
        GlossaryEntry(source_term="\u9234\u82bd", target_term="  "),
    ])
    db.commit()
    assert speaker_names(db) == {"\u9234\u82bd": "Suzume"}


def test_bgi_build_exports_plain_letters(tmp_path, monkeypatch):
    game = tmp_path / "g"
    game.mkdir()
    ctx = create_project(load_settings(), title="B", game_path=game, extracted_dir=None, game_exe=None, engine="bgi")
    with ctx.Session() as db:
        char = Character(name_jp="\u9234\u82bd", speaker_en="Ren\u00e9e")
        db.add(char)
        script = ScriptFile(relative_path="001_prologue.bgi", source_sha256="x")
        db.add(script)
        db.flush()
        db.add(Line(file_id=script.id, ordinal=1, line_type="message", source_raw="\u3042", source_hash="h1",
                    translation="caf\u00e9", status="accepted", character_id=char.id))
        db.commit()

    seen = {}

    def export(adapter_self, workdir, config, messages, out_dir, names=None):
        seen["messages"] = messages
        out_dir.mkdir(parents=True, exist_ok=True)
        return []

    def pack(adapter_self, scripts_dir, out_dir, workdir):
        (out_dir / "patch.bgi").write_bytes(b"BGI")
        return out_dir / "patch.bgi"

    monkeypatch.setattr(BgiAdapter, "export_scripts", export)
    monkeypatch.setattr(BgiAdapter, "build_patch", pack)
    build(ctx, load_settings())  # does not raise UnencodableText
    (message,) = seen["messages"]["001_prologue.bgi"]
    assert (message.body, message.speaker) == ("cafe", "Renee")
    with ctx.Session() as db:
        assert db.scalars(select(Line.translation)).one() == "caf\u00e9"  # the swap is export-only


def test_build_passes_the_names_map(tmp_path, monkeypatch):
    """Every other engine ignores it, but the build hands the map to the export all the same: an engine that writes a
    name into the script cannot reach the DB from its export."""
    game = tmp_path / "g"
    game.mkdir()
    ctx = create_project(load_settings(), title="B", game_path=game, extracted_dir=None, game_exe=None, engine="bgi")
    with ctx.Session() as db:
        db.add_all([
            Character(name_jp="\u9234\u82bd", given_en="Suzume"),
            GlossaryEntry(source_term="\u5c11\u5973", target_term="Girl"),
        ])
        script = ScriptFile(relative_path="001_prologue.bgi", source_sha256="x")
        db.add(script)
        db.flush()
        db.add(Line(file_id=script.id, ordinal=1, line_type="message", source_raw="\u3042", source_hash="h1",
                    translation="Hello.", status="accepted"))
        db.commit()
        expected = speaker_names(db)

    seen = {}

    def export(adapter_self, workdir, config, messages, out_dir, names=None):
        seen["names"] = names
        out_dir.mkdir(parents=True, exist_ok=True)
        return []

    def pack(adapter_self, scripts_dir, out_dir, workdir):
        (out_dir / "patch.bgi").write_bytes(b"BGI")
        return out_dir / "patch.bgi"

    monkeypatch.setattr(BgiAdapter, "export_scripts", export)
    monkeypatch.setattr(BgiAdapter, "build_patch", pack)
    build(ctx, load_settings())
    assert seen["names"] == expected == {"\u9234\u82bd": "Suzume", "\u5c11\u5973": "Girl"}


def test_collect_exports_blocks_stale_unresolved_semantic_macro_without_writes(db, project_ctx):
    project = db.query(Project).one()
    project.engine = "hibiki"
    project.parser_config = {"semantic_macros": {"narrator": "first_person"}}
    script = ScriptFile(relative_path="scenario/opening.ks.scn", source_sha256="source-hash")
    db.add(script)
    db.flush()
    bad = Line(file_id=script.id, ordinal=0, line_type="dialogue", source_raw="[narrator]は[name]",
               source_hash="bad-hash", translation="[narrator] saw [name]", status="accepted",
               qc_status="clean", qc_ignored=["UNRESOLVED_MACRO"])
    good = Line(file_id=script.id, ordinal=1, line_type="dialogue", source_raw="[narrator]は[name]",
                source_hash="good-hash", translation="I saw [name]", status="accepted", qc_status="clean")
    choice = Line(file_id=script.id, ordinal=2, line_type="choice", source_raw="[narrator]",
                  source_hash="choice-hash", translation="[narrator]", status="accepted", qc_status="clean")
    db.add_all([bad, good, choice])
    staged = project_ctx.dir / "source" / script.relative_path
    staged.parent.mkdir(parents=True, exist_ok=True)
    staged.write_bytes(b"original staged bytes")
    db.flush()
    before = [(line.source_raw, line.source_hash, line.ordinal, line.translation, line.status, line.qc_status)
              for line in (bad, good, choice)]
    messages = collect_exports(db, project, KirikiriAdapter(load_settings()))[script.relative_path]
    assert [(m.ordinal, m.body) for m in messages] == [(1, "I saw [name]"), (2, "[narrator]")]
    assert staged.read_bytes() == b"original staged bytes"
    assert [(line.source_raw, line.source_hash, line.ordinal, line.translation, line.status, line.qc_status)
            for line in (bad, good, choice)] == before


def test_semantic_install_refuses_missing_policy_before_adapter(tmp_path, monkeypatch):
    calls = []
    class StubAdapter(HibikiAdapter):
        def install_patch(self, *args):
            calls.append(args)
            raise AssertionError("stale patch must not install")
    monkeypatch.setitem(BY_ENGINE, "hibiki", StubAdapter)
    game = tmp_path / "game"
    game.mkdir()
    original = game / "original.dat"
    original.write_bytes(b"original")
    ctx = create_project(load_settings(), title="Policy install", game_path=game, extracted_dir=None, game_exe=None, engine="hibiki")
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        project.parser_config = {"semantic_macros": {"私": "first_person"}}
        db.commit()
    patch = ctx.dir / "build" / "patch.dat"
    patch.parent.mkdir()
    patch.write_bytes(b"old patch")
    with pytest.raises(ValueError, match="build the patch again: macro policy changed"):
        install(ctx, load_settings())
    assert calls == []
    assert original.read_bytes() == b"original"
    assert list(game.iterdir()) == [original]


def test_build_records_policy_and_failed_rebuild_removes_record(tmp_path, monkeypatch):
    from app.build_policy import build_policy_matches, project_policy
    game = tmp_path / "game"
    game.mkdir()
    ctx = create_project(load_settings(), title="Policy build", game_path=game, extracted_dir=None, game_exe=None, engine="hibiki")
    with ctx.Session() as db:
        db.get_one(Project, ctx.slug).parser_config = {"semantic_macros": {"narrator": "first_person"}}
        db.commit()
    def export(self, workdir, config, messages, scripts, names=None):
        scripts.mkdir(parents=True, exist_ok=True)
        return [scripts / "a"]
    def pack(self, scripts, out, workdir):
        (out / "patch.dat").write_bytes(b"patch")
        return out / "patch.dat"
    monkeypatch.setattr(HibikiAdapter, "export_scripts", export)
    monkeypatch.setattr(HibikiAdapter, "build_patch", pack)
    build(ctx, load_settings())
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        mapping, context = project_policy(project)
        assert build_policy_matches(ctx.dir / "build", engine="hibiki", mapping=mapping,
                                    masking_context=context, built_at=project.patch_built_at)
        timestamp = project.patch_built_at
    def fail(*args):
        raise RuntimeError("pack failed")
    monkeypatch.setattr(HibikiAdapter, "build_patch", fail)
    with pytest.raises(RuntimeError, match="pack failed"):
        build(ctx, load_settings())
    assert (ctx.dir / "build" / "semantic-policy.json").exists()
    with ctx.Session() as db:
        assert db.get_one(Project, ctx.slug).patch_built_at == timestamp
    with pytest.raises(ValueError):
        install(ctx, load_settings())


def test_build_blocks_api_policy_change_while_packing(tmp_path, monkeypatch, client):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    game = tmp_path / "game"
    game.mkdir()
    ctx = create_project(load_settings(), title="Build race", game_path=game, extracted_dir=None, game_exe=None, engine="hibiki")
    entered, release = Event(), Event()
    def export(self, workdir, config, messages, scripts, names=None):
        scripts.mkdir(parents=True, exist_ok=True)
        return [scripts / "a"]
    def pack(self, scripts, out, workdir):
        entered.set()
        assert release.wait(10)
        (out / "patch.dat").write_bytes(b"patch")
        return out / "patch.dat"
    monkeypatch.setattr(HibikiAdapter, "export_scripts", export)
    monkeypatch.setattr(HibikiAdapter, "build_patch", pack)
    with ThreadPoolExecutor() as pool:
        future = pool.submit(build, ctx, load_settings())
        try:
            assert entered.wait(10)
            response = client.patch(f"/api/projects/{ctx.slug}", json={"parser_config": {"semantic_macros": {"narrator": "first_person"}}})
            assert response.status_code == 409
        finally:
            release.set()
        future.result(timeout=10)
    assert client.patch(f"/api/projects/{ctx.slug}", json={"parser_config": {"semantic_macros": {"narrator": "first_person"}}}).status_code == 200
    with pytest.raises(ValueError, match="macro policy changed"):
        install(ctx, load_settings())


@pytest.mark.parametrize("loose", [False, True])
def test_recorded_policy_changes_refuse_install_for_file_and_folder(tmp_path, monkeypatch, client, loose):
    from datetime import UTC, datetime
    from app.build_policy import project_policy, write_build_policy
    calls = []
    class StubAdapter(HibikiAdapter):
        def patch_filename(self):
            return None if loose else "patch.dat"
        def install_patch(self, *args):
            calls.append(args)
            raise AssertionError("stale patch must not install")
    monkeypatch.setitem(BY_ENGINE, "hibiki", StubAdapter)
    game = tmp_path / "game"
    game.mkdir()
    original = game / "original.dat"
    original.write_bytes(b"original")
    backup = game / "backup.dat"
    backup.write_bytes(b"backup")
    ctx = create_project(load_settings(), title="Policy artifact", game_path=game, extracted_dir=None, game_exe=None, engine="hibiki")
    built_at = datetime.now(UTC)
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        project.parser_config = {"semantic_macros": {"narrator": "first_person"}}
        project.patch_built_at = built_at
        mapping, context = project_policy(project)
        db.commit()
    build_dir = ctx.dir / "build"
    build_dir.mkdir()
    artifact = build_dir / ("scripts" if loose else "patch.dat")
    if loose:
        artifact.mkdir()
        (artifact / "script").write_bytes(b"patch")
    else:
        artifact.write_bytes(b"patch")
    write_build_policy(build_dir, engine="hibiki", mapping=mapping, masking_context=context, built_at=built_at, errors_left_out=0, font_lowered=0)
    with ctx.Session() as db:
        db.get_one(Project, ctx.slug).parser_config = {"semantic_macros": {"narrator": "first_person"}, "skip_blocks": [["foo", "bar"]]}
        db.commit()
    response = client.post(f"/api/projects/{ctx.slug}/patch/install")
    assert response.status_code == 422 and "macro policy changed" in response.json()["detail"]
    with ctx.Session() as db:
        db.get_one(Project, ctx.slug).parser_config = {}
        db.commit()
    with pytest.raises(ValueError, match="macro policy changed"):
        install(ctx, load_settings())
    assert calls == []
    assert original.read_bytes() == b"original" and backup.read_bytes() == b"backup"
    assert sorted(p.name for p in game.iterdir()) == ["backup.dat", "original.dat"]


def test_install_serializes_with_policy_activation(tmp_path, monkeypatch, client):
    # Activation while Install copies is refused outright; once Install ends it applies and the old patch is stale.
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    entered, release = Event(), Event()
    class StubAdapter(HibikiAdapter):
        def install_patch(self, patch, game_path, *args):
            entered.set()
            assert release.wait(10)
            return InstallResult(name="patch.dat", sha256="x", dll_installed=False)
    monkeypatch.setitem(BY_ENGINE, "hibiki", StubAdapter)
    game = tmp_path / "game"
    game.mkdir()
    ctx = create_project(load_settings(), title="Install race", game_path=game, extracted_dir=None, game_exe=None, engine="hibiki")
    (ctx.dir / "build").mkdir()
    (ctx.dir / "build" / "patch.dat").write_bytes(b"legacy")
    mapping = {"parser_config": {"semantic_macros": {"narrator": "first_person"}}}
    with ThreadPoolExecutor() as pool:
        installed = pool.submit(install, ctx, load_settings())
        try:
            assert entered.wait(10)
            assert client.patch(f"/api/projects/{ctx.slug}", json=mapping).status_code == 409
        finally:
            release.set()
        assert installed.result(timeout=10).name == "patch.dat"
    with ctx.Session() as db:
        assert not db.get_one(Project, ctx.slug).parser_config.get("semantic_macros")
    assert client.patch(f"/api/projects/{ctx.slug}", json=mapping).status_code == 200
    with pytest.raises(ValueError, match="macro policy changed"):
        install(ctx, load_settings())


def test_game_folder_change_is_refused_while_install_copies(tmp_path, monkeypatch, client):
    # Install records its patch against the folder it copied into; moving the project mid-copy would lose it.
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    entered, release = Event(), Event()
    class StubAdapter(HibikiAdapter):
        def install_patch(self, patch, game_path, *args):
            entered.set()
            assert release.wait(10)
            return InstallResult(name="patch.dat", sha256="x", dll_installed=False)
    monkeypatch.setitem(BY_ENGINE, "hibiki", StubAdapter)
    monkeypatch.setattr("app.api.projects._checked_adapter", lambda *args: StubAdapter(load_settings()))
    game, other = tmp_path / "game", tmp_path / "other"
    game.mkdir()
    other.mkdir()
    ctx = create_project(load_settings(), title="Install move", game_path=game, extracted_dir=None, game_exe=None, engine="hibiki")
    (ctx.dir / "build").mkdir()
    (ctx.dir / "build" / "patch.dat").write_bytes(b"legacy")
    with ThreadPoolExecutor() as pool:
        installed = pool.submit(install, ctx, load_settings())
        try:
            assert entered.wait(10)
            assert client.patch(f"/api/projects/{ctx.slug}/game", json={"game_path": str(other)}).status_code == 409
        finally:
            release.set()
        assert installed.result(timeout=10).name == "patch.dat"
    with ctx.Session() as db:
        assert Path(db.get_one(Project, ctx.slug).game_path) == game


@pytest.mark.parametrize("change_during_detection", [False, True])
def test_game_folder_detection_runs_without_the_database_write_lock(tmp_path, monkeypatch, client, change_during_detection):
    # Detection can walk the whole game tree; a job's saves must not wait it out, and a change made meanwhile wins.
    import sqlite3
    game, other = tmp_path / "game", tmp_path / "other"
    game.mkdir()
    other.mkdir()
    ctx = create_project(load_settings(), title="Slow detect", game_path=game, extracted_dir=None, game_exe=None, engine="hibiki")
    def detect(*args):
        db = sqlite3.connect(ctx.dir / "project.db", timeout=0.2)
        try:
            db.execute("UPDATE project SET game_exe = ?" if change_during_detection else "UPDATE project SET title = title",
                       ("elsewhere.exe",) if change_during_detection else ())
            db.commit()
        finally:
            db.close()
        return HibikiAdapter(load_settings())
    monkeypatch.setattr("app.api.projects._checked_adapter", detect)
    response = client.patch(f"/api/projects/{ctx.slug}/game", json={"game_path": str(other)})
    assert response.status_code == (409 if change_during_detection else 200)
    with ctx.Session() as db:
        assert Path(db.get_one(Project, ctx.slug).game_path) == (game if change_during_detection else other)


def test_install_does_not_hold_the_database_write_lock_while_copying(tmp_path, monkeypatch):
    # A pipeline job may run during Install; its saves must not wait out a long archive copy and fail as locked.
    import sqlite3
    writes = []
    class StubAdapter(HibikiAdapter):
        def install_patch(self, *args):
            other = sqlite3.connect(ctx.dir / "project.db", timeout=0.2)
            try:
                other.execute("UPDATE project SET title = title")
                other.commit()
                writes.append("ok")
            finally:
                other.close()
            return InstallResult(name="patch.dat", sha256="x", dll_installed=False)
    monkeypatch.setitem(BY_ENGINE, "hibiki", StubAdapter)
    game = tmp_path / "game"
    game.mkdir()
    ctx = create_project(load_settings(), title="Install lock", game_path=game, extracted_dir=None, game_exe=None, engine="hibiki")
    (ctx.dir / "build").mkdir()
    (ctx.dir / "build" / "patch.dat").write_bytes(b"legacy")
    assert install(ctx, load_settings()).name == "patch.dat"
    assert writes == ["ok"]


@pytest.mark.parametrize("loose", [False, True])
def test_interrupted_rebuild_does_not_expose_old_semantic_artifact_as_legacy(tmp_path, monkeypatch, loose):
    from datetime import UTC, datetime
    from app import patching
    from app.build_policy import project_policy, write_build_policy
    class StubAdapter(HibikiAdapter):
        def patch_filename(self):
            return None if loose else "patch.dat"
        def install_patch(self, *args):
            raise AssertionError("old semantic artifact must not install")
    monkeypatch.setitem(BY_ENGINE, "hibiki", StubAdapter)
    game = tmp_path / "game"
    game.mkdir()
    original = game / "original.dat"
    original.write_bytes(b"original")
    ctx = create_project(load_settings(), title="Interrupted policy build", game_path=game, extracted_dir=None, game_exe=None, engine="hibiki")
    built_at = datetime.now(UTC)
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        project.parser_config = {"semantic_macros": {"narrator": "first_person"}}
        project.patch_built_at = built_at
        mapping, context = project_policy(project)
        db.commit()
    build_dir = ctx.dir / "build"
    build_dir.mkdir()
    artifact = build_dir / ("scripts" if loose else "patch.dat")
    if loose:
        artifact.mkdir()
        (artifact / "scene").write_bytes(b"semantic")
    else:
        artifact.write_bytes(b"semantic")
    write_build_policy(build_dir, engine="hibiki", mapping=mapping, masking_context=context, built_at=built_at, errors_left_out=0, font_lowered=0)
    with ctx.Session() as db:
        db.get_one(Project, ctx.slug).parser_config = {}
        db.commit()
    def interrupt(path):
        raise RuntimeError("interrupted at artifact removal")
    monkeypatch.setattr(patching, "_remove", interrupt)
    with pytest.raises(RuntimeError, match="interrupted at artifact removal"):
        build(ctx, load_settings())
    with pytest.raises(ValueError, match="macro policy changed"):
        install(ctx, load_settings())
    assert original.read_bytes() == b"original" and artifact.exists()


def test_empty_policy_ignores_masking_context_edits(db, project):
    from app.build_policy import project_policy
    project.engine = "hibiki"
    project.parser_config = {}
    before = project_policy(project)
    project.parser_config = {"skip_blocks": [["foo", "bar"]], "tag_classes": {"keep": ["example"]}}
    assert project_policy(project) == before == ({}, ())


@pytest.mark.parametrize("loose", [False, True])
def test_partial_failed_pack_is_never_treated_as_legacy(tmp_path, monkeypatch, loose):
    class StubAdapter(HibikiAdapter):
        def patch_filename(self):
            return None if loose else "patch.dat"
        def export_scripts(self, workdir, config, messages, scripts, names=None):
            scripts.mkdir(parents=True, exist_ok=True)
            (scripts / "scene").write_bytes(b"partial")
            return [scripts / "scene"]
        def build_patch(self, scripts, out, workdir):
            if not loose:
                (out / "patch.dat").write_bytes(b"partial")
            raise RuntimeError("pack failed")
        def install_patch(self, *args):
            raise AssertionError("partial build must not install")
    monkeypatch.setitem(BY_ENGINE, "hibiki", StubAdapter)
    game = tmp_path / "game"
    game.mkdir()
    ctx = create_project(load_settings(), title="Partial pack", game_path=game, extracted_dir=None, game_exe=None, engine="hibiki")
    with pytest.raises(RuntimeError, match="pack failed"):
        build(ctx, load_settings())
    with pytest.raises(ValueError, match="macro policy changed"):
        install(ctx, load_settings())


ENCODING_ISSUE = {"rule": "ENCODING", "message": "cannot store: é", "severity": "error", "key": ""}


def error_line(db, path, ordinal, status="drafted", issues=None):
    script = db.query(ScriptFile).filter_by(relative_path=path).one_or_none()
    if script is None:
        script = ScriptFile(relative_path=path, source_sha256="x")
        db.add(script)
        db.flush()
    line = Line(file_id=script.id, ordinal=ordinal, line_type="dialogue", source_raw="あ", source_hash="h",
                translation="é", status=status, qc_status="error", qc_issues=[ENCODING_ISSUE] if issues is None else issues)
    db.add(line)
    db.flush()
    return line


def test_readiness_lists_error_lines_in_script_order(db):
    b1 = error_line(db, "b.ks", 1, "drafted")
    a5 = error_line(db, "a.ks", 5, "reviewed")
    a2 = error_line(db, "a.ks", 2, "approved")
    assert readiness(db)["error_lines"] == [
        {"id": a2.id, "file": "a.ks", "label": "Encoding"},
        {"id": a5.id, "file": "a.ks", "label": "Encoding"},
        {"id": b1.id, "file": "b.ks", "label": "Encoding"},
    ]


def test_readiness_labels_the_first_error_issue(db):
    warning = {"rule": "GLOSSARY", "message": "Glossary: x", "severity": "warning", "key": ""}
    line = error_line(db, "a.ks", 0, issues=[warning, ENCODING_ISSUE])
    assert readiness(db)["error_lines"] == [{"id": line.id, "file": "a.ks", "label": "Encoding"}]


def test_readiness_leaves_out_orphaned_error_lines(db):
    kept = error_line(db, "a.ks", 0)
    error_line(db, "a.ks", 1, "orphaned")
    result = readiness(db)
    assert [item["id"] for item in result["error_lines"]] == [kept.id]
    assert result["errors"] == 1


def test_readiness_shows_at_most_twenty(db):
    for ordinal in range(25):
        error_line(db, "a.ks", ordinal)
    result = readiness(db)
    assert len(result["error_lines"]) == 20 and result["errors"] == 25


def test_progress_has_no_error_lines(db):
    assert "error_lines" not in progress(db)


# --- BGI font size: the build wraps each message at the box of the size it is drawn at ---------------------------

TEN = "one two three four five six seven eight nine ten"


def _font_project(db, ctx, default, *, count=1):
    """A BGI project whose `font.bgi` has a `_Font(65)` call over `count` messages, one translated line each."""
    project = db.query(Project).one()
    project.engine, project.chars_per_line, project.lines_per_box = "bgi", 48, 3
    project.parser_config = {"bgi_default_font_size": default} if default else {}
    source = ctx.dir / "source"
    source.mkdir(exist_ok=True)
    messages = [op for _ in range(count) for op in ((0x0003, "\u3053\u3093\u306b\u3061\u306f"), (0x0140,))]
    (source / "font.bgi").write_bytes(bgi_script(*font_call(65), *messages))
    (source / "font.bgi.json").write_text(json.dumps([{"message": "x"}] * count), encoding="utf-8")
    script = ScriptFile(relative_path="font.bgi", source_sha256="x")
    db.add(script)
    db.flush()
    db.add_all(Line(file_id=script.id, ordinal=i, line_type="message", source_raw="\u3042", source_hash=f"h{i}",
                    translation=TEN, status="accepted") for i in range(count))
    db.commit()
    return project


def test_without_the_setting_a_bgi_message_wraps_at_the_project_width(db, project_ctx):
    project = _font_project(db, project_ctx, None)
    (message,) = collect_exports(db, project, BgiAdapter(load_settings()))["font.bgi"]
    assert message.body == wrap_bgi(TEN, 48) and message.font_size is None and message.font_from is None


def test_a_message_the_size_does_not_fit_is_wrapped_at_the_lowered_size_box(db, project_ctx):
    project = _font_project(db, project_ctx, 36)
    (message,) = collect_exports(db, project, BgiAdapter(load_settings()))["font.bgi"]
    assert (message.font_size, message.font_from) == (54, 65)
    assert message.body == wrap_bgi(TEN, 32)  # 48 * 36 // 54


def test_a_script_whose_sidecar_count_changed_wraps_at_the_project_width(db, project_ctx):
    project = _font_project(db, project_ctx, 36)
    (project_ctx.dir / "source/font.bgi.json").write_text(json.dumps([{"message": "x"}] * 2), encoding="utf-8")
    (message,) = collect_exports(db, project, BgiAdapter(load_settings()))["font.bgi"]
    assert message.body == wrap_bgi(TEN, 48) and message.font_size is None and message.font_from is None


def test_a_non_bgi_engine_ignores_the_setting(db, project_ctx):
    project = _font_project(db, project_ctx, 36)
    project.engine = "yuris"
    (message,) = collect_exports(db, project, BgiAdapter(load_settings()))["font.bgi"]
    assert message.body == wrap_bgi(TEN, 48) and message.font_size is None


def _build_font_project(project_ctx, monkeypatch):
    def export(adapter_self, workdir, config, messages, out_dir, names=None):
        out_dir.mkdir(parents=True, exist_ok=True)
        return []

    def pack(adapter_self, scripts_dir, out_dir, workdir):
        (out_dir / "patch.bgi").write_bytes(b"BGI")
        return out_dir / "patch.bgi"

    monkeypatch.setattr(BgiAdapter, "export_scripts", export)
    monkeypatch.setattr(BgiAdapter, "build_patch", pack)
    build(project_ctx, load_settings())


@pytest.mark.parametrize(("default", "lowered"), [(None, 0), (36, 2)])
def test_the_build_record_counts_the_messages_it_lowered(db, project_ctx, monkeypatch, default, lowered):
    from app.build_policy import read_font_lowered
    _font_project(db, project_ctx, default, count=2)
    _build_font_project(project_ctx, monkeypatch)
    assert read_font_lowered(project_ctx.dir / "build") == lowered


def test_which_engines_read_the_speaker_name_map():
    assert [c for c in ADAPTERS if c.reads_speaker_names()] == [YurisAdapter, ArtemisAdapter, CatSystem2Adapter, TyranoScriptAdapter]


def _one_line_project(tmp_path, engine: str, rel: str):
    game = tmp_path / "g"
    game.mkdir()
    ctx = create_project(load_settings(), title="S", game_path=game, extracted_dir=None, game_exe=None, engine=engine)
    with ctx.Session() as db:
        script = ScriptFile(relative_path=rel, source_sha256="x")
        db.add(script)
        db.flush()
        db.add(Line(file_id=script.id, ordinal=0, line_type="dialogue", source_raw="\u3042", source_hash="h0",
                    translation="before", status="accepted"))
        db.commit()
    return ctx


def test_a_failed_loose_script_build_is_not_built(tmp_path, monkeypatch):
    from app.patch_state import build_state
    ctx = _one_line_project(tmp_path, "bgi", "001_prologue.bgi")

    def export(adapter_self, workdir, config, messages, out_dir, names=None):
        out_dir.mkdir(parents=True, exist_ok=True)
        raise RuntimeError("VNTextPatch failed: x")

    monkeypatch.setattr(BgiAdapter, "export_scripts", export)
    with pytest.raises(RuntimeError):
        build(ctx, load_settings())
    patch = patch_path(ctx.dir / "build", "bgi", load_settings())
    assert patch.exists()
    with ctx.Session() as db:
        assert build_state(db, patch) == "not_built"


@pytest.mark.parametrize("edit,state", [(True, "stale"), (False, "current")])
def test_an_edit_made_during_the_build_leaves_it_stale(tmp_path, monkeypatch, edit, state):
    from app.patch_state import build_state
    ctx = _one_line_project(tmp_path, "hibiki", "common.ks")

    def export(adapter_self, workdir, config, messages, out_dir, names=None):
        if edit:
            with ctx.Session() as db:
                db.query(Line).one().translation = "after"
                db.commit()
        out_dir.mkdir(parents=True, exist_ok=True)
        return [out_dir / "common.ks"]

    def pack(adapter_self, scripts_dir, out_dir, workdir):
        (out_dir / "patch.dat").write_bytes(b"DAT")
        return out_dir / "patch.dat"

    monkeypatch.setattr(HibikiAdapter, "export_scripts", export)
    monkeypatch.setattr(HibikiAdapter, "build_patch", pack)
    patch = build(ctx, load_settings())
    with ctx.Session() as db:
        assert build_state(db, patch) == state


# --- CatSystem2 small text: a line that does not fit the box at normal size is drawn small ------------------------

LONG = " ".join(["letter"] * 20)  # 139 characters: three rows of 68
SHORT = " ".join(["letter"] * 14)  # 97 characters: two rows of 68


def _cs2_project(db, ctx, translations, *, normal=68, source="「あ」", line_type="dialogue"):
    """A CatSystem2 project with a box of 80 x 2 and one staged message per translation."""
    project = db.query(Project).one()
    project.engine, project.chars_per_line, project.lines_per_box = "catsystem2", 80, 2
    project.parser_config = {"cs2_normal_chars": normal} if normal else {}
    (ctx.dir / "source").mkdir(exist_ok=True)
    strings = [op for _ in translations for op in ((0x20, source), (0x02, ""))]
    (ctx.dir / "source/a.cst").write_bytes(make_cst(strings))
    script = ScriptFile(relative_path="a.cst", source_sha256="x")
    db.add(script)
    db.flush()
    db.add_all(Line(file_id=script.id, ordinal=i, line_type=line_type, source_raw="\u3042", source_hash=f"h{i}",
                    translation=text, status="accepted") for i, text in enumerate(translations))
    db.commit()
    return project


def _small(db, project) -> list[bool]:
    return [m.small for m in collect_exports(db, project, CatSystem2Adapter(load_settings()))["a.cst"]]


def test_text_that_needs_a_third_row_at_normal_size_is_marked_small(db, project_ctx):
    assert _small(db, _cs2_project(db, project_ctx, [LONG, SHORT])) == [True, False]


def test_one_word_wider_than_a_normal_row_is_marked_small(db, project_ctx):
    assert _small(db, _cs2_project(db, project_ctx, ["a" * 75, "a" * 68])) == [True, False]


def test_no_line_is_small_while_the_normal_width_is_not_set(db, project_ctx):
    assert _small(db, _cs2_project(db, project_ctx, [LONG], normal=None)) == [False]


def test_a_line_that_sets_its_own_size_is_never_marked_small(db, project_ctx):
    assert _small(db, _cs2_project(db, project_ctx, [LONG], source="\\fl「あ」\\fn")) == [False]


def test_a_choice_is_never_marked_small(db, project_ctx):
    assert _small(db, _cs2_project(db, project_ctx, [LONG], line_type="choice")) == [False]


@pytest.mark.parametrize("damage", [lambda path: path.unlink(), lambda path: path.write_bytes(b"broken")])
def test_a_script_that_cannot_be_read_marks_nothing(db, project_ctx, damage):
    project = _cs2_project(db, project_ctx, [LONG])
    damage(project_ctx.dir / "source/a.cst")
    assert _small(db, project) == [False]


def test_the_build_counts_small_lines_as_drawn_at_a_smaller_font(db, project_ctx, monkeypatch):
    from app.build_policy import read_font_lowered
    _cs2_project(db, project_ctx, [LONG, SHORT])

    def export(adapter_self, workdir, config, messages, out_dir, names=None):
        return []

    def pack(adapter_self, scripts_dir, out_dir, workdir):
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "patch.int").write_bytes(b"KIF")
        return out_dir / "patch.int"

    monkeypatch.setattr(CatSystem2Adapter, "export_scripts", export)
    monkeypatch.setattr(CatSystem2Adapter, "build_patch", pack)
    build(project_ctx, load_settings())
    assert read_font_lowered(project_ctx.dir / "build") == 1


# --- NScripter2: the export is the game's own script text, wrapped in its cells -----------------------------------


@pytest.mark.parametrize(("line_type", "translation", "body"), [
    ("dialogue", "aaaa bbbb♥", "aaaa\\nbbbb〓"),
    ("choice", 'Go "now"♥', "Go ”now”"),
    ("narration", "《あ》", ""),
])
def test_collect_exports_makes_nscripter2_script_text(db, project, line_type, translation, body):
    project.engine, project.chars_per_line, project.lines_per_box = "nscripter2", 9, 5
    script = ScriptFile(relative_path="02_s00", source_sha256="x")
    db.add(script)
    db.flush()
    db.add(Line(file_id=script.id, ordinal=0, line_type=line_type, source_raw="\u3042", source_hash="h0",
                translation=translation, status="accepted"))
    db.commit()
    messages = collect_exports(db, project, NScripter2Adapter(load_settings()))
    assert [m.body for m in messages["02_s00"]] == [body]


@pytest.mark.parametrize("line_type", ["dialogue", "choice"])
def test_collect_exports_hands_tyranoscript_text_over_as_stored(db, project, line_type):
    project.engine = "tyranoscript"
    script = ScriptFile(relative_path="a.ks", source_sha256="x")
    db.add(script)
    db.flush()
    db.add(Line(file_id=script.id, ordinal=0, line_type=line_type, source_raw="\u3042", source_hash="h0",
                translation="[[note] go [wait time=1]on", status="accepted"))
    db.commit()
    messages = collect_exports(db, project, TyranoScriptAdapter(load_settings()))
    assert [m.body for m in messages["a.ks"]] == ["[[note] go [wait time=1]on"]


def test_a_heart_does_not_stop_an_nscripter2_build(tmp_path, monkeypatch):
    ctx = _one_line_project(tmp_path, "nscripter2", "02_s00")
    with ctx.Session() as db:
        db.query(Line).one().translation = "Love you♥"
        db.commit()

    def export(adapter_self, workdir, config, messages, out_dir, names=None):
        out_dir.mkdir(parents=True, exist_ok=True)
        return [out_dir / "02.txt"]

    monkeypatch.setattr(NScripter2Adapter, "export_scripts", export)
    monkeypatch.setattr(NScripter2Adapter, "build_patch", lambda self, scripts, out, workdir: scripts)
    assert build(ctx, load_settings()).is_dir()
