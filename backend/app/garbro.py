"""GARbro console helpers: parse its archive listing, guard entry names, build bounded command lines."""
import re
import subprocess
from collections.abc import Iterable
from pathlib import Path

from app.core.config import Settings
from app.core.tools import tool_path

GARBRO = "GARbro/GARbro.Console.exe"
COMMAND_LIMIT = 30_000  # under the Windows 32,766 UTF-16 command line limit
UNKNOWN_FORMAT = "unknown format"

_LISTING = re.compile(r"^\s*\d+\s+\[[0-9A-Fa-f]+\]\s+(.+?)\s*$")


def parse_listing(lines: Iterable[str]) -> list[str]:
    return [m.group(1) for line in lines if (m := _LISTING.match(line))]


def unsafe_names(names: Iterable[str]) -> list[str]:
    """Names an archive could use to escape the output folder: absolute, drive or stream (`:`), UNC, NUL or a `..`-like part."""

    def unsafe(name: str) -> bool:
        parts = name.replace("\\", "/").split("/")
        # Win32 strips trailing dots and spaces from each part, so ".. " and "..." climb like "..".
        dotty = any(p != "." and p and not p.rstrip(" .") for p in parts)
        return parts[0] == "" or dotty or any(":" in p or "\x00" in p for p in parts)

    return [n for n in names if unsafe(n)]


def extract_failed(returncode: int, lines: list[str], summary: dict | None = None) -> bool:
    """An error ends an extracting call early, and only the last line says so: GARbro exits 0. The script before that
    line may be cut off. A healthy call prints nothing but `Extracting <name> ...`."""
    return returncode != 0 or bool(lines) and not lines[-1].startswith("Extracting ")


def not_written(folder: Path, names: Iterable[str]) -> list[str]:
    """The entries GARbro was asked for under `folder` and did not write. A `\\` in a name is a folder on every OS."""
    return [n for n in names if not folder.joinpath(*n.replace("\\", "/").split("/")).is_file()]


def pick_scripts(names: list[str]) -> list[str]:
    for ext in (".scn", ".ks"):
        found = [n for n in names if n.lower().endswith(ext)]
        if found:
            return found
    return []


def list_command(settings: Settings, archive: Path) -> list[str]:
    return [str(tool_path(settings, GARBRO)), str(archive)]


def extract_commands(settings: Settings, archive: Path, names: list[str]) -> list[list[str]]:
    head = list_command(settings, archive)
    commands: list[list[str]] = []
    batch: list[str] = []
    for name in names:
        if batch and len(subprocess.list2cmdline([*head, *batch, name])) > COMMAND_LIMIT:
            commands.append([*head, *batch])
            batch = []
        batch.append(name)
    if batch:
        commands.append([*head, *batch])
    return commands
