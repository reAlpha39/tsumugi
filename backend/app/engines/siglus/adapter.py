"""SiglusEngine: the game is recognised by its exe and `Scene.pck`.

The import reads the folder Extract with bundled tools leaves: each scene's `.ss` gives the lines and its `.dat.csv`
says which rows hold them. Everything the build reads is staged beside the scenes, so `source/` is self-contained.
`export_scripts` writes each scene's `.dat.csv` back with its translated rows filled, which `-m --apply` turns into
the `.dat`; `build_patch` stages those, repacks them into a `Scene.pck` and checks the result three ways
(`build.py`), and `install_patch` and `uninstall_patch` swap the game's `Scene.pck`, keeping the game's own archive
beside it as `Scene.pck.tsumugi-orig`.

The refusals are not one exception type by accident. The build route reads a `ValueError` as "nothing to export" and
answers 409, so the build's refusals are `RuntimeError`s (424, with the message); the install and uninstall routes
answer a `ValueError` with 422 and would turn a `RuntimeError` into a 500, so a stale project is a `ValueError` there
and a file we cannot account for is an `InstallConflict` (409).
"""

import csv
import hashlib
import json
import logging
import os
import shutil
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.core.config import Settings
from app.engines.base import (
    EngineAdapter,
    ExportMessage,
    ExtractedFile,
    ExtractedMessage,
    ImportFailed,
    ImportResult,
    InstallConflict,
    InstallResult,
    NeedsExtraction,
    StaleExport,
)
from app.engines.kirikiri.adapter import _stage_bytes
from app.engines.siglus.build import BUILD_MANIFEST, build_scene_pck
from app.engines.siglus.prefont import find_font_a
from app.engines.siglus.gameexe import GAMEEXE
from app.engines.siglus.inc_dict import EMPTY, IncDictionary, read_inc_dictionary
from app.engines.siglus.routine_fix import find_routine, nli_warning, patched_routine
from app.engines.siglus.ss_parser import SsMessage, decode_ss, parse_ss
from app.engines.siglus.textmap import fill_csv, match_messages, read_rows
from app.engines.siglus.vocabulary import Fallbacks, game_tag_names, read_vocabulary, write_vocabulary
from app.engines.yuris.adapter import _copy_in_place, _folder_files, _hash, _inside, _is_ours, _sha256

# Kirikiri's dump and agent extraction refuse a Siglus project with this.
NOTHING_TO_EXTRACT = (
    "Dump by playing and Let an agent extract are Kirikiri's; a Siglus game's scripts come from Extract with bundled tools"
)
STALE_PATCH = "build the patch again: the build record is missing"
STALE_PATCH_UNRECORDED = "build the patch again: the build record does not match the patch"
NO_SCENE_PCK = "the game folder has no SiglusEngine.exe or Scene.pck any more; re-import the game folder"
# The original is the one file that cannot be got back, so it is kept beside the archive it replaced.
BACKUP_SUFFIX = ".tsumugi-orig"
NO_PROFILE = "this project has no Siglus const profile; run Extract with bundled tools and import again"
EXPORT_MANIFEST = "siglus-export.json"  # the build reads the const profile back from here
BUILD_WORK = "siglus-build-work"  # the build's scratch folder under the project, removed on every path

logger = logging.getLogger(__name__)

_EXE_NAMES = frozenset({"siglusengine.exe", "siglusengine.exe.org"})
_PCK_NAME = "scene.pck"
# A scene `a.ss` has its text map `a.dat.csv` beside it. `Gameexe.ini` is the game's config, not a scene.
SCENE_SUFFIX = ".ss"
TEXT_MAP_SUFFIX = ".dat.csv"
# Part 2 repacks from these alone: the scenes' `.dat` (and `暗号.dat`), their text maps, the `.inc` global tables, and
# the original archive, which is the `--angou` key source and the comparison baseline. A `.dat.csv` is a build input
# like its `.dat`: `-m --apply` refuses the whole stage over one `.dat` with no map, so every `.dat` here takes the map
# the extraction wrote, whatever the import made of the scene's lines.
BUILD_INPUT_SUFFIXES = (".dat", ".dat.csv", ".inc")
ORIGINAL_PCK = "Scene.original.pck"


def _text_map_rel(rel: str) -> str:
    """The text map's path beside the scene: `a/b.ss` reads `a/b.dat.csv`."""
    return rel[: -len(SCENE_SUFFIX)] + TEXT_MAP_SUFFIX


def _scene_dat(rel: str) -> str:
    """The scene's `.dat`, named as the scene is: part 2 pairs `<stem>.dat.csv` with `<stem>.dat` by exact name."""
    return rel[: -len(SCENE_SUFFIX)] + ".dat"


NO_FONT_A = "no $$set_config_prefont_name(0, …) found; the game's own font setting may still pick its old font"


def _by_case(found: Iterable[str]) -> dict[str, str]:
    """{lower-cased path: the path as the folder spells it}, so a name is resolved whatever its case."""
    return {rel.lower(): rel for rel in found}


