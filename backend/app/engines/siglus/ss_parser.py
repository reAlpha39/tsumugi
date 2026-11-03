"""Siglus `.ss` SceneScript: which lines are messages, who speaks them and what the player reads.

A `.ss` file is a text scene script in cp932. Two statement shapes carry a line of dialogue: a project macro,
`@T("...")` or `@T_GF("...", ...)`, whose first argument is the text; and a bare string statement, which Siglus's
compiler accepts only for two-byte characters. The optional `KOE(digits,digits)` before either is the voice cue.

The parser is narrow on purpose. A bare statement counts as text only when every character of it is non-ASCII, so a
code, label or comment line can never be mistaken for dialogue; anything else is skipped, and a later stage reports
what it could not claim. A macro call that does not fit the shapes the measured games write is an error rather than a
skip, because a silently dropped `@T` would lose a line of the game.

Comments are read the way the compiler reads them: `//` and `;` run to the end of the line (the `;>>` style is a
comment too, and one can trail a statement), and `/* ... */` spans lines, holding real-looking `@T` calls that are not
messages.

`text_raw` keeps the `NLI` line-break token because the text maps in the game's `.dat` files quote lines that way;
`text` is the form the player reads. A macro body's leading `#Z` is a marker, not text: the CSV row never holds it.
"""

import re
from dataclasses import dataclass
from typing import Literal


class SsParseError(ValueError):
    def __init__(self, line_no: int, reason: str):
        super().__init__(f"line {line_no}: {reason}")
        self.line_no = line_no
        self.reason = reason


# The voice cue in front of a message: `KOE(000100020,001)`.
_KOE = re.compile(r"^KOE\(\d+,\d+\)")
# The speaker box, which may not itself hold a bracket.
_SPEAKER = re.compile(r"^【([^【】]+)】")
# An inline tag: `@大声`, `@声リセット`, `@nyef_dispchat(1)`. The name stops at whitespace, `@`, a bracket or a quote
# character, because those are text, not part of the tag.
_TAG = re.compile(r"@[^\s@()（）「」『』]+(?:\([^()]*\))?")
# The arguments after a `@T_GF` literal: `,"CG_SN01_GF",1699,413,0` before the closing `)`, or nothing.
_T_GF_TAIL = re.compile(r"(?:,.*)?\)R")
# A `@T`/`@T_GF` call the macro branch could not read. `@T` must end its name there, so `@TIME_FADE(` and `@TRIAL(`
# (123 lines, neither a text call) are not mistaken for one.
_MACRO_ATTEMPT = re.compile(r"@T(?:_GF[A-Za-z0-9_]*)?\s*\(")
# `NLI` is a line break unless ASCII letters sit on both sides of it, so `ONLINE` is a word but `NLINLI` is two breaks.
_NLI = re.compile(r"(?<![A-Za-z])NLI|NLI(?![A-Za-z])")
_MACRO_PREFIXES = ("@T(", "@T_GF(")
_ESCAPES = {"\\": "\\", '"': '"', "n": "\n"}
_STRIP = " \t\u3000"


def decode_ss(data: bytes) -> str:
    return data.decode("cp932")


def nli_to_newline(s: str) -> str:
    return _NLI.sub("\n", s)


@dataclass(frozen=True)
class SsMessage:
    ordinal: int
    shape: Literal["macro", "native"]
    speaker: str | None
    text: str
    text_raw: str


def _strip_comment(line: str) -> str:
    """The line up to its first `//` or `;` outside a string literal."""
    i = 0
    while i < len(line):
        char = line[i]
        if char == '"':
            i += 1
            while i < len(line) and line[i] != '"':
                i += 2 if line[i] == "\\" else 1
            i += 1
        elif char == ";" or line.startswith("//", i):
            return line[:i]
        else:
            i += 1
    return line


def _without_block_comments(line: str, in_block: bool) -> tuple[str, bool]:
    """The line with every `/* ... */` removed, and whether a block is still open at its end."""
    while True:
        if in_block:
            end = line.find("*/")
            if end < 0:
                return "", True
            in_block, line = False, line[end + 2:]
        start = line.find("/*")
        if start < 0:
            return line, False
        end = line.find("*/", start + 2)
        if end < 0:
            return line[:start], True
        line = line[:start] + line[end + 2:]


def _read_literal(line: str, start: int, line_no: int) -> tuple[str, int]:
    """Reads the string literal whose opening quote is at `start`; returns its value and the index after it."""
    out: list[str] = []
    i = start + 1
    while i < len(line):
        char = line[i]
        if char == '"':
            return "".join(out), i + 1
        if char != "\\":
            out.append(char)
            i += 1
            continue
        i += 1
        if i == len(line):
            break
        escaped = _ESCAPES.get(line[i])
        if escaped is None:
            raise SsParseError(line_no, f"unknown escape \\{line[i]}")
        out.append(escaped)
        i += 1
    raise SsParseError(line_no, "unterminated string literal")


def _split_speaker(value: str) -> tuple[str | None, str]:
    match = _SPEAKER.match(value)
    return (match.group(1), value[match.end():]) if match else (None, value)


def _macro(rest: str, line_no: int) -> tuple[str | None, str]:
    """The speaker and raw text of a `@T` call, or a `SsParseError` when it is not a shape this engine writes."""
    prefix = next(p for p in _MACRO_PREFIXES if rest.startswith(p))
    if not rest.startswith('"', len(prefix)):
        raise SsParseError(line_no, "the call's argument is not a string literal")
    value, end = _read_literal(rest, len(prefix), line_no)
    tail = rest[end:]
    # A `@T` call ends at `)R`; a `@T_GF` call carries four more arguments before it (measured shape).
    readable = tail == ")R" if prefix == "@T(" else _T_GF_TAIL.fullmatch(tail) is not None
    if not readable:
        raise SsParseError(line_no, f"unexpected {tail!r} after the call")
    return _split_speaker(value.removeprefix("#Z"))


def _native(body: str, voiced: bool) -> str | None:
    """The message's raw text when the statement is a bare string, else None."""
    if body.endswith("R"):
        text_raw = body[:-1]
    elif voiced:
        # A `KOE(...)` line is a voice cue, so a title call written without the terminator is still a message.
        text_raw = body
    else:
        return None
    text_raw = _TAG.sub("", text_raw)
    if not text_raw or any(c != "\n" and ord(c) <= 0x7F for c in nli_to_newline(text_raw)):
        return None
    return text_raw


def parse_ss(text: str) -> list[SsMessage]:
    messages: list[SsMessage] = []
    in_block = False
    for line_no, line in enumerate(text.split("\n"), start=1):
        line = line.removesuffix("\r").strip(_STRIP)
        line, in_block = _without_block_comments(line, in_block)
        line = line.strip(_STRIP)
        if not line or line.startswith("//") or line.startswith(";"):
            continue
        line = _strip_comment(line).strip(_STRIP)
        if not line:
            continue
        koe = _KOE.match(line)
        rest = line[koe.end():] if koe else line
        if rest.startswith(_MACRO_PREFIXES):
            shape = "macro"
            speaker, text_raw = _macro(rest, line_no)
        else:
            speaker, after = _split_speaker(rest)
            text_raw = _native(after, koe is not None)
            if text_raw is None:
                if _MACRO_ATTEMPT.search(line):
                    raise SsParseError(line_no, "a @T call of a shape this parser cannot read")
                continue
            shape = "native"
        messages.append(SsMessage(len(messages), shape, speaker, nli_to_newline(text_raw), text_raw))
    return messages
