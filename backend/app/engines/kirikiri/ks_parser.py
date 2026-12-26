"""Kirikiri KAG3 (.ks) script decoding, tokenizing, message regions and splicing.

Token offsets are exact indices into the decoded string, so callers can splice
the original text by span.
"""

import hashlib
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Literal

from app.semantic_macros import valid_mapping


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


# A KAG tag, command or label. A data file a `.ks` extension hides (Ousama Renai's 立ち絵情報.ks is a
# TJS array) holds none, so the parser's own error over it is not worth failing a whole import.
_KAG_EVIDENCE = re.compile(r"\[[^\s\]]|^[ \t]*[@*]", re.MULTILINE)


def looks_like_kag(text: str) -> bool:
    return _KAG_EVIDENCE.search(text) is not None


def decode_script(data: bytes) -> tuple[str, str]:
    try:
        if data.startswith(b"\xff\xfe"):
            text, encoding = data[2:].decode("utf-16-le"), "utf-16"
        elif data.startswith(b"\xef\xbb\xbf"):
            text, encoding = data.decode("utf-8-sig"), "utf-8-sig"
        else:
            try:
                text, encoding = data.decode("utf-8"), "utf-8"
            except UnicodeDecodeError:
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
        return re.compile(v).groups >= 1  # Decision 3: group 1 is the speaker
    except re.error:
        return False


def _check_tag_classes(v: Any) -> bool:
    return isinstance(v, dict) and all(k in _TAG_CLASS_KEYS and _is_str_list(x) for k, x in v.items())


def _check_const_profile(v: Any) -> bool:
    """Siglus's `--const-profile`. `isinstance(True, int)` is true, so a bool is rejected by name."""
    from app.engines.siglus.extract import MAX_PROFILE  # not at module level: siglus imports this module

    return v is None or (isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= MAX_PROFILE)


def _check_font(v: Any) -> bool:
    """A Siglus font name the game's `Gameexe.dat` line can hold; the rule is `gameexe.check_font_name`'s."""
    from app.engines.siglus.gameexe import check_font_name  # not at module level: siglus imports this module

    if not isinstance(v, str):
        return False
    try:
        check_font_name(v)
    except ValueError:
        return False
    return True


def _check_advhd_reader(v: Any) -> bool:
    from app.engines.advhd.reader import READERS  # not at module level: keeps this module free of engine imports

    return isinstance(v, str) and v in READERS


def _check_row_cap(v: Any) -> bool:
    """A Hibiki row cap; None is unset. A bool is rejected by name, as for the const profile."""
    from app.engines.hibiki.row_cap import MAX_CAP, MIN_CAP  # not at module level: keeps this module engine-free

    return v is None or (isinstance(v, int) and not isinstance(v, bool) and MIN_CAP <= v <= MAX_CAP)


def _check_font_size(v: Any) -> bool:
    """A BGI default message font size; None is unset. A bool is rejected by name, as for the row cap."""
    return v is None or (isinstance(v, int) and not isinstance(v, bool) and 8 <= v <= 200)


def _check_normal_chars(v: Any) -> bool:
    """A CatSystem2 normal-size line width; None is unset. A bool is rejected by name, as for the row cap."""
    return v is None or (isinstance(v, int) and not isinstance(v, bool) and 20 <= v <= 200)


_CHECKS = {
    "semantic_macros": valid_mapping,
    "boundary_tags": _is_str_list,
    "blank_line_ends_message": lambda v: isinstance(v, bool),
    "text_attrs": _is_str_list,
    "skip_blocks": _is_pair_list,
    "choice_pairs": _is_pair_list,
    "speaker_pattern": _check_pattern,
    "speaker_tag": lambda v: v is None or isinstance(v, str),
    "speaker_tag_pattern": lambda v: v is None or _check_pattern(v),
    "speaker_tag_export": lambda v: isinstance(v, bool),
    "speaker_tag_shown_after_slash": lambda v: isinstance(v, bool),
    "speaker_tag_keep": _is_str_list,
    "tag_classes": _check_tag_classes,
    "siglus_const_profile": _check_const_profile,
    "siglus_font": _check_font,
    "siglus_game_font": lambda v: v is None or _check_font(v),
    "advhd_reader": _check_advhd_reader,
    "game_symbols": lambda v: isinstance(v, str),
    "hibiki_row_cap": _check_row_cap,
    "bgi_default_font_size": _check_font_size,
    "cs2_normal_chars": _check_normal_chars,
}


