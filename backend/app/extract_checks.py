"""Count what the extract agent left in dump/ and clean up its fixed temporary folders."""

import os
import shutil
from pathlib import Path

from app.dumping import count_scripts

LEFTOVERS = ("cxdec-in", "cxdec-out")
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


def _scan(output: Path) -> tuple[int, bool]:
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


def _size(folder: Path) -> int:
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

    count, capped = _scan(agent_dir / "cxdec-out")
    if count:
        message = f"{count} possible scenes were left without a name in cxdec-out"
        if capped:
            message += f" (stopped counting at {SCAN_LIMIT:,} files)"
        events.append(("guard", message, {"unnamed_scenes": count}))

    for name in LEFTOVERS:
        path = agent_dir / name
        link = _is_link(path)
        if not link and not path.exists():
            continue
        size = 0 if link else _size(path)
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
            events.append(("guard", f"The app could not remove {name}; delete it by hand: {path}", {"left": str(path)}))
        elif link:
            events.append(("guard", f"{name} was a link; the app unlinked it and did not follow it", {"unlinked": name}))
        else:
            events.append(("info", f"The app removed {name} ({size} MB)", {"removed": name}))
    return events