def _line_type(message: SsMessage) -> str:
    if message.shape == "choice":
        return "choice"
    return "dialogue" if message.speaker else "narration"


class UnclaimedRows(ValueError):
    """Dialogue or speaker rows of a text map that no parsed message claims; its own type so `measure` can count it."""


def _scene(folder: Path, rel: str, names: dict[str, str], tags: frozenset[str] = frozenset(),
           dictionary: IncDictionary = EMPTY) -> tuple[bytes, list[ExtractedMessage], Fallbacks]:
    """The scene's bytes, its messages and what it needed the fallbacks for, or a `ValueError` when the scene and its
    text map do not agree.

    Everything is read here, so staging only writes: a scene is never left half-copied.

    `tags` is the game's inferred tag vocabulary (`vocabulary.game_tag_names`) and `dictionary` its `.inc` files
    (`inc_dict.read_inc_dictionary`): the import and `measure` read a scene with them, and the export reads the copy the
    import recorded in `source/`.

    The text map is found by case-insensitive stem, since the tool does not always use the scene's case
    (`_00_GION.ss` has `_00_gion.dat.csv`), and a case-sensitive filesystem would otherwise refuse the scene.

    The text map is the authority on what the scene holds: a dialogue or speaker row no message claims means text
    outside the shapes the parser reads (or a line its narrow native rule skipped), so the scene is refused rather
    than imported with those lines missing. An unclaimed asset row (kind 3) is not counted, since asset names live
    there too.
    """
    data = (folder / rel).read_bytes()
    parsed = parse_ss(decode_ss(data), tags, dictionary)
    raw = (folder / names.get(_text_map_rel(rel).lower(), _text_map_rel(rel))).read_bytes()
    matched = match_messages(parsed, read_rows(raw.decode("utf-8-sig")))
    if matched.unclaimed:
        raise UnclaimedRows(f"rows no message claims: {', '.join(str(i) for i in matched.unclaimed)}")
    shown = [matched.renamed.get(m.ordinal, m.speaker) for m in parsed]  # a speaker the `.inc` files rename is the new name
    messages = [ExtractedMessage(m.ordinal, _line_type(m), s, m.text, _hash(s, m.text)) for m, s in zip(parsed, shown)]
    return data, messages, Fallbacks(sum(m.fallback_tags for m in parsed), len(matched.nameless))


def _stage_build_inputs(stage: Path, folder: Path, found: Iterable[str], story: Iterable[str]) -> None:
    """Copy what part 2's build repacks from: every `.dat` (the scenes and `暗号.dat`), every `.dat.csv`, every `.inc`,
    and the original archive (`Gameexe.original.dat` is a `.dat` too, so it comes with them). A missing one is not an import error; the build says so. A scene's `.dat` and its text map
    are written under the scene's own name, whatever case the game spells them in, so part 2's `<stem>.dat` +
    `<stem>.dat.csv` pairing is exact."""
    scenes = {_scene_dat(rel).lower(): _scene_dat(rel) for rel in story}
    scenes |= {_text_map_rel(rel).lower(): _text_map_rel(rel) for rel in story}
    for rel in found:
        if rel.lower().endswith(BUILD_INPUT_SUFFIXES) or rel == ORIGINAL_PCK:
            _stage_bytes(stage, scenes.get(rel.lower(), rel), (folder / rel).read_bytes())


def _check_unique_basenames(rels: Iterable[str]) -> None:
    """Two scenes of one basename (in any folder, in any case) would import as one file and lose a scene's lines:
    `importer._file_key` keys a script by its lower-cased basename."""
    seen: dict[str, str] = {}
    for rel in rels:
        key = rel.rsplit("/", 1)[-1].lower()
        if key in seen:
            raise ImportFailed(rel, 0, f"duplicate scene name: {seen[key]} and {rel} would import as one file")
        seen[key] = rel


def _export_basename(rel: str, taken: dict[str, str]) -> str:
    """The CSV's name in the flat export folder, refusing two scenes that would take one name: the build pairs a
    `.dat.csv` with its `.dat` by exact name, so one of the two scenes would silently get the other's text."""
    name = _text_map_rel(rel).rsplit("/", 1)[-1]
    other = taken.setdefault(name.lower(), rel)
    if other != rel:
        raise RuntimeError(f"{other} and {rel} would export as one {name}; rename one scene")
    return name