@dataclass(frozen=True)
class ParserConfig:
    semantic_macros: dict[str, str] = field(default_factory=dict)
    boundary_tags: list[str] = field(default_factory=lambda: ["p", "cm", "er"])
    skip_blocks: list[list[str]] = field(
        default_factory=lambda: [["iscript", "endscript"], ["macro", "endmacro"]]
    )
    speaker_pattern: str = r"^【(.+?)】"
    speaker_tag: str | None = None
    # A game whose speaker is a tag's name (`[【澪】]`): group 1 of this pattern, matched against the whole name.
    speaker_tag_pattern: str | None = None
    # False keeps a `speaker_tag` attribute's value as the game wrote it, so the export never translates it.
    speaker_tag_export: bool = True
    # True writes a `speaker_tag` value as `<lookup>/<English>` for a game whose handler splits it on `/` (the part
    # before is the character it looks up, the part after the name it shows); wins over `speaker_tag_export`.
    speaker_tag_shown_after_slash: bool = False
    # `speaker_tag` values the export never writes, whatever the keys above say: a speaker the game hides (its
    # `心の声` shows no name box, but `心の声/Inner Voice` would show one).
    speaker_tag_keep: list[str] = field(default_factory=list)
    choice_pairs: list[list[str]] = field(default_factory=lambda: [["link", "endlink"]])
    text_attrs: list[str] = field(default_factory=list)
    tag_classes: dict[str, list[str]] = field(default_factory=_default_tag_classes)
    blank_line_ends_message: bool = False
    # A Siglus game's const profile, found by its extraction; every `siglus-ssu` call passes it back.
    siglus_const_profile: int | None = None
    # A Siglus game's message font: `siglus_font` is the one the build writes (the owner's choice), `siglus_game_font`
    # the one the game's own `Gameexe.dat` names, read by the extraction.
    siglus_font: str | None = None
    siglus_game_font: str | None = None
    # An AdvHD game's script reader, picked by its import; the build writes the scripts with it.
    advhd_reader: str | None = None
    # The characters of a game's own text that the cp932 check would refuse, found by its import (AdvHD only).
    game_symbols: str = ""
    # A Hibiki game's per-row character cap the build writes into its exe (the owner's choice); None leaves the exe.
    hibiki_row_cap: int | None = None
    # A BGI game's default message font size (the size the project box is measured at); None leaves every size alone.
    bgi_default_font_size: int | None = None
    # A CatSystem2 game's characters per line at its normal text size (the project box is the small one); None means
    # the project box is the normal size and small text is never used.
    cs2_normal_chars: int | None = None

    @classmethod
    def from_dict(cls, d: dict) -> "ParserConfig":
        if not isinstance(d, dict):
            raise ValueError("parser_config must be an object")
        for key, value in d.items():
            check = _CHECKS.get(key)
            if check is None:
                raise ValueError(f"unknown parser_config key: {key}")
            if not check(value):
                raise ValueError(f"invalid value for parser_config key: {key}")
        values = dict(d)
        if "tag_classes" in values:  # a partial dict keeps defaults for the missing classes
            values["tag_classes"] = {**_default_tag_classes(), **values["tag_classes"]}
        config = cls(**values)
        structural = {"np"}  # Hibiki always treats [np] as a message boundary.
        structural.update(config.boundary_tags)
        structural.update(name for pair in config.skip_blocks + config.choice_pairs for name in pair)
        structural.update(item.split(".", 1)[0] for item in config.text_attrs)
        if config.speaker_tag:
            structural.add(config.speaker_tag.split(".", 1)[0])
        structural.update(name for names in config.tag_classes.values() for name in names)
        if structural.intersection(config.semantic_macros):
            raise ValueError("semantic_macros conflicts with a tag class or structural tag")
        return config

    def to_dict(self) -> dict:
        out = {
            "boundary_tags": list(self.boundary_tags),
            "blank_line_ends_message": self.blank_line_ends_message,
            "skip_blocks": [list(p) for p in self.skip_blocks],
            "speaker_pattern": self.speaker_pattern,
            "speaker_tag": self.speaker_tag,
            "speaker_tag_pattern": self.speaker_tag_pattern,
            "speaker_tag_export": self.speaker_tag_export,
            "choice_pairs": [list(p) for p in self.choice_pairs],
            "text_attrs": list(self.text_attrs),
            "tag_classes": {k: list(v) for k, v in self.tag_classes.items()},
        }
        if self.semantic_macros:
            out["semantic_macros"] = dict(self.semantic_macros)
        if self.speaker_tag_shown_after_slash:  # written only when on, so other games' saved configs stay as they are
            out["speaker_tag_shown_after_slash"] = True
        if self.speaker_tag_keep:  # written only when set, like the key above
            out["speaker_tag_keep"] = list(self.speaker_tag_keep)
        if self.siglus_const_profile is not None:  # written only when set: `0` is a real profile, None is not
            out["siglus_const_profile"] = self.siglus_const_profile
        for key in ("siglus_font", "siglus_game_font"):
            if getattr(self, key) is not None:
                out[key] = getattr(self, key)
        if self.advhd_reader is not None:
            out["advhd_reader"] = self.advhd_reader
        if self.game_symbols:
            out["game_symbols"] = self.game_symbols
        if self.hibiki_row_cap is not None:
            out["hibiki_row_cap"] = self.hibiki_row_cap
        if self.bgi_default_font_size is not None:
            out["bgi_default_font_size"] = self.bgi_default_font_size
        if self.cs2_normal_chars is not None:
            out["cs2_normal_chars"] = self.cs2_normal_chars
        return out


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


