"""SiglusEngine: the game is recognised by its exe and `Scene.pck`.

The import reads the folder Extract with bundled tools leaves: each scene's `.ss` gives the lines and its `.dat.csv`
says which rows hold them. Everything the build reads is staged beside the scenes, so `source/` is self-contained.
`export_scripts` and `build_patch` are part 2 of this engine, and `install_patch` and `uninstall_patch` with them:
until then they raise `PART_TWO`, which the routes already answer with a message the owner can read.

The refusals are not one exception type by accident. The build route reads a `ValueError` as "nothing to export" and
answers 409, so the build's refusals are `RuntimeError`s (424, with the message); the install and uninstall routes
answer a `ValueError` with 422 and would turn a `RuntimeError` into a 500, so theirs are `ValueError`s.
"""

import csv
import hashlib
import shutil
from collections.abc import Iterable
from pathlib import Path

from app.core.config import Settings
from app.engines.base import (
    EngineAdapter,
    ExportMessage,
    ExtractedFile,
    ExtractedMessage,
    ImportFailed,
    ImportResult,
    InstallResult,
    NeedsExtraction,
)
from app.engines.kirikiri.adapter import _stage_bytes
from app.engines.siglus.ss_parser import decode_ss, parse_ss
from app.engines.siglus.textmap import match_messages, read_rows
from app.engines.yuris.adapter import _folder_files, _hash

# Kirikiri's dump and agent extraction refuse a Siglus project with this.
NOTHING_TO_EXTRACT = (
    "Dump by playing and Let an agent extract are Kirikiri's; a Siglus game's scripts come from Extract with bundled tools"
)
# What the build, install and uninstall say until part 2 replaces them.
PART_TWO = (
    "Siglus builds arrive in part 2 of the Siglus engine; this version imports and translates a Siglus game but cannot "
    "build a patch yet"
)

_EXE_NAMES = frozenset({"siglusengine.exe", "siglusengine.exe.org"})
_PCK_NAME = "scene.pck"

# A scene `a.ss` has its text map `a.dat.csv` beside it. `Gameexe.ini` is the game's config, not a scene.
SCENE_SUFFIX = ".ss"
TEXT_MAP_SUFFIX = ".dat.csv"
# Part 2 repacks from these alone: the scenes' `.dat` (and `暗号.dat`), the `.inc` global tables, and the original
# archive, which is the `--angou` key source and the comparison baseline.
BUILD_INPUT_SUFFIXES = (".dat", ".inc")
ORIGINAL_PCK = "Scene.original.pck"


def _text_map_rel(rel: str) -> str:
    """The text map's path beside the scene: `a/b.ss` reads `a/b.dat.csv`."""
    return rel[: -len(SCENE_SUFFIX)] + TEXT_MAP_SUFFIX


def _scene_dat(rel: str) -> str:
    """The scene's `.dat`, named as the scene is: part 2 pairs `<stem>.dat.csv` with `<stem>.dat` by exact name."""
    return rel[: -len(SCENE_SUFFIX)] + ".dat"


def _by_case(found: Iterable[str]) -> dict[str, str]:
    """{lower-cased path: the path as the folder spells it}, so a name is resolved whatever its case."""
    return {rel.lower(): rel for rel in found}


def _scene(folder: Path, rel: str, names: dict[str, str]) -> tuple[bytes, bytes, list[ExtractedMessage]]:
    """The scene's bytes, its text map's bytes and its messages, or a `ValueError` when the two do not agree.

    Everything is read here, so staging only writes: a scene is never left half-copied.

    The text map is found by case-insensitive stem, since the tool does not always use the scene's case
    (`_00_GION.ss` has `_00_gion.dat.csv`), and a case-sensitive filesystem would otherwise refuse the scene.

    The text map is the authority on what the scene holds: a dialogue or speaker row no message claims means text
    outside the shapes the parser reads (or a line its narrow native rule skipped), so the scene is refused rather
    than imported with those lines missing. An unclaimed asset row (kind 3) is not counted, since asset names live
    there too.
    """
    data = (folder / rel).read_bytes()
    parsed = parse_ss(decode_ss(data))
    raw = (folder / names.get(_text_map_rel(rel).lower(), _text_map_rel(rel))).read_bytes()
    matched = match_messages(parsed, read_rows(raw.decode("utf-8-sig")))
    if matched.unclaimed:
        raise ValueError(f"rows no message claims: {', '.join(str(i) for i in matched.unclaimed)}")
    return data, raw, [
        ExtractedMessage(m.ordinal, "dialogue" if m.speaker else "narration", m.speaker, m.text,
                         _hash(m.speaker, m.text))
        for m in parsed
    ]


def _stage_build_inputs(stage: Path, folder: Path, found: Iterable[str], story: Iterable[str]) -> None:
    """Copy what part 2's build repacks from: every `.dat` (the scenes and `暗号.dat`) and `.inc`, and the original
    archive. A missing one is not an import error; the build says so. A scene's `.dat` is written under the scene's
    own name, whatever case the game spells it in, so part 2's `<stem>.dat` + `<stem>.dat.csv` pairing is exact."""
    scenes = {_scene_dat(rel).lower(): _scene_dat(rel) for rel in story}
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


class SiglusAdapter(EngineAdapter):
    def __init__(self, settings: Settings):
        self.settings = settings

    @classmethod
    def engine_name(cls) -> str:
        return "siglus"

    @classmethod
    def writes_cp932(cls) -> bool:
        return True  # a `.ss` script is cp932 text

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
        scene with no messages is skipped silently, and every scene failing is an import failure, since importing
        nothing would orphan every line the project has. `game_path`, `exclude_archives` and `encrypted` do not
        apply: the job already read the archive.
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
        """Each scene with its text map, the scenes that could not be read whole, and why. A scene with no message is
        staged nowhere: it has nothing to translate and part 2 writes nothing back into it."""
        files: list[ExtractedFile] = []
        unreadable: list[str] = []
        reasons: dict[str, str] = {}
        names = _by_case(_folder_files(folder))
        for rel in story:
            try:
                data, text_map, messages = _scene(folder, rel, names)
            except (ValueError, OSError, csv.Error) as e:  # a bad scene: SsParseError, CsvError, UnmatchedMessage, an
                unreadable.append(rel)  # undecodable byte, a text map missing or unreadable, or one the csv reader
                reasons[rel] = str(e)  # refuses (a field over its limit: a csv.Error, not a ValueError)
                continue
            if not messages:  # read fine, nothing to translate
                continue
            _stage_bytes(stage, rel, data)
            _stage_bytes(stage, _text_map_rel(rel), text_map)
            files.append(ExtractedFile(rel, hashlib.sha256(data).hexdigest(), messages))
        return files, unreadable, reasons

    def export_scripts(
        self, workdir: Path, config: dict, messages: dict[str, list[ExportMessage]], out_dir: Path
    ) -> list[Path]:
        raise RuntimeError(PART_TWO)

    def build_patch(self, scripts_dir: Path, out_dir: Path, workdir: Path) -> Path:
        raise RuntimeError(PART_TWO)

    def install_patch(
        self,
        patch: Path,
        game_path: Path,
        needs_dll: bool,
        installed_name: str | None,
        installed_sha: str | None,
        installed_files: dict[str, str] | None = None,
    ) -> InstallResult:
        raise ValueError(PART_TWO)

    def uninstall_patch(
        self,
        game_path: Path,
        installed_name: str | None,
        installed_sha: str | None,
        installed_dll: bool,
        installed_files: dict[str, str] | None = None,
    ) -> None:
        raise ValueError(PART_TWO)
