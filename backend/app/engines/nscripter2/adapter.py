"""NScripter2: scripts read straight from the game's loose files and `.ns2` archives.

The import makes one file per scene and stages `system.lua` and every script with text in `source.new/`, beside
`META_FILE`: the text box, the name and size of every archive, the hash of every loose file read and where each staged
file came from. Build needs those and never reads the game folder.
"""

import hashlib
import json
import re
import shutil
from collections.abc import Callable, Mapping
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
)
from app.engines.import_log import EventLog, ImportCancelled
from app.engines.nscripter2 import build
from app.engines.nscripter2.game_files import META_FILE, GameFiles, is_game_folder, read_game_files
from app.engines.nscripter2.markup import UnknownMarkup, to_plain
from app.engines.nscripter2.script import Scene, ScriptError, Text, read_box, read_scenes

NOT_BUILT = "Build does not support NScripter2 games yet."
NOTHING_TO_EXTRACT = (
    "Dump by playing and Let an agent extract are Kirikiri's; an NScripter2 game's scripts are read directly from its "
    "folder and archives"
)
LEFT_OUT_SHOWN = 20  # left-out lines named in the log message; the event's data holds them all
SMALLEST_BOX = (25, 5)  # full-width cells by rows: the smallest measured, for a game that does not say its own
_SCRIPT = re.compile(r"[0-9]{2}\.txt")
_HEART_RULE = re.compile('"〓"\\s*,\\s*"[❤♥♡]"')
_UTF8_FLAG = re.compile(r"^basic\.utf8_flag[ \t]*=[ \t]*1", re.MULTILINE)


class NScripter2Adapter(EngineAdapter):
    def __init__(self, settings: Settings):
        self.settings = settings

    @classmethod
    def engine_name(cls) -> str:
        return "nscripter2"

    @classmethod
    def writes_cp932(cls) -> bool:
        return True  # a `NN.txt` script is cp932

    @classmethod
    def overflow_stops_game(cls) -> bool:
        return True

    @classmethod
    def plain_text(cls) -> bool:
        return True

    @classmethod
    def wraps_text(cls) -> bool:
        return True  # text that does not fit stops the game

    @classmethod
    def nothing_to_extract(cls) -> str | None:
        return NOTHING_TO_EXTRACT

    def is_sidecar(self, rel: str) -> bool:
        return True  # the export writes a script whole

    def patch_filename(self) -> str:
        return ""  # the patch is loose files

    def starting_values(self, game_path: Path) -> dict:
        """The game's own text box. A character takes a full cell, and a row filled exactly breaks itself, so a row
        holds one half-width character less than twice the box."""
        try:
            box = _read_ui_box(read_game_files(game_path, {}))
        except ImportFailed:
            box = None
        width, rows = box or SMALLEST_BOX
        return {"chars_per_line": width * 2 - 1, "lines_per_box": rows}

    def identify(self, game_path: Path) -> bool:
        return is_game_folder(game_path)

    def import_scripts(
        self,
        game_path: Path,
        extracted_dir: Path | None,
        workdir: Path,
        config: dict,
        exclude_archives: frozenset[str],
        encrypted: bool | None,
        first_import: bool = False,
        *,
        on_event: Callable[[dict], None] | None = None,
        cancelled: Callable[[], bool] | None = None,
        installed_files: Mapping[str, str] | None = None,
    ) -> ImportResult:
        """Read every scene's messages and choices; `extracted_dir` and `encrypted` do not apply.

        `on_event` streams each event as it is logged; `cancelled` is polled at the start, before each script and before
        the record is written, and a true answer raises `ImportCancelled` with `source.new` removed.
        """
        log = EventLog(on_event)
        try:
            return _import(Path(game_path), workdir, installed_files or {}, log, cancelled)
        except ImportFailed as e:
            if not e.events:
                where = e.relative_path
                log.add("failed", f"{where}: {e.reason}" if where else e.reason,
                        data={"file": where} if where else None)
                e.events = list(log.events)
            raise

    def export_scripts(
        self,
        workdir: Path,
        config: dict,
        messages: dict[str, list[ExportMessage]],
        out_dir: Path,
        names: Mapping[str, str] | None = None,
    ) -> list[Path]:
        """The files are written only when all of them are good, so a refused build leaves no folder."""
        if out_dir.exists():
            shutil.rmtree(out_dir)
        files = build.patch_files(workdir / "source", messages)
        if files:
            out_dir.mkdir(parents=True)
        for name, data in files.items():
            (out_dir / name).write_bytes(data)
        return [out_dir / name for name in files]

    def build_patch(self, scripts_dir: Path, out_dir: Path, workdir: Path) -> Path:
        """The patch is the exported folder, beside a copy of the import record it was built from."""
        if not (scripts_dir / "system.lua").is_file():
            raise ValueError("nothing to export")
        shutil.copyfile(workdir / "source" / META_FILE, out_dir / META_FILE)
        return scripts_dir

    def install_patch(
        self,
        patch: Path,
        game_path: Path,
        needs_dll: bool,
        installed_name: str | None,
        installed_sha: str | None,
        installed_files: dict[str, str] | None = None,
    ) -> InstallResult:
        raise RuntimeError(NOT_BUILT)

    def uninstall_patch(
        self,
        game_path: Path,
        installed_name: str | None,
        installed_sha: str | None,
        installed_dll: bool,
        installed_files: dict[str, str] | None = None,
    ) -> None:
        """Nothing is ever installed yet, and the Uninstall route does not catch a `RuntimeError`."""


def _check_cancelled(cancelled: Callable[[], bool] | None) -> None:
    if cancelled is not None and cancelled():
        raise ImportCancelled()


