"""TyranoScript: scripts read straight from the game's `resources/app.asar`.

The import makes one file per script with Japanese text and stages in `source.new/`, byte for byte, each of those and
each script that declares a shown name, beside `META_FILE`: the archive's size and hash, the game's normal font size and
where each staged script came from. The game folder is only read.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import re
import shutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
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
from app.engines.hibiki.adapter import _stage_script
from app.engines.import_log import EventLog, ImportCancelled
from app.engines.kirikiri.ks_parser import NotText, ParseError, ParserConfig, decode_script, tokenize
from app.engines.tyranoscript.asar import Archive, AsarError
from app.engines.tyranoscript.game_files import is_game_folder, open_game
from app.engines.tyranoscript.layout import Box, read_box
from app.engines.tyranoscript.script import (
    Message,
    ScriptError,
    Token,
    decode,
    read_macros,
    read_messages,
    read_tokens,
    tag_attrs,
    tag_name,
)

META_FILE = "tyranoscript-import.json"
NOT_BUILT = "Build does not support TyranoScript games yet."
NOTHING_TO_EXTRACT = (
    "Dump by playing and Let an agent extract are Kirikiri's; a TyranoScript game's scripts are read directly from its "
    "app.asar"
)
LEFT_OUT_SHOWN = 20  # left-out lines named in the log message; the event's data holds them all
_FOLDER = "data/scenario/"
_CONFIG = "data/system/Config.tjs"
_NO_BOX = "the game does not say how big its text box is; check Settings > Text box"
_JAPANESE = re.compile("[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\u3005]")


@dataclass(frozen=True)
class _Script:
    name: str  # the project's: the path below `data/scenario/` with `_` for `/`
    path: str  # in the archive
    data: bytes
    tokens: list[Token]


class TyranoScriptAdapter(EngineAdapter):
    def __init__(self, settings: Settings):
        self.settings = settings

    @classmethod
    def engine_name(cls) -> str:
        return "tyranoscript"

    @classmethod
    def writes_cp932(cls) -> bool:
        return False  # a `.ks` is UTF-8 or UTF-16

    @classmethod
    def plain_text(cls) -> bool:
        return False

    @classmethod
    def wraps_text(cls) -> bool:
        return False  # the game wraps between words itself

    @classmethod
    def reads_speaker_names(cls) -> bool:
        return True

    @classmethod
    def nothing_to_extract(cls) -> str | None:
        return NOTHING_TO_EXTRACT

    def is_sidecar(self, rel: str) -> bool:
        return True  # a `.ks`, but not one the Kirikiri parser may read

    def patch_filename(self) -> str:
        return ""

    def starting_values(self, game_path: Path) -> dict:
        try:
            archive = open_game(Path(game_path))
            box = _read_box(archive, _read_scripts(archive, None)[0])
        except (ImportFailed, OSError, ValueError):
            return {}
        if box is None:
            return {}
        return {
            "chars_per_line": box.chars,
            "lines_per_box": box.rows,
            "parser_config": {"bgi_default_font_size": box.font_size},  # so a larger message gets a smaller box
        }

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
        """Read every script's messages and choices; `extracted_dir`, `encrypted` and `installed_files` do not apply,
        since our patched archive says what it is.

        `on_event` streams each event as it is logged; `cancelled` is polled at the start, before each script and before
        the record is written, and a true answer raises `ImportCancelled` with `source.new` removed.
        """
        log = EventLog(on_event)
        try:
            return _import(Path(game_path), workdir, log, cancelled)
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
        raise RuntimeError(NOT_BUILT)

    def build_patch(self, scripts_dir: Path, out_dir: Path, workdir: Path) -> Path:
        raise RuntimeError(NOT_BUILT)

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
        """Nothing was installed. The Uninstall route calls this anyway and does not catch a `RuntimeError`."""


def _check_cancelled(cancelled: Callable[[], bool] | None) -> None:
    if cancelled is not None and cancelled():
        raise ImportCancelled()


def _import(game_path: Path, workdir: Path, log: EventLog, cancelled: Callable[[], bool] | None) -> ImportResult:
    stage = workdir / "source.new"
    shutil.rmtree(stage, ignore_errors=True)
    _check_cancelled(cancelled)
    archive = open_game(game_path)
    log.add("info", f"reading resources/{archive.path.name}")
    try:
        stage.mkdir(parents=True)
        scripts, unreadable = _read_scripts(archive, cancelled)
        files, staged = _script_files(scripts, log, unreadable)
        if not files:
            raise ImportFailed("", 0, "no script with any Japanese text found")
        box = _read_box(archive, scripts)
        if box is None:
            log.add("guard", _NO_BOX)
        record = _record(archive, box, staged)
        _check_cancelled(cancelled)
        for script in staged:
            _stage_script(stage, script.name, script.data)
        (stage / META_FILE).write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    except (OSError, ValueError) as e:  # a `UnicodeError` or a NUL from an odd name is a `ValueError`
        shutil.rmtree(stage, ignore_errors=True)
        raise ImportFailed("", 0, f"cannot stage the import: {e}") from e
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
        raise
    lines = sum(len(f.messages) for f in files)
    log.add("info", f"imported {len(files)} script(s), {lines} line(s)", decision=True,
            data={"files": len(files), "lines": lines})
    return ImportResult(files, False, unreadable=list(unreadable), events=log.events)


def _project_names(paths: Sequence[str]) -> dict[str, str]:
    """The app matches files by their last name only, so a subfolder goes into the name. A name already taken, in any
    letter case, gets a number."""
    taken: set[str] = set()
    names: dict[str, str] = {}
    for path in paths:
        flat = path[len(_FOLDER):].replace("/", "_")
        name, number = flat, 1
        while name.casefold() in taken:
            number += 1
            name = f"{flat[:-3]}_{number}{flat[-3:]}"
        taken.add(name.casefold())
        names[path] = name
    return names


def _read_scripts(
    archive: Archive, cancelled: Callable[[], bool] | None
) -> tuple[list[_Script], dict[str, str]]:
    """The scripts in archive-name order, and why each of the others could not be read."""
    paths = sorted(p for p in archive.entries if p.startswith(_FOLDER) and p.lower().endswith(".ks"))
    scripts: list[_Script] = []
    unreadable: dict[str, str] = {}
    for path, name in _project_names(paths).items():
        _check_cancelled(cancelled)
        try:
            data = archive.read(path)
            scripts.append(_Script(name, path, data, read_tokens(decode(data)[0])))
        except (AsarError, ScriptError) as e:
            unreadable[name] = str(e)
    return scripts, unreadable


def _declarations(tokens: Sequence[Token]) -> tuple[set[str], dict[str, str]]:
    """The ids `[chara_new]` declares, and the shown name of each that has one; the last declaration counts."""
    ids: set[str] = set()
    shown: dict[str, str] = {}
    for token in tokens:
        if token.kind == "tag" and tag_name(token) == "chara_new":
            attrs = tag_attrs(token)
            if "name" in attrs:
                ids.add(attrs["name"].value)
                if "jname" in attrs:
                    shown[attrs["name"].value] = attrs["jname"].value
    return ids, shown


def _left_out(message: Message) -> bool:
    """The engine runs text that starts with `&` or `%` as code, and the shared tag code must split a message into the
    text and tags the game does: it reads a line that starts with `;` as a comment, for one. A message over several
    lines has one text piece per line, which that code reads as one."""
    if any(piece.startswith(("&", "%")) for piece in message.pieces):
        return True
    expected: list[tuple[str, str]] = []
    for is_tag, pieces in itertools.groupby(message.pieces, key=lambda piece: piece.startswith("[")):
        if is_tag:
            expected.extend(("tag", tag) for tag in pieces)
        else:
            expected.append(("text", "".join(pieces)))
    try:
        tokens = tokenize(message.raw, ParserConfig())
    except ParseError:
        return True
    return [(t.kind, message.raw[t.start:t.end]) for t in tokens] != expected


def _message(ordinal: int, message: Message, names: Mapping[str, str]) -> ExtractedMessage:
    shown = names.get(message.name, message.name)
    speaker = shown if shown.strip() and message.kind == "message" else None
    line_type = "choice" if message.kind == "choice" else "dialogue" if speaker else "narration"
    digest = hashlib.sha256(f"{message.name}\0{message.raw}".encode()).hexdigest()
    return ExtractedMessage(ordinal, line_type, speaker, message.raw, digest, message.font_size)


def _script_file(
    script: _Script, macros: Mapping[str, frozenset[str]], names: Mapping[str, str], left_out: list[str]
) -> ExtractedFile | None:
    """An ordinal is the message's place in the script, so a left-out line keeps its number."""
    messages = []
    for ordinal, message in enumerate(read_messages(script.tokens, macros)):
        if _left_out(message):
            left_out.append(f"{script.name} line {message.line + 1}")
        else:
            messages.append(_message(ordinal, message, names))
    if not any(_JAPANESE.search(m.source_raw) for m in messages):
        return None
    return ExtractedFile(script.name, hashlib.sha256(script.data).hexdigest(), messages)


