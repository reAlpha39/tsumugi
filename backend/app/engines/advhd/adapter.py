"""AdvHD: the ARC container read with our own reader, and the scripts VNTextPatch reads out of it.

Detection, import, export and the build live here. The install is the rest of part 2: it raises `PART_TWO` until it
lands, so a project cannot quietly install a patch nothing can take back out.
"""

import hashlib
import json
import logging
import shutil
from pathlib import Path

from app.core.config import Settings
from app.engines.advhd import build, export
from app.engines.advhd.arc import ArcFormatError, is_arc, list_names
from app.engines.advhd.markup import UnknownMarkup, to_plain
from app.engines.base import (
    EngineAdapter, ExtractedFile, ExtractedMessage, ImportFailed, ImportResult, NeedsExtraction,
)
from app.engines.kirikiri import scn

# Kirikiri's dump and agent extraction refuse an AdvHD project with this.
NOTHING_TO_EXTRACT = (
    "Dump by playing and Let an agent extract are Kirikiri's; an AdvHD game's scripts come from "
    "Extract with bundled tools"
)

PART_TWO = "AdvHD install is not built yet; this project can be translated and built but not patched"

logger = logging.getLogger(__name__)

ARCHIVE_SUFFIX = ".arc"  # a script archive's own suffix: the job's copy of each one keeps it
MANIFEST = "archives.json"  # the job's record of the archives it read


def _arc_files(game_path: Path) -> list[Path]:
    """Every *.arc at the root or one level down, sorted. `*.arc.000` and the like are not matched."""
    found = [*game_path.glob("*.arc"), *game_path.glob("*/*.arc")]
    return sorted(p for p in found if p.is_file())


def advhd_archives(game_path: Path) -> list[Path]:
    """The archives whose header parses as this container. Only 8 bytes of each are read."""
    return [p for p in _arc_files(game_path) if is_arc(p)]


def script_archives(game_path: Path) -> list[Path]:
    """The archives holding at least one `.ws2`. Only each archive's index is read (`list_names`), never a payload, so
    this is cheap enough to run inside a request."""
    found = []
    for path in advhd_archives(game_path):
        try:
            if any(name.lower().endswith(".ws2") for name in list_names(path)):
                found.append(path)
        except ArcFormatError as e:  # a header that parses but an index that does not: not ours to guess at
            logger.warning("cannot read %s: %s", path.name, e)
    return found


def has_exe(game_path: Path) -> bool:
    """An `.exe` in the folder root. AdvHD games ship `AdvHD.exe`; a launcher-wrapped one still has some .exe."""
    try:
        return any(p.suffix.lower() == ".exe" for p in game_path.iterdir())
    except OSError:
        return False


