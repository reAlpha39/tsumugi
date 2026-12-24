"""The patch: each translation written back into its own script, read back, beside the edited `system.lua`.

The game stops on text that does not fit its box, and the box QC measured is a project setting that can be wrong, so
every line is measured again here, against the game's own box from the import record.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

from app.engines.base import ExportMessage, StaleExport
from app.engines.nscripter2 import english, system_lua
from app.engines.nscripter2.game_files import META_FILE
from app.engines.nscripter2.script import Scene, ScriptError, Text, read_scenes, write_texts

NAMED = 20  # lines named in a refusal
# Keeps English narration from being read as a command; the edited `system.lua` drops it before drawing, so it is not
# part of the line's size.
_SPACE = "\u3000"

_Changes = dict[str, dict[tuple[int, int], Text]]  # script file name -> (physical line, answer) -> the new text


def patch_files(source: Path, messages: Mapping[str, list[ExportMessage]]) -> dict[str, bytes]:
    """Every changed `NN.txt` and `system.lua` by file name, or `{}` when no line changes."""
    scripts = {path.name: path.read_bytes() for path in sorted(source.glob("[0-9][0-9].txt"))}
    found = [item for item in _find(scripts, messages) if item[3].body]  # an empty body keeps the Japanese line
    if not found:
        return {}
    changes = _changes(found, _box(source))
    out = {}
    for script, texts in changes.items():
        written = write_texts(scripts[script], texts.values())
        _read_back(script, scripts[script], written, texts)
        if written != scripts[script]:
            out[script] = written
    if out:
        out["system.lua"] = system_lua.patch((source / "system.lua").read_bytes())
    return out


def _scenes(script: str, data: bytes) -> list[Scene]:
    return read_scenes(script.removesuffix(".txt"), data)


def _find(
    scripts: Mapping[str, bytes], messages: Mapping[str, list[ExportMessage]]
) -> list[tuple[str, str, Text, ExportMessage]]:
    """Each message with its script, its scene's name and the text it was imported from."""
    scenes = {scene.name: (script, scene) for script, data in scripts.items() for scene in _scenes(script, data)}
    found = []
    for name, lines in messages.items():
        for message in lines:
            script, scene = scenes.get(name, ("", None))
            if scene is None or not 0 <= message.ordinal < len(scene.texts):
                raise StaleExport(name)
            text = scene.texts[message.ordinal]
            if text.source_hash != message.source_hash:
                raise StaleExport(name)
            found.append((script, name, text, message))
    return found


def _box(source: Path) -> tuple[int, int]:
    """The cells a row holds and the rows of the game's own box."""
    try:
        box = json.loads((source / META_FILE).read_text(encoding="utf-8"))["box"]
        if box is not None:
            width, height = box
            return width * 2 - 1, height
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise RuntimeError("the import record is missing; import the game again") from error
    raise ValueError("the game's 00.txt does not say how big its text box is, so Build cannot tell whether a line "
                     "is safe")


def _changes(found: list[tuple[str, str, Text, ExportMessage]], box: tuple[int, int]) -> _Changes:
    width, height = box
    name_width = width - 4  # `w * 2 - 5` of the game's box, what the backlog holds
    changes: _Changes = {}
    too_big, long_names = [], []
    for script, scene, text, message in found:
        raw, tag = message.body, text.tag
        if text.kind == "message":
            rows = raw.split("\\n")
            if len(rows) > height or any(english.cells(row) > width for row in rows):
                too_big.append(f"{scene}:{message.ordinal}")
            if tag is None and raw[0].isascii():
                raw = _SPACE + raw
            if text.speaker and message.speaker is not None:
                name = english.name(message.speaker)
                if english.cells(name) > name_width:
                    long_names.append(f"{scene}:{message.ordinal}")
                _, slash, voice = tag.partition("/")
                tag = name + slash + voice
        changes.setdefault(script, {})[text.line, text.answer] = replace(text, raw=raw, tag=tag)
    if too_big:
        does, them = ("line does", "line") if len(too_big) == 1 else ("lines do", "lines")
        _refuse(f"{len(too_big)} {does} not fit the game's text box of {width} characters by {height} rows. "
                f"Set that size in Settings > Text box, or shorten the {them}.", too_big)
    if long_names:
        has = "line has" if len(long_names) == 1 else "lines have"
        _refuse(f"{len(long_names)} {has} a speaker name wider than the {name_width} characters the game's backlog "
                "holds. Shorten the name on Reference > Characters.", long_names)
    return changes


def _refuse(title: str, lines: list[str]) -> None:
    """The Patch page shows the first line as the title and folds the rest."""
    more = [f"and {len(lines) - NAMED} more"] if len(lines) > NAMED else []
    raise ValueError("\n".join([title, *lines[:NAMED], *more]))


def _read_back(script: str, old: bytes, new: bytes, texts: dict[tuple[int, int], Text]) -> None:
    """`write_texts` trusts its caller, so the script is read again: the same rows, every line without a translation
    byte for byte, and the texts read back as the ones meant."""
    refusal = f"{script}: the written script does not read back"
    before, after = old.split(b"\n"), new.split(b"\n")
    edited = {line for line, _ in texts}
    if len(before) != len(after) or any(a != b for i, (a, b) in enumerate(zip(before, after)) if i not in edited):
        raise RuntimeError(refusal)
    meant = [replace(scene, texts=tuple(texts.get((t.line, t.answer), t) for t in scene.texts))
             for scene in _scenes(script, old)]
    try:
        read = _scenes(script, new)
    except ScriptError as error:
        raise RuntimeError(refusal) from error
    if read != meant:
        raise RuntimeError(refusal)
