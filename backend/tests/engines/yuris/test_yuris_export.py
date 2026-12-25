"""The Yu-ris export and build: translations written into the staged scripts, then one `.ypf` holding them.

The scripts are small real `.ybn` files (`tests/helpers/ybn.py`), so a build is checked by reading what it wrote.
"""

import json
import logging
import struct
import subprocess
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.base import ExportMessage, StaleExport, promote_source
from app.engines.bgi.encoding import UnencodableText
from app.engines.kirikiri import scn
from app.engines.yuris import adapter as adapter_module
from app.engines.yuris import script
from app.engines.yuris.adapter import MANIFEST, YurisAdapter, _hash
from app.engines.yuris.ypf import read_ypf
from app.patching import validate_encoding
from tests.helpers.ybn import NAMES, build_ybn, build_ysc, const, number, text, var
from tests.helpers.ypf import build_ypf, extract_game

YSC = build_ysc()  # the command list every scenario is read with
TRAILER = b"\x00\x04\x00\x00\x01\x00\x00\x00" + b"\xaa" * 16
SCENARIO = "ysbin/yst00001.ybn"
NAME_LIST = "ysbin/yst00002.ybn"
CODE = "KOH_strt_010000000100_15"


def line(*pieces):
    """One story line stored in several attributes (a string is a `WORD`, else a `_`), then its `RETURNCODE`."""
    commands = [("WORD", [text(p)]) if isinstance(p, str) else ("_", [p]) for p in pieces]
    return [*commands, ("RETURNCODE", [number(1)])]


def ybn(*commands):
    return build_ybn([command for group in commands for command in group])


def name_list(*names, extra=()):
    calls = [("GOSUB", [const("ES.CHAR.NAME"), const(n), const(n)]) for n in names]
    return ybn(calls, *extra)


STORY_BLOB = ybn(line("こんにちは"), line("少女「え？」"))


def adapter():
    return YurisAdapter(load_settings())


def game(tmp_path, files=None, **archive):
    g = tmp_path / "game"
    (g / "pac").mkdir(parents=True, exist_ok=True)
    (g / "game.exe").write_bytes(b"MZ")
    build_ypf(g / "pac" / "data.ypf", {"ysbin/ysc.ybn": YSC, **(files or {SCENARIO: STORY_BLOB})}, **archive)
    return g


def imported(tmp_path, files=None, **archive):
    """A game extracted, imported and promoted, so `workdir/source` is what the export reads."""
    g = game(tmp_path, files, **archive)
    folder = extract_game(g, tmp_path / "extracted")
    adapter().import_scripts(g, folder, tmp_path / "w", {}, frozenset(), None)
    promote_source(tmp_path / "w")
    return g, tmp_path / "w"


def exported(workdir, messages, names=None):
    """Exports into the project's own build folder, as `patching.build` does."""
    return adapter().export_scripts(workdir, {}, messages, workdir / "build/scripts", names=names)


def msg(workdir, ordinal, body, rel=SCENARIO, speaker=None):
    """The message the import's entry at `ordinal` would export."""
    entry = json.loads((workdir / "source" / f"{rel}.json").read_text("utf-8-sig"))[ordinal]
    return ExportMessage(ordinal, _hash(entry.get("name"), entry["message"]), speaker, body)


def values_of(source):
    blob = source.read_bytes() if isinstance(source, Path) else source
    return [a.value for a in script.read(blob, NAMES).attrs]


def messages_of(path):
    return [e.message for e in script.entries(script.read(path.read_bytes(), NAMES))]


def test_export_writes_the_translation_at_its_ordinal(tmp_path):
    _, w = imported(tmp_path)
    (written,) = exported(w, {SCENARIO: [msg(w, 1, "Huh? Who", speaker="Yui")]})
    assert written.name == "yst00001.ybn"
    assert values_of(written)[2] == text("少女「Huh? Who」")  # the speaker comes from the source, not the message
    assert messages_of(written) == ["こんにちは", "Huh? Who"]


