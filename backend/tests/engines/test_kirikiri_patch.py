import shutil
import subprocess

import pytest

from app.core.config import load_settings
from app.engines.base import ExportMessage, InstallConflict, StaleExport, promote_source
from app.engines.kirikiri import scn
from app.engines.kirikiri.adapter import KirikiriAdapter
from app.engines.kirikiri.ks_parser import decode_script, parse
from app.engines.kirikiri.psb import PsbError
from app.engines.kirikiri.scn import entry_hash
from tests.fakes import fake_scn
from tests.fixtures import SAMPLE_CONFIG, ks_bytes


@pytest.fixture(autouse=True)
def no_vntextpatch(monkeypatch):
    monkeypatch.setattr("app.engines.kirikiri.scn.run_tool", lambda *args, **kwargs: pytest.fail("VNTextPatch ran"))


def test_export_writes_only_changed_files_flat(tmp_path, imported_workdir):
    workdir, regions = imported_workdir  # sample at source/scenario/first.ks, SAMPLE_CONFIG
    out = tmp_path / "patch"
    files = KirikiriAdapter(load_settings()).export_scripts(workdir, SAMPLE_CONFIG.to_dict(),
        {"scenario/first.ks": [ExportMessage(0, regions[0].source_hash, "Saber", "Hi")]}, out)
    assert files == [out / "first.ks"]
    assert "【Saber】" in decode_script((out / "first.ks").read_bytes())[0]


def test_export_empties_out_dir_and_skips_files_without_messages(tmp_path, imported_workdir):
    workdir, _ = imported_workdir
    out = tmp_path / "patch"; out.mkdir(); (out / "old.ks").write_bytes(b"stale")
    files = KirikiriAdapter(load_settings()).export_scripts(workdir, SAMPLE_CONFIG.to_dict(),
        {"scenario/first.ks": []}, out)
    assert files == [] and list(out.iterdir()) == []


def test_export_stale_raises(tmp_path, imported_workdir):
    workdir, _ = imported_workdir
    with pytest.raises(StaleExport):
        KirikiriAdapter(load_settings()).export_scripts(workdir, SAMPLE_CONFIG.to_dict(),
            {"scenario/first.ks": [ExportMessage(0, "0" * 40, None, "Hi")]}, tmp_path / "p")


def test_export_stale_when_ruby_class_changed_after_import(tmp_path):
    text = '[ruby text="せい"]聖杯[p]\r\n'
    workdir = tmp_path / "w"; (workdir / "source").mkdir(parents=True)
    (workdir / "source/a.ks").write_bytes(ks_bytes(text, "cp932"))
    (region,) = parse(text, SAMPLE_CONFIG)
    assert region.raw.startswith("[ruby")  # the region opens with the ruby tag
    changed = {**SAMPLE_CONFIG.to_dict(), "tag_classes": {"ruby": []}}
    with pytest.raises(StaleExport) as e:
        KirikiriAdapter(load_settings()).export_scripts(workdir, changed,
            {"a.ks": [ExportMessage(0, region.source_hash, None, "Grail")]}, tmp_path / "p")
    assert e.value.relative_path == "a.ks"


SCN_ENTRIES = [{"message": "　花[はな]が\r\n舞う"}, {"name": "少女", "message": "「え？」"}]


@pytest.fixture
def scn_workdir(tmp_path):
    """A project folder holding a two-entry `a.ks.scn` and a one-entry `scenario/b.ks.scn`, imported."""
    game, ext = tmp_path / "g", tmp_path / "ext"
    game.mkdir()
    (ext / "scenario").mkdir(parents=True)
    (ext / "a.ks.scn").write_bytes(fake_scn(SCN_ENTRIES))
    (ext / "scenario/b.ks.scn").write_bytes(fake_scn([{"message": "B"}]))
    workdir = tmp_path / "w"
    KirikiriAdapter(load_settings()).import_scripts(game, ext, workdir, {}, frozenset(), None)
    promote_source(workdir)
    return workdir


def export_scn(workdir, out, messages):
    return KirikiriAdapter(load_settings()).export_scripts(workdir, {}, messages, out)


def scn_entries(path):
    return [(e.name, e.message) for e in scn.read(path.read_bytes())]


