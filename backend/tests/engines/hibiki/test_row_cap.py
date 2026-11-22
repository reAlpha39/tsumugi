"""The Hibiki English row cap: the `hibiki_row_cap` parser setting and the exe patch it asks for.

The exe bytes here are synthetic: the cap store `mov dword ptr [eax+0xc8], 0x1f` set among filler bytes.
"""

import pytest

from app.engines.hibiki.row_cap import RowCapError, patch_row_cap
from app.engines.kirikiri.ks_parser import ParserConfig


# --- ParserConfig ---

@pytest.mark.parametrize("cap", [32, 61, 255])
def test_row_cap_round_trips(cap):
    config = ParserConfig.from_dict({"hibiki_row_cap": cap})
    assert config.hibiki_row_cap == cap
    assert config.to_dict()["hibiki_row_cap"] == cap


def test_row_cap_is_omitted_when_unset():
    assert ParserConfig().hibiki_row_cap is None
    assert "hibiki_row_cap" not in ParserConfig().to_dict()
    assert "hibiki_row_cap" not in ParserConfig.from_dict({"hibiki_row_cap": None}).to_dict()


@pytest.mark.parametrize("bad", [True, False, "61", 61.0, 31, 30, 256, 0, -1, [61]])
def test_row_cap_rejects_a_bool_another_type_or_a_value_out_of_range(bad):
    with pytest.raises(ValueError, match="invalid value for parser_config key: hibiki_row_cap"):
        ParserConfig.from_dict({"hibiki_row_cap": bad})


# --- patch_row_cap ---

STORE = bytes.fromhex("C7 80 C8 00 00 00 1F 00 00 00")
EXE = b"MZ" + b"\x90" * 64 + STORE + b"\xcc" * 32


def test_patch_row_cap_writes_the_immediate_low_byte_only():
    patched = patch_row_cap(EXE, 61)
    at = EXE.index(STORE) + 6
    assert len(patched) == len(EXE)
    assert patched[at] == 61
    assert patched[:at] + patched[at + 1:] == EXE[:at] + EXE[at + 1:]


def test_patch_row_cap_refuses_an_exe_without_the_store():
    with pytest.raises(RowCapError, match="no known row cap; remove hibiki_row_cap"):
        patch_row_cap(b"MZ" + b"\x90" * 64, 61)


def test_patch_row_cap_refuses_an_exe_with_the_store_twice():
    with pytest.raises(RowCapError, match="no known row cap; remove hibiki_row_cap"):
        patch_row_cap(EXE + STORE, 61)


def test_patch_row_cap_refuses_an_exe_already_patched():
    with pytest.raises(RowCapError, match="no known row cap"):
        patch_row_cap(patch_row_cap(EXE, 61), 70)


@pytest.mark.parametrize("bad", [31, 30, 256, True, "61"])
def test_patch_row_cap_refuses_a_cap_out_of_range(bad):
    with pytest.raises(RowCapError, match="hibiki_row_cap must be a whole number from 32 to 255"):
        patch_row_cap(EXE, bad)
