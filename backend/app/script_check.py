"""Decides whether an extraction attempt's files are real scripts, before anything reaches dump."""

import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.core.config import Settings
from app.core.tools import tool_path
from app.engines.kirikiri import scn
from app.engines.kirikiri.adapter import DESCRAMBLER, _SCRAMBLED
from app.engines.kirikiri.ks_parser import NotText, decode_script
from app.engines.kirikiri.psb import MAGICS, PsbError

NO_NAMES = "no scripts with a real name"
STOPPED = ("cancelled", "timed_out", "deadline")


@dataclass(frozen=True)
class Check:
    passed: bool
    reason: str
    stopped: str | None = None


def descrambler_command(settings: Settings, file: Path) -> list[str]:
    return [str(tool_path(settings, DESCRAMBLER)), str(file)]


def _has_psb_magic(path: Path) -> bool:
    with path.open("rb") as f:
        return f.read(4) in MAGICS


def _copy_into(files: list[Path], folder: Path) -> list[Path]:
    folder.mkdir(parents=True)
    copies = []
    for file in files:
        copy = folder / file.name
        shutil.copyfile(file, copy)
        copies.append(copy)
    return copies


def _check_scn(scns: list[Path]) -> Check | None:
    """None at the first `.scn` that gives an entry; one with no text is fine beside it."""
    first_unreadable = ""
    for file in scns:
        try:
            if scn.read(file.read_bytes()):
                return None
        except PsbError as e:
            first_unreadable = first_unreadable or f"; {file.name}: {e}"
    return Check(False, f"no text in the {len(scns)} .scn{first_unreadable}")


def _check_ks(settings, kss: list[Path], work: Path, run) -> Check | None:
    for copy in _copy_into(kss, work / "ks"):
        if copy.read_bytes().startswith(_SCRAMBLED):
            done = run(descrambler_command(settings, copy), "KirikiriDescrambler", None)
            if done.outcome in STOPPED:
                return Check(False, f"KirikiriDescrambler {done.outcome}", done.outcome)
        try:
            decode_script(copy.read_bytes())
        except NotText:
            return Check(False, f"{copy.name} is not text")
    return None


def check_scripts(settings: Settings, files: list[Path], work: Path, run: Callable) -> Check:
    if not files or any(not f.suffix for f in files):
        return Check(False, NO_NAMES)
    scns = [f for f in files if f.suffix.lower() == ".scn"]
    kss = [f for f in files if f.suffix.lower() == ".ks"]
    magic = sum(_has_psb_magic(f) for f in scns)
    if magic < len(scns):
        return Check(False, f"{len(scns)} .scn, {magic} start with PSB (wrong scheme?)")
    folder = work / "check"
    shutil.rmtree(folder, ignore_errors=True)
    try:
        failed = (scns and _check_scn(scns)) or (kss and _check_ks(settings, kss, folder, run))
        return failed or Check(True, "scripts read")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
