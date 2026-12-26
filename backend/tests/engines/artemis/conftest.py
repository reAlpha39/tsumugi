import subprocess
import sys
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from tests.engines.artemis.helpers import FAKE_GARBRO


@pytest.fixture
def tools(tmp_path, monkeypatch):
    """GARbro replaced by a fake through the `run` callback. `garbro` records the entry names each extract named."""
    plan = tmp_path / "garbro-plan.json"
    plan.write_text("{}")
    monkeypatch.setenv("FAKE_GARBRO_PLAN", str(plan))
    garbro = []

    def run(command, cwd):
        if len(command) > 2:
            garbro.append(list(command[2:]))
        done = subprocess.run(
            [sys.executable, str(FAKE_GARBRO), *command[1:]],  # the fake replaces the real exe in the command
            cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
        )
        return done.returncode, done.stdout.splitlines()

    # the real command builders resolve the exe under tool_dir; point them at the fake so no real tool is needed
    tool_dir = tmp_path / "tools"
    (tool_dir / "GARbro").mkdir(parents=True)
    (tool_dir / "GARbro" / "GARbro.Console.exe").write_bytes(b"")
    return SimpleNamespace(plan=plan, garbro=garbro, run=run, settings=Settings(tool_dir=tool_dir))
