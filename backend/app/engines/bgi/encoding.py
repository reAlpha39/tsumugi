"""Shift-JIS is what a BGI script stores, so a build refuses text it cannot hold.

The limit was measured on VNTextPatch, which corrupts such text without saying so. `script.py` writes BGI now, but QC and
the other Shift-JIS engines share this one limit, and some of those engines still write through the tool.

Measured on the real tool: `–` (en dash), `é` and any emoji raise `UnicodeEncodeError`; `…` and `“ ”` encode fine, as
do plain ASCII and Japanese. `é` still cannot be stored, so the export writes `e` (`exportable`); a letter with no plain
form (`ø`, `ß`) and an emoji still refuse the build. VNTextPatch is worse than an error — it writes `?` for some of them,
and an emoji produced a script it could not read back at all, both while exiting 0. So the build refuses here
instead.

Python's cp932 codec is not the same set as the JIS ranges VNTextPatch decodes. Measured with one write and read back
per character over all 9,376 codepoints cp932 accepts, 2,262 of them survive the encoder and still
come back as `?`: the 1,883 PUA codepoints, 373 in the NEC/IBM extension rows, and six in JIS row 1. The one
that bites in practice is `〜` U+301C, which Japanese text round-tripped through EUC-JP produces instead of `～` U+FF5E.
So a character must both round-trip through cp932 *and* use only lead bytes VNTextPatch decodes.
"""

import unicodedata
from dataclasses import replace
from functools import lru_cache

from app.engines.base import ExportMessage

MAX_NAMED = 20  # enough to act on; a broken glossary can put hundreds of lines in one build
# A character drafts use that Shift-JIS lacks, to the one it stores that looks the same. A model writes `—` U+2014 for
# the source's `――`; `―` U+2015 is the dash the Japanese text itself uses. A no-break space and an en dash become a
# space and a hyphen. An accented letter is swapped by `exportable`; anything else unencodable fails the build.
LOOKALIKES = str.maketrans({"\u2014": "\u2015", "\u00a0": " ", "\u2013": "-"})


class UnencodableText(ValueError):
    """A build stopped because Shift-JIS cannot store exported text. `lines` names every offender, and the message
    names the first `MAX_NAMED`."""

    def __init__(self, lines: list[tuple[str, int]]):
        self.lines = lines
        shown = ", ".join(f"{rel}:{ordinal}" for rel, ordinal in lines[:MAX_NAMED])
        more = f" and {len(lines) - MAX_NAMED} more" if len(lines) > MAX_NAMED else ""
        plural = "line" if len(lines) == 1 else "lines"
        verb = "holds" if len(lines) == 1 else "hold"
        super().__init__(f"{len(lines)} {plural} {verb} text Shift-JIS cannot store: {shown}{more}")


@lru_cache(maxsize=None)
def _plain_letter(ch: str) -> str:
    """The one ASCII letter a letter cp932 cannot store reduces to (`é` to `e`, `ˢ` to `s`), else the character."""
    if _stores(ch) or not unicodedata.category(ch).startswith("L"):
        return ch
    base = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c))
    return base if len(base) == 1 and base.isascii() and base.isalpha() else ch


def exportable(text: str) -> str:
    """The text as the export writes it: `LOOKALIKES` applied, then each swappable letter made its plain letter."""
    return "".join(_plain_letter(ch) for ch in text.translate(LOOKALIKES))


def with_lookalikes(messages: dict[str, list[ExportMessage]]) -> dict[str, list[ExportMessage]]:
    """The messages with `exportable` applied to body and speaker, as a new mapping."""
    return {
        rel: [
            replace(m, body=exportable(m.body), speaker=None if m.speaker is None else exportable(m.speaker))
            for m in msgs
        ]
        for rel, msgs in messages.items()
    }


def unencodable(messages: dict[str, list[ExportMessage]]) -> list[tuple[str, int]]:
    """Every `(relative_path, ordinal)` whose body or speaker cp932 cannot store, in export order.

    The speaker counts: it is written as the entry's `name`, which is script text like any message.
    """
    return [
        (rel, m.ordinal)
        for rel, msgs in messages.items()
        for m in msgs
        if not all(_stores(t) for t in (m.body, m.speaker) if t is not None)
    ]


def unstorable(text: str) -> list[str]:
    """The distinct characters of `text` a cp932 build cannot store, in order of first appearance, after the swap
    the export makes (`exportable`). QC reports them before a build would refuse the line."""
    return list(dict.fromkeys(ch for ch in exportable(text) if not _stores(ch)))


def _stores(text: str) -> bool:
    """True when the text survives a round trip through the JIS ranges VNTextPatch decodes."""
    try:
        raw = text.encode("cp932")
    except UnicodeEncodeError:
        return False
    if raw.decode("cp932") != text:  # a codec fallback, not the character the author meant
        return False
    i = 0
    while i < len(raw):
        byte = raw[i]
        if byte < 0x80 or 0xA1 <= byte <= 0xDF:  # ASCII or a single-byte half-width kana
            i += 1
        elif 0x81 <= byte <= 0x9F or 0xE0 <= byte <= 0xEA or 0xFA <= byte <= 0xFC:
            i += 2  # a double-byte character VNTextPatch decodes
        else:
            return False  # a PUA or NEC/IBM-extension lead byte, which comes back as `?`
    return True
