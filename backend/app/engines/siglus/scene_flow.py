"""Which scenes of a Siglus game are played after which, read from its `.ss` sources.

`farcall("a01")` plays a scene and comes back, `jump("a01")` does not. A game can keep its whole story in one scene that
only plays the others. It has no text, so it is no script of the project, but the extraction leaves it beside them."""

import re
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

from app.importer import _file_key
from app.story_flow import Flow, played

_COMMENT = re.compile(r'("[^"\n]*")|(?://|;)[^\n]*|/\*.*?\*/', re.S)
_INC = re.compile(r"^[ \t]*#inc_start\b(.*?)^[ \t]*#inc_end\b", re.S | re.M | re.I)
_MACRO = re.compile(r"^[ \t]*#(?:define|macro)[ \t]+@([^\s(]+)(.*?)(?=^[ \t]*#|\Z)", re.S | re.M | re.I)
_PLAYS = re.compile(r"\b(?:farcall|jump)\s*\(", re.I)
_ENTERS = re.compile(r'\b(?:farcall|jump)\s*\(\s*"?(\w+)"?\s*,\s*(\d+)', re.I)  # `jump("a01", 10)` starts at `#z10`
_STEP = re.compile(
    r"\b(?P<go>goto|gosub)\s*#(?P<to>\w+)"
    r"|\b(?P<play>farcall|jump)\s*\(\s*(?P<scene>\"[^\"\n]*\"|\w*)"
    r"|(?P<text>\"[^\"\n]*\")|#(?P<label>\w+)|@(?P<macro>[^\s(){}\"#,=<>!+*/-]+)"
    r"|\b(?P<word>if|elseif|else|switch|case|while|for|command|return\w*)\b|(?P<open>\{)|(?P<close>\})", re.I)
_MAX_DEPTH = 3  # a macro in a macro in a macro


def read_flow(source: Path, scripts: dict[int, str]) -> dict[int, list[int]]:
    """{scene: the scenes played right after it}, for scripts given as {id: path below `source`}."""
    scenes = {_file_key(path).split(".")[0]: script for script, path in scripts.items()}
    texts = {path: _COMMENT.sub(lambda m: m[1] or " ", path.read_bytes().decode("cp932", "replace"))
             for path in sorted(source.rglob("*")) if path.suffix.lower() in (".ss", ".inc")}
    entries: dict[str, set[int]] = defaultdict(set)  # {scene: the labels other scenes play it from}
    for text in texts.values():
        for call in _ENTERS.finditer(text):
            entries[call[1].lower()].add(int(call[2]))
    macros = {m[1].lower(): m[2] for text in texts.values() for m in _MACRO.finditer(text) if _PLAYS.search(m[2])}
    links: dict[int, dict[int, None]] = defaultdict(dict)
    for path, text in texts.items():
        if path.suffix.lower() != ".ss" or not _PLAYS.search(text):
            continue
        here = scenes.get(path.stem.lower())
        steps = list(_steps(_INC.sub("", text), macros))
        labels = {m["label"].lower(): i for i, m in enumerate(steps) if m["label"]}
        numbered = {int(label[1:]): i for label, i in labels.items() if re.fullmatch(r"z\d+", label)}
        entered = {i for number, i in numbered.items() if number in entries[path.stem.lower()]}
        for one, other in played(_flow(steps, labels, scenes, entered), sorted({0, *numbered.values()})):
            before = here if one is None else one
            if before is not None and before != other:
                links[before][other] = None
    return {script: list(others) for script, others in links.items()}


def _steps(text: str, macros: dict[str, str], depth: int = 0) -> Iterator[re.Match[str]]:
    for step in _STEP.finditer(text):
        body = macros.get((step["macro"] or "").lower())
        if body is None or depth == _MAX_DEPTH:
            yield step
        else:
            yield from _steps(body, macros, depth + 1)


def _flow(steps: list[re.Match[str]], labels: dict[str, int], scenes: dict[str, int], entered: set[int]) -> Flow[int]:
    then = [[i + 1] for i in range(len(steps))]
    plays: dict[int, list[int]] = {}
    computed = []
    for i, step in enumerate(steps):
        word = (step["word"] or "").lower()
        if step["go"]:
            to = [labels[step["to"].lower()]] if step["to"].lower() in labels else []
            then[i] = to if step["go"].lower() == "goto" else [i + 1, *to]
        elif step["play"]:
            scene = step["scene"].strip('"').lower()
            if scene in scenes:
                plays[i] = [scenes[scene]]
            if step["play"].lower() == "jump":
                then[i] = []
                if scene == "get_scene_name":  # this scene again, at a label worked out in the game
                    computed.append(i)
        elif word.startswith("return") or word == "command":  # behind `command` is a function, which is only called
            then[i] = []
    _add_blocks(steps, then)
    led_to = {to for others in then for to in others}
    for i in computed:
        then[i] = [at for at in labels.values() if at not in led_to and at not in entered]
    return Flow(then, plays, ())


def _add_blocks(steps: list[re.Match[str]], then: list[list[int]]) -> None:
    """The ways past a block in braces: what is behind it when its condition fails, and past the other branches when
    it ran."""
    words = [(step["word"] or "").lower() for step in steps]
    open_: list[int] = []
    close: dict[int, int] = {}
    cases: dict[int, list[int]] = defaultdict(list)
    for i, step in enumerate(steps):
        if step["open"]:
            open_.append(i)
        elif step["close"] and open_:
            close[open_.pop()] = i
        elif words[i] == "case" and open_:
            cases[open_[-1]].append(i)
    for at, end in close.items():
        head = next((i for i in range(at - 1, -1, -1) if words[i] or steps[i]["open"] or steps[i]["close"]), None)
        if head is None or words[head] not in ("if", "elseif", "while", "for", "else"):
            continue
        if words[head] != "else":
            then[head] = [head + 1, end + 1]
        if words[head] in ("if", "elseif"):
            behind = end + 1
            while behind < len(steps) and words[behind] in ("elseif", "else"):
                block = next((i for i in range(behind, len(steps)) if steps[i]["open"]), None)
                if block not in close:
                    break
                behind = close[block] + 1
            then[end] = [behind]
    for at, found in cases.items():
        if at in close:
            for one, other in zip(found, [*found[1:], close[at]]):
                then[one] = [one + 1, other]
                if other - 1 != one and then[other - 1] == [other]:
                    then[other - 1] = [close[at]]
