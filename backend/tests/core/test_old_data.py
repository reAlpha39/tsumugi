"""The first start copies the settings and projects that builds up to v0.1.0 kept in two AppData folders."""
import json
import os
import shutil
import socket
import sqlite3
import stat
from contextlib import closing
from pathlib import Path

import pytest

from app import tray
from app.core import config, old_data
from app.core.config import config_dir, load_settings, unfinished
from app.core.old_data import copy_old_data
from app.db.models import Project
from app.db.session import open_db
from app.project_paths import full_extracted
from app.projects import create_project, list_projects, open_project

_is_served = old_data._is_served  # the real one; `home` replaces it
TOKEN = "t" * 43


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """A user folder of its own: without it a test would read the real one."""
    monkeypatch.delenv("GT_WORKSPACE")
    monkeypatch.setenv("GT_CONFIG_DIR", str(tmp_path / "data"))
    for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(name, str(tmp_path / "user" / name))
    assert old_data._old_config().is_relative_to(tmp_path) and old_data._old_workspace().is_relative_to(tmp_path)
    monkeypatch.setattr(old_data, "_is_served", lambda port: False)  # the real port may be in use on this computer
    (tmp_path / "data").mkdir()
    return tmp_path


def _write_old(**changes):
    folder = old_data._old_config()
    folder.mkdir(parents=True, exist_ok=True)
    saved = {"workspace_root": str(old_data._old_workspace()), "port": 9000, "access_token": TOKEN,
             "runners": [{"name": "x", "type": "agy", "model": "m"}], **changes}
    (folder / "settings.json").write_text(json.dumps(saved), encoding="utf-8")


def _set(project, folder):
    with closing(sqlite3.connect(project / "project.db")) as con, con:
        con.execute("UPDATE project SET extracted_dir = ?", (str(folder),))


@pytest.fixture
def old(home, monkeypatch):
    """What an older build left: `t` reads its own scripts and `u` those of `t`, both by full path."""
    root = old_data._old_workspace()
    (home / "game").mkdir()
    with monkeypatch.context() as m:
        m.setenv("GT_WORKSPACE", str(root))
        m.setenv("GT_CONFIG_DIR", str(home / "unused"))
        for title in "tu":
            create_project(load_settings(), title=title, game_path=home / "game", extracted_dir=None, game_exe=None)
    open_db.cache_clear()
    (root / "t" / "dump").mkdir()
    (root / "t" / "dump" / "a.ks").write_text("text")
    for slug in "tu":
        _set(root / slug, root / "t" / "dump")
    _write_old()
    return root


def _copy(ask=None):
    said = []
    copy_old_data(said.append, ask or (lambda question: pytest.fail(question)))
    return said


def _contents(folder):
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def _is_copied():
    s = load_settings()
    assert (s.access_token, s.port, s.runners[0].name) == (TOKEN, 9000, "x")
    assert s.workspace_root == config_dir() / "projects" and "workspace_root" not in (config_dir() / "settings.json").read_text()
    assert [p.id for p in list_projects(s)] == ["t", "u"]
    for slug, stored in (("t", "dump"), ("u", "../t/dump")):
        ctx = open_project(s, slug)
        with ctx.Session() as db:
            assert db.get(Project, slug).extracted_dir == stored
            assert (full_extracted(ctx.dir, stored) / "a.ks").read_text() == "text"
    open_db.cache_clear()
    assert not (config_dir() / "projects.partial").exists() and not unfinished(config_dir() / "settings.json").exists()
    return True


def _is_empty():
    return not any((config_dir() / name).exists() for name in ("settings.json", "projects", "projects.partial"))


def test_settings_and_projects_are_copied_and_the_old_ones_stay(old):
    before = _contents(old), _contents(old_data._old_config())
    said = _copy()
    assert len(said) == 1 and str(config_dir()) in said[0]
    assert _is_copied()
    after = _contents(old_data._old_config())
    assert after.pop(Path("copied-to.txt")).decode().splitlines()[0] == str(config_dir())
    after.pop(Path("tsumugi.lock"))
    assert (_contents(old), after) == before
    (config_dir() / "projects" / "t" / "new").touch()
    assert _copy() == [] and (config_dir() / "projects" / "t" / "new").exists()  # the next start changes nothing


def test_a_new_computer_has_nothing_to_copy(home):
    assert _copy() == [] and _is_empty()


def test_the_last_changes_that_only_the_wal_file_holds_come_along(old):
    """Both ways to quit end the process at once, so SQLite never writes them into project.db itself."""
    with closing(sqlite3.connect(old / "t" / "project.db")) as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA wal_autocheckpoint=0")
        with con:
            con.execute("UPDATE project SET title = 'last'")
        assert (old / "t" / "project.db-wal").stat().st_size
        _copy()
    assert {p.id: p.title for p in list_projects(load_settings())}["t"] == "last"


def test_a_workspace_the_user_chose_stays(old, home):
    _write_old(workspace_root=str(home / "mine"))
    _copy()
    assert load_settings().workspace_root == home / "mine" and load_settings().access_token == TOKEN
    assert not (config_dir() / "projects").exists()


def test_old_settings_without_a_project_are_copied(home):
    _write_old()
    _copy()
    assert load_settings().access_token == TOKEN and load_settings().workspace_root == config_dir() / "projects"