def test_a_script_keeps_every_line_nobody_translated(tmp_path):
    """What VNTextPatch damaged: 『』 became 「」, a nested quote lost the outer 「」, a variable speaker moved to the
    end of the line and a path lost its backslashes."""
    source = ybn(
        line("こんにちは"), line("【脩平】『やだ』"), line("【脩平】「「え」と言った」"),
        line("【", var(), "】「うん」"), [("LET", [var(), const("C:\\絵\\一.png")])],
    )
    _, w = imported(tmp_path, {SCENARIO: source})
    (written,) = exported(w, {SCENARIO: [msg(w, 0, "Hello")]})
    before, after = values_of(source), values_of(written)
    assert after[0] == text("Hello")
    assert len(after) == len(before)
    assert [a for i, a in enumerate(after) if i] == [b for i, b in enumerate(before) if i]


@pytest.mark.parametrize("body,value", [
    ("One[r]Two", text("One\r\nTwo")),
    ("a [[ b", text("a [ b")),
    ("see [[r] here", text("see [r] here")),  # an escaped bracket is not a break
])
def test_the_body_becomes_game_text(tmp_path, body, value):
    _, w = imported(tmp_path)
    (written,) = exported(w, {SCENARIO: [msg(w, 0, body)]})
    assert values_of(written)[0] == value


@pytest.mark.parametrize("ordinal", [-1, 9])
def test_an_ordinal_outside_the_entries_raises(tmp_path, ordinal):
    _, w = imported(tmp_path)
    with pytest.raises(StaleExport):
        exported(w, {SCENARIO: [ExportMessage(ordinal, _hash(None, "こんにちは"), None, "past the end")]})


def test_a_stale_source_hash_raises(tmp_path):
    _, w = imported(tmp_path)
    with pytest.raises(StaleExport):
        exported(w, {SCENARIO: [ExportMessage(0, "0" * 40, None, "changed since the import")]})


def test_a_stale_json_is_refused(tmp_path):
    _, w = imported(tmp_path)
    message = msg(w, 0, "Hello")
    sidecar = w / "source" / f"{SCENARIO}.json"
    entries = json.loads(sidecar.read_text("utf-8"))
    entries[1]["message"] = "違う"
    sidecar.write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(StaleExport):
        exported(w, {SCENARIO: [message]})


@pytest.mark.parametrize("gone", [SCENARIO, f"{SCENARIO}.json"])
def test_a_script_or_json_that_has_gone_is_stale(tmp_path, gone):
    _, w = imported(tmp_path)
    message = msg(w, 0, "Hello")
    (w / "source" / gone).unlink()
    with pytest.raises(StaleExport):
        exported(w, {SCENARIO: [message]})


def test_a_json_from_before_builds(tmp_path):
    """VNTextPatch wrote its JSON indented and with a BOM: the entries are what is compared, not the bytes."""
    _, w = imported(tmp_path)
    sidecar = w / "source" / f"{SCENARIO}.json"
    entries = json.loads(sidecar.read_text("utf-8"))
    sidecar.write_text(json.dumps(entries, indent=2), encoding="utf-8-sig")
    (written,) = exported(w, {SCENARIO: [msg(w, 0, "Hello")]})
    assert messages_of(written)[0] == "Hello"


def test_the_name_list_is_written_though_none_of_its_lines_is_translated(tmp_path):
    _, w = imported(tmp_path, {SCENARIO: ybn(line("こんにちは")), NAME_LIST: name_list("【脩平】", "【少女】")})
    written = exported(w, {SCENARIO: [msg(w, 0, "Hello")]}, names={"脩平": "Shuhei"})
    assert [p.name for p in written] == ["yst00001.ybn", "yst00002.ybn"]
    assert values_of(written[1])[1:3] == [const("【脩平】")[1], const("【Shuhei】")[1]]


def test_names_alone_are_no_patch(tmp_path):
    _, w = imported(tmp_path, {SCENARIO: STORY_BLOB, NAME_LIST: name_list("【脩平】")})
    with pytest.raises(RuntimeError, match="^nothing to export$"):
        exported(w, {}, names={"脩平": "Shuhei"})
    assert not list((w / "build/scripts").iterdir())


