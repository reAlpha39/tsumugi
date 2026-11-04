"""`ArtemisAdapter` over `scenario/*.lua`: import from the job's `<rel>` + `<rel>.json` pairs, export, build and install.

A `.lua` script is not read by VNTextPatch: the extraction job parses it in-process (`lua_scenario`) and writes the
same sidecar shape an `.ast` gets, so the import, the build and the install are the same paths with one more suffix.
Two things differ, and both are measured rather than assumed:

- **A name tag is never written.** The game draws a speaker name from an image plate (`name_<speaker>.png`), so English
  in `["0"]` would blank the plate; the export leaves every name table byte for byte.
- **A message is one `[[…]]` string**, which cannot hold a line break, so a body wrapped for the text box is joined
  back into one line before it is spliced in.

Every string here is invented; the layout is the game's own (see `lua_scenario`).
"""

import hashlib
import json
from pathlib import Path

import pytest

from app import patching
from app.core.config import load_settings
from app.db.models import Line, Project, ScriptFile
from app.engines.artemis import lua_scenario
from app.engines.artemis.adapter import ArtemisAdapter, entry_hash
from app.engines.base import ExportMessage, InstallConflict, StaleExport
from app.engines.artemis.lua_scenario import read_entries
from app.patching import collect_exports
from app.projects import create_project
from tests.engines.artemis.test_lua_scenario import ANN, CHOICE, _block, _file, _tags
LUA = "scenario/01/a.lua"
SCENE = _file(_block(1, text="one"), _block(2, text="two", tags=_tags(ANN)))
SCENE_ENTRIES = [{"message": "one"}, {"name": "Ann", "message": "two"}]


def adapter() -> ArtemisAdapter:
    return ArtemisAdapter(load_settings())


def hash_of(entries: list[dict], i: int) -> str:
    return entry_hash(entries[i])


