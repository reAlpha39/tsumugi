from pathlib import Path

import pytest

from app.core.config import load_settings
from app.core.tools import ToolMissing, tool_path
from app.engines import detect
from app.engines.base import EncryptedArchive, ImportFailed, NeedsEncryptionAnswer, promote_source
from app.engines.kirikiri.adapter import KirikiriAdapter
from tests.fixtures import SAMPLE_CONFIG, SAMPLE_KS, ks_bytes
from tests.helpers.xp3 import write_xp3


def game(tmp_path, files, name="data.xp3"):
    g = tmp_path / "game"; g.mkdir(exist_ok=True); (g / "game.exe").write_bytes(b"MZ")
    write_xp3(g / name, files); return g


def junk_game(tmp_path):
    g = tmp_path / "game"; g.mkdir(); (g / "game.exe").write_bytes(b"MZ"); (g / "data.xp3").write_bytes(b"junk" * 20)
    return g


def test_import_plain_archive(tmp_path):
    g = game(tmp_path, {"scenario/first.ks": ks_bytes(SAMPLE_KS, "cp932"), "bg.png": b"x"})
    assert isinstance(detect(load_settings(), g), KirikiriAdapter)
    res = KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", SAMPLE_CONFIG.to_dict(), frozenset(), None)
    (f,) = res.files
    assert f.relative_path == "scenario/first.ks" and len(f.messages) == 7 and not res.needs_unencrypted_dll
    assert (tmp_path / "w/source.new/scenario/first.ks").read_bytes() == ks_bytes(SAMPLE_KS, "cp932")
    assert not (tmp_path / "w/source").exists()  # staged only
    promote_source(tmp_path / "w")
    assert (tmp_path / "w/source/scenario/first.ks").exists() and not (tmp_path / "w/source.new").exists()


def test_encrypted_without_folder_raises(tmp_path):
    g = game(tmp_path, {"scenario/first.ks": bytes(range(256)) * 4})
    with pytest.raises(EncryptedArchive):
        KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset(), None)


def test_encrypted_with_folder_sets_flag(tmp_path):
    g = game(tmp_path, {"scenario/first.ks": bytes(range(256)) * 4})
    ext = tmp_path / "ext/scenario"; ext.mkdir(parents=True); (ext / "first.ks").write_bytes(ks_bytes(SAMPLE_KS, "utf-16"))
    res = KirikiriAdapter(load_settings()).import_scripts(g, tmp_path / "ext", tmp_path / "w", {}, frozenset(), None)
    assert res.needs_unencrypted_dll and len(res.files) == 1


def test_hidden_entry_names_count_as_encrypted(tmp_path):  # D.C.5: entries named 倀, 倁, ... (U+5000 + n)
    hidden = {chr(0x5000 + i): ks_bytes(SAMPLE_KS, "cp932") for i in range(3)}
    g = game(tmp_path, {**hidden, "startup.tjs": b"x"})
    with pytest.raises(EncryptedArchive):
        KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset(), None)
    ext = tmp_path / "ext/scenario"; ext.mkdir(parents=True); (ext / "first.ks").write_bytes(ks_bytes(SAMPLE_KS, "utf-16"))
    res = KirikiriAdapter(load_settings()).import_scripts(g, tmp_path / "ext", tmp_path / "w", {}, frozenset(), None)
    assert res.needs_unencrypted_dll and len(res.files) == 1


def test_unparseable_index_needs_answer(tmp_path):
    g = junk_game(tmp_path)
    with pytest.raises(NeedsEncryptionAnswer):
        KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset(), None)


def test_unparseable_index_answered_encrypted_uses_folder(tmp_path):
    g = junk_game(tmp_path)
    with pytest.raises(EncryptedArchive):
        KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset(), True)
    ext = tmp_path / "ext"; ext.mkdir(); (ext / "first.ks").write_bytes(ks_bytes("あ[p]", "utf-16"))
    res = KirikiriAdapter(load_settings()).import_scripts(g, ext, tmp_path / "w", {}, frozenset(), True)
    assert res.needs_unencrypted_dll and len(res.files) == 1


def test_unparseable_index_answered_plain_fails(tmp_path):
    g = junk_game(tmp_path)
    with pytest.raises(ImportFailed, match=r"data\.xp3"):
        KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset(), False)


def test_patch_precedence_and_own_patch_excluded(tmp_path):  # Review Focus 3
    g = game(tmp_path, {"scenario/first.ks": ks_bytes("あ[p]\r\n", "utf-16")})
    write_xp3(g / "patch.xp3", {"first.ks": ks_bytes("い[p]\r\n", "utf-16")})
    write_xp3(g / "patch2.xp3", {"first.ks": ks_bytes("Ours[p]\r\n", "utf-16")})
    res = KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset({"patch2.xp3"}), None)
    assert res.files[0].messages[0].source_raw == "い"


