"""`BgiAdapter.export_scripts`: the sidecar's entries with the translated ones replaced, the break a real newline.

BGI's break is a newline; `[r]` and the PSB's `\\n` are Kirikiri conventions and must never be written here.
"""

import json
import shutil
import struct
from dataclasses import replace
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.db.models import Line, ScriptFile
from app.engines.base import ExportMessage, StaleExport
from app.engines.bgi.adapter import BGI_BREAK, BgiAdapter, is_bgi, wrap_bgi
from app.engines.bgi.fonts import script_fonts
from app.engines.bgi.markup import CUE, from_plain, to_plain
from app.engines.bgi.script import as_json, read_script
from app.engines.kirikiri.adapter import KirikiriAdapter
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.scn import entry_hash
from app.engines.kirikiri.tags import mask, unmask
from app.patching import _adapter, collect_exports

from .helpers import SAY, bgi_script, font_call, push

FIXTURES = Path(__file__).parents[2] / "fixtures/bgi"

SCENE_A = (FIXTURES / "scene_a.bgi").read_bytes()
SCENE_A_JSON = json.loads((FIXTURES / "scene_a.json").read_text(encoding="utf-8"))


@pytest.fixture
def bgi_workdir(tmp_path):
    """`scene_a.bgi` and VNTextPatch's own JSON staged as an import leaves them."""
    work = tmp_path / "w"
    (work / "source").mkdir(parents=True)
    (work / "source/scene_a.bgi").write_bytes(SCENE_A)
    shutil.copyfile(FIXTURES / "scene_a.json", work / "source/scene_a.bgi.json")
    return work


def entries(path: Path) -> list[dict]:
    return as_json(read_script(path.read_bytes()))


def stage(tmp_path: Path, **scripts: bytes) -> Path:
    """Each `<name>.bgi` staged with the sidecar an import would have stored for it."""
    source = tmp_path / "w/source"
    source.mkdir(parents=True)
    for name, data in scripts.items():
        (source / f"{name}.bgi").write_bytes(data)
        sidecar = json.dumps(as_json(read_script(data)), ensure_ascii=False)
        (source / f"{name}.bgi.json").write_text(sidecar, "utf-8")
    return source.parent


def export(workdir: Path, out: Path, messages: dict[str, list[ExportMessage]]) -> list[Path]:
    return BgiAdapter(load_settings()).export_scripts(workdir, {}, messages, out)


def hash_of(i: int) -> str:
    return entry_hash(SCENE_A_JSON[i].get("name"), SCENE_A_JSON[i]["message"])


def test_export_replaces_only_translated_messages(tmp_path, bgi_workdir):
    msg = ExportMessage(1, hash_of(1), "Nasuka", "Huh?")
    out = tmp_path / "patch"
    assert export(bgi_workdir, out, {"scene_a.bgi": [msg]}) == [out / "scene_a.bgi"]
    got = entries(out / "scene_a.bgi")
    assert got[1] == {"name": "Nasuka", "message": "Huh?"}
    assert got[:1] + got[2:] == SCENE_A_JSON[:1] + SCENE_A_JSON[2:]  # every other entry untouched
    assert list(out.iterdir()) == [out / "scene_a.bgi"]  # nothing else leaks into the patch


def test_an_untranslated_speaker_stays(tmp_path, bgi_workdir):
    msg = ExportMessage(1, hash_of(1), None, "Huh?")  # no English name yet: the entry's own name stays
    out = tmp_path / "patch"
    export(bgi_workdir, out, {"scene_a.bgi": [msg]})
    assert entries(out / "scene_a.bgi")[1] == {"name": SCENE_A_JSON[1]["name"], "message": "Huh?"}


def test_a_sidecar_written_the_way_vntextpatch_wrote_it_is_accepted(tmp_path, bgi_workdir):
    sidecar = json.dumps(SCENE_A_JSON, ensure_ascii=False, indent=2)
    (bgi_workdir / "source/scene_a.bgi.json").write_text(sidecar, encoding="utf-8-sig")
    out = tmp_path / "patch"
    export(bgi_workdir, out, {"scene_a.bgi": [ExportMessage(1, hash_of(1), "Nasuka", "Huh?")]})
    assert entries(out / "scene_a.bgi")[1] == {"name": "Nasuka", "message": "Huh?"}


