import subprocess

import pytest

from app.core.config import load_settings
from app.engines.base import ExportMessage, InstallConflict, StaleExport
from app.engines.kirikiri.adapter import KirikiriAdapter
from app.engines.kirikiri.ks_parser import decode_script, parse
from tests.fixtures import SAMPLE_CONFIG, ks_bytes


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
    assert not (game / "patch.xp3").exists()


def test_uninstall_removes_only_ours(tmp_path, fake_tools):
    game = tmp_path / "g"; game.mkdir(); patch = tmp_path / "p.xp3"; patch.write_bytes(b"ours")
    a = KirikiriAdapter(load_settings()); r = a.install_patch(patch, game, True, None, None)
    assert r.dll_installed
    (game / "patch.xp3").write_bytes(b"changed by user")
    a.uninstall_patch(game, r.name, r.sha256, r.dll_installed)
    assert (game / "patch.xp3").exists() and not (game / "version.dll").exists()


def test_a_dll_that_was_already_there_is_never_ours(tmp_path, fake_tools):
    game = tmp_path / "g"; game.mkdir(); (game / "version.dll").write_bytes(b"bundled dll")  # identical to ours
    patch = tmp_path / "p.xp3"; patch.write_bytes(b"ours")
    a = KirikiriAdapter(load_settings()); r = a.install_patch(patch, game, True, None, None)
    assert not r.dll_installed
    a.uninstall_patch(game, r.name, r.sha256, r.dll_installed)
    assert not (game / "patch.xp3").exists() and (game / "version.dll").read_bytes() == b"bundled dll"


@pytest.mark.parametrize("failing", ["patch.xp3", "version.dll"])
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
    out = KirikiriAdapter(load_settings()).build_patch(scripts, tmp_path / "build")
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
        KirikiriAdapter(load_settings()).build_patch(scripts, tmp_path / "build")
    assert timeouts == [600]


def test_build_patch_without_output_reports_tool_output(tmp_path, monkeypatch, fake_tools):
    scripts = tmp_path / "build/scripts"; scripts.mkdir(parents=True)
    scripts.with_suffix(".xp3").write_bytes(b"from an earlier run")  # must not pass for this run's output
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool",
                        lambda s, n, a, cwd=None: subprocess.CompletedProcess(a, 0, "packed 0 files", "no input"))
    with pytest.raises(RuntimeError, match="packed 0 files.*no input"):
        KirikiriAdapter(load_settings()).build_patch(scripts, tmp_path / "build")
