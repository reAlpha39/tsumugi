"""Kirikiri Z `.scn` text layer: a scene's entries, messages to and from KAG-style markup, and the tool wrapper.

`read` and `write` follow VNTextPatch's order and rules, so that stored translations keep their lines.
Each message is plain text with PSB control codes. `to_kag` turns it into the markup the
tag masking, QC, prompts and grid already understand (`mask` with a default ParserConfig), `from_kag` turns a
translation back.
"""

import functools
import hashlib
import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote

from app.core.config import Settings
from app.core.tools import run_tool
from app.engines.kirikiri.psb import NULL, Node, Psb, PsbError
from app.engines.kirikiri.psb import Path as PsbPath

VNTEXTPATCH = "VNTextPatch/VNTextPatch.exe"

# VNTextPatch v0.0.41 `KirikiriScnScript.ControlCodeRegex` without its ruby branch (`ruby` below).
_CODE = r"""
    \\.             # escape sequence
  | %f.*?;          # font
  | %[bise].        # bold, italic, shadow, edge on/off
  | %\d+;           # font size
  | %[BS]           # big, small font size
  | \#.*?;          # color
  | %[rCRL]         # reset, center, right, left
  | %[pdwD]\d*;     # pitch, delay, wait (percentage), delay (ms)
  | %D\$.*?;        # delay (label name)
  | \$.*?;          # eval
  | &.*?;           # image
"""

_PIECE = re.compile(
    rf"""
    (?P<ruby>\[(?P<reading>.+?)\])      # ruby text before its base character
  | (?P<br>\r\n)                        # a `\\n` in the PSB, a reflow break
  | (?P<code>
        \A[\t*;@]                       # a leading one would parse as KAG indentation, comment, label or command
      | {_CODE}
      | [\r\n]                          # a lone one would parse as a KAG line break
    )
  | (?P<bracket>\[)
    """,
    re.VERBOSE,
)
_UNSAFE_IN_ATTR = re.compile(r'[%"\]\r\n]')
_RUBY_TEXT = str.maketrans({'"': "”", "\r": None})  # the reading is display-only, and dropped on export
_KAG = re.compile(r'\[\[|\[r\]|\[scn c="([^"]*)"\]|\[ruby [^\]]*\]')
_RESTORED = {"[[": "[", "[r]": "\r\n"}
_QUOTE_SKIP = re.compile(rf"{_CODE} | \[.+?\]", re.VERBOSE)  # marks inside these are the engine's, not text
_START = r"(?<=\\n)"  # right after a row break, `\` and `n`
_QUOTES = (  # in this order: a `'` after a `"` opens, so it is decided while the `"` is still straight
    (re.compile(rf"""(?:^|(?<=[\s"])|{_START})'"""), "‘"),
    (re.compile("'"), "’"),
    (re.compile(rf"""(?:^|(?<=\s)|{_START})\""""), "“"),
    (re.compile('"'), "”"),
)
UNEXPECTED = "its scenes are not laid out as expected"


def _keep_tag(code: str) -> str:
    """`[scn c="…"]`, with what would end the tag or its quotes percent-encoded."""
    encoded = _UNSAFE_IN_ATTR.sub(lambda m: f"%{ord(m[0]):02X}", code)
    return f'[scn c="{encoded}"]'


def _piece(m: re.Match[str]) -> str:
    if m["ruby"]:
        return f'[ruby text="{m["reading"].translate(_RUBY_TEXT)}"]'
    if m["br"]:
        return "[r]"
    if m["code"]:
        return _keep_tag(m["code"])
    return "[["


def to_kag(message: str) -> str:
    return _PIECE.sub(_piece, message)


def from_kag(text: str) -> str:
    """Translated text back to a message: breaks and codes return, ruby tags go, `[[` becomes `[`."""
    return _KAG.sub(lambda m: unquote(m[1]) if m[1] is not None else _RESTORED.get(m[0], ""), text)


def to_psb(message: str) -> str:
    """A message as `insertlocal` must get it: it writes the text raw, and the PSB's own break is the two characters
    backslash and `n` (as in the game's scenes). `extractlocal` shows that as CR LF, which the game draws as a box."""
    return message.replace("\r\n", "\\n")


def entry_hash(name: str | None, message: str) -> str:
    return hashlib.sha1(json.dumps([name, message], ensure_ascii=False).encode("utf-8")).hexdigest()


class Entry(NamedTuple):
    name: str | None  # as VNTextPatch gave it: None when the line has no name
    message: str  # a `\n` of the script shown as CR LF
    name_at: PsbPath | None  # where an English name goes
    message_at: tuple[PsbPath, ...]  # the message, then its copy in `selectInfo` when it has one


def read(data: bytes) -> list[Entry]:
    """The messages, names and choices of a `.scn`; raises PsbError."""
    return _entries(Psb(data))


def fancy_quotes(text: str) -> str:
    """Straight quotes curled as VNTextPatch curled them, except that a row's start opens one too."""
    skipped = [m.span() for m in _QUOTE_SKIP.finditer(text)]

    def curl(m: re.Match[str], mark: str) -> str:
        return m[0] if any(start <= m.start() < end for start, end in skipped) else mark

    for pattern, mark in _QUOTES:
        text = pattern.sub(lambda m: curl(m, mark), text)
    return text


