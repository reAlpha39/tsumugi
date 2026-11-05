"""Siglus `.dat.csv` text map: its rows, and which row holds each parsed message.

The game writes one CSV beside each scene: `index,kind,original,replacement`, where `kind` 1 is dialogue, 2 a speaker
name and 3 anything else. Part 2 writes a translation into a row's `replacement`, so the import has to know exactly
which rows a message owns, and which rows no message owns at all: a `kind 1` or `2` row left over means the `.ss`
holds text outside the shapes the parser reads, and a scene like that is refused rather than imported half-Japanese.
A `kind 3` row is not counted when unused, because asset names live there too.

Rows are matched in **`index` order**, not file order: a scene's rows are listed out of source order and the index is
what says where a string sits. A macro message owns the single `kind 3` row holding `【speaker】text`. A native message
owns a **run** of consecutive `kind 1` rows whose texts join to its text, with `kind 3` rows (a ruby annotation) claimed
inside the run, and the nearest `kind 2` row above the run that holds its speaker's name or one of its `/` parts (a
trailing `＿N`/`＿回想` voice-variant suffix is dropped on both sides). A run is taken at or after the cursor first, so a
repeat never leaves an unused row behind while an unused one exists; the cursor never moves backwards, so a row is
never claimed twice while another is free. `NLI` and a real newline are the same text on both sides, so every
comparison goes through `nli_to_newline`.

`MatchResult.rows` is a tuple of CSV indices per message, and its first element is the kind 2 speaker row only when the
message has a speaker: read `SsMessage` alongside it, do not assume `claim[0]` is a name. A message claims every row of
its run, the kind 3 ruby rows between the dialogue rows included, so the export can blank what it does not write.
"""

import csv
import io
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.engines.siglus.ss_parser import SsMessage, nli_to_newline

HEADER = ("index", "kind", "original", "replacement")
DIALOGUE = 1
SPEAKER = 2
ASSET = 3

_UNESCAPE = re.compile(r"\\(\\|n|r|t|u([dD][89a-fA-F][0-9a-fA-F]{2}))")
# A lone surrogate cannot be encoded as UTF-8, so it travels as `\uD800`; the tool writes the hex uppercase.
_SURROGATE = re.compile("[\ud800-\udfff]")
# A ruby annotation: `総羽愛乃（ふさばあいの）`. The CSV holds the annotation as its own kind 3 row inside the run.
_RUBY = re.compile(r"（[^（）]*）")
_NAME_SPLIT = re.compile(r"[／/]")
# A voice variant suffix on a speaker tag: `【六花＿２】`, `【小詠＿回想】`. Measured on anemoi: 31 messages in 5 names
# carry one, and no kind 2 row in either game holds the suffixed form, so both sides drop it before comparing.
_NAME_SUFFIX = re.compile(r"[＿_][^＿_]*$")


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


def escape(s: str) -> str:
    """The row field for a value: `unescape`'s inverse, the backslash first so it is escaped once."""
    s = s.replace("\\", "\\\\")
    s = s.replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")
    return _SURROGATE.sub(lambda match: f"\\u{ord(match.group()):04X}", s)


def _int(field: str, row_no: int, name: str) -> int:
    try:
        return int(field)
    except ValueError:
        raise CsvError(row_no, f"{name} {field!r} is not a number") from None


def _check_header(header: list[str] | None) -> None:
    if tuple(header or ()) != HEADER:
        raise CsvError(1, f"the header is not {','.join(HEADER)}")


def read_rows(text: str) -> list[CsvRow]:
    """The CSV's rows in file order. The caller decodes the bytes, with `utf-8-sig`."""
    reader = csv.reader(io.StringIO(text, newline=""))
    _check_header(next(reader, None))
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


def fill_csv(csv_text: str, replacements: Mapping[int, str]) -> str:
    """The CSV with each named row's `replacement` set, for the caller to encode with `utf-8-sig`.

    Every other field is written back exactly as read, `original` included: the tool compares it with the `.dat` and
    refuses the whole file on a mismatch, so it must never be unescaped and re-escaped.
    """
    reader = csv.reader(io.StringIO(csv_text, newline=""))
    _check_header(next(reader, None))
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(HEADER)
    seen: set[int] = set()
    for row_no, fields in enumerate(reader, start=2):
        if not fields:
            continue
        if len(fields) != len(HEADER):
            raise CsvError(row_no, f"{len(fields)} fields, expected {len(HEADER)}")
        index = _int(fields[0], row_no, "index")
        if index in replacements:
            fields[3] = escape(replacements[index])
            seen.add(index)
        writer.writerow(fields)
    missing = [index for index in replacements if index not in seen]
    if missing:
        raise ValueError(f"row {missing[0]} is not in the csv")
    return out.getvalue()


def _macro_key(message: SsMessage) -> str:
    speaker = f"【{message.speaker}】" if message.speaker else ""
    return nli_to_newline(speaker + message.text_raw)


def _asset_keys(row: CsvRow) -> list[str]:
    """The texts a `kind 3` row answers to: its own, and its own without a leading `#Z`.

    Measured: 470 of Sana-chan's 471 `#Z` macro bodies have a row that *keeps* the marker while one drops it, so
    both sides are normalised and the marker never decides a match.
    """
    text = nli_to_newline(row.original)
    stripped = text.removeprefix("#Z")
    return [text] if stripped == text else [text, stripped]


