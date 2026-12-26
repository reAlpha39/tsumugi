import subprocess
import sys
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from tests.engines.bgi.helpers import FAKE_GARBRO
from tests.fake_msg_tool import install, script_for


@pytest.fixture
def tools(tmp_path, monkeypatch):
    """GARbro and msg-tool replaced by fakes through the `run` callback. `msg_tool(plan)` installs the second one."""
    plan = tmp_path / "garbro-plan.json"
    plan.write_text("{}")
    monkeypatch.setenv("FAKE_GARBRO_PLAN", str(plan))

    def run(command, cwd):  # the fake replaces the real exe in the command
        done = subprocess.run(
            [sys.executable, str(script_for(command, FAKE_GARBRO)), *command[1:]],
            cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
        )
        return done.returncode, done.stdout.splitlines()

    # the real command builders resolve the exe under tool_dir; an empty file there is enough for the fake
    tool_dir = tmp_path / "tools"
    (tool_dir / "GARbro").mkdir(parents=True)
    (tool_dir / "GARbro" / "GARbro.Console.exe").write_bytes(b"")
    return SimpleNamespace(plan=plan, run=run, settings=Settings(tool_dir=tool_dir), msg_tool=install(tmp_path, monkeypatch))
