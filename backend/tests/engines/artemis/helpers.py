"""Shared by the Artemis tests: a game folder the adapter detects, and the invented `.ast` format the fake VNTextPatch
reads and writes.

The `.ast` here is not a copy of a real script: `render` writes the smallest file the shape needs, so no test holds
text from a game. A message's speaker is a name table — `name={"a"}` for one slot and `name={"a","b"}` for two, the
shape the real source files use. `render_written` writes the shape the real `insertlocal` writes instead, which is
reformatted and indented: that is the shape the export's name edit has to match, so the fakes must produce it.
"""

import json
import re
from pathlib import Path

EXE = b"MZ"
FAKE_GARBRO = Path(__file__).parents[2] / "fake_garbro.py"
FAKE_VNTEXTPATCH = Path(__file__).parents[2] / "fake_artemis_vntextpatch.py"

ASTVER = "astver = 2.0"
_QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"')
# A name table line in either shape: the source's `name={"a"},` or the written `    name = {"a", "b"},`.
_NAME_LINE = re.compile(r"^[ \t]*name[ \t]*=[ \t]*(.*)$")

# Invented scenes: a narration with a break, a one-slot speaker, a two-slot speaker, ruby, and a font-size tag.
SCENE_A = [
    {"message": "屋上は風が強かった。\r\n遠くでチャイムが鳴っている。"},
    {"name": "鈴芽", "message": "「もう帰るの？」"},
    {"names": ["鈴芽", "幼い鈴芽"], "message": "「ねえ、待ってよ」"},
    {"message": '[txruby text="すずめ"]鈴芽[txruby]は振り向いた。'},
]
SCENE_B = [
    {"name": "玲那", "message": '[exfont size="f4"]「静かにして」[exfont]'},
    {"message": "廊下はしんとしていた。"},
]


def artemis_game(
    folder: Path,
    *,
    archive: str = "game.pfs",
    magic: bytes = b"pf8",
    sub: str = "",
    archives: dict[str, dict[str, bytes | dict]] | None = None,
    plan: Path | None = None,
) -> Path:
    """A folder holding `game.exe` and `sub/archive` starting with `magic`; returns `folder`.

    With `archives`, one `.pfs` per name is written at `folder` and `plan` (the fake GARbro's plan file) names the
    entries it reports for each, exactly as `bgi.helpers.bgi_game` does. A plan value is either the entry bytes or a
    dict the fake acts on (`{"missing": True}`, `{"symlink": target}`).
    """
    (folder / sub).mkdir(parents=True, exist_ok=True)
    (folder / "game.exe").write_bytes(EXE)
    if archives is None:
        (folder / sub / archive).write_bytes(magic + b"\x00" * 8)
        return folder
    assert plan is not None, "a game built from archives needs the fake GARbro's plan file"
    planned: dict[str, object] = {}
    for name, entries in archives.items():
        (folder / name).write_bytes(magic + b"\x00" * 8)
        planned[name] = {"entries": {e: d if isinstance(d, dict) else list(d) for e, d in entries.items()}}
    plan.write_text(json.dumps(planned))
    return folder


_TAG = re.compile(r"(\[(?:exfont|txruby)(?: [^\]]*)?\])")
_ARGUMENT = re.compile(r'\w+=(?:"[^"]*"|-?\d+(?:\.\d+)?)')


def ast_bytes(entries: list[dict], *, newline: str = "\r\n", end_break: bool = True) -> bytes:
    """Sidecar entries as the real `.ast` layout writes them, one `block_%05d` per entry; `ast_bytes([])` is a stub."""
    lines = ["astver = 2.0", 'astname = "ast"', "ast = {"]
    for number, entry in enumerate(entries):
        lines += [f"block_{number:05d}={{", '{"text"},', "text={", "ja={", "{"]
        names = entry["names"] if "names" in entry else ([entry["name"]] if "name" in entry else [])
        if names:
            lines.append("name={" + ",".join(map(_lua, names)) + "},")
        lines += _ast_pieces(entry["message"], end_break)
        lines += ["},", "},", "},", "},"]
    if not entries:
        lines += ["block_00000={", '{"text"},', "},"]
    lines += ["label = {", 'top={block="block_00000",label=1},', "},", "}", ""]
    return newline.join(lines).encode("utf-8")


