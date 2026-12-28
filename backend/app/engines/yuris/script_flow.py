"""Which scripts of a Yu-ris game lead to which. Its scripts name labels, and `ysl.ybn` says in which script a label is."""

import re
import struct
from collections import defaultdict
from collections.abc import Collection
from pathlib import Path

from app.engines.yuris import script as ybn
from app.engines.yuris.script_names import engine_file
from app.engines.yuris.ypf import YpfFormatError
from app.story_flow import Flow, played

_LABELS = "ysl.ybn"
_HEADER = struct.Struct("<4sII256I")  # the last part is an index by hash
_LABEL = struct.Struct("<IIHH")  # hash, command, script, unknown
_CAME_BACK = "_es.lbl."  # how the label a played scene comes back to begins, right behind the jump to that scene

type _Labels = dict[str, tuple[int, int]]  # {name: (script number, command)}


def read_flow(source: Path, scripts: dict[int, str]) -> dict[int, list[int]]:
    """The scripts each script leads to, for scripts given as {id: path below `source`}; nothing when the game's
    archives cannot be read. A script that cannot be read has none."""
    try:
        labels = _read_labels(engine_file(source, _LABELS))
        commands = ybn.command_names(next(source.rglob("ysc.ybn")).read_bytes())
    except (OSError, ValueError, KeyError, TypeError, struct.error, StopIteration, YpfFormatError):
        return {}
    by_number = {int(re.search(r"\d+", Path(path).stem)[0]): script for script, path in scripts.items()}
    read = {}
    for number, script in by_number.items():
        try:
            read[number] = ybn.read((source / scripts[script]).read_bytes(), commands)
        except (OSError, ybn.ScriptError):
            continue
    used = {_label(script, attr) for script in read.values() for attr in range(len(script.attrs))} & labels.keys()
    scenes = {number for number, script in read.items() if any(c.name == "WORD" for c in script.commands)}
    links: dict[int, dict[int, None]] = defaultdict(dict)
    for number, script in read.items():
        here = {command: name for name, (owner, command) in labels.items() if owner == number}
        starts = sorted({0, *(command for command, name in here.items() if name in used)})
        for one, other in played(_flow(number, script, labels, here, read.keys(), scenes), starts):
            if other != number:
                links[by_number[number if one is None else one]][by_number[other]] = None
    return {script: list(others) for script, others in links.items()}


def _read_labels(data: bytes) -> _Labels:
    magic, _, count, *_ = _HEADER.unpack_from(data)
    if magic != b"YSLB":
        raise ValueError("not a label list")
    labels, at = {}, _HEADER.size
    for _ in range(count):
        size = data[at]
        name = data[at + 1:at + 1 + size].decode("cp932", "replace").lower()
        _, command, script, _ = _LABEL.unpack_from(data, at + 1 + size)
        labels[name] = script, command
        at += 1 + size + _LABEL.size
    return labels


def _label(script: ybn.Script, attr: int) -> str:
    """The label a value names, if it is fixed text."""
    value = script.attrs[attr].value
    return ((ybn.constant_text(value) or "") if value else "").strip().removeprefix("#").lower()


def _flow(number: int, script: ybn.Script, labels: _Labels, here: dict[int, str], all_: Collection[int],
          scenes: Collection[int]) -> Flow[int]:
    behind = _branches(script)
    then: list[list[int]] = []
    plays: dict[int, list[int]] = {}
    chooses = set()
    for i, (name, attrs) in enumerate(script.commands):
        branch, end = behind.get(i, (i + 1, i + 1))
        next_ = [i + 1]
        if name in ("GO", "GOSUB", "LET"):
            named = [labels[label] for attr in (attrs if name == "LET" else attrs[:1])
                     if (label := _label(script, attr)) in labels]
            # A call plays a scene, or it is one of the many to the engine's own scripts, which show no text.
            others = [owner for owner, _ in named if owner != number and owner in (scenes if name == "GOSUB" else all_)]
            if others:
                plays[i] = others
            if name == "LET":
                chooses.add(i)
            elif name == "GO" and not here.get(i + 1, "").startswith(_CAME_BACK):
                next_ = [command for owner, command in named if owner == number]
        elif name in ("RETURN", "END"):
            next_ = []
        elif name == "IFBLEND":
            next_ = [end]
        elif name == "IF" or name == "ELSE" and len(attrs) > 1:
            next_ = [i + 1, branch]
        then.append(next_)
    return Flow(then, plays, chooses)


def _branches(script: ybn.Script) -> dict[int, tuple[int, int]]:
    """{an IF, ELSE or IFBLEND: (the next branch or the end, the end)}"""
    found: dict[int, tuple[int, int]] = {}
    open_: list[list[int]] = []
    for i, command in enumerate(script.commands):
        if command.name == "IF":
            open_.append([i])
        elif command.name in ("ELSE", "IFBLEND") and open_:
            open_[-1].append(i)
        elif command.name == "IFEND" and open_:
            marks = open_.pop()
            for mark in marks:
                found[mark] = next((m for m in marks if m > mark and script.commands[m].name == "ELSE"), i), i
    return found
