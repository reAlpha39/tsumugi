import hashlib
import zlib
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.core.tools import ToolMissing, tool_path
from app.engines import detect
from app.engines.base import EncryptedArchive, ImportFailed, NeedsEncryptionAnswer, promote_source
from app.engines.kirikiri.adapter import KirikiriAdapter
from app.engines.kirikiri.scn import entry_hash, to_kag
from tests.fakes import fake_scn
from tests.fixtures import SAMPLE_CONFIG, SAMPLE_KS, ks_bytes
from tests.helpers.xp3 import write_xp3


@pytest.fixture(autouse=True)
def no_vntextpatch(monkeypatch):
    monkeypatch.setattr("app.engines.kirikiri.scn.run_tool", lambda *args, **kwargs: pytest.fail("VNTextPatch ran"))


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


def test_a_ks_with_no_kag_is_a_data_file_and_is_skipped(tmp_path):
    # Ousama Renai: scenario/立ち絵情報.ks is a TJS array, not a KAG script. It must not fail the whole import,
    # and it is dropped like a system script, not reported as an unreadable scene.
    data = "(const) [\r\n void,\r\n 1540\r\n ]\r\n"
    g = game(tmp_path, {"scenario/立ち絵情報.ks": ks_bytes(data, "utf-16"),
                        "scenario/first.ks": ks_bytes(SAMPLE_KS, "cp932")})
    res = KirikiriAdapter(load_settings()).import_scripts(
        g, None, tmp_path / "w", SAMPLE_CONFIG.to_dict(), frozenset(), None
    )
    assert [f.relative_path for f in res.files] == ["scenario/first.ks"]
    assert res.unreadable == []


def test_no_scripts_message(tmp_path):
    g = game(tmp_path, {"bg.png": b"x"})
    with pytest.raises(ImportFailed) as e:
        KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset(), None)
    assert e.value.reason == "no .ks or .scn scripts found"


SCN_ENTRIES = [{"message": "　花[はな]が\r\n舞う"}, {"name": "少女", "message": "「え？」"}]
SCN_MESSAGES = [
    (0, "narration", None, to_kag("　花[はな]が\r\n舞う"), entry_hash(None, "　花[はな]が\r\n舞う")),
    (1, "dialogue", "少女", "「え？」", entry_hash("少女", "「え？」")),
]


def messages(f):
    return [(m.ordinal, m.line_type, m.speaker_raw, m.source_raw, m.source_hash) for m in f.messages]


def import_with(tmp_path, g, ext=None, encrypted=None):
    return KirikiriAdapter(load_settings()).import_scripts(g, ext, tmp_path / "w", {}, frozenset(), encrypted)


def scn_folder(tmp_path, files):
    ext = tmp_path / "ext"
    for rel, data in files.items():
        (ext / rel).parent.mkdir(parents=True, exist_ok=True); (ext / rel).write_bytes(data)
    return ext


def test_import_scn_from_folder(tmp_path):
    g = game(tmp_path, {"bg.png": b"x"})
    ext = scn_folder(tmp_path, {"a.ks.scn": fake_scn(SCN_ENTRIES), "first.ks": ks_bytes("あ[p]", "utf-16")})
    res = import_with(tmp_path, g, ext)
    (f,) = res.files  # first.ks is a system script: not imported
    assert f.relative_path == "a.ks.scn" and messages(f) == SCN_MESSAGES
    assert f.source_sha256 == hashlib.sha256(fake_scn(SCN_ENTRIES)).hexdigest()
    stage = tmp_path / "w/source.new"
    assert sorted(p.name for p in stage.rglob("*")) == ["a.ks.scn"]  # no sidecar, no temp folder
    assert (stage / "a.ks.scn").read_bytes() == fake_scn(SCN_ENTRIES)


def test_import_scn_from_plain_archive(tmp_path):
    g = game(tmp_path, {"scenario/a.ks.scn": fake_scn(SCN_ENTRIES), "system.ks": bytes(range(256)) * 4, "bg.png": b"x"})
    res = import_with(tmp_path, g)
    (f,) = res.files
    assert f.relative_path == "scenario/a.ks.scn" and messages(f) == SCN_MESSAGES
    assert not res.needs_unencrypted_dll  # the .scn is plain, and the .ks system script is not looked at
    assert (tmp_path / "w/source.new/scenario/a.ks.scn").is_file()


