"""TyranoScript: scripts read straight from the game's `resources/app.asar`.

The import makes one file per script with Japanese text and stages in `source.new/`, byte for byte, every script it
could read, beside `META_FILE`: the archive's size and hash, the game's normal font size and where each staged script
came from. An import only reads the game folder.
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
from app.engines.tyranoscript import build, install
from app.engines.tyranoscript.asar import Archive, AsarError
from app.engines.tyranoscript.electron import CHECKED, checks_archive
from app.engines.tyranoscript.game_files import META_FILE, is_game_folder, open_game
from app.engines.tyranoscript.layout import Box, read_box
from app.engines.tyranoscript.names import FOLDER, declarations, previous_names, project_names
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

NOTHING_TO_EXTRACT = (
    "Dump by playing and Let an agent extract are Kirikiri's; a TyranoScript game's scripts are read directly from its "
    "app.asar"
)
LEFT_OUT_SHOWN = 20  # left-out lines named in the log message; the event's data holds them all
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
            box = _read_box(archive, _read_scripts(archive, None, {})[0])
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
        """The files are written only when all of them are good, so a refused build leaves no folder."""
        if out_dir.exists():
            shutil.rmtree(out_dir)
        files = build.patch_files(workdir / "source", messages, names or {})
        if files:
            out_dir.mkdir(parents=True)
        for name, data in files.items():
            (out_dir / name).write_bytes(data)
        return [out_dir / name for name in files]

    def build_patch(self, scripts_dir: Path, out_dir: Path, workdir: Path) -> Path:
        """The patch is the exported folder, beside a copy of the import record it was built from."""
        if not scripts_dir.is_dir():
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
        return install.install(patch, Path(game_path))  # our marker says what is installed, so no record is needed

    def uninstall_patch(
        self,
        game_path: Path,
        installed_name: str | None,
        installed_sha: str | None,
        installed_dll: bool,
        installed_files: dict[str, str] | None = None,
    ) -> None:
        install.uninstall(Path(game_path), installed_sha, installed_files or {})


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
        if checks_archive(game_path):  # before anyone translates it
            raise ImportFailed("", 0, CHECKED)
        stage.mkdir(parents=True)
        previous = previous_names(workdir / "source" / META_FILE)
        scripts, unreadable = _read_scripts(archive, cancelled, previous)
        files = _script_files(scripts, log, unreadable)
        if not files:
            raise ImportFailed("", 0, "no script with any Japanese text found")
        box = _read_box(archive, scripts)
        if box is None:
            log.add("guard", _NO_BOX)
        record = _record(archive, box, scripts)
        _check_cancelled(cancelled)
        for script in scripts:  # Build writes speaker names into any of them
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


def _read_scripts(
    archive: Archive, cancelled: Callable[[], bool] | None, previous: Mapping[str, str]
) -> tuple[list[_Script], dict[str, str]]:
    """The scripts in archive-name order, and why each of the others could not be read."""
    paths = sorted(p for p in archive.entries if p.startswith(FOLDER) and p.lower().endswith(".ks"))
    scripts: list[_Script] = []
    unreadable: dict[str, str] = {}
    for path, name in project_names(paths, previous).items():
        _check_cancelled(cancelled)
        try:
            data = archive.read(path)
            scripts.append(_Script(name, path, data, read_tokens(decode(data)[0])))
        except (AsarError, ScriptError) as e:
            unreadable[name] = str(e)
    return scripts, unreadable


def _left_out(message: Message) -> bool:
    """The engine runs text that starts with `&` or `%` as code, and the shared tag code must split a message into the
    text and tags the game does: it reads a line that starts with `;` as a comment, for one. A message over several
    lines has one text piece per line, which that code reads as one."""
    if any(piece.startswith(("&", "%")) for piece in message.pieces):
        return True
    alone = len(message.pieces) == 1  # text, however it reads: a message of tags only is none
    expected: list[tuple[str, str]] = []
    for is_tag, pieces in itertools.groupby(message.pieces, key=lambda piece: not alone and piece.startswith("[")):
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
    return ExtractedMessage(ordinal, line_type, speaker, message.raw, message.source_hash, message.font_size)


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
) -> list[ExtractedFile]:
    """The files of the project, with what was not imported logged."""
    # Macros are global to the game and often stand in a file of their own.
    macros = read_macros([token for script in scripts for token in script.tokens])
    declared = {script.name: declarations(script.tokens) for script in scripts}
    shared: dict[str, str] = {}
    for _, shown in reversed(declared.values()):  # so the first script by name that declares an id wins
        shared.update(shown)
    files: list[ExtractedFile] = []
    left_out: list[str] = []
    for script in scripts:
        own = declared[script.name][1]
        file = _script_file(script, macros, {**shared, **own}, left_out)
        if file:
            files.append(file)
    _report(log, unreadable, left_out)
    _report_japanese(log, scripts, declared)
    return files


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
    names = [name for name in dict.fromkeys(used) if _JAPANESE.search(name) and name not in known]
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


def _record(archive: Archive, box: Box | None, scripts: Sequence[_Script]) -> dict:
    with archive.path.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    return {
        "size": archive.path.stat().st_size,
        "sha256": digest,
        "font_size": box.font_size if box else None,
        "scripts": {script.name: script.path for script in scripts},
    }
