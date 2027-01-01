from datetime import UTC, datetime
import re
import pytest

from app.db.models import AiResponse, GlossaryEntry, GlossaryForm, Job, Line, Project, Revision, TermNote
from app.importer import ORPHANED
from app.qc.rules import BOX_OVERFLOW, JP_PUNCTUATION, apply_qc
from app.translation.fluency import FluencyOutcome, apply_fluency
from app.translation.runners import Reply
from tests.fixtures import SAMPLE_CONFIG


def test_fluency_apply_keep_writes_ai_response_and_no_revision(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        job = Job(stage="fluency")
        db.add(job)
        db.flush()

        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Line 1 translation"
        db.commit()

        outcome = apply_fluency(
            db,
            line,
            Reply(text="", note="Reads well", extra={"action": "keep"}),
            selected="Line 1 translation",
            author="polisher",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=False,
            glossary_targets=(),
            standalone_honorifics=True,
        )

        assert outcome == FluencyOutcome(
            action="kept",
            note="Reads well",
            before="Line 1 translation",
            after="Line 1 translation",
        )
        assert line.status == "drafted"
        assert line.translation == "Line 1 translation"
        assert not line.flags

        # No revision created
        revisions = db.query(Revision).filter_by(line_id=line.id).all()
        assert len(revisions) == 0

        # AiResponse created
        responses = db.query(AiResponse).filter_by(line_id=line.id, stage="fluency").all()
        assert len(responses) == 1
        resp = responses[0]
        assert resp.action == "kept"
        assert resp.author == "polisher"
        assert resp.job_id == job.id
        assert resp.note == "Reads well"
        assert resp.revision_id is None


def test_fluency_apply_rewrite_equal_to_current_is_treated_as_keep(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        job = Job(stage="fluency")
        db.add(job)
        db.flush()

        line = db.get(Line, lines[0].id)
        line.status, line.translation = "drafted", '[voice storage="s01"]Shirou, get down!'
        db.commit()

        outcome = apply_fluency(
            db,
            line,
            Reply(text="[[T0]]Shirou, get down!", note="Rewrote to same", extra={"action": "rewrite"}),
            selected='[voice storage="s01"]Shirou, get down!',
            author="polisher",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=False,
            glossary_targets=(),
            standalone_honorifics=True,
        )

        assert outcome == FluencyOutcome(
            action="kept",
            note="Rewrote to same",
            before='[voice storage="s01"]Shirou, get down!',
            after='[voice storage="s01"]Shirou, get down!',
        )
        assert line.status == "drafted"
        assert line.translation == '[voice storage="s01"]Shirou, get down!'

        # No revision created
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0

        # AiResponse action is kept
        responses = db.query(AiResponse).filter_by(line_id=line.id, stage="fluency").all()
        assert len(responses) == 1
        assert responses[0].action == "kept"
        assert responses[0].revision_id is None


def test_fluency_apply_rewrite_passes_guard_and_qc(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        job = Job(stage="fluency")
        db.add(job)
        db.flush()

        # line 0 has @voice storage="s01" which masks to [[T0]]
        line = db.get(Line, lines[0].id)
        line.status, line.translation = "drafted", '[voice storage="s01"]Aya-san, let us go!'
        line.qc_ignored = [JP_PUNCTUATION]
        db.commit()

        outcome = apply_fluency(
            db,
            line,
            Reply(text="[[T0]]Aya-san, let's head out!", note="More natural", extra={"action": "rewrite"}),
            selected='[voice storage="s01"]Aya-san, let us go!',
            author="polisher",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=False,
            glossary_targets=("Aya",),
            standalone_honorifics=True,
        )

        assert outcome.action == "rewrote"
        assert outcome.note == "More natural"
        assert outcome.before == '[voice storage="s01"]Aya-san, let us go!'
        assert outcome.after == '[voice storage="s01"]Aya-san, let\'s head out!'

        assert line.status == "drafted"
        assert line.translation == outcome.after
        assert line.qc_ignored == [JP_PUNCTUATION]

        # Revision created
        revisions = db.query(Revision).filter_by(line_id=line.id, stage="fluency").all()
        assert len(revisions) == 1
        rev = revisions[0]
        assert rev.text == outcome.after
        assert rev.author == "polisher"
        assert rev.job_id == job.id

        # AiResponse created
        responses = db.query(AiResponse).filter_by(line_id=line.id, stage="fluency").all()
        assert len(responses) == 1
        resp = responses[0]
        assert resp.action == "rewrote"
        assert resp.author == "polisher"
        assert resp.job_id == job.id
        assert resp.note == "More natural"
        assert resp.revision_id == rev.id


def test_fluency_apply_accepted_line_rewritten_goes_back_to_drafted(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        job = Job(stage="fluency")
        db.add(job)
        db.flush()

        line = db.get(Line, lines[0].id)
        line.status, line.translation = "accepted", '[voice storage="s01"]Aya-san, let us go!'
        db.commit()

        outcome = apply_fluency(
            db,
            line,
            Reply(text="[[T0]]Aya-san, let's head out!", note="Better flow", extra={"action": "rewrite"}),
            selected='[voice storage="s01"]Aya-san, let us go!',
            author="polisher",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=True,
            glossary_targets=(),
            standalone_honorifics=True,
        )

        assert outcome.action == "rewrote"
        assert line.status == "drafted"
        assert line.translation == '[voice storage="s01"]Aya-san, let\'s head out!'

        revisions = db.query(Revision).filter_by(line_id=line.id, stage="fluency").all()
        assert len(revisions) == 1
        assert revisions[0].text == line.translation

        responses = db.query(AiResponse).filter_by(line_id=line.id, stage="fluency").all()
        assert len(responses) == 1
        assert responses[0].action == "rewrote"


def test_fluency_apply_guard_trip_on_drafted_line_flags_and_keeps_drafted(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        job = Job(stage="fluency")
        db.add(job)
        db.flush()

        line = db.get(Line, lines[0].id)
        line.status, line.translation = "drafted", '[voice storage="s01"]Aya-san, let us go!'
        db.commit()

        # Drops Aya-san honorific
        outcome = apply_fluency(
            db,
            line,
            Reply(text="[[T0]]Aya, let's go!", note="Dropped suffix", extra={"action": "rewrite"}),
            selected='[voice storage="s01"]Aya-san, let us go!',
            author="polisher",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=False,
            glossary_targets=(),
            standalone_honorifics=True,
        )

        assert outcome.action == "flagged"
        assert outcome.before == '[voice storage="s01"]Aya-san, let us go!'
        assert outcome.after == '[voice storage="s01"]Aya-san, let us go!'
        assert "Aya-san" in outcome.note
        assert "[[T0]]Aya, let's go!" in outcome.note

        assert line.status == "drafted"
        assert line.translation == '[voice storage="s01"]Aya-san, let us go!'

        # Flags entry added
        assert len(line.flags) == 1
        flag = line.flags[0]
        assert flag["stage"] == "fluency"
        assert flag["author"] == "polisher"
        assert flag["note"] == outcome.note
        assert "[[T0]]" in flag["note"]
        assert 'storage="s01"' not in flag["note"]
        assert re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", flag["created_at"])

        # No revision created
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0

        # AiResponse action is flagged
        responses = db.query(AiResponse).filter_by(line_id=line.id, stage="fluency").all()
        assert len(responses) == 1
        assert responses[0].action == "flagged"
        assert responses[0].note == outcome.note
        assert responses[0].revision_id is None


def test_fluency_apply_guard_trip_on_accepted_line_leaves_accepted_no_flag_outcome_flagged(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        job = Job(stage="fluency")
        db.add(job)
        db.flush()

        line = db.get(Line, lines[0].id)
        line.status, line.translation = "accepted", '[voice storage="s01"]Aya-san, let us go!'
        db.commit()

        # Drops Aya-san honorific
        outcome = apply_fluency(
            db,
            line,
            Reply(text="[[T0]]Aya, let's go!", note="Dropped suffix", extra={"action": "rewrite"}),
            selected='[voice storage="s01"]Aya-san, let us go!',
            author="polisher",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=True,
            glossary_targets=(),
            standalone_honorifics=True,
        )

        # Outcome action is "flagged" so Decisions event is logged
        assert outcome.action == "flagged"
        assert "Aya-san" in outcome.note
        assert "[[T0]]Aya, let's go!" in outcome.note

        # Line remains accepted and has NO flags entry (Option B)
        assert line.status == "accepted"
        assert line.translation == '[voice storage="s01"]Aya-san, let us go!'
        assert not line.flags

        # No revision created
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0

        # AiResponse action is "kept"
        responses = db.query(AiResponse).filter_by(line_id=line.id, stage="fluency").all()
        assert len(responses) == 1
        assert responses[0].action == "kept"
        assert responses[0].note == outcome.note
        assert responses[0].revision_id is None


def test_fluency_apply_model_flag_on_drafted_line(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        job = Job(stage="fluency")
        db.add(job)
        db.flush()

        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Line 1 translation"
        db.commit()

        outcome = apply_fluency(
            db,
            line,
            Reply(text="", note="Unclear nuance in English", extra={"action": "flag"}),
            selected="Line 1 translation",
            author="polisher",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=False,
            glossary_targets=(),
            standalone_honorifics=True,
        )

        assert outcome == FluencyOutcome(
            action="flagged",
            note="Unclear nuance in English",
            before="Line 1 translation",
            after="Line 1 translation",
        )
        assert line.status == "drafted"
        assert len(line.flags) == 1
        assert line.flags[0]["stage"] == "fluency"
        assert line.flags[0]["author"] == "polisher"
        assert line.flags[0]["note"] == "Unclear nuance in English"

        # No revision created
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0

        # AiResponse action is flagged
        responses = db.query(AiResponse).filter_by(line_id=line.id, stage="fluency").all()
        assert len(responses) == 1
        assert responses[0].action == "flagged"
        assert responses[0].note == "Unclear nuance in English"
        assert responses[0].revision_id is None


def test_fluency_apply_model_flag_on_accepted_line_leaves_accepted_no_flag_outcome_flagged(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        job = Job(stage="fluency")
        db.add(job)
        db.flush()

        line = db.get(Line, lines[1].id)
        line.status, line.translation = "accepted", "Line 1 translation"
        db.commit()

        outcome = apply_fluency(
            db,
            line,
            Reply(text="", note="Awkward phrasing", extra={"action": "flag"}),
            selected="Line 1 translation",
            author="polisher",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=True,
            glossary_targets=(),
            standalone_honorifics=True,
        )

        assert outcome == FluencyOutcome(
            action="flagged",
            note="Awkward phrasing",
            before="Line 1 translation",
            after="Line 1 translation",
        )
        assert line.status == "accepted"
        assert not line.flags

        # No revision created
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0

        # AiResponse action is kept
        responses = db.query(AiResponse).filter_by(line_id=line.id, stage="fluency").all()
        assert len(responses) == 1
        assert responses[0].action == "kept"
        assert responses[0].note == "Awkward phrasing"
        assert responses[0].revision_id is None


def test_fluency_apply_rewrite_adding_qc_issue_is_kept_and_names_issue(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        job = Job(stage="fluency")
        db.add(job)
        db.flush()

        project = db.query(Project).one()
        project.chars_per_line = 30
        project.lines_per_box = 2

        line = db.get(Line, lines[0].id)
        line.status, line.translation = "accepted", '[voice storage="s01"]Short text'
        line.qc_status = "clean"
        line.qc_issues = []
        db.commit()

        # Rewrite is way too long for a 30-char, 2-line box
        too_long = "[[T0]]" + ("Very long sentence that exceeds the line limit by far. " * 3)
        outcome = apply_fluency(
            db,
            line,
            Reply(text=too_long, note="Expanded prose", extra={"action": "rewrite"}),
            selected='[voice storage="s01"]Short text',
            author="polisher",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=True,
            glossary_targets=(),
            standalone_honorifics=True,
        )

        assert outcome.action == "kept"
        assert "Too long for box" in outcome.note or "BOX_OVERFLOW" in outcome.note
        assert line.status == "accepted"
        assert line.translation == '[voice storage="s01"]Short text'
        assert not line.flags

        # No revision created
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0

        # AiResponse action is kept
        responses = db.query(AiResponse).filter_by(line_id=line.id, stage="fluency").all()
        assert len(responses) == 1
        assert responses[0].action == "kept"
        assert outcome.note == responses[0].note


def test_fluency_apply_rewrite_keeping_old_qc_issue_is_applied(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        job = Job(stage="fluency")
        db.add(job)
        db.flush()

        project = db.query(Project).one()
        project.chars_per_line = 30
        project.lines_per_box = 2

        line = db.get(Line, lines[0].id)
        old_long = '[voice storage="s01"]' + ("Very long sentence that exceeds the line limit. " * 3)
        line.status, line.translation = "drafted", old_long
        apply_qc(line, SAMPLE_CONFIG)
        assert line.qc_status == "warning"
        assert any(i.get("rule") == BOX_OVERFLOW for i in line.qc_issues)
        db.commit()

        # Rewrite also exceeds the box, but doesn't add any *new* issue
        new_long = "[[T0]]" + ("Another long sentence that exceeds the line limit. " * 3)
        outcome = apply_fluency(
            db,
            line,
            Reply(text=new_long, note="Different long phrasing", extra={"action": "rewrite"}),
            selected=old_long,
            author="polisher",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=False,
            glossary_targets=(),
            standalone_honorifics=True,
        )

        assert outcome.action == "rewrote"
        assert line.status == "drafted"
        assert line.translation != old_long

        revisions = db.query(Revision).filter_by(line_id=line.id, stage="fluency").all()
        assert len(revisions) == 1
        assert revisions[0].text == line.translation


def test_fluency_apply_flag_note_holds_masked_tag_not_unmasked(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        job = Job(stage="fluency")
        db.add(job)
        db.flush()

        line = db.get(Line, lines[0].id)
        line.status, line.translation = "drafted", '[voice storage="s01"]Senpai!'
        db.commit()

        outcome = apply_fluency(
            db,
            line,
            Reply(text="[[T0]]Upperclassman!", note="Replaced honorific", extra={"action": "rewrite"}),
            selected='[voice storage="s01"]Senpai!',
            author="polisher",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=False,
            glossary_targets=(),
            standalone_honorifics=True,
        )

        assert outcome.action == "flagged"
        # Proposed text in note must have [[T0]], never [voice storage="s01"]
        assert "[[T0]]Upperclassman!" in outcome.note
        assert '[voice storage="s01"]' not in outcome.note
        assert len(line.flags) == 1
        assert "[[T0]]Upperclassman!" in line.flags[0]["note"]
        assert '[voice storage="s01"]' not in line.flags[0]["note"]


def _rewrite(db, line, *, text, glossary_targets=(), form_groups=(), standalone_honorifics=True):
    """Applies a rewrite reply to a drafted line, selected being the line's current translation."""
    return apply_fluency(
        db,
        line,
        Reply(text=text, note="Smoother", extra={"action": "rewrite"}),
        selected=line.translation,
        author="polisher",
        job_id=None,
        config=SAMPLE_CONFIG,
        include_accepted=False,
        glossary_targets=glossary_targets,
        form_groups=form_groups,
        standalone_honorifics=standalone_honorifics,
    )


def test_fluency_apply_guard_reads_the_masked_view_so_a_dropped_tag_trips_it(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        # line 0's source has a voice tag, which masks to [[T0]]; the reply leaves it out
        line = db.get(Line, lines[0].id)
        line.status, line.translation = "drafted", '[voice storage="s01"]Aya-san, let us go!'
        db.commit()

        outcome = _rewrite(db, line, text="Aya-san, let's go!")

        # the guard stops it (not QC, which would say "QC: would add ..."), and the note shows the masked draft's tag
        assert outcome.action == "flagged"
        assert outcome.note == "Dropped placeholder [[T0]]; proposed: Aya-san, let's go!"
        assert line.translation == '[voice storage="s01"]Aya-san, let us go!'
        assert [f["note"] for f in line.flags] == [outcome.note]
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0
        responses = db.query(AiResponse).filter_by(line_id=line.id, stage="fluency").all()
        assert [(r.action, r.note) for r in responses] == [("flagged", outcome.note)]


def test_fluency_apply_passes_glossary_targets_to_the_guard(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Touko arrived today."
        db.commit()

        outcome = _rewrite(db, line, text="She arrived today.", glossary_targets=("Touko",))

        assert outcome.action == "flagged"
        assert outcome.note == "Dropped glossary term Touko; proposed: She arrived today."
        assert line.translation == "Touko arrived today."
        assert len(line.flags) == 1
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0

        # the same rewrite with no glossary target is applied
        line.flags = []
        applied = _rewrite(db, line, text="She arrived today.")
        assert applied.action == "rewrote"
        assert line.translation == "She arrived today."


def test_apply_fluency_passes_form_groups_to_the_guard(ctx_with_lines):
    ctx, lines = ctx_with_lines
    group = ("Atashi-chan-sama", "the great me")
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "That's why Atashi-chan-sama got asked."
        db.commit()

        outcome = _rewrite(
            db, line,
            text="That's why the great me got dragged into this.",
            form_groups=[group],
        )

        assert outcome.action == "rewrote"
        assert line.translation == "That's why the great me got dragged into this."


@pytest.mark.parametrize(
    ("standalone_honorifics", "action"),
    [(True, "flagged"), (False, "rewrote")],
)
def test_fluency_apply_passes_standalone_honorifics_setting_to_the_guard(
    ctx_with_lines, standalone_honorifics, action
):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Senpai, wait!"
        db.commit()

        outcome = _rewrite(db, line, text="Hey, wait!", standalone_honorifics=standalone_honorifics)

        assert outcome.action == action
        if action == "flagged":
            assert outcome.note == "Dropped standalone honorific Senpai; proposed: Hey, wait!"
            assert line.translation == "Senpai, wait!"
        else:
            assert line.translation == "Hey, wait!"


def test_fluency_apply_returns_none_on_edited_reviewed_approved_orphaned_or_mismatched(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        # 1. Approved line returns None
        l_app = db.get(Line, lines[0].id)
        assert l_app.status == "approved"
        out = apply_fluency(
            db,
            l_app,
            Reply(text="Any", note="n", extra={"action": "keep"}),
            selected=l_app.translation,
            author="polisher",
            job_id=None,
            config=SAMPLE_CONFIG,
            include_accepted=True,
            glossary_targets=(),
            standalone_honorifics=True,
        )
        assert out is None

        # 2. Reviewed line returns None
        l_rev = db.get(Line, lines[1].id)
        l_rev.status, l_rev.translation = "reviewed", "Rev"
        db.commit()
        out = apply_fluency(
            db,
            l_rev,
            Reply(text="Any", note="n", extra={"action": "keep"}),
            selected="Rev",
            author="polisher",
            job_id=None,
            config=SAMPLE_CONFIG,
            include_accepted=True,
            glossary_targets=(),
            standalone_honorifics=True,
        )
        assert out is None

        # 3. Orphaned line returns None
        l_orph = db.get(Line, lines[2].id)
        l_orph.status, l_orph.translation = ORPHANED, "Orphaned text"
        db.commit()
        out = apply_fluency(
            db,
            l_orph,
            Reply(text="Any", note="n", extra={"action": "keep"}),
            selected="Orphaned text",
            author="polisher",
            job_id=None,
            config=SAMPLE_CONFIG,
            include_accepted=True,
            glossary_targets=(),
            standalone_honorifics=True,
        )
        assert out is None

        # 4. Changed translation returns None
        l_diff = db.get(Line, lines[3].id)
        l_diff.status, l_diff.translation = "drafted", "Current text"
        db.commit()
        out = apply_fluency(
            db,
            l_diff,
            Reply(text="Any", note="n", extra={"action": "keep"}),
            selected="Old text before edit",
            author="polisher",
            job_id=None,
            config=SAMPLE_CONFIG,
            include_accepted=True,
            glossary_targets=(),
            standalone_honorifics=True,
        )
        assert out is None

        # 5. Accepted line with include_accepted=False returns None
        l_acc = db.get(Line, lines[4].id)
        l_acc.status, l_acc.translation = "accepted", "Accepted text"
        db.commit()
        out = apply_fluency(
            db,
            l_acc,
            Reply(text="Any", note="n", extra={"action": "keep"}),
            selected="Accepted text",
            author="polisher",
            job_id=None,
            config=SAMPLE_CONFIG,
            include_accepted=False,
            glossary_targets=(),
            standalone_honorifics=True,
        )
        assert out is None

        # 6. Empty selected returns None
        out = apply_fluency(
            db,
            l_diff,
            Reply(text="Any", note="n", extra={"action": "keep"}),
            selected="",
            author="polisher",
            job_id=None,
            config=SAMPLE_CONFIG,
            include_accepted=True,
            glossary_targets=(),
            standalone_honorifics=True,
        )
        assert out is None

        # Ensure no revisions or responses were written
        assert db.query(Revision).filter(Revision.line_id.in_([l_app.id, l_rev.id, l_orph.id, l_diff.id, l_acc.id])).count() == 0
        assert db.query(AiResponse).filter(AiResponse.line_id.in_([l_app.id, l_rev.id, l_orph.id, l_diff.id, l_acc.id])).count() == 0


@pytest.mark.parametrize(
    "reply",
    [
        Reply("Draft shaped", "note"),  # no action
        Reply("", None),  # no action, no text
        Reply("x", None, {"action": "walk"}),  # unknown action
        Reply("", "note", {"action": "rewrite"}),  # textless rewrite
        Reply("   ", "note", {"action": "rewrite"}),  # blank rewrite
        Reply("text", "", {"action": "flag"}),  # noteless flag
        Reply("text", None, {"action": "flag"}),  # None note flag
    ],
)
def test_fluency_apply_without_valid_action_or_payload_writes_nothing(ctx_with_lines, reply):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Line 1 translation"
        db.commit()

        out = apply_fluency(
            db,
            line,
            reply,
            selected="Line 1 translation",
            author="polisher",
            job_id=None,
            config=SAMPLE_CONFIG,
            include_accepted=False,
            glossary_targets=(),
            standalone_honorifics=True,
        )

        assert out is None
        assert line.translation == "Line 1 translation" and line.status == "drafted" and not line.flags
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0
        assert db.query(AiResponse).filter_by(line_id=line.id).count() == 0


def test_a_backed_new_form_is_saved_and_pending(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        entry = GlossaryEntry(source_term="あたし", target_term="Atashi-chan-sama", kind="flexible")
        db.add(entry); db.flush()
        db.add(TermNote(entry_id=entry.id, line_id=line.id, note="boasting"))
        line.source_raw = "あたしちゃん様はここ"
        line.status, line.translation = "drafted", "Atashi-chan-sama is here"
        db.flush(); apply_qc(line, SAMPLE_CONFIG); db.commit()
        outcome = apply_fluency(db, line, Reply("the great me is here", "More natural", {"action":"rewrite", "new_form":{"entry":entry.id,"form":"the great me","reason":"a boast"}}), selected=line.translation, author="polisher", job_id=None, config=SAMPLE_CONFIG, include_accepted=False, glossary_targets=(), form_groups=(("Atashi-chan-sama",),), standalone_honorifics=True)
        assert outcome.action == "rewrote"
        form = db.query(GlossaryForm).filter_by(entry_id=entry.id).one()
        assert (form.status, form.origin, form.line_id, form.draft_note) == ("pending", "fluency", line.id, "boasting")
        assert not line.qc_issues


def test_an_unbacked_new_form_flags_the_line(ctx_with_lines):
    from app.db.models import GlossaryEntry, GlossaryForm
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        entry = GlossaryEntry(source_term="あたし", target_term="Atashi-chan-sama", kind="flexible")
        db.add(entry); db.flush()
        line.status, line.translation = "drafted", "Atashi-chan-sama is here"
        apply_qc(line, SAMPLE_CONFIG); db.commit()
        result = apply_fluency(db, line, Reply("the great me is here", "A boast", {"action":"rewrite", "new_form":{"entry":entry.id,"form":"the great me","reason":"a boast"}}), selected=line.translation, author="polisher", job_id=None, config=SAMPLE_CONFIG, include_accepted=False, glossary_targets=(), form_groups=(("Atashi-chan-sama",),), standalone_honorifics=True)
        assert result.action == "flagged"
        assert "New form refused: no Draft note on this line backs it" in result.note
        assert line.translation == "Atashi-chan-sama is here"
        assert db.query(GlossaryForm).count() == 0


def test_a_second_chunk_sees_the_first_chunks_form(ctx_with_lines):
    from app.db.models import GlossaryEntry, GlossaryForm, TermNote
    from app.glossary_forms import forms_of
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        entry = GlossaryEntry(source_term="あたし", target_term="Atashi-chan-sama", kind="flexible")
        db.add(entry); db.flush()
        for row in lines[1:3]:
            line = db.get(Line, row.id)
            db.add(TermNote(entry_id=entry.id, line_id=line.id, note="boasting"))
            line.source_raw = "あたしちゃん様はここ"
            line.status, line.translation = "drafted", "Atashi-chan-sama is here"
            apply_qc(line, SAMPLE_CONFIG)
        db.commit()
        first = db.get(Line, lines[1].id)
        first_result = apply_fluency(db, first, Reply("the great me is here", "Boast", {"action":"rewrite", "new_form":{"entry":entry.id,"form":"the great me","reason":"a boast"}}), selected=first.translation, author="polisher", job_id=None, config=SAMPLE_CONFIG, include_accepted=False, glossary_targets=(), form_groups=(forms_of(db, entry),), standalone_honorifics=True)
        assert first_result.action == "rewrote"
        second = db.get(Line, lines[2].id)
        second_result = apply_fluency(db, second, Reply("The Great Me is here", "Same boast", {"action":"rewrite", "new_form":{"entry":entry.id,"form":"THE GREAT ME","reason":"a boast"}}), selected=second.translation, author="polisher", job_id=None, config=SAMPLE_CONFIG, include_accepted=False, glossary_targets=(), form_groups=(forms_of(db, entry),), standalone_honorifics=True)
        assert second_result.action == "rewrote"
        assert db.query(GlossaryForm).filter_by(entry_id=entry.id).count() == 1


def test_a_fifth_form_flags_the_line_and_keeps_its_existing_wording(ctx_with_lines):
    from app.db.models import GlossaryEntry, GlossaryForm, TermNote
    from app.glossary_forms import FORM_CAP
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        entry = GlossaryEntry(source_term="あたし", target_term="Atashi-chan-sama", kind="flexible")
        db.add(entry); db.flush()
        db.add_all([
            GlossaryForm(entry_id=entry.id, text=f"listed {n}", status="listed", origin="owner")
            for n in range(FORM_CAP - 2)
        ])
        db.add(GlossaryForm(entry_id=entry.id, text="pending", status="pending", origin="fluency"))
        db.add(TermNote(entry_id=entry.id, line_id=line.id, note="boasting"))
        line.status, line.translation = "drafted", "Atashi-chan-sama is here"
        apply_qc(line, SAMPLE_CONFIG); db.commit()
        result = apply_fluency(db, line, Reply("the great me is here", "A boast", {"action":"rewrite", "new_form":{"entry":entry.id,"form":"the great me","reason":"a boast"}}), selected=line.translation, author="polisher", job_id=None, config=SAMPLE_CONFIG, include_accepted=False, glossary_targets=(), form_groups=((entry.target_term,),), standalone_honorifics=True)
        assert result.action == "flagged"
        assert line.translation == "Atashi-chan-sama is here"
        assert "New form refused: entry " + str(entry.id) + " already has 4 forms" in result.note
        assert db.query(GlossaryForm).filter_by(entry_id=entry.id).count() == FORM_CAP - 1


@pytest.mark.parametrize('other_kind', ['fixed', 'flexible'])
def test_new_form_does_not_relax_an_overlapping_other_entry(ctx_with_lines, other_kind):
    from app.glossary_forms import guard_terms
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        entry = GlossaryEntry(source_term='first', target_term='Shared', kind='flexible')
        other = GlossaryEntry(source_term='second', target_term='Shared', kind=other_kind)
        db.add_all([entry, other]); db.flush()
        db.add(TermNote(entry_id=entry.id, line_id=line.id, note='backed'))
        line.source_raw = 'first and second'
        line.status, line.translation = 'drafted', 'Shared is here'
        apply_qc(line, SAMPLE_CONFIG); db.commit()
        targets, groups = guard_terms(db, 'first and second')
        result = apply_fluency(db, line, Reply('Alternative is here', 'Edit', {'action': 'rewrite', 'new_form': {'entry': entry.id, 'form': 'Alternative', 'reason': 'backed'}}), selected=line.translation, author='polisher', job_id=None, config=SAMPLE_CONFIG, include_accepted=False, glossary_targets=targets, form_groups=groups, standalone_honorifics=True)
        assert result.action == 'flagged'
        assert db.query(GlossaryForm).filter_by(entry_id=entry.id).count() == 0


def test_save_fluency_refreshes_pending_forms_and_enforces_cap(ctx_with_lines, monkeypatch):
    from types import SimpleNamespace
    from app.translation import pipeline
    from app.translation.runners import RunnerResult
    ctx, rows = ctx_with_lines
    monkeypatch.setattr(pipeline, '_record_outcome', lambda *args: None)
    with ctx.Session() as db:
        entry = GlossaryEntry(source_term='first', target_term='Original', kind='flexible')
        job = Job(stage='fluency')
        db.add_all([entry, job]); db.flush()
        db.add_all([GlossaryForm(entry_id=entry.id, text=f'listed {i}', status='listed', origin='owner') for i in range(2)])
        lines = [db.get(Line, row.id) for row in rows[1:4]]
        for line in lines:
            line.status, line.translation = 'drafted', 'Original is here'
            db.add(TermNote(entry_id=entry.id, line_id=line.id, note='backed'))
            apply_qc(line, SAMPLE_CONFIG)
        db.commit()
        run = SimpleNamespace(job_id=job.id, runner=SimpleNamespace(author='polisher'), standalone_honorifics=True)
        def reply(text, form=None):
            extra = {'action': 'rewrite'}
            if form:
                extra['new_form'] = {'entry': entry.id, 'form': form, 'reason': 'backed'}
            return Reply(text, 'Edit', extra)
        replies = {lines[0].id: reply('Alternative is here', 'Alternative'), lines[1].id: reply('Alternative is nearby'), lines[2].id: reply('Another is here', 'Another')}
        result = RunnerResult(replies, None, None, None, 'test')
        pipeline._save_fluency(db, run, job, lines, SAMPLE_CONFIG, [result])
        assert lines[0].translation == 'Alternative is here'
        assert lines[1].translation == 'Alternative is nearby'
        assert lines[2].translation == 'Original is here'
        assert 'already has 4 forms' in lines[2].flags[-1]['note']


def test_oversized_new_form_id_is_ignored_through_fluency(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.status, line.translation = 'drafted', 'Hello there'
        apply_qc(line, SAMPLE_CONFIG); db.commit()
        result = apply_fluency(db, line, Reply('Hello again', 'Edit', {'action': 'rewrite', 'new_form': {'entry': 2**100, 'form': 'again', 'reason': 'x'}}), selected=line.translation, author='polisher', job_id=None, config=SAMPLE_CONFIG, include_accepted=False, glossary_targets=(), standalone_honorifics=True)
        assert result.action == 'rewrote'
        assert db.query(GlossaryForm).count() == 0


def test_a_rewrite_that_drops_a_speechs_quotes_gets_them_back(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.source_raw = "「ね？　大丈夫なのよ」"
        line.status, line.translation = "drafted", '"See? You will be fine."'
        apply_qc(line, SAMPLE_CONFIG)
        db.commit()
        kwargs = dict(selected=line.translation, author="polisher", job_id=None, config=SAMPLE_CONFIG,
                      include_accepted=False, glossary_targets=(), standalone_honorifics=True)
        same = apply_fluency(db, line, Reply("See? You will be fine.", "", {"action": "rewrite"}), **kwargs)
        assert same.action == "kept"  # only the quotes differed
        rewritten = apply_fluency(db, line, Reply("See? You'll be fine.", "Smoother", {"action": "rewrite"}), **kwargs)
        assert rewritten.action == "rewrote" and line.translation == '"See? You\'ll be fine."'


def test_fluency_candidate_held_you_line_is_clean(ctx_with_lines):
    from tests.fixtures import held_you_scene

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        held_you_scene(db, line, db.get(Line, lines[0].id))
        line.status, line.translation = "drafted", '"In your room."'
        apply_qc(line, SAMPLE_CONFIG)
        assert line.qc_status == "clean"
        db.commit()

        outcome = _rewrite(db, line, text='"In your own room."')

        assert outcome.action == "rewrote"
        assert line.translation == '"In your own room."' and line.qc_status == "clean"


def test_a_rewrite_that_drops_a_heart_is_not_applied(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.source_raw, line.status, line.translation = "「あぁ……❤　だめ」", "drafted", '"Aah...❤ no."'
        db.commit()

        outcome = _rewrite(db, line, text='"Ahh, no."')  # one sentence for two: code cannot place the heart

        assert (outcome.action, line.translation) == ("kept", '"Aah...❤ no."')
        assert outcome.note == "QC: would add Missing symbol (MISSING_SYMBOL)"
        assert _rewrite(db, line, text='"Ahh...❤ no."').action == "rewrote"
