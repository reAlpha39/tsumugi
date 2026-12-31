"""packaging/launcher.py: what Tsumugi.exe runs."""
import runpy
import sys
from pathlib import Path

import pytest

module = runpy.run_path(str(Path(__file__).resolve().parents[2] / "packaging" / "launcher.py"))
run, start = module["run"], module["start"]


def _server(code: str) -> list[str]:
    return [sys.executable, "-c", f"import sys\n{code}"]


@pytest.fixture
def log(tmp_path):
    return tmp_path / "config" / "tsumugi.log"


def test_a_server_that_ends_well_shows_nothing(log):
    shown = []
    assert run(_server("print('quit')"), log, shown.append) == 0
    assert shown == [] and log.read_text().strip() == "quit"


@pytest.mark.parametrize("code", ["sys.exit('Port 8765 is used')", "raise ModuleNotFoundError('Port 8765 is used')"])
def test_a_failed_server_shows_why_without_the_older_log(log, code):
    log.parent.mkdir()
    log.write_text("an older start\n")
    shown = []
    assert run(_server(code), log, shown.append) == 1
    assert len(shown) == 1 and "Port 8765 is used" in shown[0] and str(log) in shown[0] and "an older start" not in shown[0]
    assert log.read_text().startswith("an older start\n")


def test_a_long_failure_shows_its_end(log):
    shown = []
    run(_server("sys.exit('x' * 9000 + ' the reason')"), log, shown.append)
    assert "the reason" in shown[0] and len(shown[0]) < 1800


def test_the_server_gets_no_input(log):
    assert run(_server("sys.exit(0 if sys.stdin.read() == '' else 3)"), log, lambda text: None) == 0


@pytest.mark.parametrize("size, moved", [(1_000_001, True), (1_000_000, False)])
def test_a_big_log_is_put_aside(log, size, moved):
    log.parent.mkdir()
    log.write_bytes(b"x" * size)
    run(_server(""), log, lambda text: None)
    assert (log.parent / "tsumugi.old.log").exists() is moved and log.exists()


def test_tsumugi_exe_starts_the_server_program_in_the_python_folder(tmp_path, monkeypatch):
    started = []
    (tmp_path / "app" / "python").mkdir(parents=True)
    (tmp_path / "app" / "python" / "TsumugiServer.exe").touch()
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Tsumugi.exe"))
    monkeypatch.setattr(sys, "argv", ["launcher.py", "--no-browser"])
    monkeypatch.setitem(start.__globals__, "run", lambda command, log, show: started.append(command) or 7)
    assert start() == 7
    assert started == [[str(tmp_path / "app" / "python" / "TsumugiServer.exe"), str(tmp_path / "app" / "backend" / "main.py"),
                        "--tray", "--no-browser"]]


def test_a_folder_that_cannot_be_written_is_explained(tmp_path, monkeypatch):
    """The log would be the first file in it, and its error says nothing to a user."""
    shown = []
    (tmp_path / "app" / "python").mkdir(parents=True)
    (tmp_path / "app" / "python" / "TsumugiServer.exe").touch()
    (tmp_path / "file").touch()
    monkeypatch.setenv("GT_CONFIG_DIR", str(tmp_path / "file" / "data"))
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Tsumugi.exe"))
    monkeypatch.setitem(start.__globals__, "show_error", shown.append)
    assert start() == 1
    assert len(shown) == 1 and "cannot write to" in shown[0]


def test_a_removed_server_program_is_explained(tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Tsumugi.exe"))
    monkeypatch.setitem(start.__globals__, "show_error", shown.append)
    assert start() == 1
    assert len(shown) == 1 and "TsumugiServer.exe is missing" in shown[0] and "antivirus" in shown[0]
