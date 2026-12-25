"""The names a TyranoScript project goes by: its scripts' and its speakers'.

The app matches files by their last name only, so a script in a subfolder takes its folders into its name. A later
import must hand each script the name it had, or the lines translated under that name are orphaned.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path

from app.engines.tyranoscript.script import Token, tag_attrs, tag_name

FOLDER = "data/scenario/"
_SEPARATORS = re.compile(r"[/\\:]")  # on Windows each could reach another folder, a drive or an NTFS stream


def previous_names(record: Path) -> dict[str, str]:
    """Each script's path to the name the last import gave it. A record that is missing or odd is no previous import."""
    try:
        scripts = json.loads(record.read_bytes())["scripts"]
        if not all(isinstance(path, str) and _is_name_of(name, path) for name, path in scripts.items()):
            return {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return {}
    if len({name.casefold() for name in scripts}) != len(scripts):
        return {}
    return {path: name for name, path in scripts.items()}


def _flat(path: str) -> str:
    return _SEPARATORS.sub("_", path[len(FOLDER):])


def _is_name_of(name: str, path: str) -> bool:
    """Only a name `project_names` could have given that path: a hand-edited one could fail the import."""
    flat = _flat(path)
    numbered = rf"{re.escape(flat[:-3])}(_[0-9]{{1,4}})?{re.escape(flat[-3:])}"
    return path.startswith(FOLDER) and flat.lower().endswith(".ks") and re.fullmatch(numbered, name) is not None


def project_names(paths: Sequence[str], previous: Mapping[str, str]) -> dict[str, str]:
    """A path the last import named keeps that name. The others get theirs in the order given, and a name already
    taken, in any letter case, gets a number."""
    names = {path: previous[path] for path in paths if path in previous}
    taken = {name.casefold() for name in names.values()}
    for path in paths:
        if path in names:
            continue
        flat = _flat(path)
        name, number = flat, 1
        while name.casefold() in taken:
            number += 1
            name = f"{flat[:-3]}_{number}{flat[-3:]}"
        taken.add(name.casefold())
        names[path] = name
    return {path: names[path] for path in paths}  # in the order given: which script comes first matters


def declarations(tokens: Sequence[Token]) -> tuple[set[str], dict[str, str]]:
    """The ids `[chara_new]` declares, and the shown name of each that has one; the last declaration counts."""
    ids: set[str] = set()
    shown: dict[str, str] = {}
    for token in tokens:
        if token.kind == "tag" and tag_name(token) == "chara_new":
            attrs = tag_attrs(token)
            if "name" in attrs:
                ids.add(attrs["name"].value)
                if "jname" in attrs:
                    shown[attrs["name"].value] = attrs["jname"].value
    return ids, shown


def shared_names(declared: Sequence[tuple[set[str], dict[str, str]]]) -> dict[str, str]:
    """Each id's shown name over all scripts: of the scripts that declare an id, the first one counts."""
    shared: dict[str, str] = {}
    for _, shown in reversed(declared):
        shared.update(shown)
    return shared