def test_a_workspace_variable_keeps_the_projects_but_not_the_settings_away(old, home, monkeypatch):
    monkeypatch.setenv("GT_WORKSPACE", str(home / "ws"))
    monkeypatch.delenv("GT_CONFIG_DIR")
    config_dir().mkdir(parents=True)
    _copy()
    assert (load_settings().access_token, load_settings().workspace_root) == (TOKEN, home / "ws")
    assert not (config_dir() / "projects").exists()


def test_both_variables_copy_nothing(old, home, monkeypatch):
    monkeypatch.setenv("GT_WORKSPACE", str(home / "ws"))
    assert _copy() == [] and _is_empty()


@pytest.mark.parametrize("calls", [[True], [False, True]])
def test_a_running_older_server_ends_the_start(old, monkeypatch, calls):
    """Also one that starts while the copy runs."""
    answers = iter(calls)
    monkeypatch.setattr(old_data, "_is_served", lambda port: port == 9000 and next(answers))
    with pytest.raises(SystemExit, match="9000"):
        _copy()
    assert _is_empty() and not (old_data._old_config() / "copied-to.txt").exists()


def test_an_older_tsumugi_exe_that_runs_ends_the_start(old):
    lock = tray.hold_lock(old_data._old_config() / "tsumugi.lock")
    with lock, pytest.raises(SystemExit, match="still runs"):
        _copy()
    assert _is_empty()
    _copy()
    assert _is_copied()


def test_a_port_is_served_while_something_listens_on_it():
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        assert _is_served(port)
    assert not _is_served(port)


def test_a_failed_copy_leaves_nothing_and_ends_the_start(old, monkeypatch):
    copy, done = shutil.copy2, []

    def full(source, target, **kwargs):
        done.append(source)
        if len(done) == 2:
            raise OSError(28, "No space left on device")
        return copy(source, target, **kwargs)

    with monkeypatch.context() as m:
        m.setattr("shutil.copy2", full)
        with pytest.raises(SystemExit, match="No space left on device") as ended:
            _copy()
    assert len(done) == 2  # the first refusal ends it, not one for each of thousands of files
    assert _is_empty() and not (old_data._old_config() / "copied-to.txt").exists()
    assert "old data is unchanged" in str(ended.value)
    _copy()
    assert _is_copied()


def test_a_path_too_long_for_windows_is_explained(tmp_path):
    """The new folder can be deeper than the old one."""
    target = tmp_path.joinpath(*["x" * 60] * 5)
    with pytest.raises(old_data._CopyFailed, match="shorter place"):
        old_data._copy_file(__file__, str(target))
    with pytest.raises(old_data._CopyFailed) as other:
        old_data._copy_file(str(tmp_path / "gone"), str(tmp_path / "new"))
    assert "shorter place" not in str(other.value)


def test_a_damaged_database_is_copied_as_it_is(old):
    (old / "a-broken").mkdir()
    (old / "a-broken" / "project.db").write_bytes(b"not a database, " * 99)
    _copy()
    copied = config_dir() / "projects" / "a-broken"
    assert (copied / "project.db").read_bytes() == b"not a database, " * 99
    shutil.rmtree(copied)
    assert _is_copied()


def test_a_leftover_with_a_read_only_file_is_replaced(old):
    leftover = config_dir() / "projects.partial" / "x"
    leftover.mkdir(parents=True)
    (leftover / "file").touch()
    os.chmod(leftover / "file", stat.S_IREAD)
    os.chmod(leftover, stat.S_IREAD | stat.S_IEXEC)
    _copy()
    assert _is_copied()


@pytest.mark.parametrize("stop_at", ["projects", "settings.json"])
def test_a_stop_at_a_rename_is_finished_by_the_next_start(old, monkeypatch, stop_at):
    class Killed(BaseException):
        pass

    def killed(source, target, seconds):
        if target.name == stop_at:
            raise Killed
        config.put_in_place(source, target, seconds)

    with monkeypatch.context() as m:
        m.setattr(old_data, "put_in_place", killed)
        m.setattr(old_data, "_give_up", lambda *folders: None)  # a dead process cleans up nothing
        with pytest.raises(Killed):
            _copy()
    assert not (config_dir() / "settings.json").exists() and (old_data._old_config() / "copied-to.txt").exists()
    _copy()
    assert _is_copied()


def test_projects_without_settings_are_never_written_over(old):
    """The user deleted settings.json, for example to get a new token."""
    (config_dir() / "projects" / "mine").mkdir(parents=True)
    assert _copy() == []
    assert load_settings().access_token != TOKEN and [p.name for p in (config_dir() / "projects").iterdir()] == ["mine"]


@pytest.mark.parametrize("start_empty", [True, False])
def test_a_second_folder_asks_before_it_starts_empty(old, home, monkeypatch, start_empty):
    _copy()
    monkeypatch.setenv("GT_CONFIG_DIR", str(home / "second"))
    config_dir().mkdir()
    asked = []
    ask = lambda question: asked.append(question) or start_empty
    if start_empty:
        assert _copy(ask) == []
    else:
        with pytest.raises(SystemExit) as ended:
            _copy(ask)
        assert ended.value.code == 0  # the user's own choice, not a failure
    assert len(asked) == 1 and str(home / "data") in asked[0] and _is_empty()


def test_old_settings_that_cannot_be_read_end_the_start(old):
    (old_data._old_config() / "settings.json").write_text("{")
    with pytest.raises(SystemExit, match="settings.json"):
        _copy()
    assert _is_empty()
