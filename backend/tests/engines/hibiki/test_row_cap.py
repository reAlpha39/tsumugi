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
NAME = bytes.fromhex("B8 4F EC C4 4E F7 6D 08 C7 05 BC F9 68 00 00 00 00 00 C1 FA 03")
EXE = b"MZ" + b"\x90" * 64 + STORE + b"\xcc" * 32 + NAME + b"\xcc" * 16
CAP_AT = EXE.index(STORE) + 6
NAME_AT = EXE.index(NAME) + len(NAME) - 1


def changed(a: bytes, b: bytes) -> list[int]:
    return [i for i, (x, y) in enumerate(zip(a, b)) if x != y]


def test_patch_row_cap_writes_the_cap_and_halves_the_name_box_divisor_only():
    patched = patch_row_cap(EXE, 61)
    assert len(patched) == len(EXE)
    assert changed(EXE, patched) == [CAP_AT, NAME_AT]
    assert patched[CAP_AT] == 61
    assert patched[NAME_AT] == 0x02  # `sar edx,3` becomes `sar edx,2`: width / 13 instead of width / 26


def test_patch_row_cap_refuses_an_exe_without_the_store():
    with pytest.raises(RowCapError, match="no known row cap; remove hibiki_row_cap"):
        patch_row_cap(EXE.replace(STORE, b"\x90" * len(STORE)), 61)


def test_patch_row_cap_refuses_an_exe_with_the_store_twice():
    with pytest.raises(RowCapError, match="no known row cap; remove hibiki_row_cap"):
        patch_row_cap(EXE + STORE, 61)


def test_patch_row_cap_refuses_an_exe_already_patched():
    with pytest.raises(RowCapError, match="no known row cap"):
        patch_row_cap(patch_row_cap(EXE, 61), 70)


def test_patch_row_cap_refuses_an_exe_without_the_name_box_site():
    with pytest.raises(RowCapError, match="no known name box width; remove hibiki_row_cap"):
        patch_row_cap(EXE.replace(NAME, b"\x90" * len(NAME)), 61)


def test_patch_row_cap_refuses_an_exe_with_the_name_box_site_twice():
    with pytest.raises(RowCapError, match="no known name box width; remove hibiki_row_cap"):
        patch_row_cap(EXE + NAME, 61)


def test_patch_row_cap_refuses_an_exe_whose_name_box_is_already_patched():
    halved = EXE[:NAME_AT] + b"\x02" + EXE[NAME_AT + 1:]
    with pytest.raises(RowCapError, match="no known name box width"):
        patch_row_cap(halved, 61)


@pytest.mark.parametrize("bad", [31, 30, 256, True, "61"])
def test_patch_row_cap_refuses_a_cap_out_of_range(bad):
    with pytest.raises(RowCapError, match="hibiki_row_cap must be a whole number from 32 to 255"):
        patch_row_cap(EXE, bad)
