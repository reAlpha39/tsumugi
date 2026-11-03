"""Artemis name tables: which slots a message is to show, and the edit that puts them in a written script.

The game's name box shows slot two when a message has two slots, else slot one. Slot one is the character's
*identity* — the key the game looks faces and voices up by — so writing English there loses the character's face
(measured in game). A one-slot message therefore gains the English as a second slot, and a two-slot message keeps its
slot one and takes slot two from the project's names.

VNTextPatch's `insertlocal` refuses a change in the slot count by writing an empty file and exiting 0 (measured,
`Translation type mismatch`), so the export hands it the source's names exactly as they were and sets slot two here,
on the text it wrote. The `.ast` escape for a quote, a backslash or a line break is not measured, so a name holding
one is refused rather than guessed: the wrong guess is a script the game cannot read.
"""

import json
import re
from collections.abc import Mapping

NAME_LINE = re.compile(r'^name=\{((?:"[^"]*",?)+)\},\r?$', re.M)
# What a slot may not hold: `"` ends the string, `\` starts an escape, and a break would end the line.
UNWRITABLE = ('"', "\\", "\r", "\n")


def shown_names(source: list[str], speaker: str | None, names: Mapping[str, str]) -> tuple[list[str], str | None]:
    """The slots to write and, when slot two had no English, the Japanese left in it (for the log).

    `source` is the entry's own slots. No speaker (narration) and no slots leave it alone. One slot gains the speaker
    as slot two. Two slots keep slot one and take slot two from `names`; a slot two the map does not hold stays
    Japanese, which is a name the owner has not translated yet, not a failure.

    The map is keyed on the trimmed tag (`app/characters.py` `_tag`), while a slot is stored verbatim, so a slot with
    padding is looked up both ways: otherwise it would keep Japanese with nothing saying why.
    """
    if speaker is None or not source:
        return source, None
    if len(source) == 1:
        return [source[0], speaker], None
    english = names.get(source[1]) or names.get(source[1].strip(" \t　"))
    return ([source[0], english], None) if english else (source, source[1])


def set_names(text: str, wanted: list[list[str]]) -> str:
    """`wanted[i]` is the slot list for the i-th name table, in the order the file holds them.

    Every matched line becomes `name={"a","b"},` with its own line ending, and nothing else in the file changes. The
    count must match: a script holding fewer tables than the caller asked for would otherwise get fewer names, and
    the messages after the shortfall would keep Japanese with nothing saying so.
    """
    found = list(NAME_LINE.finditer(text))
    if len(found) != len(wanted):
        raise RuntimeError(f"{len(wanted)} name tables were asked for, but the script holds {len(found)}")
    parts, at = [], 0
    for match, slots in zip(found, wanted):
        for slot in slots:
            if any(char in slot for char in UNWRITABLE):
                raise RuntimeError(
                    f"cannot write the name {slot!r}: the .ast string escape for a quote, a backslash or a line "
                    "break is not measured"
                )
        parts.append(text[at : match.start()])
        names = ",".join(json.dumps(slot, ensure_ascii=False) for slot in slots)
        parts.append(f"name={{{names}}}," + ("\r" if match.group(0).endswith("\r") else ""))
        at = match.end()
    parts.append(text[at:])
    return "".join(parts)