def _replacement(rel: str, msg, m: ExportMessage, rows: tuple[int, ...], originals: dict[int, str],
                 warnings: list[str], has_speaker_row: bool = True) -> list[tuple[int, str]]:
    """The row values a message writes, as `(index, replacement)` in the order its rows are listed: a macro message
    owns one row holding `【name】text`, a native one its speaker row (only when it has a speaker, and the matcher found
    a row for it: `has_speaker_row`) and its text row. A choice owns one kind 3 row and no speaker.

    A macro row keeps `NLI` because that is how the game's own text maps spell a break there; a native row takes a
    real newline, which the CSV writer escapes. A macro row keeps a leading `#Z` when its `original` has one (470 of
    Sana-chan's 471 `#Z` bodies): the parser strips it from the message, so only the row says it was there. A speaker on a narration line is ignored: it has no speaker row.

    A message split over several rows (a ruby annotation, a line break) cannot be dropped from the CSV, and the game
    joins the run: the body goes into the first kind 1 row and every other row of the run is blanked, so the player
    reads the English alone. Measured on anemoi: the tool accepts it, and the blanked rows leave the compiled table.
    """
    if msg.shape == "macro":
        name = m.speaker if (msg.speaker is not None and m.speaker) else msg.speaker
        marker = "#Z" if originals[rows[0]].startswith("#Z") else ""
        prefix = marker + (f"【{name}】" if name else "")
        return [(rows[0], prefix + m.body.replace("\r\n", "NLI").replace("\n", "NLI"))]
    named = msg.speaker is not None and has_speaker_row
    values = [(rows[0], m.speaker)] if named and m.speaker else []
    text_rows = rows[1:] if named else rows
    body = m.body.replace("\r\n", "\n")
    if len(text_rows) == 1:
        return values + [(text_rows[0], body)]
    logger.warning("%s:%d spans %d rows; %d were blanked", rel, m.ordinal, len(text_rows), len(text_rows) - 1)
    # The build has no log of its own, so the manifest carries this one to the build log.
    warnings.append(f"{rel}:{m.ordinal} spans {len(text_rows)} rows; {len(text_rows) - 1} were blanked")
    # Every other row of the run is blanked, the kind 3 ruby row between the dialogue rows included, or the game joins
    # its Japanese onto the English. Only the run's own rows are touched: the speaker row is not one of them.
    return values + [(text_rows[0], body)] + [(index, "") for index in text_rows[1:]]


def _collect(rel: str, ordinal: int, index: int, text: str, collected: dict[int, tuple[str, str]],
             warnings: list[str]) -> None:
    """Collect a row's replacement, the first winning: the game merges a repeated string into one row, so two lines
    can share it, and the build must not fail over text it cannot represent twice."""
    if index not in collected:
        collected[index] = (text, f"{rel}:{ordinal}")
    elif collected[index][0] != text:
        message = (f"row {index} of {rel} is shared: {collected[index][1]} and {rel}:{ordinal} translated it "
                   f"differently; the first one ships")
        logger.warning("%s", message)
        warnings.append(message)


def _text_map_text(source: Path, rel: str, names: dict[str, str]) -> str:
    """The scene's text map as text, found by case-insensitive stem as the import found it (`_00_GION.ss` has
    `_00_gion.dat.csv`); a missing one is a `StaleExport`."""
    found = names.get(_text_map_rel(rel).lower())
    if found is None:
        raise StaleExport(rel)
    return (source / found).read_text("utf-8-sig")


def _font_rows(source: Path, font_a: tuple[str, str], names: dict[str, str]) -> set[int]:
    """The indexes of the kind 3 rows of the font scene that hold the game's old font A name."""
    rel, old = font_a
    try:
        return {row.index for row in read_rows(_text_map_text(source, rel, names)) if row.kind == 3 and row.original == old}
    except (OSError, ValueError, csv.Error):  # a text map that changed since the import
        raise StaleExport(rel) from None


def _replacements(rel: str, msgs: list[ExportMessage], parsed, matched, originals: dict[int, str],
                  warnings: list[str]) -> dict[int, str]:
    """The row values a scene's translated lines write, or a `StaleExport` when the staged scene or its text map no
    longer says what the import read: a hash mismatch means the game's text changed, so its rows cannot be trusted.
    """
    collected: dict[int, tuple[str, str]] = {}
    nameless = 0
    for m in msgs:
        msg = parsed[m.ordinal] if 0 <= m.ordinal < len(parsed) else None
        if msg is None or _hash(matched.renamed.get(m.ordinal, msg.speaker), msg.text) != m.source_hash:
            raise StaleExport(rel)
        has_speaker_row = m.ordinal not in matched.nameless
        nameless += not has_speaker_row
        for index, text in _replacement(rel, msg, m, matched.rows[m.ordinal], originals, warnings, has_speaker_row):
            _collect(rel, m.ordinal, index, text, collected, warnings)
    if nameless:
        warnings.append(f"{rel}: {nameless} line(s) name a speaker this scene's text map has no row for; "
                        "their name box stays as the game draws it")
    return {index: text for index, (text, _) in collected.items()}


def siglus_files(game_path: Path) -> tuple[Path, Path] | None:
    """The engine's exe and the `Scene.pck` it reads, or None when either is missing.

    Both may sit in a subfolder (`StartData/GameData` is where the test games keep them), so every file is looked at.
    A folder holding several `Scene.pck` files has one the exe actually reads: the one beside the exe, else the first
    by sorted path.
    """
    exes: list[Path] = []
    pcks: list[Path] = []
    for path in sorted(game_path.rglob("*")):
        name = path.name.lower()
        if name in _EXE_NAMES:
            exes.append(path)
        elif name == _PCK_NAME:
            pcks.append(path)
    if not exes or not pcks:
        return None
    exe = exes[0]
    return exe, next((p for p in pcks if p.parent == exe.parent), pcks[0])


