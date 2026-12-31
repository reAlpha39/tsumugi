"""The folders of the app's old name, GameTranslator, become Tsumugi on the first start."""
import json
import socket
from pathlib import Path

import pytest

from app.core import old_folders
from app.core.config import config_dir, default_workspace, load_settings
from app.core.old_folders import move_old_folders
from app.db.models import Project
from app.db.session import open_db
from app.projects import create_project, list_projects, open_project

_is_served = old_folders._is_served  # the real one; `home` replaces it


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """A user folder of its own: without it a test would move the real one."""
    for name in ("GT_CONFIG_DIR", "GT_WORKSPACE"):
        monkeypatch.delenv(name)
    for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(name, str(tmp_path / name.lower() if "APPDATA" in name else tmp_path))
    assert config_dir().is_relative_to(tmp_path) and default_workspace().is_relative_to(tmp_path)
    monkeypatch.setattr(old_folders, "_is_served", lambda port: False)  # the real port may be in use on this computer
    return tmp_path


@pytest.fixture
def old(home):
    """What an older build left: its settings, and a project whose extracted scripts lie inside the workspace."""
    config_dir().with_name("GameTranslator").mkdir(parents=True)
    default_workspace().parent.with_name("GameTranslator").mkdir(parents=True)
    settings = load_settings()
    assert config_dir().name == settings.workspace_root.parent.name == "GameTranslator"
    (home / "game").mkdir()
    ctx = create_project(settings, title="t", game_path=home / "game", extracted_dir=None, game_exe=None)
    (ctx.dir / "dump").mkdir()
    _set_extracted(ctx, ctx.dir / "dump")
    open_db.cache_clear()
    return settings


def _set_extracted(ctx, folder):
    with ctx.Session() as db:
        db.get(Project, ctx.slug).extracted_dir = str(folder)
        db.commit()


def _extracted(settings):
    with open_project(settings, "t").Session() as db:
        return Path(db.get(Project, "t").extracted_dir)


def _is_moved(old):
    now = load_settings()
    assert (config_dir().name, now.workspace_root) == ("Tsumugi", default_workspace())
    assert now.workspace_root.parent.name == "Tsumugi"
    assert now.access_token == old.access_token
    assert [p.id for p in list_projects(now)] == ["t"]
    assert _extracted(now) == now.workspace_root / "t" / "dump" and _extracted(now).is_dir()
    assert not old.workspace_root.parent.exists() and not config_dir().with_name("GameTranslator").exists()
    return True


def test_a_new_computer_gets_the_new_names():
    move_old_folders()
    assert config_dir().name == load_settings().workspace_root.parent.name == "Tsumugi"


def test_settings_and_projects_move_and_a_second_start_changes_nothing(old):
    move_old_folders()
    assert _is_moved(old)
    open_db.cache_clear()
    move_old_folders()
    assert _is_moved(old)


def test_scripts_outside_the_workspace_keep_their_folder(old, home):
    _set_extracted(open_project(old, "t"), home / "GameTranslator-scripts")
    open_db.cache_clear()
    move_old_folders()
    assert _extracted(load_settings()) == home / "GameTranslator-scripts"


def test_a_workspace_the_user_chose_stays(old, home):
    path = config_dir() / "settings.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "workspace_root": str(home / "mine")}))
    move_old_folders()
    assert config_dir().name == "Tsumugi" and load_settings().workspace_root == home / "mine"
    assert (old.workspace_root / "t" / "project.db").is_file()


def test_a_config_folder_set_by_hand_moves_nothing(old, home, monkeypatch):
    monkeypatch.setenv("GT_CONFIG_DIR", str(home / "cfg"))
    move_old_folders()
    assert (old.workspace_root / "t" / "project.db").is_file()


def test_a_running_server_keeps_its_folders(old, monkeypatch):
    ports = []
    monkeypatch.setattr(old_folders, "_is_served", lambda port: ports.append(port) or True)
    move_old_folders()
    assert ports == [old.port]
    assert load_settings() == old and [p.id for p in list_projects(old)] == ["t"]


def test_a_port_is_served_while_something_listens_on_it():
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        assert _is_served(port)
    assert not _is_served(port)


@pytest.mark.parametrize("refused", ["workspace", "config"])
def test_a_folder_in_use_is_moved_at_the_next_start(old, monkeypatch, refused):
    """Windows refuses to rename a folder while a program has a file in it open. The app must go on with its data."""
    folder = old.workspace_root.parent if refused == "workspace" else config_dir()
    rename = Path.rename

    def refuse(self, target):
        if self == folder:
            raise PermissionError(13, "Access is denied")
        return rename(self, target)

    with monkeypatch.context() as m:
        m.setattr(Path, "rename", refuse)
        move_old_folders()
        now = load_settings()
        assert now.access_token == old.access_token and _extracted(now).is_dir()
        open_db.cache_clear()
    move_old_folders()
    assert _is_moved(old)


def test_a_move_cut_off_after_the_projects_is_finished(old):
    old.workspace_root.parent.rename(old.workspace_root.parent.with_name("Tsumugi"))
    move_old_folders()
    assert _is_moved(old)


def test_a_database_that_cannot_be_read_is_tried_again(old):
    other = old.workspace_root / "a-broken"  # comes before the good one
    other.mkdir()
    (other / "project.db").write_bytes(b"not a database, " * 99)
    move_old_folders()
    now = load_settings()
    assert now.access_token == old.access_token and _extracted(now).is_dir()
    assert config_dir().name == "GameTranslator"  # what makes the next start try again
    (now.workspace_root / "a-broken" / "project.db").unlink()
    open_db.cache_clear()
    move_old_folders()
    assert _is_moved(old)


def test_settings_that_cannot_be_read_move_nothing(old):
    path = config_dir() / "settings.json"
    path.write_text("{")
    move_old_folders()
    assert path.read_text() == "{" and (old.workspace_root / "t" / "project.db").is_file()
