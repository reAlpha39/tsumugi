"""Command and summary parsing for the optional xp3-brute extractor (tools/README.md says why it is not bundled)."""
import re
from collections.abc import Iterable
from pathlib import Path

from app.core.config import Settings
from app.core.tools import tool_path

XP3BRUTE = "xp3-brute/xp3brute.exe"
_SUMMARY = re.compile(r"^summary total=(\d+) solved=(\d+) unresolved=(\d+)(?:\s|$)")


def unpack_command(settings: Settings, archive: Path, out: Path, exe: Path, modules: Path) -> list[str]:
    return [str(tool_path(settings, XP3BRUTE)), "unpack", str(archive), str(out), "--exe", str(exe),
            "--filter-exe", str(modules), "--no-hx-name-bootstrap", "--no-progress"]


def parse_summary(lines: Iterable[str]) -> tuple[int, int, int] | None:
    result = None
    for line in lines:
        if match := _SUMMARY.match(line):
            result = tuple(map(int, match.groups()))
    return result


def fails(returncode, tail, summary) -> bool:
    parsed = parse_summary(tail)
    return returncode != 0 or parsed is None or parsed[1] == 0