def test_archive_order_data_others_then_numbered_patches(tmp_path):
    g = game(tmp_path, {"first.ks": ks_bytes("data[p]\r\n", "utf-16")})
    write_xp3(g / "patch10.xp3", {"first.ks": ks_bytes("ten[p]\r\n", "utf-16")})
    write_xp3(g / "patch2.xp3", {"first.ks": ks_bytes("two[p]\r\n", "utf-16")})
    write_xp3(g / "voice.xp3", {"first.ks": ks_bytes("voice[p]\r\n", "utf-16")})
    res = KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset(), None)
    assert res.files[0].messages[0].source_raw == "ten"


def test_duplicate_basename_fails(tmp_path):
    g = game(tmp_path, {"a/x.ks": ks_bytes("あ[p]", "utf-16"), "b/x.ks": ks_bytes("い[p]", "utf-16")})
    with pytest.raises(ImportFailed, match="duplicate script name"):
        KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset(), None)


def test_scrambled_script_descrambled(tmp_path, monkeypatch):
    g = game(tmp_path, {"first.ks": b"\xfe\xfe\x01" + b"\x00" * 10})
    def fake_run(settings, name, args, cwd=None):
        assert name == "KirikiriDescrambler.exe"; Path(args[0]).write_bytes(ks_bytes("あ[p]", "utf-16"))
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool", fake_run)
    res = KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset(), None)
    assert res.files[0].messages[0].source_raw == "あ"


def test_parse_error_reports_file_and_line(tmp_path):
    g = game(tmp_path, {"first.ks": ks_bytes("あ\r\nい[voice\r\n", "utf-16")})
    with pytest.raises(ImportFailed) as e:
        KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset(), None)
    assert e.value.relative_path == "first.ks" and e.value.line_no == 2


def test_scn_only_not_supported(tmp_path):
    g = game(tmp_path, {"scenario/first.scn": b"PSB\x00", "bg.png": b"x"})
    with pytest.raises(ImportFailed, match=r"\.scn not supported in v1"):
        KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset(), None)


@pytest.mark.parametrize("name", ["../evil.ks", "a/../../evil.ks", "/evil.ks", "C:/evil.ks", "a//b.ks", "./x.ks", "a/./b.ks"])
def test_malicious_entry_name_rejected(tmp_path, name):
    g = game(tmp_path, {name: ks_bytes("あ[p]", "utf-16")})
    with pytest.raises(ImportFailed, match="unsafe"):
        KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset(), None)
    assert not list(tmp_path.rglob("evil.ks"))
    assert not (tmp_path / "w/source.new").exists()  # a failed import removes its staging folder


def test_failed_import_leaves_source_untouched(tmp_path):
    w = tmp_path / "w"; (w / "source").mkdir(parents=True); (w / "source/old.ks").write_text("keep")
    g = game(tmp_path, {"first.ks": ks_bytes("あ\r\nい[voice\r\n", "utf-16")})
    with pytest.raises(ImportFailed):
        KirikiriAdapter(load_settings()).import_scripts(g, None, w, {}, frozenset(), None)
    assert (w / "source/old.ks").read_text() == "keep"


def test_import_clears_leftover_staging_and_promote_replaces_source(tmp_path):
    w = tmp_path / "w"; (w / "source.new").mkdir(parents=True); (w / "source.new/stale.ks").write_text("x")
    (w / "source").mkdir(); (w / "source/old.ks").write_text("old")
    g = game(tmp_path, {"first.ks": ks_bytes("あ[p]\r\n", "utf-16")})
    KirikiriAdapter(load_settings()).import_scripts(g, None, w, {}, frozenset(), None)
    assert not (w / "source.new/stale.ks").exists()
    promote_source(w)
    assert sorted(p.name for p in (w / "source").iterdir()) == ["first.ks"]
    assert not (w / "source.new").exists() and not (w / "source.old").exists()


def test_detect_needs_xp3_and_exe(tmp_path):
    g = tmp_path / "g"; g.mkdir(); (g / "game.exe").write_bytes(b"MZ")
    assert detect(load_settings(), g) is None


def test_tool_path_missing(tmp_path):
    s = load_settings().model_copy(update={"tool_dir": tmp_path})
    with pytest.raises(ToolMissing, match=r"Nope\.exe not found"):
        tool_path(s, "Nope.exe")