def original_scene_pck(game_path: Path, installed_name: str | None, installed_sha256: str | None) -> Path:
    """The archive an extraction reads: the game's own `Scene.pck`, or the backup of it while our patch is installed.

    With a patch installed the game's `Scene.pck` is ours, so reading it would extract our English (and the const
    profile of a repack, not the game's). The backup beside it is the game's own archive, and install never writes
    over one. A record that does not match the file in place is a game the owner restored by hand, or an official
    update: then the file is the game's again and is read as it is. `installed_name` is not read: the target is the
    `Scene.pck` the game loads now.

    A backup beside a file that is neither the recorded patch nor the backup's own bytes means the folder holds a
    patch this project has no record of (a second project on one game folder, a restored `project.db`): reading the
    file would extract our English and orphan every Japanese line, so the job refuses instead. The owner who put the
    original back by hand has a file equal to the backup, and that is read as it is.
    """
    found = siglus_files(game_path)
    if found is None:  # the folder changed since detection
        raise ImportFailed("", 0, "no SiglusEngine.exe and Scene.pck in the game folder")
    pck = found[1]
    if _is_ours(pck, installed_sha256):
        backup = pck.with_name(pck.name + BACKUP_SUFFIX)
        if not backup.is_file():
            raise ImportFailed("", 0, "the game's Scene.pck is our patch and its backup is missing; "
                                      "uninstall or restore the original first")
        return backup
    backup = pck.with_name(pck.name + BACKUP_SUFFIX)
    if backup.is_file() and not _is_ours(pck, _sha256(backup)):  # a patch nothing in the record explains
        # Three ways out, because a leftover backup can sit beside a legitimately different Scene.pck (an official
        # update after an old project, a copy the owner made): restoring it then would put a stale archive back.
        raise ImportFailed("", 0, f"the game folder holds a Scene.pck this project has no record of, with "
                                  f"{backup.name} beside it; uninstall the patch, restore the original "
                                  "Scene.pck, or delete the backup, first")
    return pck


def original_gameexe(game_path: Path, installed_files: dict[str, str] | None) -> Path | None:
    """The game's own `Gameexe.dat`, or None when it has none: the one beside the `Scene.pck` `siglus_files` finds,
    its name matched without case. While our install is in place (the record holds our hash for it and the file has
    that hash) the file is ours, so the game's own is its `.tsumugi-orig` backup, or None when that is gone."""
    found = siglus_files(game_path)
    if found is None:
        return None
    dat = _gameexe_beside(found[1])
    if dat is None:
        return None
    if _is_ours(dat, (installed_files or {}).get(dat.relative_to(game_path).as_posix())):
        backup = dat.with_name(dat.name + BACKUP_SUFFIX)
        return backup if backup.is_file() else None
    return dat