def _script_files(
    scripts: Sequence[_Script], log: EventLog, unreadable: Mapping[str, str]
) -> tuple[list[ExtractedFile], list[_Script]]:
    """The files of the project and the scripts to stage, with what was not imported logged."""
    # Macros are global to the game and often stand in a file of their own.
    macros = read_macros([token for script in scripts for token in script.tokens])
    declared = {script.name: _declarations(script.tokens) for script in scripts}
    shared: dict[str, str] = {}
    for _, shown in reversed(declared.values()):  # so the first script by name that declares an id wins
        shared.update(shown)
    files: list[ExtractedFile] = []
    staged: list[_Script] = []
    left_out: list[str] = []
    for script in scripts:
        own = declared[script.name][1]
        file = _script_file(script, macros, {**shared, **own}, left_out)
        if file:
            files.append(file)
        if file or own:
            staged.append(script)
    _report(log, unreadable, left_out)
    _report_japanese(log, scripts, declared)
    return files, staged


def _report(log: EventLog, unreadable: Mapping[str, str], left_out: list[str]) -> None:
    if unreadable:
        reasons = "; ".join(f"{name}: {reason}" for name, reason in unreadable.items())
        log.add("guard", f"could not read {len(unreadable)} script(s): {reasons}",
                data={"unreadable": dict(unreadable)})
    if left_out:
        more = len(left_out) - LEFT_OUT_SHOWN
        named = "; ".join(left_out[:LEFT_OUT_SHOWN]) + (f", and {more} more" if more > 0 else "")
        log.add("guard", f"left out {len(left_out)} line(s), which stay Japanese: {named}",
                data={"left_out": left_out})