def _ast_pieces(message: str, end_break: bool) -> list[str]:
    """The message's strings and commands, one a line, with `{"rt2"}` between its rows and after the last."""
    lines: list[str] = []
    for row in message.split("\r\n"):
        for at, part in enumerate(_TAG.split(row)):
            if at % 2:  # `[cmd key="v"]` becomes `{"cmd",key="v"}`
                command, _, rest = part[1:-1].partition(" ")
                lines.append("{" + _lua(command) + "".join(f",{a}" for a in _ARGUMENT.findall(rest)) + "},")
            elif part:
                lines.append(_lua(part) + ",")
        lines.append('{"rt2"},')
    return lines if end_break else lines[:-1]


def _lua(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render(entries: list[dict]) -> bytes:
    """The invented `.ast` for these entries, UTF-8; `render([])` is a stub, which VNTextPatch reads as no text."""
    lines = [f"{ASTVER}\r\n"]
    for entry in entries:
        names = entry["names"] if "names" in entry else ([entry["name"]] if "name" in entry else [])
        lines.append("{\r\n")
        if names:
            lines.append("name={" + ",".join(json.dumps(n, ensure_ascii=False) for n in names) + "},\r\n")
        lines.append(f"msg={json.dumps(entry['message'], ensure_ascii=False)}\r\n")
        lines.append("}\r\n")
    return "".join(lines).encode("utf-8")


def render_written(entries: list[dict]) -> bytes:
    """`render`'s entries as the real `insertlocal` writes them: an indented name table, a space around `=` and after
each comma (`    name = {"a", "b"},`). Measured on the bundled VNTextPatch; `parse` reads both shapes.
    """
    lines = [f"{ASTVER}\r\n"]
    for entry in entries:
        names = entry["names"] if "names" in entry else ([entry["name"]] if "name" in entry else [])
        lines.append("{\r\n")
        if names:
            lines.append("    name = {" + ", ".join(json.dumps(n, ensure_ascii=False) for n in names) + "},\r\n")
        lines.append(f"msg={json.dumps(entry['message'], ensure_ascii=False)}\r\n")
        lines.append("}\r\n")
    return "".join(lines).encode("utf-8")


def parse(data: bytes) -> list[dict] | None:
    """`render`'s inverse: `name` for one slot, `names` for two; None for anything that is not this format."""
    try:
        lines = data.decode("utf-8").split("\r\n")
    except UnicodeDecodeError:
        return None
    if not lines or lines[0] != ASTVER:
        return None
    entries: list[dict] = []
    entry: dict | None = None
    for line in lines[1:]:
        if not line:
            continue
        if line == "{":
            if entry is not None:
                return None
            entry = {}
        elif line == "}":
            if entry is None or "message" not in entry:
                return None
            entries.append(entry)
            entry = None
        elif entry is None or "message" in entry:
            return None
        elif (name_line := _NAME_LINE.match(line)):
            if "name" in entry or "names" in entry:
                return None
            names = _names(name_line.group(1))
            if names is None:
                return None
            if len(names) == 1:
                entry["name"] = names[0]
            else:
                entry["names"] = names
        elif line.startswith("msg="):
            try:
                message = json.loads(line[len("msg="):])
            except json.JSONDecodeError:
                return None
            if not isinstance(message, str):
                return None
            entry["message"] = message
        else:
            return None
    if entry is not None:
        return None
    return entries


def _names(text: str) -> list[str] | None:
    """The names in `{"a"},` or `{"a","b"},`; None when the line is anything else.

    The names come from the quoted spans, not from splitting on `,`: a name may hold a comma once the export writes
    English into the second slot (`"Suzume, the elder"`). Any number of slots is read, so a test can hand the export
    a source the game's name box cannot show and see it refused rather than silently cut down to two.
    """
    text = text.rstrip(" \t")
    if not (text.startswith("{") and text.endswith("},")):
        return None
    inner = text[1:-2]
    names, at = [], 0
    for match in _QUOTED.finditer(inner):
        between = inner[at:match.start()]
        # only commas between the names, and the written shape puts a space after each one
        if between.strip(" \t") != ("" if at == 0 else ","):
            return None
        at = match.end()
        try:
            name = json.loads(match.group())
        except json.JSONDecodeError:
            return None
        if not isinstance(name, str):
            return None
        names.append(name)
    if inner[at:].strip(" \t"):
        return None
    return names if len(names) >= 1 else None
