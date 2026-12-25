"""The patch: each translation and each speaker's English name written back into the scripts, read back.

A save holds the number of the tag or text it stopped at, counted from the script's start. So no line is added or
removed, and a message never ends up with fewer tags and pieces of text than the Japanese one.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path

from app.engines.base import ExportMessage, StaleExport
from app.engines.kirikiri.ks_parser import ParseError, encode_utf16
from app.engines.tyranoscript import english
from app.engines.tyranoscript.game_files import META_FILE
from app.engines.tyranoscript.script import (
    _SPACE,
    Message,
    Token,
    decode,
    read_macros,
    read_messages,
    read_tokens,
    tag_attrs,
    tag_name,
)

_SIGNS = tuple(";#*@_/")  # at the start of a line each of these says what the line is, so `_` goes in front
_FILL: english.Piece = ("tag", 'eval exp="0"')  # does nothing, and holds the number of a tag or text
_UNLIKE = "\u200b"  # not seen in a name box; keeps an English name from matching another id or a name that stays

# token number -> (its new source, the (kind, value) of each token that source must read back as)
_Edits = dict[int, tuple[str, Sequence[tuple[str, str]]]]


def patch_files(
    source: Path, messages: Mapping[str, Sequence[ExportMessage]], names: Mapping[str, str]
) -> dict[str, bytes]:
    """The changed scripts by project name, or `{}` when no line changes: names alone are no patch.

    `names` is Japanese to English.
    """
    scripts = {name: decode(data) for name, data in _staged(source).items()}
    tokens = {name: read_tokens(text) for name, (text, _) in scripts.items()}
    # In the record's order, as the import read them: a macro may run into the next script.
    macros = read_macros([token for script in tokens.values() for token in script])
    written = {name: text for name, (text, _) in scripts.items()}
    for name, lines in messages.items():
        if name not in scripts:
            raise StaleExport(name)
        found = read_messages(tokens[name], macros)
        written[name] = _rewrite(written[name], _edits(name, written[name], tokens[name], found, lines), name)
    if all(written[name] == text for name, (text, _) in scripts.items()):
        return {}
    # A second pass over the text with the messages in it, so a name tag inside a message is changed where it now is.
    written = _named(written, tokens, names)
    return {
        name: encode_utf16(written[name]) if encoding == "utf-16" else written[name].encode(encoding)
        for name, (text, encoding) in scripts.items()
        if written[name] != text
    }


def _named(texts: Mapping[str, str], tokens: Mapping[str, Sequence[Token]], names: Mapping[str, str]) -> dict[str, str]:
    declared = {script: _declared(found) for script, found in tokens.items()}
    every = [pair for pairs in declared.values() for pair in pairs]
    ids = {_unspaced(one) for one, _ in every}
    kept = {_unspaced(shown) for _, shown in every if shown and not _english(shown, names)}
    # The engine keeps every shown name an id ever had, so each one that changes is turned around to its id.
    id_of = {
        script: {_unspaced(shown): _unspaced(one) for one, shown in pairs if _english(shown, names)}
        for script, pairs in declared.items()
    }
    shared: dict[str, str] = {}
    for found in reversed(list(id_of.values())):  # the first script in the record's order wins
        shared |= found
    return {
        script: _rewrite(text, _name_edits(text, ids, kept, shared | id_of[script], names), script)
        for script, text in texts.items()
    }


def _declared(tokens: Sequence[Token]) -> list[tuple[str, str]]:
    """The id and shown name (`""` without one) of every `[chara_new]`, in order."""
    found = (tag_attrs(token) for token in tokens if token.kind == "tag" and tag_name(token) == "chara_new")
    return [(a["name"].value, a["jname"].value if "jname" in a else "") for a in found if "name" in a]


def _english(shown: str, names: Mapping[str, str]) -> str:
    """`""` for a shown name that stays."""
    new = english.name(names.get(shown.strip(), ""))
    return "" if new == shown else new


def _unspaced(value: str) -> str:
    return value.replace(" ", "")  # as the engine reads a quoted value


def _name_edits(
    text: str, ids: set[str], kept: set[str], id_of: Mapping[str, str], names: Mapping[str, str]
) -> _Edits:
    """Each `[chara_new]` gets its English name. A `#` line with the old shown name gets the id, or the game would not
    find the character."""
    edits: _Edits = {}
    for number, token in enumerate(read_tokens(text)):
        if token.kind == "name" and token.value in id_of:
            one = id_of[token.value]
            at = text.index(token.value, token.start + 1)  # a face and the blanks around the name stay
            edits[number] = (text[token.start : at] + one + text[at + len(token.value) : token.end], (("name", one),))
        elif token.kind == "tag" and tag_name(token) == "chara_new":
            attrs = tag_attrs(token)
            if "name" in attrs and "jname" in attrs and (shown := _english(attrs["jname"].value, names)):
                # The engine looks a `#` line up among the shown names first, so one spelled like another id, or like
                # a name that stays, would take that one's lines.
                if shown in kept | (ids - {_unspaced(attrs["name"].value)}):
                    shown += _UNLIKE
                edits[number] = _value_edit(text, token, "jname", shown)
    return edits


def _staged(source: Path) -> dict[str, bytes]:
    try:
        names = json.loads((source / META_FILE).read_bytes())["scripts"]
        return {name: (source / name).read_bytes() for name in names}
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise RuntimeError("the import record is missing; import the game again") from error


def _edits(
    script: str, text: str, tokens: Sequence[Token], found: Sequence[Message], lines: Sequence[ExportMessage]
) -> _Edits:
    edits: _Edits = {}
    for line in lines:
        if not 0 <= line.ordinal < len(found) or found[line.ordinal].source_hash != line.source_hash:
            raise StaleExport(script)
        message = found[line.ordinal]
        first = tokens[message.first]
        if first.kind == "tag" and tag_name(first) == "glink":
            if value := english.choice(line.body):
                edits[message.first] = _value_edit(text, first, "text", value)
        elif pieces := _pieces(script, message, line.body):
            edits |= _message_edit(text, tokens, message, pieces)
    return edits


def _pieces(script: str, message: Message, stored: str) -> tuple[english.Piece, ...]:
    try:
        return english.message(stored)
    except ParseError as error:
        raise ValueError(f"{script} line {message.line + 1}: the translation has a broken tag") from error


def _message_edit(text: str, tokens: Sequence[Token], message: Message, pieces: Sequence[english.Piece]) -> _Edits:
    """All of the new text stands where the message starts, so line breaks, comments and the tags after it stay.

    A text beside the message on its line is a blank. New text would join it, and at a line's start it is trimmed away,
    so there a fill tag keeps it apart.
    """
    first, last = tokens[message.first], tokens[message.last]
    if message.first and pieces[0][0] == "text" and _is_text_on(tokens[message.first - 1], first.line):
        pieces = [_FILL, *pieces]
    row = text.rfind("\n", 0, first.start) + 1
    guarded = (
        pieces[0][0] == "text"
        and pieces[0][1].startswith(_SIGNS)
        and not text[row : first.start].strip(_SPACE)  # a `_` already there counts as something
    )
    filled = [*pieces, *[_FILL] * (message.last - message.first + 1 - len(pieces))]
    emptied: _Edits = {number: ("", ()) for number in range(message.first + 1, message.last + 1)}
    if message.last + 1 < len(tokens) and _is_text_on(tokens[message.last + 1], last.line):
        if first.line != last.line:  # the blank would be left first on the last line
            if len(filled) > len(pieces):
                filled.pop()
            emptied[message.last] = (_source(_FILL), (_FILL,))
        elif filled[-1][0] == "text":
            filled.append(_FILL)
    new = "".join(map(_source, filled))
    return {message.first: (("_" if guarded else "") + new, filled), **emptied}


def _is_text_on(token: Token, line: int) -> bool:
    return token.kind == "text" and token.line == line


def _source(piece: english.Piece) -> str:
    kind, value = piece
    return value if kind == "text" else f"[{value}]"


def _value_edit(text: str, token: Token, key: str, value: str) -> tuple[str, Sequence[tuple[str, str]]]:
    """The tag with `key` set to `value`, in double quotes whatever it had."""
    attr = tag_attrs(token)[key]
    start, end = attr.start, attr.end
    if text[start - 1] in "\"'" and text[end : end + 1] == text[start - 1]:
        start, end = start - 1, end + 1
    source = f'{text[token.start:start]}"{value}"{text[end:token.end]}'
    return source, (("tag", source[1:] if source.startswith("@") else source[1:-1]),)


def _rewrite(text: str, edits: _Edits, script: str) -> str:
    """`text` with each edited token replaced, read again: every token must be the one meant, on the line it was on."""
    parts: list[str] = []
    meant: list[tuple[str, str, int]] = []
    at = 0
    for number, token in enumerate(read_tokens(text)):
        source, reads = edits.get(number, (text[token.start : token.end], ((token.kind, token.value),)))
        parts += (text[at : token.start], source)
        at = token.end
        meant.extend((kind, value, token.line) for kind, value in reads)
    new = "".join(parts) + text[at:]
    if [(token.kind, token.value, token.line) for token in read_tokens(new)] != meant:
        raise RuntimeError(f"{script}: the written script does not read back")
    return new
