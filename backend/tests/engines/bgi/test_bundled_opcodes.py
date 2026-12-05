"""Exercise the actual Windows reader with the BGI opcodes 0x017B, 0x020D and 0x04B8.

ONE NIGHT AFTER's `setup` and click-scene scripts use them; without the table entries `extractlocal` prints
"The given key was not present in the dictionary." and writes no JSON, so the whole script goes untranslated.

The script below places the three opcodes with no operands, which is the reading the table ships with (inferred from
one night after's own scripts, see tools/README.md). So this pins "the tool no longer throws on a script holding them",
not their operand counts: it would still pass if an opcode needed operands, as long as the bytes after it read as a
message.
"""

import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

MAGIC = b"BurikoCompiledScriptVer1.00\0"
NAME, MESSAGE = "なな", "こんにちは"


def script() -> bytes:
    """A version 1 script: magic, a header the reader only measures, the code, then the string pool.

    String operands hold an address relative to the start of the code, which is where the pool sits.
    """
    code = bytearray(struct.pack("<iii", 0x017B, 0x020D, 0x04B8))  # the three opcodes, no operands
    name_operand = len(code) + 4
    code += struct.pack("<ii", 0x0003, 0)  # push string address (name), filled in below
    message_operand = len(code) + 4
    code += struct.pack("<ii", 0x0003, 0)  # push string address (message), filled in below
    code += struct.pack("<ii", 0x0140, 0x00F4)  # message, then the terminator
    pool = len(code)  # addresses are relative to the start of the code, where the pool sits
    struct.pack_into("<i", code, name_operand, pool)
    struct.pack_into("<i", code, message_operand, pool + len(NAME.encode("cp932")) + 1)
    strings = NAME.encode("cp932") + b"\0" + MESSAGE.encode("cp932") + b"\0"
    return MAGIC + struct.pack("<i", 8) + struct.pack("<i", 0) + bytes(code) + strings


@pytest.mark.skipif(sys.platform != "win32", reason="the bundled VNTextPatch runs on Windows")
def test_the_opcodes_keep_the_following_message_readable(tmp_path):
    tool = tmp_path / "tool"
    shutil.copytree(Path(__file__).parents[4] / "tools" / "VNTextPatch", tool)
    scripts, output = tmp_path / "scripts", tmp_path / "output"
    scripts.mkdir()
    output.mkdir()
    (scripts / "scene.bgi").write_bytes(script())

    subprocess.run([str(tool / "VNTextPatch.exe"), "extractlocal", str(scripts), str(output)], check=True,
                   capture_output=True)

    entries = json.loads((output / "scene.json").read_text(encoding="utf-8-sig"))
    assert entries == [{"name": NAME, "message": MESSAGE}]
