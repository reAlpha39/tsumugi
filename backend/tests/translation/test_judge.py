import json
import re

import pytest

from app.db.models import GlossaryEntry, GlossaryForm, Line, Project, ScriptFile, TermNote
from app.engines.kirikiri.ks_parser import ParserConfig
from app.translation import judge as judge_module
from app.translation.escalate import ESCALATE_PROMPT_BUDGET
from app.translation.judge import (
    UNUSABLE,
    Ask,
    Option,
    build_judge_request,
    parse_ask,
    parse_verdict,
)
from app.translation.runners import Reply
from app.translation.prompt import TemplateText

TERM = "あたしちゃん様"


def _entry(db, kind="flexible", term=TERM, target="Atashi-chan-sama"):
    entry = GlossaryEntry(source_term=term, target_term=target, kind=kind)
    db.add(entry)
    db.flush()
    if kind == "flexible":
        db.add(GlossaryForm(entry_id=entry.id, text="the great me", when_note="boasting", status="listed", origin="owner"))
        db.flush()
    return entry


def _lines(db, count=3, source=TERM + "が来た"):
    script = ScriptFile(relative_path=f"j{db.query(ScriptFile).count()}.ks", source_sha256="x")
    db.add(script)
    db.flush()
    lines = [
        Line(file_id=script.id, ordinal=i, line_type="dialogue", source_raw=f"{source}{i}", source_hash=f"h{i}",
             speaker_raw="あたし", status="drafted", translation=f"Draft {i}")
        for i in range(count)
    ]
    db.add_all(lines)
    db.flush()
    return lines


def _reply(entry_id, options):
    return Reply("", None, {"ask": {"entry": entry_id, "options": options}})


def _opt(text="The great me came", form="the great me", reason="it boasts", **extra):
    return {"text": text, "form": form, **({"reason": reason} if reason is not None else {}), **extra}


def _ask(db, reply, *, stage="fluency", baseline="Atashi-chan-sama came"):
    (line,) = _lines(db, 1)
    return parse_ask(db, line, reply, stage=stage, baseline=baseline)


# --- parse_ask ---


def test_a_fluency_ask_with_one_or_two_options_is_read(db):
    entry = _entry(db)
    one = _ask(db, _reply(entry.id, [_opt()]))
    assert one.entry_id == entry.id and one.baseline == "Atashi-chan-sama came"
    assert one.options == (Option("The great me came", "the great me", "it boasts", False),)
    two = _ask(db, _reply(entry.id, [_opt(), _opt("The Great Me came!", "great me", "louder")]))
    assert len(two.options) == 2


def test_a_fixed_entry_may_ask_to_become_flexible(db):
    entry = _entry(db, kind="fixed")
    ask = _ask(db, _reply(entry.id, [_opt(make_flexible=True)]), stage="escalate")
    assert ask.options[0].make_flexible is True


@pytest.mark.parametrize(
    "options",
    [
        [_opt(), _opt(), _opt()],  # three options
        [_opt(form="the big me")],  # form not in the text
        [_opt(reason="")],  # no reason
        [_opt(reason=None)],  # no reason at all
        [_opt(text="Atashi-chan-sama CAME", form="Atashi-chan-sama")],  # equals the baseline
        [_opt(make_flexible=True)],  # on a flexible entry
        [],
    ],
)
def test_a_malformed_or_rule_breaking_ask_is_refused(db, options):
    entry = _entry(db)
    assert _ask(db, _reply(entry.id, options)) is None


def test_an_unknown_entry_or_missing_ask_is_refused(db):
    _entry(db)
    assert _ask(db, _reply(9999, [_opt()])) is None
    assert _ask(db, Reply("", None, {})) is None


def test_a_review_ask_needs_one_option_with_a_listed_form(db):
    entry = _entry(db)
    assert _ask(db, _reply(entry.id, [_opt()]), stage="review") is not None
    assert _ask(db, _reply(entry.id, [_opt(text="Ms Me came", form="Ms Me")]), stage="review") is None
    assert _ask(db, _reply(entry.id, [_opt(), _opt("Atashi-chan-sama is here", "Atashi-chan-sama")]), stage="review") is None


# --- build_judge_request ---


def _asks(lines, entries):
    return [
        Ask(line.id, entry.id, f"Baseline {line.id}", (Option("The great me came", "the great me", f"reason {line.id}"),
                                                        Option("Atashi-chan-sama came", "Atashi-chan-sama", "plain", False)))
        for line, entry in zip(lines, entries)
    ]


def test_the_request_holds_every_question_and_only_the_asked_evidence(db):
    asked, other = _entry(db), _entry(db, term="別の言葉", target="Other")
    lines = _lines(db, 3)
    db.add(TermNote(entry_id=asked.id, line_id=lines[0].id, note="boasting here"))
    db.add(TermNote(entry_id=other.id, line_id=lines[0].id, note="not this one"))
    db.flush()
    request = build_judge_request(db, db.query(Project).one(), lines[:2], _asks(lines[:2], [asked, asked]), ParserConfig())

    items = json.loads(re.search(r"^\[\{.*\}\]$", request.user, re.M).group(0))
    assert [item["id"] for item in items] == [str(lines[0].id), str(lines[1].id)]
    first = items[0]
    assert first["speaker"] == "あたし" and first["text"] == TERM + "が来た0"
    assert first["baseline"] == f"Baseline {lines[0].id}" and first["entry"] == asked.id
    assert first["options"][0] == {"letter": "A", "text": "The great me came", "form": "the great me",
                                   "reason": f"reason {lines[0].id}", "make_flexible": False}
    assert first["options"][1]["letter"] == "B"
    assert first["draft_notes"] == "boasting here" and items[1]["draft_notes"] == ""
    assert request.line_ids == (lines[0].id, lines[1].id)
    assert request.review is False
    assert f"{TERM} (entry {asked.id}, flexible)" in request.user
    assert "別の言葉" not in request.user and "not this one" not in request.user


