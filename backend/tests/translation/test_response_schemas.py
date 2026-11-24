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


def test_typed_leaves_a_request_with_no_lines_untyped():
    assert typed(ChunkRequest("s", "u", ()), {"type": "string"}).response_schema is None


def test_fields_a_parser_needs_for_some_actions_are_required():
    """A constrained decoder may leave out optional properties: a rewrite with no text is dropped, an `add` verdict
    with no when-note is unusable. These are required but may be empty, as `note` is."""
    from app.translation.response_schemas import judge_item, review_item

    assert review_item(restore=True, judge_on=True)["required"] == ["action", "text", "note"]
    verdict = judge_item()["properties"]["verdict"]
    assert verdict["required"] == ["pick", "action", "when_note", "suggestion"]