def test_a_wrapped_message_uses_a_real_newline_not_the_r_token(tmp_path, bgi_workdir):
    text = "The Holy Grail War begins tonight. There is no turning back."
    assert wrap_bgi(text, 30) == f"The Holy Grail War begins{BGI_BREAK}tonight. There is no turning{BGI_BREAK}back."
    out = tmp_path / "patch"
    export(bgi_workdir, out, {"scene_a.bgi": [ExportMessage(1, hash_of(1), None, wrap_bgi(text, 30))]})
    message = entries(out / "scene_a.bgi")[1]["message"]
    assert message == f"The Holy Grail War begins{BGI_BREAK}tonight. There is no turning{BGI_BREAK}back."
    assert "[r]" not in message and "\\n" not in message  # neither Kirikiri token: both would show as text


def test_an_existing_newline_in_a_message_survives_a_round_trip(tmp_path):
    # two messages in the test games carry a real break; they must not be escaped or dropped
    text = "一行目\n二行目"
    work = stage(tmp_path, scene=bgi_script(push(text), SAY, push("うん"), SAY))
    out = tmp_path / "patch"
    export(work, out, {"scene.bgi": [ExportMessage(1, entry_hash(None, "うん"), None, "one\r\ntwo")]})
    got = entries(out / "scene.bgi")
    assert got[0]["message"] == text  # left alone, break intact
    assert got[1]["message"] == "one\r\ntwo"  # written verbatim, not turned into `\\n` or `[r]`


@pytest.mark.parametrize("ordinal, source_hash", [
    (1, "0" * 40),  # the entry changed
    (len(SCENE_A_JSON), hash_of(1)),  # the entry is gone
    (-1, hash_of(1)),  # not an index, though the last entry matches it
])
def test_a_stale_hash_fails_the_export(tmp_path, bgi_workdir, ordinal, source_hash):
    with pytest.raises(StaleExport) as e:
        export(bgi_workdir, tmp_path / "patch", {"scene_a.bgi": [ExportMessage(ordinal, source_hash, None, "Hi")]})
    assert e.value.relative_path == "scene_a.bgi"


def test_a_file_with_no_messages_is_not_exported(tmp_path, bgi_workdir):
    out = tmp_path / "patch"
    out.mkdir()
    (out / "stale.bgi").write_bytes(b"old")
    assert export(bgi_workdir, out, {"scene_a.bgi": []}) == []
    assert list(out.iterdir()) == []


def test_a_build_keeps_the_mark_in_translated_and_untranslated_lines(tmp_path):
    data = bgi_script(push("あ@@"), SAY, push("い@@"), SAY).replace(b"@@", b"\xff\x01")
    work, out = stage(tmp_path, scene=data), tmp_path / "patch"
    export(work, out, {"scene.bgi": [ExportMessage(0, entry_hash(None, "あ" + CUE), None, "Ah [T0]")]})
    assert entries(out / "scene.bgi") == [{"message": "Ah " + CUE}, {"message": "い" + CUE}]


def test_a_speaker_is_written_only_where_the_script_has_one_name(tmp_path):
    say = (push("やあ"), SAY)
    data = bgi_script(push("なな"), *say, *say, push("なな"), push(""), SAY, push("リコ"), *say)
    work, out = stage(tmp_path, scene=data), tmp_path / "patch"
    export(work, out, {"scene.bgi": [
        ExportMessage(0, entry_hash("なな", "やあ"), "Nana", "Hi"),
        ExportMessage(1, entry_hash(None, "やあ"), "Nana", "Hi"),
        ExportMessage(2, entry_hash(None, "やあ"), "Nana", "Hi"),
    ]})
    assert entries(out / "scene.bgi") == [
        {"name": "Nana", "message": "Hi"}, {"message": "Hi"}, {"names": ["なな", "リコ"], "message": "Hi"}]


def test_a_sidecar_that_differs_from_the_script_is_stale(tmp_path):
    work = stage(tmp_path, scene=bgi_script(push("やあ"), SAY))
    (work / "source/scene.bgi.json").write_text('[{"message": "うん"}]', "utf-8")
    with pytest.raises(StaleExport):
        export(work, tmp_path / "patch", {"scene.bgi": [ExportMessage(0, entry_hash(None, "うん"), None, "Hi")]})


