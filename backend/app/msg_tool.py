"""msg-tool, the second static unpacker (tools/README.md): its command, its result, and names for hashed files.

It exits 0 even when files fail, so only its last line tells how it went. It can only unpack a whole archive."""
import gzip
import hashlib
import logging
import math
import re
import shutil
import zlib
from collections.abc import Callable
from pathlib import Path

from app.core.config import Settings
from app.core.proc import ToolStillRunning
from app.core.tools import ToolMissing, tool_path

MSG_TOOL = "msg-tool/msg_tool.exe"
NAMES = "msg-tool/names.txt.gz"
LIMIT_S = 180  # for one Kirikiri archive; the games measured took 5 to 8 seconds
KIRIKIRI_FLAGS = ("--xp3-no-mdf-decompress", "--xp3-no-simple-crypt")  # without them a script differs from its original
SPACE_FACTOR = 2.2
SPACE_SPARE = 1024**3  # a small BGI archive grew 10.7 times
MISSING = "msg-tool is not installed"

_SUMMARY = re.compile(r"OK: (\d+), Ignored: \d+, Error: (\d+), Warning: \d+")
_HASH = re.compile(r"[0-9a-f]{64}")
_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")

logger = logging.getLogger(__name__)


def unpack_command(settings: Settings, archive: Path, folder: Path, *flags: str) -> list[str]:
    """Unpacks into `folder`. msg-tool drops the last extension of the folder it is given, so one is added."""
    return [str(tool_path(settings, MSG_TOOL)), "unpack", *flags, str(archive), f"{folder}.x"]


def failed(returncode: int, lines: list[str], summary: dict | None = None) -> bool:
    last = _SUMMARY.fullmatch(lines[-1].strip()) if lines else None
    return returncode != 0 or last is None or last[2] != "0"


def not_there(lines: list[str], archive: Path, files: int) -> str | None:
    """What to say when msg-tool counted more files than are on disk. `OK` counts the archive too."""
    counted = int(_SUMMARY.fullmatch(lines[-1].strip())[1]) - 1
    if counted <= files:
        return None
    return f"msg-tool counted {counted} files in {archive.name} and {files} are there; two names may differ only in case"


def hashed_name(name: str) -> str:
    """The name an Hxv4 archive stores in place of `name`. The game lower-cases `A` to `Z` only, unlike `str.lower`."""
    return hashlib.blake2s((name.translate(_LOWER) + "xp3hnp").encode("utf-16-le")).hexdigest()


def name_hashed_files(settings: Settings, folder: Path) -> int:
    """Renames the files under `folder` that are still named by a hash and are in the names list."""
    hashed = [p for p in folder.rglob("*") if _HASH.fullmatch(p.name.lower()) and p.is_file()]
    if not hashed:
        return 0
    try:
        with gzip.open(settings.tool_dir / NAMES, "rt", encoding="utf-8") as f:
            names = {hashed_name(name): name for name in f.read().splitlines()}
    except (OSError, EOFError, zlib.error, UnicodeDecodeError) as e:
        logger.warning("the names list of msg-tool could not be read: %s", e)
        return 0
    named = 0
    for path in hashed:
        name = names.get(path.name.lower())
        if not name or path.with_name(name).exists():
            continue
        try:
            path.rename(path.with_name(name))
            named += 1
        except OSError as e:  # it keeps its hash, and the scene check that follows counts it
            logger.warning("%s could not be renamed to %s: %s", path.name, name, e)
    return named


def unpack(settings: Settings, archive: Path, folder: Path, run: Callable[[list[str], Path], tuple[int, list[str]]],
           log: Callable[[str], None]) -> list[str] | None:
    """Unpacks `archive` into `folder` and lists the files, `/`-separated; None, with the reason logged, when it failed."""
    folder.mkdir(parents=True, exist_ok=True)
    needed = archive.stat().st_size * SPACE_FACTOR + SPACE_SPARE
    if shutil.disk_usage(folder).free < needed:
        log(f"msg-tool was not tried on {archive.name}: it needs {math.ceil(needed / 1024**2)} MB free")
        return None
    try:
        returncode, lines = run(unpack_command(settings, archive, folder), folder.parent)
    except ToolMissing:
        log(f"{MISSING}, so it was not tried on {archive.name} (see tools/README.md)")
        return None
    except ToolStillRunning:
        raise
    except OSError as e:
        log(f"msg-tool could not run on {archive.name}: {e}")
        return None
    if failed(returncode, lines):
        log(f"msg-tool could not unpack {archive.name}: {lines[-1] if lines else 'no output'}")
        return None
    names = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())
    if not names:
        log(f"msg-tool found no files in {archive.name}")
        return None
    log(f"msg-tool unpacked {len(names)} files from {archive.name}")
    if missing := not_there(lines, archive, len(names)):
        log(missing)
    return names
