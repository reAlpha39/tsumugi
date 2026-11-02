"""The Yu-ris import path: scripts out of a YPF archive, one VNTextPatch call per file."""

import hashlib
import json
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.base import ImportFailed
from app.engines.kirikiri import scn
from app.engines.yuris.adapter import YurisAdapter
from tests.fakes import fake_vntextpatch, fake_ybn
from tests.helpers.ypf import build_ypf

YSC = b"YSCM" + b"\x00" * 8  # the command list every scenario needs beside it
ENTRIES = [{"message": "こんにちは"}, {"name": "少女", "message": "「え？」"}]

pytestmark = pytest.mark.usefixtures("vntextpatch")  # the fake VNTextPatch, as the `.scn` tests use


def adapter():
    return YurisAdapter(load_settings())


def game(tmp_path, files, *, name="data.ypf", subfolder="pac"):
    g = tmp_path / "game"
    (g / subfolder).mkdir(parents=True, exist_ok=True)
    (g / "game.exe").write_bytes(b"MZ")
    build_ypf(g / subfolder / name, files)
    return g


def import_game(g, tmp_path, extracted=None, excluded=frozenset()):
    return adapter().import_scripts(g, extracted, tmp_path / "w", {}, excluded, None)


def test_identify_finds_an_archive_in_a_subfolder(tmp_path):
    assert adapter().identify(game(tmp_path, {"ysbin/yst00001.ybn": fake_ybn(ENTRIES)}))


def test_identify_needs_an_archive(tmp_path):
    g = tmp_path / "g"
    g.mkdir()
    (g / "game.exe").write_bytes(b"MZ")
    assert not adapter().identify(g)


def test_identify_rejects_a_ypf_that_is_not_a_ypf(tmp_path):
    g = tmp_path / "g"
    (g / "pac").mkdir(parents=True)
    (g / "game.exe").write_bytes(b"MZ")
    (g / "pac" / "data.ypf").write_bytes(b"not an archive" * 8)
    assert not adapter().identify(g)


def test_identify_needs_an_exe(tmp_path):
    g = tmp_path / "g"
    (g / "pac").mkdir(parents=True)
    build_ypf(g / "pac" / "data.ypf", {"ysbin/yst00001.ybn": fake_ybn(ENTRIES)})
    assert not adapter().identify(g)


def test_imports_each_script_with_its_sidecar(tmp_path):
    g = game(tmp_path, {
        "ysbin/ysc.ybn": YSC,
        "ysbin/yst00001.ybn": fake_ybn(ENTRIES),
        "ysbin/yst00002.ybn": fake_ybn([{"message": "二"}]),
        "ysbin/yst_list.ybn": YSC,
    })
    res = import_game(g, tmp_path)
    # The 7 engine files are not story: only the scenarios are imported, and only ysc is staged.
    assert [f.relative_path for f in res.files] == ["ysbin/yst00001.ybn", "ysbin/yst00002.ybn"]
    assert [len(f.messages) for f in res.files] == [2, 1]
    assert res.files[0].source_sha256 == hashlib.sha256(fake_ybn(ENTRIES)).hexdigest()
    assert not res.needs_unencrypted_dll and res.blank_lines is None
    stage = tmp_path / "w/source.new"
    assert json.loads((stage / "ysbin/yst00001.ybn.json").read_text("utf-8")) == ENTRIES
    assert (stage / "ysbin/ysc.ybn").read_bytes() == YSC
    assert not (stage / "ysbin/yst_list.ybn").exists()


def test_the_speaker_is_the_json_name_field(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn(ENTRIES)})
    (f,) = import_game(g, tmp_path).files
    narration, dialogue = f.messages
    assert (narration.ordinal, narration.line_type, narration.speaker_raw, narration.source_raw) == (
        0, "narration", None, "こんにちは")
    assert (dialogue.ordinal, dialogue.line_type, dialogue.speaker_raw, dialogue.source_raw) == (
        1, "dialogue", "少女", "「え？」")


def test_a_script_with_no_messages_is_empty_not_an_error(tmp_path):
    """108 of the test game's 188 scenarios hold no WORD command: menus and config, not story."""
    g = game(tmp_path, {
        "ysbin/ysc.ybn": YSC,
        "ysbin/yst00001.ybn": fake_ybn(ENTRIES),
        "ysbin/yst00002.ybn": fake_ybn([]),
    })
    res = import_game(g, tmp_path)
    assert [f.relative_path for f in res.files] == ["ysbin/yst00001.ybn", "ysbin/yst00002.ybn"]
    assert [len(f.messages) for f in res.files] == [2, 0]
    assert res.unreadable == []  # parsed with zero lines is empty, not unreadable
    stage = tmp_path / "w/source.new"
    assert (stage / "ysbin/yst00002.ybn").is_file()  # the scene is kept
    assert not (stage / "ysbin/yst00002.ybn.json").exists()  # VNTextPatch wrote no JSON for it


