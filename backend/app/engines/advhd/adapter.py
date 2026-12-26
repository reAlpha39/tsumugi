"""AdvHD: the ARC container and the `.ws2` scripts in it, both read with our own readers.

Detection, import, export, the build, and the install, which replaces each archive the build repacked and keeps the
game's own copy beside it as `<name>.tsumugi-orig` (the rules are `app.engines.archive_swap`'s).
"""

import hashlib
import json
import logging
import shutil
from pathlib import Path
from typing import NamedTuple

from app.core.config import Settings
from app.engines.advhd import build, export, ws2
from app.engines.advhd.arc import ArcFormatError, is_arc, is_script_file, list_names
from app.engines.advhd.markup import UnknownMarkup, to_plain
from app.engines.advhd.reader import choose_reader
from app.engines.archive_swap import BACKUP_SUFFIX, backup_of, check_install, check_uninstall, finish_uninstall, make_backup
from app.engines.base import (
    EngineAdapter, ExtractedFile, ExtractedMessage, ImportFailed, ImportResult, InstallConflict, InstallResult,
    NeedsExtraction,
)
from app.engines.bgi.encoding import unstorable
from app.engines.kirikiri import scn
from app.engines.yuris.adapter import _copy_in_place, _inside, _sha256

# Kirikiri's dump and agent extraction refuse an AdvHD project with this.
NOTHING_TO_EXTRACT = (
    "Dump by playing and Let an agent extract are Kirikiri's; an AdvHD game's scripts come from "
    "Extract with bundled tools"
)

STALE_BUILD = "the patch is not the one the build recorded; build the patch again"
NOT_INSIDE = "is not inside the game folder"

logger = logging.getLogger(__name__)

ARCHIVE_SUFFIX = ".arc"  # a script archive's own suffix: the job's copy of each one keeps it
MANIFEST = "archives.json"  # the job's record of the archives it read
READER_KEY = "advhd_reader"  # the parser_config key holding the reader the game's scripts are read and written with
SYMBOLS_KEY = "game_symbols"  # and the one holding the characters `game_symbols` hands out


def _arc_files(game_path: Path) -> list[Path]:
    """Every *.arc at the root or one level down, sorted. `*.arc.000` and the like are not matched."""
    found = [*game_path.glob("*.arc"), *game_path.glob("*/*.arc")]
    return sorted(p for p in found if p.is_file())


def advhd_archives(game_path: Path) -> list[Path]:
    """The archives whose header parses as this container. Only 8 bytes of each are read."""
    return [p for p in _arc_files(game_path) if is_arc(p)]


def is_script_entry(name: str) -> bool:
    """A `.ws2` the container decodes: one named only `.ws2` has no suffix, so it is stored raw and is no script."""
    return name.lower().endswith(".ws2") and is_script_file(name)


def broken_archive(archive: Path, error: ArcFormatError) -> ImportFailed:
    """The reader's message starts with the archive's name, which `ImportFailed` carries already."""
    return ImportFailed(archive.name, 0, str(error).removeprefix(f"{archive.name}: "))


def script_archives(game_path: Path, known: frozenset[str] = frozenset(), *, keep_broken: bool = False) -> list[Path]:
    """The archives holding at least one `.ws2`. Only each archive's index is read (`list_names`), never a payload, so
    this is cheap enough to run inside a request.

    An archive that cannot be read is an `ImportFailed`, not left out: an extraction without it would orphan its lines.
    With `keep_broken` it is in the list, for a caller that has another way to open it.
    `known` names the archives the last extraction read (from the game folder, `/`), so one of them that lost its header
    counts too; any other `.arc` without one is not ours."""
    wanted = {rel.lower() for rel in known}
    found = []
    for path in _arc_files(game_path):
        if not is_arc(path):
            if path.relative_to(game_path).as_posix().lower() in wanted:
                raise ImportFailed(path.name, 0, "it no longer has the header of a script archive")
            continue
        try:
            if any(is_script_entry(name) for name in list_names(path)):
                found.append(path)
        except ArcFormatError as e:
            if not keep_broken:
                raise broken_archive(path, e) from e
            found.append(path)
    return found


def has_exe(game_path: Path) -> bool:
    """An `.exe` in the folder root. AdvHD games ship `AdvHD.exe`; a launcher-wrapped one still has some .exe."""
    try:
        return any(p.suffix.lower() == ".exe" for p in game_path.iterdir())
    except OSError:
        return False


