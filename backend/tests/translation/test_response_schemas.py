import pytest

from app.translation.response_schemas import map_schema, numbered_schema, schema_text, typed
from app.translation.runners import ChunkRequest


def test_numbered_schema_requires_every_id_in_order():
    schema = numbered_schema([690, 702], {"type": "string"})
    assert list(schema["properties"]) == ["690", "702"]
    assert schema["required"] == ["690", "702"]
    assert schema["type"] == "object"
    assert "additionalProperties" not in schema_text(schema)


def test_map_schema_refuses_no_keys():
    with pytest.raises(ValueError):
        map_schema([], {"type": "string"})


def test_map_schema_requires_nothing():
    schema = map_schema([5, 9], {"type": "string"})
    assert list(schema["properties"]) == ["5", "9"] and "required" not in schema


def test_typed_keys_follow_line_ids():
    req = typed(ChunkRequest("s", "u", (3, 1)), {"type": "string"})
    assert (req.system, req.user, req.line_ids) == ("s", "u", (3, 1))
    assert schema_text(numbered_schema([3, 1], {"type": "string"})) == req.response_schema


def test_schema_text_keeps_japanese_and_is_compact():
    assert schema_text({"description": "名前"}) == '{"description":"名前"}'