def iter_tokens(text: str, config: ParserConfig, at_line_start: bool = True) -> Iterator[Token]:
    skip_ends = {start: end for start, end in config.skip_blocks}
    n, i, line_start = len(text), 0, at_line_start
    while True:
        if line_start:  # Decision 7: leading tabs are ignored (and belong to no token)
            while i < n and text[i] == "\t":
                i += 1
        if i >= n:
            return
        c = text[i]
        if c in "\r\n":
            end = i + 2 if text.startswith("\r\n", i) else i + 1
            yield Token("newline", i, end)
            i, line_start = end, True
            continue
        was_line_start, line_start = line_start, False
        if was_line_start and (c in ";*" or text.startswith("//", i)):
            m = _LINE_BREAK.search(text, i)
            end = m.start() if m else n
            yield Token("label" if c == "*" else "comment", i, end)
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
        yield tok
        i = tok.end


def tokenize(text: str, config: ParserConfig, at_line_start: bool = True) -> list[Token]:
    return list(iter_tokens(text, config, at_line_start))


# --- regions ----------------------------------------------------------------

RegionKind = Literal["message", "choice_pair", "attr", "eval_choice"]
LineType = Literal["dialogue", "narration", "choice"]


@dataclass(frozen=True)
class Region:
    ordinal: int
    kind: RegionKind
    line_type: LineType
    start: int  # attr regions: the value span including its quotes
    end: int
    raw: str  # text[start:end]
    speaker_raw: str | None
    speaker_span: tuple[int, int] | None  # the name only, never its quotes
    body_start: int
    body_raw: str  # attr regions: the unquoted value
    quote: str | None = None  # attr regions only

    outer_quote: str | None = None  # eval choices: enclosing KAG attribute quote

    @property
    def source_hash(self) -> str:
        return hashlib.sha1(self.raw.encode("utf-8")).hexdigest()


_BODY_GAP = re.compile(r"[ \t\r\n]*")
_EVAL_CHOICE_RE = re.compile(r"f\.sel\w*(?:\[.*?\])?\s*=\s*(['\"])((?:\\.|(?!\1)[^\\])*)\1")


def _translatable(value: str) -> bool:
    return bool(value) and not value.startswith("&")  # Decision 5: `&` values are TJS


def _value_span(a: Attr) -> tuple[int, int]:
    return (a.start + 1, a.end - 1) if a.quote else (a.start, a.end)


def _tag_attr(item: str) -> tuple[str, str]:
    tag, _, attr = item.partition(".")
    return tag, attr


def _tag_name_speaker(lead: list[Token], pattern: re.Pattern | None) -> str | None:
    """The last tag before the text whose whole name matches `pattern`: its group 1 is the speaker."""
    if pattern is None:
        return None
    speaker = None
    for t in lead:
        m = pattern.fullmatch(t.name) if t.kind == "tag" else None
        if m and m.group(1):
            speaker = m.group(1)
    return speaker