class SiglusAdapter(EngineAdapter):
    def __init__(self, settings: Settings):
        self.settings = settings

    @classmethod
    def engine_name(cls) -> str:
        return "siglus"

    @classmethod
    def writes_cp932(cls) -> bool:
        return True  # a `.ss` script is cp932 text

    @classmethod
    def plain_text(cls) -> bool:
        return True  # a `.dat` string is plain: no markup, so the `[[` escape is undone

    @classmethod
    def wraps_text(cls) -> bool:
        return False  # the game wraps its own window; the export writes the engine's break

    @classmethod
    def nothing_to_extract(cls) -> str | None:
        return NOTHING_TO_EXTRACT

    def is_sidecar(self, rel: str) -> bool:
        return rel.lower().endswith(SCENE_SUFFIX)  # a `.ss` has no regions to parse: the export writes it whole

    def patch_filename(self) -> str:
        return "Scene.pck"

    def identify(self, game_path: Path) -> bool:
        return siglus_files(game_path) is not None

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
        """Stage every scene of the extracted folder with its text map and the build's own inputs.

        The folder is what the extraction job filled; this only reads it, so no tool runs and no archive is opened. A
        scene whose text map does not hold every message, or holds a dialogue or speaker row no message claims, is
        named in `unreadable` and skipped whole: half a scene would ship Japanese lines with nothing saying so. A
        scene with no messages adds no lines but is staged all the same, since its `.dat` needs its text map in the
        build's stage; every scene failing is an import failure, since importing nothing would orphan every line the
        project has. `game_path`, `exclude_archives` and `encrypted` do not apply: the job already read the archive.
        """
        found = _folder_files(extracted_dir)
        story = [rel for rel in found if rel.lower().endswith(SCENE_SUFFIX)]
        if not story:
            raise NeedsExtraction()
        _check_unique_basenames(story)  # before staging: a refusal leaves no `source.new` behind
        stage = workdir / "source.new"
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        try:
            files, unreadable, reasons = self._stage_scenes(stage, extracted_dir, story)
            if not files:
                if unreadable:
                    raise ImportFailed(
                        unreadable[0], 0,
                        f"no scene could be read: {unreadable[0]} is unreadable ({reasons[unreadable[0]]}); "
                        "run Extract with bundled tools again")
                raise ImportFailed("", 0, "no scene holds any message")
            _stage_build_inputs(stage, extracted_dir, found, story)
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
            raise
        return ImportResult(sorted(files, key=lambda f: f.relative_path), False, None, sorted(unreadable))

    def _stage_scenes(
        self, stage: Path, folder: Path, story: list[str]
    ) -> tuple[list[ExtractedFile], list[str], dict[str, str]]:
        """Each scene's `.ss` that could be read, the scenes that could not be read whole, and why. A scene with no
        messages is staged all the same but contributes no lines: the build repacks its `.dat`, and its text map comes
        from `_stage_build_inputs`, which stages every map the extraction wrote.
        """
        files: list[ExtractedFile] = []
        unreadable: list[str] = []
        reasons: dict[str, str] = {}
        names = _by_case(_folder_files(folder))
        tags = game_tag_names(folder, story)
        dictionary = read_inc_dictionary(folder, names.values())
        write_vocabulary(stage, tags, dictionary)
        for rel in story:
            try:
                data, messages, _ = _scene(folder, rel, names, tags, dictionary)
            except (ValueError, OSError, csv.Error) as e:  # a bad scene: SsParseError, CsvError, UnmatchedMessage, an
                unreadable.append(rel)  # undecodable byte, a text map missing or unreadable, or one the csv reader
                reasons[rel] = str(e)  # refuses (a field over its limit: a csv.Error, not a ValueError)
                continue
            _stage_bytes(stage, rel, data)
            if not messages:  # read fine, nothing to translate
                continue
            files.append(ExtractedFile(rel, hashlib.sha256(data).hexdigest(), messages))
        return files, unreadable, reasons

    def export_scripts(
        self, workdir: Path, config: dict, messages: dict[str, list[ExportMessage]], out_dir: Path,
        names: Mapping[str, str] | None = None,
    ) -> list[Path]:
        """Each scene's `.dat.csv` with its translated rows filled, flat in `out_dir`, plus the const profile the build
        passes back to the tool.

        Nothing else is written and `source/` is never touched: `-m --apply` writes the CSV's `replacement` column into
        the `.dat`, and it refuses a whole `.dat` when a row's `original` no longer matches, so an untouched row is
        handed back exactly as it was read and a scene that changed since the import is a `StaleExport` instead.
        """
        profile = config.get("siglus_const_profile")
        if not isinstance(profile, int) or isinstance(profile, bool):  # `0` is a real profile, None is not
            raise RuntimeError(NO_PROFILE)
        shutil.rmtree(out_dir, ignore_errors=True)
        out_dir.mkdir(parents=True)
        source = workdir / "source"
        names, taken, written, warnings = _by_case(_folder_files(source)), {}, [], []
        tags, dictionary = read_vocabulary(source)
        routine = find_routine(source)
        patched = routine is not None and patched_routine(routine) is not None  # the known routine reads `nli` as a break
        font = config.get("siglus_font")
        font_a = find_font_a(source, [rel for rel in names.values() if rel.lower().endswith(SCENE_SUFFIX)]) if font else None
        font_rows: set[int] = set()
        if font_a is not None and font != font_a[1]:
            font_rows = _font_rows(source, font_a, names)
        if font and not font_rows:  # no call, the font is the old name already, or no row holds the old name
            warnings.append(NO_FONT_A)
        # The font's scene is written even with no translated line, so it is visited whatever `messages` holds. Its
        # own spelling wins over a differently cased key, so one scene is never visited twice.
        font_rel = font_a[0] if font_rows else None
        scenes = {(font_rel if rel.lower() == (font_rel or "").lower() else rel): msgs
                  for rel, msgs in messages.items() if msgs}
        if font_rel is not None:
            scenes.setdefault(font_rel, [])
        for rel, msgs in scenes.items():
            text = _text_map_text(source, rel, names)
            try:
                parsed = parse_ss(decode_ss((source / rel).read_bytes()), tags, dictionary)
                rows = read_rows(text)
                matched = match_messages(parsed, rows)
            except (OSError, ValueError, csv.Error):  # a scene or text map that changed since the import
                raise StaleExport(rel) from None
            target = out_dir / _export_basename(rel, taken)
            originals = {row.index: row.original for row in rows}
            values = _replacements(rel, msgs, parsed, matched, originals, warnings)
            if rel == font_rel:  # a translated value for the same row wins
                values = dict.fromkeys(font_rows, font) | values
            if patched:
                warnings.extend(w for m in msgs if parsed[m.ordinal].shape == "macro"
                                if (w := nli_warning(rel, m.ordinal, m.body)))
            target.write_bytes(fill_csv(text, values).encode("utf-8-sig"))
            written.append(target)
        if not written:
            raise ValueError("nothing to export")
        # The build has no log of its own, so it appends these to its own.
        record = {"const_profile": profile, "warnings": warnings, "font": config.get("siglus_font"),
                  "font_scene": font_rel}
        (out_dir / EXPORT_MANIFEST).write_text(json.dumps(record, ensure_ascii=False), "utf-8")
        return written

    def build_patch(self, scripts_dir: Path, out_dir: Path, workdir: Path) -> Path:
        """The translated `Scene.pck` in `out_dir`, from the compiled tables the import staged in `workdir/source`.

        The three checks of the result live in `build.py`: an exit code from the tool proves nothing.
        """
        return build_scene_pck(workdir / "source", scripts_dir, out_dir, workdir / BUILD_WORK)

    def install_patch(
        self,
        patch: Path,
        game_path: Path,
        needs_dll: bool,
        installed_name: str | None,
        installed_sha: str | None,
        installed_files: dict[str, str] | None = None,
    ) -> InstallResult:
        """Replace the game's `Scene.pck` with the patch, keeping the game's own archive beside it.

        The build's record says which archive the patch was built from and which archive the build wrote; the game's
        `Scene.pck` must be the first, or the patch we installed last time, and nothing else. The backup is made once
        and never overwritten: a reinstall swaps only the patch, and the owner can restore the original by hand at any
        time. `installed_name` is not read: the target is the `Scene.pck` the game loads now. `needs_dll` is ignored:
        the patch is one archive and the exe is untouched.

        A build with a font also holds a `Gameexe.dat`, which is replaced beside the `Scene.pck` by the same rules
        (its own backup, its own two hashes in `installed_files`); a build without one puts back the `Gameexe.dat` an
        earlier build installed. Every file is checked before any is changed.
        """
        original, built_gameexe = _built_from(patch)
        found = siglus_files(game_path)
        if found is None:
            raise ValueError(NO_SCENE_PCK)
        target = found[1]
        rel = target.relative_to(game_path).as_posix()
        backup = target.with_name(target.name + BACKUP_SUFFIX)
        files = installed_files or {}
        needs_backup = _check_scene_pck(target, backup, original, installed_sha, files.get(rel + BACKUP_SUFFIX))
        gameexe = _plan_gameexe_install(game_path, target, built_gameexe, files)
        made: list[Path] = []
        try:  # a backup that cannot be made refuses the install whole: the ones made for it go again
            if needs_backup:
                _make_backup(target, backup, original)
                made.append(backup)
            if gameexe is not None and gameexe.needs_backup:
                _make_backup(gameexe.dat, gameexe.backup, gameexe.original)
                made.append(gameexe.backup)
        except InstallConflict:
            for path in made:
                path.unlink(missing_ok=True)
            raise
        staged = _stage_gameexe(patch, gameexe)
        try:
            _copy_in_place(patch, target)
        except BaseException:
            if staged is not None:
                staged.unlink(missing_ok=True)
            raise
        try:
            if gameexe is not None:
                _swap_gameexe(gameexe, staged)
        except BaseException:  # the pair must not be left half-swapped: the Scene.pck goes back from its backup
            if staged is not None:
                staged.unlink(missing_ok=True)
            _copy_in_place(backup, target)
            raise
        digest = _sha256(target)
        recorded = {rel: digest, rel + BACKUP_SUFFIX: original}
        if gameexe is not None and gameexe.new:
            recorded |= {gameexe.rel: _sha256(gameexe.dat), gameexe.rel + BACKUP_SUFFIX: gameexe.original}
        return InstallResult(rel, digest, False, recorded)

    def uninstall_patch(
        self,
        game_path: Path,
        installed_name: str | None,
        installed_sha: str | None,
        installed_dll: bool,
        installed_files: dict[str, str] | None = None,
    ) -> None:
        """Put the game's own `Scene.pck` (and `Gameexe.dat`, when we installed one) back and delete the backups, only
        while each file in place is still ours. Every file is checked before any is changed."""
        target = _recorded_target(game_path, installed_name)
        if target is None or installed_sha is None:
            return  # nothing recorded, or a name this adapter did not write: never act on it
        backup = target.with_name(target.name + BACKUP_SUFFIX)
        # The same key install wrote, from the file found rather than the recorded name, which may differ in case
        try:
            rel = target.resolve().relative_to(game_path.resolve()).as_posix()
        except ValueError:  # a link out of the game folder: install never wrote a key for it
            return
        files = installed_files or {}
        original = files.get(rel + BACKUP_SUFFIX)
        current = _sha256(target)
        if current == installed_sha:  # still our patch: the original goes back
            _require_backup(backup, original, "nothing was changed")
            restore = True
        elif original is not None and current == original:  # the owner put the original back by hand
            restore = False
        else:
            raise InstallConflict("the Scene.pck in the game folder is not the patch we installed; nothing was changed")
        gameexe = _plan_gameexe_uninstall(game_path, target, files)
        if restore:
            os.replace(backup, target)  # restore and delete the backup in one step
        elif _is_ours(backup, original):
            backup.unlink()  # ours to clear, so the project can forget the install
        if gameexe is not None:
            _swap_gameexe(gameexe, None)


