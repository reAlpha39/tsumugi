import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from tests.engines.bgi.helpers import BYTES, FAKE_GARBRO, FAKE_VNTEXTPATCH, FIXTURES


@pytest.fixture
def tools(tmp_path, monkeypatch):
    """GARbro and VNTextPatch replaced by fakes through the `run` callback; `calls` records the `.bgi` files each
    extractlocal call was given."""
    plan = tmp_path / "garbro-plan.json"
    plan.write_text("{}")
    monkeypatch.setenv("FAKE_GARBRO_PLAN", str(plan))
    monkeypatch.setenv("FAKE_VNTEXTPATCH_KNOWN", str(FIXTURES))
    calls = []

    def run(command, cwd):
        if "extractlocal" in command:
            given = [p.read_bytes() for p in Path(command[2]).glob("*.bgi")]
            calls.append([BYTES.get(data, "other") for data in given])
            done = subprocess.run(
                [sys.executable, str(FAKE_VNTEXTPATCH), *command[1:]],
                cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
        else:  # a GARbro call: the fake replaces the real exe in the command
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
    return SimpleNamespace(plan=plan, calls=calls, run=run, settings=Settings(tool_dir=tool_dir))
