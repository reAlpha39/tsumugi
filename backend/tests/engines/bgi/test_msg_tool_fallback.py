"""BGI: msg-tool unpacks an archive GARbro could not read in full."""

import json
import shutil
from types import SimpleNamespace

import pytest

from app.engines.bgi import extract as bgi
from tests.engines.bgi.helpers import SCENE_A, SCENE_B, bgi_game


def calls(file) -> list[str]:
    """The archives msg-tool was called on."""
    return [json.loads(line)[-2].rsplit("/", 1)[-1] for line in file.read_text().splitlines()]


def change_plan(tools, change) -> None:
    plan = json.loads(tools.plan.read_text())
    change(plan)
    tools.plan.write_text(json.dumps(plan))


NAME, LATER = "data01000.arc", "data02000.arc"
ENTRY_A, ENTRY_B, UNSAFE = "scene_a", "scene_b", "../evil"
DATA_A, DATA_B = SCENE_A, SCENE_B


def make(tmp_path, tools, archives):
    game = bgi_game(tmp_path, tools, {name: {} if plan == "unknown" else plan for name, plan in archives.items()})
    change_plan(tools, lambda plan: plan.update({name: "unknown" for name, a in archives.items() if a == "unknown"}))
    return game


def extract(tmp_path, tools, folder):
    log: list[str] = []
    scripts, unreadable = bgi.extract_scripts(tools.settings, folder, tmp_path / "work", log.append, tools.run)
    return {name: script.data for name, script in scripts.items()}, unreadable, log


def run(tmp_path, tools, archives):
    return extract(tmp_path, tools, make(tmp_path, tools, archives))


def test_msg_tool_is_not_called_when_garbro_works(tmp_path, tools):
    called = tools.msg_tool({NAME: {"entries": {ENTRY_B: DATA_B}}})
    found, unreadable, _ = run(tmp_path, tools, {NAME: {ENTRY_A: DATA_A}})
    assert (sorted(found), unreadable, calls(called)) == ([ENTRY_A], [], [])


def test_an_archive_garbro_cannot_list_comes_from_msg_tool(tmp_path, tools):
    called = tools.msg_tool({NAME: {"entries": {ENTRY_A: DATA_A, "bg01": b"image"}}})
    found, unreadable, log = run(tmp_path, tools, {NAME: "unknown"})
    assert (found, unreadable, calls(called)) == ({ENTRY_A: DATA_A}, [], [NAME])
    assert log[:2] == [f"GARbro could not read all of {NAME}", f"msg-tool unpacked 2 files from {NAME}"]
    assert f"Extracted 1 scripts from {NAME}" in log


def test_a_script_garbro_did_not_write_comes_from_msg_tool(tmp_path, tools):
    called = tools.msg_tool({NAME: {"entries": {ENTRY_A: DATA_A, ENTRY_B: DATA_B}}})
    found, unreadable, log = run(tmp_path, tools, {NAME: {ENTRY_A: DATA_A, ENTRY_B: {"missing": True}}})
    assert (found, unreadable, calls(called)) == ({ENTRY_A: DATA_A, ENTRY_B: DATA_B}, [], [NAME])
    assert not [line for line in log if "GARbro wrote no file" in line]  # it is not missing any more


def test_a_script_cut_off_by_an_error_comes_from_msg_tool(tmp_path, tools):
    """GARbro exits 0 and only its last line tells that the last file may be cut off."""
    tools.msg_tool({NAME: {"entries": {ENTRY_A: DATA_A}}})
    folder = make(tmp_path, tools, {NAME: {ENTRY_A: DATA_A[:-4]}})
    change_plan(tools, lambda plan: plan[NAME].update(extract_error="Unexpected end of stream"))
    found, unreadable, _ = extract(tmp_path, tools, folder)
    assert (found, unreadable) == ({ENTRY_A: DATA_A}, [])


