"""An English translation as CatSystem2's own message text, and the strings of a script that change for it.

The rules were checked in the running games. In a message each word is a `[word]` group, so a row never breaks inside
one. A choice has no groups or number codes, and takes the full-width form of what the game would read as a code.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from app.engines.base import ExportMessage, StaleExport
from app.engines.bgi.encoding import UnencodableText, exportable, unstorable
from app.engines.catsystem2.cst import Message, read_messages, read_strings, shown_name
from app.engines.catsystem2.markup import to_plain

_TOKEN = re.compile(r"(\[T[0-9]+\])")
_RUBY_READING = re.compile(r"《[^《》]*》")
# Some games read two `'` in a message as a pair of quotes and draw each one twice, so `'` is escaped. Not `"`: those
# games pair it too, but draw it right, and an escaped one gets an extra `"` at the end of the line.
_ESCAPED = str.maketrans({c: f"\\${ord(c)};" for c in "/[]\\$"} | {"'": "\\'"})
# A newline would cut the choice's `number target text` string, so it counts as a space.
_FULL_WIDTH = str.maketrans(" \n[]$\\", "　　［］＄＼")
_PLAYER_VARIABLE = "$str"
_CLICK = "\\@"


def to_script(text: str, tokens: tuple[str, ...], *, small: bool = False) -> str:
    """A message's translation as script text: word groups, with the codes back in place of their tokens."""
    words = " ".join(_word(word, tokens) for word in _RUBY_READING.sub("", text).split())
    return "\\fs" + words if small and not sets_size(tokens) else words


def to_choice(text: str, tokens: tuple[str, ...]) -> str:
    """A choice's translation as script text."""
    parts = _parts(_RUBY_READING.sub("", text), tokens)
    return "".join(part if is_code else part.translate(_FULL_WIDTH) for part, is_code in parts)


def sets_size(tokens: tuple[str, ...]) -> bool:
    return any(token.startswith("\\f") for token in tokens)


def changes_for(
    rel: str, data: bytes, exports: Sequence[ExportMessage], names: Mapping[str, str]
) -> dict[int, str]:
    """The new text of each string that the exports change. `names` maps a Japanese shown name to its English."""
    messages = read_messages(data)
    strings = [string.text for string in read_strings(data)]
    changes: dict[int, str] = {}
    for export in exports:
        if not 0 <= export.ordinal < len(messages) or messages[export.ordinal].source_hash != export.source_hash:
            raise StaleExport(rel)
        message = messages[export.ordinal]
        changes |= _text_changes(message, strings, export)
        if message.speaker_index is not None:
            name = _name(message.speaker, export.speaker, names, (rel, export.ordinal))
            if name is not None:
                changes[message.speaker_index] = name
    return {index: text for index, text in changes.items() if text != strings[index]}


def _parts(text: str, tokens: tuple[str, ...]) -> list[tuple[str, bool]]:
    """The text cut at its `[Tn]` tokens, each part with whether it is a code. A token with no code is text."""
    parts = []
    for index, part in enumerate(_TOKEN.split(text)):
        number = int(part[2:-1]) if index % 2 else len(tokens)
        if number < len(tokens):
            parts.append((tokens[number], True))
        elif part:
            parts.append((part, False))
    return parts


def _word(word: str, tokens: tuple[str, ...]) -> str:
    """One word in its group. A player's name stays inside it; any other code closes the group around it."""
    out, group, after_name = "", "", False
    for part, is_code in _parts(word, tokens):
        if is_code and not part.startswith(_PLAYER_VARIABLE):
            out += (f"[{group}]" if group else "") + part
            group, after_name = "", False
            continue
        if not is_code:
            escaped = part.translate(_ESCAPED)
            if after_name and part[0] in "0123456789":  # else it reads as part of the variable's number
                escaped = f"\\${ord(part[0])};{escaped[1:]}"
            elif after_name and part[0] == ".":  # `$str20.` in one group shows as those letters, not as the name
                out, group = f"{out}[{group}]", ""
            part = escaped
        group, after_name = group + part, is_code
    return out + (f"[{group}]" if group else "")


def _text_changes(message: Message, strings: list[str], export: ExportMessage) -> dict[int, str]:
    """The English in the first piece with text and the later pieces emptied, each keeping its click."""
    if not _RUBY_READING.sub("", export.body).strip():
        return {}
    tokens = to_plain(message.raw)[1]
    if message.kind == "choice":
        index, piece = message.pieces[0]
        return {index: strings[index].removesuffix(piece) + to_choice(export.body, tokens)}
    # A message of only an ideographic space has no piece with text: the words go in its first.
    first = next((i for i, (_, piece) in enumerate(message.pieces)
                  if piece.replace(_CLICK, "").replace("\\n", "").strip()), 0)
    english = to_script(export.body, tokens, small=export.small)
    return {
        index: (english if i == 0 else "") + (_CLICK if piece.endswith(_CLICK) else "")
        for i, (index, piece) in enumerate(message.pieces[first:])
    }


def _name(raw: str, speaker: str | None, names: Mapping[str, str], line: tuple[str, int]) -> str | None:
    """The speaker string in English, or None to leave it. In `identity＠shown` only the shown name changes."""
    if _PLAYER_VARIABLE in raw:
        return None
    identity, separator, _ = raw.partition("＠")
    if not separator:
        return speaker
    english = names.get(shown_name(raw))
    if english is None:
        return None
    if unstorable(english):
        raise UnencodableText([line])
    return f"{identity}{separator}{exportable(english)}"
