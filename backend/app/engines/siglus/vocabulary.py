"""The tag vocabulary of a Siglus game: which `@name` tokens are tags, taken from every scene.

`ss_parser.parse_ss` splits a fused `@大声なんかいた！` by the names it is given, and one scene may only ever write a
name fused while another writes it alone, so the import reads the vocabulary of the whole folder. The export and the
build read scenes later from the staged `source/`, which holds only the scenes the import could read, so the import
records the vocabulary it used there and the export reads that record rather than recomputing it.
"""

import json
from collections.abc import Iterable
from pathlib import Path

from app.engines.siglus.ss_parser import decode_ss, tag_names

TAGS_FILE = "siglus-tags.json"  # the vocabulary the import read the scenes by, staged beside them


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


def write_tags(stage: Path, tags: frozenset[str]) -> None:
    """Records the vocabulary beside the staged scenes: a sorted JSON list, UTF-8."""
    (stage / TAGS_FILE).write_text(json.dumps(sorted(tags), ensure_ascii=False), "utf-8")


def read_tags(source: Path) -> frozenset[str]:
    """The vocabulary the import staged in `source/`. A project staged before the file existed has none: it was read by
    each scene's own names, which is what no extra names give. A file that is there but is not a list of strings is an
    error, never a silent fall back, because a different vocabulary reads scenes differently."""
    path = source / TAGS_FILE
    if not path.is_file():
        return frozenset()
    try:
        names = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError) as e:
        raise RuntimeError(f"{TAGS_FILE} cannot be read ({e}); import the game again") from None
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        raise RuntimeError(f"{TAGS_FILE} is not a list of tag names; import the game again")
    return frozenset(names)
