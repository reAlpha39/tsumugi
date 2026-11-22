"""The Hibiki English row cap: the `hibiki_row_cap` parser setting and the exe patch it asks for.

The exe bytes here are synthetic: the cap store `mov dword ptr [eax+0xc8], 0x1f` set among filler bytes.
"""

import pytest

from app.engines.kirikiri.ks_parser import ParserConfig


# --- ParserConfig ---

@pytest.mark.parametrize("cap", [31, 61, 255])
def test_row_cap_round_trips(cap):
    config = ParserConfig.from_dict({"hibiki_row_cap": cap})
    assert config.hibiki_row_cap == cap
    assert config.to_dict()["hibiki_row_cap"] == cap


def test_row_cap_is_omitted_when_unset():
    assert ParserConfig().hibiki_row_cap is None
    assert "hibiki_row_cap" not in ParserConfig().to_dict()
    assert "hibiki_row_cap" not in ParserConfig.from_dict({"hibiki_row_cap": None}).to_dict()


@pytest.mark.parametrize("bad", [True, False, "61", 61.0, 30, 256, 0, -1, [61]])
def test_row_cap_rejects_a_bool_another_type_or_a_value_out_of_range(bad):
    with pytest.raises(ValueError, match="invalid value for parser_config key: hibiki_row_cap"):
        ParserConfig.from_dict({"hibiki_row_cap": bad})
