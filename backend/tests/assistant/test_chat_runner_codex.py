import pytest

from app.assistant.engine import AssistantRunnerError, resolve_chat_runner
from app.core.config import AssistantSettings, RunnerConfig, Settings


def test_assistant_refuses_codex_runner():
    settings = Settings(runners=[RunnerConfig(name="cx", type="codex", model="m")],
                        assistant=AssistantSettings(runner="cx"))
    with pytest.raises(AssistantRunnerError, match="A Codex runner cannot be used for the assistant."):
        resolve_chat_runner(settings)
