import re

import pytest

from app.db.models import AiResponse, Job, Line, Project, Revision
from app.importer import ORPHANED
from app.qc.rules import BOX_OVERFLOW, JP_PUNCTUATION, apply_qc
from app.translation.escalate_apply import (
    BLOCKED_KIND,
    BLOCKED_NOTE,
    apply_blocked,
    NO_REASON_FLAG,
    NO_REASON_KEEP,
    NO_REASON_REWRITE,
    EscalateOutcome,
    apply_escalate,
)
from app.translation.runners import Reply
from tests.fixtures import SAMPLE_CONFIG

SEL = '[voice storage="s01"]Shirou, get down!'  # line 0 holds @voice storage="s01", which masks to [[T0]]
LONG = "Very long sentence that exceeds the line limit. " * 3
OLD_NOTE = "an older look"


def _flag(stage, note=OLD_NOTE):
    return {"stage": stage, "author": "someone", "note": note, "created_at": "2026-10-28T10:00:00Z"}


ALL_FLAGS = [_flag("review"), _flag("spot-check", "owner doubt"), _flag("fluency"), _flag("escalate")]


def _prepare(db, lines, *, translation=SEL, status="drafted", flags=(), box=None, ignored=()):
    """Line 0 with the given text, flags and box size, its QC computed from them."""
    if box:
        project = db.query(Project).one()
        project.chars_per_line, project.lines_per_box = box
    job = Job(stage="escalate")
    db.add(job)
    line = db.get(Line, lines[0].id)
    line.status, line.translation, line.flags, line.qc_ignored = status, translation, list(flags), list(ignored)
    apply_qc(line, SAMPLE_CONFIG)
    line.status = status  # apply_qc sends an accepted line with an issue back
    db.commit()
    return line, job


def _apply(db, line, job, reply, selected=None):
    return apply_escalate(
        db,
        line,
        reply,
        selected=line.translation if selected is None else selected,
        author="big-agent",
        job_id=job.id,
        config=SAMPLE_CONFIG,
    )


def _reply(action, text="", note="Settled from the scene."):
    return Reply(text, note, {"action": action})


def _stages(line):
    return sorted(f["stage"] for f in line.flags)


def _responses(db, line):
    return db.query(AiResponse).filter_by(line_id=line.id, stage="escalate").all()