def test_entry_names_are_staged_with_forward_slashes(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn(ENTRIES)})
    (f,) = import_game(g, tmp_path).files
    assert f.relative_path == "ysbin/yst00001.ybn"
    stage = tmp_path / "w/source.new"
    assert (stage / "ysbin/yst00001.ybn").is_file()
    assert not [p for p in stage.rglob("*") if "\\" in p.name]


def test_a_name_in_two_archives_is_taken_from_the_later_one(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn([{"message": "data"}])})
    build_ypf(g / "pac" / "update1.ypf", {"ysbin/yst00001.ybn": fake_ybn([{"message": "update"}])})
    res = import_game(g, tmp_path)
    (f,) = res.files
    assert [m.source_raw for m in f.messages] == ["update"]


def test_update_wins_over_a_later_alphabetical_archive(tmp_path):
    """The engine loads updateN last, so a name in `zz.ypf` too must come from `update1.ypf`."""
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn([{"message": "data"}])})
    build_ypf(g / "pac" / "update1.ypf", {"ysbin/yst00001.ybn": fake_ybn([{"message": "update"}])})
    build_ypf(g / "pac" / "zz.ypf", {"ysbin/yst00001.ybn": fake_ybn([{"message": "zz"}])})
    (f,) = import_game(g, tmp_path).files
    assert [m.source_raw for m in f.messages] == ["update"]


def test_an_archive_after_data_wins(tmp_path):
    """`data.ypf` is loaded first, so anything else overrides it, alphabetically."""
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn([{"message": "data"}])})
    build_ypf(g / "pac" / "zz.ypf", {"ysbin/yst00001.ybn": fake_ybn([{"message": "zz"}])})
    (f,) = import_game(g, tmp_path).files
    assert [m.source_raw for m in f.messages] == ["zz"]


def test_an_unreadable_script_is_skipped_and_reported(tmp_path):
    """VNTextPatch exits 0 with no JSON when it cannot read a script, so one unreadable file out of 194 must not
    cost the whole import: the rest import and the skipped one is named in `unreadable`."""
    g = game(tmp_path, {
        "ysbin/ysc.ybn": YSC,
        "ysbin/yst00001.ybn": fake_ybn(ENTRIES),
        "ysbin/yst00002.ybn": fake_ybn(ENTRIES)[:16],  # the magic, then a cut-off JSON
        "ysbin/yst00003.ybn": fake_ybn([{"message": "三"}]),
    })
    res = import_game(g, tmp_path)
    assert [f.relative_path for f in res.files] == ["ysbin/yst00001.ybn", "ysbin/yst00003.ybn"]
    assert [len(f.messages) for f in res.files] == [2, 1]
    assert res.unreadable == ["ysbin/yst00002.ybn"]
    assert not (tmp_path / "w/source.new/ysbin/yst00002.ybn").exists()  # nothing half-imported is left behind


def test_a_bad_command_list_fails_on_the_first_script(tmp_path):
    """A truncated `ysc.ybn` makes every script unreadable; the import must say so rather than import 0 lines."""
    g = game(tmp_path, {
        "ysbin/ysc.ybn": YSC[:2],
        "ysbin/yst00001.ybn": fake_ybn(ENTRIES),
        "ysbin/yst00002.ybn": fake_ybn(ENTRIES),
    })
    with pytest.raises(ImportFailed, match=r"yst00001\.ybn.*no script could be read") as e:
        import_game(g, tmp_path)
    assert "Unable to read beyond the end of the stream. (ysc.ybn)" in e.value.reason
    assert "ysc.ybn" in e.value.reason  # the command list is named as the likely cause
    assert not (tmp_path / "w/source.new").exists()


def test_a_json_entry_with_no_message_is_a_named_failure(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn([{"name": "少女"}])})
    with pytest.raises(ImportFailed, match=r"yst00001\.ybn.*no message") as e:
        import_game(g, tmp_path)
    assert e.value.line_no == 0
    assert not (tmp_path / "w/source.new").exists()


