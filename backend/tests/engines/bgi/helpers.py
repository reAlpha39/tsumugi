"""Shared by the BGI extraction tests: the fixture scripts, and a game folder the fake GARbro can list."""

import json
import struct
from pathlib import Path

from app.engines.bgi.adapter import BGI_MAGIC

FIXTURES = Path(__file__).parents[2] / "fixtures/bgi"
FAKE_GARBRO = Path(__file__).parents[2] / "fake_garbro.py"

SCENE_A = (FIXTURES / "scene_a.bgi").read_bytes()
SCENE_B = (FIXTURES / "scene_b.bgi").read_bytes()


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


EMPTY_SCRIPT = bgi_script()  # no strings
BROKEN_SCRIPT = bgi_script((0x7FFF,))  # an opcode the table does not have


def font_call(n: int) -> tuple:
    """The seven ops of a recognised `_Font(n)` call."""
    return ((0x0000, n), (0x0000, 0), (0x0000, 0), (0x0000, 1), (0x0021,), (0x0003, "_Font"), (0x001C,))


END = (0xF4,)
SIZE = 8  # bytes of an op with an operand; one without takes 4


def play(name: str) -> tuple:
    """Runs a script and comes back."""
    return push(name), (0xF0,)


def leave_if(name: str, at: int) -> tuple:
    """Leaves for a script when a flag is set. `at`: where in the code this begins."""
    behind = at + 2 * SIZE + SIZE + 4
    return (0x01, behind), (0x19, 0), push(name), (0xD0,)
