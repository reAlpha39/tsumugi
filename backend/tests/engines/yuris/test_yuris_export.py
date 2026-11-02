"""The Yu-ris export and build: one `insertlocal` per script, then one `.ypf` holding the exported ones.

The tool exits 0 whether or not it wrote anything (a missing `ysc.ybn`, a short JSON, a script it cannot read), so
every check here is on what landed on disk, never on the exit code.
"""

import json
import subprocess
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.base import ExportMessage, StaleExport, promote_source
from app.engines.kirikiri import scn
from app.engines.yuris.adapter import MANIFEST, YurisAdapter, _hash
from app.engines.yuris.ypf import read_ypf
from tests.fakes import COMMAND_LIST, FAKE_YBN_MAGIC, fake_vntextpatch, fake_ybn
from tests.helpers.ypf import build_ypf

YSC = b"YSCM" + b"\x00" * 8  # the command list every scenario needs beside it, both ways
ENTRIES = [{"message": "こんにちは"}, {"name": "少女", "message": "「え？」"}]
TRAILER = b"\x00\x04\x00\x00\x01\x00\x00\x00" + b"\xaa" * 16
SCENARIO = "ysbin/yst00001.ybn"

pytestmark = pytest.mark.usefixtures("vntextpatch")  # the fake VNTextPatch, as the `.scn` tests use


def adapter():
    return YurisAdapter(load_settings())


def game(tmp_path, files=None, **archive):
    g = tmp_path / "game"
    (g / "pac").mkdir(parents=True, exist_ok=True)
    (g / "game.exe").write_bytes(b"MZ")
    build_ypf(g / "pac" / "data.ypf", files or {"ysbin/ysc.ybn": YSC, SCENARIO: fake_ybn(ENTRIES)}, **archive)
    return g


def imported(tmp_path, files=None, **archive):
    """A game imported and promoted, so `workdir/source` is what the export reads."""
    g = game(tmp_path, files, **archive)
    adapter().import_scripts(g, None, tmp_path / "w", {}, frozenset(), None)
    promote_source(tmp_path / "w")
    return g, tmp_path / "w"


def exported(workdir, messages):
    """Exports into the project's own build folder, as `patching.build` does, so the build can find the workdir."""
    return adapter().export_scripts(workdir, {}, messages, workdir / "build/scripts")


def msg(ordinal, body, speaker=None):
    entry = ENTRIES[ordinal]
    return ExportMessage(ordinal, _hash(entry.get("name"), entry["message"]), speaker, body)


def entries_of(path):
    """The entries the fake VNTextPatch wrote into a script, as the sidecar it was handed."""
    return json.loads(path.read_bytes().removeprefix(FAKE_YBN_MAGIC))


def test_export_writes_the_translation_at_its_ordinal(tmp_path):
    _, w = imported(tmp_path)
    (written,) = exported(w, {SCENARIO: [msg(1, "Huh? Who", speaker="Yui")]})
    assert written.name == "yst00001.ybn"
    assert entries_of(written) == [ENTRIES[0], {"name": "Yui", "message": "Huh? Who"}]


def test_a_message_without_a_speaker_keeps_the_entrys_own_name(tmp_path):
    _, w = imported(tmp_path)
    (written,) = exported(w, {SCENARIO: [msg(1, "Huh?")]})
    assert entries_of(written) == [ENTRIES[0], {"name": "少女", "message": "Huh?"}]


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