class AdvhdAdapter(EngineAdapter):
    """Detection, import, export, the build and the install."""

    def __init__(self, settings: Settings):
        self.settings = settings

    @classmethod
    def engine_name(cls) -> str:
        return "advhd"

    @classmethod
    def writes_cp932(cls) -> bool:
        return True  # a `.ws2` message is cp932 (1.9.x) or UTF-16LE (2.1.x); both are checked against cp932

    @classmethod
    def game_symbols(cls, config: dict) -> str:
        return config.get(SYMBOLS_KEY) or ""

    @classmethod
    def plain_text(cls) -> bool:
        return True  # a `.ws2` message is plain: a break is a real CR LF, as in BGI and Artemis

    @classmethod
    def nothing_to_extract(cls) -> str | None:
        return NOTHING_TO_EXTRACT

    def is_sidecar(self, rel: str) -> bool:
        return rel.lower().endswith(".ws2")  # no regions to parse: the export writes it whole

    def patch_filename(self) -> str:
        return ""  # the patch is build/scripts/, one folder per archive

    def identify(self, game_path: Path) -> bool:
        return has_exe(game_path) and bool(advhd_archives(game_path))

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
        """Stage every readable script of the extracted folder, `<archive stem>/<name>.ws2`. The folder is what the
        extraction job filled; this only reads it, so no tool runs and no archive is opened. The reader is picked here
        and handed back in `parser_keys`. A script that cannot be read is named with its reason, so the caller can
        refuse to orphan its lines; every script failing is an import failure, since importing nothing would orphan
        every line."""
        found = _scripts_in(extracted_dir)
        if not found:
            raise NeedsExtraction()
        stage = workdir / "source.new"
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        try:
            scripts = {rel: (extracted_dir / rel).read_bytes() for rel in found}
            inside = {rel: data for rel, data in scripts.items() if "/" in rel}
            reader = choose_reader(inside, config.get(READER_KEY))
            files, reasons = _stage(stage, scripts, reader)
            if not files:
                raise ImportFailed("", 0, _nothing_read(len(scripts), reasons))
            _stage_archives(stage, extracted_dir)
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
            raise
        if reasons:
            logger.warning("Import could not read %d scripts: %s", len(reasons), ", ".join(reasons))
        symbols, known = _symbols(files), self.game_symbols(config)
        # Stored only when there is something to say: the key is part of what marks a built patch out of date.
        keys = {READER_KEY: reader, **({SYMBOLS_KEY: symbols} if symbols or known else {})}
        notes = [*([f"The game's script reader is {reader}."] if reader != config.get(READER_KEY) else []),
                 *([f"Symbols of its own: {' '.join(symbols)}."] if symbols and symbols != known else [])]
        return ImportResult(
            sorted(files, key=lambda f: f.relative_path), False, keys, " ".join(notes) or None,
            unreadable=list(reasons), unreadable_reasons=reasons,
        )

    # The build route answers a ValueError with 409 ("nothing to export" only for that exact text), so the build's
    # refusals are RuntimeErrors (424, with the message); the install routes turn a RuntimeError into a 500, so theirs
    # stay ValueErrors (422).
    def export_scripts(self, workdir, config, messages, out_dir, names=None):
        """`export.export_scripts`, with the reader the import stored. `names` does not apply: the speaker is written
        into the line's own name, not from a separate name map."""
        return export.export_scripts(workdir, messages, out_dir, config.get(READER_KEY))

    def build_patch(self, scripts_dir, out_dir, workdir):
        """`build.build_archives`: the exported scripts' archives repacked into `scripts_dir/arc/`, with the record
        beside them. `out_dir` does not apply: the patch is the folder `patch_filename` names."""
        return build.build_archives(scripts_dir, workdir)

    def install_patch(self, patch, game_path, needs_dll, installed_name, installed_sha, installed_files=None):
        """Replace each archive the build repacked, keeping the game's own copy beside it.

        The order is what keeps a game folder whole: the record and every archive are checked before a file changes,
        an archive the last install replaced that this build no longer touches is put back first (an orphan: its
        original goes back and the record forgets it, rather than leaving stale English in place with nothing tracking
        it), the backups are made, and only then are the patches copied. A copy that fails puts back what this run
        already replaced and drops only the backups this run made, so an earlier install's backup stays for the next
        install or uninstall to account for. `installed_name` and `needs_dll` do not apply: the patch is whole
        archives and the exe is untouched.
        """
        record = _built(patch)
        files = dict(installed_files or {})
        planned = _preflight(patch, game_path, record, files)
        orphans = _orphans(game_path, record, files)
        # Before a copy, so an orphan whose original cannot go back leaves the folder as it was: the backup holds the
        # game's own archive, not our last patch, so a copy already made could not be rolled back to where it started.
        for rel, target, restore in orphans:
            try:
                finish_uninstall(target, restore, files.get(rel + BACKUP_SUFFIX))
            except OSError as e:  # the game is running and holds the archive open: nothing was changed here yet
                raise InstallConflict(f"could not restore {rel}: close the game and try again") from e
            files.pop(rel, None)
            files.pop(rel + BACKUP_SUFFIX, None)
        made: list[Path] = []
        try:  # a backup that cannot be made refuses the install whole: the ones made for it go again
            for entry in planned:
                if entry.needs_backup:
                    make_backup(entry.target, entry.original)
                    made.append(backup_of(entry.target))
        except BaseException:
            for backup in made:
                backup.unlink(missing_ok=True)
            raise
        written: list[Path] = []
        try:
            for entry in planned:
                try:
                    _copy_in_place(entry.source, entry.target)
                except OSError as e:  # a sharing violation: the game is open, so roll back and say what to do
                    raise InstallConflict(f"could not replace {entry.rel}: close the game and try again") from e
                written.append(entry.target)  # only a target this run actually replaced needs putting back
        except BaseException:  # every archive this run replaced goes back from its backup
            # Best effort: one archive that cannot be put back must not hide the error that got us here.
            stranded: list[Path] = []
            for target in written:
                try:
                    _copy_in_place(backup_of(target), target)
                except OSError:
                    stranded.append(backup_of(target))
                    logger.exception("could not put %s back", target)
            for backup in made:
                if backup in stranded:  # its archive still holds our patch: this is the game's only copy left
                    continue
                try:
                    backup.unlink(missing_ok=True)
                except OSError:
                    logger.exception("could not drop %s", backup)
            raise
        for entry in planned:
            files[entry.rel] = _sha256(entry.target)
            files[entry.rel + BACKUP_SUFFIX] = entry.original
        return InstallResult("advhd", hashlib.sha256(json.dumps(files, sort_keys=True).encode("utf-8")).hexdigest(),
                             False, files)

    def uninstall_patch(self, game_path, installed_name, installed_sha, installed_dll, installed_files=None):
        """Put each replaced archive back from its backup, only while the file in place is still ours.

        Every archive is checked before any is changed, and the ones that cannot be accounted for are collected into
        one `InstallConflict` naming each, so the owner sees the whole list rather than one per attempt. The archives
        that did pass are restored first: a second run is then a no-op on them (the "put back by hand" branch, with
        the backup gone).
        """
        files = dict(installed_files or {})
        if installed_sha is None or not files:
            return  # nothing recorded: never act on a game folder this project did not patch
        passed: list[tuple[str, Path, bool, str | None]] = []
        refused: list[str] = []
        for rel in [key for key in files if not key.endswith(BACKUP_SUFFIX)]:
            target = game_path / rel
            original = files.get(rel + BACKUP_SUFFIX)
            try:
                if not _inside(target, game_path):
                    raise InstallConflict(f"the {rel} is not inside the game folder")
                passed.append((rel, target, check_uninstall(target, files[rel], original, rel), original))
            except InstallConflict as e:
                refused.append(e.message)
        for rel, target, restore, original in passed:
            try:
                finish_uninstall(target, restore, original)
            except OSError as e:  # a sharing violation: the game is running and holds the archive open
                refused.append(f"could not restore {rel}: close the game and try again")
                continue
        if refused:
            raise InstallConflict("could not restore every archive; the others were put back: " + "; ".join(refused))


