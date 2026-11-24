"""Each request builder attaches the reply schema its parser reads, keyed by the request's own line ids, and leaves
the prompt bytes alone."""

import json
from dataclasses import replace

import pytest

from app.db.models import GlossaryEntry, Line, Project
from app.engines.kirikiri.ks_parser import ParserConfig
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


from app.translation import escalate, fluency, judge, review  # noqa: E402
from app.translation.escalate import build_escalate_request  # noqa: E402
from app.translation.fluency import build_fluency_request  # noqa: E402
from app.translation.judge import build_judge_request, parse_verdict  # noqa: E402
from app.translation.review import build_review_request  # noqa: E402
from app.translation.runners import ChunkRequest  # noqa: E402


def _drafted(db, lines, count=2) -> list[Line]:
    chunk = [db.get(Line, line.id) for line in lines[1 : 1 + count]]
    for line in chunk:
        line.translation, line.status = f"English {line.id}", "drafted"
    db.flush()
    return chunk


def _reviewing(build, judge_on):
    def make(db, lines):
        return build(db, db.query(Project).one(), _drafted(db, lines), SAMPLE_CONFIG, judge_on=judge_on)
    return make


def _action_enum(item) -> list[str]:
    return item["properties"]["action"]["enum"]


def _parses(request: ChunkRequest, entry: dict) -> None:
    """A reply in the schema's shape reads back through the stage's own parser flags."""
    reply = json.dumps({str(i): entry for i in request.line_ids})
    parsed = parse_reply(reply, request.line_ids, review=request.review, note_optional=request.note_optional,
                         restore=request.restore)
    assert set(parsed) == set(request.line_ids)


@pytest.mark.parametrize("judge_on", [False, True])
def test_review_schema_allows_restore_and_ask_only_with_judge(ctx_with_lines, judge_on):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        request = _reviewing(build_review_request, judge_on)(db, lines)
    for item in _items(request):
        assert _action_enum(item) == ["keep", "rewrite", "flag", "restore"]
        assert item["required"] == ["action", "text", "note"]
        assert ("ask" in item["properties"]) is judge_on and "new_form" not in item["properties"]
    _parses(request, {"action": "restore", "note": "The earlier English kept the hedge."})


@pytest.mark.parametrize("build", [build_fluency_request, build_escalate_request])
@pytest.mark.parametrize("judge_on", [False, True])
def test_fluency_and_escalate_schema_follow_the_judge(ctx_with_lines, build, judge_on):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        chunk = _drafted(db, lines, 2 if build is build_fluency_request else 1)
        request = build(db, db.query(Project).one(), chunk, SAMPLE_CONFIG, judge_on=judge_on)
    for item in _items(request):
        assert _action_enum(item) == ["keep", "rewrite", "flag"]
        assert ("ask" in item["properties"]) is judge_on
        assert ("new_form" in item["properties"]) is not judge_on
    _parses(request, {"action": "rewrite", "text": "Better English", "note": "Smoother."})


def test_ask_and_new_form_items_hold_what_their_parsers_read(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        chunk = _drafted(db, lines, 1)
        project = db.query(Project).one()
        asking = _items(build_fluency_request(db, project, chunk, SAMPLE_CONFIG, judge_on=True))[0]["properties"]["ask"]
        forming = _items(build_fluency_request(db, project, chunk, SAMPLE_CONFIG))[0]["properties"]["new_form"]
    option = asking["properties"]["options"]["items"]
    assert asking["required"] == ["entry", "options"] and asking["properties"]["entry"] == {"type": "integer"}
    assert option["required"] == ["text", "form", "reason"]
    assert option["properties"]["make_flexible"] == {"type": "boolean"}
    assert forming["required"] == ["entry", "form", "reason"]


def test_escalate_schema_keeps_its_one_id_after_trimming(db):
    from tests.translation.test_escalate_request import TARGET, _file

    lines = _file(db, width=300)
    request = build_escalate_request(db, db.query(Project).one(), [lines[TARGET]], ParserConfig())
    assert request.window[0] < escalate.ESCALATE_BEFORE  # the context was trimmed to fit the budget
    assert list(_schema(request)["properties"]) == [str(lines[TARGET].id)]


def test_judge_schema_keys_are_the_asked_lines(db):
    from tests.translation.test_judge import _asks, _entry, _lines

    entry = _entry(db)
    lines = _lines(db, 3)
    asks = _asks(lines[:2], [entry, entry])
    request = build_judge_request(db, db.query(Project).one(), lines, asks, ParserConfig())
    item = _items(request)[0]
    assert request.line_ids == (lines[0].id, lines[1].id)
    assert item["required"] == ["text", "verdict"]
    assert item["properties"]["verdict"]["properties"]["action"]["enum"] == ["add", "make_flexible", "suggest", "none"]
    verdict = {"entry": entry.id, "pick": 1, "action": "add", "when_note": "When it boasts.", "suggestion": ""}
    replies = parse_reply(json.dumps({str(lines[0].id): {"text": "It boasts.", "verdict": verdict}}), request.line_ids)
    assert parse_verdict(asks[0], replies[lines[0].id]).action == "add"


@pytest.mark.parametrize("stage", ["review", "fluency", "escalate"])
def test_reviewing_schemas_leave_prompt_bytes_unchanged(ctx_with_lines, monkeypatch, stage):
    module, build = {"review": (review, build_review_request), "fluency": (fluency, build_fluency_request),
                     "escalate": (escalate, build_escalate_request)}[stage]
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        chunk = _drafted(db, lines, 1)
        project = db.query(Project).one()
        with_schema = build(db, project, chunk, SAMPLE_CONFIG, judge_on=True)
        monkeypatch.setattr(module, "typed", lambda req, item: req)
        plain = build(db, project, chunk, SAMPLE_CONFIG, judge_on=True)
    assert with_schema.response_schema and plain.response_schema is None
    assert replace(with_schema, response_schema=None) == plain


def test_judge_schema_leaves_prompt_bytes_unchanged(db, monkeypatch):
    from tests.translation.test_judge import _asks, _entry, _lines

    entry = _entry(db)
    lines = _lines(db, 2)
    args = (db, db.query(Project).one(), lines, _asks(lines, [entry, entry]), ParserConfig())
    with_schema = build_judge_request(*args)
    monkeypatch.setattr(judge, "typed", lambda req, item: req)
    assert replace(with_schema, response_schema=None) == build_judge_request(*args)