def test_a_translated_name_list_line_alone_is_no_patch(tmp_path):
    """The name list's own lines are not used, so nothing of the translation would be in the patch."""
    _, w = imported(tmp_path, {SCENARIO: STORY_BLOB, NAME_LIST: name_list("【脩平】")})
    with pytest.raises(RuntimeError, match="^nothing to export$"):
        exported(w, {NAME_LIST: [msg(w, 0, "Shuhei", rel=NAME_LIST)]})


def test_a_script_with_nothing_to_change_stays_out_of_the_patch(tmp_path):
    files = {SCENARIO: ybn(line("こんにちは")), "ysbin/yst00003.ybn": ybn(line("　"))}
    _, w = imported(tmp_path, files)
    written = exported(w, {
        SCENARIO: [msg(w, 0, "Hello")],
        "ysbin/yst00003.ybn": [msg(w, 0, "Blank", rel="ysbin/yst00003.ybn")],
    })
    assert [p.name for p in written] == ["yst00001.ybn"]


def test_a_name_shift_jis_cannot_store_refuses_the_build(tmp_path):
    _, w = imported(tmp_path, {SCENARIO: STORY_BLOB, NAME_LIST: name_list("【脩平】")})
    with pytest.raises(RuntimeError) as error:
        exported(w, {SCENARIO: [msg(w, 0, "Hello")]}, names={"脩平": "Søren"})
    assert str(error.value) == 'the English name "Søren" for 【脩平】 has a letter Shift-JIS cannot store'
    assert not list((w / "build/scripts").iterdir())


def test_a_character_the_game_does_not_list_refuses_nothing(tmp_path):
    _, w = imported(tmp_path, {SCENARIO: STORY_BLOB, NAME_LIST: name_list("【脩平】")})
    written = exported(w, {SCENARIO: [msg(w, 0, "Hello")]}, names={"別人": "Søren", "脩平": "Shuhei"})
    assert len(written) == 2


def test_a_name_loses_its_accent(tmp_path):
    _, w = imported(tmp_path, {SCENARIO: STORY_BLOB, NAME_LIST: name_list("【ゆうか】")})
    written = exported(w, {SCENARIO: [msg(w, 0, "Hello")]}, names={"ゆうか": "Yūka"})
    assert values_of(written[1])[2] == const("【Yuka】")[1]


def test_a_refused_build_leaves_no_script(tmp_path):
    """The second script fails while it is written, after the first one was built."""
    files = {SCENARIO: ybn(line("こんにちは")), "ysbin/yst00003.ybn": ybn(line("二"))}
    _, w = imported(tmp_path, files)
    messages = {
        SCENARIO: [msg(w, 0, "Hello")],
        "ysbin/yst00003.ybn": [msg(w, 0, "Søren", rel="ysbin/yst00003.ybn")],
    }
    with pytest.raises(RuntimeError, match=r"^ysbin/yst00003\.ybn: the letter"):
        exported(w, messages)
    assert not list((w / "build/scripts").iterdir())


def test_a_broken_script_is_named(tmp_path):
    _, w = imported(tmp_path)
    (w / "source" / SCENARIO).write_bytes(b"NOTAYSTB" + bytes(64))
    with pytest.raises(RuntimeError, match=r"^ysbin/yst00001\.ybn: not a YSTB script$"):
        exported(w, {})


