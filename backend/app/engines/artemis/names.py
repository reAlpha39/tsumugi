"""Artemis name tables: which slots a message is to show.

The game's name box shows slot two when a message has two slots, else slot one. Slot one is the character's
*identity* — the key the game looks faces and voices up by — so writing English there loses the character's face
(measured in game). A one-slot message therefore gains the English as a second slot, and a two-slot message keeps its
slot one and takes slot two from the project's names. `ast_write` puts the second slot into the script.
"""

from collections.abc import Mapping


def shown_names(source: list[str], speaker: str | None, names: Mapping[str, str]) -> tuple[list[str], str | None]:
    """The slots to write and, when slot two had no English, the Japanese left in it (for the log).

    `source` is the entry's own slots. No speaker (narration) and no slots leave it alone. One slot gains the speaker
    as slot two. Two slots keep slot one and take slot two from `names`; a slot two the map does not hold stays
    Japanese, which is a name the owner has not translated yet, not a failure. More than two slots is refused: the
    name box shows at most two, so anything past the second would be dropped with nothing saying so.

    The map is keyed on the trimmed tag (`app/characters.py` `_tag`), while a slot is stored verbatim, so a slot with
    padding is looked up both ways: otherwise it would keep Japanese with nothing saying why.
    """
    if speaker is None or not source:
        return source, None
    if len(source) > 2:
        raise RuntimeError(
            f"cannot show a name table of {len(source)} slots ({', '.join(source)}): the name box holds at most two"
        )
    if len(source) == 1:
        return [source[0], speaker], None
    english = names.get(source[1]) or names.get(source[1].strip(" \t　"))
    return ([source[0], english], None) if english else (source, source[1])
