import re
from pathlib import Path

import pytest

from app.engines.kirikiri import ks_parser


def test_every_parser_key_has_a_block_or_is_an_extraction_key():
    schema = (Path(__file__).parents[3] / "frontend/src/components/settings/parser/parserKeys.ts").read_text(encoding="utf-8")
    block_keys = set(re.findall(r"key: '([^']+)'", schema))
    extraction_section = re.search(r"EXTRACTION_KEYS:[\s\S]*?= \[([\s\S]*?)\]", schema)
    assert extraction_section is not None
    extraction_keys = set(re.findall(r"'([^']+)'", extraction_section.group(1)))
    expected = set(ks_parser._CHECKS)
    assert block_keys | extraction_keys == expected, (
        f"missing: {sorted(expected - block_keys - extraction_keys)}; "
        f"extra: {sorted((block_keys | extraction_keys) - expected)}"
    )


def test_bgi_default_font_size_is_checked_and_written_only_when_set():
    import pytest

    assert ks_parser.ParserConfig.from_dict({"bgi_default_font_size": 36}).to_dict()["bgi_default_font_size"] == 36
    assert "bgi_default_font_size" not in ks_parser.ParserConfig().to_dict()
    for bad in (0, 7, 201, "36", True):
        with pytest.raises(ValueError, match="bgi_default_font_size"):
            ks_parser.ParserConfig.from_dict({"bgi_default_font_size": bad})


def test_cs2_normal_chars_is_checked_and_written_only_when_set():
    import pytest

    assert ks_parser.ParserConfig.from_dict({"cs2_normal_chars": 68}).to_dict()["cs2_normal_chars"] == 68
    assert "cs2_normal_chars" not in ks_parser.ParserConfig().to_dict()
    for bad in (0, 19, 201, "68", True):
        with pytest.raises(ValueError, match="cs2_normal_chars"):
            ks_parser.ParserConfig.from_dict({"cs2_normal_chars": bad})


def test_the_symbols_of_a_game_are_text_and_saved_only_when_set():
    assert ks_parser.ParserConfig.from_dict({"game_symbols": "❤"}).to_dict()["game_symbols"] == "❤"
    assert "game_symbols" not in ks_parser.ParserConfig.from_dict({"game_symbols": ""}).to_dict()
    with pytest.raises(ValueError, match="game_symbols"):
        ks_parser.ParserConfig.from_dict({"game_symbols": ["❤"]})
