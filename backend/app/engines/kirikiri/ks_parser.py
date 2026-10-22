"""Kirikiri KAG3 (.ks) script decoding and tokenizing.

Token offsets are exact indices into the decoded string, so callers can splice
the original text by span.
"""

import re
from dataclasses import dataclass, field
from typing import Any, Literal


class NotText(Exception):
    """The bytes are not a plain-text script (binary or encrypted)."""


class ParseError(Exception):
    def __init__(self, line_no: int, reason: str):
        super().__init__(f"line {line_no}: {reason}")
        self.line_no = line_no
        self.reason = reason


# --- decoding ---------------------------------------------------------------

# Decision 1: C0 controls except tab/CR/LF, C1 (U+007F-U+009F), private use.
_BAD_CHARS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f-]")


def looks_like_text(text: str) -> bool:
    return _BAD_CHARS.search(text) is None


def decode_script(data: bytes) -> tuple[str, str]:
    try:
        if data.startswith(b"\xff\xfe"):
            text, encoding = data[2:].decode("utf-16-le"), "utf-16"
        elif data.startswith(b"\xef\xbb\xbf"):
            text, encoding = data.decode("utf-8-sig"), "utf-8-sig"
        else:
            text, encoding = data.decode("cp932"), "cp932"
    except UnicodeDecodeError as e:
        raise NotText(f"undecodable script: {e}") from e
    if not looks_like_text(text):
        raise NotText("decoded text contains control or private-use characters")
    return text, encoding


def encode_utf16(text: str) -> bytes:
    return b"\xff\xfe" + text.encode("utf-16-le")


# --- config -----------------------------------------------------------------

_TAG_CLASS_KEYS = ("keep", "reflow", "ruby")


def _default_tag_classes() -> dict[str, list[str]]:
    return {
        "keep": ["voice", "wait", "playse", "font", "resetfont", "l", "p"],
        "reflow": ["r"],
        "ruby": ["ruby"],
    }


def _is_str_list(v: Any) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def _is_pair_list(v: Any) -> bool:
    return isinstance(v, list) and all(_is_str_list(p) and len(p) == 2 for p in v)


def _check_pattern(v: Any) -> bool:
    if not isinstance(v, str):
        return False
    try:
        re.compile(v)
    except re.error:
        return False
    return True


def _check_tag_classes(v: Any) -> bool:
    return isinstance(v, dict) and all(k in _TAG_CLASS_KEYS and _is_str_list(x) for k, x in v.items())


_CHECKS = {
    "boundary_tags": _is_str_list,
    "text_attrs": _is_str_list,
    "skip_blocks": _is_pair_list,
    "choice_pairs": _is_pair_list,
    "speaker_pattern": _check_pattern,
    "speaker_tag": lambda v: v is None or isinstance(v, str),
    "tag_classes": _check_tag_classes,
}


@dataclass(frozen=True)
class ParserConfig:
    boundary_tags: list[str] = field(default_factory=lambda: ["p", "cm", "er"])
    skip_blocks: list[list[str]] = field(
        default_factory=lambda: [["iscript", "endscript"], ["macro", "endmacro"]]
    )
    speaker_pattern: str = r"^【(.+?)】"
    speaker_tag: str | None = None
    choice_pairs: list[list[str]] = field(default_factory=lambda: [["link", "endlink"]])
    text_attrs: list[str] = field(default_factory=list)
    tag_classes: dict[str, list[str]] = field(default_factory=_default_tag_classes)

    @classmethod
    def from_dict(cls, d: dict) -> "ParserConfig":
        for key, value in d.items():
            check = _CHECKS.get(key)
            if check is None:
                raise ValueError(f"unknown parser_config key: {key}")
            if not check(value):
                raise ValueError(f"invalid value for parser_config key: {key}")
        values = dict(d)
        if "tag_classes" in values:  # a partial dict keeps defaults for the missing classes
            values["tag_classes"] = {**_default_tag_classes(), **values["tag_classes"]}
        return cls(**values)

    def to_dict(self) -> dict:
        return {
            "boundary_tags": list(self.boundary_tags),
            "skip_blocks": [list(p) for p in self.skip_blocks],
            "speaker_pattern": self.speaker_pattern,
            "speaker_tag": self.speaker_tag,
            "choice_pairs": [list(p) for p in self.choice_pairs],
            "text_attrs": list(self.text_attrs),
            "tag_classes": {k: list(v) for k, v in self.tag_classes.items()},
        }


# --- tokens -----------------------------------------------------------------

TokenKind = Literal["text", "tag", "cmd", "comment", "newline", "label", "skip"]


@dataclass(frozen=True)
class Attr:
    name: str
    value: str  # without quotes
    start: int  # span of the value including its quotes
    end: int
    quote: str | None