class AdvhdAdapter(EngineAdapter):
    """Detection, import, export and the build. The install is the rest of part 2: it raises `PART_TWO` until then, so
    a project cannot install a patch nothing can take back out."""

    def __init__(self, settings: Settings):
        self.settings = settings

    @classmethod
    def engine_name(cls) -> str:
        return "advhd"

    @classmethod
    def writes_cp932(cls) -> bool:
        return True  # a `.ws2` message is cp932 (1.9.x) or UTF-16LE (2.1.x); both are checked against cp932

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
        """Stage every readable pair of the extracted folder, `<archive stem>/<name>.ws2` + `.json`. The folder is what
        the extraction job filled; this only reads it, so no tool runs and no archive is opened. A pair whose JSON is
        missing or unusable is named in `unreadable`; every pair failing is an import failure, since importing nothing
        would orphan every line."""
        found = _scripts_in(extracted_dir)
        if not found:
            raise NeedsExtraction()
        stage = workdir / "source.new"
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        unreadable: list[str] = []
        try:
            files = self._stage(stage, extracted_dir, found, unreadable)
            if not files:
                raise ImportFailed("", 0, _nothing_read(unreadable))
            _stage_archives(stage, extracted_dir)
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
            raise
        if unreadable:
            logger.warning("Import could not read %d scripts: %s", len(unreadable), ", ".join(unreadable))
        return ImportResult(sorted(files, key=lambda f: f.relative_path), False, unreadable=unreadable)

    def _stage(self, stage: Path, folder: Path, scripts: list[str], unreadable: list[str]) -> list[ExtractedFile]:
        """Write each script and its sidecar at its own path. A script with no usable JSON, or one outside an archive
        folder (part 2 could not tell which archive to repack), is reported, not dropped."""
        files = []
        for rel in scripts:
            entries = _read_entries(folder / f"{rel}.json") if "/" in rel else None
            if entries is None:
                unreadable.append(rel)
                continue
            if not entries:  # read fine, no text: nothing to translate and nothing to patch
                continue
            try:
                messages = _messages(entries)
            except UnknownMarkup as e:  # markup we do not know: never translated around, named instead
                logger.warning("%s: %s", rel, e)
                unreadable.append(rel)
                continue
            data = (folder / rel).read_bytes()
            target = stage / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            (stage / f"{rel}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
            files.append(ExtractedFile(rel, hashlib.sha256(data).hexdigest(), messages))
        return files

    # The build route reads a ValueError as "nothing to export", so the build's refusals are RuntimeErrors (424, with
    # the message); the install routes turn a RuntimeError into a 500, so theirs stay ValueErrors (422).
    def export_scripts(self, workdir, config, messages, out_dir, names=None):
        """`export.export_scripts`. `config` and `names` do not apply: the speaker travels in the sidecar's own
        `name`, not in a separate name map."""
        return export.export_scripts(self.settings, workdir, messages, out_dir)

    def build_patch(self, scripts_dir, out_dir, workdir):
        """`build.build_archives`: the exported scripts' archives repacked into `scripts_dir/arc/`, with the record
        beside them. `out_dir` does not apply: the patch is the folder `patch_filename` names."""
        return build.build_archives(scripts_dir, workdir)

    def install_patch(self, patch, game_path, needs_dll, installed_name, installed_sha, installed_files=None):
        raise ValueError(PART_TWO)

    def uninstall_patch(self, game_path, installed_name, installed_sha, installed_dll, installed_files=None):
        raise ValueError(PART_TWO)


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


def _read_entries(path: Path) -> list[dict] | None:
    """The sidecar's entries, or None when the file is missing, is not JSON, or is not a list of dicts that each
    carry a string `message` and, when a `name` is present, a string `name` (the job's output is a file on disk, so it
    is checked, not trusted)."""
    try:
        entries = json.loads(path.read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError):
        return None
    if not isinstance(entries, list) or not all(
        isinstance(e, dict)
        and isinstance(e.get("message"), str)
        and isinstance(e.get("name", ""), str)  # a macro and an unnamed entry are both strings; a list is not
        for e in entries
    ):
        return None
    return entries


def _speaker(name: str | None) -> str | None:
    """The entry's name as a speaker tag, or None for a `<@…>` macro: the game substitutes the player's own name
    there, so it is no character, and auto speaker naming would otherwise invent one for it."""
    return None if not name or name.startswith("<@") else name


def _messages(entries: list[dict]) -> list[ExtractedMessage]:
    """One message per entry, `ordinal` being its index. `source_raw` is the masked view (`advhd.markup`): ruby becomes
    a `base《reading》` hint and a `%` code a `[Tn]` token. Markup it does not know raises `UnknownMarkup`. A macro
    speaker is still dialogue; `source_hash` is over the raw entry, macro and markup included, so part 2's stale check
    compares like with like and its export writes them back."""
    return [
        ExtractedMessage(
            i,
            "dialogue" if e.get("name") else "narration",
            _speaker(e.get("name")),
            to_plain(e["message"])[0],
            scn.entry_hash(e.get("name"), e["message"]),
        )
        for i, e in enumerate(entries)
    ]


def _nothing_read(unreadable: list[str]) -> str:
    if not unreadable:
        return "the extracted folder holds no script with any text in it"
    return f"could not read any story script: {', '.join(unreadable[:5])}"
