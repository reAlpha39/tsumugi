import json
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core import config
from app.core.config import (
    RunnerConfig,
    Settings,
    config_dir,
    default_workspace,
    load_settings,
    save_settings,
)
from app.core.secrets import delete_key, get_key, set_key


def test_load_creates_file_with_token_and_defaults():
    s = load_settings()
    assert (config_dir() / "settings.json").exists()
    assert len(s.access_token) >= 40
    assert s.bind_host == "0.0.0.0" and s.port == 8765
    assert load_settings().access_token == s.access_token  # persisted


def test_workspace_env_override(tmp_path):
    assert default_workspace() == tmp_path / "ws"


@pytest.fixture
def no_variables(tmp_path, monkeypatch):
    for name in ("GT_CONFIG_DIR", "GT_WORKSPACE"):
        monkeypatch.delenv(name)
    for name in ("HOME", "USERPROFILE", "LOCALAPPDATA"):
        monkeypatch.setenv(name, str(tmp_path / "user"))
    return tmp_path


def test_a_release_keeps_its_data_beside_the_exe(no_variables, monkeypatch):
    """Without TsumugiServer.exe too: an antivirus may remove it, and start.bat must then find the same data."""
    (no_variables / "Tsumugi" / "app" / "python").mkdir(parents=True)
    monkeypatch.setattr(config, "_REPO_ROOT", no_variables / "Tsumugi" / "app")
    assert config_dir() == no_variables / "Tsumugi" / "data"
    assert default_workspace() == config_dir() / "projects"


def test_a_checkout_keeps_its_data_in_the_user_folder(no_variables, monkeypatch):
    monkeypatch.setattr(config, "_REPO_ROOT", no_variables / "repo")
    home = no_variables / "user" if sys.platform == "win32" else no_variables / "user" / ".local" / "share"
    assert config_dir() == home / "Tsumugi" and default_workspace() == config_dir() / "projects"


def test_the_variables_come_first(no_variables, monkeypatch):
    monkeypatch.setenv("GT_CONFIG_DIR", str(no_variables / "mine"))
    assert (config_dir(), default_workspace()) == (no_variables / "mine", no_variables / "mine" / "projects")
    monkeypatch.setenv("GT_WORKSPACE", str(no_variables / "ws"))
    assert (config_dir(), default_workspace()) == (no_variables / "mine", no_variables / "ws")


def test_a_moved_data_folder_finds_its_projects(no_variables, monkeypatch):
    monkeypatch.setenv("GT_CONFIG_DIR", str(no_variables / "a"))
    token = load_settings().access_token
    (no_variables / "a").rename(no_variables / "b")
    monkeypatch.setenv("GT_CONFIG_DIR", str(no_variables / "b"))
    assert (load_settings().workspace_root, load_settings().access_token) == (no_variables / "b" / "projects", token)


def test_a_workspace_the_user_chose_is_saved(tmp_path):
    save_settings(load_settings().model_copy(update={"workspace_root": tmp_path / "mine"}))
    assert load_settings().workspace_root == tmp_path / "mine"


def test_a_save_that_breaks_off_leaves_the_old_settings(monkeypatch):
    old = load_settings()

    def cut_off(*args):
        raise OSError("no space left")

    monkeypatch.setattr("os.fsync", cut_off)
    with pytest.raises(OSError):
        save_settings(old.model_copy(update={"port": 9000}))
    assert load_settings() == old


def test_a_file_another_program_holds_for_a_moment_is_replaced(tmp_path, monkeypatch):
    """Windows refuses it while, for example, a virus scanner reads the file."""
    (tmp_path / "new").write_text("new")
    refusals, replace = [1, 2], config.os.replace

    def busy(source, target):
        if refusals:
            refusals.pop()
            raise PermissionError(13, "Access is denied")
        replace(source, target)

    monkeypatch.setattr("os.replace", busy)
    config.put_in_place(tmp_path / "new", tmp_path / "old", seconds=5)
    assert (tmp_path / "old").read_text() == "new"
    refusals.extend(range(1000))
    (tmp_path / "new").write_text("newer")
    with pytest.raises(PermissionError):
        config.put_in_place(tmp_path / "new", tmp_path / "old", seconds=0.2)


