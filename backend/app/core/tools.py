import subprocess
from pathlib import Path

from app.core.config import Settings


class ToolMissing(Exception):
    pass


def tool_path(settings: Settings, name: str) -> Path:
    path = settings.tool_dir / name
    if not path.is_file():
        raise ToolMissing(f"{name} not found in {settings.tool_dir}; see tools/README.md")
    return path


def run_tool(settings: Settings, name: str, args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    path = tool_path(settings, name)
    return subprocess.run([str(path), *args], cwd=cwd, capture_output=True, text=True, check=True)
