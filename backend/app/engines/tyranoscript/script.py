"""One TyranoScript `.ks` script: its tokens, its macros, and the messages and choices in it.

The rules are the engine's own (`kag.parser.js`), not Kirikiri's: a line is trimmed first, its first sign says what it
is, and only `[` and `]` count when a tag is looked for. Tokens say where they stand in the decoded text, so that a
translation can be written back at those places.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from app.engines.kirikiri.ks_parser import NotText, decode_script

# What the engine's trim takes off: JavaScript's `\s`, which `str.strip` does not match exactly.
_SPACE = (
    "\t\n\v\f\r \xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff"
)
# The engine splits at ASCII spaces only, so an unquoted value may hold a full-width one.
# A name has a limit, or a long run of junk in one tag would be tried again from every place in it.
_ATTR = re.compile(r"""([^\s=]{1,64})\s*=\s*(?:"([^"]*)"|'([^']*)'|((?:[^ ]*\S)?))""")
_ENDERS = frozenset(
    ("l", "p", "cm", "er", "ct", "s", "jump", "call", "return", "glink", "link", "endlink", "button")
)
# A size the browser can read and the database can hold.
_SIZE = re.compile(r"[0-9]{1,4}")
_CLEARS = frozenset(("cm", "er", "ct", "resetfont"))
# Tags whose content is no message, with the tag that closes each.
_SKIPPED = {"iscript": "endscript", "html": "endhtml", "macro": "endmacro"}


class ScriptError(ValueError):
    pass


@dataclass(frozen=True)
class Token:
    kind: Literal["text", "tag", "name", "label", "code"]
    value: str
    start: int
    end: int  # brackets, `#`, `*` or `@` are inside `start:end`
    line: int  # physical line, from 0


@dataclass(frozen=True)
class Attr:
    value: str
    start: int
    end: int


@dataclass(frozen=True)
class Message:
    kind: Literal["message", "choice"]
    name: str  # as on the `#` line
    raw: str
    pieces: tuple[str, ...]
    font_size: int | None
    line: int
    first: int  # token numbers
    last: int

    @property
    def source_hash(self) -> str:
        """What a stored line is matched on: the speaker and the Japanese."""
        return hashlib.sha256(f"{self.name}\0{self.raw}".encode()).hexdigest()


def decode(data: bytes) -> tuple[str, str]:
    """The text without its byte order mark, and the encoding to write it back in."""
    refused = "the script is neither UTF-8 nor UTF-16 with a byte order mark"
    try:
        text, encoding = decode_script(data)
    except NotText as error:
        raise ScriptError(refused) from error
    if encoding == "cp932":
        raise ScriptError(refused)
    return text, encoding


def read_tokens(text: str) -> list[Token]:
    tokens: list[Token] = []
    in_script = in_comment = False
    offset = 0
    for number, row in enumerate(text.split("\n")):
        line = row.strip(_SPACE)
        start = offset + len(row) - len(row.lstrip(_SPACE))
        offset += len(row) + 1
        if "endscript" in line:
            in_script = False
        if in_comment:
            in_comment = line != "*/"
        elif line == "/*":
            in_comment = True
        elif line and not line.startswith(";"):
            for token in _line_tokens(line, start, number, in_script):
                in_script = _in_script(token, in_script)
                tokens.append(token)
    return tokens


def _in_script(token: Token, before: bool) -> bool:
    name = tag_name(token) if token.kind == "tag" else ""
    return name == "iscript" or (before and name != "endscript")


def _line_tokens(line: str, start: int, number: int, in_script: bool) -> Iterator[Token]:
    end = start + len(line)
    if line.startswith("#"):
        yield Token("name", line[1:].strip(_SPACE).split(":")[0], start, end, number)
    elif line.startswith("*"):
        yield Token("label", line[1:].split("|")[0].strip(_SPACE), start, end, number)
    elif line.startswith("@"):
        yield Token("tag", line[1:], start, end, number)
    elif line.startswith("_"):
        yield from _inline(line[1:], start + 1, number, in_script)
    else:
        yield from _inline(line, start, number, in_script)


def _inline(line: str, start: int, number: int, in_script: bool) -> Iterator[Token]:
    """Text and `[tag]`s. Inside `[iscript]` brackets are plain code; a tag that is never closed is dropped."""
    begin = depth = 0
    for at, char in enumerate(line):
        if in_script:
            continue
        if char == "[":
            if not depth and at > begin:
                yield Token("text", line[begin:at], start + begin, start + at, number)
            if not depth:
                begin = at
            depth += 1
        elif char == "]" and depth:
            depth -= 1
            if not depth:
                token = Token("tag", line[begin + 1 : at], start + begin, start + at + 1, number)
                in_script = _in_script(token, in_script)
                yield token
                begin = at + 1
    if not depth and begin < len(line):
        kind = "code" if in_script else "text"
        yield Token(kind, line[begin:], start + begin, start + len(line), number)


