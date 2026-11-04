"""`tool.run_sync`: the build's own tracked call, since a build is a synchronous route with no job to stop it.

The fake CLI from `conftest.py` is the tool: its key lines must not reach a log, and a call that outlives its timeout
must leave no process behind.
"""

import sys
from pathlib import Path

import pytest

from app.core import proc as procs
from app.core.tools import ToolMissing
from app.engines.siglus import tool

FAKE = Path(__file__).parents[2] / "fake_siglus_ssu.py"


@pytest.fixture
def no_siglus_ssu(monkeypatch):
    """The real prefix with the package missing, as on a machine that skipped requirements.txt."""
    monkeypatch.setattr(tool, "PREFIX", list(tool.DEFAULT_PREFIX))
    monkeypatch.setattr(tool.importlib.util, "find_spec", lambda name: None)


@pytest.fixture
def tracked(monkeypatch):
    """Records every process `procs.tracked` was entered with, the real one still entered."""
    entered = []
    real = procs.tracked

    def spy(proc):
        entered.append(proc)
        return real(proc)

    monkeypatch.setattr(procs, "tracked", spy)
    return entered


def test_run_sync_refuses_a_missing_tool_without_spawning_anything(no_siglus_ssu, monkeypatch, tmp_path):
    spawned = []
    monkeypatch.setattr(tool.subprocess, "Popen", lambda *a, **k: spawned.append(a))
    with pytest.raises(ToolMissing, match="pip install -r backend/requirements.txt"):
        tool.run_sync(tool.command("-x", "Scene.pck", str(tmp_path)), tmp_path)
    assert spawned == []


def test_run_sync_runs_a_replaced_prefix(siglus_fake, tmp_path):
    """A fake CLI needs no package: the install check is a no-op once `PREFIX` is replaced."""
    siglus_fake.plan(profile=2)
    returncode, _ = tool.run_sync(tool.command("--const-profile", "2", "-x", "Scene.pck", str(tmp_path)), tmp_path)
    assert returncode == 0


def test_run_sync_returns_the_exit_code_and_scrubbed_lines(siglus_fake, tracked, tmp_path):
    siglus_fake.plan(profile=2)
    returncode, lines = tool.run_sync(tool.command("--const-profile", "2", "-x", "Scene.pck", str(tmp_path)),
                                      tmp_path)
    assert returncode == 0
    assert lines and not any("key source" in line.lower() for line in lines)
    assert any(line.startswith("Output: ") for line in lines)
    assert len(tracked) == 1
    assert tracked[0].poll() is not None


def test_run_sync_returns_a_failing_exit_code(siglus_fake, tmp_path):
    siglus_fake.plan(profile=2, fail="x")
    returncode, lines = tool.run_sync(tool.command("--const-profile", "2", "-x", "Scene.pck", str(tmp_path)),
                                      tmp_path)
    assert returncode == 2
    assert any("cannot unpack" in line for line in lines)


def test_run_sync_kills_a_tool_that_outlives_its_timeout(siglus_fake, tracked, tmp_path):
    siglus_fake.plan(profile=2, sleep=5)
    returncode, lines = tool.run_sync(tool.command("--const-profile", "2", "-x", "Scene.pck", str(tmp_path)),
                                      tmp_path, timeout=0.3)
    assert returncode == -1
    assert lines == ["timed out after 0.3 s"]
    assert len(tracked) == 1
    assert tracked[0].poll() is not None  # the process tree was killed, not left running
    assert tracked[0].returncode is not None