def test_a_folder_that_cannot_be_written_is_explained(tmp_path, monkeypatch):
    (tmp_path / "file").touch()
    monkeypatch.setenv("GT_CONFIG_DIR", str(tmp_path / "file" / "data"))
    with pytest.raises(SystemExit, match="cannot write to .*data"):
        config.make_data_dir()


def test_keys_never_written_to_settings():
    s = load_settings()
    save_settings(s.model_copy(update={"runners": [RunnerConfig(name="local", base_url="http://x/v1", model="m")]}))
    set_key("local", "http://x/v1", "sk-secret")
    assert get_key("local", "http://x/v1") == "sk-secret"
    assert "sk-secret" not in (config_dir() / "settings.json").read_text(encoding="utf-8")
    delete_key("local")
    assert get_key("local", "http://x/v1") is None


def test_runner_config_without_type_is_an_api_runner():  # settings.json files from before runner kinds
    r = RunnerConfig.model_validate({"name": "local", "base_url": "http://x/v1", "model": "m"})
    assert (r.type, r.base_url) == ("api", "http://x/v1")


@pytest.mark.parametrize("extra", [{}, {"base_url": None}, {"base_url": ""}])
def test_api_runner_requires_base_url(extra):
    with pytest.raises(ValidationError, match="base_url is required for an api runner"):
        RunnerConfig(name="a", model="m", **extra)


def test_agy_runner_needs_no_base_url():
    assert RunnerConfig(name="a", type="agy", model="m").base_url is None
    assert RunnerConfig.model_validate({"name": "a", "type": "agy", "model": "m", "base_url": None}).base_url is None


def test_partial_settings_file_takes_defaults():
    (config_dir()).mkdir(parents=True)
    (config_dir() / "settings.json").write_text('{"port": 9000}', encoding="utf-8")
    s = load_settings()
    assert s.port == 9000
    assert s.bind_host == "0.0.0.0"
    assert s.workspace_root == default_workspace()
    assert len(s.access_token) >= 40


def test_old_settings_file_has_default_assistant():
    path = config_dir() / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"access_token": "test-token"}', encoding="utf-8")
    assistant = load_settings().assistant
    assert (assistant.runner, assistant.default_mode, assistant.max_tool_calls) == (None, "approval", 10)
    assert assistant.groups.model_dump() == {
        "run_control": True, "setup_names": True, "line_repair": True,
        "line_edit": True, "try_prompt": True, "spot_check": True,
    }


def test_runner_config_chunk_size_defaults_to_30():
    assert RunnerConfig(name="x", type="agy", model="m").chunk_size == 30


@pytest.mark.parametrize("bad", [0, 101])
def test_runner_config_refuses_chunk_size_out_of_range(bad):
    with pytest.raises(ValidationError):
        RunnerConfig(name="x", type="agy", model="m", chunk_size=bad)


def test_settings_file_without_chunk_size_loads_30():
    path = config_dir() / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"runners": [{"name": "x", "type": "agy", "model": "m"}]}', encoding="utf-8")
    assert load_settings().runners[0].chunk_size == 30


@pytest.mark.parametrize("bad", [True, False])
def test_runner_config_refuses_boolean_chunk_size(bad):
    with pytest.raises(ValidationError):
        RunnerConfig(name="x", type="agy", model="m", chunk_size=bad)


def test_the_tools_folder_is_this_copys_own_and_never_saved():
    """An update unpacks into a new folder, so a saved path would keep the old folder's tools in use."""
    own = Settings().tool_dir
    save_settings(load_settings().model_copy(update={"tool_dir": Path("old/tools")}))
    path = config_dir() / "settings.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert "tool_dir" not in saved
    path.write_text(json.dumps({**saved, "tool_dir": "old/tools"}), encoding="utf-8")  # written by an earlier build
    assert load_settings().tool_dir == own