def write(data: bytes, texts: Mapping[int, tuple[str | None, str]]) -> bytes:
    """`data` with each numbered entry of `read` given its (speaker, message), checked against `data`."""
    source = Psb(data)
    entries = _entries(source)
    edits: dict[PsbPath, str] = {}
    for number, (speaker, message) in texts.items():
        if not 0 <= number < len(entries):
            raise PsbError(f"the script has no entry {number}")
        entry = entries[number]
        edits.update(dict.fromkeys(entry.message_at, fancy_quotes(to_psb(message))))
        if speaker is not None and entry.name_at is not None:
            edits[entry.name_at] = speaker
    result = source.write(edits)
    _check(source, Psb(result), edits)
    return result


def _check(source: Psb, written: Psb, asked: Mapping[PsbPath, str]) -> None:
    """Only the asked places differ, and each holds its text."""
    if not source.changed_paths(written) <= asked.keys():
        raise PsbError("the written script changed something else")

    @functools.cache  # many asked paths share their lists: each is decoded once
    def values(node: Node, by_name: bool):
        return written.fields(node) if by_name else written.items(node)

    for path, text in asked.items():
        node = written.root
        for step in path:
            node = values(node, isinstance(step, str))[step]
        if written.text(node) != text:
            raise PsbError("the written script does not hold its translation")


def _entries(psb: Psb) -> list[Entry]:
    """Scene by scene, its lines and then its choices."""
    root = psb.fields(psb.root)
    if root is None:
        raise PsbError(UNEXPECTED)
    entries: list[Entry] = []
    for s, scene_node in enumerate(_list(psb, root.get("scenes"))):
        scene = _fields(psb, scene_node)
        for t, line in enumerate(_list(psb, scene.get("texts"))):
            if entry := _line(psb, line, ("scenes", s, "texts", t)):
                entries.append(entry)
        info = _fields(psb, scene.get("selectInfo")).get("select")
        copies = (psb.items(info) if info else None) or []
        for c, choice in enumerate(_list(psb, scene.get("selects"))):
            copy = _fields(psb, copies[c]).get("text") if c < len(copies) else None
            if entry := _choice(psb, choice, copy, s, c):
                entries.append(entry)
    return entries


def _line(psb: Psb, node: Node, at: PsbPath) -> Entry | None:
    """A line is [name, message languages] or [name, display name, message]; None when it holds no message."""
    values = psb.items(node)
    if values is None:
        return None
    if len(values) < 2 or (len(values) < 3 and psb.items(values[1]) is None):
        raise PsbError(UNEXPECTED)
    real = psb.text(values[0])
    name: str | None = None
    name_at: PsbPath | None = None
    if psb.items(values[1]) is not None:
        message, message_at = values[1], at + (1,)
    else:
        name, name_at = psb.text(values[1]), at + (1,)
        if name is None and real != "＠":
            name = real  # an English name goes into the empty display name
        elif name is None:
            name_at = None
        message, message_at = values[2], at + (2,)
    languages = psb.items(message)
    own = psb.items(languages[0]) if languages else None
    if own is not None and len(own) >= 2:  # the language's own name and message take over
        name = psb.text(own[0])
        name_at = None if name is None else message_at + (0, 0)
        message, message_at = own[1], message_at + (0, 1)
    japanese = psb.text(message)
    if japanese is None:
        return None
    if not real:
        name, name_at = None, None
    elif name is None:
        name, name_at = real, at + (0,)
    return Entry(None if name is None else _shown(name), _shown(japanese), name_at, (message_at,))


def _choice(psb: Psb, node: Node, copy: Node | None, scene: int, number: int) -> Entry | None:
    """A choice's first language, or else its own text; `copy` is `selectInfo`'s text at the same position."""
    fields = _fields(psb, node)
    at: PsbPath = ("scenes", scene, "selects", number)
    languages = fields.get("language")
    first = (psb.items(languages) if languages else None) or []
    text = _fields(psb, first[0]).get("text") if first else None
    text_at = at + ("language", 0, "text")
    if text is None or psb.text(text) is None:
        text, text_at = fields.get("text"), at + ("text",)
    japanese = None if text is None else psb.text(text)
    if japanese is None:
        return None
    message_at = (text_at,)
    if copy is not None and psb.text(copy) == japanese:
        message_at += (("scenes", scene, "selectInfo", "select", number, "text"),)
    return Entry(None, _shown(japanese), None, message_at)


def _list(psb: Psb, node: Node | None) -> list[Node]:
    """A list's values; none when there is no list at all, PsbError when something else stands there."""
    if node is None or psb.data[node.at] == NULL:
        return []
    items = psb.items(node)
    if items is None:
        raise PsbError(UNEXPECTED)
    return items


def _fields(psb: Psb, node: Node | None) -> dict[str, Node]:
    """A dictionary's values; none for anything else."""
    return (psb.fields(node) if node else None) or {}


def _shown(text: str) -> str:
    return text.replace("\\n", "\r\n")


def extract(settings: Settings, scn_dir: Path, json_dir: Path) -> None:
    json_dir.mkdir(parents=True, exist_ok=True)  # VNTextPatch fails if its output folder is missing
    run_tool(settings, VNTEXTPATCH, ["extractlocal", str(scn_dir), str(json_dir)])


def insert(settings: Settings, scn_dir: Path, json_dir: Path, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    run_tool(settings, VNTEXTPATCH, ["insertlocal", str(scn_dir), str(json_dir), str(out_dir)])