def test_encrypted_scn_in_the_archive_sets_flag(tmp_path):  # JK Trouble: names in the clear, every file encrypted
    encrypted = bytes(b ^ 0x23 for b in fake_scn(SCN_ENTRIES))
    g = game(tmp_path, {"main/system.ks": bytes(range(256)) * 4, "scn/a.txt.scn": encrypted})
    ext = scn_folder(tmp_path, {"a.txt.scn": fake_scn(SCN_ENTRIES)})
    res = import_with(tmp_path, g, ext)
    assert res.needs_unencrypted_dll and messages(res.files[0]) == SCN_MESSAGES


@pytest.mark.parametrize("wrap", [lambda d: d, lambda d: b"mdf\0" + len(d).to_bytes(4, "little") + zlib.compress(d)])
def test_plain_scn_in_the_archive_beside_a_folder_sets_no_flag(tmp_path, wrap):
    g = game(tmp_path, {"scn/a.txt.scn": wrap(fake_scn(SCN_ENTRIES))})
    ext = scn_folder(tmp_path, {"a.txt.scn": fake_scn(SCN_ENTRIES)})
    assert not import_with(tmp_path, g, ext).needs_unencrypted_dll


def test_hidden_names_with_dump_folder_imports_scn(tmp_path):
    g = game(tmp_path, {chr(0x5000 + i): bytes(range(256)) * 4 for i in range(3)})
    ext = scn_folder(tmp_path, {"scenario/a.ks.scn": fake_scn(SCN_ENTRIES)})
    res = import_with(tmp_path, g, ext)
    assert res.needs_unencrypted_dll and [f.relative_path for f in res.files] == ["scenario/a.ks.scn"]


def test_scn_files_in_several_folders_are_imported_together(tmp_path):
    g = game(tmp_path, {"bg.png": b"x"})
    ext = scn_folder(tmp_path, {"x/b.ks.scn": fake_scn([{"message": "B"}]), "y/a.ks.scn": fake_scn(SCN_ENTRIES)})
    res = import_with(tmp_path, g, ext)
    assert [f.relative_path for f in res.files] == ["x/b.ks.scn", "y/a.ks.scn"]
    assert [len(f.messages) for f in res.files] == [1, 2]
    assert (tmp_path / "w/source.new/x/b.ks.scn").is_file() and (tmp_path / "w/source.new/y/a.ks.scn").is_file()


def test_scn_without_strings_is_skipped(tmp_path):
    g = game(tmp_path, {"bg.png": b"x"})
    ext = scn_folder(tmp_path, {"a.ks.scn": fake_scn(SCN_ENTRIES), "empty.ks.scn": fake_scn([])})
    res = import_with(tmp_path, g, ext)
    assert [f.relative_path for f in res.files] == ["a.ks.scn"] and res.unreadable == []
    assert (tmp_path / "w/source.new/empty.ks.scn").is_file()  # staged all the same


def test_an_unreadable_scn_is_named_and_the_others_are_imported(tmp_path, caplog):
    good = fake_scn(SCN_ENTRIES)
    g = game(tmp_path, {"bg.png": b"x"})
    ext = scn_folder(tmp_path, {"a.ks.scn": good, "b.ks.scn": good[:-20], "c.ks.scn": good})
    res = import_with(tmp_path, g, ext)
    assert [f.relative_path for f in res.files] == ["a.ks.scn", "c.ks.scn"] and res.unreadable == ["b.ks.scn"]
    assert "b.ks.scn: " in caplog.text and not (tmp_path / "w/source.new/b.ks.scn").exists()


def test_no_readable_scn_fails_the_import(tmp_path):
    ext = scn_folder(tmp_path, {"a.ks.scn": b"PSB\0junk", "b.ks.scn": b"junk"})
    with pytest.raises(ImportFailed, match="none of the 2 .scn scripts gave any text. a.ks.scn: "):
        import_with(tmp_path, game(tmp_path, {"bg.png": b"x"}), ext)
    assert not (tmp_path / "w/source.new").exists()


def test_scn_scripts_without_any_text_fail_the_import(tmp_path):
    ext = scn_folder(tmp_path, {"empty.ks.scn": fake_scn([])})
    with pytest.raises(ImportFailed, match="the .scn scripts hold no text"):
        import_with(tmp_path, game(tmp_path, {"bg.png": b"x"}), ext)


def test_later_archive_wins_for_scn(tmp_path):
    g = game(tmp_path, {"a.ks.scn": fake_scn([{"message": "data"}])})
    write_xp3(g / "patch.xp3", {"a.ks.scn": fake_scn([{"message": "patch"}])})
    res = import_with(tmp_path, g)
    assert [m.source_raw for m in res.files[0].messages] == ["patch"]


