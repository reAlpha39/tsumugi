"""The Hibiki row cap through the adapter: the import stages the game's exe, the build patches a copy, and install and
uninstall swap it with a backup beside the archive slot.

Every game is `test_adapter`'s synthetic folder; the cap store and the name box divide are appended to its tiny PE, which the bundle reader
ignores (it reads the resource and the key loop through the section table).
"""

import json
from pathlib import Path

import pytest

from app import patching
from app.api.projects import _import
from app.core.config import load_settings
from app.db.models import Line, Project
from app.engines.base import ImportFailed, InstallConflict, promote_source
from app.engines.hibiki import adapter as hibiki_adapter
from app.engines.hibiki import exe_swap
from app.engines.hibiki.adapter import BUILD_MANIFEST, EXE_DIR, META_FILE
from app.engines.hibiki.row_cap import CAP_STORE, NAME_BOX_DIVIDE, patch_row_cap
from app.projects import create_project
from tests.engines.hibiki.test_adapter import (
    DIALOGUE, REPLACE_INIT, RUBY, adapter, install, message, sha, snapshot, uninstall, write_game,
)

CAP = {"hibiki_row_cap": 61}


def game_with_store(tmp_path, **kw):
    game = write_game(tmp_path / "game", **kw)
    exe = game / "bride.exe"
    exe.write_bytes(exe.read_bytes() + CAP_STORE + b"\xcc" * 8 + NAME_BOX_DIVIDE + b"\xcc" * 8)
    return game


def imported_with_store(tmp_path, **kw):
    game = game_with_store(tmp_path, **kw)
    work = tmp_path / "work"
    work.mkdir()
    result = adapter().import_scripts(game, None, work, {}, frozenset(), None)
    promote_source(work)
    return game, work, result


def build(work, result, config):
    scripts = work / "build/scripts"
    adapter().export_scripts(work, config, {"common.ks": [message(result, "common.ks", "Hello.")]}, scripts)
    return adapter().build_patch(scripts, work / "build", work)


def manifest(work):
    return json.loads((work / "build" / BUILD_MANIFEST).read_text(encoding="utf-8"))


# --- import stages the exe -------------------------------------------------


