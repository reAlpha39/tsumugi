"""One `NN.txt` script: its scenes, and the messages and choices in them.

One physical line is one message or one command, and `@name` starts a scene. A save stores its place in a script as
numbers, so a text is known by its physical line, which `write_texts` writes it back to.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

_LABEL = re.compile(r"@(\w+)")
_SPEECH = re.compile(r"\[([^\[\]]*)\](.*)")
_SELECT = re.compile(r"select ", re.IGNORECASE)
_ANSWER = re.compile(r'"([^"]*)"\s*,\s*@(\w+)')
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
    label: str | None = None  # where an answer jumps to, without `@`

    @property
    def speaker(self) -> str | None:
        return (self.tag or "").partition("/")[0] or None

    @property
    def source_hash(self) -> str:
        return hashlib.sha256(f"{self.tag or ''}\0{self.raw}".encode()).hexdigest()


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


def write_texts(data: bytes, texts: Iterable[Text]) -> bytes:
    """The script with each text put on its own line; a line that says the same keeps its bytes."""
    changes: dict[int, list[Text]] = {}
    for text in texts:
        changes.setdefault(text.line, []).append(text)
    rows = data.split(b"\n")
    for number, named in changes.items():
        end = b"\r" if rows[number].endswith(b"\r") else b""
        line = rows[number].decode("cp932").removesuffix("\r")
        # cp932 has two codes for some characters, so only a changed line is encoded again.
        if (new := _rewrite(line, named)) != line:
            rows[number] = new.encode("cp932") + end
    return b"\n".join(rows)


def _rewrite(line: str, texts: list[Text]) -> str:
    """A message is its whole line. An answer is replaced between its own quotes, so the rest of a `select` stays."""
    if texts[0].kind == "message":
        tag = texts[0].tag
        return texts[0].raw if tag is None else f"[{tag}]{texts[0].raw}"
    answers = {text.answer: text.raw for text in texts}
    # Right to left, so the spans found in the untouched line stay true.
    for answer, found in reversed(list(enumerate(_ANSWER.finditer(line)))):
        if answer in answers:
            line = line[: found.start(1)] + answers[answer] + line[found.end(1) :]
    return line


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
            yield Text(number, "choice", None, found[1], answer, found[2])


def _unused(name: str, used: set[str]) -> str:
    candidate, count = name, 1
    while candidate.lower() in used:
        count += 1
        candidate = f"{name}_{count}"
    return candidate