def test_a_script_that_can_no_longer_be_read_is_stale(tmp_path):
    work = stage(tmp_path, scene=bgi_script(push("やあ"), SAY))
    (work / "source/scene.bgi").write_bytes(b"not a script")
    with pytest.raises(StaleExport):
        export(work, tmp_path / "patch", {"scene.bgi": [ExportMessage(0, entry_hash(None, "やあ"), None, "Hi")]})


def test_a_refused_build_leaves_no_script_behind(tmp_path):
    data = bgi_script(push("やあ"), SAY)
    work, out = stage(tmp_path, a=data, b=data), tmp_path / "patch"
    good = ExportMessage(0, entry_hash(None, "やあ"), None, "Hi")
    with pytest.raises(StaleExport):
        export(work, out, {"a.bgi": [good], "b.bgi": [replace(good, source_hash="0" * 40)]})
    assert list(out.iterdir()) == []


def test_collect_exports_sends_bgi_lines_to_the_bgi_adapter(db, project):
    project.engine, project.chars_per_line = "bgi", 10
    script = ScriptFile(relative_path="scene_a.bgi", source_sha256="x")
    db.add(script)
    db.flush()
    db.add(Line(file_id=script.id, ordinal=0, line_type="narration", source_raw="あ", source_hash="h",
                translation="One two three four", status="accepted"))
    db.flush()
    (message,) = collect_exports(db, project, BgiAdapter(load_settings()))["scene_a.bgi"]
    assert message.body == f"One two{BGI_BREAK}three four"  # BGI's break, never `[r]`


def test_a_kirikiri_project_still_gets_the_kirikiri_adapter(db, project):
    assert isinstance(_adapter(load_settings(), "kirikiri"), KirikiriAdapter)
    assert isinstance(_adapter(load_settings(), "bgi"), BgiAdapter)
    project.chars_per_line = 10
    script = ScriptFile(relative_path="a.ks.scn", source_sha256="x")  # a message file: no source to read
    db.add(script)
    db.flush()
    db.add(Line(file_id=script.id, ordinal=0, line_type="narration", source_raw="あ", source_hash="h",
                translation="One two three four", status="accepted"))
    db.flush()
    (message,) = collect_exports(db, project, KirikiriAdapter(load_settings()))["a.ks.scn"]
    assert message.body == "One two[r]three four"  # Kirikiri's wrap is unchanged


def test_is_bgi():
    assert is_bgi("scene_a.bgi") and is_bgi("sub/SCENE.BGI")
    assert not is_bgi("scenario/first.ks") and not is_bgi("a.ks.scn")


def test_a_stored_escape_exports_as_one_bracket(db, project):
    # The DB keeps a literal `[` as `[[` for every engine; Kirikiri undoes it in from_kag, BGI must undo it here,
    # or the game draws a double bracket while the Scripts grid shows one.
    project.engine, project.chars_per_line = "bgi", 200
    script = ScriptFile(relative_path="scene_a.bgi", source_sha256="x")
    db.add(script)
    db.flush()
    db.add(Line(file_id=script.id, ordinal=0, line_type="narration", source_raw="あ", source_hash="h",
                translation="[[laughs] He said", status="accepted"))
    db.flush()
    (message,) = collect_exports(db, project, BgiAdapter(load_settings()))["scene_a.bgi"]
    assert message.body == "[laughs] He said"


def test_a_kirikiri_escape_is_still_undone_by_its_own_path(db, project):
    # the same stored text on a Kirikiri message keeps its existing behaviour (from_kag, not this branch)
    project.chars_per_line = 200
    script = ScriptFile(relative_path="a.ks.scn", source_sha256="x")
    db.add(script)
    db.flush()
    db.add(Line(file_id=script.id, ordinal=0, line_type="narration", source_raw="あ", source_hash="h",
                translation="[[laughs] He said", status="accepted"))
    db.flush()
    (message,) = collect_exports(db, project, KirikiriAdapter(load_settings()))["a.ks.scn"]
    assert message.body == "[[laughs] He said"  # Kirikiri's _scn_entries applies from_kag on export