@dataclass(frozen=True)
class _GameexePlan:
    """What happens to the game's `Gameexe.dat`, decided before anything is written.

    `new` is True when the build's file goes in; False when the game's own goes back (from its backup, or by hand
    already, when `restore` is False). `original` is the hash of the game's own file.
    """
    dat: Path
    backup: Path
    rel: str
    original: str | None
    new: bool
    restore: bool = True
    needs_backup: bool = False


def _gameexe_beside(pck: Path) -> Path | None:
    """The `Gameexe.dat` in the `Scene.pck`'s folder, its name matched without case."""
    return next((p for p in sorted(pck.parent.iterdir()) if p.name.lower() == GAMEEXE.lower() and p.is_file()), None)


def _check_scene_pck(target: Path, backup: Path, original: str, installed_sha: str | None,
                     recorded: str | None) -> bool:
    """Refuses a `Scene.pck` that is not the game's or our last patch; True when the backup is still to be made."""
    current = _sha256(target)
    if installed_sha is not None and current == installed_sha:  # ours: only the patch changes
        if original != recorded:
            raise InstallConflict("this patch was built from a different Scene.pck than the one this project "
                                  "backed up; extract and build again")
        _require_backup(backup, recorded, "restore it by hand before installing again")
        return False
    if current != original:
        raise InstallConflict("the Scene.pck in the game folder is neither the one this patch was built from nor "
                              "our last patch; the game may have been updated: extract and build again")
    # the first install, or the original put back by hand
    if backup.exists() and not _is_ours(backup, original):  # never overwritten
        raise InstallConflict(f"the game folder already has a {backup.name} that is not this game's "
                              "Scene.pck; move it out first")
    return not backup.exists()