def test_scn_duplicate_basename_fails(tmp_path):
    g = game(tmp_path, {"a/x.ks.scn": fake_scn(SCN_ENTRIES), "b/x.ks.scn": fake_scn(SCN_ENTRIES)})
    with pytest.raises(ImportFailed, match="duplicate script name"):
        import_with(tmp_path, g)
    ext = scn_folder(tmp_path, {"a/s.ks.scn": fake_scn(SCN_ENTRIES), "b/s.ks.scn": fake_scn(SCN_ENTRIES)})
    with pytest.raises(ImportFailed, match="duplicate script name: s.ks.scn"):
        import_with(tmp_path, game(tmp_path, {"bg.png": b"x"}), ext)


def test_duplicate_ks_basename_in_folder_fails(tmp_path):
    ext = scn_folder(tmp_path, {"a/x.ks": ks_bytes("あ[p]", "utf-16"), "b/x.ks": ks_bytes("い[p]", "utf-16")})
    with pytest.raises(ImportFailed, match="duplicate script name: x.ks"):
        import_with(tmp_path, game(tmp_path, {"bg.png": b"x"}), ext)


def test_duplicate_names_in_an_archive_do_not_block_a_folder_import(tmp_path):
    # 新妻特捜パトレイザー: data.xp3 holds system2/config.ks and image/system2/config.ks; the scripts come from dump\
    g = game(tmp_path, {"system2/config.ks": ks_bytes("あ[p]", "utf-16"), "image/system2/config.ks": ks_bytes("い[p]", "utf-16")})
    ext = scn_folder(tmp_path, {"first.ks": ks_bytes("う[p]", "utf-16")})
    assert [f.relative_path for f in import_with(tmp_path, g, ext).files] == ["first.ks"]


def test_duplicate_system_ks_names_are_dropped_before_the_check(tmp_path):  # spec 2.3: .scn wins
    ks = {"a/x.ks": ks_bytes("あ[p]", "utf-16"), "b/x.ks": ks_bytes("い[p]", "utf-16")}
    ext = scn_folder(tmp_path, {**ks, "c/s.ks.scn": fake_scn(SCN_ENTRIES)})
    assert [f.relative_path for f in import_with(tmp_path, game(tmp_path, {"bg.png": b"x"}), ext).files] == ["c/s.ks.scn"]
    (tmp_path / "packed").mkdir()
    g = game(tmp_path / "packed", {**ks, "c/s.ks.scn": fake_scn(SCN_ENTRIES)})
    assert [f.relative_path for f in import_with(tmp_path, g).files] == ["c/s.ks.scn"]


def test_ks_without_messages_is_skipped_and_ignores_duplicate_basename(tmp_path):
    g = game(
        tmp_path,
        {
            "image/system2/config.ks": ks_bytes("; comment only\r\n", "cp932"),
            "system2/config.ks": ks_bytes("[macro name=m][endmacro]\r\n", "cp932"),
            "scenario/first.ks": ks_bytes("あ[p]\r\n", "cp932"),
        },
    )
    res = import_with(tmp_path, g)
    assert [f.relative_path for f in res.files] == ["scenario/first.ks"]
    assert not list((tmp_path / "w/source.new").rglob("config.ks"))


def test_folder_import_ignores_duplicate_basenames_in_archive(tmp_path):
    g = game(tmp_path, {"a/x.ks": ks_bytes("あ[p]", "utf-16"), "b/x.ks": ks_bytes("い[p]", "utf-16")})
    ext = tmp_path / "ext"
    (ext / "scenario").mkdir(parents=True)
    (ext / "scenario/first.ks").write_bytes(ks_bytes("う[p]", "utf-16"))
    res = import_with(tmp_path, g, ext)
    assert [f.relative_path for f in res.files] == ["scenario/first.ks"]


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


def test_public_archive_order():
    from app.engines.kirikiri import adapter

    names = ["patch10.xp3", "voice.xp3", "data.xp3", "patch2.xp3"]
    assert [path.name for path in sorted(map(Path, names), key=adapter.archive_order)] == [
        "data.xp3", "voice.xp3", "patch2.xp3", "patch10.xp3"
    ]

@pytest.mark.parametrize(('count', 'boundary', 'expected'), [(10, '', True), (10, '[p]', False), (9, '', False)])
def test_first_import_detects_blank_line_messages(tmp_path, count, boundary, expected):
    game = tmp_path / 'game'
    game.mkdir()
    ext = tmp_path / 'ext'
    ext.mkdir()
    for i in range(count):
        (ext / f'{i}.ks').write_text(f'first{boundary}\n\nsecond\n\nthird\n', encoding='utf-8')
    result = KirikiriAdapter(load_settings()).import_scripts(game, ext, tmp_path / 'w', {}, frozenset(), None, first_import=True)
    assert result.parser_keys.get('blank_line_ends_message') is expected
    if expected:
        assert len(result.files[0].messages) == 3

