"""A second try at an archive our own reader cannot open: GARbro, then msg-tool.

For the engines whose archives we read ourselves (Yu-ris, AdvHD, NScripter2, CatSystem2, Hibiki). It is all or nothing:
a tool that gives only part of the wanted entries counts as failed, because a scene that is quietly missing is worse than
an archive that is named as unread. The caller checks the names as it checks those from its own reader.
"""

import subprocess
import tempfile
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from time import monotonic

from app import garbro, msg_tool
from app.core.config import Settings
from app.core.proc import NEW_GROUP, ToolStillRunning, kill_tree, tracked
from app.core.tools import TOOL_TIMEOUT_S
from app.engines.base import ImportFailed
from app.engines.bgi.extract import Log, Run, _decode, _extract, _list, _local, scratch
from app.engines.import_log import EventLog, ImportCancelled

Wanted = Callable[[str], bool]  # is asked with `/` between folders
# `unpack(archive, wanted, reason)`: every wanted entry by its name in the archive, `{}` when it holds none. `reason` is
# why our reader failed; the `ImportFailed` raised when no tool opens the archive starts with it.
Unpack = Callable[[Path, Wanted, str], dict[str, bytes]]

_POLL_S = 0.2


class _Failed(Exception):
    pass


def no_tools(archive: Path, wanted: Wanted, reason: str) -> dict[str, bytes]:
    raise ImportFailed(archive.name, 0, reason)


def with_tools(settings: Settings, work: Path, run: Run, log: Log) -> Unpack:
    """`work` is a folder of the project: the tools write under it, never into the game folder."""

    def unpack(archive: Path, wanted: Wanted, reason: str) -> dict[str, bytes]:
        log(f"Could not open {archive.name} ({reason}); trying GARbro, then msg-tool")
        work.mkdir(parents=True, exist_ok=True)
        try:
            return tried(archive, wanted, reason)
        finally:
            with suppress(OSError):  # it still holds the files of a tool that could not be stopped
                work.rmdir()

    def tried(archive: Path, wanted: Wanted, reason: str) -> dict[str, bytes]:
        said, empty = [], None
        for name, exe, attempt in (("GARbro", garbro.GARBRO, _by_garbro), ("msg-tool", msg_tool.MSG_TOOL, _by_msg_tool)):
            if not (settings.tool_dir / exe).is_file():
                said.append(f"{name} is missing")
                continue
            try:
                with scratch(work) as folder:
                    got = attempt(settings, archive, wanted, folder, run, log)
            except ToolStillRunning:
                raise
            except (_Failed, OSError) as e:
                said.append(f"{name} {e}" if isinstance(e, _Failed) else f"{name} could not be used: {e}")
                continue
            if got:
                log(f"{name} opened {archive.name}: {len(got)} script(s)")
                return got
            empty = empty or name
        if empty:
            log(f"{empty} opened {archive.name}: no script in it")
            return {}
        raise ImportFailed(archive.name, 0, "; ".join([reason, *said]))

    return unpack


def for_import(settings: Settings, workdir: Path, log: EventLog, cancelled: Callable[[], bool] | None) -> Unpack:
    """For the engines whose import opens the archives itself, without an extraction job."""
    return with_tools(settings, workdir / "unpack", stoppable(cancelled), lambda message: log.add("info", message))


def build_refuses(archives: list[str]) -> str:
    it = "it" if len(archives) == 1 else "them"
    return (f"Build will refuse: it has to read {', '.join(archives)} itself, and only another tool could open {it}")


def none_found(archive: Path, reason: str) -> ImportFailed:
    """For an archive that is known to hold scripts and that a tool opened without finding one: dropping it would leave
    the story out."""
    return ImportFailed(archive.name, 0, f"{reason}; another tool opened it and found no script")


def all_failed(failures: list[ImportFailed]) -> ImportFailed:
    """One error that names every archive that could not be read."""
    if len(failures) == 1:
        return failures[0]
    named = "; ".join(f"{f.relative_path} ({f.reason})" for f in failures)
    return ImportFailed("", 0, f"{len(failures)} archives could not be read: {named}")


def _by_garbro(settings: Settings, archive: Path, wanted: Wanted, folder: Path, run: Run, log: Log) -> dict[str, bytes]:
    names = _list(settings, archive, folder, run)
    if not names:
        raise _Failed("could not open it")
    picked = {name: name.replace("\\", "/") for name in names if wanted(name.replace("\\", "/"))}
    if garbro.unsafe_names(picked):
        raise _Failed(f"found an unsafe entry name in it: {garbro.unsafe_names(picked)[0]}")
    if len({name.lower() for name in picked.values()}) != sum(name in picked for name in names):
        raise _Failed("found two scripts of one name in it")
    if picked and (_extract(settings, archive, list(picked), folder, run) is not True
                   or garbro.not_written(folder, picked)):
        raise _Failed("could not unpack all of its scripts")
    return {name: (folder / _local(raw)).read_bytes() for raw, name in picked.items()}


def _by_msg_tool(settings: Settings, archive: Path, wanted: Wanted, folder: Path, run: Run, log: Log) -> dict[str, bytes]:
    printed: list[str] = []

    def kept(command: list[str], cwd: Path) -> tuple[int, list[str]]:
        returncode, lines = run(command, cwd)
        printed[:] = lines
        return returncode, lines

    out = folder / "out"
    names = msg_tool.unpack(settings, archive, out, kept, log)
    if names is None:
        raise _Failed("could not open it")
    if msg_tool.not_there(printed, archive, len(names)):  # `unpack` logged the counts
        raise _Failed("could not unpack all of its files")
    return {name: (out / name).read_bytes() for name in names if wanted(name)}


def stoppable(cancelled: Callable[[], bool] | None) -> Run:
    """The `run` callback for an import that has no job runner. Stop kills the tool and raises `ImportCancelled`; a tool
    that hangs is a failed call."""

    def run(command: list[str], cwd: Path) -> tuple[int, list[str]]:
        with tempfile.TemporaryFile() as output:
            proc = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                                    **NEW_GROUP)
            with tracked(proc):
                try:
                    returncode = _wait(proc, cancelled)
                finally:
                    if proc.poll() is None:
                        _kill(proc)
            output.seek(0)
            return (-1, []) if returncode is None else (returncode, _decode(output.read()).splitlines())

    return run


def _wait(proc: subprocess.Popen, cancelled: Callable[[], bool] | None) -> int | None:
    """The exit code, or None at the time limit."""
    end = monotonic() + TOOL_TIMEOUT_S
    while monotonic() < end:
        with suppress(subprocess.TimeoutExpired):
            return proc.wait(timeout=_POLL_S)
        if cancelled is not None and cancelled():
            raise ImportCancelled()
    return None


def _kill(proc: subprocess.Popen) -> None:
    try:
        kill_tree(proc)
        proc.wait(timeout=10)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ToolStillRunning(f"{Path(proc.args[0]).name} could not be stopped: {e}") from e
