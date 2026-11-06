import re
from pathlib import Path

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
