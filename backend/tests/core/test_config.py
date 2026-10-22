from app.core.config import (
    RunnerConfig,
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


def test_keys_never_written_to_settings():
    s = load_settings()
    save_settings(s.model_copy(update={"runners": [RunnerConfig(name="local", base_url="http://x/v1", model="m")]}))
    set_key("local", "http://x/v1", "sk-secret")
    assert get_key("local", "http://x/v1") == "sk-secret"
    assert "sk-secret" not in (config_dir() / "settings.json").read_text(encoding="utf-8")
    delete_key("local")
    assert get_key("local", "http://x/v1") is None


def test_partial_settings_file_takes_defaults():
    (config_dir()).mkdir(parents=True)
    (config_dir() / "settings.json").write_text('{"port": 9000}', encoding="utf-8")
    s = load_settings()
    assert s.port == 9000
    assert s.bind_host == "0.0.0.0"
    assert s.workspace_root == default_workspace()
    assert len(s.access_token) >= 40
