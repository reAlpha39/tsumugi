"""Artemis: scripts read from `.pfs` archives with the bundled GARbro and VNTextPatch (later tasks).

A folder is this engine when it holds an `.exe` and a `*.pfs` whose first three bytes say `pf6` or `pf8`. The
archive's name matters: `.pfs.000` and up are media, and an older `pf2` archive holds no scripts. The scripts are
`.ast`, UTF-8, and the engine reads a loose file before the archived copy, so the patch is a folder of exported
scripts laid over the game's own tree. Detection probes the magic only; whether an archive holds any `.ast` is the
extraction's question.
"""

import hashlib
import json
import logging
import shutil
from pathlib import Path

from app.core.config import Settings
from app.engines.artemis.markup import UnknownMarkup, to_plain
from app.engines.base import (
    EngineAdapter,
    ExtractedFile,
    ExtractedMessage,
    ImportFailed,
    ImportResult,
    NeedsExtraction,
)
from app.engines.bgi.adapter import named
from app.engines.kirikiri.adapter import _safe_relative, _stage_bytes
from app.engines.yuris.adapter import _folder_files

PFS_MAGICS = (b"pf6", b"pf8")
# Kirikiri's dump and agent extraction refuse an Artemis project with this.
NOTHING_TO_EXTRACT = (
    "Dump by playing and Let an agent extract are Kirikiri's; an Artemis game's scripts come from Extract with bundled tools"
)
# Every script came back as a stub: the game keeps its story text outside its scripts, so BGI's "nothing read" would
# be built from an empty `unreadable` list and explain nothing.
NO_TEXT = (
    "no .ast script holds Japanese text: this game keeps its story text outside its scripts, which Tsumugi does not read"
)

logger = logging.getLogger(__name__)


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


def _check_unique_rels(rels: list[str]) -> None:
    """Two rels that differ only in case are one file on Windows, so each whole lower-cased rel must be unique."""
    seen: set[str] = set()
    for rel in rels:
        key = _safe_relative(rel).lower()
        if key in seen:
            raise ImportFailed(rel, 0, f"duplicate script name: {key}")
        seen.add(key)


def _messages(entries: list[dict]) -> list[ExtractedMessage]:
    """One message per sidecar entry, `ordinal` being its index.

    `source_raw` is the masked view (`app.engines.artemis.markup`): ruby becomes a `base《reading》` hint and a font tag
    a `[Tn]` placeholder, since a write would destroy either. `source_hash` stays over the raw message, so the export's
    stale check compares like with like. A message holding markup this engine does not know raises `UnknownMarkup`: it
    would otherwise be translated around and written back over the game's own markup.

    The speaker is slot one. A message's slots are alternative display names for one character (`鈴芽` / `少女`), and
    slot one is the identity the game looks a character up by, so it is what a `Line` resolves on.
    """
    messages = []
    for i, entry in enumerate(entries):
        names = slots(entry)
        view, _ = to_plain(entry["message"])
        messages.append(ExtractedMessage(i, "dialogue" if names else "narration", names[0] if names else None, view,
                                         entry_hash(entry)))
    return messages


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

    def import_scripts(
        self,
        game_path: Path,
        extracted_dir: Path | None,
        workdir: Path,
        config: dict,
        exclude_archives: frozenset[str],
        encrypted: bool | None,
        first_import: bool = False,
    ) -> ImportResult:
        """Stage every readable script of the extracted folder with its JSON sidecar beside it.

        The folder is what the extraction job filled (`extract.py`); this only reads it, so no tool runs and no archive
        is opened. A script whose JSON is missing or unusable is named in `unreadable` and skipped, because one bad
        scene must not cost the whole import; a stub scene (`[]`) is skipped quietly, and every script coming back a
        stub is `NO_TEXT`, since importing nothing would orphan every line the project has. `game_path`,
        `exclude_archives` and `encrypted` do not apply: the job already chose the archives.
        """
        story = [rel for rel in _folder_files(extracted_dir) if is_ast(rel)]  # sorted by rel, forward slashes
        if not story:
            raise NeedsExtraction()
        stage = workdir / "source.new"
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        unreadable: list[str] = []
        try:
            _check_unique_rels(story)
            files = self._stage_scripts(stage, extracted_dir, story, unreadable)
            if not files:
                # An import that staged nothing would orphan every line the project has (apply_import treats a file
                # missing from the result as gone), so a run that read no script at all is a failure, not a success.
                if unreadable:
                    raise ImportFailed(unreadable[0], 0, f"could not read any story script: {named(unreadable)}")
                raise ImportFailed("", 0, NO_TEXT)
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
            raise
        if unreadable:  # a warning, not info: this is the line that says the import is incomplete
            logger.warning("Import could not read %d scripts: %s", len(unreadable), ", ".join(unreadable))
        return ImportResult(sorted(files, key=lambda f: f.relative_path), False, None, sorted(unreadable))

    def _stage_scripts(
        self, stage: Path, folder: Path, story: list[str], unreadable: list[str]
    ) -> list[ExtractedFile]:
        """Each readable script with its JSON. A stub keeps no file: there is nothing to translate and nothing to patch."""
        files = []
        for rel in story:
            entries = read_entries(folder / f"{rel}.json")
            if entries is None:
                unreadable.append(rel)
                continue
            if not entries:
                continue
            try:
                messages = _messages(entries)
            except UnknownMarkup as e:
                logger.warning("%s: %s", rel, e)
                unreadable.append(rel)
                continue
            data = (folder / rel).read_bytes()
            _stage_bytes(stage, rel, data)
            # re-written rather than copied: the export reads this, so a BOM in the tool's own file must not reach it
            (stage / f"{rel}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
            files.append(ExtractedFile(rel, hashlib.sha256(data).hexdigest(), messages))
        return files

    def export_scripts(self, workdir, config, messages, out_dir, names=None):
        raise NotImplementedError

    def build_patch(self, scripts_dir, out_dir, workdir):
        raise NotImplementedError

    def install_patch(self, patch, game_path, needs_dll, installed_name, installed_sha, installed_files=None):
        raise NotImplementedError

    def uninstall_patch(self, game_path, installed_name, installed_sha, installed_dll, installed_files=None):
        raise NotImplementedError