def _make_backup(target: Path, backup: Path, original: str | None) -> None:
    _copy_in_place(target, backup)
    if not _is_ours(backup, original):  # a full disk, a scanner: the copy is not what we asked for
        backup.unlink(missing_ok=True)  # or every later install refuses a backup it cannot explain
        raise InstallConflict(f"could not back up {target.name} as {backup.name}; nothing was changed")


def _plan_gameexe_install(game_path: Path, target: Path, built: tuple[str, str] | None,
                          files: dict[str, str]) -> _GameexePlan | None:
    """The `Scene.pck` rules again for `Gameexe.dat`: `built` is (the build's hash, the game's own hash) or None for a
    build without a font. None back means there is nothing to do to the file."""
    dat = _gameexe_beside(target)
    if dat is None:
        if built is not None:
            raise InstallConflict("the game folder has no Gameexe.dat beside its Scene.pck, so the font cannot be "
                                  "installed; re-import the game folder")
        return _plan_vanished_gameexe(game_path, target, files)
    rel = dat.relative_to(game_path).as_posix()
    backup = dat.with_name(dat.name + BACKUP_SUFFIX)
    ours, recorded = files.get(rel), files.get(rel + BACKUP_SUFFIX)
    current = _sha256(dat)
    is_ours = ours is not None and current == ours
    if built is None:  # no font: whatever an earlier build put here goes back
        if ours is None:
            return None
        if is_ours:
            _require_backup(backup, recorded, "restore it by hand before installing again")
            return _GameexePlan(dat, backup, rel, recorded, new=False)
        if recorded is not None and current == recorded:  # put back by hand
            return _GameexePlan(dat, backup, rel, recorded, new=False, restore=False)
        raise InstallConflict("the Gameexe.dat in the game folder is not the one we installed; it may have been "
                              "edited: restore it by hand before installing again")
    original = built[1]
    if is_ours:
        if original != recorded:
            raise InstallConflict("this patch was built from a different Gameexe.dat than the one this project "
                                  "backed up; extract and build again")
        _require_backup(backup, recorded, "restore it by hand before installing again")
        return _GameexePlan(dat, backup, rel, original, new=True)
    if current != original:
        raise InstallConflict("the Gameexe.dat in the game folder is neither the one this patch was built from nor "
                              "our last one; the game may have been updated: extract and build again")
    if backup.exists() and not _is_ours(backup, original):  # never overwritten
        raise InstallConflict(f"the game folder already has a {backup.name} that is not this game's "
                              "Gameexe.dat; move it out first")
    return _GameexePlan(dat, backup, rel, original, new=True, needs_backup=not backup.exists())


