"""Exercise the actual Windows reader with an AdvHD 2.x opcode 0x30 script."""

import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from app.engines.advhd.reader import set_reader


@pytest.mark.skipif(sys.platform != "win32", reason="the bundled VNTextPatch runs on Windows")
def test_opcode_30_keeps_following_message_readable(tmp_path):
    tool = tmp_path / "tool"
    shutil.copytree(Path(__file__).parents[4] / "tools" / "VNTextPatch", tool)
    set_reader(tool / "VNTextPatch.exe.config", "utf16-3")
    scripts, output = tmp_path / "scripts", tmp_path / "output"
    scripts.mkdir()
    output.mkdir()
    wide = lambda s: s.encode("utf-16le") + b"\0\0"
    data = b"\x30" + wide("se01") + struct.pack("<f", 0.5)
    data += b"\x14" + struct.pack("<i", 0) + wide("") + wide("こんにちは") + b"\0" + b"\0" * 8
    (scripts / "scene.ws2").write_bytes(data)
    subprocess.run([str(tool / "VNTextPatch.exe"), "extractlocal", str(scripts), str(output)], check=True,
                   capture_output=True)
    entries = json.loads((output / "scene.json").read_text(encoding="utf-8-sig"))
    assert [entry["message"] for entry in entries] == ["こんにちは"]
