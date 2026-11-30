import json
from datetime import datetime, timedelta

from app.db.models import AiResponse, Line, Project, Revision
from tests.fixtures import SAMPLE_CONFIG
from app.translation.fluency import build_fluency_request
from app.translation.review import build_review_request


T0 = datetime(2026, 1, 1)


def add_history(db, line, earlier="A", current="B"):
    line.translation = current
    db.add_all([
        Revision(line_id=line.id, stage="draft", author="test", text=earlier, created_at=T0),
        Revision(line_id=line.id, stage="fluency", author="test", text=current, created_at=T0 + timedelta(seconds=1)),
    ])
    db.flush()


def entries(req):
    return json.loads(req.user.split("Lines to review:\n")[1].split("\n\nUpcoming lines")[0].strip())


def test_only_a_changed_line_carries_earlier_and_changed_by(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        first, second = [db.get(Line, line.id) for line in lines[:2]]
        add_history(db, first)
        second.translation = "C"
        db.add(Revision(line_id=second.id, stage="draft", author="test", text="C", created_at=T0))
        db.flush()
        data = entries(build_review_request(db, db.query(Project).one(), [first, second], SAMPLE_CONFIG))
        assert data[0]["earlier"] == "A"
        assert data[0]["changed_by"] == "Fluency"
        assert "earlier" not in data[1] and "changed_by" not in data[1]


def test_the_earlier_text_is_masked_like_the_draft(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[0].id)
        line.source_raw = '[voice storage="s01"]「下がって！」'
        add_history(db, line, '[voice storage="s01"]Stand back!', '[voice storage="s01"]Move back!')
        data = entries(build_review_request(db, db.query(Project).one(), [line], SAMPLE_CONFIG))
        assert data[0]["earlier"] == "[[T0]]Stand back!"
        assert data[0]["draft"] == "[[T0]]Move back!"


def test_review_again_reaches_the_walk(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[0].id)
        add_history(db, line)
        db.add(AiResponse(line_id=line.id, stage="review", author="test", action="kept", created_at=T0 + timedelta(seconds=2)))
        db.flush()
        project = db.query(Project).one()
        assert "earlier" not in entries(build_review_request(db, project, [line], SAMPLE_CONFIG))[0]
        assert entries(build_review_request(db, project, [line], SAMPLE_CONFIG, ignore_reviews=True))[0]["earlier"] == "A"


def test_the_review_request_allows_restore(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[0].id)
        project = db.query(Project).one()
        assert build_review_request(db, project, [line], SAMPLE_CONFIG).restore is True
        assert build_fluency_request(db, project, [line], SAMPLE_CONFIG).restore is False


def test_the_judge_slot_adds_the_review_ask_rule_and_off_adds_nothing(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        line = db.get(Line, lines[1].id)
        line.translation = "B"
        off = build_review_request(db, project, [line], SAMPLE_CONFIG)
        on = build_review_request(db, project, [line], SAMPLE_CONFIG, judge_on=True)
    assert '"ask"' not in off.user and "\n\n\nReply with only" not in off.user and "{{" not in off.user
    assert '"ask": {"entry": <id>' in on.user and "exactly one option" in on.user
    assert on.user.index('"ask"') < on.user.index("Reply with only a JSON object")


def test_the_review_glossary_shows_a_fixed_entrys_id_only_with_the_judge_on(ctx_with_lines):
    from app.db.models import GlossaryEntry

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        line = db.get(Line, lines[1].id)
        line.translation = "B"
        entry = GlossaryEntry(source_term=line.source_raw[:2], target_term="thing")
        db.add(entry)
        db.flush()
        off = build_review_request(db, project, [line], SAMPLE_CONFIG)
        on = build_review_request(db, project, [line], SAMPLE_CONFIG, judge_on=True)
        assert f"→ thing\n" in off.user and "fixed]" not in off.user
        assert f"→ thing [entry {entry.id}, fixed]" in on.user


# --- the certainty rule: first Review only -----------------------------------------------------------------

def _review_system(db, lines):
    """With a review template that holds `{{certainty_rule}}` (the default before the stacked pilot; an edited template
    may still hold it), so these tests pin the variable's rendering."""
    from app.db.models import PromptTemplate
    from app.translation import prompt
    row = db.query(PromptTemplate).filter_by(stage="review", is_active=True).one()
    row.system_prompt = prompt.REVIEW_SYSTEM_PRE_STACK
    db.flush()
    return build_review_request(db, db.query(Project).one(), lines, SAMPLE_CONFIG).system


def _todays_system(db):
    from app.semantic_macros import with_semantic_rules
    from app.translation import prompt
    return with_semantic_rules(prompt.render(prompt.REVIEW_SYSTEM_PRE_CERTAINTY, _no_rule_values()), SAMPLE_CONFIG)


def _no_rule_values():
    from collections import defaultdict
    return defaultdict(str)  # the old default holds no variable; any lookup would be empty


def test_first_review_renders_the_certainty_rule(ctx_with_lines):
    from app.semantic_macros import with_semantic_rules
    from app.translation import prompt
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        chunk = [db.get(Line, line.id) for line in lines[:2]]
        system = _review_system(db, chunk)
        assert system.count(prompt.CERTAINTY_RULE) == 1
        assert system.index("For a line without earlier English:") < system.index(prompt.CERTAINTY_RULE) < system.index("For a line with earlier English")
        marker = "or a glossary or style guide violation."
        step6 = prompt.REVIEW_SYSTEM_PRE_CERTAINTY.replace(marker, marker + " " + prompt.CERTAINTY_RULE)
        assert system == with_semantic_rules(prompt.render(step6, _no_rule_values()), SAMPLE_CONFIG)


def test_a_review_with_earlier_english_renders_todays_prompt(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        chunk = [db.get(Line, line.id) for line in lines[:2]]
        for line in chunk:
            add_history(db, line)
        assert _review_system(db, chunk) == _todays_system(db)


def test_a_mixed_chunk_renders_no_certainty_rule(ctx_with_lines):
    from app.translation import prompt
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        first, second = [db.get(Line, line.id) for line in lines[:2]]
        add_history(db, first)
        second.translation = "C"
        db.add(Revision(line_id=second.id, stage="draft", author="test", text="C", created_at=T0))
        db.flush()
        system = _review_system(db, [first, second])
        assert prompt.CERTAINTY_RULE not in system
        assert system == _todays_system(db)