def test_export_scn_replaces_only_translated_messages(tmp_path, scn_workdir):
    source = (scn_workdir / "source/a.ks.scn").read_bytes()
    out = tmp_path / "patch"
    msg = ExportMessage(1, entry_hash("少女", "「え？」"), None, "“Huh?”[r]Who")
    assert export_scn(scn_workdir, out, {"a.ks.scn": [msg]}) == [out / "a.ks.scn"]
    assert scn_entries(out / "a.ks.scn") == [(None, "　花[はな]が\r\n舞う"), ("少女", "“Huh?”\r\nWho")]
    assert (scn_workdir / "source/a.ks.scn").read_bytes() == source


def test_scn_export_replaces_the_name_and_still_checks_the_original_hash(tmp_path):
    entry = {"name": "杉並", "message": "「え？」"}
    game, ext, workdir = tmp_path / "g", tmp_path / "ext", tmp_path / "w"
    game.mkdir()
    ext.mkdir()
    (ext / "a.ks.scn").write_bytes(fake_scn([entry]))
    KirikiriAdapter(load_settings()).import_scripts(game, ext, workdir, {}, frozenset(), None)
    promote_source(workdir)
    msg = ExportMessage(0, entry_hash("杉並", "「え？」"), "Suginami", "Huh?")  # hashed as imported, not as exported

    export_scn(workdir, tmp_path / "patch", {"a.ks.scn": [msg]})

    assert scn_entries(tmp_path / "patch/a.ks.scn") == [("Suginami", "Huh?")]
    (workdir / "source/a.ks.scn").write_bytes(fake_scn([{**entry, "message": "「ええ？」"}]))
    with pytest.raises(StaleExport):  # the source moved on since the import: a speaker does not excuse that
        export_scn(workdir, tmp_path / "again", {"a.ks.scn": [msg]})


def test_an_old_sidecar_is_ignored(tmp_path, scn_workdir):  # an earlier import left one beside each script
    sidecar = scn_workdir / "source/a.ks.scn.json"
    sidecar.write_bytes(b"not json")
    msg = ExportMessage(1, entry_hash("少女", "「え？」"), None, "Hi")
    export_scn(scn_workdir, tmp_path / "patch", {"a.ks.scn": [msg]})
    assert scn_entries(tmp_path / "patch/a.ks.scn")[1] == ("少女", "Hi")
    assert sidecar.read_bytes() == b"not json"


def test_a_staged_scn_that_cannot_be_read_is_stale(tmp_path, scn_workdir):
    (scn_workdir / "source/a.ks.scn").write_bytes(b"PSB\0junk")
    msg = ExportMessage(1, entry_hash("少女", "「え？」"), None, "Hi")
    with pytest.raises(StaleExport):
        export_scn(scn_workdir, tmp_path / "p", {"a.ks.scn": [msg]})


def test_export_scn_writes_only_the_scripts_with_translations_flat(tmp_path, scn_workdir):
    out = tmp_path / "patch"  # a.ks.scn has none: it must not leak into the patch as an untouched copy
    files = export_scn(scn_workdir, out, {"scenario/b.ks.scn": [ExportMessage(0, entry_hash(None, "B"), None, "b")]})
    assert files == [out / "b.ks.scn"] and [p.name for p in out.iterdir()] == ["b.ks.scn"]
    assert scn_entries(out / "b.ks.scn") == [(None, "b")]
    assert export_scn(scn_workdir, out, {"a.ks.scn": []}) == [] and list(out.iterdir()) == []


@pytest.mark.parametrize("ordinal, source_hash", [
    (1, "0" * 40),  # the entry changed
    (2, entry_hash("少女", "「え？」")),  # the entry is gone: there are only two
    (-1, entry_hash("少女", "「え？」")),  # not an index, though the last entry matches it
])
def test_export_scn_stale_source(tmp_path, scn_workdir, ordinal, source_hash):
    with pytest.raises(StaleExport) as e:
        export_scn(scn_workdir, tmp_path / "p", {"a.ks.scn": [ExportMessage(ordinal, source_hash, None, "Hi")]})
    assert e.value.relative_path == "a.ks.scn"


def test_a_refused_scn_leaves_no_script_behind(tmp_path, scn_workdir, monkeypatch):
    written = []
    def refuses_the_second(data, texts, real=scn.write):
        written.append(data)
        if len(written) == 2:
            raise PsbError("x")
        return real(data, texts)
    monkeypatch.setattr(scn, "write", refuses_the_second)
    messages = {
        "a.ks.scn": [ExportMessage(1, entry_hash("少女", "「え？」"), None, "Hi")],
        "scenario/b.ks.scn": [ExportMessage(0, entry_hash(None, "B"), None, "b")],
    }
    with pytest.raises(RuntimeError, match="scenario/b.ks.scn: x"):
        export_scn(scn_workdir, tmp_path / "p", messages)
    assert list((tmp_path / "p").iterdir()) == []