def test_an_archive_is_unpacked_once(tmp_path, tools):
    called = tools.msg_tool({NAME: {"entries": {ENTRY_A: DATA_A, ENTRY_B: DATA_B}}})
    folder = make(tmp_path, tools, {NAME: {ENTRY_A: DATA_A, ENTRY_B: DATA_B}})
    change_plan(tools, lambda plan: plan[NAME].update(extract_exit=1))
    found, unreadable, _ = extract(tmp_path, tools, folder)
    assert (sorted(found), unreadable, calls(called)) == ([ENTRY_A, ENTRY_B], [], [NAME])


def test_a_later_archive_still_wins(tmp_path, tools):
    tools.msg_tool({NAME: {"entries": {ENTRY_A: DATA_A}}})
    found, unreadable, _ = run(tmp_path, tools, {NAME: "unknown", LATER: {ENTRY_A: DATA_B}})
    assert (found, unreadable) == ({ENTRY_A: DATA_B}, [])


def test_both_tools_fail(tmp_path, tools):
    """What GARbro did write is kept, and the rest is reported as before."""
    called = tools.msg_tool({NAME: {"errors": 2}})
    found, unreadable, log = run(tmp_path, tools, {NAME: {ENTRY_A: DATA_A, ENTRY_B: {"missing": True}}})
    assert (found, unreadable, calls(called)) == ({ENTRY_A: DATA_A}, [ENTRY_B], [NAME])
    assert f"msg-tool could not unpack {NAME}: OK: 1, Ignored: 0, Error: 2, Warning: 0" in log
    assert [line for line in log if line.endswith("GARbro wrote no file for it")]


def test_a_script_msg_tool_does_not_have_is_not_lost(tmp_path, tools):
    tools.msg_tool({NAME: {"entries": {"other": b"x"}}})
    found, unreadable, _ = run(tmp_path, tools, {NAME: {ENTRY_A: DATA_A, ENTRY_B: {"missing": True}}})
    assert (found, unreadable) == ({ENTRY_A: DATA_A}, [ENTRY_B])


def test_too_little_space(tmp_path, tools, monkeypatch):
    called = tools.msg_tool({NAME: {"entries": {ENTRY_B: DATA_B}}})
    monkeypatch.setattr(shutil, "disk_usage", lambda path: SimpleNamespace(free=0))
    found, unreadable, log = run(tmp_path, tools, {NAME: {ENTRY_A: DATA_A, ENTRY_B: {"missing": True}}})
    assert (sorted(found), unreadable, calls(called)) == ([ENTRY_A], [ENTRY_B], [])
    assert [line for line in log if line.startswith(f"msg-tool was not tried on {NAME}: it needs")]


def test_missing_exe(tmp_path, tools):
    found, unreadable, log = run(tmp_path, tools, {NAME: {ENTRY_A: DATA_A, ENTRY_B: {"missing": True}}})
    assert (sorted(found), unreadable) == ([ENTRY_A], [ENTRY_B])
    assert [line for line in log if line.startswith("msg-tool is not installed")]


def test_blocked_exe(tmp_path, tools):
    tools.msg_tool({NAME: {"entries": {ENTRY_B: DATA_B}}})
    allowed = tools.run

    def blocked(command, cwd):
        if "msg_tool" in command[0]:
            raise PermissionError(13, "blocked by policy")
        return allowed(command, cwd)
    tools.run = blocked
    found, unreadable, log = run(tmp_path, tools, {NAME: {ENTRY_A: DATA_A, ENTRY_B: {"missing": True}}})
    assert (sorted(found), unreadable) == ([ENTRY_A], [ENTRY_B])
    assert f"msg-tool could not run on {NAME}: [Errno 13] blocked by policy" in log


def test_an_unsafe_entry_name_is_not_tried_again(tmp_path, tools):
    called = tools.msg_tool({NAME: {"entries": {ENTRY_A: DATA_A}}})
    folder = make(tmp_path, tools, {NAME: {ENTRY_A: DATA_A, UNSAFE: DATA_B}, LATER: {ENTRY_B: DATA_B}})
    found, unreadable, _ = extract(tmp_path, tools, folder)
    assert (sorted(found), unreadable, calls(called)) == ([ENTRY_B], [UNSAFE], [])


