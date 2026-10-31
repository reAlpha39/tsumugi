import subprocess
import sys
from pathlib import Path

import pytest

from app import script_check
from app.core.config import Settings
from app.cxdec_extract import ToolRun
from app.script_check import Check, check_scripts
from tests.fakes import FAKE_SCN_MAGIC, fake_scn

FAKE = Path(__file__).parent / "fake_vntextpatch.py"
ENTRY = [{"text": "あ"}]


@pytest.fixture(autouse=True)
def fake_tools(monkeypatch):
    # the fake .scn starts with FAKE_SCN_MAGIC, which is not a real PSB magic
    monkeypatch.setattr(script_check, "PSB_MAGICS", (*script_check.PSB_MAGICS, FAKE_SCN_MAGIC[:4]))
    monkeypatch.setattr(script_check, "vntextpatch_command",
                        lambda settings, scn, js: [sys.executable, str(FAKE), "extractlocal", str(scn), str(js)])


def run(command, label, cwd):
    done = subprocess.run(command, cwd=cwd, capture_output=True, text=True)
    return ToolRun(None if done.returncode == 0 else "failed", [], None, [])


def check(tmp_path, files: dict[str, bytes], runner=run) -> tuple[Check, list[Path]]:
    src = tmp_path / "src"
    src.mkdir(exist_ok=True)
    paths = []
    for name, data in files.items():
        (src / name).write_bytes(data)
        paths.append(src / name)
    return check_scripts(Settings(tool_dir=tmp_path), paths, tmp_path / "work", runner), paths


def test_passes_readable_scn_and_ignores_data_only_scn(tmp_path):
    result, _ = check(tmp_path, {"a.ks.scn": fake_scn(ENTRY), "b.ks.scn": fake_scn(ENTRY), "list.scn": fake_scn([])})
    assert result.passed, result.reason


def test_fails_scn_without_psb_magic(tmp_path):
    result, _ = check(tmp_path, {"a.scn": b"garbage", "b.scn": fake_scn(ENTRY)})
    assert not result.passed
    assert "2 .scn, 1 start with PSB" in result.reason
    result, _ = check(tmp_path, {"a.scn": b"garbage"})
    assert "0 start with PSB" in result.reason


def test_real_psb_and_mdf_magics_reach_vntextpatch(tmp_path):
    for magic in (b"PSB\0", b"mdf\0"):
        result, _ = check(tmp_path, {"a.scn": magic + b"rest"})
        assert result.reason == "VNTextPatch read none of the 1 .scn"


def test_fails_when_vntextpatch_reads_none(tmp_path):
    result, _ = check(tmp_path, {"a.scn": fake_scn([]), "b.scn": fake_scn([])})
    assert result == Check(False, "VNTextPatch read none of the 2 .scn")


def test_fails_when_vntextpatch_fails_with_no_json(tmp_path, monkeypatch):
    monkeypatch.setattr(script_check, "vntextpatch_command", lambda s, a, b: [sys.executable, "-c", "raise SystemExit(1)"])
    result, _ = check(tmp_path, {"a.scn": fake_scn(ENTRY)})
    assert result == Check(False, "VNTextPatch read none of the 1 .scn")


def test_fails_a_name_without_extension_and_empty_list(tmp_path):
    result, _ = check(tmp_path, {"a": fake_scn(ENTRY)})
    assert result == Check(False, "no scripts with a real name")
    assert check_scripts(Settings(tool_dir=tmp_path), [], tmp_path / "work", run).reason == "no scripts with a real name"


def test_ks_shift_jis_passes_and_garbage_fails(tmp_path):
    result, _ = check(tmp_path, {"a.ks": "＊start\n「あ」\n".encode("cp932")})
    assert result.passed
    result, _ = check(tmp_path, {"b.ks": bytes(range(0, 40))})
    assert not result.passed and result.reason == "b.ks is not text"


def test_scrambled_ks_is_descrambled_on_a_copy(tmp_path, monkeypatch):
    fake = tmp_path / "descramble.py"
    fake.write_text("import sys\nopen(sys.argv[1], 'wb').write('＊s\\n'.encode('cp932'))\n")
    monkeypatch.setattr(script_check, "descrambler_command", lambda settings, file: [sys.executable, str(fake), str(file)])
    original = b"\xfe\xfe\x00\x01 scrambled"
    result, paths = check(tmp_path, {"a.ks": original})
    assert result.passed, result.reason
    assert paths[0].read_bytes() == original


def test_a_stopped_tool_call_ends_the_check(tmp_path):
    result, _ = check(tmp_path, {"a.scn": fake_scn(ENTRY)}, lambda c, l, cwd: ToolRun("cancelled", [], None, []))
    assert result.passed is False and result.stopped == "cancelled"


def test_check_folder_is_removed(tmp_path, monkeypatch):
    monkeypatch.setattr(script_check, "descrambler_command", lambda settings, file: [sys.executable, "-c", "pass"])
    check(tmp_path, {"a.scn": fake_scn(ENTRY), "b.ks": b"\xfe\xfe zz"})
    assert not (tmp_path / "work" / "check").exists()
    check(tmp_path, {"a.scn": fake_scn([])})
    assert not (tmp_path / "work" / "check").exists()
