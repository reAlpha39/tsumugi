"""Artemis: scripts read from `.pfs` archives with the bundled GARbro and VNTextPatch (later tasks).

A folder is this engine when it holds an `.exe` and a `*.pfs` whose first three bytes say `pf6` or `pf8`. The
archive's name matters: `.pfs.000` and up are media, and an older `pf2` archive holds no scripts. The scripts are
`.ast`, UTF-8, and the engine reads a loose file before the archived copy, so the patch is a folder of exported
scripts laid over the game's own tree. Detection probes the magic only; whether an archive holds any `.ast` is the
extraction's question.
"""

import hashlib
import json
from pathlib import Path

from app.core.config import Settings
from app.engines.base import EngineAdapter

PFS_MAGICS = (b"pf6", b"pf8")
# Kirikiri's dump and agent extraction refuse an Artemis project with this.
NOTHING_TO_EXTRACT = (
    "Dump by playing and Let an agent extract are Kirikiri's; an Artemis game's scripts come from Extract with bundled tools"
)


def _has_magic(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            return f.read(3) in PFS_MAGICS
    except OSError:
        return False  # a locked or unreadable archive is not evidence of this engine


def pfs_archives(game_path: Path) -> list[Path]:
    """Every script `.pfs` in the folder or one level down, sorted by path."""
    found = (p for p in game_path.glob("*") if p.suffix.lower() == ".pfs")
    below = (p for p in game_path.glob("*/*") if p.suffix.lower() == ".pfs")
    return sorted(p for p in [*found, *below] if _has_magic(p))


def is_ast(rel: str) -> bool:
    return rel.lower().endswith(".ast")


def slots(entry: dict) -> list[str]:
    """A message's speaker slots as the JSON holds them: `names` for two, `name` for one, nothing for narration."""
    if "names" in entry:
        return entry["names"]
    if "name" in entry:
        return [entry["name"]]
    return []


def entry_hash(entry: dict) -> str:
    """Over the raw message, not the masked view, so the export's stale check compares like with like."""
    return hashlib.sha1(
        json.dumps([slots(entry) or None, entry["message"]], ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def _valid_names(names: object) -> bool:
    return isinstance(names, list) and bool(names) and all(isinstance(n, str) and n for n in names)


def _valid(entry: object) -> bool:
    """A message's shape: a string `message`, and at most one of `name` (one slot) or `names` (two or more)."""
    if not isinstance(entry, dict) or not isinstance(entry.get("message"), str):
        return False
    if "name" in entry and "names" in entry:
        return False
    if "name" in entry:
        return isinstance(entry["name"], str) and bool(entry["name"])
    if "names" in entry:
        return _valid_names(entry["names"])
    return True


def read_entries(path: Path) -> list[dict] | None:
    """A sidecar's entries, or None when it is missing, is not UTF-8 JSON, or holds an entry this engine cannot hold.

    A malformed sidecar must not end a whole extraction, and the speaker shape decides how a message exports, so it
    is checked here rather than at the first write.
    """
    try:
        entries = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(entries, list) or not all(_valid(entry) for entry in entries):
        return None
    return entries


class ArtemisAdapter(EngineAdapter):
    @classmethod
    def engine_name(cls) -> str:
        return "artemis"

    @classmethod
    def writes_cp932(cls) -> bool:
        return False  # a `.ast` script stores UTF-8

    @classmethod
    def plain_text(cls) -> bool:
        return True  # an `.ast` message is plain: no markup, a real newline for a break

    @classmethod
    def nothing_to_extract(cls) -> str | None:
        return NOTHING_TO_EXTRACT

    def is_sidecar(self, rel: str) -> bool:
        return is_ast(rel)  # a `.ast` is written whole; the export checks it against its sidecar

    def patch_filename(self) -> str:
        """Empty: the patch is the folder of exported scripts, not a file (see `build_patch`)."""
        return ""

    def __init__(self, settings: Settings):
        self.settings = settings

    def identify(self, game_path: Path) -> bool:
        return bool(pfs_archives(game_path)) and any(p.suffix.lower() == ".exe" for p in game_path.iterdir())

    def import_scripts(self, game_path, extracted_dir, workdir, config, exclude_archives, encrypted, first_import=False):
        raise NotImplementedError

    def export_scripts(self, workdir, config, messages, out_dir):
        raise NotImplementedError

    def build_patch(self, scripts_dir, out_dir, workdir):
        raise NotImplementedError

    def install_patch(self, patch, game_path, needs_dll, installed_name, installed_sha, installed_files=None):
        raise NotImplementedError

    def uninstall_patch(self, game_path, installed_name, installed_sha, installed_dll, installed_files=None):
        raise NotImplementedError