def _plan_gameexe_uninstall(game_path: Path, target: Path, files: dict[str, str]) -> _GameexePlan | None:
    """The `Gameexe.dat` we installed, when one is recorded: it goes back only while it is still ours."""
    dat = _gameexe_beside(target)
    if dat is None:
        return _plan_vanished_gameexe(game_path, target, files)
    try:
        rel = dat.resolve().relative_to(game_path.resolve()).as_posix()
    except ValueError:
        return None
    ours, original = files.get(rel), files.get(rel + BACKUP_SUFFIX)
    if ours is None:
        return None  # a Gameexe.dat nobody installed is not ours to touch
    backup = dat.with_name(dat.name + BACKUP_SUFFIX)
    current = _sha256(dat)
    if current == ours:
        _require_backup(backup, original, "nothing was changed")
        return _GameexePlan(dat, backup, rel, original, new=False)
    if original is not None and current == original:  # the owner put the original back by hand
        return _GameexePlan(dat, backup, rel, original, new=False, restore=False)
    raise InstallConflict("the Gameexe.dat in the game folder is not the one we installed; nothing was changed")


def _plan_vanished_gameexe(game_path: Path, target: Path, files: dict[str, str]) -> _GameexePlan | None:
    """Our `Gameexe.dat` is recorded but gone from the game folder: its backup goes back under the recorded name, or
    nothing changes and the install or uninstall refuses. None when no `Gameexe.dat` of ours is recorded."""
    try:
        folder = target.resolve().parent.relative_to(game_path.resolve()).as_posix()
    except ValueError:
        return None
    for rel in files:
        key = PurePosixPath(rel)  # its parent is "." at the game root, as `folder` is
        if key.parent.as_posix() != folder or key.name.lower() != GAMEEXE.lower():
            continue
        dat = game_path / rel
        backup = dat.with_name(dat.name + BACKUP_SUFFIX)
        original = files.get(rel + BACKUP_SUFFIX)
        _require_backup(backup, original, "restore the game's own Gameexe.dat by hand first")
        return _GameexePlan(dat, backup, rel, original, new=False)
    return None


def _stage_gameexe(patch: Path, plan: _GameexePlan | None) -> Path | None:
    """The build's `Gameexe.dat` copied beside the game's, so the swap itself is one rename."""
    if plan is None or not plan.new:
        return None
    staged = plan.dat.with_name(plan.dat.name + ".part")
    try:
        shutil.copyfile(patch.with_name(GAMEEXE), staged)
    except BaseException:
        staged.unlink(missing_ok=True)
        raise
    return staged


def _swap_gameexe(plan: _GameexePlan, staged: Path | None) -> None:
    if plan.new:
        os.replace(staged, plan.dat)
    elif plan.restore:
        os.replace(plan.backup, plan.dat)  # restore and delete the backup in one step
    elif _is_ours(plan.backup, plan.original):
        plan.backup.unlink()  # restored by hand: the backup is ours to clear


def _built_from(patch: Path) -> tuple[str, tuple[str, str] | None]:
    """The hash of the archive the patch was built from, from the record beside it, and, when the build set a font, the
    hashes of its `Gameexe.dat` and of the game's own.

    A build that failed after repacking can leave a record with no archive, or a truncated archive beside an older
    record, so the record is never trusted on its own: the archive must exist and hash to the one the record names,
    and so must the `Gameexe.dat` a record names.
    """
    digest = _sha256(patch)
    if digest is None:
        raise ValueError(STALE_PATCH)
    try:
        record = json.loads(patch.with_name(BUILD_MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError(STALE_PATCH) from None
    original = record.get("original_sha256") if isinstance(record, dict) else None
    if not isinstance(original, str) or not original:
        raise ValueError(STALE_PATCH)
    if record.get("patch_sha256") != digest:  # an older build recorded none, so nothing vouches for this archive
        raise ValueError(STALE_PATCH_UNRECORDED)
    if "gameexe_sha256" not in record:
        return original, None
    built, game_own = record["gameexe_sha256"], record.get("gameexe_original_sha256")
    if not isinstance(built, str) or not isinstance(game_own, str) or not game_own:
        raise ValueError(STALE_PATCH)
    actual = _sha256(patch.with_name(GAMEEXE))
    if actual is None:
        raise ValueError(STALE_PATCH)
    if actual != built:
        raise ValueError(STALE_PATCH_UNRECORDED)
    return original, (built, game_own)


def _require_backup(backup: Path, original: str | None, reason: str) -> None:
    """The backup must be the original this project recorded, or nothing is touched."""
    if original is None or not _is_ours(backup, original):
        raise InstallConflict(f"{backup.name} is missing or is not the original this project backed up; {reason}")


def _recorded_target(game_path: Path, name: str | None) -> Path | None:
    """The file a recorded name refers to, or None when it is not a `Scene.pck` inside the game folder.

    The name comes out of the database, which a hand edit or an older bug could have filled with anything, and
    Windows stores a path with either separator, so both are accepted.
    """
    if not name:
        return None
    target = game_path / name.replace("\\", "/")
    if target.name.lower() != _PCK_NAME or not _inside(target, game_path):
        return None
    return target