def test_the_build_log_names_what_was_left(tmp_path, caplog):
    """One line for each script and reason, at a level the server prints."""
    files = {
        SCENARIO: ybn(
            line("こんにちは"), line("　"), line("【脩平】「あ", var(), "い」"), line("　"),
            line("【脩平】「う", var(), "え」"),
        ),
        "ysbin/yst00003.ybn": ybn(line("　")),
        NAME_LIST: name_list("【脩平】"),
    }
    _, w = imported(tmp_path, files)
    other = "ysbin/yst00003.ybn"
    messages = {
        SCENARIO: [msg(w, i, body) for i, body in enumerate(["Hello", "Blank", "Ah", "Blank", "Uh"])],
        other: [msg(w, 0, "Blank", rel=other)],
        NAME_LIST: [msg(w, 0, "Shuhei", rel=NAME_LIST)],  # its English comes from Characters: not mentioned
    }
    with caplog.at_level(logging.WARNING, logger=adapter_module.__name__):
        exported(w, messages, names={"脩平": "Shuhei"})
    assert caplog.messages == [
        f"{SCENARIO}: 2 translations left out, the game needs these lines as they are (entries 1, 3)",
        f"{SCENARIO}: 2 lines written without the name variable in them (entries 2, 4)",
        f"{other}: 1 translation left out, the game needs this line as it is (entry 0)",
    ]


@pytest.mark.parametrize("names,expected", [
    ({}, "2 names in the game's name list stay Japanese: 【脩平】, 【少女】"),
    ({"脩平": "Shuhei"}, "1 name in the game's name list stays Japanese: 【少女】"),
])
def test_names_left_in_japanese_are_logged_once(tmp_path, caplog, names, expected):
    """Also when no name has English, so the script with the list is not written at all."""
    _, w = imported(tmp_path, {
        SCENARIO: STORY_BLOB, NAME_LIST: name_list("【脩平】", "【少女】", "【？？？】"),
        "ysbin/yst00003.ybn": name_list("【少女】"),
    })
    with caplog.at_level(logging.WARNING, logger=adapter_module.__name__):
        exported(w, {SCENARIO: [msg(w, 0, "Hello")]}, names=names)
    assert caplog.messages == [expected]


def test_a_line_the_writer_refuses_names_its_script(tmp_path):
    _, w = imported(tmp_path)
    with pytest.raises(RuntimeError, match=r"^ysbin/yst00001\.ybn: the letter .* cannot be stored in the game$"):
        exported(w, {SCENARIO: [msg(w, 0, "Søren")]})


@pytest.mark.parametrize("ysc,reason", [(None, "re-import"), (b"junk", "not a command list")])
def test_a_command_list_that_cannot_be_used_fails_as_a_build_error(tmp_path, ysc, reason):
    _, w = imported(tmp_path)
    path = w / "source/ysbin/ysc.ybn"
    path.write_bytes(ysc) if ysc else path.unlink()
    with pytest.raises(RuntimeError, match=reason):
        exported(w, {})


def test_the_export_runs_no_program(tmp_path, monkeypatch):
    _, w = imported(tmp_path, {SCENARIO: STORY_BLOB, NAME_LIST: name_list("【脩平】")})

    def never(*args, **kwargs):
        raise AssertionError("a program was run")

    monkeypatch.setattr(scn, "run_tool", never)
    monkeypatch.setattr(subprocess, "Popen", never)
    assert exported(w, {SCENARIO: [msg(w, 0, "Hello")]}, names={"脩平": "Shuhei"})


def one(ordinal, body, speaker=None):
    return ExportMessage(ordinal, "h", speaker, body)


def test_a_character_cp932_cannot_hold_fails_naming_the_line(tmp_path):
    """The build must refuse such a character before any adapter's export runs. The error has to name the line, or
    the owner cannot find the text to fix. The check is shared (`patching.validate_encoding`); this pins it over a Yu-ris message."""
    with pytest.raises(UnencodableText, match=r"Shift-JIS cannot store.*ysbin/yst00001\.ybn:1"):
        validate_encoding({SCENARIO: [one(0, "Fine"), one(1, "An \u2014 em dash")]})


def test_a_character_cp932_cannot_hold_in_a_speaker_fails_naming_the_line():
    with pytest.raises(UnencodableText, match=r"ysbin/yst00001\.ybn:1"):
        validate_encoding({SCENARIO: [one(1, "Fine", speaker="C\u00e9line")]})


def test_the_import_records_the_archives_the_build_reads(tmp_path):
    g, w = imported(tmp_path)
    assert json.loads((w / "source" / MANIFEST).read_text("utf-8")) == {"archives": [str(g / "pac" / "data.ypf")]}


