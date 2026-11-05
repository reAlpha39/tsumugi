"""Which story scenes of a Siglus dump folder the import can read: `python -m app.engines.siglus.measure <dump>`.

The part's acceptance gate (spec rule 11). It runs the import's own read path (`adapter._scene` over the folder as
`import_scripts` finds it) and only reports: it writes nothing, calls no tool and opens no database. A story scene is
a scene whose file name starts with three digits and not with `999` (`999_` and `9999_` are developer scripts);
`--all` counts every `.ss` scene the import reads instead, whatever its name. After the cause counts it prints how often
the fallbacks were needed over the readable scenes: `fallback tags` (tokens the inferred vocabulary split because the
game's `.inc` dictionary had no name for them) and `fallback speakers` (speakers the matcher's alias rule placed).
"""

import csv
import re
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from app.engines.siglus.adapter import SCENE_SUFFIX, UnclaimedRows, _by_case, _folder_files, _scene
from app.engines.siglus.inc_dict import read_inc_dictionary
from app.engines.siglus.vocabulary import Fallbacks, game_tag_names

_STORY_NAME = re.compile(r"\d{3}")
_NOT_STORY = "999"
UNCLAIMED = "unclaimed"


@dataclass(frozen=True)
class MeasureResult:
    readable: list[str]
    unreadable: dict[str, str]  # scene -> the message the import would give
    kinds: dict[str, str] = field(default_factory=dict, compare=False)  # scene -> cause kind, for the counts
    fallbacks: Fallbacks = field(default=Fallbacks(), compare=False)  # over the readable scenes


def _is_story(rel: str) -> bool:
    name = rel.rsplit("/", 1)[-1]
    return rel.lower().endswith(SCENE_SUFFIX) and _STORY_NAME.match(name) is not None and not name.startswith(_NOT_STORY)


def _kind(error: Exception) -> str:
    return UNCLAIMED if isinstance(error, UnclaimedRows) else type(error).__name__


def measure(dump: Path, *, all_scenes: bool = False) -> MeasureResult:
    found = _folder_files(dump)
    names = _by_case(found)
    readable: list[str] = []
    unreadable: dict[str, str] = {}
    kinds: dict[str, str] = {}
    scenes = [rel for rel in found if rel.lower().endswith(SCENE_SUFFIX)]  # the set `import_scripts` takes
    tags = game_tag_names(dump, scenes)  # the vocabulary of every scene, as the import reads each one
    dictionary = read_inc_dictionary(dump, found)
    fallbacks = Fallbacks()
    for rel in scenes if all_scenes else filter(_is_story, scenes):
        try:
            _, _, used = _scene(dump, rel, names, tags, dictionary)
        except (ValueError, OSError, csv.Error) as e:  # the errors `_stage_scenes` calls a scene unreadable
            unreadable[rel], kinds[rel] = str(e), _kind(e)
        else:
            readable.append(rel)
            fallbacks = Fallbacks(fallbacks.tags + used.tags, fallbacks.speakers + used.speakers)
    return MeasureResult(readable, unreadable, kinds, fallbacks)


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    every = "--all" in args
    args = [a for a in args if a != "--all"]
    if len(args) != 1:
        print("usage: python -m app.engines.siglus.measure [--all] <dump folder>")
        return 0
    result = measure(Path(args[0]), all_scenes=every)
    total = len(result.readable) + len(result.unreadable)
    if not total:
        print(f"no story scenes (a name starting with three digits, not 999) found in {args[0]}; "
              "--all counts every .ss scene")
        return 0
    for rel, cause in result.unreadable.items():
        print(f"{rel}: {cause}")
    print(f"{len(result.readable)}/{total} story scenes readable")
    for kind, count in Counter(result.kinds.values()).most_common():
        print(f"{kind}: {count}")
    print(f"fallback tags: {result.fallbacks.tags}")
    print(f"fallback speakers: {result.fallbacks.speakers}")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