@pytest.mark.parametrize(('per_script', 'ending', 'total'), [(30, '@jump storage=next.ks', 600), (8, '@fadeout time=500', 160)])
def test_first_import_keeps_blank_line_messages_before_a_scene_command(tmp_path, per_script, ending, total):
    game = tmp_path / 'game'
    game.mkdir()
    ext = tmp_path / 'ext'
    ext.mkdir()
    for i in range(20):
        body = '\n\n'.join(f'【澪】本文{n}' for n in range(per_script))
        (ext / f'{i}.ks').write_text(f'{body}\n{ending}\n', encoding='utf-8')
    result = KirikiriAdapter(load_settings()).import_scripts(game, ext, tmp_path / 'w', {}, frozenset(), None, first_import=True)
    assert 'boundary_tags' not in result.parser_keys
    assert sum(len(f.messages) for f in result.files) == total

@pytest.mark.parametrize(('first', 'config'), [(False, {}), (True, {'blank_line_ends_message': False})])
def test_existing_or_explicit_config_makes_no_decision(tmp_path, first, config):
    game = tmp_path / 'game'
    game.mkdir()
    ext = tmp_path / 'ext'
    ext.mkdir()
    for i in range(10):
        (ext / f'{i}.ks').write_text('one\n\ntwo\n', encoding='utf-8')
    result = KirikiriAdapter(load_settings()).import_scripts(game, ext, tmp_path / 'w', config, frozenset(), None, first_import=first)
    assert result.parser_keys == {}
    assert len(result.files[0].messages) == 1

@pytest.mark.parametrize(('text_count', 'tagged', 'expected'), [(11, 1, True), (10, 1, False), (9, 0, False)])
def test_detection_counts_text_files_and_boundary_attributes(tmp_path, text_count, tagged, expected):
    game_dir = tmp_path / 'game'
    game_dir.mkdir()
    ext = tmp_path / 'ext'
    ext.mkdir()
    for i in range(text_count):
        (ext / f'{i}.ks').write_text('text' + ('[P foo=1]' if i < tagged else '') + '\n', encoding='utf-8')
    (ext / 'nontext.ks').write_text('; comment\n@command\n*label\n[tag]\n', encoding='utf-8')
    result = KirikiriAdapter(load_settings()).import_scripts(game_dir, ext, tmp_path / 'w', {}, frozenset(), None, True)
    assert result.parser_keys.get('blank_line_ends_message') is expected


def test_scn_first_import_makes_no_blank_line_decision(tmp_path):
    g = game(tmp_path, {})
    ext = scn_folder(tmp_path, {'a.ks.scn': fake_scn(SCN_ENTRIES)})
    result = KirikiriAdapter(load_settings()).import_scripts(g, ext, tmp_path / 'w', {}, frozenset(), None, True)
    assert result.parser_keys == {} and result.parser_note is None


def _daunyasan_folder(tmp_path):
    ext = tmp_path / 'ext'
    ext.mkdir()
    names = ['莉愛', '澪', '忍']
    for i in range(16):
        body = ''.join(
            f'@Talk name={names[(i + j) % 3]} voice=V{i}{j}\n本文{i}_{j}\n@Hitret id={j}\n\n' for j in range(5)
        )
        (ext / f'{i}.ks').write_text(body, encoding='utf-8')
    return ext


def test_first_import_writes_talk_and_hitret(tmp_path):
    game_dir = tmp_path / 'game'
    game_dir.mkdir()
    ext = _daunyasan_folder(tmp_path)
    result = KirikiriAdapter(load_settings()).import_scripts(game_dir, ext, tmp_path / 'w', {}, frozenset(), None, True)
    assert result.parser_keys == {
        'boundary_tags': ['p', 'cm', 'er', 'Hitret'],
        'blank_line_ends_message': False,
        'speaker_tag': 'Talk.name',
        'speaker_tag_export': False,
    }
    messages = [m for f in result.files for m in f.messages]
    assert len(messages) == 80 and all(m.speaker_raw for m in messages)
    assert 'Hitret' in result.parser_note and 'Talk' in result.parser_note


def test_first_import_keeps_a_held_null_speaker_tag(tmp_path):
    game_dir = tmp_path / 'game'
    game_dir.mkdir()
    ext = _daunyasan_folder(tmp_path)
    result = KirikiriAdapter(load_settings()).import_scripts(
        game_dir, ext, tmp_path / 'w', {'speaker_tag': None}, frozenset(), None, True
    )
    assert 'speaker_tag' not in result.parser_keys and 'speaker_tag_export' not in result.parser_keys
    assert result.parser_keys['boundary_tags'][-1] == 'Hitret'
