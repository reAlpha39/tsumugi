"""A translation as the strings and commands an `.ast` holds. The writer and the check both use this result."""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

_READING = re.compile(r"《[^》]*》")  # the pattern `markup.from_plain` drops
_LINE_BREAK = re.compile(r"\r\n|\r|\n")  # not `splitlines`: it also splits at control characters
_PLACEHOLDER = re.compile(r"\[T(\d+)\]", re.ASCII)
_VARIATION = re.compile("[\ufe00-\ufe0f]")  # models put U+FE0F after a heart; other marks, as accents, stay
_AS_SPACE = str.maketrans("\t\u2028\u2029", "   ")


class TextError(ValueError):
    """A character the game cannot show."""


@dataclass(frozen=True)
class Tag:
    source: str  # a command copied from the source, e.g. '{"exfont",size="f4"}'


Row = tuple[str | Tag, ...]


@dataclass(frozen=True)
class Wanted:
    rows: tuple[Row, ...]
    second_name: str | None = None  # already through `final`; None leaves the name table alone


def final(text: str) -> str:
    """Invisible characters and tabs show as a box, and the engine calculates a string that starts with `$`."""
    kept = "".join(c for c in _VARIATION.sub("", text) if unicodedata.category(c) != "Cf").translate(_AS_SPACE)
    for char in kept:
        if unicodedata.category(char) == "Cc":
            raise TextError(f"a control character the game cannot show: U+{ord(char):04X}")
    return " " + kept if kept.startswith("$") else kept


def message_rows(body: str, tags: Sequence[str]) -> tuple[Row, ...]:
    """The rows of a translated message; `[Tn]` becomes `tags[n]`. () when no text is left."""
    lines = _LINE_BREAK.split(_READING.sub("", body))
    rows = tuple(row for row in (_row(line, tags) for line in lines) if any(map(_shows, row)))
    has_text = any(isinstance(part, str) and part.strip() for row in rows for part in row)
    return rows if has_text else ()


def choice_row(body: str) -> tuple[Row, ...]:
    """A choice is one string: its rows joined. () when no text is left."""
    rows = (row for row in _LINE_BREAK.split(_READING.sub("", body)) if final(row).strip())
    text = final(" ".join(rows))
    return ((text,),) if text else ()


def _row(line: str, tags: Sequence[str]) -> Row:
    parts: list[str | Tag] = []
    at = 0
    for found in _PLACEHOLDER.finditer(line):
        number = int(found[1])
        if number < len(tags):
            parts += [final(line[at : found.start()]), Tag(tags[number])]
            at = found.end()
    parts.append(final(line[at:]))
    return tuple(part for part in parts if part != "")


def _shows(part: str | Tag) -> bool:
    return isinstance(part, Tag) or bool(part.strip())
