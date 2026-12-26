import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import msg_tool
from app.core.config import Settings
from app.core.proc import ToolStillRunning

FAKE = Path(__file__).parent / "fake_msg_tool.py"
SUMMARY = "OK: 3, Ignored: 0, Error: 0, Warning: 0"


@pytest.fixture
def tool(tmp_path, monkeypatch):
    """msg-tool replaced by a fake through the `run` callback, with a names list of its own."""
    plan = tmp_path / "msg-plan.json"
    plan.write_text("{}")
    monkeypatch.setenv("FAKE_MSG_TOOL_PLAN", str(plan))
    folder = tmp_path / "tools" / "msg-tool"
    folder.mkdir(parents=True)
    (folder / "msg_tool.exe").write_bytes(b"")
    calls, logged = [], []

    def run(command, cwd):
        calls.append(command)
        done = subprocess.run([sys.executable, str(FAKE), *command[1:]], cwd=cwd, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, encoding="utf-8")
        return done.returncode, done.stdout.splitlines()

    archive = tmp_path / "game" / "a.arc"
    archive.parent.mkdir()
    archive.write_bytes(b"x" * 100)
    return SimpleNamespace(settings=Settings(tool_dir=tmp_path / "tools"), folder=folder, run=run, calls=calls,
                           logged=logged, log=logged.append, archive=archive, out=tmp_path / "work" / "a",
                           plan=lambda p: plan.write_text(json.dumps(p)))


def unpack(tool, run=None):
    return msg_tool.unpack(tool.settings, tool.archive, tool.out, run or tool.run, tool.log)


def names_list(tool, *names):
    (tool.folder / "names.txt.gz").write_bytes(gzip.compress("\n".join(names).encode("utf-8")))


def test_the_command_adds_an_extension_msg_tool_drops(tool, tmp_path):
    command = msg_tool.unpack_command(tool.settings, tool.archive, tmp_path / "out" / "data.xp3", *msg_tool.KIRIKIRI_FLAGS)
    assert command == [str(tool.folder / "msg_tool.exe"), "unpack", "--xp3-no-mdf-decompress", "--xp3-no-simple-crypt",
                       str(tool.archive), str(tmp_path / "out" / "data.xp3.x")]


def test_a_clean_run_passes():
    assert not msg_tool.failed(0, ["Unpacking a.arc", SUMMARY])


@pytest.mark.parametrize("code,lines", [
    (0, ["Error opening file", "OK: 3, Ignored: 0, Error: 1, Warning: 0"]),  # it exits 0 even then
    (0, ["OK: 1, Ignored: 0, Error: 12, Warning: 0"]),
    (0, ["Unpacking a.arc"]),
    (0, []),
    (0, [SUMMARY, "thread 'main' panicked"]),
    (1, [SUMMARY]),
])
def test_an_error_a_missing_last_line_or_an_exit_code_is_a_failure(code, lines):
    assert msg_tool.failed(code, lines)


def test_only_ascii_letters_are_lower_cased_for_the_hash():
    def digest(text):
        return hashlib.blake2s((text + "xp3hnp").encode("utf-16-le")).hexdigest()
    assert msg_tool.hashed_name("Scene_A.ks.SCN") == digest("scene_a.ks.scn")
    assert msg_tool.hashed_name("Ａ場面.ks") == digest("Ａ場面.ks")  # full-width letters stay


def test_hashed_files_get_their_names(tool, tmp_path):
    names_list(tool, "Menu_A.ks", "場面.ks", "not_here.ks")
    out = tmp_path / "out" / "data.xp3"
    out.mkdir(parents=True)
    unknown = "f" * 64
    for name in (msg_tool.hashed_name("menu_a.ks"), msg_tool.hashed_name("場面.ks").upper(), unknown, "plain.ks"):
        (out / name).write_text(name)
    assert msg_tool.name_hashed_files(tool.settings, tmp_path / "out") == 2
    assert sorted(p.name for p in out.iterdir()) == sorted(["Menu_A.ks", "場面.ks", unknown, "plain.ks"])


