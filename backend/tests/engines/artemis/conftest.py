import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from tests.engines.artemis.helpers import FAKE_GARBRO, FAKE_VNTEXTPATCH


@pytest.fixture
def tools(tmp_path, monkeypatch):
    """GARbro and VNTextPatch replaced by fakes through the `run` callback. `calls` records the `.ast` bytes each
    VNTextPatch call was given (one file per `extractlocal`), `garbro` the entry names each GARbro extract named."""
    plan = tmp_path / "garbro-plan.json"
    plan.write_text("{}")
    monkeypatch.setenv("FAKE_GARBRO_PLAN", str(plan))
    calls, garbro = [], []

    def run(command, cwd):
        if "extractlocal" in command or "insertlocal" in command:
            calls.append([p.read_bytes() for p in sorted(Path(command[2]).glob("*.ast"))])
            done = subprocess.run(
                [sys.executable, str(FAKE_VNTEXTPATCH), *command[1:]],
                cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
        else:  # a GARbro call: the fake replaces the real exe in the command
            if len(command) > 2:
                garbro.append(list(command[2:]))
            done = subprocess.run(
                [sys.executable, str(FAKE_GARBRO), *command[1:]],
                cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
            )
        return done.returncode, done.stdout.splitlines()

    # the real command builders resolve the exe under tool_dir; point them at the fakes so no real tool is needed
    tool_dir = tmp_path / "tools"
    (tool_dir / "GARbro").mkdir(parents=True)
    (tool_dir / "VNTextPatch").mkdir(parents=True)
    (tool_dir / "GARbro" / "GARbro.Console.exe").write_bytes(b"")
    (tool_dir / "VNTextPatch" / "VNTextPatch.exe").write_bytes(b"")
    return SimpleNamespace(plan=plan, calls=calls, garbro=garbro, run=run, settings=Settings(tool_dir=tool_dir))