def dumped(tmp_path, scripts: dict[str, tuple[bytes, list | None]]) -> Path:
    """The folder the extraction job writes: each script at its rel with the sidecar the reader produced beside it.

    A sidecar value of None writes no sidecar at all, so the import has to report the script unreadable.
    """
    folder = tmp_path / "dump"
    for rel, (data, entries) in scripts.items():
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        if entries is not None:
            target.with_name(target.name + ".json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    return folder


def import_folder(folder, tmp_path):
    return adapter().import_scripts(tmp_path / "game", folder, tmp_path / "w", {}, frozenset(), None)


def staged(tmp_path, data: bytes, entries: list[dict]) -> Path:
    """`source/` as the import leaves it: the script with the sidecar it was imported by."""
    work = tmp_path / "w"
    (work / "source" / LUA).parent.mkdir(parents=True, exist_ok=True)
    (work / "source" / LUA).write_bytes(data)
    (work / "source" / f"{LUA}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    return work


def export(workdir: Path, out: Path, messages: dict[str, list[ExportMessage]]) -> list[Path]:
    return adapter().export_scripts(workdir, {}, messages, out)


# --- import ---------------------------------------------------------------------------------------------------------

def test_a_lua_pair_imports_its_entries(tmp_path):
    folder = dumped(tmp_path, {LUA: (SCENE, SCENE_ENTRIES)})
    (file,) = import_folder(folder, tmp_path).files
    assert file.relative_path == LUA
    assert file.source_sha256 == hashlib.sha256(SCENE).hexdigest()
    assert [(m.ordinal, m.line_type, m.speaker_raw, m.source_raw) for m in file.messages] == [
        (0, "narration", None, "one"),
        (1, "dialogue", "Ann", "two"),  # the name tag's slot 0 is the speaker key
    ]
    assert [m.source_hash for m in file.messages] == [hash_of(SCENE_ENTRIES, 0), hash_of(SCENE_ENTRIES, 1)]
    stage = tmp_path / "w/source.new"
    assert (stage / LUA).read_bytes() == SCENE  # staged byte for byte: the export splices into this
    assert json.loads((stage / f"{LUA}.json").read_text("utf-8")) == SCENE_ENTRIES


def test_a_folder_holding_only_lua_is_not_needs_extraction(tmp_path):
    # the `.ast`-only guard would refuse this folder before the extraction's own output is even read
    folder = dumped(tmp_path, {LUA: (SCENE, SCENE_ENTRIES)})
    assert [f.relative_path for f in import_folder(folder, tmp_path).files] == [LUA]


def test_a_lua_with_no_sidecar_is_unreadable(tmp_path):
    folder = dumped(tmp_path, {LUA: (SCENE, SCENE_ENTRIES), "scenario/01/b.lua": (SCENE, None)})
    res = import_folder(folder, tmp_path)
    assert [f.relative_path for f in res.files] == [LUA]
    assert res.unreadable == ["scenario/01/b.lua"]
    assert not (tmp_path / "w/source.new/scenario/01/b.lua").exists()  # nothing half-imported


def test_a_stub_lua_is_skipped_quietly(tmp_path):
    folder = dumped(tmp_path, {LUA: (SCENE, SCENE_ENTRIES), "scenario/01/stub.lua": (_file(), [])})
    res = import_folder(folder, tmp_path)
    assert [f.relative_path for f in res.files] == [LUA]
    assert res.unreadable == []  # a script with no blocks is a scene with no text, not an unreadable one
    assert not (tmp_path / "w/source.new/scenario/01/stub.lua").exists()


# --- export ---------------------------------------------------------------------------------------------------------

def test_export_replaces_only_the_translated_strings(tmp_path):
    work, out = staged(tmp_path, SCENE, SCENE_ENTRIES), tmp_path / "patch"
    msg = ExportMessage(1, hash_of(SCENE_ENTRIES, 1), "Ann", "translated two")
    assert export(work, out, {LUA: [msg]}) == [out / LUA]
    written = (out / LUA).read_bytes()
    assert written == SCENE.replace(b"[[two]]", b"[[translated two]]")
    assert read_entries(written) == [{"message": "one"}, {"name": "Ann", "message": "translated two"}]


def test_two_replacements_of_different_lengths_when_a_tag_precedes_its_text(tmp_path):
    """The trap: a block's `["tag"]` can come before its `["text"]` in the file while its choice entry comes after the
    block's own message, so a splice in entry order shifts the wrong bytes. A round trip with the file's own messages
    cannot see that (every replacement is the same length), so both replacements here differ in length from the
    source and the result is parsed back."""
    data = _file(
        "[1] = \t{\r\n"
        f'\t\t["tag"] = {{{_tags(CHOICE)}}},  \r\n'
        '\t\t["text"] = {[[one]]},  \r\n'
        "\t\t},\r\n"
    )
    entries = [{"message": "one"}, {"message": "first line"}]
    assert read_entries(data) == entries  # the choice's bytes come first, its entry second
    work, out = staged(tmp_path, data, entries), tmp_path / "patch"
    msgs = [
        ExportMessage(0, hash_of(entries, 0), None, "the block's own message, now much longer"),
        ExportMessage(1, hash_of(entries, 1), None, "a choice"),
    ]
    export(work, out, {LUA: msgs})
    written = (out / LUA).read_bytes()
    assert written == data.replace(b"[[one]]", b"[[the block's own message, now much longer]]").replace(
        b"[[first line]]", b"[[a choice]]"
    )
    assert read_entries(written) == [{"message": "the block's own message, now much longer"}, {"message": "a choice"}]


def test_a_translation_holding_a_long_bracket_close_fails_naming_the_line(tmp_path):
    work, out = staged(tmp_path, SCENE, SCENE_ENTRIES), tmp_path / "patch"
    msg = ExportMessage(1, hash_of(SCENE_ENTRIES, 1), None, "two ]] three")
    with pytest.raises(RuntimeError, match=r"scenario/01/a\.lua: entry 2"):
        export(work, out, {LUA: [msg]})
    assert not (out / LUA).exists()  # a script is written whole or not at all


def test_a_wrapped_body_lands_as_one_line(tmp_path):
    # the pipeline wraps for the text box and joins with a real newline, which a `[[…]]` string cannot hold
    work, out = staged(tmp_path, SCENE, SCENE_ENTRIES), tmp_path / "patch"
    msg = ExportMessage(1, hash_of(SCENE_ENTRIES, 1), None, "one two\r\nthree four")
    export(work, out, {LUA: [msg]})
    assert read_entries((out / LUA).read_bytes())[1] == {"name": "Ann", "message": "one two three four"}


def test_the_read_back_catches_a_script_written_different(tmp_path, monkeypatch):
    # every entry is compared, not only the one the export was asked to change
    real = lua_scenario.write_script
    monkeypatch.setattr(lua_scenario, "write_script", lambda data, messages: real(data, [messages[0], ""]))
    work, out = staged(tmp_path, SCENE, SCENE_ENTRIES), tmp_path / "patch"
    msg = ExportMessage(1, hash_of(SCENE_ENTRIES, 1), None, "translated two")
    with pytest.raises(RuntimeError, match=r"scenario/01/a\.lua: the written script"):
        export(work, out, {LUA: [msg]})
    assert not (out / LUA).exists()


def test_a_lua_export_runs_no_tool(tmp_path, monkeypatch):
    monkeypatch.setattr("app.engines.kirikiri.scn.run_tool", lambda *a, **k: pytest.fail("a tool ran on a .lua"))
    work, out = staged(tmp_path, SCENE, SCENE_ENTRIES), tmp_path / "patch"
    export(work, out, {LUA: [ExportMessage(1, hash_of(SCENE_ENTRIES, 1), None, "translated two")]})
    assert (out / LUA).is_file()


@pytest.mark.parametrize("ordinal, source_hash", [(1, "0" * 40), (len(SCENE_ENTRIES), hash_of(SCENE_ENTRIES, 1))])
def test_a_stale_source_refuses(tmp_path, ordinal, source_hash):
    work, out = staged(tmp_path, SCENE, SCENE_ENTRIES), tmp_path / "patch"
    with pytest.raises(StaleExport) as e:
        export(work, out, {LUA: [ExportMessage(ordinal, source_hash, None, "Hi")]})
    assert e.value.relative_path == LUA


def test_a_missing_sidecar_is_a_runtime_error(tmp_path):
    work = staged(tmp_path, SCENE, SCENE_ENTRIES)
    (work / "source" / f"{LUA}.json").unlink()
    with pytest.raises(RuntimeError, match=r"cannot read the scenario/01/a\.lua sidecar"):
        export(work, tmp_path / "patch", {LUA: [ExportMessage(1, hash_of(SCENE_ENTRIES, 1), None, "Hi")]})


# --- build ----------------------------------------------------------------------------------------------------------

def test_a_lua_only_folder_is_a_valid_patch(tmp_path):
    # `build_patch` globbed `**/*.ast`, so a game with no `.ast` at all could never build
    scripts = tmp_path / "build" / "scripts"
    (scripts / "scenario" / "01").mkdir(parents=True)
    (scripts / "scenario" / "01" / "a.lua").write_bytes(SCENE)
    assert adapter().build_patch(scripts, scripts.parent, tmp_path) == scripts


def test_a_folder_with_neither_ast_nor_lua_is_still_refused(tmp_path):
    # a sidecar is not a script: the build raises only when both suffixes are empty
    scripts = tmp_path / "build" / "scripts"
    (scripts / "scenario").mkdir(parents=True)
    (scripts / "scenario" / "label.lua.json").write_bytes(b"[]")
    with pytest.raises(RuntimeError, match="no script to install"):
        adapter().build_patch(scripts, scripts.parent, tmp_path)

# --- install and uninstall ------------------------------------------------------------------------------------------

LUA_BYTES = b'scenario["a"] = {\r\n[1] = \t{\r\n\t\t["text"] = {[[one]]},\r\n\t\t},\r\n\r\n}\r\n'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def lua_patch(tmp_path):
    """What `build` leaves for a Lua game: the exported tree, under the archive's own folders."""
    patch = tmp_path / "build" / "scripts"
    (patch / "scenario" / "01").mkdir(parents=True)
    (patch / "scenario" / "01" / "a.lua").write_bytes(LUA_BYTES)
    return patch


@pytest.fixture
def game(tmp_path):
    folder = tmp_path / "ゲーム フォルダ"
    folder.mkdir()
    (folder / "game.exe").write_bytes(b"MZ")
    (folder / "game.pfs").write_bytes(b"pf8" + b"\x00" * 8)
    return folder


def install(patch: Path, game: Path, installed_files: dict[str, str] | None = None):
    return adapter().install_patch(patch, game, False, None, None, installed_files or {})


def uninstall(game: Path, installed_files: dict[str, str]) -> None:
    adapter().uninstall_patch(game, "1 files", "ab" * 32, False, installed_files)


def test_install_lays_a_lua_at_its_archive_path(lua_patch, game):
    result = install(lua_patch, game)
    assert (game / "scenario" / "01" / "a.lua").read_bytes() == LUA_BYTES
    assert result.files == {
        "scenario/01/a.lua": sha(LUA_BYTES),
        "scenario/": "",  # the folders this install made, recorded so uninstall may remove them again
        "scenario/01/": "",
    }
    assert result.name == "1 files"  # a folder mark is not a file
    assert (game / "game.pfs").read_bytes() == b"pf8" + b"\x00" * 8  # the archive is never touched


def test_uninstall_removes_the_lua_and_the_folders_it_made(lua_patch, game):
    result = install(lua_patch, game)
    uninstall(game, result.files)
    assert not (game / "scenario").exists()


def test_a_pre_existing_scenario_folder_is_never_removed(lua_patch, game):
    (game / "scenario").mkdir()  # the game's own folder, which it already had
    result = install(lua_patch, game)
    assert result.files == {"scenario/01/a.lua": sha(LUA_BYTES), "scenario/01/": ""}  # `scenario/` is not ours
    uninstall(game, result.files)
    assert (game / "scenario").is_dir() and not (game / "scenario" / "01").exists()


def test_install_refuses_a_lua_that_is_not_ours(lua_patch, game):
    (game / "scenario" / "01").mkdir(parents=True)
    (game / "scenario" / "01" / "a.lua").write_bytes(b"an official loose script")
    with pytest.raises(InstallConflict) as e:
        install(lua_patch, game)
    assert "scenario/01/a.lua" in e.value.message
    assert (game / "scenario" / "01" / "a.lua").read_bytes() == b"an official loose script"


def test_an_artemis_lua_project_builds_a_patch_of_loose_scripts(project_ctx, db, monkeypatch):
    """`patch_path` is the folder of loose scripts for this engine too. (Install and uninstall are the `.ast` tests'.)"""
    db.get_one(Project, project_ctx.slug).engine = "artemis"
    db.commit()

    def export(self, workdir, config, messages, out_dir, names=None):
        (out_dir / "scenario" / "01").mkdir(parents=True)
        (out_dir / "scenario" / "01" / "a.lua").write_bytes(LUA_BYTES)
        return [out_dir / "scenario" / "01" / "a.lua"]

    monkeypatch.setattr(ArtemisAdapter, "export_scripts", export)
    patch = patching.build(project_ctx, load_settings())
    assert patch == project_ctx.dir / "build" / "scripts"
    assert (patch / "scenario" / "01" / "a.lua").read_bytes() == LUA_BYTES


def test_a_lua_project_exports_through_the_shared_pipeline(tmp_path):
    """No monkeypatched export: `collect_exports` sees a `.lua` as a sidecar script (no parser regions to find), wraps
    the body for the text box, and the adapter writes it back into the `[[…]]` string as one line."""
    game = tmp_path / "g"
    game.mkdir()
    ctx = create_project(load_settings(), title="L", game_path=game, extracted_dir=None, game_exe=None,
                         engine="artemis")
    work = ctx.dir / "source" / LUA
    work.parent.mkdir(parents=True)
    work.write_bytes(SCENE)
    (ctx.dir / "source" / f"{LUA}.json").write_text(json.dumps(SCENE_ENTRIES, ensure_ascii=False), encoding="utf-8")
    with ctx.Session() as db:
        script = ScriptFile(relative_path=LUA, source_sha256="x")
        db.add(script)
        db.flush()
        db.add(Line(file_id=script.id, ordinal=1, line_type="dialogue", source_raw="two",
                    source_hash=hash_of(SCENE_ENTRIES, 1), translation="one two three four", status="accepted"))
        project = db.get_one(Project, ctx.slug)
        project.chars_per_line = 10
        db.commit()
        (message,) = collect_exports(db, project, ArtemisAdapter(load_settings()))[LUA]
        assert message.body == "one two\r\nthree four"  # wrapped for the box, as an `.ast` body is
    patch = patching.build(ctx, load_settings())
    assert read_entries((patch / LUA).read_bytes()) == [
        {"message": "one"},
        {"name": "Ann", "message": "one two three four"},  # one line, because `[[…]]` cannot hold a break
    ]
