import pytest

from app.core.config import RunnerConfig
from tests.assistant.fakes import ScriptedChat


@pytest.fixture
def ready(app, monkeypatch):
    """The app with an assistant runner set; steps are given by the test through ready.steps."""
    app.state.settings.assistant.runner = 'fake'
    app.state.settings.runners = [RunnerConfig(name='fake', base_url='https://example.org', model='m')]
    runner = ScriptedChat([])
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: runner)
    return runner
