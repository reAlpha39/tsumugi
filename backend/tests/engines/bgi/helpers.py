"""Shared by the BGI extraction tests: the fixture scripts, and a game folder the fake GARbro can list."""

import json
import struct
from pathlib import Path

from app.engines.bgi.adapter import BGI_MAGIC

FIXTURES = Path(__file__).parents[2] / "fixtures/bgi"
FAKE_GARBRO = Path(__file__).parents[2] / "fake_garbro.py"
FAKE_VNTEXTPATCH = Path(__file__).parents[2] / "fake_bgi_vntextpatch.py"

SCENE_A = (FIXTURES / "scene_a.bgi").read_bytes()
SCENE_B = (FIXTURES / "scene_b.bgi").read_bytes()
SCRIPT_MAGIC = b"BurikoCompiledScript"
EMPTY_SCRIPT = SCRIPT_MAGIC + b"EMPTY"  # the fake reads this and finds no strings
BROKEN_SCRIPT = SCRIPT_MAGIC + b"CRASH"  # the fake reports the disassembler crash the real tool reports
# `read_one` renames its copy to `script.bgi`, so a call is identified by what it was given.
BYTES = {SCENE_A: "scene_a", SCENE_B: "scene_b", EMPTY_SCRIPT: "empty", BROKEN_SCRIPT: "broken"}


def bgi_game(tmp_path: Path, tools, archives: dict[str, dict[str, bytes | dict]]) -> Path:
    """A game folder holding one BURIKO ARC20 archive per name, and the entries the fake GARbro reports for it."""
    game = tmp_path / "game"
    game.mkdir(exist_ok=True)
    (game / "game.exe").write_bytes(b"MZ")  # an .exe beside an archive is what makes the folder detect as BGI
    plan = {}
    for name, entries in archives.items():
        (game / name).write_bytes(BGI_MAGIC + b"\x00" * 8)
        plan[name] = {"entries": {e: d if isinstance(d, dict) else list(d) for e, d in entries.items()}}
    tools.plan.write_text(json.dumps(plan))
    return game


SAY = (0x0140,)


def push(text: str) -> tuple:
    return (0x0003, text)


def bgi_script(*ops: tuple) -> bytes:
    """A version 1 script from `(opcode,)` / `(opcode, operand)` ops, then `0x001B` and the string pool.

    A str operand (cp932) goes into the pool and its address is written; an int operand is written as is.
    """
    code, pool, fixups = bytearray(), bytearray(), []
    for op in ops:
        code += struct.pack("<i", op[0])
        if len(op) == 1:
            continue
        if isinstance(op[1], str):
            fixups.append((len(code), len(pool)))
            pool += op[1].encode("cp932") + b"\0"
            code += b"\0\0\0\0"
        else:
            code += struct.pack("<i", op[1])
    code += struct.pack("<i", 0x001B)
    for at, address in fixups:
        struct.pack_into("<i", code, at, len(code) + address)
    return b"BurikoCompiledScriptVer1.00\0" + struct.pack("<ii", 8, 0) + bytes(code) + bytes(pool)


def font_call(n: int) -> tuple:
    """The seven ops of a recognised `_Font(n)` call."""
    return ((0x0000, n), (0x0000, 0), (0x0000, 0), (0x0000, 1), (0x0021,), (0x0003, "_Font"), (0x001C,))
