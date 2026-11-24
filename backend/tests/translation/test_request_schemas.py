"""Each request builder attaches the reply schema its parser reads, keyed by the request's own line ids, and leaves
the prompt bytes alone."""

import json
from dataclasses import replace

from app.db.models import GlossaryEntry, Line, Project
from app.translation import autofix, pipeline, speakers
from app.translation.autofix import build_autofix_request
from app.translation.pipeline import build_request
from app.translation.runners import parse_reply
from app.translation.speakers import naming_request
from tests.fixtures import SAMPLE_CONFIG


def _schema(request) -> dict:
    return json.loads(request.response_schema)


def _items(request) -> list[dict]:
    schema = _schema(request)
    assert list(schema["properties"]) == [str(i) for i in request.line_ids]
    assert schema["required"] == [str(i) for i in request.line_ids]
    return list(schema["properties"].values())


def _with_glossary_line(db, lines) -> tuple[Line, GlossaryEntry]:
    entry = GlossaryEntry(source_term="叔母さん", target_term="Auntie")
    db.add(entry)
    line = db.get(Line, lines[1].id)
    line.source_raw = "私の叔母さんです。"
    db.flush()
    return line, entry


def test_draft_schema_keys_and_term_notes(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line, entry = _with_glossary_line(db, lines)
        request = build_request(db, db.query(Project).one(), [line, db.get(Line, lines[2].id)], SAMPLE_CONFIG)
        item = _items(request)[0]
        assert item["required"] == ["text", "note"]
        assert list(item["properties"]["term_notes"]["properties"]) == [str(entry.id)]
        reply = {str(line.id): {"text": "Hi", "note": "", "term_notes": {str(entry.id): "n"}}}
        parsed = parse_reply(json.dumps(reply), request.line_ids)
        assert parsed[line.id].extra["term_notes"] == {str(entry.id): "n"}


def test_draft_schema_without_glossary_match_has_no_term_notes(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        request = build_request(db, db.query(Project).one(), [db.get(Line, lines[2].id)], SAMPLE_CONFIG)
        assert "term_notes" not in _items(request)[0]["properties"]


def _draft(db, lines):
    return build_request(db, db.query(Project).one(), [db.get(Line, lines[1].id)], SAMPLE_CONFIG)


def _autofix(db, lines):
    return build_autofix_request(db, db.query(Project).one(), [db.get(Line, lines[1].id)], SAMPLE_CONFIG)


def _naming(db, lines):
    return naming_request(db.query(Project).one(), SAMPLE_CONFIG, [], {"太郎": [db.get(Line, lines[1].id)]})


def test_schema_leaves_prompt_bytes_unchanged(ctx_with_lines, monkeypatch):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        _with_glossary_line(db, lines)
        typed_requests = [build(db, lines) for build in (_draft, _autofix, _naming)]
        for module in (pipeline, autofix, speakers):
            monkeypatch.setattr(module, "typed", lambda req, item: req)
        plain_requests = [build(db, lines) for build in (_draft, _autofix, _naming)]
    for typed_request, plain in zip(typed_requests, plain_requests, strict=True):
        assert typed_request.response_schema and plain.response_schema is None
        assert replace(typed_request, response_schema=None) == plain


def test_autofix_schema_and_overflow_retry(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        chunk = [db.get(Line, lines[1].id), db.get(Line, lines[2].id)]
        project = db.query(Project).one()
        feedback = {chunk[1].id: {"candidate": "Too long", "message": "Wraps to 4 lines"}}
        for request in (build_autofix_request(db, project, chunk, SAMPLE_CONFIG),
                        build_autofix_request(db, project, chunk, SAMPLE_CONFIG, feedback=feedback)):
            for item in _items(request):
                assert item["required"] == ["text", "note"] and "term_notes" not in item["properties"]


def test_naming_schema_is_a_string_per_label(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        tags = {"太郎": [db.get(Line, lines[1].id)], "花子": [db.get(Line, lines[2].id)]}
        request = naming_request(db.query(Project).one(), SAMPLE_CONFIG, [], tags)
        assert _items(request) == [{"type": "string"}, {"type": "string"}]
        assert parse_reply('{"1": "Taro", "2": "Hanako"}', request.line_ids)[2].text == "Hanako"