def test_a_long_evidence_block_is_cut_to_fit_the_command_line(db, monkeypatch):
    first, second = _entry(db), _entry(db, term="別の言葉", target="Other")
    lines = _lines(db, 3)
    project = db.query(Project).one()
    project.style_guide = '下僕ちゃん is "little servant"; keep Yuuto-kun and Senpai.'
    monkeypatch.setattr(judge_module, "judge_evidence", lambda *args: "x" * 40_000)
    request = build_judge_request(db, project, lines, _asks(lines, [first, second, first]), ParserConfig())
    assert request.prompt_chars <= ESCALATE_PROMPT_BUDGET
    assert judge_module.EVIDENCE_CUT in request.user and "xxxx" not in request.user
    assert f"Style guide:\n{project.style_guide}" in request.user
    assert request.line_ids == tuple(line.id for line in lines)


@pytest.mark.parametrize("custom", [False, True])
def test_judge_requests_render_the_project_guide_in_default_and_custom_templates(db, project, custom):
    guide = '下僕ちゃん is "little servant", plain 下僕 is "servant". Keep Yuuto-kun and Senpai.'
    project.style_guide = guide
    entry = _entry(db, kind="fixed", term="下僕ちゃん", target="little servant")
    lines = _lines(db, 1, source="下僕ちゃん、悠斗くんと先輩を呼んで")
    ask = Ask(lines[0].id, entry.id, 'Little servant, call Yuuto-kun and Senpai.',
              (Option('Servant-chan, call Yuuto-kun and Senpai.', 'servant-chan', 'suffix'),))
    template = TemplateText("Guide: {{style_guide}}", "Style guide:\n{{style_guide}}\n{{lines}}") if custom else None
    request = build_judge_request(db, project, lines, [ask], ParserConfig(), template=template)
    assert request.user.startswith(f"Style guide:\n{guide}\n")
    assert '下僕ちゃん、悠斗くんと先輩を呼んで' in request.user
    assert 'Little servant, call Yuuto-kun and Senpai.' in request.user
    assert 'Servant-chan, call Yuuto-kun and Senpai.' in request.user
    if custom:
        assert request.system == f"Guide: {guide}"
    else:
        assert "Follow the style guide for honorifics and forms of address." in request.system


# --- parse_verdict ---


def _verdict_ask():
    return Ask(7, 12, "base", (Option("a", "a", "r"), Option("b", "b", "r")))


def _v(pick=1, action="add", when_note="when boasting", **extra):
    return Reply("it boasts", None, {"verdict": {"entry": 12, "pick": pick, "action": action, "when_note": when_note, **extra}})


def test_a_pick_with_an_add_is_kept():
    verdict = parse_verdict(_verdict_ask(), _v())
    assert (verdict.line_id, verdict.entry_id, verdict.pick, verdict.action) == (7, 12, 1, "add")
    assert verdict.when_note == "when boasting" and verdict.reason == "it boasts"


def test_make_flexible_with_pick_two_is_kept():
    assert parse_verdict(_verdict_ask(), _v(pick=2, action="make_flexible")).pick == 2


def test_a_suggestion_cannot_move_the_pick():
    verdict = parse_verdict(_verdict_ask(), _v(pick=1, action="suggest", suggestion="the great me"))
    assert verdict.pick == 0 and verdict.action == "suggest" and verdict.suggestion == "the great me"


def test_the_baseline_with_no_write_is_kept():
    verdict = parse_verdict(_verdict_ask(), _v(pick=0, action="none", when_note=""))
    assert (verdict.pick, verdict.action) == (0, "none") and not verdict.reason.startswith(UNUSABLE)


@pytest.mark.parametrize(
    "reply",
    [
        None,
        Reply("why", None, {}),
        _v(pick=3),
        _v(pick=-1),
        _v(pick=True),
        _v(pick="1"),
        _v(action="delete"),
        _v(action="add", when_note=""),
        _v(pick=0, action="add"),
        _v(pick=1, action="none", when_note=""),
        _v(entry=99),
    ],
)
def test_an_unusable_answer_keeps_the_baseline(reply):
    verdict = parse_verdict(_verdict_ask(), reply)
    assert (verdict.pick, verdict.action) == (0, "none") and verdict.reason.startswith(UNUSABLE)


def test_an_ask_naming_a_real_entry_the_line_does_not_hold_is_refused(db):
    held = _entry(db)
    other = _entry(db, term="別の言葉", target="another word")
    assert _ask(db, _reply(held.id, [_opt()])) is not None
    assert _ask(db, _reply(other.id, [_opt()])) is None  # the line says あたしちゃん様, not 別の言葉
