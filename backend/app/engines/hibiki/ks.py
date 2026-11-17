"""Hibiki (YaneSDK `CucumberEngine`) CP932 `.ks` parsing and export splicing.

These scripts are not Kirikiri `.ks`: the speaker comes from an `@nm` command, a
message ends at `[np]`, choices are `@exlink txt="..."`, and ruby is an inline
`[base'reading]` pair rather than a `[ruby]` tag. The parser works on decoded CP932
text with exact offsets so the export can splice the original script by span.

The translator sees `body_raw`: `[base'reading]` is rewritten to `base《reading》`
so it reads naturally, and export strips the `《...》` part again. Every other
`[...]` tag (`[r]`, `[一人称]`, `[hint_text_start]`, `[se ...]`) is left alone for
`kirikiri.ks_parser.mask` to handle.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Literal

from app.engines.base import ExportMessage, StaleExport
from app.engines.kirikiri.ks_parser import ParserConfig, Token, tokenize

# `[base'reading]`: neither side may hold a bracket or a guillemet, so an ordinary
# tag such as `[r]` or `[se 01]` never matches.
_RUBY = re.compile(r"\[([^'\[\]《》]*)'([^'\[\]《》]*)\]")
_STRIP_RUBY = re.compile(r"《[^》]*》")
# A `[r]` at a physical line end is a soft break: drop the newline so `mask` sees one
# token and joins the text the same way whether the file uses CRLF or LF.
_REFLOW = re.compile(r"\[r\]\r?\n")
_NP = "[np]"
_LINE_END = re.compile(r"\r\n|\r|\n")
_CONFIG = ParserConfig()

# A command after which a following text line is a new message, not the pending `@nm`'s
# speaker. Other commands (`@se`, `@bg`, `@wait`, ...) sit between a speaker and its text.
_RESET_COMMANDS = frozenset({"jump", "call", "return", "s", "exlink"})

LineType = Literal["dialogue", "narration", "choice"]


@dataclass(frozen=True)
class HibikiRegion:
    ordinal: int
    line_type: LineType
    start: int
    end: int
    raw: str  # text[start:end], the hash source; never includes `[np]`
    speaker_raw: str | None
    speaker_span: tuple[int, int] | None  # the `@nm t="..."` value, quotes excluded
    body_raw: str  # ruby rewritten and `[r]` line breaks normalized

    @property
    def source_hash(self) -> str:
        return hashlib.sha1(self.raw.encode("utf-8")).hexdigest()


def to_plain_ruby(text: str) -> str:
    """`[力'ちから]` becomes `力《ちから》`; a bracket or guillemet inside either side leaves it alone."""
    return _RUBY.sub(lambda m: f"{m.group(1)}《{m.group(2)}》", text)


def to_plain_body(raw: str) -> str:
    """`raw` as the translator sees it: plain ruby, with `[r]` line breaks joined."""
    return _REFLOW.sub("[r]", to_plain_ruby(raw))


def _iter_lines(text: str):
    """`(start, content, next_start)` per physical line; content excludes its terminator."""
    i, n = 0, len(text)
    while i < n:
        m = _LINE_END.search(text, i)
        if m is None:
            yield i, text[i:], n
            return
        yield i, text[i:m.start()], m.end()
        i = m.end()


def _find_np(line: str, pos: int) -> int | None:
    """The index of a real `[np]` in `line` (from `pos`), skipping an escaped `[[`."""
    i, n = pos, len(line)
    while i < n:
        if line[i] == "[":
            if line.startswith("[[", i):
                i += 2
                continue
            if line.startswith(_NP, i):
                return i
            end = line.find("]", i + 1)
            i = end + 1 if end >= 0 else n
            continue
        i += 1
    return None


def _first_command(line: str) -> Token | None:
    for tok in tokenize(line, _CONFIG):
        return tok if tok.kind == "cmd" else None
    return None


def _choice_region(text: str, ordinal: int, line: str, line_start: int, tok: Token) -> HibikiRegion | None:
    for attr in tok.attrs:
        if attr.name != "txt":
            continue
        start, end = line_start + attr.start, line_start + attr.end
        if attr.quote:
            start, end = start + 1, end - 1
        raw = text[start:end]
        return HibikiRegion(ordinal, "choice", start, end, raw, None, None, to_plain_body(raw))
    return None


def _has_visible_text(body: str) -> bool:
    """True when `body` is more than `[...]` tags and whitespace (`[[` is a visible bracket)."""
    i, n = 0, len(body)
    while i < n:
        if body[i] == "[":
            if body.startswith("[[", i):
                return True
            end = body.find("]", i + 1)
            i = end + 1 if end >= 0 else n
        elif body[i].isspace():
            i += 1
        else:
            return True
    return False


def parse_ks(text: str) -> list[HibikiRegion]:
    """Every message and choice in file order. Comment, blank and label lines are skipped."""
    regions: list[HibikiRegion] = []
    pending_dialogue = False
    pending_speaker: str | None = None
    pending_span: tuple[int, int] | None = None

    acc_start: int | None = None
    acc_speaker: str | None = None
    acc_span: tuple[int, int] | None = None
    acc_dialogue = False
    acc_end: int | None = None

    def reset_pending() -> None:
        nonlocal pending_dialogue, pending_speaker, pending_span
        pending_dialogue, pending_speaker, pending_span = False, None, None

    def emit(end: int) -> None:
        nonlocal acc_start, acc_speaker, acc_span, acc_dialogue, acc_end
        if acc_start is not None and end > acc_start:
            raw = text[acc_start:end]
            body = to_plain_body(raw)
            # A run of tag-only lines (`[se ...]` between `@hide` and `@bg`) is not a message.
            if _has_visible_text(body):
                regions.append(HibikiRegion(
                    ordinal=len(regions),
                    line_type="dialogue" if acc_dialogue else "narration",
                    start=acc_start,
                    end=end,
                    raw=raw,
                    speaker_raw=acc_speaker,
                    speaker_span=acc_span,
                    body_raw=body,
                ))
        acc_start, acc_speaker, acc_span, acc_end = None, None, None, None
        acc_dialogue = False

    for line_start, line, _next in _iter_lines(text):
        lead = line.lstrip("\t")
        if not lead.strip():
            continue  # a blank line is skipped and joins nothing (its newlines stay in a region)
        if lead.startswith(";") or lead.startswith("//"):
            # A comment's own text must not be swallowed into a region's raw span, so close first; it does not reset
            # the pending speaker (the spec resets only on a label, a jump and a message end).
            if acc_start is not None:
                emit(acc_end if acc_end is not None else acc_start)
            continue
        if lead.startswith("*"):
            if acc_start is not None:
                emit(acc_end if acc_end is not None else acc_start)
            reset_pending()
            continue
        if lead.startswith("@"):
            if acc_start is not None:
                emit(acc_end if acc_end is not None else acc_start)
            tok = _first_command(line)
            if tok is None:
                continue
            if tok.name == "nm":
                pending_dialogue, pending_speaker, pending_span = True, None, None
                for attr in tok.attrs:
                    if attr.name == "t":
                        pending_speaker = attr.value
                        pending_span = ((line_start + attr.start + 1, line_start + attr.end - 1)
                                        if attr.quote else (line_start + attr.start, line_start + attr.end))
                        break
            elif tok.name.startswith("nm_"):
                pending_dialogue, pending_speaker, pending_span = True, None, None
            elif tok.name == "exlink":
                choice = _choice_region(text, len(regions), line, line_start, tok)
                if choice is not None:
                    regions.append(choice)
                reset_pending()
            else:
                if tok.name in _RESET_COMMANDS:
                    reset_pending()
            continue

        # A text line. Start a message if none is open, then split on every `[np]`.
        cursor = 0
        while True:
            if acc_start is None:
                acc_start = line_start + cursor
                acc_speaker, acc_span, acc_dialogue = pending_speaker, pending_span, pending_dialogue
            np_at = _find_np(line, cursor)
            if np_at is None:
                acc_end = line_start + len(line)
                break
            emit(line_start + np_at)
            reset_pending()
            cursor = np_at + len(_NP)
            if cursor >= len(line):
                break

    if acc_start is not None:
        emit(acc_end if acc_end is not None else acc_start)
    return regions


def _escape(text: str, start: int, value: str) -> str:
    """Keep a quoted value quoted: a `"` inside a `"`-quoted value becomes the full-width `”`.

    An unquoted value that is empty, holds whitespace or `]`, or starts with a quote must be quoted, because it
    would otherwise split into another attribute on re-parse.
    """
    quote = text[start - 1] if start > 0 and text[start - 1] in "\"'" else None
    if quote == '"':
        return value.replace('"', "”")
    if quote == "'":
        return value.replace("'", "’")
    if value and not re.search(r"[\s\]]|^[\"']", value):
        return value
    return '"' + value.replace('"', "”") + '"'


_FULL_WIDTH = {"*": "＊", ";": "；", "@": "＠", "/": "／"}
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
    return new[:i] + _FULL_WIDTH[new[i]] + new[i + 1:]


def rewrite_ks(text: str, messages: list[ExportMessage], rel: str) -> str:
    """Splice `messages` into `text`. Raises `StaleExport(rel)` when an ordinal is gone or its source changed."""
    regions = {region.ordinal: region for region in parse_ks(text)}
    splices: list[tuple[int, int, str]] = []
    for msg in messages:
        region = regions.get(msg.ordinal)
        if region is None or region.source_hash != msg.source_hash:
            raise StaleExport(rel)
        body = _STRIP_RUBY.sub("", msg.body)
        if region.line_type == "choice":
            splices.append((region.start, region.end, _escape(text, region.start, body)))
            continue
        if body != region.body_raw:  # an unchanged body stays verbatim (it may start with `@cmd`)
            body = _guard_line_start(text, region.start, body)
        splices.append((region.start, region.end, body))
        if msg.speaker and region.speaker_span is not None:
            s, e = region.speaker_span
            splices.append((s, e, _escape(text, s, msg.speaker)))
    for start, end, new in sorted(splices, key=lambda splice: splice[0], reverse=True):
        text = text[:start] + new + text[end:]
    return text
