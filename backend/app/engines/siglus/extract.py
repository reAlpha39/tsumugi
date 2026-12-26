"""Reading a Siglus game's `Scene.pck`: verify it round-trips, unpack it, then write each scene's text map.

The first call is a round-trip test of the archive: `siglus-ssu` decompiles every scene, compares the result with the
original sources embedded in the archive, and reports the const profile it needs. Both later calls take that profile,
so an archive that does not round-trip unchanged ends the extraction here rather than producing text maps that do not
line up with the scene.

Every subprocess goes through the `run` callback, which the caller supplies: the extraction job passes a stop-aware
runner (Stop kills the tool), and `subprocess_run` is the plain default, where a hung tool ends at `TOOL_TIMEOUT_S`.
Nothing is written to disk but a scratch folder under `work`; the caller decides where the result goes.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.engines.base import ImportFailed
from app.engines.bgi.extract import subprocess_run
from app.engines.siglus import tool

STATUS_VERIFIED = frozenset({"EXACT", "PAYLOAD_SAME"})  # the rebuilt archive is byte-identical, or its payload is
MAX_PROFILE = 18  # `--const-profile` takes 0 to 18; a release may renumber them, so check that before an upgrade
SCENE_SUFFIX = ".ss"
NO_RESULT = "no result"

# `run(command, cwd)` returns (exit code, output lines). The caller wires this to its stop-aware runner.
Run = Callable[[list[str], Path], "tuple[int, list[str]]"]
Log = Callable[[str], None]


@dataclass(frozen=True)
class Unpacked:
    """The one folder `-x` wrote, the const profile the archive needs, and how many `.ss` scenes it holds."""
    folder: Path
    profile: int
    scenes: int


def _tail(lines: list[str]) -> str:
    """The tool's last three non-empty lines, with its key lines dropped: no key bytes reach a log or a message."""
    return "; ".join([line.strip() for line in tool.scrub(lines) if line.strip()][-3:])


def _failed(pck: Path, step: str, returncode: int, lines: list[str]) -> ImportFailed:
    return ImportFailed(pck.name, 0, f"siglus-ssu {step} failed (exit {returncode}): {_tail(lines)}")


def _read_report(path: Path, pck: Path, lines: list[str]) -> dict:
    """The report of the round-trip test, read whether or not that call exited 0: a non-zero exit that still wrote a
    report is judged by the report. A missing or unreadable one is reported with the tool's own output."""
    try:
        report = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise ImportFailed(pck.name, 0, f"siglus-ssu wrote no report that can be read: {_tail(lines)}") from None
    if not isinstance(report, dict):
        raise ImportFailed(pck.name, 0, f"siglus-ssu wrote no report that can be read: {_tail(lines)}")
    return report


def _verified(report: dict, pck: Path) -> int:
    """The const profile from the report, or an `ImportFailed` naming what the report said instead."""
    results = report.get("results")
    first = results[0] if isinstance(results, list) and results else None
    first = first if isinstance(first, dict) else {}
    status = first.get("status", NO_RESULT)
    detail = first.get("detail", NO_RESULT)
    profile = first.get("profile")
    if status in STATUS_VERIFIED and isinstance(profile, int) and not isinstance(profile, bool) \
            and 0 <= profile <= MAX_PROFILE:
        return profile
    raise ImportFailed("", 0, f"siglus-ssu could not verify {pck.name}: status {status}, {detail}. A Scene.pck with "
                              "no embedded original sources is skipped by that check and cannot be extracted yet")


def extract_scenes(pck: Path, work: Path, log: Log, run: Run = subprocess_run) -> Unpacked:
    """The three calls: verify the archive, unpack it, then write the `.dat.csv` text maps beside its scenes."""
    work.mkdir(parents=True, exist_ok=True)
    report_path = work / "report.json"
    returncode, lines = run(tool.command("test", "--report-json", str(report_path), str(pck)), work)
    profile = _verified(_read_report(report_path, pck, lines), pck)
    log(f"Const profile {profile}")

    base = work / "unpacked"
    base.mkdir()
    returncode, lines = run(tool.command("--const-profile", str(profile), "-x", str(pck), str(base)), work)
    if returncode != 0:
        raise _failed(pck, "-x", returncode, lines)
    folders = [path for path in base.iterdir() if path.is_dir()]
    if len(folders) != 1:
        raise ImportFailed(pck.name, 0, f"siglus-ssu -x left {len(folders)} output folders, expected exactly one")
    folder = folders[0]
    scenes = sorted(folder.rglob(f"*{SCENE_SUFFIX}"))
    if not scenes:
        raise ImportFailed(pck.name, 0, "siglus-ssu -x wrote no .ss source")

    returncode, lines = run(tool.command("--const-profile", str(profile), "-m", str(folder), "--angou", str(pck)),
                            work)
    if returncode != 0:
        raise _failed(pck, "-m", returncode, lines)
    log(f"Extracted {len(scenes)} scenes")
    return Unpacked(folder, profile, len(scenes))