@dataclass(frozen=True)
class Token:
    kind: TokenKind
    start: int
    end: int
    name: str = ""
    attrs: tuple[Attr, ...] = ()
    value: str = ""  # text tokens: unescaped text


_LINE_BREAK = re.compile(r"\r\n|\r|\n")
_TEXT_STOP = re.compile(r"[\[\r\n]")


def _line_no(text: str, pos: int) -> int:
    return len(_LINE_BREAK.findall(text, 0, pos)) + 1


def _read_quoted(text: str, v: int, tag_start: int, is_tag: bool) -> Attr:
    quote, n, e = text[v], len(text), v + 1
    while e < n and text[e] != quote and text[e] not in "\r\n":
        e += 1
    if e >= n or text[e] != quote:
        raise ParseError(_line_no(text, tag_start), "unclosed tag" if is_tag else "unclosed quote")
    return Attr("", text[v + 1 : e], v, e + 1, quote)


def _read_body(text: str, i: int, tag_start: int, is_tag: bool) -> tuple[str, tuple[Attr, ...], int]:
    """Parse `name attr=value ...` from i. Returns (name, attrs, end); end is
    just after `]` for a tag, or at the line break/EOF for a cmd."""
    n = len(text)
    stop = " \t\r\n]" if is_tag else " \t\r\n"
    j = i
    while j < n and text[j] not in stop:
        j += 1
    name, attrs = text[i:j], []
    while True:
        while j < n and text[j] in " \t":
            j += 1
        if j >= n or text[j] in "\r\n":
            if is_tag:
                raise ParseError(_line_no(text, tag_start), "unclosed tag")
            return name, tuple(attrs), j
        if is_tag and text[j] == "]":
            return name, tuple(attrs), j + 1
        k = j + 1  # at least one char, so a stray "=" cannot stall the loop
        while k < n and text[k] not in stop + "=":
            k += 1
        attr_name = text[j:k]
        if k >= n or text[k] != "=":
            attrs.append(Attr(attr_name, "", k, k, None))
            j = k
            continue
        v = k + 1
        if v < n and text[v] in "\"'":
            quoted = _read_quoted(text, v, tag_start, is_tag)
            attrs.append(Attr(attr_name, quoted.value, quoted.start, quoted.end, quoted.quote))
            j = quoted.end
        else:
            e = v
            while e < n and text[e] not in stop:
                e += 1
            attrs.append(Attr(attr_name, text[v:e], v, e, None))
            j = e


def _skip_end(text: str, pos: int, start_tok: Token, end_name: str) -> int:
    name = re.escape(end_name)
    # `[endname]` anywhere, or a whole `@endname` line (leading tabs allowed).
    pattern = re.compile(rf"\[{name}\]|(?<![^\r\n])\t*@{name}(?![^\s])[^\r\n]*")
    m = pattern.search(text, pos)
    if m is None:
        raise ParseError(_line_no(text, start_tok.start), f"unclosed {start_tok.name} block")
    return m.end()


def _read_text(text: str, i: int) -> Token:
    n, j, parts = len(text), i, []
    while j < n:
        m = _TEXT_STOP.search(text, j)
        k = m.start() if m else n
        parts.append(text[j:k])
        j = k
        if j < n and text[j] == "[" and text.startswith("[[", j):
            parts.append("[")
            j += 2
        else:
            break
    return Token("text", i, j, value="".join(parts))


def tokenize(text: str, config: ParserConfig, at_line_start: bool = True) -> list[Token]:
    skip_ends = {start: end for start, end in config.skip_blocks}
    tokens: list[Token] = []
    n, i, line_start = len(text), 0, at_line_start
    while True:
        if line_start:  # Decision 7: leading tabs are ignored (and belong to no token)
            while i < n and text[i] == "\t":
                i += 1
        if i >= n:
            return tokens
        c = text[i]
        if c in "\r\n":
            end = i + 2 if text.startswith("\r\n", i) else i + 1
            tokens.append(Token("newline", i, end))
            i, line_start = end, True
            continue
        was_line_start, line_start = line_start, False
        if was_line_start and c in ";*":
            m = _LINE_BREAK.search(text, i)
            end = m.start() if m else n
            tokens.append(Token("comment" if c == ";" else "label", i, end))
            i = end
            continue
        if was_line_start and c == "@":
            name, attrs, end = _read_body(text, i + 1, i, is_tag=False)
            tok = Token("cmd", i, end, name, attrs)
        elif c == "[" and not text.startswith("[[", i):
            name, attrs, end = _read_body(text, i + 1, i, is_tag=True)
            tok = Token("tag", i, end, name, attrs)
        else:
            tok = _read_text(text, i)
        if tok.name in skip_ends:
            tok = Token("skip", tok.start, _skip_end(text, tok.end, tok, skip_ends[tok.name]), tok.name)
        tokens.append(tok)
        i = tok.end
