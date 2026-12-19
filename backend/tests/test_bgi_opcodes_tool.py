"""`tools/bgi_opcodes.py`: the walk over BGI scripts and the opcode table it reports against."""

import importlib.util
import struct
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[2] / "tools" / "bgi_opcodes.py"
_spec = importlib.util.spec_from_file_location("bgi_opcodes", TOOL)
bgi_opcodes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bgi_opcodes)

MAGIC = b"BurikoCompiledScriptVer1.00\0"
TABLE = """
            new Dictionary<int, string>
            {
                { 0x0000, "i" },        // push constant
                { 0x0020, "" },         // a no-operand opcode
                { 0x0003, "m" },        // push string address
                { 0x00F4, "" },
            };
"""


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


def test_load_templates_reads_the_csharp_table(tmp_path):
    source = tmp_path / "EthornellV1Disassembler.cs"
    source.write_text(TABLE, encoding="utf-8")
    assert bgi_opcodes.load_templates(source) == {0x0000: "i", 0x0020: "", 0x0003: "m", 0x00F4: ""}


def test_a_script_of_known_opcodes_walks_clean(tmp_path):
    templates = bgi_opcodes.load_templates(_table(tmp_path))
    result = bgi_opcodes.walk(script(), templates)
    assert (result["status"], result["code_length"]) == ("clean", 28)
    assert result["jumps"] == [] and result["strings"] == [28, 33]


def test_an_opcode_the_table_lacks_is_reported_with_its_offset(tmp_path):
    templates = bgi_opcodes.load_templates(_table(tmp_path))
    result = bgi_opcodes.walk(script(0x017B), templates)
    assert (result["status"], result["opcode"], result["offset"]) == ("unknown", 0x017B, 0)


def test_a_file_that_is_not_a_script_is_refused_not_walked(tmp_path):
    templates = bgi_opcodes.load_templates(_table(tmp_path))
    assert bgi_opcodes.walk(b"MZ\x90\x00not a script at all", templates)["status"] == "not a script"
    assert bgi_opcodes.walk(MAGIC, templates)["status"] == "truncated"


def test_solve_offers_the_shape_that_walks_clean(tmp_path):
    templates = bgi_opcodes.load_templates(_table(tmp_path))
    found, stopped_at = bgi_opcodes.solve(script(0x017B), templates, 0x017B)
    assert found[0] == ""


def test_the_committed_table_holds_every_opcode_we_patched():
    """`backend/app/engines/bgi/opcodes_table.json` is what the tool walks with when no checkout is around, so a table change that
    is not written back into it would have the tool report an opcode the shipped DLL already reads."""
    table = bgi_opcodes.load_snapshot()
    for opcode in (0x0462, 0x0463, 0x0464, 0x0468, 0x0469, 0x04B0,  # 2026-11-01, Happy Weekend and Triple Pairing
                   0x017B, 0x020D, 0x04B8):                          # 2026-12-05, ONE NIGHT AFTER
        assert table[opcode] == "", hex(opcode)
    assert table[0x0003] == "m" and table[0x0140] == "" and len(table) > 500


def test_the_source_comes_from_the_environment_first(tmp_path, monkeypatch):
    dotenv = tmp_path / "local.env"
    dotenv.write_text("VNTRANSLATIONTOOLS_DIR=from-the-file\n", encoding="utf-8")
    monkeypatch.setenv("VNTRANSLATIONTOOLS_DIR", "from-the-environment")
    assert bgi_opcodes.env_source(dotenv) == "from-the-environment"


def test_the_source_falls_back_to_the_gitignored_local_env(tmp_path, monkeypatch):
    monkeypatch.delenv("VNTRANSLATIONTOOLS_DIR", raising=False)
    dotenv = tmp_path / "local.env"
    dotenv.write_text('# a comment\n\nVNTRANSLATIONTOOLS_DIR = "C:/somewhere/VNTranslationTools"\n', encoding="utf-8")
    assert bgi_opcodes.env_source(dotenv) == "C:/somewhere/VNTranslationTools"
    assert bgi_opcodes.env_source(tmp_path / "absent.env") is None
    dotenv.write_text("SOMETHING_ELSE=1\n", encoding="utf-8")
    assert bgi_opcodes.env_source(dotenv) is None


def test_update_without_any_source_is_refused(tmp_path, monkeypatch):
    monkeypatch.delenv("VNTRANSLATIONTOOLS_DIR", raising=False)
    monkeypatch.setattr(bgi_opcodes, "DOTENV", tmp_path / "absent.env")
    monkeypatch.setattr(bgi_opcodes, "TABLE_PATH", tmp_path / "table.json")  # never the committed one
    with pytest.raises(SystemExit):
        bgi_opcodes.main(["--update"])
    assert not (tmp_path / "table.json").exists()


def _table(tmp_path: Path) -> Path:
    source = tmp_path / "EthronellV1Disassembler.cs"
    source.write_text(TABLE, encoding="utf-8")
    return source