def test_install_never_overwrites_official_patch(tmp_path, fake_tools):
    game = tmp_path / "ゲーム フォルダ"; game.mkdir()  # Review Focus 4
    (game / "patch.xp3").write_bytes(b"official")
    patch = tmp_path / "patch.xp3"; patch.write_bytes(b"ours")
    a = KirikiriAdapter(load_settings())
    r1 = a.install_patch(patch, game, False, None, None)
    assert r1.name == "patch2.xp3" and (game / "patch.xp3").read_bytes() == b"official"
    patch.write_bytes(b"ours v2")
    r2 = a.install_patch(patch, game, False, r1.name, r1.sha256)
    assert r2.name == "patch2.xp3" and (game / "patch2.xp3").read_bytes() == b"ours v2"


def test_install_conflicting_dll(tmp_path, fake_tools):
    game = tmp_path / "g"; game.mkdir(); (game / "version.dll").write_bytes(b"someone else")
    patch = tmp_path / "patch.xp3"; patch.write_bytes(b"ours")
    with pytest.raises(InstallConflict):
        KirikiriAdapter(load_settings()).install_patch(patch, game, True, None, None)
    assert not (game / "unencrypted.xp3").exists()


def test_dll_game_installs_unencrypted_xp3(tmp_path, fake_tools):
    game = tmp_path / "g"; game.mkdir()
    patch = tmp_path / "patch.xp3"; patch.write_bytes(b"ours")
    a = KirikiriAdapter(load_settings())
    r1 = a.install_patch(patch, game, True, None, None)
    assert r1.name == "unencrypted.xp3" and (game / "unencrypted.xp3").read_bytes() == b"ours"
    patch.write_bytes(b"ours v2")
    r2 = a.install_patch(patch, game, True, r1.name, r1.sha256)
    assert r2.name == "unencrypted.xp3" and (game / "unencrypted.xp3").read_bytes() == b"ours v2"
    assert not (game / "patch.xp3").exists()


def test_foreign_unencrypted_xp3_conflicts(tmp_path, fake_tools):
    game = tmp_path / "g"; game.mkdir(); (game / "unencrypted.xp3").write_bytes(b"someone else")
    patch = tmp_path / "patch.xp3"; patch.write_bytes(b"ours")
    with pytest.raises(InstallConflict, match="unencrypted.xp3"):
        KirikiriAdapter(load_settings()).install_patch(patch, game, True, None, None)
    assert [p.name for p in game.iterdir()] == ["unencrypted.xp3"]  # neither replaced nor joined by the DLL
    assert (game / "unencrypted.xp3").read_bytes() == b"someone else"


def test_loose_scripts_block_install(tmp_path, fake_tools):
    game = tmp_path / "g"; (game / "unencrypted/sub").mkdir(parents=True)
    (game / "unencrypted/x.ks.scn").write_bytes(b"dumped")
    (game / "unencrypted/sub/Y.KS").write_bytes(b"dumped")  # any depth, any case
    (game / "unencrypted/bg.png").write_bytes(b"not a script")
    patch = tmp_path / "patch.xp3"; patch.write_bytes(b"ours")
    with pytest.raises(InstallConflict) as e:
        KirikiriAdapter(load_settings()).install_patch(patch, game, True, None, None)
    assert "loose scripts in unencrypted\\ would hide the patch: sub/Y.KS, x.ks.scn; move them out first" in e.value.message
    assert "bg.png" not in e.value.message
    assert sorted(p.name for p in game.iterdir()) == ["unencrypted"]  # nothing copied, nothing removed
    assert (game / "unencrypted/x.ks.scn").read_bytes() == b"dumped"


def test_loose_files_that_are_not_scripts_do_not_block_install(tmp_path, fake_tools):
    game = tmp_path / "g"; (game / "unencrypted").mkdir(parents=True)
    (game / "unencrypted/bg.png").write_bytes(b"image")
    patch = tmp_path / "patch.xp3"; patch.write_bytes(b"ours")
    r = KirikiriAdapter(load_settings()).install_patch(patch, game, True, None, None)
    assert r.name == "unencrypted.xp3"