def _parse(
    text: str, config: ParserConfig, leads: list | None = None
) -> list[tuple[Region, Attr | None]]:
    """Regions in file order, each with the speaker-tag attribute it took its speaker from.

    A `leads` list is filled with one tuple per region: the tokens before its first text."""
    boundary_tags = set(config.boundary_tags)
    closer_of = dict(config.choice_pairs)
    text_attrs = {_tag_attr(x) for x in config.text_attrs}
    speaker_tag = _tag_attr(config.speaker_tag) if config.speaker_tag else None
    ruby_tags = set(config.tag_classes.get("ruby", ()))
    speaker_re = re.compile(config.speaker_pattern)
    tag_name_re = re.compile(config.speaker_tag_pattern) if config.speaker_tag_pattern else None
    out: list[tuple[Region, Attr | None]] = []

    def close(seg: list[Token], in_choice: bool) -> None:
        """Emit the region for the tokens between two boundaries (Decision 2)."""
        # Whitespace-only text stays outside, like tags.
        texts = [i for i, t in enumerate(seg) if t.kind == "text" and t.value.strip()]
        if not texts:
            return
        first = texts[0]
        start, end = seg[first].start, seg[texts[-1]].end
        prev = seg[first - 1] if first else None
        if prev and prev.kind == "tag" and prev.name in ruby_tags and prev.end == start:
            start = prev.start
        raw = text[start:end]
        if in_choice:
            region = Region(len(out), "choice_pair", "choice", start, end, raw, None, None, start, raw)
            out.append((region, None))
            if leads is not None:
                leads.append(tuple(seg[:first]))
            return
        tag_attr = None
        if speaker_tag:  # Decision 4: the last speaker tag before the text
            for t in seg[:first]:
                if t.kind in ("tag", "cmd") and t.name == speaker_tag[0]:
                    values = [a for a in t.attrs if a.name == speaker_tag[1] and _translatable(a.value)]
                    tag_attr = values[0] if values else None
        m = speaker_re.match(raw)
        if m and m.group(1):  # Decision 3
            speaker = m.group(1)
            span: tuple[int, int] | None = (start + m.start(1), start + m.end(1))
            body_start, tag_attr = start + _BODY_GAP.match(raw, m.end()).end(), None
        elif tag_attr is not None:
            speaker, span, body_start = tag_attr.value, _value_span(tag_attr), start
        else:
            speaker, span, body_start = _tag_name_speaker(seg[:first], tag_name_re), None, start
        line_type: LineType = "dialogue" if speaker else "narration"
        body = text[body_start:end]
        region = Region(len(out), "message", line_type, start, end, raw, speaker, span, body_start, body)
        out.append((region, tag_attr))
        if leads is not None:
            leads.append(tuple(seg[:first]))

    seg: list[Token] = []
    closer: str | None = None
    previous: Token | None = None
    for tok in tokenize(text, config):
        named = tok.kind in ("tag", "cmd")
        attrs = [a for a in tok.attrs if (tok.name, a.name) in text_attrs]
        eval_choices = []
        if named and tok.name == "eval":
            for a in tok.attrs:
                if a.name == "exp":
                    for m in _EVAL_CHOICE_RE.finditer(a.value):
                        val = m.group(2)
                        if val.strip() and not val.startswith("*") and _translatable(val):
                            s = _value_span(a)[0] + m.start(1)
                            e = _value_span(a)[0] + m.end(2) + 1
                            eval_choices.append((s, e, val, m.group(1), a.quote))
        blank_boundary = config.blank_line_ends_message and tok.kind == "newline" and (
            previous is not None and previous.kind == "newline"
        )
        if blank_boundary or tok.kind in ("label", "skip") or eval_choices or named and (
            tok.name in boundary_tags or tok.name in closer_of or tok.name == closer or attrs
        ):
            close(seg, closer is not None)
            for a in attrs:  # Decision 5: each translatable value is its own choice line
                if _translatable(a.value):
                    region = Region(len(out), "attr", "choice", a.start, a.end, text[a.start : a.end],
                                    None, None, _value_span(a)[0], a.value, a.quote)
                    out.append((region, None))
                    if leads is not None:
                        leads.append(())
            for s, e, val, q, outer_quote in eval_choices:
                region = Region(len(out), "eval_choice", "choice", s, e, val, None, None, s + 1, val, quote=q, outer_quote=outer_quote)
                out.append((region, None))
                if leads is not None:
                    leads.append(())
            seg, closer = [], closer_of.get(tok.name) if named else None
        else:
            seg.append(tok)
        if tok.kind != "text" or tok.value.strip():
            previous = tok
    close(seg, closer is not None)
    return out


def parse(text: str, config: ParserConfig) -> list[Region]:
    return [region for region, _ in _parse(text, config)]


# --- splicing ---------------------------------------------------------------


@dataclass(frozen=True)
class Edit:
    """body/speaker are raw script text for message and choice_pair regions (the caller escapes `[`),
    but literal values for attr regions and tag-form speakers."""

    source_hash: str
    speaker: str | None
    body: str


class StaleRegion(Exception):
    def __init__(self, ordinal: int):
        super().__init__(f"region {ordinal} no longer matches the imported source")
        self.ordinal = ordinal


_FULL_WIDTH = {"*": "＊", ";": "；", "@": "＠", "&": "＆", "/": "／"}
_LINE_MARK = re.compile(r"\t*(?:[*;@]|/(?=/))")


