"""GARbro and msg-tool fakes for the engines that ask them only when our own reader fails."""
import json
import os
import subprocess
import sys
from pathlib import Path

from app.core.config import Settings
from app.engines import unpack
from tests import fake_msg_tool

FAKE_GARBRO = Path(__file__).with_name("fake_garbro.py")


class World:
    """Neither tool is there until a test sets its plan."""

    def __init__(self, tmp_path: Path, monkeypatch):
        self.settings = Settings(tool_dir=tmp_path / "tools")
        self.work, self.folder, self.said, self.commands = tmp_path / "work", tmp_path, [], []
        self._plan = tmp_path / "garbro-plan.json"
        self._msg_tool = fake_msg_tool.install(tmp_path, monkeypatch)
        monkeypatch.setenv("FAKE_GARBRO_PLAN", str(self._plan))

    def garbro(self, plan: dict) -> None:
        exe = self.settings.tool_dir / "GARbro" / "GARbro.Console.exe"
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_bytes(b"")
        self._plan.write_text(json.dumps(plan, default=list), encoding="utf-8")

    def msg_tool(self, plan: dict) -> Path:
        return self._msg_tool(plan)

    def run(self, command: list[str], cwd: Path) -> tuple[int, list[str]]:
        self.commands.append(command)
        fake = fake_msg_tool.script_for(command, FAKE_GARBRO)
        done = subprocess.run([sys.executable, str(fake), *command[1:]], cwd=cwd, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, env=os.environ, timeout=60)
        return done.returncode, done.stdout.decode("utf-8").splitlines()

    def tools(self) -> unpack.Unpack:
        return unpack.with_tools(self.settings, self.work, self.run, self.said.append)

    def unpack(self, name: str, wanted, reason: str = "bad header") -> dict[str, bytes]:
        archive = self.folder / name
        archive.write_bytes(b"not ours")
        return self.tools()(archive, wanted, reason)
