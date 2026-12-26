"""The second try at an archive our reader cannot open: GARbro, then msg-tool, all or nothing."""
import json
import sys
import threading
import time
from pathlib import Path

import pytest

from app.engines import unpack
from app.engines.base import ImportFailed
from app.engines.import_log import ImportCancelled
from tests import tool_fallback


@pytest.fixture
def world(tmp_path, monkeypatch):
    return tool_fallback.World(tmp_path, monkeypatch)


def is_script(name):
    return name.endswith(".ks")


def test_garbro_gives_the_wanted_entries_and_msg_tool_is_not_asked(world):
    world.garbro({"a.dat": {"entries": {"s\\一.ks": "one", "bg.png": "x"}}})
    calls = world.msg_tool({})
    assert world.unpack("a.dat", is_script) == {"s/一.ks": b"one"}
    assert calls.read_text() == ""
    assert any("GARbro opened a.dat: 1 script" in line for line in world.said)


def test_msg_tool_is_next(world):
    world.garbro({})
    world.msg_tool({"a.dat": {"entries": {"s/一.ks": "one", "bg.png": "x"}}})
    assert world.unpack("a.dat", is_script) == {"s/一.ks": b"one"}
    assert any("msg-tool opened a.dat: 1 script" in line for line in world.said)


@pytest.mark.parametrize("entry", [
    {"entries": {"a.ks": "one", "b.ks": {"missing": True}}},  # listed, not written
    {"entries": {"a.ks": "one"}, "extract_error": "Error: made up"},  # the last entry may be cut off
    {"entries": {"a.ks": "one"}, "extract_exit": 1},
    {"entries": {"a.ks": "one", "..\\b.ks": "two"}},
    {"entries": {"a.ks": "one", "A.ks": "two"}},  # one file on Windows
])
def test_part_of_the_scripts_is_not_enough(world, entry):
    world.garbro({"a.dat": entry})
    with pytest.raises(ImportFailed):
        world.unpack("a.dat", lambda n: n.lower().endswith(".ks"))
    world.msg_tool({"a.dat": {"entries": {"a.ks": "whole"}}})
    assert world.unpack("a.dat", is_script) == {"a.ks": b"whole"}


def test_msg_tool_that_counts_more_files_than_it_left_is_not_enough(world):
    world.garbro({})
    world.msg_tool({"a.dat": {"entries": {"a.ks": "one"}, "no_summary": True,
                              "lines": ["OK: 3, Ignored: 0, Error: 0, Warning: 0"]}})
    with pytest.raises(ImportFailed):
        world.unpack("a.dat", is_script)


def test_when_nothing_opens_it_the_error_names_the_archive_and_why(world):
    world.garbro({})
    world.msg_tool({})
    with pytest.raises(ImportFailed) as failed:
        world.unpack("a.dat", is_script, "the header makes no sense")
    assert failed.value.relative_path == "a.dat"
    assert failed.value.reason == ("the header makes no sense; GARbro could not open it; "
                                   "msg-tool could not open it")


def test_a_missing_tool_is_said_and_does_not_hide_the_reason(world):
    with pytest.raises(ImportFailed) as failed:
        world.unpack("a.dat", is_script, "the header makes no sense")
    assert failed.value.reason == "the header makes no sense; GARbro is missing; msg-tool is missing"


def test_an_archive_a_tool_opens_without_scripts_in_it_is_not_an_error(world):
    world.garbro({"a.dat": {"entries": {"bg.png": "x"}}})
    world.msg_tool({})
    assert world.unpack("a.dat", is_script) == {}
    assert any("GARbro opened a.dat: no script in it" in line for line in world.said)


def test_the_scratch_folder_is_gone_afterwards(world):
    world.garbro({"a.dat": {"entries": {"a.ks": "one"}}})
    world.unpack("a.dat", is_script)
    assert not world.work.exists()


def test_several_failed_archives_are_all_named():
    one, two = ImportFailed("a.dat", 0, "bad header"), ImportFailed("b.dat", 0, "cut off")
    assert unpack.all_failed([one]) is one
    both = unpack.all_failed([one, two])
    assert both.relative_path == "" and both.reason == "2 archives could not be read: a.dat (bad header); b.dat (cut off)"


def test_without_tools_the_first_reason_stands():
    with pytest.raises(ImportFailed) as failed:
        unpack.no_tools(Path("x/a.dat"), is_script, "bad header")
    assert (failed.value.relative_path, failed.value.reason) == ("a.dat", "bad header")


def script(tmp_path, body):
    path = tmp_path / "tool.py"
    path.write_text(body)
    return [sys.executable, str(path)]


def test_the_runner_gives_the_exit_code_and_both_streams(tmp_path):
    command = script(tmp_path, "import sys; print('out', flush=True); print('一', file=sys.stderr); sys.exit(3)")
    code, lines = unpack.stoppable(None)(command, tmp_path)
    assert code == 3 and lines[0] == "out" and len(lines) == 2


def test_stop_kills_the_tool(tmp_path):
    marker = tmp_path / "ended"
    command = script(tmp_path, f"import time; time.sleep(3); open({json.dumps(str(marker))}, 'w')")
    stop = threading.Event()
    threading.Timer(0.3, stop.set).start()
    started = time.monotonic()
    with pytest.raises(ImportCancelled):
        unpack.stoppable(stop.is_set)(command, tmp_path)
    assert time.monotonic() - started < 2.5
    time.sleep(3)
    assert not marker.exists()


def test_a_hung_tool_is_a_failed_call(tmp_path, monkeypatch):
    monkeypatch.setattr(unpack, "TOOL_TIMEOUT_S", 0.3)
    assert unpack.stoppable(None)(script(tmp_path, "import time; time.sleep(30)"), tmp_path) == (-1, [])
