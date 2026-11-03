"""The `siglus-ssu` fake wired into `tool.PREFIX`, with the plan and the call log the tests drive.

`plan(**keys)` writes the plan `tests/fake_siglus_ssu.py` reads (its keys are in that file); `calls()` is the argv of
every call the tool made, the prefix left off; `run` is a `Run` that starts the fake the way the real tool is started.
"""

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.engines.bgi.extract import subprocess_run
from app.engines.siglus import tool

FAKE = Path(__file__).parents[2] / "fake_siglus_ssu.py"


@pytest.fixture
def siglus_fake(tmp_path, monkeypatch):
    plan_path, log_path = tmp_path / "siglus-plan.json", tmp_path / "siglus-calls.log"
    plan_path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(tool, "PREFIX", [sys.executable, "-X", "utf8", str(FAKE)])
    monkeypatch.setenv("FAKE_SIGLUS_PLAN", str(plan_path))
    monkeypatch.setenv("FAKE_SIGLUS_LOG", str(log_path))

    def plan(**keys):
        plan_path.write_text(json.dumps(keys, ensure_ascii=False), encoding="utf-8")

    def calls() -> list[list[str]]:
        if not log_path.is_file():
            return []
        return [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]

    return SimpleNamespace(plan=plan, calls=calls, run=subprocess_run)