class _Planned(NamedTuple):
    """One archive of the record, checked: where its patch is, where it goes, and whether a backup is still to be
    made (False when an earlier install already made one)."""

    rel: str
    source: Path
    target: Path
    original: str
    needs_backup: bool


def _built(patch: Path) -> list[dict]:
    """The build's record, checked: a missing or unreadable record, or one naming no archive of the shape the build
    writes, means nothing install can take."""
    try:
        record = json.loads((patch / build.BUILD_MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError(STALE_BUILD) from None
    archives = record.get("archives") if isinstance(record, dict) else None
    if not isinstance(archives, list) or not archives or not all(
        isinstance(a, dict) and all(isinstance(a.get(key), str) and a[key]
                                    for key in ("rel", "original_sha256", "patch_sha256", "patch"))
        for a in archives
    ):
        raise ValueError(STALE_BUILD)
    return archives


def _preflight(patch: Path, game_path: Path, record: list[dict], files: dict[str, str]) -> list[_Planned]:
    """Every archive of the record checked, writing nothing: its patch must be the one the build wrote, its target
    must be a file of the game folder, and `check_install` must accept it."""
    planned = []
    for entry in record:
        rel = entry["rel"]
        source = patch / entry["patch"]
        if not _inside(source, patch) or _sha256(source) != entry["patch_sha256"]:
            raise ValueError(STALE_BUILD)  # edited after the build, or a record from a build that half wrote
        target = game_path / rel
        if not _inside(target, game_path):
            raise InstallConflict(f"the {rel} {NOT_INSIDE}; extract and build again")
        if not target.is_file():
            raise InstallConflict(f"the {rel} is not in the game folder; extract and build again")
        needs_backup = check_install(target, entry["original_sha256"], files.get(rel),
                                     files.get(rel + BACKUP_SUFFIX), rel)
        planned.append(_Planned(rel, source, target, entry["original_sha256"], needs_backup))
    return planned


def _orphans(game_path: Path, record: list[dict], files: dict[str, str]) -> list[tuple[str, Path, bool]]:
    """The archives `files` names that this build no longer touches, each checked with `check_uninstall` (writing
    nothing) and returned with its restore flag: an archive a hand edit or an update changed refuses the install here,
    before any file changes."""
    recorded = {entry["rel"] for entry in record}
    found = []
    for rel in [key for key in files if not key.endswith(BACKUP_SUFFIX) and key not in recorded]:
        target = game_path / rel
        if not _inside(target, game_path):
            raise InstallConflict(f"the {rel} {NOT_INSIDE}; nothing was changed")
        found.append((rel, target, check_uninstall(target, files[rel], files.get(rel + BACKUP_SUFFIX), rel)))
    return found


def _stage_archives(stage: Path, folder: Path) -> None:
    """The archive copies the build repacks from, and the manifest naming them. A dump made before this part has
    neither, and still imports: the scripts are what an import needs, and the build is what refuses such a dump."""
    if (folder / MANIFEST).is_file():
        shutil.copyfile(folder / MANIFEST, stage / MANIFEST)
    for copy in folder.glob(f"*{ARCHIVE_SUFFIX}"):
        if copy.is_file():
            shutil.copyfile(copy, stage / copy.name)


def _scripts_in(folder: Path | None) -> list[str]:
    """Every `.ws2` under the extracted folder, as `/`-separated paths relative to it, sorted."""
    if folder is None or not folder.is_dir():
        return []
    return sorted(
        (p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and p.suffix.lower() == ".ws2"),
        key=str.lower,
    )


def _speaker(name: str | None) -> str | None:
    """The entry's name as a speaker tag, or None for a `<@…>` macro: the game substitutes the player's own name
    there, so it is no character, and auto speaker naming would otherwise invent one for it."""
    return None if not name or name.startswith("<@") else name


def _symbols(files: list[ExtractedFile]) -> str:
    """The characters of the game's message text the cp932 check refuses, each once, sorted: the font draws them."""
    return "".join(unstorable("".join(sorted({ch for f in files for m in f.messages for ch in m.source_raw}))))


def _messages(entries: tuple[ws2.Entry, ...], reader: str) -> list[ExtractedMessage]:
    """One message per entry, `ordinal` being its index. `source_raw` is the masked view (`advhd.markup`): ruby becomes
    a `base《reading》` hint and a `%` code a `[Tn]` token. Markup it does not know raises `UnknownMarkup`. A macro
    speaker is still dialogue; `source_hash` is over the raw entry, macro and markup included, so the export's stale
    check compares like with like."""
    messages = []
    for i, entry in enumerate(entries):
        name = entry.name.shown if entry.name else None
        messages.append(ExtractedMessage(
            i,
            "dialogue" if name else "narration",
            _speaker(name),
            to_plain(entry.message.shown, reader)[0],
            scn.entry_hash(name, entry.message.shown),
        ))
    return messages


def _stage(stage: Path, scripts: dict[str, bytes], reader: str) -> tuple[list[ExtractedFile], dict[str, str]]:
    """Write each script with text at its own path. Returns those files, and why each unreadable script could not be
    read, by path in sorted order. A script outside an archive folder is one: the build could not tell which archive
    to repack."""
    files, unreadable = [], {}
    for rel, data in scripts.items():
        if "/" not in rel:
            unreadable[rel] = "it is not inside an archive folder"
            continue
        try:
            messages = _messages(ws2.read(data, reader).entries, reader)
        except (ws2.Ws2Error, UnknownMarkup) as e:  # markup we do not know is never translated around
            logger.warning("%s: %s", rel, e)
            unreadable[rel] = str(e)
            continue
        if not messages:  # read fine, no text: nothing to translate and nothing to patch
            continue
        target = stage / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        files.append(ExtractedFile(rel, hashlib.sha256(data).hexdigest(), messages))
    return files, dict(sorted(unreadable.items()))


def _nothing_read(count: int, unreadable: dict[str, str]) -> str:
    if not unreadable:
        return "the extracted folder holds no script with any text in it"
    rel, reason = next(iter(unreadable.items()))
    return f"none of the {count} scripts gave any text. {rel}: {reason}"
