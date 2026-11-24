"""Reply shapes as JSON schemas, attached to a request as JSON text (`ChunkRequest.response_schema`).

A schema mirrors what the stage's parser reads, never more: optional fields stay optional, and no schema uses
`additionalProperties` (Gemini's schema subset has refused it). An API runner sends the schema only when its
Structured output setting is on; agy ignores it.
"""

import json
from dataclasses import replace
from typing import Iterable, Sequence

from app.glossary_forms import ENTRY_ACTIONS
from app.translation.runners import REVIEW_ACTIONS, ChunkRequest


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
_INTEGER = {"type": "integer"}
_BOOLEAN = {"type": "boolean"}


def translation_item(term_entry_ids: Sequence[int] = ()) -> dict:
    """Draft and Auto-fix: text and note (empty when straightforward), plus Draft's optional term notes keyed by the
    chunk's glossary entries, left out when it has none."""
    properties: dict = {"text": _STRING, "note": _STRING}
    if term_entry_ids:
        properties["term_notes"] = map_schema(term_entry_ids, _STRING)
    return {"type": "object", "properties": properties, "required": ["text", "note"]}


def ask_item() -> dict:
    """A stage's optional question to the judge (`judge.parse_ask`): an entry and up to two full-sentence options."""
    option = {
        "type": "object",
        "properties": {"text": _STRING, "form": _STRING, "reason": _STRING, "make_flexible": _BOOLEAN},
        "required": ["text", "form", "reason"],
    }
    return {
        "type": "object",
        "properties": {"entry": _INTEGER, "options": {"type": "array", "items": option}},
        "required": ["entry", "options"],
    }


def new_form_item() -> dict:
    """Fluency's and Escalate's optional new glossary form with the Judge off (`glossary_forms.parse_new_form`)."""
    return {
        "type": "object",
        "properties": {"entry": _INTEGER, "form": _STRING, "reason": _STRING},
        "required": ["entry", "form", "reason"],
    }


def review_item(*, restore: bool, judge_on: bool, new_form: bool = False) -> dict:
    """Review, Fluency and Escalate (`runners._review_reply`): an action, text (needed by a rewrite, empty otherwise),
    a note (empty on a plain keep), and the stage's optional judge question or new form. Text is required because a
    constrained decoder may leave an optional property out, and a rewrite without it is dropped."""
    actions = [*REVIEW_ACTIONS, *(["restore"] if restore else [])]
    properties: dict = {"action": {"type": "string", "enum": actions}, "text": _STRING, "note": _STRING}
    if judge_on:
        properties["ask"] = ask_item()
    if new_form:
        properties["new_form"] = new_form_item()
    return {"type": "object", "properties": properties, "required": ["action", "text", "note"]}


def judge_item() -> dict:
    """The pipeline Judge (`judge.parse_verdict`): a reason in "text" and the verdict on the asked entry."""
    verdict = {
        "type": "object",
        "properties": {
            "entry": _INTEGER,
            "pick": _INTEGER,
            "action": {"type": "string", "enum": list(ENTRY_ACTIONS)},
            "when_note": _STRING,
            "suggestion": _STRING,
        },
        "required": ["pick", "action", "when_note", "suggestion"],  # may be empty; an add needs its when-note
    }
    return {"type": "object", "properties": {"text": _STRING, "verdict": verdict}, "required": ["text", "verdict"]}


def speaker_item() -> dict:
    """Speaker naming: the English name of one numbered label."""
    return _STRING


def typed(req: ChunkRequest, item: dict) -> ChunkRequest:
    """The request with a schema keyed by its own line ids, so the keys always match what it asks for. A request with
    no lines stays untyped: an empty object schema has been refused by Gemini."""
    if not req.line_ids:
        return req
    return replace(req, response_schema=schema_text(numbered_schema(req.line_ids, item)))