def test_build_writes_a_patch_ypf_holding_the_translated_script(tmp_path):
    g, w = imported(tmp_path, trailer=TRAILER)
    (written,) = exported(w, {SCENARIO: [msg(w, 0, "Hello")]})
    patch = adapter().build_patch(written.parent, tmp_path / "build", w)
    assert patch == tmp_path / "build/patch.ypf"
    archive = read_ypf(patch)
    assert (archive.version, archive.key) == (0x1EE, 0xFF)  # the original archive's own
    (entry,) = archive.entries
    original = next(e for e in read_ypf(g / "pac" / "data.ypf").entries if e.name == SCENARIO)
    assert entry.name == SCENARIO
    assert entry.payload == written.read_bytes() != STORY_BLOB
    assert (entry.file_type, entry.name_hash, entry.checksum) == (
        original.file_type, original.name_hash, original.checksum)
    assert entry.packed is True
    assert entry.trailer == b""  # re-compressed, and a trailer describing the old stream would be wrong


def test_build_takes_the_workdir_from_its_argument_not_the_scripts_folder(tmp_path):
    """The ABC promises nothing about where the scripts sit, so the workdir comes in as an argument rather than
    being walked to from `scripts_dir`. Scripts are placed somewhere the old `parent.parent` guess would miss."""
    g, w = imported(tmp_path, trailer=TRAILER)
    (written,) = exported(w, {SCENARIO: [msg(w, 0, "Hello")]})
    elsewhere = tmp_path / "not/a/project/build/scripts"
    elsewhere.mkdir(parents=True)
    for script in written.parent.iterdir():
        (elsewhere / script.name).write_bytes(script.read_bytes())
    patch = adapter().build_patch(elsewhere, tmp_path / "build", w)
    assert read_ypf(patch).entries[0].payload == (elsewhere / "yst00001.ybn").read_bytes()


def test_build_carries_the_original_trailer_for_a_script_that_did_not_change(tmp_path):
    _, w = imported(tmp_path, trailer=TRAILER)
    (written,) = exported(w, {SCENARIO: [msg(w, 0, "こんにちは")]})  # translated to itself
    (entry,) = read_ypf(adapter().build_patch(written.parent, tmp_path / "build", w)).entries
    assert entry.trailer == TRAILER
    assert entry.payload == STORY_BLOB


def test_build_says_so_when_the_archive_has_gone(tmp_path):
    g, w = imported(tmp_path)
    (written,) = exported(w, {SCENARIO: [msg(w, 0, "Hello")]})
    (g / "pac" / "data.ypf").unlink()
    with pytest.raises(RuntimeError, match="re-import"):
        adapter().build_patch(written.parent, tmp_path / "build", w)


def test_build_without_the_manifest_says_where_it_comes_from(tmp_path):
    scripts = tmp_path / "build/scripts"
    scripts.mkdir(parents=True)
    (scripts / "yst00001.ybn").write_bytes(STORY_BLOB)
    with pytest.raises(RuntimeError, match="run Extract with bundled tools again"):
        adapter().build_patch(scripts, tmp_path / "build", tmp_path)


def test_an_export_from_a_folder_without_archives_json_cannot_be_built(tmp_path):
    """No record of the archives was extracted from, so the patch has no version, key or entry metadata to write."""
    g = game(tmp_path)
    folder = extract_game(g, tmp_path / "extracted")
    (folder / MANIFEST).unlink()
    adapter().import_scripts(g, folder, tmp_path / "w", {}, frozenset(), None)
    promote_source(tmp_path / "w")
    (written,) = exported(tmp_path / "w", {SCENARIO: [msg(tmp_path / "w", 0, "Hi")]})
    with pytest.raises(RuntimeError, match="run Extract with bundled tools again"):
        adapter().build_patch(written.parent, tmp_path / "build", tmp_path / "w")


def test_export_with_no_messages_is_nothing_to_export(tmp_path):
    _, w = imported(tmp_path)
    with pytest.raises(RuntimeError, match="nothing to export"):
        exported(w, {})