def _report_japanese(
    log: EventLog, scripts: Sequence[_Script], declared: Mapping[str, tuple[set[str], dict[str, str]]]
) -> None:
    """Japanese that no translation will reach: names without a `[chara_new]`, and text drawn by tags or macros."""
    known = {name for ids, shown in declared.values() for name in (*ids, *shown.values())}
    used = (token.value for script in scripts for token in script.tokens if token.kind == "name")
    names = [name for name in dict.fromkeys(used) if name.strip() and name not in known]
    if names:
        log.add("info", f"{len(names)} speaker name(s) have no [chara_new] and stay Japanese: {', '.join(names)}",
                data={"names": names})
    pieces = sum(_unimported(script.tokens) for script in scripts)
    if pieces:
        log.add("info", f"{pieces} piece(s) of Japanese in [ptext], [mtext] and macros will not be translated",
                data={"pieces": pieces})


def _unimported(tokens: Sequence[Token]) -> int:
    count, in_macro = 0, False
    for token in tokens:
        if token.kind == "text" and in_macro:
            count += bool(_JAPANESE.search(token.value))
        elif token.kind == "tag":
            name = tag_name(token)
            in_macro = name == "macro" or (in_macro and name != "endmacro")
            if name in ("ptext", "mtext"):
                text = tag_attrs(token).get("text")
                count += bool(text and _JAPANESE.search(text.value))
    return count


def _read_box(archive: Archive, scripts: Sequence[_Script]) -> Box | None:
    try:
        config = decode_script(archive.read(_CONFIG))[0]
    except (KeyError, AsarError, NotText):
        return None
    return read_box((script.tokens for script in scripts), config)


def _record(archive: Archive, box: Box | None, staged: Sequence[_Script]) -> dict:
    with archive.path.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    return {
        "size": archive.path.stat().st_size,
        "sha256": digest,
        "font_size": box.font_size if box else None,
        "scripts": {script.name: script.path for script in staged},
    }
