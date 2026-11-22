"""The Hibiki row cap through the adapter: the import stages the game's exe, the build patches a copy, and install and
uninstall swap it with a backup beside the archive slot.

Every game is `test_adapter`'s synthetic folder; the cap store is appended to its tiny PE, which the bundle reader
ignores (it reads the resource and the key loop through the section table).
"""

import json

import pytest

from app.engines.base import promote_source
from app.engines.hibiki.adapter import BUILD_MANIFEST, EXE_DIR, META_FILE
from app.engines.hibiki.row_cap import CAP_STORE, patch_row_cap
from tests.engines.hibiki.test_adapter import adapter, message, sha, write_game

CAP = {"hibiki_row_cap": 61}


def game_with_store(tmp_path, **kw):
    game = write_game(tmp_path / "game", **kw)
    exe = game / "bride.exe"
    exe.write_bytes(exe.read_bytes() + CAP_STORE + b"\xcc" * 8)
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
                                     "patch_sha256": sha(patched), "row_cap": 61}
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