def test_keep_clears_agent_flags_and_keeps_a_spot_check_one(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line, job = _prepare(db, lines, flags=ALL_FLAGS, box=(30, 2), translation=SEL + " " + LONG)
        issues_before = list(line.qc_issues)
        assert issues_before

        outcome = _apply(db, line, job, _reply("keep", note="It reads right."))

        assert outcome == EscalateOutcome("kept", "It reads right.", SEL + " " + LONG, SEL + " " + LONG)
        assert _stages(line) == ["spot-check"]
        assert line.status == "drafted" and line.translation == SEL + " " + LONG
        assert line.qc_issues == issues_before
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0
        (resp,) = _responses(db, line)
        assert (resp.action, resp.note, resp.job_id, resp.author, resp.revision_id) == (
            "kept",
            "It reads right.",
            job.id,
            "big-agent",
            None,
        )


def test_keep_with_no_note_is_saved_as_one_flag(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line, job = _prepare(db, lines, flags=ALL_FLAGS)

        outcome = _apply(db, line, job, _reply("keep", note=None))

        assert outcome == EscalateOutcome("flagged", NO_REASON_KEEP, SEL, SEL)
        assert _stages(line) == ["escalate", "spot-check"]
        assert next(f for f in line.flags if f["stage"] == "escalate")["note"] == NO_REASON_KEEP
        assert line.translation == SEL and line.status == "drafted"
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0
        (resp,) = _responses(db, line)
        assert (resp.action, resp.note, resp.revision_id) == ("flagged", NO_REASON_KEEP, None)


@pytest.mark.parametrize("text", ["[[T0]]Shirou, get down!", SEL])  # the masked view, and the text as stored
@pytest.mark.parametrize("note, action, flagged_note", [("Same words.", "kept", None), (None, "flagged", NO_REASON_KEEP)])
def test_a_rewrite_equal_to_the_current_text_is_a_keep(ctx_with_lines, text, note, action, flagged_note):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line, job = _prepare(db, lines, flags=[_flag("review")])

        outcome = _apply(db, line, job, _reply("rewrite", text, note))

        assert outcome == EscalateOutcome(action, note or flagged_note, SEL, SEL)
        assert line.translation == SEL
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0
        assert [r.action for r in _responses(db, line)] == [action]
        assert _stages(line) == (["escalate"] if action == "flagged" else [])


def test_a_rewrite_on_a_flagged_line_is_applied_when_it_adds_no_issue(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line, job = _prepare(db, lines, flags=ALL_FLAGS, box=(30, 2), translation=SEL + " " + LONG, ignored=[JP_PUNCTUATION])
        assert any(i["rule"] == BOX_OVERFLOW for i in line.qc_issues)

        outcome = _apply(db, line, job, _reply("rewrite", "[[T0]]Shirou, get down!", "Cut the filler."))

        assert outcome == EscalateOutcome("rewrote", "Cut the filler.", SEL + " " + LONG, SEL)
        assert line.translation == SEL and line.status == "drafted"
        assert _stages(line) == ["spot-check"]
        assert line.qc_ignored == [JP_PUNCTUATION]
        assert line.qc_status == "clean" and line.qc_issues == []
        (rev,) = db.query(Revision).filter_by(line_id=line.id).all()
        assert (rev.stage, rev.author, rev.job_id, rev.text) == ("escalate", "big-agent", job.id, SEL)
        (resp,) = _responses(db, line)
        assert (resp.action, resp.note, resp.revision_id, resp.job_id) == ("rewrote", "Cut the filler.", rev.id, job.id)
        assert rev.created_at == resp.created_at == line.updated_at


def test_a_flagged_line_keeps_a_rewrite_that_leaves_the_same_issue(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        old = SEL + " " + LONG
        line, job = _prepare(db, lines, flags=[_flag("review")], box=(30, 2), translation=old)

        outcome = _apply(db, line, job, _reply("rewrite", "[[T0]]" + LONG + "Again.", "Different words."))

        assert outcome.action == "rewrote"
        assert line.translation == '[voice storage="s01"]' + LONG + "Again."
        assert _stages(line) == []
        assert [i["rule"] for i in line.qc_issues] == [BOX_OVERFLOW]


@pytest.mark.parametrize(
    "box, rewrite, reason",
    [
        ((30, 2), "[[T0]]" + LONG, "it would add Too long for box"),
        (None, "Shirou, get down!", "it would add Missing"),  # the voice placeholder is gone
    ],
)
def test_a_rewrite_that_adds_an_issue_is_refused_into_a_flag(ctx_with_lines, box, rewrite, reason):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line, job = _prepare(db, lines, flags=ALL_FLAGS, box=box)
        assert line.qc_issues == []

        outcome = _apply(db, line, job, _reply("rewrite", rewrite, "Tighter."))

        assert line.translation == SEL and line.status == "drafted"
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0
        assert _stages(line) == ["escalate", "spot-check"]
        (escalate,) = [f for f in line.flags if f["stage"] == "escalate"]
        assert escalate["note"].startswith(f"Tighter. Not applied: {reason}")
        assert escalate["note"].endswith(f". Proposed: {rewrite}")
        assert escalate["author"] == "big-agent"
        assert outcome == EscalateOutcome("flagged", escalate["note"], SEL, SEL)
        (resp,) = _responses(db, line)
        assert (resp.action, resp.note, resp.revision_id) == ("flagged", escalate["note"], None)


def test_a_qc_only_line_takes_a_rewrite_that_clears_an_issue(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line, job = _prepare(db, lines, box=(30, 2), translation=SEL + " " + LONG)
        assert [i["rule"] for i in line.qc_issues] == [BOX_OVERFLOW]

        outcome = _apply(db, line, job, _reply("rewrite", "[[T0]]Shirou, get down!", "Shortened."))

        assert outcome.action == "rewrote" and line.translation == SEL
        assert line.qc_status == "clean" and line.status == "drafted"
        assert db.query(Revision).filter_by(line_id=line.id).count() == 1


def test_a_qc_only_line_refuses_a_rewrite_that_does_not_clear_the_issue(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        old = SEL + " " + LONG
        line, job = _prepare(db, lines, box=(30, 2), translation=old)

        outcome = _apply(db, line, job, _reply("rewrite", "[[T0]]" + LONG + "More.", "Reworded."))

        assert outcome.action == "flagged"
        assert "Not applied: it does not clear Too long for box" in outcome.note
        assert line.translation == old
        assert _stages(line) == ["escalate"]
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0


def test_a_qc_only_line_refuses_a_rewrite_that_clears_one_issue_and_adds_another(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        old = SEL + " " + LONG
        line, job = _prepare(db, lines, box=(30, 2), translation=old)

        outcome = _apply(db, line, job, _reply("rewrite", "Shirou, get down!", "Shortened."))  # drops the tag

        assert outcome.action == "flagged"
        assert "Not applied: it would add Missing" in outcome.note
        assert line.translation == old and _stages(line) == ["escalate"]


def test_a_line_with_no_flag_and_no_issue_takes_a_rewrite_that_adds_none(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line, job = _prepare(db, lines)
        assert line.qc_issues == [] and not line.flags

        outcome = _apply(db, line, job, _reply("rewrite", "[[T0]]Shirou, step back!", "Closer to the source."))

        assert outcome.action == "rewrote"
        assert line.translation == '[voice storage="s01"]Shirou, step back!'


def test_a_rewrite_with_no_note_is_saved_as_a_flag_with_the_proposed_text(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line, job = _prepare(db, lines, flags=ALL_FLAGS)

        outcome = _apply(db, line, job, _reply("rewrite", "[[T0]]Shirou, step back!", None))

        note = f"{NO_REASON_REWRITE} Proposed: [[T0]]Shirou, step back!"
        assert outcome == EscalateOutcome("flagged", note, SEL, SEL)
        assert line.translation == SEL
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0
        assert _stages(line) == ["escalate", "spot-check"]
        assert next(f for f in line.flags if f["stage"] == "escalate")["note"] == note
        assert [r.action for r in _responses(db, line)] == ["flagged"]


@pytest.mark.parametrize("note, expected", [("Who is speaking?", "Who is speaking?"), (None, NO_REASON_FLAG)])
def test_a_flag_replaces_the_older_agent_flags(ctx_with_lines, note, expected):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line, job = _prepare(db, lines, flags=ALL_FLAGS)

        outcome = _apply(db, line, job, _reply("flag", note=note))

        assert outcome == EscalateOutcome("flagged", expected, SEL, SEL)
        assert _stages(line) == ["escalate", "spot-check"]
        (escalate,) = [f for f in line.flags if f["stage"] == "escalate"]
        assert escalate["note"] == expected and escalate["author"] == "big-agent"
        assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", escalate["created_at"])
        assert line.status == "drafted" and line.translation == SEL
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0
        (resp,) = _responses(db, line)
        assert (resp.action, resp.note, resp.revision_id) == ("flagged", expected, None)


@pytest.mark.parametrize("status", ["accepted", "reviewed", "approved", "untranslated", ORPHANED])
@pytest.mark.parametrize("action", ["keep", "flag"])
def test_a_line_that_is_not_drafted_is_left_alone(ctx_with_lines, status, action):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line, job = _prepare(db, lines, status=status, flags=[_flag("review")])

        assert _apply(db, line, job, _reply(action)) is None

        assert line.status == status and line.translation == SEL and _stages(line) == ["review"]
        assert _responses(db, line) == []


def test_a_line_edited_meanwhile_is_left_alone(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line, job = _prepare(db, lines, flags=[_flag("review")])

        assert _apply(db, line, job, _reply("keep"), selected="The text that was sent.") is None

        assert line.translation == SEL and _stages(line) == ["review"]
        assert _responses(db, line) == []
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0


@pytest.mark.parametrize("reply", [Reply("x", "n", {"action": "merge"}), Reply("x", "n", {}), _reply("rewrite", "  ", "n")])
def test_an_unknown_action_or_a_rewrite_with_no_text_writes_nothing(ctx_with_lines, reply):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line, job = _prepare(db, lines, flags=[_flag("review")])

        assert _apply(db, line, job, reply) is None

        assert line.translation == SEL and _stages(line) == ["review"]
        assert _responses(db, line) == []
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0


@pytest.mark.parametrize("action,text,note,expected", [
    ("keep", "", "fine", "fine"),
    ("rewrite", "[[T0]]Shirou, step back!", "fine", "fine"),
    ("flag", "", "fine", "fine"),
    ("keep", "", None, NO_REASON_KEEP),
    ("rewrite", "Shirou, get down!", "fine", "fine Not applied: it would add Missing voice tag. Proposed: Shirou, get down!"),
])
@pytest.mark.parametrize("sentence", [None, "(Answered with no context.)"])
def test_answered_with_is_appended_to_saved_notes(ctx_with_lines, action, text, note, expected, sentence):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line, job = _prepare(db, lines, flags=ALL_FLAGS)
        outcome = _apply(db, line, job, Reply(text, note, {"action": action}, answered_with=sentence))
        saved = _responses(db, line)[0].note
        assert saved == expected + (" " + sentence if sentence else "")
        assert outcome.note == saved
        if outcome.action == "flagged":
            assert next(f for f in line.flags if f["stage"] == "escalate")["note"] == saved
        if action == "keep" and note is None:
            assert outcome.action == "flagged"


def test_an_answered_with_key_in_the_models_extra_is_ignored(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line, job = _prepare(db, lines, flags=ALL_FLAGS)
        reply = Reply("", "fine", {"action": "keep", "answered_with": "(Answered with SPOOF.)"})
        assert reply.answered_with is None
        outcome = _apply(db, line, job, reply)
        assert _responses(db, line)[0].note == "fine"
        assert outcome.note == "fine"


def test_apply_blocked_writes_a_blocked_answer_and_flag(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line, job = _prepare(db, lines, box=(30, 2), translation=SEL + LONG)
        issues = list(line.qc_issues)
        outcome = apply_blocked(db, line, selected=line.translation, author="big-agent", job_id=job.id)
        assert outcome == EscalateOutcome("blocked", BLOCKED_NOTE, SEL + LONG, SEL + LONG)
        (response,) = _responses(db, line)
        assert (response.action, response.note, response.author, response.job_id, response.revision_id) == ("blocked", BLOCKED_NOTE, "big-agent", job.id, None)
        (flag,) = line.flags
        assert flag == {"stage": "escalate", "kind": BLOCKED_KIND, "author": "big-agent", "note": BLOCKED_NOTE, "created_at": response.created_at.strftime("%Y-%m-%dT%H:%M:%SZ")}
        assert line.updated_at == response.created_at
        assert (line.translation, line.status, line.qc_issues) == (SEL + LONG, "drafted", issues)


def test_apply_blocked_keeps_a_review_flag_and_replaces_an_older_blocked_flag(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        review = _flag("review")
        old = {**_flag("escalate"), "kind": BLOCKED_KIND}
        line, job = _prepare(db, lines, flags=[review, old])
        apply_blocked(db, line, selected=SEL, author="big-agent", job_id=job.id)
        assert line.flags[0] == review
        assert len(line.flags) == 2 and line.flags[1]["kind"] == BLOCKED_KIND
        assert line.flags[1]["note"] == BLOCKED_NOTE


def test_a_later_keep_clears_the_blocked_flag_and_keeps_a_spot_check_flag(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        spot_check = _flag("spot-check")
        line, job = _prepare(db, lines, flags=[spot_check, {**_flag("escalate"), "kind": BLOCKED_KIND}])
        _apply(db, line, job, _reply("keep", note="It reads right."))
        assert line.flags == [spot_check]


@pytest.mark.parametrize("status,selected", [("reviewed", SEL), ("drafted", "changed")])
def test_apply_blocked_writes_nothing_on_a_changed_line(ctx_with_lines, status, selected):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        flags = [_flag("review")]
        line, job = _prepare(db, lines, status=status, flags=flags)
        assert apply_blocked(db, line, selected=selected, author="big-agent", job_id=job.id) is None
        assert line.flags == flags and _responses(db, line) == []


def test_escalate_admits_a_backed_new_form(ctx_with_lines):
    from app.db.models import GlossaryEntry, GlossaryForm, TermNote
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        entry = GlossaryEntry(source_term="あたし", target_term="Atashi-chan-sama", kind="flexible")
        db.add(entry); db.flush()
        db.add(TermNote(entry_id=entry.id, line_id=line.id, note="boasting"))
        line.status, line.translation = "drafted", "Atashi-chan-sama is here"
        apply_qc(line, SAMPLE_CONFIG); db.commit()
        reply = Reply("the great me is here", "A boast", {"action":"rewrite", "new_form":{"entry":entry.id,"form":"the great me","reason":"a boast"}})
        result = apply_escalate(db, line, reply, selected=line.translation, author="big-agent", job_id=None, config=SAMPLE_CONFIG)
        assert result.action == "rewrote"
        form = db.query(GlossaryForm).filter_by(entry_id=entry.id).one()
        assert (form.status, form.origin, form.line_id, form.draft_note) == ("pending", "escalate", line.id, "boasting")


def test_escalate_refuses_an_unbacked_new_form(ctx_with_lines):
    from app.db.models import GlossaryEntry, GlossaryForm
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        entry = GlossaryEntry(source_term="あたし", target_term="Atashi-chan-sama", kind="flexible")
        db.add(entry); db.flush()
        line.status, line.translation = "drafted", "Atashi-chan-sama is here"
        apply_qc(line, SAMPLE_CONFIG); db.commit()
        reply = Reply("the great me is here", "A boast", {"action":"rewrite", "new_form":{"entry":entry.id,"form":"the great me","reason":"a boast"}})
        result = apply_escalate(db, line, reply, selected=line.translation, author="big-agent", job_id=None, config=SAMPLE_CONFIG)
        assert result.action == "flagged"
        assert "Not applied: new form refused: no Draft note on this line backs it" in result.note
        assert line.translation == "Atashi-chan-sama is here"
        assert db.query(GlossaryForm).count() == 0


def test_escalate_apply_held_you_line_is_clean(ctx_with_lines):
    from tests.fixtures import held_you_scene

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        held_you_scene(db, db.get(Line, lines[0].id), db.get(Line, lines[1].id))
        line, job = _prepare(db, lines, translation='"In his room."')
        assert line.qc_status != "clean"

        outcome = _apply(db, line, job, _reply("rewrite", '"In your room."'))

        assert outcome.action == "rewrote"
        assert line.translation == '"In your room."' and line.qc_status == "clean"


@pytest.mark.parametrize("flags", [(), ALL_FLAGS])
def test_a_rewrite_that_clears_the_last_error_may_lose_a_heart(ctx_with_lines, flags):
    """Refused, the line would stay Japanese in the game."""
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        first = db.get(Line, lines[0].id)
        first.source_raw = first.source_raw.replace("「", "「♥")  # before the text: code cannot place it
        line, job = _prepare(db, lines, flags=flags, translation="Shirou, get down!♥")  # its voice tag is missing
        assert line.qc_status == "error"

        outcome = _apply(db, line, job, _reply("rewrite", "[[T0]]Shirou, get down!"))

        assert (outcome.action, line.translation) == ("rewrote", SEL)
        assert [i["rule"] for i in line.qc_issues] == ["MISSING_SYMBOL"]
