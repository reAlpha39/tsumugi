"""The real VNTextPatch writes a longer string and a lowered `_Font` operand into a script.

The export lowers a font by writing the call's operand into the staged script before `insertlocal`, which is only sound
if `insertlocal` copies the code section as it finds it and patches string operands alone. This pins that on the
bundled DLL.
"""

import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from app.engines.bgi.fonts import MAGIC, read_fonts

from .helpers import bgi_script, font_call

JAPANESE, ENGLISH, LOWERED = "こんにちは", "Hello there, this is a much longer English line than the Japanese one.", 50


def code_start(data: bytes) -> int:
    return len(MAGIC) + struct.unpack_from("<i", data, len(MAGIC))[0]


# `font_call` is 7 ops (four 8-byte pushes, 0x0021, a push of "_Font", 0x001C), then the message's push: the two string
# operands sit at these offsets from the start of the code.
STRING_OPERANDS = (4 * 8 + 4 + 4, 4 * 8 + 4 + 8 + 4 + 4)


@pytest.mark.skipif(sys.platform != "win32", reason="the bundled VNTextPatch runs on Windows")
def test_insertlocal_keeps_the_code_and_a_lowered_font_operand(tmp_path):
    tool = tmp_path / "tool"
    shutil.copytree(Path(__file__).parents[4] / "tools" / "VNTextPatch", tool)
    scripts, extracted, edited, output = (tmp_path / n for n in ("scripts", "extracted", "edited", "output"))
    for folder in (scripts, extracted, edited, output):
        folder.mkdir()
    data = bgi_script(*font_call(65), (0x0003, JAPANESE), (0x0140,))
    (scripts / "scene.bgi").write_bytes(data)
    exe = str(tool / "VNTextPatch.exe")
    subprocess.run([exe, "extractlocal", str(scripts), str(extracted)], check=True, capture_output=True)
    entries = json.loads((extracted / "scene.json").read_text(encoding="utf-8-sig"))
    assert entries == [{"message": JAPANESE}]
    offset = read_fonts(data, 1).calls[0].offset
    (edited / "scene.json").write_text(json.dumps([{"message": ENGLISH}]), encoding="utf-8")
    lowered = bytearray(data)
    struct.pack_into("<i", lowered, offset, LOWERED)
    (scripts / "scene.bgi").write_bytes(bytes(lowered))

    subprocess.run([exe, "insertlocal", str(scripts), str(edited), str(output)], check=True, capture_output=True)

    written = (output / "scene.bgi").read_bytes()
    assert struct.unpack_from("<i", written, offset) == (LOWERED,)
    start = code_start(data)
    skip = {start + at + i for at in STRING_OPERANDS for i in range(4)}  # string addresses move with the longer text
    end = len(data) - len(b"_Font\0" + JAPANESE.encode("cp932") + b"\0")  # the code, not the string pool
    kept = [i for i in range(start, end) if i not in skip]
    assert [written[i] for i in kept] == [lowered[i] for i in kept]
    again = tmp_path / "again"
    again.mkdir()
    (again / "scene.bgi").write_bytes(written)
    back = tmp_path / "back"
    back.mkdir()
    subprocess.run([exe, "extractlocal", str(again), str(back)], check=True, capture_output=True)
    assert json.loads((back / "scene.json").read_text(encoding="utf-8-sig")) == [{"message": ENGLISH}]
