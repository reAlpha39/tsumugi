"""The Yu-ris export and build: one `insertlocal` per script, then one `.ypf` holding the exported ones.

The tool exits 0 whether or not it wrote anything (a missing `ysc.ybn`, a short JSON, a script it cannot read), so
every check here is on what landed on disk, never on the exit code. The scripts are real-shaped `YSTB` files, so the
export's own read-back of the attribute values is exercised rather than stubbed.
"""

import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.base import ExportMessage, StaleExport, promote_source
from app.engines.bgi.encoding import UnencodableText
from app.engines.kirikiri import scn
from app.engines.yuris import adapter as adapter_module
from app.engines.yuris import ystb
from app.engines.yuris.adapter import MANIFEST, YurisAdapter, _hash
from app.engines.yuris.extract import extract_scripts
from app.engines.yuris.ypf import read_ypf
from app.patching import validate_encoding
from tests.fakes import COMMAND_LIST, _ystb_entries, fake_ystb, fake_vntextpatch
from tests.helpers.ybn import build_ysc
from tests.helpers.ypf import build_ypf, write_extracted

YSC = build_ysc()  # the command list every scenario needs beside it, both ways
ENTRIES = [{"message": "こんにちは"}, {"name": "少女", "message": "「え？」"}]
TRAILER = b"\x00\x04\x00\x00\x01\x00\x00\x00" + b"\xaa" * 16
SCENARIO = "ysbin/yst00001.ybn"

pytestmark = pytest.mark.usefixtures("vntextpatch")  # the fake VNTextPatch


def adapter():
    return YurisAdapter(load_settings())


def game(tmp_path, files=None, **archive):
    g = tmp_path / "game"
    (g / "pac").mkdir(parents=True, exist_ok=True)
    (g / "game.exe").write_bytes(b"MZ")
    build_ypf(g / "pac" / "data.ypf", files or {"ysbin/ysc.ybn": YSC, SCENARIO: fake_ystb(ENTRIES)}, **archive)
    return g


def extracted(g, folder):
    """The job's folder for a `fake_ystb` game, its JSON written by hand: our reader finds no entry in those."""
    got = extract_scripts(g, frozenset(), lambda _: None)
    entries = {rel: _ystb_entries(data) for rel, data in got.scripts.items()}
    return write_extracted(folder, replace(got, entries=entries))


def imported(tmp_path, files=None, **archive):
    """A game imported and promoted, so `workdir/source` is what the export reads."""
    g = game(tmp_path, files, **archive)
    folder = extracted(g, tmp_path / "extracted")
    adapter().import_scripts(g, folder, tmp_path / "w", {}, frozenset(), None)
    promote_source(tmp_path / "w")
    return g, tmp_path / "w"


def exported(workdir, messages):
    """Exports into the project's own build folder, as `patching.build` does."""
    return adapter().export_scripts(workdir, {}, messages, workdir / "build/scripts")


def msg(ordinal, body, speaker=None):
    entry = ENTRIES[ordinal]
    return ExportMessage(ordinal, _hash(entry.get("name"), entry["message"]), speaker, body)


def entries_of(path):
    """The entries the fake VNTextPatch wrote into a real-shaped script."""
    return _ystb_entries(path.read_bytes())


def test_export_writes_the_translation_at_its_ordinal(tmp_path):
    _, w = imported(tmp_path)
    (written,) = exported(w, {SCENARIO: [msg(1, "Huh? Who", speaker="Yui")]})
    assert written.name == "yst00001.ybn"
    assert [e["message"] for e in entries_of(written)] == ["こんにちは", "Huh? Who"]


def test_a_message_without_a_speaker_keeps_the_entrys_own_name(tmp_path):
    """The sidecar's own `name` is not disturbed by an entry that carries no speaker."""
    _, w = imported(tmp_path)
    (written,) = exported(w, {SCENARIO: [msg(1, "Huh?")]})
    assert ystb.contains(written.read_bytes(), "Huh?")
    assert entries_of(written)[0]["message"] == "こんにちは"


def test_an_untouched_entry_comes_back_byte_identical(tmp_path):
    """The regression this part exists for. VNTextPatch rewrites every message it writes, so at its bundled 50-column
    setting a single translated line comes back with eleven lines re-wrapped that nobody reviewed. The export turns
    that off, and this asserts the long untouched message is in the script exactly as the sidecar had it."""
    long_message = "あ" * 80  # far past the tool's 50, so the bundled setting would break it
    entries = [{"message": "こんにちは"}, {"name": "少女", "message": long_message}]
    files = {"ysbin/ysc.ybn": YSC, SCENARIO: fake_ystb(entries)}
    _, w = imported(tmp_path, files)
    (written,) = exported(w, {SCENARIO: [ExportMessage(0, _hash(None, "こんにちは"), None, "Hello")]})
    written_entries = entries_of(written)
    assert written_entries[0]["message"] == "Hello"
    assert written_entries[1]["message"] == long_message  # not broken at 50 by the tool
    assert ystb.BREAK not in ystb.values(written.read_bytes())


