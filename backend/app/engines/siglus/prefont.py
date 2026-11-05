"""Finding a Siglus game's font A in its own scene script.

The game's settings screen picks font A from `$$set_config_prefont_name(0, "...")` in a scene (anemoi's
`_config_text.ss`), so setting the font in `Gameexe.dat` alone does not change what the player sees. This only finds
that one call; renaming the font in the scene is a later step.
"""

import re
from collections.abc import Iterable
from pathlib import Path

from app.engines.siglus.ss_parser import code_lines, decode_ss

_CALL = re.compile(r'\$\$set_config_prefont_name\(\s*0\s*,\s*"([^"\r\n]+)"\s*\)')  # an empty name is no call: renaming "" would hit unrelated rows


def find_font_a(source: Path, rels: Iterable[str]) -> tuple[str, str] | None:
    """`(rel, name)` when exactly one of the `.ss` files holds the index-0 call with a name, else None."""
    found: list[tuple[str, str]] = []
    for rel in rels:
        try:
            text = decode_ss((source / rel).read_bytes())
        except UnicodeDecodeError:
            continue
        found.extend((rel, m.group(1)) for line in code_lines(text) for m in _CALL.finditer(line))
    return found[0] if len(found) == 1 else None