def test_a_taken_name_is_not_overwritten(tool, tmp_path):
    names_list(tool, "a.ks")
    hashed = tmp_path / "out" / msg_tool.hashed_name("a.ks")
    hashed.parent.mkdir()
    hashed.write_text("hashed")
    (tmp_path / "out" / "a.ks").write_text("mine")
    assert msg_tool.name_hashed_files(tool.settings, tmp_path / "out") == 0
    assert (tmp_path / "out" / "a.ks").read_text() == "mine" and hashed.read_text() == "hashed"


def test_a_file_windows_will_not_rename_keeps_its_hash(tool, tmp_path, monkeypatch):
    names_list(tool, "a.ks")
    hashed = tmp_path / "out" / msg_tool.hashed_name("a.ks")
    hashed.parent.mkdir()
    hashed.write_text("x")

    def refuse(self, target):
        raise PermissionError(13, "in use")
    monkeypatch.setattr(Path, "rename", refuse)
    assert msg_tool.name_hashed_files(tool.settings, tmp_path / "out") == 0
    assert hashed.exists()


def test_a_missing_or_damaged_names_list_names_nothing(tool, tmp_path):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / msg_tool.hashed_name("a.ks")).write_text("x")
    assert msg_tool.name_hashed_files(tool.settings, tmp_path / "out") == 0
    (tool.folder / "names.txt.gz").write_bytes(b"not gzip")
    assert msg_tool.name_hashed_files(tool.settings, tmp_path / "out") == 0


def test_unpack_lists_every_file(tool):
    tool.plan({"a.arc": {"entries": {"scene_b": "b", "sub/scene_a": "a"}}})
    assert unpack(tool) == ["scene_b", "sub/scene_a"]
    assert (tool.out / "sub" / "scene_a").read_text() == "a"
    assert tool.logged == ["msg-tool unpacked 2 files from a.arc"]


def test_unpack_reports_a_failure_and_its_last_line(tool):
    tool.plan({"a.arc": {"entries": {"scene_a": "a"}, "errors": 2}})
    assert unpack(tool) is None
    assert tool.logged == ["msg-tool could not unpack a.arc: OK: 2, Ignored: 0, Error: 2, Warning: 0"]


def test_unpack_needs_space(tool, monkeypatch):
    free = int(100 * 2.2) + 1024**3
    monkeypatch.setattr("app.msg_tool.shutil.disk_usage", lambda p: SimpleNamespace(free=free - 1))
    assert unpack(tool) is None
    assert tool.calls == [] and tool.logged == ["msg-tool was not tried on a.arc: it needs 1025 MB free"]
    monkeypatch.setattr("app.msg_tool.shutil.disk_usage", lambda p: SimpleNamespace(free=free + 1))
    tool.plan({"a.arc": {"entries": {"scene_a": "a"}}})
    assert unpack(tool) == ["scene_a"]


def test_unpack_without_the_exe(tool):
    (tool.folder / "msg_tool.exe").unlink()
    assert unpack(tool) is None
    assert tool.calls == [] and "msg-tool is not installed" in tool.logged[0]


def test_unpack_when_windows_blocks_the_exe(tool):
    def blocked(command, cwd):
        raise PermissionError(13, "blocked by policy")
    assert unpack(tool, blocked) is None
    assert "blocked by policy" in tool.logged[0]


def test_unpack_lets_a_live_process_error_through(tool):
    """That one tells the job to leave the work folder alone; it must not read as "blocked"."""
    def alive(command, cwd):
        raise ToolStillRunning("still running")
    with pytest.raises(ToolStillRunning):
        unpack(tool, alive)


def test_files_that_are_counted_but_not_there_are_reported(tool):
    """Two names that differ only in case end in one file on Windows, and msg-tool counts both."""
    tool.plan({"a.arc": {"entries": {"A.scn": "x"}, "no_summary": True, "lines": ["OK: 3, Ignored: 0, Error: 0, Warning: 0"]}})
    assert unpack(tool) == ["A.scn"]
    assert "msg-tool counted 2 files in a.arc and 1 are there; two names may differ only in case" in tool.logged


def test_an_archive_it_finds_empty_is_a_failure(tool):
    tool.plan({"a.arc": {"entries": {}}})
    assert unpack(tool) is None
    assert tool.logged == ["msg-tool found no files in a.arc"]