def test_the_tools_own_wrapping_would_change_an_untouched_entry(tmp_path, monkeypatch):
    """Pins why the export stages a no-wrap tool: at the bundled 50-column setting the same export re-wraps the long
    untouched message, so the byte-identical test above would fail. This is the behaviour the fix turns off."""
    long_message = "あ" * 80
    entries = [{"message": "こんにちは"}, {"name": "少女", "message": long_message}]
    _, w = imported(tmp_path, {"ysbin/ysc.ybn": YSC, SCENARIO: fake_ystb(entries)})
    monkeypatch.setattr(adapter_module, "_nowrap_settings", lambda s: (s, tmp_path / "scratch"))
    (written,) = exported(w, {SCENARIO: [ExportMessage(0, _hash(None, "こんにちは"), None, "Hello")]})
    assert entries_of(written)[1]["message"] != long_message  # re-wrapped at 50, as the bundled config does
    assert ystb.BREAK in ystb.values(written.read_bytes())


def test_a_wrapped_body_breaks_where_the_wrapper_put_it(tmp_path):
    """The shared export step wraps a sidecar body with `[r]`, which Kirikiri's `from_kag` turns into a break; Yu-ris
    takes a CR LF, which is the break `insertlocal` writes into the scene."""
    _, w = imported(tmp_path)
    (written,) = exported(w, {SCENARIO: [msg(0, "One[r]Two")]})
    assert entries_of(written)[0]["message"] == "One\r\nTwo"


def test_a_stale_source_hash_raises(tmp_path):
    _, w = imported(tmp_path)
    with pytest.raises(StaleExport):
        exported(w, {SCENARIO: [ExportMessage(0, "0" * 40, None, "changed since the import")]})


def test_an_ordinal_past_the_end_of_the_sidecar_raises(tmp_path):
    _, w = imported(tmp_path)
    with pytest.raises(StaleExport):
        exported(w, {SCENARIO: [ExportMessage(9, _hash(None, "こんにちは"), None, "past the end")]})


def test_a_translation_the_script_does_not_hold_raises(tmp_path, monkeypatch):
    """The check that replaces trusting `Total lines:`. A script is read back and its own attribute values must carry
    the translated text; one that does not is a real failure, named, rather than a patch that quietly lacks it."""
    _, w = imported(tmp_path)

    def lies(settings, name, args, cwd=None):
        target = Path(args[3]) / "yst00001.ybn"
        target.write_bytes(fake_ystb(ENTRIES))  # a plausible script, holding none of our translation
        return subprocess.CompletedProcess([name, *args], 0, "yst00001.ybn\n", "")

    monkeypatch.setattr(scn, "run_tool", lies)
    with pytest.raises(RuntimeError, match=r"wrote no translation into ysbin/yst00001\.ybn: line 0"):
        exported(w, {SCENARIO: [msg(0, "One")]})


def test_the_write_check_decodes_each_script_once(tmp_path, monkeypatch):
    """Decoding the values XORs the whole section, about 12 ms a call on the real game: checking 11,190 messages
    must not pay that per message."""
    _, w = imported(tmp_path)
    (written,) = exported(w, {SCENARIO: [msg(0, "One"), msg(1, "Two")]})
    decoded, real = [], ystb.values

    def counting(blob):
        decoded.append(blob)
        return real(blob)

    monkeypatch.setattr(ystb, "values", counting)
    adapter_module._check_written(written, SCENARIO, [msg(0, "One"), msg(1, "Two")])
    assert len(decoded) == 1


def test_a_script_that_is_not_a_ystb_fails_as_a_build_error(tmp_path, monkeypatch):
    """`YstbFormatError` is neither `RuntimeError` nor `ValueError`, so the route would answer 500 instead of the 424
    every other build failure gets."""
    _, w = imported(tmp_path)

    def garbage(settings, name, args, cwd=None):
        (Path(args[3]) / "yst00001.ybn").write_bytes(b"NOTAYSTB" + b"\x00" * 64)
        return subprocess.CompletedProcess([name, *args], 0, "yst00001.ybn\n", "")

    monkeypatch.setattr(scn, "run_tool", garbage)
    with pytest.raises(RuntimeError, match="not a YSTB"):
        exported(w, {SCENARIO: [msg(0, "One")]})


