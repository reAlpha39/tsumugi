"""A stored translation as TyranoScript text: what the game or its browser would read as code is made plain."""

import html
import re
from typing import Literal

from app.engines.kirikiri.ks_parser import ParserConfig, tokenize
from app.engines.tyranoscript.script import _SPACE

Piece = tuple[Literal["text", "tag"], str]  # a tag's value is without its brackets

_BREAKS = re.compile(r"[\r\n\t]+")
_ESCAPES = str.maketrans("[]\\<", "［］＼＜")
_QUOTED = str.maketrans('"#', "”＃")  # in a quoted value or a name box
_REFERENCE = re.compile(r"&[^&]{0,40}")  # bounded: `html.unescape` raises on a huge number


def message(stored: str) -> tuple[Piece, ...]:
    """The message as text and tags in order, empty when there is no text to write."""
    line = _one_line(stored)
    pieces: list[Piece] = [
        ("text", _plain(token.value)) if token.kind == "text" else ("tag", line[token.start + 1:token.end - 1])
        # Not at a line start, or `*thud*` would be read as a label.
        for token in tokenize(line, ParserConfig(), at_line_start=False)
    ]
    return tuple(pieces) if any(kind == "text" and value.strip(_SPACE) for kind, value in pieces) else ()


def choice(stored: str) -> str:
    """A `[glink]` value. The game splits a tag at spaces, so they are written as `&Tab;`."""
    text = _plain(_one_line(stored).replace("[[", "["))
    return text.translate(_QUOTED).replace(" ", "&Tab;")


def name(english: str) -> str:
    """A `jname` value. It is plain text, so `[[` stays two brackets."""
    return _plain(_one_line(english)).translate(_QUOTED).replace(" ", "\u00a0")


def _one_line(text: str) -> str:
    return _BREAKS.sub(" ", text).strip(_SPACE)


def _plain(text: str) -> str:
    """`text` with no tag, escape, HTML or entity left in it."""
    text = _REFERENCE.sub(lambda m: m[0] if html.unescape(m[0]) == m[0] else "＆" + m[0][1:], text)
    text = text.translate(_ESCAPES)
    if text.startswith(("&", "%")):  # the game reads such a start as a variable or a macro's value
        text = {"&": "＆", "%": "％"}[text[0]] + text[1:]
    return text
