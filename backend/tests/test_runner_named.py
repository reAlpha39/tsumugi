import json
import sys

from app.core.config import SETTINGS_FILE, RunnerConfig, Settings, config_dir, load_settings
from app.translation.pipeline import runner_named

AGY_RUNNER = RunnerConfig(name="a", type="agy", model="m")


def test_runner_named_passes_the_agy_switch():
    settings = Settings(runners=[AGY_RUNNER], agy_path=sys.executable, cli_custom_agent={"agy": True})
    assert "--agent=tsumugi-runner" in runner_named(settings, "a").command("x")


def test_a_missing_key_means_cli_default():
    settings = Settings(runners=[AGY_RUNNER], agy_path=sys.executable)
    assert not any(a.startswith("--agent") for a in runner_named(settings, "a").command("x"))


def test_old_settings_file_loads_with_cli_default():
    path = config_dir() / SETTINGS_FILE
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"access_token": "t"}
    data.pop("cli_custom_agent", None)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    assert load_settings().cli_custom_agent == {}


def test_runner_named_guard_defaults_off():
    settings = Settings(runners=[AGY_RUNNER], agy_path=sys.executable)
    assert runner_named(settings, "a")._guard is False


def test_runner_named_passes_the_guard():
    settings = Settings(runners=[AGY_RUNNER], agy_path=sys.executable, cli_content_guard={"agy": True})
    assert runner_named(settings, "a")._guard is True