def test_plain_game_still_uses_patch_xp3(tmp_path, fake_tools):
    game = tmp_path / "g"; (game / "unencrypted").mkdir(parents=True)
    (game / "unencrypted/x.ks.scn").write_bytes(b"left over")  # only a game with the DLL loads that folder
    patch = tmp_path / "patch.xp3"; patch.write_bytes(b"ours")
    r = KirikiriAdapter(load_settings()).install_patch(patch, game, False, None, None)
    assert r.name == "patch.xp3" and (game / "patch.xp3").read_bytes() == b"ours"
    assert not (game / "unencrypted.xp3").exists() and not (game / "version.dll").exists()


def test_uninstall_removes_only_ours(tmp_path, fake_tools):
    game = tmp_path / "g"; game.mkdir(); patch = tmp_path / "p.xp3"; patch.write_bytes(b"ours")
    a = KirikiriAdapter(load_settings()); r = a.install_patch(patch, game, True, None, None)
    assert r.dll_installed and r.name == "unencrypted.xp3"
    (game / "unencrypted.xp3").write_bytes(b"changed by user")
    a.uninstall_patch(game, r.name, r.sha256, r.dll_installed)
    assert (game / "unencrypted.xp3").exists() and not (game / "version.dll").exists()


def test_a_dll_that_was_already_there_is_never_ours(tmp_path, fake_tools):
    game = tmp_path / "g"; game.mkdir(); (game / "version.dll").write_bytes(b"bundled dll")  # identical to ours
    patch = tmp_path / "p.xp3"; patch.write_bytes(b"ours")
    a = KirikiriAdapter(load_settings()); r = a.install_patch(patch, game, True, None, None)
    assert not r.dll_installed
    a.uninstall_patch(game, r.name, r.sha256, r.dll_installed)
    assert not (game / "unencrypted.xp3").exists() and (game / "version.dll").read_bytes() == b"bundled dll"


@pytest.mark.parametrize("failing", ["unencrypted.xp3", "version.dll"])
def test_a_failed_copy_leaves_nothing_in_the_game_folder(tmp_path, fake_tools, monkeypatch, failing):
    game = tmp_path / "g"; game.mkdir(); (game / "data.xp3").write_bytes(b"game")
    patch = tmp_path / "p.xp3"; patch.write_bytes(b"ours")
    def copy(src, dst):  # e.g. a full disk: part of the file is written, then the copy fails
        dst.write_bytes(b"part")
        if dst.name == failing:
            raise OSError("no space left")
    monkeypatch.setattr("app.engines.kirikiri.adapter.shutil.copyfile", copy)
    with pytest.raises(OSError):
        KirikiriAdapter(load_settings()).install_patch(patch, game, True, None, None)
    assert [p.name for p in game.iterdir()] == ["data.xp3"]


def test_uninstall_with_nothing_on_disk_is_a_no_op(tmp_path, fake_tools):
    game = tmp_path / "g"; game.mkdir()
    a = KirikiriAdapter(load_settings())
    a.uninstall_patch(game, None, None, False)
    a.uninstall_patch(game, "patch.xp3", None, True)  # a name without a hash never matches a missing file
    a.uninstall_patch(game, "patch.xp3", "ab" * 32, True)
    assert list(game.iterdir()) == []


def test_build_patch_calls_xp3pack(tmp_path, monkeypatch, fake_tools):
    scripts = tmp_path / "build/scripts"; scripts.mkdir(parents=True)
    def fake_run(settings, name, args, cwd=None):
        assert name == "Xp3Pack.exe" and args == [str(scripts)]; scripts.with_suffix(".xp3").write_bytes(b"XP3")
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool", fake_run)
    out = KirikiriAdapter(load_settings()).build_patch(scripts, tmp_path / "build", tmp_path)
    assert out == tmp_path / "build/patch.xp3" and out.read_bytes() == b"XP3"
    assert not scripts.with_suffix(".xp3").exists()


def test_a_hung_tool_fails_like_a_failed_one(tmp_path, monkeypatch, fake_tools):
    scripts = tmp_path / "build/scripts"; scripts.mkdir(parents=True)
    timeouts = []
    def hangs(cmd, **kwargs):
        timeouts.append(kwargs["timeout"])
        raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])
    monkeypatch.setattr("app.core.tools.subprocess.run", hangs)
    with pytest.raises(RuntimeError, match="Xp3Pack.exe timed out after 600 s"):
        KirikiriAdapter(load_settings()).build_patch(scripts, tmp_path / "build", tmp_path)
    assert timeouts == [600]