@pytest.mark.parametrize("excluded", ["pac/update1.ypf", "update1.ypf", "PAC/UPDATE1.YPF"])
def test_an_excluded_archive_is_not_read(tmp_path, excluded):
    """The project's own installed patch must not be re-imported as the game's script. `install_patch` records
    `pac/update1.ypf`, a relative path, so a comparison of bare basenames is what has to match it."""
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn([{"message": "data"}])})
    build_ypf(g / "pac" / "update1.ypf", {"ysbin/yst00001.ybn": fake_ybn([{"message": "ours"}])})
    res = import_game(g, tmp_path, excluded=frozenset({excluded}))
    (f,) = res.files
    assert [m.source_raw for m in f.messages] == ["data"]
    manifest = json.loads((tmp_path / "w/source.new/archives.json").read_text(encoding="utf-8"))
    assert not [a for a in manifest["archives"] if a.endswith("update1.ypf")]  # not the patch's own source


def test_an_archive_without_scripts_is_skipped(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn(ENTRIES)})
    build_ypf(g / "pac" / "cg.ypf", {"ycg/001.ycg": b"\x00" * 64})
    (f,) = import_game(g, tmp_path).files
    assert len(f.messages) == 2


@pytest.mark.parametrize("name", ["../evil.ybn", "a/../../evil.ybn", "/evil.ybn", "C:/evil.ybn",
                                  "a//b.ybn", "./x.ybn"])
def test_an_unsafe_entry_name_is_rejected(tmp_path, name):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, name: fake_ybn(ENTRIES)})
    with pytest.raises(ImportFailed, match="unsafe"):
        import_game(g, tmp_path)
    assert not (tmp_path / "w/source.new").exists()


def test_vntextpatch_runs_once_per_script_with_ysc_beside_it(tmp_path, monkeypatch):
    """ysc.ybn is the command list VNTextPatch reads from the script's own folder, and a batch call reports one
    total, so an empty script cannot be told from an unreadable one."""
    calls = []

    def recording(settings, name, args, cwd=None):
        calls.append(sorted(p.name for p in Path(args[1]).iterdir()))
        return fake_vntextpatch(settings, name, args, cwd)

    monkeypatch.setattr(scn, "run_tool", recording)
    g = game(tmp_path, {
        "ysbin/ysc.ybn": YSC,
        "ysbin/yst00001.ybn": fake_ybn(ENTRIES),
        "ysbin/yst00002.ybn": fake_ybn([]),
    })
    assert len(import_game(g, tmp_path).files) == 2
    assert calls == [["ysc.ybn", "yst00001.ybn"], ["ysc.ybn", "yst00002.ybn"]]

def test_a_folder_of_scripts_is_imported_instead_of_the_archive(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn([{"message": "archive"}])})
    ext = tmp_path / "ext/ysbin"
    ext.mkdir(parents=True)
    (ext / "ysc.ybn").write_bytes(YSC)
    (ext / "yst00001.ybn").write_bytes(fake_ybn([{"message": "folder"}]))
    (f,) = import_game(g, tmp_path, extracted=tmp_path / "ext").files
    assert f.relative_path == "ysbin/yst00001.ybn"
    assert [m.source_raw for m in f.messages] == ["folder"]


def test_two_scripts_of_one_name_in_one_archive_cannot_both_be_imported(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "a/x.ybn": fake_ybn(ENTRIES), "b/x.ybn": fake_ybn(ENTRIES)})
    with pytest.raises(ImportFailed, match="duplicate script name: x.ybn"):
        import_game(g, tmp_path)
    assert not (tmp_path / "w/source.new").exists()


def test_a_game_without_a_command_list_is_an_import_failure(tmp_path):
    """Every scenario is read through ysc.ybn, so without it nothing can be extracted."""
    g = game(tmp_path, {"ysbin/yst00001.ybn": fake_ybn(ENTRIES)})
    with pytest.raises(ImportFailed, match=r"no ysc\.ybn"):
        import_game(g, tmp_path)


def test_a_game_without_scripts_is_an_import_failure(tmp_path):
    g = game(tmp_path, {"ycg/001.ycg": b"\x00" * 64})
    with pytest.raises(ImportFailed, match=r"no \.ybn scripts found"):
        import_game(g, tmp_path)


def test_an_unreadable_archive_is_a_named_failure(tmp_path):
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn(ENTRIES)})
    (g / "pac" / "update2.ypf").write_bytes(b"junk" * 32)
    with pytest.raises(ImportFailed, match="cannot read archive"):
        import_game(g, tmp_path)
    assert not (tmp_path / "w/source.new").exists()