def _import(
    game_path: Path, workdir: Path, installed: Mapping[str, str], log: EventLog,
    cancelled: Callable[[], bool] | None,
) -> ImportResult:
    stage = workdir / "source.new"
    shutil.rmtree(stage, ignore_errors=True)
    _check_cancelled(cancelled)
    game = read_game_files(game_path, installed)
    _log_sources(game, log)
    hearts = _check_root(game)
    try:
        stage.mkdir(parents=True)
        files, unreadable, staged = _read_scripts(game, stage, hearts, log, cancelled)
        if not files:
            raise ImportFailed("", 0, "no script with any text found")
        box = _box(game, log)
        _check_cancelled(cancelled)
        _write_stage(stage, game, ["system.lua", *staged], box)
    except OSError as e:
        shutil.rmtree(stage, ignore_errors=True)
        raise ImportFailed("", 0, f"cannot stage the import: {e}") from e
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
        raise
    lines = sum(len(f.messages) for f in files)
    log.add("info", f"imported {len(files)} scene(s), {lines} line(s)", decision=True,
            data={"files": len(files), "lines": lines})
    return ImportResult(files, False, unreadable=unreadable, events=log.events)


def _log_sources(game: GameFiles, log: EventLog) -> None:
    archives = ", ".join(path.name for path in game.archives)
    loose = sum(file.origin == "loose" for file in game.files.values())
    read = " and ".join(filter(None, (archives, f"{loose} loose file(s)" if loose else "")))
    log.add("info", f"reading {read}")
    for name in game.skipped:
        log.add("info", f"skipped {name}: it is our own patch", data={"file": name})


def _check_root(game: GameFiles) -> bool:
    """Refuses a game this cannot read, and says whether it shows `〓` as a heart."""
    if "system.lua" not in game.files:
        raise ImportFailed("", 0, "the game has no system.lua, in its folder or its archives")
    root = game.files["root.lua"].data.decode("utf-8-sig", errors="replace") if "root.lua" in game.files else ""
    if _UTF8_FLAG.search(root):
        raise ImportFailed("root.lua", 0, "the game's scripts are UTF-8, which is not supported")
    return any(_HEART_RULE.search(row) for row in root.splitlines() if not row.lstrip().startswith("--"))


def _message(ordinal: int, text: Text, hearts: bool) -> ExtractedMessage:
    line_type = "choice" if text.kind == "choice" else "dialogue" if text.speaker else "narration"
    return ExtractedMessage(ordinal, line_type, text.speaker, to_plain(text.raw, hearts), text.source_hash)


def _scene_file(
    script: str, digest: str, scene: Scene, hearts: bool, left_out: list[str]
) -> ExtractedFile | None:
    """An ordinal is the text's place in the scene, so a left-out line keeps its number."""
    messages = []
    for ordinal, text in enumerate(scene.texts):
        try:
            messages.append(_message(ordinal, text, hearts))
        except UnknownMarkup as e:
            left_out.append(f"{script} line {text.line + 1}: {e}")
    return ExtractedFile(scene.name, digest, messages) if messages else None


def _read_scripts(
    game: GameFiles, stage: Path, hearts: bool, log: EventLog, cancelled: Callable[[], bool] | None
) -> tuple[list[ExtractedFile], list[str], list[str]]:
    """The scene files, the scripts that could not be read, and the scripts staged."""
    files: list[ExtractedFile] = []
    unreadable: dict[str, str] = {}
    staged: list[str] = []
    left_out: list[str] = []
    for name in sorted(filter(_SCRIPT.fullmatch, game.files)):
        _check_cancelled(cancelled)
        data = game.files[name].data
        try:
            scenes = read_scenes(name.removesuffix(".txt"), data)
        except ScriptError as e:
            unreadable[name] = str(e)
            continue
        digest = hashlib.sha256(data).hexdigest()
        found = list(filter(None, (_scene_file(name, digest, scene, hearts, left_out) for scene in scenes)))
        if found:
            files.extend(found)
            staged.append(name)
    _report(log, unreadable, left_out)
    return files, list(unreadable), staged


def _report(log: EventLog, unreadable: dict[str, str], left_out: list[str]) -> None:
    if unreadable:
        reasons = "; ".join(f"{name}: {reason}" for name, reason in unreadable.items())
        log.add("guard", f"could not read {len(unreadable)} script(s): {reasons}", data={"unreadable": unreadable})
    if left_out:
        more = len(left_out) - LEFT_OUT_SHOWN
        named = "; ".join(left_out[:LEFT_OUT_SHOWN]) + (f", and {more} more" if more > 0 else "")
        log.add("guard", f"left out {len(left_out)} line(s), which stay Japanese: {named}",
                data={"left_out": left_out})


def _read_ui_box(game: GameFiles) -> tuple[int, int] | None:
    ui = game.files.get("00.txt")
    try:
        return read_box(ui.data.decode("cp932")) if ui else None
    except UnicodeDecodeError:
        return None


def _box(game: GameFiles, log: EventLog) -> tuple[int, int] | None:
    box = _read_ui_box(game)
    if box is None:
        log.add("guard", "Build will refuse: the game's 00.txt does not say how big its text box is")
    return box


def _write_stage(stage: Path, game: GameFiles, staged: list[str], box: tuple[int, int] | None) -> None:
    """The names are fixed or `NN.txt`, so none can point outside `stage`."""
    for name in staged:
        (stage / name).write_bytes(game.files[name].data)
    record = {
        "box": box,
        "archives": [{"name": path.name, "size": path.stat().st_size} for path in game.archives],
        "loose": {name: hashlib.sha256(file.data).hexdigest()
                  for name, file in game.files.items() if file.origin == "loose"},
        "origins": {name: game.files[name].origin for name in staged},
    }
    (stage / META_FILE).write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
