"""Count what the extract agent left in dump/ and clean up its fixed temporary folders."""

import os
import shutil
from pathlib import Path

from app.dumping import count_scripts

LEFTOVERS = ("cxdec-in", "cxdec-out", "xp3brute-in", "xp3brute-out")
SCAN_LIMIT = 50_000


def _is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def _files(folder: Path):
    for root, dirs, files in os.walk(folder, followlinks=False):
        directory = Path(root)
        for name in dirs[:]:
            try:
                if _is_link(directory / name):
                    dirs.remove(name)
            except OSError:
                dirs.remove(name)
        for name in files:
            path = directory / name
            try:
                if not _is_link(path) and path.is_file():
                    yield path
            except OSError:
                continue


def scan_unnamed(output: Path) -> tuple[int, bool]:
    if _is_link(output) or not output.is_dir():
        return 0, False
    count = visited = 0
    for path in _files(output):
        visited += 1
        if not path.suffix:
            try:
                with path.open("rb") as file:
                    count += file.read(4) in (b"PSB\0", b"mdf\0")
            except OSError:
                pass
        if visited >= SCAN_LIMIT:
            return count, True
    return count, False


def size_mb(folder: Path) -> int:
    size = 0
    for path in _files(folder):
        try:
            size += path.stat().st_size
        except OSError:
            pass
    return round(size / (1024 * 1024))


def after_run_events(agent_dir: Path, dump: Path, stopped: bool) -> list[tuple[str, str, dict]]:
    scripts = count_scripts(dump)
    message = f"dump\\ holds {scripts} script files"
    if stopped:
        message += "; not imported: the run did not end on its own"
    events = [("info", message, {"scripts": scripts})]

    count, capped = scan_unnamed(agent_dir / "cxdec-out")
    if count:
        message = f"{count} possible scenes were left without a name in cxdec-out"
        if capped:
            message += f" (stopped counting at {SCAN_LIMIT:,} files)"
        events.append(("guard", message, {"unnamed_scenes": count}))

    for name in LEFTOVERS:
        if event := remove_leftover(agent_dir, name):
            events.append(event)
    return events


def remove_leftover(parent: Path, name: str) -> tuple[str, str, dict] | None:
    path = parent / name
    link = _is_link(path)
    if not link and not path.exists():
        return None
    size = 0 if link else size_mb(path)
    try:
        if path.is_symlink():
            path.unlink()
        elif link:
            os.rmdir(path)
        else:
            shutil.rmtree(path, ignore_errors=True)
    except OSError:
        pass
    if path.exists() or _is_link(path):
        return ("guard", f"The app could not remove {name}; delete it by hand: {path}", {"left": str(path)})
    if link:
        return ("guard", f"{name} was a link; the app unlinked it and did not follow it", {"unlinked": name})
    return ("info", f"The app removed {name} ({size} MB)", {"removed": name})


# Existing callers of the private helpers remain supported.
_scan = scan_unnamed
_size = size_mb