def test_build_patch_without_output_reports_tool_output(tmp_path, monkeypatch, fake_tools):
    scripts = tmp_path / "build/scripts"; scripts.mkdir(parents=True)
    scripts.with_suffix(".xp3").write_bytes(b"from an earlier run")  # must not pass for this run's output
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool",
                        lambda s, n, a, cwd=None: subprocess.CompletedProcess(a, 0, "packed 0 files", "no input"))
    with pytest.raises(RuntimeError, match="packed 0 files.*no input"):
        KirikiriAdapter(load_settings()).build_patch(scripts, tmp_path / "build", tmp_path)


def _xor_game(tmp_path, key=0x76, names=("story.ks",)):
    """A game like Daunya-san: data.xp3 keeps its entry names but XORs every script byte with one key."""
    from tests.helpers.xp3 import write_xp3

    game = tmp_path / "g"; game.mkdir(parents=True)
    script = "[Talk name=莉愛]\n本文\n".encode("utf-16")
    write_xp3(game / "data.xp3", {n: bytes(b ^ key for b in script) for n in names})
    return game


def test_an_xor_game_installs_patch_xp3_beside_the_dll(tmp_path, fake_tools):
    game = _xor_game(tmp_path)
    patch = tmp_path / "patch.xp3"; patch.write_bytes(b"ours")
    r = KirikiriAdapter(load_settings()).install_patch(patch, game, True, None, None)
    assert r.name == "patch.xp3" and r.dll_installed
    assert (game / "patch.xp3").read_bytes() == b"ours" and (game / "version.dll").exists()
    assert not (game / "unencrypted.xp3").exists()


def test_an_xor_game_replaces_our_old_unencrypted_xp3_with_patch_xp3(tmp_path, fake_tools):
    game = _xor_game(tmp_path)
    patch = tmp_path / "patch.xp3"; patch.write_bytes(b"ours")
    old = game / "unencrypted.xp3"; old.write_bytes(b"ours")
    import hashlib
    r = KirikiriAdapter(load_settings()).install_patch(patch, game, True, "unencrypted.xp3", hashlib.sha256(b"ours").hexdigest())
    assert r.name == "patch.xp3" and (game / "patch.xp3").exists() and not old.exists()


def test_an_xor_game_never_overwrites_a_patch_xp3_that_is_not_ours(tmp_path, fake_tools):
    game = _xor_game(tmp_path)
    (game / "patch.xp3").write_bytes(b"copied by hand")
    patch = tmp_path / "patch.xp3"; patch.write_bytes(b"ours")
    r = KirikiriAdapter(load_settings()).install_patch(patch, game, True, None, None)
    assert r.name == "patch2.xp3" and (game / "patch.xp3").read_bytes() == b"copied by hand"


def test_a_game_whose_scripts_read_plain_or_hide_their_names_keeps_unencrypted_xp3(tmp_path, fake_tools):
    from tests.helpers.xp3 import write_xp3

    plain = _xor_game(tmp_path / "plain", key=0)
    hidden = tmp_path / "hidden" / "g"; hidden.mkdir(parents=True)
    write_xp3(hidden / "data.xp3", {"0123456789abcdef0123456789abcdef": bytes(b ^ 0x76 for b in "本文".encode("utf-16"))})
    patch = tmp_path / "patch.xp3"; patch.write_bytes(b"ours")
    for game in (plain, hidden):
        assert KirikiriAdapter(load_settings()).install_patch(patch, game, True, None, None).name == "unencrypted.xp3"


def test_our_installed_patch_does_not_change_the_route(tmp_path, fake_tools):
    import hashlib

    from tests.helpers.xp3 import write_xp3

    game = _xor_game(tmp_path, names=())  # data.xp3 holds no script; zscenario.xp3 sorts after unencrypted.xp3
    write_xp3(game / "zscenario.xp3", {"story.ks": bytes(b ^ 0x76 for b in "本文".encode("utf-16"))})
    patch = tmp_path / "patch.xp3"
    write_xp3(patch, {"story.ks": "本文".encode("utf-16")})  # plain scripts, as our builds are
    shutil.copyfile(patch, game / "unencrypted.xp3")  # what an install before this route wrote
    sha = hashlib.sha256(patch.read_bytes()).hexdigest()
    r = KirikiriAdapter(load_settings()).install_patch(patch, game, True, "unencrypted.xp3", sha)
    assert r.name == "patch.xp3" and not (game / "unencrypted.xp3").exists()