def test_an_archive_whose_first_file_is_no_script(tmp_path, tools):
    """msg-tool gives every file at once, so each one is tested, not only the first."""
    tools.msg_tool({NAME: {"entries": {"a_image": b"CompressedBG___", ENTRY_A: DATA_A}}})
    found, unreadable, _ = run(tmp_path, tools, {NAME: "unknown"})
    assert (sorted(found), unreadable) == ([ENTRY_A], [])


def test_an_empty_file_is_unread(tmp_path, tools):
    tools.msg_tool({NAME: {"entries": {ENTRY_A: DATA_A, ENTRY_B: b""}}})
    found, unreadable, log = run(tmp_path, tools, {NAME: "unknown"})
    assert (sorted(found), unreadable) == ([ENTRY_A], [ENTRY_B])
    assert f"Skipped {NAME}/{ENTRY_B}: msg-tool wrote an empty file for it" in log


def test_a_media_archive_garbro_cannot_list_is_skipped(tmp_path, tools):
    called = tools.msg_tool({NAME: {"entries": {"bg01": b"CompressedBG___", "bg02": b""}}})
    found, unreadable, log = run(tmp_path, tools, {NAME: "unknown", LATER: {ENTRY_A: DATA_A}})
    assert (sorted(found), unreadable, calls(called)) == ([ENTRY_A], [], [NAME])
    assert f"Skipped {NAME}: not a script archive" in log


def test_a_damaged_first_entry_does_not_hide_the_archive(tmp_path, tools):
    """GARbro stops with an error and leaves an empty first file: that says nothing about the archive."""
    called = tools.msg_tool({NAME: {"entries": {ENTRY_A: DATA_A, ENTRY_B: DATA_B}}})
    folder = make(tmp_path, tools, {NAME: {ENTRY_A: b"", ENTRY_B: DATA_B}})
    change_plan(tools, lambda plan: plan[NAME].update(extract_error="Unexpected end of stream"))
    found, unreadable, _ = extract(tmp_path, tools, folder)
    assert (sorted(found), unreadable, calls(called)) == ([ENTRY_A, ENTRY_B], [], [NAME])


def test_a_file_that_cannot_be_read_keeps_what_garbro_got(tmp_path, tools, monkeypatch):
    """An antivirus may hold back one file msg-tool wrote."""
    tools.msg_tool({NAME: {"entries": {ENTRY_A: DATA_A, ENTRY_B: DATA_B}}})

    def blocked(*args):
        raise PermissionError(13, "held back")
    monkeypatch.setattr(bgi, "_by_msg_tool", blocked)
    found, unreadable, log = run(tmp_path, tools, {NAME: {ENTRY_A: DATA_A, ENTRY_B: {"missing": True}}})
    assert (sorted(found), unreadable) == ([ENTRY_A], [ENTRY_B])
    assert f"What msg-tool unpacked from {NAME} could not be read: [Errno 13] held back" in log


@pytest.mark.parametrize("program", ["GARbro", "msg_tool"])
def test_the_files_of_a_program_that_would_not_stop_stay(tmp_path, tools, program):
    from app.core.proc import ToolStillRunning
    tools.msg_tool({NAME: {"entries": {ENTRY_A: DATA_A}}})
    allowed, held = tools.run, []

    def stuck(command, cwd):
        if program not in command[0]:
            return allowed(command, cwd)
        held.append(cwd / "being_written")
        held[0].write_bytes(b"x")
        raise ToolStillRunning("it would not stop")
    tools.run = stuck
    with pytest.raises(ToolStillRunning):
        run(tmp_path, tools, {NAME: "unknown"})
    assert held[0].is_file()


def test_the_work_folder_is_empty_afterwards(tmp_path, tools):
    tools.msg_tool({NAME: {"entries": {ENTRY_A: DATA_A}}})
    run(tmp_path, tools, {NAME: "unknown", LATER: {ENTRY_B: DATA_B}})
    assert list((tmp_path / "work").iterdir()) == []
