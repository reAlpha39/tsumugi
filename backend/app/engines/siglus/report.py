"""Reading the three reports `siglus-ssu` prints, so a build checks its own archive instead of trusting an exit code.

The tool's exit code is not the whole answer: `-a` prints the const profile's counts, `-a --payload` names the scenes
whose payload really differs, and `-m --apply` says how many rows it changed. A build reads all three from the output
and refuses the archive when they say something other than what it asked for.

Every parser here is pure text to values. What it cannot read it raises on: a missing block, a missing key or a row
that does not fit is the tool not doing what the build asked, never a value to guess.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

COUNT_KEYS = ("inc_prop", "inc_cmd", "scn_name", "scn_data_index", "scn_data_cnt")
COMPARE_HEADING = "==== Compare ===="
TABLE_HEAD = "START1"
SUMMARY = "scene_data payload:"
SUMMARY_KEYS = ("same", "text_only", "real_diff", "unavailable", "INCOMPLETE")
APPLIED = re.compile(r"textmap: applied (\d+) changes")
PAIR = re.compile(r"(\w+)=(-?\d+)")
# `START1 LAST1 SIZE1 START2 LAST2 SIZE2 ID PAYLOAD NAME`: the starts and lasts are hex or `-`, the sizes ints, ID and
# PAYLOAD one token each, and the NAME is the rest of the line (a scene name holds spaces and Japanese).
ROW = re.compile(r"(0x[0-9A-Fa-f]+|-)\s+(0x[0-9A-Fa-f]+|-)\s+(\d+)\s+(0x[0-9A-Fa-f]+|-)\s+(0x[0-9A-Fa-f]+|-)\s+(\d+)"
                 r"\s+(\S+)\s+(\S+)\s+(.+)")
SAME_PAYLOADS = frozenset({"same", "text_only"})
UNAVAILABLE = "-"  # a scene whose payload could not be compared, or an embedded source row: the tool prints both
UNDERLINE = "- "  # the head's underline is dashes and spaces, never a row


class ReportError(ValueError):
    """The tool printed something the build cannot act on."""


@dataclass(frozen=True)
class PayloadRow:
    """One differing section: the scene's name as the tool printed it, and how its payload compares."""
    name: str
    payload: str


def parse_counts(lines: Sequence[str]) -> dict[str, int]:
    """The counts block: `key=value` pairs from the lines indented under `counts:`."""
    counts: dict[str, int] = {}
    inside = False
    for line in lines:
        if not inside:
            inside = line.strip() == "counts:"
            continue
        if not line[:1].isspace():  # the block ends at the first line that is not indented
            break
        counts.update({key: int(value) for key, value in PAIR.findall(line)})
    if not inside:
        raise ReportError("no counts in the output")
    for key in COUNT_KEYS:
        if key not in counts:
            raise ReportError(f"the counts block has no {key}")
    return {key: counts[key] for key in COUNT_KEYS}


def parse_applied(lines: Sequence[str]) -> int:
    """How many rows `-m --apply` changed, summed over its lines: it prints one per scene it changed."""
    counts = [int(match[1]) for line in lines if (match := APPLIED.search(line))]
    if not counts:
        raise ReportError("no applied line in the output")
    return sum(counts)


def parse_payload(lines: Sequence[str]) -> list[PayloadRow]:
    """The comparison's table rows: an empty list when nothing differs, since unchanged scenes are not printed."""
    head = next((i for i, line in enumerate(lines) if line.strip() == COMPARE_HEADING), None)
    if head is None:
        raise ReportError("no comparison in the output")
    rows: list[PayloadRow] = []
    seen_head = False
    for line in lines[head + 1:]:
        stripped = line.strip()
        if stripped.startswith(TABLE_HEAD):
            seen_head = True
        elif not stripped:
            if seen_head:
                break  # the summary line follows a blank line
        elif seen_head:
            if not stripped.strip(UNDERLINE):
                continue  # the dashed line under the head, which 0.5.8 prints and the fake must too
            if not (match := ROW.fullmatch(stripped)):
                raise ReportError(f"a comparison row does not fit: {stripped}")
            rows.append(PayloadRow(match[9].strip(), match[8]))
        elif ROW.fullmatch(stripped):
            raise ReportError(f"a comparison table has rows but no {TABLE_HEAD} head line")
    return rows


def parse_payload_summary(lines: Sequence[str]) -> dict[str, int]:
    """The line the tool prints under the table: how many scenes fell into each payload state, printed even when the
    table is empty, so a build can cross-check the rows it read against the tool's own totals."""
    for line in lines:
        if line.strip().lower().startswith(SUMMARY):
            values = {key: int(value) for key, value in PAIR.findall(line)}
            if missing := [key for key in SUMMARY_KEYS if key not in values]:
                raise ReportError(f"the {SUMMARY} line has no {missing[0]}")
            return {key: values[key] for key in SUMMARY_KEYS}
    raise ReportError(f"no {SUMMARY} line in the output")


def bad_scenes(rows: Sequence[PayloadRow]) -> list[PayloadRow]:
    """The rows that say a scene's payload really changed: the build refuses an archive holding any of them.

    A `-` row is left out on purpose. It is either an embedded source row (always `-`, and a real archive carries
    `Gameexe.ini` beside its `.ss` chunks, so the name says nothing) or a scene the tool could not compare, and the
    tool prints the same `-` for both. The summary line counts the second kind, and the build refuses on that count.
    """
    return [row for row in rows
            if row.payload.lower() not in SAME_PAYLOADS and row.payload != UNAVAILABLE]


def scene_rows(rows: Sequence[PayloadRow]) -> list[PayloadRow]:
    """The rows the summary line counts as scenes: exactly the ones whose payload is `same` or `text_only`.

    An embedded source row prints `-` and is never counted by the summary; a scene the tool could not compare also
    prints `-`, and the summary counts that one as `unavailable`. So the table's `same`/`text_only` rows are what
    `same + text_only` must equal, and a table cut short by a blank line falls under it.
    """
    return [row for row in rows if row.payload.lower() in SAME_PAYLOADS]