def _native_keys(message: SsMessage) -> list[str]:
    """The texts a native message's rows may join to: its own, and its own without the ruby annotations."""
    keys = [nli_to_newline(message.text_raw)]
    without_ruby = _RUBY.sub("", message.text_raw)
    if without_ruby != message.text_raw:
        keys.append(nli_to_newline(without_ruby))
    return keys


def _runs(rows: Sequence[CsvRow], ordered: Sequence[int], keys: Sequence[str]) -> list[tuple[int, list[int]]]:
    """Every run of `kind 1` rows whose texts join to one of `keys`, as `(start, dialogue positions)`."""
    found: list[tuple[int, list[int]]] = []
    for start in range(len(ordered)):
        if rows[ordered[start]].kind != DIALOGUE:
            continue
        joined, dialogue = "", []
        for position in range(start, len(ordered)):
            row = rows[ordered[position]]
            if row.kind == ASSET:
                continue
            if row.kind != DIALOGUE:
                break
            joined += nli_to_newline(row.original)
            dialogue.append(position)
            if joined in keys:
                found.append((start, dialogue))
                break
            if not any(key.startswith(joined) for key in keys):
                break
    return found


def _choose_run(runs: list[tuple[int, list[int]]], cursor: int, used: set[int]) -> tuple[int, list[int]] | None:
    """The run at or after the cursor, else the nearest unused one before it, else the nearest one before it."""
    ahead = [run for run in runs if run[0] >= cursor]
    if ahead:
        return min(ahead, key=lambda run: run[0])
    behind = [run for run in runs if run[0] < cursor]
    if not behind:
        return None
    spare = [run for run in behind if all(p not in used for p in range(run[0], run[1][-1] + 1))]
    return max(spare or behind, key=lambda run: run[0])


def _speaker_names(speaker: str) -> set[str]:
    """The names a speaker answers to: its `/` parts, each with a trailing `＿N`/`＿回想` suffix dropped."""
    names = {nli_to_newline(name) for name in _NAME_SPLIT.split(speaker)}
    return names | {_NAME_SUFFIX.sub("", name) for name in names}


def _speaker_position(rows: Sequence[CsvRow], ordered: Sequence[int], start: int, message: SsMessage) -> int | None:
    """The nearest `kind 2` row above the run holding the message's speaker or one of its names."""
    names = _speaker_names(message.speaker or "")
    for position in range(start - 1, -1, -1):
        row = rows[ordered[position]]
        if row.kind == SPEAKER and _speaker_names(nli_to_newline(row.original)) & names:
            return position
    return None


def match_messages(messages: Sequence[SsMessage], rows: Sequence[CsvRow]) -> MatchResult:
    """The CSV `index` values each message claims, and the text rows no message claimed.

    Every position here is a **rank**: an index into `ordered`, the file positions sorted by CSV `index`. Mixing the two
    would claim a row by its file position and then read it back as a rank, writing a translation into the wrong row.
    """
    ordered = sorted(range(len(rows)), key=lambda position: rows[position].index)
    assets: dict[str, list[int]] = {}
    for rank, position in enumerate(ordered):
        if rows[position].kind == ASSET:
            for key in _asset_keys(rows[position]):
                assets.setdefault(key, []).append(rank)
    cursor = 0
    used: set[int] = set()
    claimed: list[tuple[int, ...]] = []
    for message in messages:
        if message.shape in ("macro", "choice"):
            # A macro owns the row holding `【speaker】text`; a choice the row holding its text alone.
            key = _macro_key(message) if message.shape == "macro" else nli_to_newline(message.text)
            found = assets.get(key, [])
            ahead = [p for p in found if p >= cursor]
            if ahead:
                position = ahead[0]
            else:
                behind = [p for p in found if p < cursor]
                # A repeat takes the nearest unused row below the cursor, walking down; only when every earlier row
                # is claimed does it share one.
                spare = [p for p in behind if p not in used]
                if not spare and not behind:
                    raise UnmatchedMessage(message.ordinal, message.text)
                position = max(spare or behind)
            used.add(position)
            cursor = max(cursor, position + 1)
            claimed.append((rows[ordered[position]].index,))
            continue
        run = _choose_run(_runs(rows, ordered, _native_keys(message)), cursor, used)
        if run is None:
            raise UnmatchedMessage(message.ordinal, message.text)
        start, dialogue = run
        indices: list[int] = []
        if message.speaker:
            speaker = _speaker_position(rows, ordered, start, message)
            if speaker is None:
                raise UnmatchedMessage(message.ordinal, message.text)
            used.add(speaker)
            indices.append(rows[ordered[speaker]].index)
        # Every row of the run is claimed, the kind 3 ruby rows between the dialogue rows included, so the export can
        # blank the ones it does not write into.
        used.update(range(start, dialogue[-1] + 1))
        indices.extend(rows[ordered[rank]].index for rank in range(start, dialogue[-1] + 1))
        # A run taken behind the cursor leaves it where it was, so the next message can still take a row ahead; the
        # cursor never moves back, or a later message could re-claim a row this one already used.
        cursor = max(cursor, dialogue[-1] + 1)
        claimed.append(tuple(indices))
    unclaimed = [
        rows[position].index
        for rank, position in enumerate(ordered)
        if rows[position].kind in (DIALOGUE, SPEAKER)
        and rank not in used
        and rows[position].original.strip()
    ]
    return MatchResult(claimed, unclaimed)
