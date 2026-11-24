"""Reply shapes as JSON schemas, attached to a request as JSON text (`ChunkRequest.response_schema`).

A schema mirrors what the stage's parser reads, never more: optional fields stay optional, and no schema uses
`additionalProperties` (Gemini's schema subset has refused it). An API runner sends the schema only when its
Structured output setting is on; agy ignores it.
"""

import json
from dataclasses import replace
from typing import Iterable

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


def typed(req: ChunkRequest, item: dict) -> ChunkRequest:
    """The request with a schema keyed by its own line ids, so the keys always match what it asks for."""
    return replace(req, response_schema=schema_text(numbered_schema(req.line_ids, item)))