def test_the_build_log_names_the_lines_that_keep_japanese_in_front(tmp_path, caplog):
    files = {SCENARIO: ybn(line("通行人「やあ」"), line("こんにちは"), line("通行人「ね」")),
             NAME_LIST: name_list("【脩平】")}
    _, w = imported(tmp_path, files)
    with caplog.at_level(logging.WARNING, logger=adapter_module.__name__):
        exported(w, {SCENARIO: [msg(w, i, "Hi") for i in range(3)]}, names={"脩平": "Shuhei"})
    assert caplog.messages == [f"{SCENARIO}: 2 lines keep the Japanese in front of their sentence (entries 0, 2)"]


def test_a_variable_shown_name_takes_no_script_into_the_patch(tmp_path):
    """Its English cannot be written, so a letter Shift-JIS cannot store refuses nothing either."""
    calls = ybn([("GOSUB", [const("ES.CHAR.NAME"), const("【脩平】"), var()])])
    _, w = imported(tmp_path, {SCENARIO: STORY_BLOB, NAME_LIST: calls})
    written = exported(w, {SCENARIO: [msg(w, 0, "Hello")]}, names={"脩平": "Søren"})
    assert [p.name for p in written] == ["yst00001.ybn"]


@pytest.mark.parametrize("names,expected", [
    ({"脩平": "Shuhei"}, ["The game has no list of names that we know, so the speakers' names stay Japanese"]),
    ({}, []),
])
def test_a_game_with_no_name_list_is_said_once(tmp_path, caplog, names, expected):
    files = {SCENARIO: ybn(line("こんにちは")), "ysbin/yst00003.ybn": ybn(line("二"))}
    _, w = imported(tmp_path, files)
    with caplog.at_level(logging.WARNING, logger=adapter_module.__name__):
        exported(w, {SCENARIO: [msg(w, 0, "Hello")]}, names=names)
    assert caplog.messages == expected


OUT_OF_ORDER = "ysbin/yst00003.ybn"


def unjoinable(blob):
    """`blob` with a byte in its values that no attribute holds, so they cannot be joined again."""
    end = 32 + sum(struct.unpack_from("<3I", blob, 12))  # header, commands, descriptors, values
    size = struct.pack("<I", struct.unpack_from("<I", blob, 0x14)[0] + 1)
    return blob[:0x14] + size + blob[0x18:end] + b"\0" + blob[end:]


def test_a_script_that_cannot_be_written_back_says_what_to_do(tmp_path):
    files = {SCENARIO: STORY_BLOB, OUT_OF_ORDER: unjoinable(ybn(line("一")))}
    _, w = imported(tmp_path, files)
    ours = {SCENARIO: [msg(w, 0, "Hello")]}
    with pytest.raises(RuntimeError) as error:
        exported(w, {**ours, OUT_OF_ORDER: [msg(w, 0, "One", rel=OUT_OF_ORDER)]})
    assert str(error.value) == (
        f"{OUT_OF_ORDER}: it cannot be written back unchanged, so its lines have to stay Japanese; "
        "discard its translations to build the rest")
    assert [p.name for p in exported(w, ours)] == ["yst00001.ybn"]


@pytest.mark.parametrize("translated_list_line", [False, True])
def test_a_name_list_that_cannot_be_written_back_stays_out(tmp_path, caplog, translated_list_line):
    files = {SCENARIO: STORY_BLOB, NAME_LIST: unjoinable(name_list("【脩平】"))}
    _, w = imported(tmp_path, files)
    messages = {SCENARIO: [msg(w, 0, "Hello")]}
    if translated_list_line:  # a name-list line is not used, so there is nothing to discard
        messages[NAME_LIST] = [msg(w, 0, "Shuhei", rel=NAME_LIST)]
    with caplog.at_level(logging.WARNING, logger=adapter_module.__name__):
        written = exported(w, messages, names={"脩平": "Shuhei"})
    assert [p.name for p in written] == ["yst00001.ybn"]
    assert caplog.messages == [f"{NAME_LIST}: it cannot be written back unchanged, so its names stay Japanese"]