def test_a_failed_tool_copy_leaves_no_temp_directory(tmp_path, monkeypatch):
    """A missing `tool_dir` or a full disk fails the copy, and an empty temp folder must not be left behind."""
    stage = tmp_path / "stage"
    monkeypatch.setattr(adapter_module.tempfile, "mkdtemp", lambda: stage.mkdir() or str(stage))

    def full_disk(*args, **kwargs):
        raise OSError("no space left on device")

    monkeypatch.setattr(adapter_module.shutil, "copytree", full_disk)
    with pytest.raises(OSError, match="no space"):
        adapter_module._nowrap_settings(load_settings())
    assert not stage.exists()


def test_a_character_cp932_cannot_hold_fails_naming_the_line(tmp_path):
    """VNTextPatch writes the invalid byte pair `0x81 0x01` for such a character and exits 0, so the build must
    refuse it before any adapter's export runs. The error has to name the line, or the owner cannot find the text to
    fix. The check is shared (`patching.validate_encoding`); this pins it over a Yu-ris message."""
    with pytest.raises(UnencodableText, match=r"Shift-JIS cannot store.*ysbin/yst00001\.ybn:1"):
        validate_encoding({SCENARIO: [msg(0, "Fine"), msg(1, "An \u2014 em dash")]})


def test_a_character_cp932_cannot_hold_in_a_speaker_fails_naming_the_line():
    with pytest.raises(UnencodableText, match=r"ysbin/yst00001\.ybn:1"):
        validate_encoding({SCENARIO: [msg(1, "Fine", speaker="C\u00e9line")]})


def test_a_build_with_an_encodable_translation_still_succeeds(tmp_path):
    _, w = imported(tmp_path)
    (written,) = exported(w, {SCENARIO: [msg(1, "Huh? Who", speaker="Yui")]})  # ASCII and kana both encode
    assert entries_of(written)[1]["message"] == "Huh? Who"


def test_insertlocal_runs_once_per_script_with_the_command_list_beside_it(tmp_path, monkeypatch):
    """A batch reports one result for every script in the folder, so a script it could not write could not be named."""
    imported(tmp_path, {
        "ysbin/ysc.ybn": YSC,
        SCENARIO: fake_ystb(ENTRIES),
        "ysbin/yst00002.ybn": fake_ystb([{"message": "二"}]),
    })
    calls, real = [], scn.run_tool

    def spy(settings, name, args, cwd=None):
        command, script_dir, json_dir, *_ = args
        calls.append((command, sorted(p.name for p in Path(script_dir).iterdir()),
                      [p.name for p in Path(json_dir).iterdir()]))
        return real(settings, name, args, cwd)

    monkeypatch.setattr(scn, "run_tool", spy)
    written = exported(tmp_path / "w", {
        SCENARIO: [msg(0, "One")],
        "ysbin/yst00002.ybn": [ExportMessage(0, _hash(None, "二"), None, "Two")],
    })
    assert [p.name for p in written] == ["yst00001.ybn", "yst00002.ybn"]
    assert calls == [
        ("insertlocal", ["ysc.ybn", "yst00001.ybn"], ["yst00001.json"]),
        ("insertlocal", ["ysc.ybn", "yst00002.ybn"], ["yst00002.json"]),
    ]


def test_a_failed_insertlocal_raises_instead_of_shipping_an_empty_script(tmp_path, monkeypatch):
    """The real tool prints its reason and writes a 0-byte script, exiting 0, so the file is the only signal."""
    _, w = imported(tmp_path)

    def short(settings, name, args, cwd=None):
        (Path(args[3]) / "yst00001.ybn").write_bytes(b"")
        return subprocess.CompletedProcess([name, *args], 0, "yst00001.ybn\nNot enough lines in translated script\n", "")

    monkeypatch.setattr(scn, "run_tool", short)
    with pytest.raises(RuntimeError, match="Not enough lines in translated script"):
        exported(w, {SCENARIO: [msg(0, "One")]})


def test_an_insertlocal_that_writes_nothing_raises(tmp_path, monkeypatch):
    _, w = imported(tmp_path)
    monkeypatch.setattr(scn, "run_tool",
                        lambda *a, **kw: subprocess.CompletedProcess(a, 0, "Could not find ysc.ybn\n", ""))
    with pytest.raises(RuntimeError, match="wrote no yst00001.ybn"):
        exported(w, {SCENARIO: [msg(0, "One")]})


def test_the_import_records_the_archives_the_build_reads(tmp_path):
    g, w = imported(tmp_path)
    assert json.loads((w / "source" / MANIFEST).read_text("utf-8")) == {"archives": [str(g / "pac" / "data.ypf")]}


