"""Builds up to v0.1.0 kept settings and projects in two AppData folders named GameTranslator. The first start of a
newer one copies both into the data folder and leaves the old ones alone, so an older build still works on its own.

settings.json comes last: until it is there, the copy is not done and the next start begins again.
"""
import json
import logging
import os
import shutil
import socket
import sqlite3
import stat
import sys
from collections.abc import Callable
from contextlib import closing, suppress
from pathlib import Path

from app import tray
from app.core.config import (
    LOCK_FILE,
    SETTINGS_FILE,
    Settings,
    config_dir,
    data_home,
    put_in_place,
    unfinished,
    write_unfinished,
)
from app.project_paths import stored_extracted

logger = logging.getLogger(__name__)

_OLD_NAME = "GameTranslator"
_MARKER = "copied-to.txt"
_LONGEST_PATH = 259  # what Windows opens in the usual form
_RENAME_WAIT_S = 30  # a virus scanner reads thousands of new files


class _CopyFailed(Exception):
    """Not an OSError: copytree collects those and goes on, on a full disk for every file that is left."""


def _old_config() -> Path:
    return (Path(os.environ["APPDATA"]) if sys.platform == "win32" else Path.home() / ".config") / _OLD_NAME


def _old_workspace() -> Path:
    return data_home() / _OLD_NAME / "workspace"


def copy_old_data(say: Callable[[str], None], ask: Callable[[str], bool]) -> None:
    """Called by the start that holds the data folder's lock, before it reads the settings. Ends the start with a
    message when the data cannot be copied: an empty app would look like lost projects."""
    if os.environ.get("GT_CONFIG_DIR") and os.environ.get("GT_WORKSPACE"):  # both places chosen by hand
        return
    data, old = config_dir().absolute(), _old_config()
    settings, projects = data / SETTINGS_FILE, data / "projects"
    if settings.exists() or not (old / SETTINGS_FILE).is_file():
        return
    if projects.exists():
        if unfinished(settings).exists():  # stopped between the two renames
            put_in_place(unfinished(settings), settings, _RENAME_WAIT_S)
        return
    if _is_copied_elsewhere(old / _MARKER, data):
        if ask(f"Your settings and projects were already copied to\n{_copied_to(old / _MARKER)}\n\nTo go on with them, "
               f"choose No and move that folder to\n{data}\nTo copy the data of the older version once more, delete\n{old / _MARKER}\n\n"
               "Start here with no projects?"):
            return
        raise SystemExit(0)
    if not (lock := tray.hold_lock(old / LOCK_FILE)):  # the tray start of v0.1.0 holds it
        raise SystemExit("An older Tsumugi still runs. Quit it and start again.")
    with lock:
        _copy(old, settings, projects, say)


def _copy(old: Path, settings: Path, projects: Path, say: Callable[[str], None]) -> None:
    root, partial, marker = _old_workspace(), projects.with_name("projects.partial"), old / _MARKER
    try:
        saved = json.loads((old / SETTINGS_FILE).read_text(encoding="utf-8"))
        port = Settings.model_validate(saved).port
    except (OSError, ValueError) as e:
        raise SystemExit(f"Tsumugi could not read the settings of the older version, {old / SETTINGS_FILE}.\n\n{e}") from e
    _refuse_running(port)
    is_default = Path(saved.get("workspace_root", root)) == root
    say(f"Tsumugi now keeps everything in one folder:\n{projects.parent}\n\nIt copies your settings and projects there. "
        "This can take some minutes; the browser opens when it is done. The old folders stay as they are.")
    try:
        if is_default and root.is_dir() and not os.environ.get("GT_WORKSPACE"):
            _delete(partial)
            # whole folders: project.db-wal holds the last changes, which a quit does not write into project.db
            shutil.copytree(_any_length(root), partial, copy_function=_copy_file, ignore_dangling_symlinks=True)
            for db in partial.glob("*/project.db"):
                _shorten(db, root)
        kept = {key: value for key, value in saved.items() if not (key == "workspace_root" and is_default)}
        write_unfinished(settings, json.dumps(kept, indent=2))
        marker.write_text(f"{projects.parent}\n\nTsumugi copied the settings and projects of the older version there. "
                          "Delete this file to let a new Tsumugi folder copy them again.\n", encoding="utf-8")
        _refuse_running(port)
        if partial.exists():
            put_in_place(partial, projects, _RENAME_WAIT_S)
        put_in_place(unfinished(settings), settings, _RENAME_WAIT_S)
    except (OSError, _CopyFailed) as e:
        _give_up(projects, partial, marker, unfinished(settings))
        raise SystemExit(f"Tsumugi could not copy your settings and projects to {projects.parent}. Your old data is "
                         f"unchanged. Start again once this is solved:\n\n{e}") from e
    except SystemExit:
        _give_up(projects, partial, marker, unfinished(settings))
        raise


def _give_up(projects: Path, partial: Path, *files: Path) -> None:
    if projects.exists():  # only the last rename is missing; the next start does it
        return
    _delete(partial)
    for file in files:
        with suppress(OSError):
            file.unlink(missing_ok=True)


def _copied_to(marker: Path) -> Path:
    return Path(marker.read_text(encoding="utf-8").partition("\n")[0])


def _is_copied_elsewhere(marker: Path, data: Path) -> bool:
    return marker.is_file() and _copied_to(marker) != data


def _refuse_running(port: int) -> None:
    """A server that still runs would write into the databases while they are copied."""
    if _is_served(port):
        raise SystemExit(f"An older Tsumugi, or another program, still uses port {port}. Quit it and start again.")


def _is_served(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
    except OSError:
        return False
    return True


def _copy_file(source: str, target: str) -> None:
    try:
        shutil.copy2(source, target)
    except OSError as e:
        hint = ("\nThe new path is too long for Windows. Move the Tsumugi folder to a shorter place, such as C:\\Tsumugi."
                if len(target) > _LONGEST_PATH else "")
        raise _CopyFailed(f"{source}\n{e}{hint}") from e


def _any_length(folder: Path) -> str:
    """Windows opens a path over 260 characters, which msg-tool can leave in a dump, only in this form. Not for the
    copy: the app could not read it there."""
    return f"\\\\?\\{folder}" if sys.platform == "win32" else str(folder)


def _shorten(db: Path, root: Path) -> None:
    """The scripts of a project moved along. Not by open_db, which would upgrade the database first."""
    try:
        with closing(sqlite3.connect(db)) as con, con:
            for slug, folder in con.execute("SELECT id, extracted_dir FROM project").fetchall():
                if folder and Path(folder).is_relative_to(root):
                    short = stored_extracted(root / db.parent.name, folder)
                    con.execute("UPDATE project SET extracted_dir = ? WHERE id = ?", (short, slug))
    except sqlite3.Error:  # it was damaged before
        logger.warning("could not read %s", db, exc_info=True)


def _delete(folder: Path) -> None:
    def writable(function, path, _error):  # Windows deletes no read-only file, other systems nothing in such a folder
        with suppress(OSError):
            os.chmod(Path(path).parent, stat.S_IRWXU)
            os.chmod(path, stat.S_IRWXU)
            function(path)

    shutil.rmtree(folder, onexc=writable)
