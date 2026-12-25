"""`tools/bgi_opcodes.py`: the walk over BGI scripts and the opcode table it reports against."""

import importlib.util
import struct
from pathlib import Path

TOOL = Path(__file__).resolve().parents[2] / "tools" / "bgi_opcodes.py"
_spec = importlib.util.spec_from_file_location("bgi_opcodes", TOOL)
bgi_opcodes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bgi_opcodes)

MAGIC = b"BurikoCompiledScriptVer1.00\0"
TEMPLATES = {0x0000: "i", 0x0020: "", 0x0003: "m", 0x00F4: ""}


def script(opcode: int = 0x0020) -> bytes:
    """A version 1 script: magic, a header the reader only measures, the code, then the string pool.

    `opcode` is put in front of a message push, so a table without it fails on that opcode.
    """
    code = bytearray(struct.pack("<i", opcode))
    code += struct.pack("<ii", 0x0003, 0)  # name, filled in below
    code += struct.pack("<ii", 0x0003, 0)  # message
    code += struct.pack("<ii", 0x0140, 0x00F4)  # message, then the terminator
    pool = len(code)  # string addresses are relative to the start of the code
    struct.pack_into("<i", code, 8, pool)
    struct.pack_into("<i", code, 16, pool + len("なな".encode("cp932")) + 1)
    strings = "なな".encode("cp932") + b"\0" + "こんにちは".encode("cp932") + b"\0"
    return MAGIC + struct.pack("<i", 8) + struct.pack("<i", 0) + bytes(code) + strings


def test_a_script_of_known_opcodes_walks_clean():
    result = bgi_opcodes.walk(script(), TEMPLATES)
    assert (result["status"], result["code_length"]) == ("clean", 28)
    assert result["jumps"] == [] and result["strings"] == [28, 33]


def test_an_opcode_the_table_lacks_is_reported_with_its_offset():
    result = bgi_opcodes.walk(script(0x017B), TEMPLATES)
    assert (result["status"], result["opcode"], result["offset"]) == ("unknown", 0x017B, 0)


def test_a_file_that_is_not_a_script_is_refused_not_walked():
    assert bgi_opcodes.walk(b"MZ\x90\x00not a script at all", TEMPLATES)["status"] == "not a script"
    assert bgi_opcodes.walk(MAGIC, TEMPLATES)["status"] == "truncated"


def test_solve_offers_the_shape_that_walks_clean():
    found, stopped_at = bgi_opcodes.solve(script(0x017B), TEMPLATES, 0x017B)
    assert found[0] == ""


def test_the_committed_table_holds_every_opcode_we_patched():
    """`backend/app/engines/bgi/opcodes_table.json` is what the server reads and writes BGI scripts with, so an opcode
    dropped from it makes every script that uses it unreadable."""
    table = bgi_opcodes.load_snapshot()
    for opcode in (0x0462, 0x0463, 0x0464, 0x0468, 0x0469, 0x04B0,  # 2026-11-01, Happy Weekend and Triple Pairing
                   0x017B, 0x020D, 0x04B8):                          # 2026-12-05, ONE NIGHT AFTER
        assert table[opcode] == "", hex(opcode)
    assert table[0x0003] == "m" and table[0x0140] == "" and len(table) > 500