def test_insertlocal_runs_once_per_script_with_the_command_list_beside_it(tmp_path, monkeypatch):
    """A batch reports one result for every script in the folder, so a script it could not write could not be named."""
    g = game(tmp_path, {
        "ysbin/ysc.ybn": YSC,
        SCENARIO: fake_ybn(ENTRIES),
        "ysbin/yst00002.ybn": fake_ybn([{"message": "二"}]),
    })
    adapter().import_scripts(g, None, tmp_path / "w", {}, frozenset(), None)
    promote_source(tmp_path / "w")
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
    patch = adapter().build_patch(written.parent, tmp_path / "build")
    assert patch == tmp_path / "build/patch.ypf"
    archive = read_ypf(patch)
    assert (archive.version, archive.key) == (0x1EE, 0xFF)  # the original archive's own
    (entry,) = archive.entries
    original = next(e for e in read_ypf(g / "pac" / "data.ypf").entries if e.name == SCENARIO)
    assert entry.name == SCENARIO
    assert entry.payload == written.read_bytes() != fake_ybn(ENTRIES)
    assert (entry.file_type, entry.name_hash, entry.checksum) == (
        original.file_type, original.name_hash, original.checksum)
    assert entry.packed is True
    assert entry.trailer == b""  # re-compressed, and a trailer describing the old stream would be wrong


def test_build_carries_the_original_trailer_for_a_script_that_did_not_change(tmp_path):
    _, w = imported(tmp_path, trailer=TRAILER)
    (written,) = exported(w, {SCENARIO: [msg(0, ENTRIES[0]["message"])]})  # translated to itself
    assert written.read_bytes() == fake_ybn(ENTRIES)
    (entry,) = read_ypf(adapter().build_patch(written.parent, tmp_path / "build")).entries
    assert entry.trailer == TRAILER
    assert entry.payload == fake_ybn(ENTRIES)


def test_build_says_so_when_the_archive_has_gone(tmp_path):
    g, w = imported(tmp_path)
    (written,) = exported(w, {SCENARIO: [msg(0, "Hello")]})
    (g / "pac" / "data.ypf").unlink()
    with pytest.raises(RuntimeError, match="re-import"):
        adapter().build_patch(written.parent, tmp_path / "build")


def test_build_without_the_manifest_says_where_it_comes_from(tmp_path):
    scripts = tmp_path / "build/scripts"
    scripts.mkdir(parents=True)
    (scripts / "yst00001.ybn").write_bytes(fake_ybn(ENTRIES))
    with pytest.raises(RuntimeError, match="import the game from its .ypf archive"):
        adapter().build_patch(scripts, tmp_path / "build")


def test_an_export_from_a_folder_import_cannot_be_built(tmp_path):
    """No archive was read, so the patch has no version, key or entry metadata to write."""
    folder = tmp_path / "extracted"
    folder.mkdir()
    (folder / "yst00001.ybn").write_bytes(fake_ybn(ENTRIES))
    (folder / COMMAND_LIST).write_bytes(YSC)
    adapter().import_scripts(tmp_path / "game", folder, tmp_path / "w", {}, frozenset(), None)
    promote_source(tmp_path / "w")
    (written,) = exported(tmp_path / "w", {"yst00001.ybn": [ExportMessage(0, _hash(None, "こんにちは"), None, "Hi")]})
    with pytest.raises(RuntimeError, match="import the game from its .ypf archive"):
        adapter().build_patch(written.parent, tmp_path / "build")


def test_export_with_no_messages_is_nothing_to_export(tmp_path):
    _, w = imported(tmp_path)
    with pytest.raises(RuntimeError, match="nothing to export"):
        exported(w, {})


def test_the_fake_writes_an_empty_script_when_the_json_is_short(tmp_path):
    """Pins the fake's faithfulness to the real tool: exit 0, an error line, and a 0-byte output file."""
    script_dir, json_dir, out = tmp_path / "script", tmp_path / "json", tmp_path / "out"
    for folder in (script_dir, json_dir, out):
        folder.mkdir()
    (script_dir / "yst00001.ybn").write_bytes(fake_ybn(ENTRIES))
    (script_dir / COMMAND_LIST).write_bytes(YSC)
    (json_dir / "yst00001.json").write_text(json.dumps([ENTRIES[0]], ensure_ascii=False), encoding="utf-8")
    result = fake_vntextpatch(
        load_settings(), scn.VNTEXTPATCH, ["insertlocal", str(script_dir), str(json_dir), str(out)]
    )
    assert result.returncode == 0 and "Not enough lines in translated script" in result.stdout
    assert (out / "yst00001.ybn").read_bytes() == b""
