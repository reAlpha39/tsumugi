"""Reply shapes as JSON schemas, attached to a request as JSON text (`ChunkRequest.response_schema`).

A schema mirrors what the stage's parser reads, never more: optional fields stay optional, and no schema uses
`additionalProperties` (Gemini's schema subset has refused it). An API runner sends the schema only when its
Structured output setting is on; agy ignores it.
"""

import json
from dataclasses import replace
from typing import Iterable, Sequence

from app.translation.runners import ChunkRequest


def numbered_schema(ids: Iterable[int], item: dict) -> dict:
    """An object with one required property per id, in order, each shaped by `item`."""
    keys = [str(i) for i in ids]
    return {"type": "object", "properties": {key: item for key in keys}, "required": keys}


def map_schema(keys: Iterable[int], value: dict) -> dict:
    """An object whose properties are the given keys, none required. An empty map is refused: the caller leaves the
    field out instead, since Gemini has refused an empty object schema."""
    names = [str(key) for key in keys]
    if not names:
        raise ValueError("a map schema needs at least one key")
    return {"type": "object", "properties": {name: value for name in names}}


def schema_text(schema: dict) -> str:
    return json.dumps(schema, ensure_ascii=False, separators=(",", ":"))


_STRING = {"type": "string"}


def translation_item(term_entry_ids: Sequence[int] = ()) -> dict:
    """Draft and Auto-fix: text and note (empty when straightforward), plus Draft's optional term notes keyed by the
    chunk's glossary entries, left out when it has none."""
    properties: dict = {"text": _STRING, "note": _STRING}
    if term_entry_ids:
        properties["term_notes"] = map_schema(term_entry_ids, _STRING)
    return {"type": "object", "properties": properties, "required": ["text", "note"]}


def speaker_item() -> dict:
    """Speaker naming: the English name of one numbered label."""
    return _STRING


def typed(req: ChunkRequest, item: dict) -> ChunkRequest:
    """The request with a schema keyed by its own line ids, so the keys always match what it asks for."""
    return replace(req, response_schema=schema_text(numbered_schema(req.line_ids, item)))
