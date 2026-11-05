"""What a Siglus game's scenes are read by: the game's own `.inc` dictionary, and the tag names inferred from its scenes.

`ss_parser.parse_ss` splits an inline `@token` by the `.inc` dictionary first (`inc_dict.py`: the compiler's own command
names and speaker renames). Only a token the dictionary has no name for is split by the inferred vocabulary: a fused
`@大声なんかいた！` is split by the names it is given, and one scene may only ever write a name fused while another writes
it alone, so the import reads the inferred vocabulary of the whole folder. The export and the build read scenes later
from the staged `source/`, which holds only the scenes the import could read, so the import records what it used there
(`siglus-tags.json`) and the export reads that record rather than recomputing it.
"""

import json
from collections.abc import Iterable
from pathlib import Path
from typing import NamedTuple

from app.engines.siglus.inc_dict import EMPTY, IncDictionary
from app.engines.siglus.ss_parser import decode_ss, tag_names

TAGS_FILE = "siglus-tags.json"  # what the import read the scenes by, staged beside them


class Fallbacks(NamedTuple):
    """What a scene needed the fallback rules for, which `measure` totals: tokens the inferred vocabulary split (the
    `.inc` dictionary had no name for them) and speakers the matcher's alias rule placed (nameless messages)."""

    tags: int = 0
    speakers: int = 0


def game_tag_names(folder: Path, scenes: Iterable[str]) -> frozenset[str]:
    """The tag names every scene of the game writes on its own: a scene that only ever writes `@大声なんかいた！` fused
    is told that `大声` is a name by another scene that writes `@大声「…」`. A scene that cannot be read adds nothing
    (it is reported when its own turn comes)."""
    found: set[str] = set()
    for rel in scenes:
        try:
            found |= tag_names(decode_ss((folder / rel).read_bytes()))
        except (OSError, ValueError):
            continue
    return frozenset(found)


def write_vocabulary(stage: Path, tags: frozenset[str], dictionary: IncDictionary) -> None:
    """Records what the import read the scenes by beside the staged scenes, as UTF-8 JSON: the inferred tag names and
    the `.inc` dictionary (its command names and its speaker renames)."""
    record = {"tags": sorted(tags), "commands": sorted(dictionary.commands), "names": dict(sorted(dictionary.names.items()))}
    (stage / TAGS_FILE).write_text(json.dumps(record, ensure_ascii=False), "utf-8")


def _strings(value: object) -> list[str] | None:
    return value if isinstance(value, list) and all(isinstance(item, str) for item in value) else None


def read_vocabulary(source: Path) -> tuple[frozenset[str], IncDictionary]:
    """The tag names and `.inc` dictionary the import staged in `source/`. A project staged before the file existed has
    neither: it was read by each scene's own names, which is what no extra names and the empty dictionary give. A file
    that is there but is not `{"tags": [str], "commands": [str], "names": {str: str}}` is an error, never a silent
    fall back, because a different vocabulary reads scenes differently."""
    path = source / TAGS_FILE
    if not path.is_file():
        return frozenset(), EMPTY
    try:
        record = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError) as e:
        raise RuntimeError(f"{TAGS_FILE} cannot be read ({e}); import the game again") from None
    tags = _strings(record.get("tags")) if isinstance(record, dict) else None
    commands = _strings(record.get("commands")) if isinstance(record, dict) else None
    names = record.get("names") if isinstance(record, dict) else None
    if tags is None or commands is None or not isinstance(names, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in names.items()):
        raise RuntimeError(f"{TAGS_FILE} is not the tags, commands and names of the import; import the game again")
    return frozenset(tags), IncDictionary(frozenset(commands), names)
