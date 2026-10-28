import pytest

from app.core.agy import NO_AGY, AgyPathError
from app.core.config import RunnerConfig, Settings
from app.db.models import Project
from app.translation.agy_runner import AgyRunner, MAX_PROMPT_CHARS, NO_USABLE_ENTRY
from app.translation.pipeline import prompt_limit, runner_for, runner_named
from app.translation.runners import ApiRunner


@pytest.fixture
def settings():
    return Settings(runners=[
        RunnerConfig(name="api", base_url="http://example.test/v1", model="m"),
        RunnerConfig(name="agy", type="agy", model="m"),
    ])


def test_runner_named_api(settings, monkeypatch):
    monkeypatch.setattr("app.translation.pipeline.get_key", lambda *args: None)
    assert isinstance(runner_named(settings, "api"), ApiRunner)


def test_runner_named_unknown(settings):
    with pytest.raises(LookupError, match="^no runner named missing$"):
        runner_named(settings, "missing")


def test_runner_named_agy(settings, monkeypatch):
    monkeypatch.setattr("app.translation.pipeline.resolve_agy", lambda path: "/agy")
    assert isinstance(runner_named(settings, "agy"), AgyRunner)


def test_runner_named_agy_missing(settings, monkeypatch):
    monkeypatch.setattr("app.translation.pipeline.resolve_agy", lambda path: None)
    with pytest.raises(AgyPathError, match=NO_AGY):
        runner_named(settings, "agy")


def test_prompt_limit(settings):
    assert prompt_limit(settings, "agy") == MAX_PROMPT_CHARS == 30_000
    assert prompt_limit(settings, "api") is None
    with pytest.raises(LookupError, match="^no runner named missing$"):
        prompt_limit(settings, "missing")


def test_autofix_falls_back_to_draft(settings, monkeypatch):
    monkeypatch.setattr("app.translation.pipeline.get_key", lambda *args: None)
    project = Project(stage_runners={"draft": "api"})
    assert runner_for(settings, project, "autofix").name == "api"


def test_no_usable_entry_constant():
    assert NO_USABLE_ENTRY == "agy reply had no usable entry"
