"""Siglus `.dat.csv` text map: its rows, and which row holds each parsed message.

The game writes one CSV beside each scene: `index,kind,original,replacement`, where `kind` 1 is dialogue, 2 a speaker
name and 3 anything else. Part 2 writes a translation into a row's `replacement`, so the import has to know exactly
which rows a message owns, and which rows no message owns at all: a `kind 1` or `2` row left over means the `.ss`
holds text outside the shapes the parser reads, and a scene like that is refused rather than imported half-Japanese.
A `kind 3` row is not counted when unused, because asset names live there too.

The two measured layouts drive the matching. Sana-chan merges a repeated string into one `kind 3` row and lists its
rows out of source order, so a key can be found above or below the cursor, and a repeat that finds nothing ahead
takes the nearest unused row behind it, sharing a row only when every earlier one is claimed. anemoi writes one row
per occurrence with identical texts, so identical keys take successive rows. `NLI` and a real newline are the same text on both sides, so every comparison goes through
`nli_to_newline`.
"""

import csv
import io
import re
from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass

from app.engines.siglus.ss_parser import SsMessage, nli_to_newline

HEADER = ("index", "kind", "original", "replacement")
DIALOGUE = 1
SPEAKER = 2
ASSET = 3

_UNESCAPE = re.compile(r"\\(\\|n|r|t|u([dD][89a-fA-F][0-9a-fA-F]{2}))")


class CsvError(ValueError):
    def __init__(self, row_no: int, reason: str):
        super().__init__(f"row {row_no}: {reason}")
        self.row_no = row_no
        self.reason = reason


class UnmatchedMessage(ValueError):
    def __init__(self, ordinal: int, text: str):
        super().__init__(f"message {ordinal} has no row in the text map: {text}")
        self.ordinal = ordinal
        self.text = text


@dataclass(frozen=True)
class CsvRow:
    index: int
    kind: int
    original: str
    replacement: str


@dataclass(frozen=True)
class MatchResult:
    rows: list[tuple[int, ...]]
    unclaimed: list[int]


def _unescaped(match: re.Match[str]) -> str:
    char = match.group(1)
    if char == "\\":
        return "\\"
    if char[0] == "u":
        return chr(int(char[1:], 16))
    return {"n": "\n", "r": "\r", "t": "\t"}[char]


def unescape(s: str) -> str:
    """The row field's value: `\\\\`, `\\n`, `\\r`, `\\t` and a lone surrogate; any other sequence stays as written."""
    return _UNESCAPE.sub(_unescaped, s)


def _int(field: str, row_no: int, name: str) -> int:
    try:
        return int(field)
    except ValueError:
        raise CsvError(row_no, f"{name} {field!r} is not a number") from None


def read_rows(text: str) -> list[CsvRow]:
    """The CSV's rows in file order. The caller decodes the bytes, with `utf-8-sig`."""
    reader = csv.reader(io.StringIO(text, newline=""))
    header = next(reader, None)
    if tuple(header or ()) != HEADER:
        raise CsvError(1, f"the header is not {','.join(HEADER)}")
    rows: list[CsvRow] = []
    for row_no, fields in enumerate(reader, start=2):
        if not fields:
            # A blank line (a stray one at the end of the file, say) is not a row; a real row always has four fields.
            continue
        if len(fields) != len(HEADER):
            raise CsvError(row_no, f"{len(fields)} fields, expected {len(HEADER)}")
        index, kind = _int(fields[0], row_no, "index"), _int(fields[1], row_no, "kind")
        rows.append(CsvRow(index, kind, unescape(fields[2]), unescape(fields[3])))
    return rows


def _keys(message: SsMessage) -> list[tuple[int, str]]:
    """The `(kind, key)` pairs the message must claim, in row order: the speaker name before its text."""
    if message.shape == "macro":
        speaker = f"【{message.speaker}】" if message.speaker else ""
        return [(ASSET, nli_to_newline(speaker + message.text_raw))]
    keys = [(DIALOGUE, nli_to_newline(message.text_raw))]
    if message.speaker:
        keys.insert(0, (SPEAKER, message.speaker))
    return keys


def match_messages(messages: Sequence[SsMessage], rows: Sequence[CsvRow]) -> MatchResult:
    """The CSV `index` values each message claims, and the text rows no message claimed."""
    positions: dict[tuple[int, str], list[int]] = {}
    for position, row in enumerate(rows):
        positions.setdefault((row.kind, nli_to_newline(row.original)), []).append(position)
    cursor = 0
    used: set[int] = set()
    claimed: list[tuple[int, ...]] = []
    for message in messages:
        indices: list[int] = []
        for key in _keys(message):
            found = positions.get(key, [])
            p = bisect_left(found, cursor)
            if p < len(found):
                cursor = found[p] + 1
            elif found:
                # A repeat takes the nearest unused row below the cursor, walking down; only when every earlier row
                # is claimed does it share one. The cursor stays put so the next message can still take a row ahead.
                p = next((i for i in range(len(found) - 1, -1, -1) if found[i] not in used), len(found) - 1)
            else:
                raise UnmatchedMessage(message.ordinal, message.text)
            used.add(found[p])
            indices.append(rows[found[p]].index)
        claimed.append(tuple(indices))
    unclaimed = [
        row.index
        for position, row in enumerate(rows)
        if row.kind in (DIALOGUE, SPEAKER) and position not in used
    ]
    return MatchResult(claimed, unclaimed)
