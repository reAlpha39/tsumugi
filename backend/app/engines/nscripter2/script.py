"""One `NN.txt` script: its scenes, and the messages and choices in them.

One physical line is one message or one command, and `@name` starts a scene. A save stores its place in a script as
numbers, so a text is known by its physical line, which Part 2 writes it back to.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

_LABEL = re.compile(r"@(\w+)")
_SPEECH = re.compile(r"\[([^\[\]]*)\](.*)")
_SELECT = re.compile(r"select ", re.IGNORECASE)
_ANSWER = re.compile(r'"([^"]*)"\s*,\s*@\w+')
# The options of the text window's `spputtext`. A commented-out command does not start its line.
_WINDOW = re.compile(r'^[ \t]*spputtext[ \t]+"window:text"[^{\n]*\{([^{}\n]*)\}', re.IGNORECASE | re.MULTILINE)
_SIDE = r"(?:^|,)\s*{}\s*=([^,]*)"


class ScriptError(ValueError):
    pass


@dataclass(frozen=True)
class Text:
    line: int  # physical line, from 0
    kind: str  # "message" or "choice"
    tag: str | None  # what stands between the brackets
    raw: str
    answer: int = 0  # its place in the `select`

    @property
    def speaker(self) -> str | None:
        return (self.tag or "").partition("/")[0] or None


@dataclass(frozen=True)
class Scene:
    name: str
    texts: tuple[Text, ...]


def read_scenes(stem: str, data: bytes) -> list[Scene]:
    """The scenes that hold text, in script order. Names that differ only in case get a number."""
    stretches: list[tuple[str, list[Text]]] = [("top", [])]
    # 0x0A is never the second byte of a cp932 character, so the bytes can be split before they are decoded.
    for number, row in enumerate(data.split(b"\n")):
        try:
            line = row.decode("cp932").removesuffix("\r")
        except UnicodeDecodeError as error:
            raise ScriptError(f"line {number + 1} is not valid Shift-JIS") from error
        if label := _LABEL.match(line):
            stretches.append((label[1], []))
        else:
            stretches[-1][1].extend(_texts(number, line))
    scenes: list[Scene] = []
    used: set[str] = set()
    for label, texts in stretches:
        if texts:
            name = _unused(f"{stem}_{label}", used)
            used.add(name.lower())
            scenes.append(Scene(name, tuple(texts)))
    return scenes


def read_box(ui: str) -> tuple[int, int] | None:
    """`w` and `h` of the text window, or None when `00.txt` does not say them as one pair of plain numbers."""
    boxes = {(_side(options, "w"), _side(options, "h")) for options in _WINDOW.findall(ui)}
    if len(boxes) != 1:
        return None
    width, height = boxes.pop()
    return (width, height) if width and height else None


def _side(options: str, name: str) -> int | None:
    found = re.search(_SIDE.format(name), options)
    value = found[1].strip() if found else ""
    # A longer number is no box, and a huge one overflows the project's row.
    return int(value) if len(value) <= 3 and value.isascii() and value.isdigit() else None


def _texts(number: int, line: str) -> Iterator[Text]:
    if speech := _SPEECH.fullmatch(line):
        yield Text(number, "message", speech[1], speech[2])
    elif line and line[0] > "\x7f":
        yield Text(number, "message", None, line)
    elif _SELECT.match(line):
        for answer, found in enumerate(_ANSWER.finditer(line)):
            yield Text(number, "choice", None, found[1], answer)


def _unused(name: str, used: set[str]) -> str:
    candidate, count = name, 1
    while candidate.lower() in used:
        count += 1
        candidate = f"{name}_{count}"
    return candidate
