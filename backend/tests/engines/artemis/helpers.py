"""Shared by the Artemis tests: a game folder the adapter detects, and invented `.ast` scripts in the real layout.

No test holds text from a game. A message's speaker is a name table: `name={"a"}` for one slot and `name={"a","b"}`
for two, the shape the real source files use.
"""

import json
import re
from pathlib import Path

EXE = b"MZ"
FAKE_GARBRO = Path(__file__).parents[2] / "fake_garbro.py"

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
