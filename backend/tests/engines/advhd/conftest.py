import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from tests.engines.advhd.helpers import FIXTURES, UNPINNED_CONFIG

FAKE_VNTEXTPATCH = Path(__file__).parents[2] / "fake_advhd_vntextpatch.py"


@pytest.fixture
def tools(tmp_path, monkeypatch):
    """VNTextPatch replaced by its fake through the `run` callback; `calls` records each command."""
    monkeypatch.setenv("FAKE_VNTEXTPATCH_KNOWN", str(FIXTURES))
    calls = []

    def run(command, cwd):
        calls.append(command)
        config = Path(command[0]).with_name("VNTextPatch.exe.config")  # the pin the real tool would read
        done = subprocess.run(
            [sys.executable, str(FAKE_VNTEXTPATCH), *command[1:]], cwd=cwd, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
            env={**os.environ, "FAKE_VNTEXTPATCH_CONFIG": str(config)},
        )
        return done.returncode, done.stdout.splitlines()

    tool_dir = tmp_path / "tools"
    (tool_dir / "VNTextPatch").mkdir(parents=True)
    (tool_dir / "VNTextPatch" / "VNTextPatch.exe").write_bytes(b"")
    (tool_dir / "VNTextPatch" / "VNTextPatch.exe.config").write_text(UNPINNED_CONFIG, encoding="utf-8")
    return SimpleNamespace(calls=calls, run=run, settings=Settings(tool_dir=tool_dir))
