import subprocess
from pathlib import Path

from app.core.config import Settings

TOOL_TIMEOUT_S = 600


class ToolMissing(Exception):
    pass


def tool_path(settings: Settings, name: str) -> Path:
    path = settings.tool_dir / name
    if not path.is_file():
        raise ToolMissing(f"{name} not found in {settings.tool_dir}; see tools/README.md")
    return path


def run_tool(settings: Settings, name: str, args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    """Raises CalledProcessError when the tool fails or hangs, so callers handle both the same way."""
    path = tool_path(settings, name)
    try:
        return subprocess.run(
            [str(path), *args], cwd=cwd, capture_output=True, text=True, check=True, timeout=TOOL_TIMEOUT_S
        )
    except subprocess.TimeoutExpired as e:
        raise subprocess.CalledProcessError(-1, e.cmd, "", f"{name} timed out after {TOOL_TIMEOUT_S} s") from e