def test_build_writes_a_patch_ypf_holding_the_translated_script(tmp_path):
    g, w = imported(tmp_path, trailer=TRAILER)
    (written,) = exported(w, {SCENARIO: [msg(0, "Hello")]})
    patch = adapter().build_patch(written.parent, tmp_path / "build", w)
    assert patch == tmp_path / "build/patch.ypf"
    archive = read_ypf(patch)
    assert (archive.version, archive.key) == (0x1EE, 0xFF)  # the original archive's own
    (entry,) = archive.entries
    original = next(e for e in read_ypf(g / "pac" / "data.ypf").entries if e.name == SCENARIO)
    assert entry.name == SCENARIO
    assert entry.payload == written.read_bytes() != fake_ystb(ENTRIES)
    assert (entry.file_type, entry.name_hash, entry.checksum) == (
        original.file_type, original.name_hash, original.checksum)
    assert entry.packed is True
    assert entry.trailer == b""  # re-compressed, and a trailer describing the old stream would be wrong


def test_build_takes_the_workdir_from_its_argument_not_the_scripts_folder(tmp_path):
    """The ABC promises nothing about where the scripts sit, so the workdir comes in as an argument rather than
    being walked to from `scripts_dir`. Scripts are placed somewhere the old `parent.parent` guess would miss."""
    g, w = imported(tmp_path, trailer=TRAILER)
    (written,) = exported(w, {SCENARIO: [msg(0, "Hello")]})
    elsewhere = tmp_path / "not/a/project/build/scripts"
    elsewhere.mkdir(parents=True)
    for script in written.parent.iterdir():
        (elsewhere / script.name).write_bytes(script.read_bytes())
    patch = adapter().build_patch(elsewhere, tmp_path / "build", w)
    assert read_ypf(patch).entries[0].payload == (elsewhere / "yst00001.ybn").read_bytes()


def test_build_carries_the_original_trailer_for_a_script_that_did_not_change(tmp_path):
    _, w = imported(tmp_path, trailer=TRAILER)
    (written,) = exported(w, {SCENARIO: [msg(0, ENTRIES[0]["message"])]})  # translated to itself
    (entry,) = read_ypf(adapter().build_patch(written.parent, tmp_path / "build", w)).entries
    assert entry.trailer == TRAILER
    assert entry.payload == fake_ystb(ENTRIES)


def test_build_says_so_when_the_archive_has_gone(tmp_path):
    g, w = imported(tmp_path)
    (written,) = exported(w, {SCENARIO: [msg(0, "Hello")]})
    (g / "pac" / "data.ypf").unlink()
    with pytest.raises(RuntimeError, match="re-import"):
        adapter().build_patch(written.parent, tmp_path / "build", w)


def test_build_without_the_manifest_says_where_it_comes_from(tmp_path):
    scripts = tmp_path / "build/scripts"
    scripts.mkdir(parents=True)
    (scripts / "yst00001.ybn").write_bytes(fake_ystb(ENTRIES))
    with pytest.raises(RuntimeError, match="run Extract with bundled tools again"):
        adapter().build_patch(scripts, tmp_path / "build", tmp_path)


def test_an_export_from_a_folder_without_archives_json_cannot_be_built(tmp_path):
    """No record of the archives was extracted from, so the patch has no version, key or entry metadata to write."""
    g = game(tmp_path)
    folder = extracted(g, tmp_path / "extracted")
    (folder / MANIFEST).unlink()
    adapter().import_scripts(g, folder, tmp_path / "w", {}, frozenset(), None)
    promote_source(tmp_path / "w")
    (written,) = exported(tmp_path / "w", {SCENARIO: [msg(0, "Hi")]})
    with pytest.raises(RuntimeError, match="run Extract with bundled tools again"):
        adapter().build_patch(written.parent, tmp_path / "build", tmp_path / "w")


def test_export_with_no_messages_is_nothing_to_export(tmp_path):
    _, w = imported(tmp_path)
    with pytest.raises(RuntimeError, match="nothing to export"):
        exported(w, {})


def test_the_fake_writes_an_empty_script_when_the_json_is_short(tmp_path):
    """Pins the fake's faithfulness to the real tool: exit 0, an error line, and a 0-byte output file."""
    script_dir, json_dir, out = tmp_path / "script", tmp_path / "json", tmp_path / "out"
    for folder in (script_dir, json_dir, out):
        folder.mkdir()
    (script_dir / "yst00001.ybn").write_bytes(fake_ystb(ENTRIES))
    (script_dir / COMMAND_LIST).write_bytes(YSC)
    (json_dir / "yst00001.json").write_text(json.dumps([ENTRIES[0]], ensure_ascii=False), encoding="utf-8")
    result = fake_vntextpatch(
        load_settings(), scn.VNTEXTPATCH, ["insertlocal", str(script_dir), str(json_dir), str(out)]
    )
    assert result.returncode == 0 and "Not enough lines in translated script" in result.stdout
    assert (out / "yst00001.ybn").read_bytes() == b""