def _at_line_start(text: str, pos: int) -> bool:
    while pos > 0 and text[pos - 1] == "\t":
        pos -= 1
    return pos == 0 or text[pos - 1] in "\r\n"


def _guard_line_start(text: str, pos: int, new: str) -> str:
    """At a line start a leading `*`, `;`, `//` or `@` would re-parse as a label, comment or command."""
    m = _LINE_MARK.match(new)
    if m is None or not _at_line_start(text, pos):
        return new
    i = m.end() - 1
    return new[:i] + _FULL_WIDTH[new[i]] + new[i + 1 :]


def _quote_attr(value: str, quote: str | None) -> str:
    """Decision 6: the replacement for a whole attribute value span, quotes included."""
    if value.startswith("&"):  # would re-parse as a TJS expression (Decision 5)
        value = _FULL_WIDTH["&"] + value[1:]
    if quote is None:
        # An unquoted value ends at whitespace or `]`, one starting with a quote reads as quoted,
        # and an empty one would run into the next attribute.
        if value and not re.search(r"[\s\]]|^[\"']", value):
            return value
        quote = '"'
    if quote in value:
        quote = "'" if quote == '"' else '"'
        if quote in value:
            value, quote = value.replace('"', "”"), '"'
    return quote + value + quote


def _shown_after_slash(value: str, english: str) -> str | None:
    """`莉愛` + `Ria` gives `莉愛/Ria`. A value the game already splits keeps its lookup part and an English name
    split the same way gives only its shown part (`トモコさん/？？？` + `Tomoko-san/???` gives `トモコさん/???`).
    None when there is no English to show."""
    shown = english.rsplit("/", 1)[-1].strip()
    return f"{value.split('/', 1)[0]}/{shown}" if shown else None


def render_script(data: bytes, config: ParserConfig, edits: dict[int, Edit]) -> bytes:
    if not edits:
        return data
    text, _ = decode_script(data)
    parsed = _parse(text, config)
    splices: list[tuple[int, int, str]] = []
    for ordinal, edit in edits.items():
        if not 0 <= ordinal < len(parsed) or parsed[ordinal][0].source_hash != edit.source_hash:
            raise StaleRegion(ordinal)
        region, speaker_attr = parsed[ordinal]
        if region.kind == "eval_choice":
            if edit.body == region.body_raw:
                continue  # preserve existing TJS escapes when the body is unchanged
            q = region.quote or "'"
            # Escape for both TJS and KAG, whose quoted attributes do not honor backslashes.
            # Windows TJS hex escapes consume at most four digits (tjs2doc/contents/token.html).
            escapes = {"\\": r"\\", q: "\\" + q, "\n": r"\n", "\r": r"\r", "\t": r"\t"}
            if region.outer_quote:
                escapes[region.outer_quote] = rf"\x{ord(region.outer_quote):04x}"
            else:
                escapes.update({c: rf"\x{ord(c):04x}" for c in " ]"})
            body = "".join(escapes.get(c, c) for c in edit.body)
            splices.append((region.start, region.end, f"{q}{body}{q}"))
        elif region.kind == "attr":
            splices.append((region.start, region.end, _quote_attr(edit.body, region.quote)))
        else:
            body = edit.body
            if body != region.body_raw:  # an unchanged body stays verbatim (it may start with `@cmd`)
                body = _guard_line_start(text, region.body_start, body)
            splices.append((region.body_start, region.end, body))
        if edit.speaker is not None and region.speaker_span is not None:
            if speaker_attr is not None and speaker_attr.value in config.speaker_tag_keep:
                continue
            if speaker_attr is not None and config.speaker_tag_shown_after_slash:
                if shown := _shown_after_slash(speaker_attr.value, edit.speaker):
                    splices.append((speaker_attr.start, speaker_attr.end, _quote_attr(shown, speaker_attr.quote)))
                continue
            if speaker_attr is not None and not config.speaker_tag_export:
                continue
            if speaker_attr is not None:  # tag form: requote like an attribute choice
                quoted = _quote_attr(edit.speaker, speaker_attr.quote)
                splices.append((speaker_attr.start, speaker_attr.end, quoted))
            else:
                s, e = region.speaker_span
                splices.append((s, e, _guard_line_start(text, s, edit.speaker)))
    # Every offset indexes the original text, so one ordered pass is the same as splicing back to front.
    pieces, pos = [], 0
    for start, end, new in sorted(splices):
        pieces += (text[pos:start], new)
        pos = end
    pieces.append(text[pos:])
    return encode_utf16("".join(pieces))