def test_import_stages_the_game_exe_and_records_its_name(tmp_path):
    game = game_with_store(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    adapter().import_scripts(game, None, work, {}, frozenset(), None)
    assert (work / "source.new" / EXE_DIR / "bride.exe").read_bytes() == (game / "bride.exe").read_bytes()
    assert json.loads((work / "source.new" / META_FILE).read_text(encoding="utf-8"))["exe_rel"] == "bride.exe"


# --- build ------------------------------------------------------------------


def test_build_with_a_row_cap_writes_the_patched_exe_and_records_it(tmp_path):
    game, work, result = imported_with_store(tmp_path)
    original = (game / "bride.exe").read_bytes()

    build(work, result, CAP)

    patched = (work / "build/bride.exe").read_bytes()
    assert patched == patch_row_cap(original, 61)
    assert manifest(work)["exe"] == {"rel": "bride.exe", "original_sha256": sha(original),
                                     "patch_sha256": sha(patched), "row_cap": 61, "name_box": True}
    assert (game / "bride.exe").read_bytes() == original  # the build never writes into the game


def test_build_without_a_row_cap_writes_no_exe_and_removes_a_stale_one(tmp_path):
    _, work, result = imported_with_store(tmp_path)
    build(work, result, CAP)

    build(work, result, {})

    assert not (work / "build/bride.exe").exists()
    assert "exe" not in manifest(work)


def test_build_refuses_an_exe_without_the_cap_store_and_leaves_no_patch(tmp_path):
    game = write_game(tmp_path / "game")  # no cap store
    work = tmp_path / "work"
    work.mkdir()
    result = adapter().import_scripts(game, None, work, {}, frozenset(), None)
    promote_source(work)

    with pytest.raises(RuntimeError, match="this game's exe has no known row cap; remove hibiki_row_cap"):
        build(work, result, CAP)
    assert not (work / "build/patch.dat").exists()
    assert not (work / "build/bride.exe").exists()


def test_build_with_a_row_cap_refuses_an_import_without_the_staged_exe(tmp_path):
    _, work, result = imported_with_store(tmp_path)
    (work / "source" / EXE_DIR / "bride.exe").unlink()  # a project imported before the exe was staged

    with pytest.raises(RuntimeError, match="import the game again"):
        build(work, result, CAP)
    assert not (work / "build/patch.dat").exists()
    assert build(work, result, {}).is_file()  # without the option the build does not need it


# --- install and uninstall --------------------------------------------------

REPLACE = {"archives": [("arc/system.dat", {"common.ks": DIALOGUE, "system_only.ks": RUBY}, True)],
           "init_text": REPLACE_INIT}


def test_install_swaps_the_exe_beside_a_new_slot_and_uninstall_puts_it_back(tmp_path):
    game, work, result = imported_with_store(tmp_path)
    original = (game / "bride.exe").read_bytes()
    patch = build(work, result, CAP)
    ours = (work / "build/bride.exe").read_bytes()
    before = snapshot(game)

    installed = install(game, patch)

    assert installed.name == "append7.dat"
    assert installed.files == {"bride.exe": sha(ours), "bride.exe.tsumugi-orig": sha(original)}
    assert (game / "bride.exe").read_bytes() == ours
    assert (game / "bride.exe.tsumugi-orig").read_bytes() == original
    assert (game / "append7.dat").read_bytes() == patch.read_bytes()

    uninstall(game, installed)
    assert snapshot(game) == before


def test_install_swaps_the_exe_beside_a_replaced_archive(tmp_path):
    game, work, result = imported_with_store(tmp_path, **REPLACE)
    original = (game / "bride.exe").read_bytes()
    patch = build(work, result, CAP)
    before = snapshot(game)

    installed = install(game, patch)

    assert set(installed.files) == {"arc/system.dat", "arc/system.dat.tsumugi-orig", "bride.exe",
                                    "bride.exe.tsumugi-orig"}
    assert installed.files["bride.exe.tsumugi-orig"] == sha(original)
    uninstall(game, installed)
    assert snapshot(game) == before


def test_a_reinstall_with_another_cap_swaps_only_our_exe(tmp_path):
    game, work, result = imported_with_store(tmp_path)
    original = (game / "bride.exe").read_bytes()
    first = install(game, build(work, result, CAP))

    second = install(game, build(work, result, {"hibiki_row_cap": 70}), first)

    assert (game / "bride.exe").read_bytes() == patch_row_cap(original, 70)
    assert (game / "bride.exe.tsumugi-orig").read_bytes() == original
    assert second.files["bride.exe.tsumugi-orig"] == sha(original)


def test_install_refuses_an_exe_the_game_updated_and_changes_nothing(tmp_path):
    game, work, result = imported_with_store(tmp_path)
    patch = build(work, result, CAP)
    (game / "bride.exe").write_bytes((game / "bride.exe").read_bytes() + b"official update")
    before = snapshot(game)

    with pytest.raises(InstallConflict, match="bride.exe in the game folder is neither") as refused:
        install(game, patch)
    assert refused.value.message.endswith("the game may have been updated: import the game again, then build")
    assert snapshot(game) == before


def test_install_refuses_an_exe_that_changed_after_the_build(tmp_path):
    game, work, result = imported_with_store(tmp_path)
    patch = build(work, result, CAP)
    (work / "build/bride.exe").write_bytes(b"edited")
    before = snapshot(game)

    with pytest.raises(ValueError, match="build the patch again"):
        install(game, patch)
    assert snapshot(game) == before


def failing_archive_copy(monkeypatch, name):
    """Copying into the game file `name` fails, as it does on Windows while the game holds it open."""
    real = hibiki_adapter._copy_in_place

    def copy(source, target):
        if target.name == name:
            raise OSError("sharing violation")
        real(source, target)

    for module in (hibiki_adapter, exe_swap):
        monkeypatch.setattr(module, "_copy_in_place", copy)


@pytest.mark.parametrize("kw, slot", [({}, "append7.dat"), (REPLACE, "system.dat")])
def test_a_failed_archive_copy_rolls_the_exe_back(tmp_path, monkeypatch, kw, slot):
    game, work, result = imported_with_store(tmp_path, **kw)
    patch = build(work, result, CAP)
    before = snapshot(game)
    failing_archive_copy(monkeypatch, slot)

    with pytest.raises(InstallConflict, match="close the game"):
        install(game, patch)
    assert snapshot(game) == before  # our exe went back and the backup this call made is gone


def test_a_failed_archive_copy_on_a_reinstall_puts_our_last_exe_back(tmp_path, monkeypatch):
    game, work, result = imported_with_store(tmp_path)
    first = install(game, build(work, result, CAP))
    patch = build(work, result, {"hibiki_row_cap": 70})
    before = snapshot(game)
    failing_archive_copy(monkeypatch, "append7.dat")

    with pytest.raises(InstallConflict):
        install(game, patch, first)
    assert snapshot(game) == before


def test_a_failed_exe_copy_leaves_the_game_alone(tmp_path, monkeypatch):
    game, work, result = imported_with_store(tmp_path)
    patch = build(work, result, CAP)
    before = snapshot(game)
    failing_archive_copy(monkeypatch, "bride.exe")

    with pytest.raises(InstallConflict, match="could not replace bride.exe: close the game"):
        install(game, patch)
    assert snapshot(game) == before


def test_an_install_without_the_option_puts_the_original_exe_back(tmp_path):
    game, work, result = imported_with_store(tmp_path)
    original = (game / "bride.exe").read_bytes()
    first = install(game, build(work, result, CAP))

    second = install(game, build(work, result, {}), first)

    assert (game / "bride.exe").read_bytes() == original
    assert not (game / "bride.exe.tsumugi-orig").exists()
    assert second.files == {}


def test_an_install_without_the_option_clears_the_backup_of_an_exe_put_back_by_hand(tmp_path):
    game, work, result = imported_with_store(tmp_path)
    original = (game / "bride.exe").read_bytes()
    first = install(game, build(work, result, CAP))
    (game / "bride.exe").write_bytes(original)

    install(game, build(work, result, {}), first)

    assert (game / "bride.exe").read_bytes() == original
    assert not (game / "bride.exe.tsumugi-orig").exists()


def test_an_install_without_the_option_refuses_an_exe_edited_by_hand(tmp_path):
    game, work, result = imported_with_store(tmp_path)
    first = install(game, build(work, result, CAP))
    patch = build(work, result, {})
    (game / "bride.exe").write_bytes(b"edited by hand")
    before = snapshot(game)

    with pytest.raises(InstallConflict, match="bride.exe in the game folder is not the patch we installed"):
        install(game, patch, first)
    assert snapshot(game) == before


def test_uninstall_refuses_an_exe_edited_by_hand_and_changes_nothing(tmp_path):
    game, work, result = imported_with_store(tmp_path)
    installed = install(game, build(work, result, CAP))
    (game / "bride.exe").write_bytes(b"edited by hand")
    before = snapshot(game)

    with pytest.raises(InstallConflict, match="bride.exe in the game folder is not the patch we installed"):
        uninstall(game, installed)
    assert snapshot(game) == before


def test_uninstall_restores_the_exe_when_the_new_slot_is_already_gone(tmp_path):
    game, work, result = imported_with_store(tmp_path)
    original = (game / "bride.exe").read_bytes()
    installed = install(game, build(work, result, CAP))
    (game / "append7.dat").unlink()

    uninstall(game, installed)

    assert (game / "bride.exe").read_bytes() == original
    assert not (game / "bride.exe.tsumugi-orig").exists()


def test_a_failed_archive_copy_without_the_option_keeps_our_exe_and_its_backup(tmp_path, monkeypatch):
    game, work, result = imported_with_store(tmp_path)
    first = install(game, build(work, result, CAP))
    patch = build(work, result, {})
    before = snapshot(game)
    failing_archive_copy(monkeypatch, "append7.dat")

    with pytest.raises(InstallConflict):
        install(game, patch, first)
    assert snapshot(game) == before


def test_uninstall_refuses_a_slot_edited_by_hand_before_touching_the_exe(tmp_path):
    game, work, result = imported_with_store(tmp_path)
    installed = install(game, build(work, result, CAP))
    (game / "append7.dat").write_bytes(b"edited by hand")
    before = snapshot(game)

    with pytest.raises(InstallConflict, match="append7.dat in the game folder is not the patch we installed"):
        uninstall(game, installed)
    assert snapshot(game) == before


# --- import while our exe is installed --------------------------------------


def test_a_reimport_with_the_installed_files_reads_the_original_exe(tmp_path):
    game, work, result = imported_with_store(tmp_path)
    original = (game / "bride.exe").read_bytes()
    installed = install(game, build(work, result, CAP))

    adapter().import_scripts(game, None, work, {}, frozenset(), None, installed_files=installed.files)
    promote_source(work)

    assert (work / "source" / EXE_DIR / "bride.exe").read_bytes() == original
    build(work, result, {"hibiki_row_cap": 70})  # so a rebuild patches the game's exe, not ours
    assert (work / "build/bride.exe").read_bytes() == patch_row_cap(original, 70)
    assert manifest(work)["exe"]["original_sha256"] == sha(original)


def test_a_reimport_without_a_record_of_our_exe_refuses(tmp_path):
    game, work, result = imported_with_store(tmp_path)
    install(game, build(work, result, CAP))

    with pytest.raises(ImportFailed, match="holds a bride.exe this project has no record of"):
        adapter().import_scripts(game, None, work, {}, frozenset(), None)


def test_build_install_and_reimport_through_the_project(tmp_path):
    """`patching` hands the export the project's parser config, and the import the project's installed files."""
    game = game_with_store(tmp_path)
    original = (game / "bride.exe").read_bytes()
    settings = load_settings()
    ctx = create_project(settings, title="hibiki", game_path=game, extracted_dir=None, game_exe="bride.exe",
                         engine="hibiki")
    _import(ctx, settings, None, None)
    with ctx.Session() as db:
        line = db.query(Line).filter(Line.line_type == "dialogue").first()
        line.translation, line.status = "Hello.", "accepted"
        db.get_one(Project, ctx.slug).parser_config = CAP
        db.commit()
        line_id = line.id

    patching.build(ctx, settings)
    patching.install(ctx, settings)
    assert (game / "bride.exe").read_bytes() == patch_row_cap(original, 61)

    _import(ctx, settings, None, None)
    assert (ctx.dir / "source" / EXE_DIR / "bride.exe").read_bytes() == original
    with ctx.Session() as db:
        assert db.get_one(Line, line_id).translation == "Hello."  # the re-import kept the translation
    patching.uninstall(ctx, settings)
    assert (game / "bride.exe").read_bytes() == original
    assert not (game / "bride.exe.tsumugi-orig").exists()


def test_install_refuses_a_foreign_new_slot_before_touching_the_exe(tmp_path):
    game, work, result = imported_with_store(tmp_path)
    patch = build(work, result, CAP)
    (game / "append7.dat").write_bytes(b"someone else's archive")
    before = snapshot(game)

    with pytest.raises(InstallConflict, match="not ours"):
        install(game, patch)
    assert snapshot(game) == before


def test_install_refuses_a_changed_replaced_archive_before_touching_the_exe(tmp_path):
    game, work, result = imported_with_store(tmp_path, **REPLACE)
    patch = build(work, result, CAP)
    (game / "arc/system.dat").write_bytes(b"official update")
    before = snapshot(game)

    with pytest.raises(InstallConflict, match="arc/system.dat in the game folder is neither"):
        install(game, patch)
    assert snapshot(game) == before


def test_a_reinstall_from_another_original_exe_says_to_import_again(tmp_path):
    game, work, result = imported_with_store(tmp_path)
    first = install(game, build(work, result, CAP))
    patch = build(work, result, CAP)
    record = manifest(work)
    record["exe"]["original_sha256"] = "0" * 64  # a build from an exe this project did not back up
    (work / "build" / BUILD_MANIFEST).write_text(json.dumps(record), encoding="utf-8")
    before = snapshot(game)

    with pytest.raises(InstallConflict, match="different bride.exe") as refused:
        install(game, patch, first)
    assert refused.value.message.endswith("import the game again, then build")
    assert snapshot(game) == before


def test_a_backup_that_cannot_be_cleared_does_not_fail_the_install(tmp_path, monkeypatch, caplog):
    """The original exe is back and the archive is in: a locked backup is logged and left, the install still records."""
    game, work, result = imported_with_store(tmp_path)
    original = (game / "bride.exe").read_bytes()
    first = install(game, build(work, result, CAP))
    patch = build(work, result, {})

    def locked(*args, **kwargs):
        raise PermissionError("held by a scanner")

    monkeypatch.setattr(exe_swap, "finish_uninstall", locked)
    second = install(game, patch, first)

    assert second.files == {}
    assert (game / "bride.exe").read_bytes() == original
    assert (game / "append7.dat").read_bytes() == patch.read_bytes()
    assert "bride.exe.tsumugi-orig" in caplog.text


def test_a_failed_rollback_names_our_exe_and_its_backup(tmp_path, monkeypatch):
    game, work, result = imported_with_store(tmp_path)
    patch = build(work, result, CAP)
    failing_archive_copy(monkeypatch, "append7.dat")
    real_replace = exe_swap.os.replace
    exe_writes = []

    def replace(source, target):
        if Path(target).name == "bride.exe":
            exe_writes.append(target)
            if len(exe_writes) == 2:  # the install's copy goes in; the rollback after the failed archive cannot
                raise PermissionError("locked")
        real_replace(source, target)

    monkeypatch.setattr(exe_swap.os, "replace", replace)

    with pytest.raises(InstallConflict, match="bride.exe in the game folder is still our patch; the original is "
                                              "bride.exe.tsumugi-orig"):
        install(game, patch)
    assert (game / "bride.exe.tsumugi-orig").is_file()  # kept: it is the only copy of the original
    assert not (game / "bride.exe.part").exists()