def test_a_cue_survives_the_pipeline_and_the_export(db, project):
    # The pipeline masks a BGI source with the Kirikiri parser, so the cue's stored form must be one that parser turns
    # into a kept placeholder; `[[T0]]` read as an escaped bracket and shipped "[T0]]" into the game.
    source, tokens = to_plain("あ" + CUE + "い")
    masked = mask(source, ParserConfig())
    assert masked.view == "あ[[T0]]い" and len(masked.tags) == 1  # a placeholder the model must keep, and QC checks
    stored = unmask(masked.view.replace("あ", "Ah ").replace("い", " yes"), masked)
    project.engine, project.chars_per_line = "bgi", 200
    script = ScriptFile(relative_path="scene_a.bgi", source_sha256="x")
    db.add(script)
    db.flush()
    db.add(Line(file_id=script.id, ordinal=0, line_type="narration", source_raw=source, source_hash="h",
                translation=stored, status="accepted"))
    db.flush()
    (message,) = collect_exports(db, project, BgiAdapter(load_settings()))["scene_a.bgi"]
    assert from_plain(message.body, tokens) == "Ah " + CUE + " yes"


# --- a lowered `_Font` call ---------------------------------------------------------------------------------------

FONT_MESSAGE = "こんにちは"
FONT_SCRIPT = bgi_script(*font_call(65), (0x0003, FONT_MESSAGE), (0x0140,))


@pytest.fixture
def font_workdir(tmp_path):
    work = tmp_path / "w"
    (work / "source").mkdir(parents=True)
    (work / "source/font.bgi").write_bytes(FONT_SCRIPT)
    (work / "source/font.bgi.json").write_text(json.dumps([{"message": FONT_MESSAGE}], ensure_ascii=False), "utf-8")
    return work


def font_offset(work: Path) -> int:
    return script_fonts(work, "font.bgi").calls[0].offset


def font_message(**fields) -> ExportMessage:
    return ExportMessage(0, entry_hash(None, FONT_MESSAGE), None, "Hi", **fields)


def test_a_lowered_call_writes_its_new_size_into_the_script(tmp_path, font_workdir, caplog):
    out = tmp_path / "patch"
    with caplog.at_level("INFO", logger="app.engines.bgi.adapter"):
        export(font_workdir, out, {"font.bgi": [font_message(font_size=54, font_from=65)]})
    offset = font_offset(font_workdir)
    assert struct.unpack_from("<i", (out / "font.bgi").read_bytes(), offset) == (54,)
    assert "font.bgi" in caplog.text and str(offset) in caplog.text and "65" in caplog.text and "54" in caplog.text
    assert (font_workdir / "source/font.bgi").read_bytes() == FONT_SCRIPT  # the staged source is never touched


def test_a_message_that_was_not_lowered_leaves_the_size_as_it_was(tmp_path, font_workdir):
    out = tmp_path / "patch"
    export(font_workdir, out, {"font.bgi": [font_message(font_size=65)]})
    assert struct.unpack_from("<i", (out / "font.bgi").read_bytes(), font_offset(font_workdir)) == (65,)
    assert entries(out / "font.bgi") == [{"message": "Hi"}]


def test_an_operand_that_is_not_the_calls_size_refuses_the_build(tmp_path, font_workdir):
    data = bytearray(FONT_SCRIPT)
    struct.pack_into("<i", data, font_offset(font_workdir), 66)
    (font_workdir / "source/font.bgi").write_bytes(bytes(data))
    with pytest.raises(RuntimeError, match="font.bgi"):
        export(font_workdir, tmp_path / "patch", {"font.bgi": [font_message(font_size=54, font_from=65)]})


def test_a_script_that_fails_the_check_refuses_the_build(tmp_path, font_workdir, monkeypatch):
    monkeypatch.setattr("app.engines.bgi.adapter.write_script", lambda data, texts, numbers=None: data)
    with pytest.raises(RuntimeError, match="font.bgi: the written"):
        export(font_workdir, tmp_path / "patch", {"font.bgi": [font_message(font_size=54, font_from=65)]})