def tag_name(token: Token) -> str:
    return next(iter(token.value.split()), "")


def tag_attrs(token: Token) -> dict[str, Attr]:
    """The attributes with a value, as written: the engine also drops the spaces inside quotes."""
    inside = token.start + 1  # past the `[` or the `@`
    return {
        match[1]: Attr(match[match.lastindex], inside + match.start(match.lastindex), inside + match.end(match.lastindex))
        for match in _ATTR.finditer(token.value)
    }


def read_macros(tokens: Iterable[Token]) -> dict[str, frozenset[str]]:
    """Each macro's name to the names of the tags in it, those of the macros it uses included."""
    direct: dict[str, set[str]] = {}
    inside: set[str] | None = None
    for token in tokens:
        if token.kind != "tag":
            continue
        name = tag_name(token)
        if name == "macro":
            attr = tag_attrs(token).get("name")
            inside = direct.setdefault(attr.value, set()) if attr else None
        elif name == "endmacro":
            inside = None
        elif inside is not None:
            inside.add(name)
    return {macro: _expanded(names, direct) for macro, names in direct.items()}


def _expanded(names: set[str], direct: Mapping[str, set[str]]) -> frozenset[str]:
    seen: set[str] = set()
    waiting = list(names)
    while waiting:
        name = waiting.pop()
        if name not in seen:
            seen.add(name)
            waiting.extend(direct.get(name, ()))
    return frozenset(seen)


def read_messages(tokens: Sequence[Token], macros: Mapping[str, frozenset[str]]) -> list[Message]:
    return _Reader(tokens, macros).read()


class _Reader:
    def __init__(self, tokens: Sequence[Token], macros: Mapping[str, frozenset[str]]) -> None:
        self.tokens = tokens
        self.macros = macros
        self.messages: list[Message] = []
        self.run: list[tuple[int, int | None]] = []  # token number, font size in force there
        self.kind: Literal["message", "choice"] = "message"
        self.name = ""
        self.size: int | None = None
        self.skip_until: str | None = None

    def read(self) -> list[Message]:
        for number, token in enumerate(self.tokens):
            if self.skip_until:
                if token.kind == "tag" and tag_name(token) == self.skip_until:
                    self.skip_until = None
            elif token.kind == "tag":
                self._tag(number, token)
            elif token.kind == "text":
                self.run.append((number, self.size))
            elif token.kind in ("name", "label"):
                self._close()
                self.name = token.value if token.kind == "name" else self.name
        self._close()
        return self.messages

    def _tag(self, number: int, token: Token) -> None:
        tag = tag_name(token)
        names = self._names(tag)
        if names & _ENDERS or tag in _SKIPPED:
            self._close()
        if names & _CLEARS:
            self.size = None
        if tag in _SKIPPED:
            self.skip_until = _SKIPPED[tag]
        elif tag == "link":
            self.kind = "choice"
        elif tag == "glink":
            self._button(number, token)
        else:
            if tag == "font":
                size = tag_attrs(token).get("size")
                self.size = int(size.value) if size and _SIZE.fullmatch(size.value) else self.size
            self.run.append((number, self.size))

    def _names(self, tag: str) -> frozenset[str]:
        """The tag's name, and those of the tags in it when it is a macro."""
        return frozenset((tag,)) | self.macros.get(tag, frozenset())

    def _draws(self, number: int) -> Literal["text", "value", ""]:
        """A blank piece is drawn, but it is neither a message's first text nor its last. An `[emb]` draws a value, such
        as the player's name, so it can be either."""
        token = self.tokens[number]
        if token.kind == "text":
            return "text" if token.value.strip(_SPACE) else ""
        names = self._names(tag_name(token))
        return "value" if "emb" in names and not names & _ENDERS else ""

    def _button(self, number: int, token: Token) -> None:
        text = tag_attrs(token).get("text")
        if text and text.value.strip():
            self.messages.append(Message("choice", "", text.value, (text.value,), None, token.line, number, number))

    def _close(self) -> None:
        draws = [self._draws(number) for number, _ in self.run]
        if "text" in draws:  # a value alone is nothing to translate
            edges = [at for at, what in enumerate(draws) if what]
            first, last = edges[0], edges[-1]
            size = self.run[first][1]
            # Ruby belongs to the character after it, so it is part of the message that starts there.
            if first and tag_name(self.tokens[self.run[first - 1][0]]) == "ruby":
                first -= 1
            self._add([number for number, _ in self.run[first : last + 1]], size)
        self.run = []
        self.kind = "message"

    def _add(self, numbers: list[int], size: int | None) -> None:
        kept = [self.tokens[number] for number in numbers]
        pieces = tuple(token.value if token.kind == "text" else f"[{token.value}]" for token in kept)
        name = self.name if self.kind == "message" else ""
        self.messages.append(
            Message(self.kind, name, "".join(pieces), pieces, size, kept[0].line, numbers[0], numbers[-1])
        )
