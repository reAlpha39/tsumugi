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
APPLIED = re.compile(r"textmap: applied (\d+) changes")
PAIR = re.compile(r"(\w+)=(-?\d+)")
# `START1 LAST1 SIZE1 START2 LAST2 SIZE2 ID PAYLOAD NAME`: the starts and lasts are hex or `-`, the sizes ints, ID and
# PAYLOAD one token each, and the NAME is the rest of the line (a scene name holds spaces and Japanese).
ROW = re.compile(r"(0x[0-9A-Fa-f]+|-)\s+(0x[0-9A-Fa-f]+|-)\s+(\d+)\s+(0x[0-9A-Fa-f]+|-)\s+(0x[0-9A-Fa-f]+|-)\s+(\d+)"
                 r"\s+(\S+)\s+(\S+)\s+(.+)")
SAME_PAYLOADS = frozenset({"same", "text_only"})
SOURCE_SUFFIXES = (".ss", ".inc")  # an embedded original source, whose payload belongs to the archive, not the scene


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
    if not any(line.strip() == COMPARE_HEADING for line in lines):
        raise ReportError("no comparison in the output")
    after_head = lines[next((i for i, line in enumerate(lines) if line.startswith(TABLE_HEAD)), len(lines)) + 1:]
    rows = []
    for line in after_head:
        if not line.strip():
            break  # the summary line follows a blank line
        if not (match := ROW.fullmatch(line.strip())):
            raise ReportError(f"a comparison row does not fit: {line.strip()}")
        rows.append(PayloadRow(match[9].strip(), match[8]))
    return rows


def bad_scenes(rows: Sequence[PayloadRow]) -> list[PayloadRow]:
    """The rows that say a scene's payload really changed: the build refuses an archive holding any of them."""
    return [row for row in rows
            if not row.name.lower().endswith(SOURCE_SUFFIXES) and row.payload not in SAME_PAYLOADS]
