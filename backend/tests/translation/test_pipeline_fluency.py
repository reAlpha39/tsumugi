import pytest

from app.db.models import AiResponse, Job, JobEvent, Line, Project, Revision
from app.qc.rules import apply_qc
from app.translation import pipeline as pipeline_module
from app.translation.pipeline import run_job, save_translation
from app.translation.runners import Reply
from tests.fakes import FakeFluencyRunner, FakeRunner
from tests.fixtures import SAMPLE_CONFIG


def _draft_lines(ctx, line_ids, texts=None):
    with ctx.Session() as db:
        for i, lid in enumerate(line_ids):
            line = db.get(Line, lid)
            line.status = "drafted"
            if isinstance(texts, dict):
                line.translation = texts.get(lid, "Draft text")
            elif isinstance(texts, list):
                line.translation = texts[i]
            elif isinstance(texts, str):
                line.translation = texts
            else:
                line.translation = "Draft text"
            apply_qc(line, SAMPLE_CONFIG)
        db.commit()


def test_fluency_events_rows_and_summary_for_keep_rewrite_guard_trip_flag(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_ids = [lines[1].id, lines[2].id, lines[3].id, lines[4].id]
    _draft_lines(
        ctx,
        target_ids,
        texts={
            lines[1].id: "Good morning.",
            lines[2].id: "Original draft text.",
            lines[3].id: "Good morning, Tanaka-san.",
            lines[4].id: "Awkward draft phrasing.",
        },
    )

    # Mark remaining lines accepted so they are not candidates
    with ctx.Session() as db:
        for line in lines[5:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    actions = {
        lines[1].id: {"action": "keep", "note": "natural"},
        lines[2].id: {"action": "rewrite", "text": "Rewritten polished text.", "note": "smoother flow"},
        lines[3].id: {"action": "rewrite", "text": "Good morning, Tanaka.", "note": "dropped honorific"},
        lines[4].id: {"action": "flag", "note": "awkward phrasing needs review"},
    }
    runner = FakeFluencyRunner(actions=actions)
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    outcome = run_job(ctx, job_id, runner, stage="fluency")
    assert outcome == "done"

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        # Summary and info event
        assert job.summary.get("stage") == "fluency"
        assert job.summary.get("fluency") == {"selected": 4, "kept": 1, "rewrote": 1, "flagged": 2}
        info_events = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info", stage="fluency")]
        assert "Fluency: 4 lines, 1 kept, 1 rewritten, 2 flagged" in info_events

        # Rows check
        # Line 1: kept
        l1 = db.get(Line, lines[1].id)
        assert l1.translation == "Good morning."
        assert l1.status == "drafted"
        assert db.query(Revision).filter_by(line_id=lines[1].id, stage="fluency").count() == 0
        r1 = db.query(AiResponse).filter_by(line_id=lines[1].id, stage="fluency").one()
        assert r1.action == "kept" and r1.note == "natural" and r1.revision_id is None

        # Line 2: rewrote
        l2 = db.get(Line, lines[2].id)
        assert l2.translation == "Rewritten polished text."
        assert l2.status == "drafted"
        rev2 = db.query(Revision).filter_by(line_id=lines[2].id, stage="fluency").one()
        assert rev2.text == "Rewritten polished text."
        r2 = db.query(AiResponse).filter_by(line_id=lines[2].id, stage="fluency").one()
        assert r2.action == "rewrote" and r2.note == "smoother flow" and r2.revision_id == rev2.id

        # Line 3: guard trip (flagged on drafted line)
        l3 = db.get(Line, lines[3].id)
        assert l3.translation == "Good morning, Tanaka-san."
        assert l3.status == "drafted"
        assert any(
            f.get("stage") == "fluency" and "Tanaka-san" in f.get("note", "")
            for f in (l3.flags or [])
        )
        assert db.query(Revision).filter_by(line_id=lines[3].id, stage="fluency").count() == 0
        r3 = db.query(AiResponse).filter_by(line_id=lines[3].id, stage="fluency").one()
        assert r3.action == "flagged" and "Tanaka-san" in (r3.note or "") and r3.revision_id is None

        # Line 4: model flag
        l4 = db.get(Line, lines[4].id)
        assert l4.translation == "Awkward draft phrasing."
        assert l4.status == "drafted"
        assert any(
            f.get("stage") == "fluency" and f.get("note") == "awkward phrasing needs review"
            for f in (l4.flags or [])
        )
        assert db.query(Revision).filter_by(line_id=lines[4].id, stage="fluency").count() == 0
        r4 = db.query(AiResponse).filter_by(line_id=lines[4].id, stage="fluency").one()
        assert r4.action == "flagged" and r4.note == "awkward phrasing needs review" and r4.revision_id is None

        # Events check
        rewrote_ev = db.query(JobEvent).filter_by(job_id=job_id, kind="rewrote").one()
        assert rewrote_ev.decision is True
        assert rewrote_ev.message == f"Rewrote #{lines[2].id}"
        assert rewrote_ev.line_ids == [lines[2].id]
        assert rewrote_ev.data["diff"] == {"before": "Original draft text.", "after": "Rewritten polished text."}
        assert rewrote_ev.data["note"] == "smoother flow"

        flagged_events = db.query(JobEvent).filter_by(job_id=job_id, kind="flagged").all()
        assert len(flagged_events) == 2
        f3 = next(e for e in flagged_events if e.line_ids == [lines[3].id])
        assert f3.decision is True
        assert f3.message == f"Flagged #{lines[3].id}"
        assert "Tanaka-san" in f3.data["note"]

        f4 = next(e for e in flagged_events if e.line_ids == [lines[4].id])
        assert f4.decision is True
        assert f4.message == f"Flagged #{lines[4].id}"
        assert f4.data["note"] == "awkward phrasing needs review"

        context_ev = db.query(JobEvent).filter_by(job_id=job_id, kind="context", stage="fluency").one()
        assert "lines before" in context_ev.message
        assert not context_ev.message.startswith("Context: 0 lines before, 0 after")


def test_fluency_selects_nothing_writes_zero_selected_and_makes_no_call(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for line in lines:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    runner = FakeFluencyRunner()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    outcome = run_job(ctx, job_id, runner, stage="fluency")
    assert outcome == "done"
    assert len(runner.requests) == 0

    with ctx.Session() as db:
        assert db.query(JobEvent).filter_by(job_id=job_id, stage="fluency").count() == 0
        job = db.get(Job, job_id)
        assert job.summary.get("fluency") == {"selected": 0}


def test_fluency_queued_event_reads_lines_and_chunks(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    _draft_lines(ctx, [lines[1].id, lines[2].id])
    with ctx.Session() as db:
        for line in lines[3:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    runner = FakeFluencyRunner()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    outcome = run_job(ctx, job_id, runner, stage="fluency", chunk_size=1)
    assert outcome == "done"

    with ctx.Session() as db:
        queued = db.query(JobEvent).filter_by(job_id=job_id, kind="fluency_queued").one()
        assert queued.message == "Fluency: 2 lines, 2 chunks"


def test_fluency_line_edited_while_chunk_is_out_is_untouched(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_id = lines[1].id
    _draft_lines(ctx, [target_id], texts="Draft before edit")

    with ctx.Session() as db:
        for line in lines[2:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    class EditingRunner(FakeFluencyRunner):
        def translate(self, req, on_retry=None):
            with ctx.Session() as db:
                line = db.get(Line, target_id)
                line.translation = "Human hand edit"
                db.commit()
            return super().translate(req, on_retry)

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    runner = EditingRunner(actions={target_id: {"action": "rewrite", "text": "Rewritten!", "note": "rewrite"}})

    run_job(ctx, job_id, runner, stage="fluency")

    with ctx.Session() as db:
        line = db.get(Line, target_id)
        assert line.translation == "Human hand edit"
        assert db.query(Revision).filter_by(line_id=target_id, stage="fluency").count() == 0
        assert db.query(AiResponse).filter_by(line_id=target_id, stage="fluency").count() == 0
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="rewrote").count() == 0


def test_fluency_line_approved_while_chunk_is_out_is_untouched(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_id = lines[1].id
    _draft_lines(ctx, [target_id], texts="Draft before approve")

    with ctx.Session() as db:
        for line in lines[2:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    class ApprovingRunner(FakeFluencyRunner):
        def translate(self, req, on_retry=None):
            with ctx.Session() as db:
                line = db.get(Line, target_id)
                line.status = "approved"
                db.commit()
            return super().translate(req, on_retry)

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    runner = ApprovingRunner(actions={target_id: {"action": "rewrite", "text": "Rewritten!", "note": "rewrite"}})

    run_job(ctx, job_id, runner, stage="fluency")

    with ctx.Session() as db:
        line = db.get(Line, target_id)
        assert line.status == "approved"
        assert line.translation == "Draft before approve"
        assert db.query(Revision).filter_by(line_id=target_id, stage="fluency").count() == 0
        assert db.query(AiResponse).filter_by(line_id=target_id, stage="fluency").count() == 0
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="rewrote").count() == 0


def test_fluency_failed_chunk_logs_fluency_failed_in_job_log(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_id = lines[1].id
    _draft_lines(ctx, [target_id], texts="Original text")

    with ctx.Session() as db:
        for line in lines[2:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    runner = FakeFluencyRunner(fail=lambda req, n: "failed")
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    outcome = run_job(ctx, job_id, runner, stage="fluency")
    assert outcome == "done_with_errors"

    with ctx.Session() as db:
        line = db.get(Line, target_id)
        assert line.translation == "Original text"
        job = db.get(Job, job_id)
        assert len(job.log) >= 1
        assert job.log[0]["line_ids"] == [target_id]
        assert job.log[0]["error"].startswith("Fluency failed: ")

        fail_event = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").one()
        assert fail_event.data["note"].startswith("Fluency failed: ")


def test_fluency_reimport_needed_error_keeps_its_own_text_not_prefixed(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    ruby_id = lines[1].id
    _draft_lines(ctx, [ruby_id], texts="Draft before parse error")

    with ctx.Session() as db:
        for line in lines[2:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="paused")

    def change_settings(_):
        with ctx.Session() as db:
            db.query(Project).one().parser_config = {**SAMPLE_CONFIG.to_dict(), "skip_blocks": [["ruby", "endruby"]]}
            db.get(Job, job_id).status = "running"
            db.commit()

    runner = FakeFluencyRunner()
    outcome = run_job(ctx, job_id, runner, stage="fluency", chunk_size=1, sleep=change_settings)
    assert outcome == "done_with_errors"

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        entry = next(e for e in job.log if ruby_id in e["line_ids"])
        assert entry["error"].startswith("Re-import needed:")
        assert not entry["error"].startswith("Fluency failed:")

        failed_events = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").all()
        failed = next(e for e in failed_events if ruby_id in e.line_ids)
        assert failed.data["note"].startswith("Re-import needed:")
        assert not failed.data["note"].startswith("Fluency failed:")


def test_save_translation_clears_fluency_flags_and_keeps_spot_check(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.flags = [
            {"stage": "review", "author": "rev", "note": "Review flag", "created_at": "2026-10-27T00:00:00Z"},
            {"stage": "fluency", "author": "flu", "note": "Fluency flag", "created_at": "2026-10-27T00:00:00Z"},
            {"stage": "spot-check", "author": "human", "note": "Spot flag", "created_at": "2026-10-27T00:00:00Z"},
        ]
        db.commit()
        config = SAMPLE_CONFIG
        save_translation(
            db, line, Reply(text="Hello", note="note"), stage="draft", author="fake", job_id=None, config=config
        )
        db.commit()
        assert len(line.flags) == 1
        assert line.flags[0]["stage"] == "spot-check"


def test_stop_sent_during_fluency_returns_cancelled(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_id = lines[1].id
    _draft_lines(ctx, [target_id])
    with ctx.Session() as db:
        for line in lines[2:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    class CancellingRunner(FakeFluencyRunner):
        def translate(self, req, on_retry=None):
            with ctx.Session() as db:
                db.get(Job, job_id).status = "cancelled"
                db.commit()
            return super().translate(req, on_retry)

    runner = CancellingRunner()
    outcome = run_job(ctx, job_id, runner, stage="fluency")
    assert outcome == "cancelled"


def test_unknown_stage_raises_value_error_and_does_not_fall_through_to_draft(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    with pytest.raises(ValueError, match="unknown stage: unknown_stage"):
        run_job(ctx, job_id, FakeRunner(), stage="unknown_stage")


def test_fluency_stage_never_calls_select_lines(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    _draft_lines(ctx, [lines[1].id])
    with ctx.Session() as db:
        for line in lines[2:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    called = []

    def mock_select_lines(*args, **kwargs):
        called.append(True)
        raise AssertionError("select_lines must not be called during fluency stage")

    monkeypatch.setattr(pipeline_module, "select_lines", mock_select_lines)

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    outcome = run_job(ctx, job_id, FakeFluencyRunner(), stage="fluency")
    assert outcome == "done"
    assert len(called) == 0


def _set_standalone_honorifics(ctx, value):
    with ctx.Session() as db:
        db.query(Project).one().fluency_guard_standalone_honorifics = value
        db.commit()


def _fluency_lines_only(ctx, lines, first, last, texts):
    """Drafts lines[first:last] with the given texts and accepts the rest, so only those are candidates."""
    _draft_lines(ctx, [line.id for line in lines[first:last]], texts=texts)
    with ctx.Session() as db:
        for line in lines[1:first] + lines[last:]:
            row = db.get(Line, line.id)
            row.status, row.translation = "accepted", "Accepted text"
        db.commit()


@pytest.mark.parametrize(
    ("setting", "applied"),
    [(False, True), (True, False)],
    ids=["off lets the bare honorific go", "on blocks and flags it"],
)
def test_fluency_standalone_honorific_setting_decides_whether_the_guard_blocks(
    ctx_with_lines, make_job_ctx, setting, applied
):
    ctx, lines = ctx_with_lines
    target = lines[1].id
    _fluency_lines_only(ctx, lines, 1, 2, "Senpai, wait!")
    _set_standalone_honorifics(ctx, setting)
    runner = FakeFluencyRunner(
        actions={target: {"action": "rewrite", "text": "Upperclassman, wait!", "note": "plainer"}}
    )
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    run_job(ctx, job_id, runner, stage="fluency")

    with ctx.Session() as db:
        line = db.get(Line, target)
        assert line.status == "drafted"
        if applied:
            assert line.translation == "Upperclassman, wait!"
            assert not line.flags
        else:
            assert line.translation == "Senpai, wait!"
            assert [f["stage"] for f in line.flags] == ["fluency"]


def test_fluency_reads_the_standalone_honorific_setting_once_when_the_stage_starts(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    first, second, third = lines[1].id, lines[2].id, lines[3].id
    assert lines[1].file_id == lines[2].file_id  # one file: its chunks run in order
    _fluency_lines_only(ctx, lines, 1, 3, "Senpai, wait!")
    _set_standalone_honorifics(ctx, False)
    rewrite = {"action": "rewrite", "text": "Upperclassman, wait!", "note": "plainer"}

    class FlippingRunner(FakeFluencyRunner):
        def translate(self, req, on_retry=None):
            if not self.requests:  # the owner ticks the box while the first chunk is out
                _set_standalone_honorifics(ctx, True)
            return super().translate(req, on_retry)

    runner = FlippingRunner(actions={first: rewrite, second: rewrite})
    run_job(ctx, make_job_ctx(ctx, stage="draft", options={"pipeline": True}), runner, stage="fluency", chunk_size=1)

    with ctx.Session() as db:  # both chunks of the run used the value from its start
        for line_id in (first, second):
            line = db.get(Line, line_id)
            assert line.translation == "Upperclassman, wait!"
            assert not line.flags

    _draft_lines(ctx, [third], texts="Senpai, wait!")  # the next run reads the saved value
    next_runner = FakeFluencyRunner(actions={third: rewrite})
    run_job(ctx, make_job_ctx(ctx, stage="draft", options={"pipeline": True}), next_runner, stage="fluency")

    with ctx.Session() as db:
        line = db.get(Line, third)
        assert line.translation == "Senpai, wait!"
        assert [f["stage"] for f in line.flags] == ["fluency"]


def test_fluency_summary_counts_a_flag_on_an_accepted_line_as_flagged_not_kept(ctx_with_lines, make_job_ctx):
    """Option B stores an accepted line's guard trip or model flag as a `kept` row, but the line is flagged."""
    ctx, lines = ctx_with_lines
    plain, rewrite, guard_trip, model_flag = (line.id for line in lines[1:5])
    _draft_lines(
        ctx,
        [plain, rewrite, guard_trip, model_flag],
        texts={
            plain: "Good morning.",
            rewrite: "Hello world",
            guard_trip: "Aya-san is here",
            model_flag: "Awkward draft phrasing.",
        },
    )
    with ctx.Session() as db:
        for line in lines[1:5]:
            db.get(Line, line.id).status = "accepted"
        for line in lines[5:]:  # out of the run: a human approved them
            db.get(Line, line.id).status = "approved"
        db.commit()
    runner = FakeFluencyRunner(
        actions={
            rewrite: {"action": "rewrite", "text": "Hello, world!", "note": "polish"},
            guard_trip: {"action": "rewrite", "text": "Aya is here", "note": "dropped san"},
            model_flag: {"action": "flag", "note": "needs the original"},
        }
    )
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True, "fluency_accepted": True})

    assert run_job(ctx, job_id, runner, stage="fluency") == "done"

    with ctx.Session() as db:
        assert db.get(Job, job_id).summary["fluency"] == {"selected": 4, "kept": 1, "rewrote": 1, "flagged": 2}
        info = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info", stage="fluency")]
        assert "Fluency: 4 lines, 1 kept, 1 rewritten, 2 flagged" in info
        flagged_events = db.query(JobEvent).filter_by(job_id=job_id, kind="flagged").all()
        assert {e.line_ids[0] for e in flagged_events} == {guard_trip, model_flag}
        for line_id in (guard_trip, model_flag):  # Option B: still accepted, no flag, a `kept` row
            line = db.get(Line, line_id)
            assert (line.status, line.flags) == ("accepted", [])
            assert db.query(AiResponse).filter_by(line_id=line_id, stage="fluency").one().action == "kept"


def test_fluency_accepted_option_selects_an_accepted_line_and_a_rewrite_sends_it_back_to_drafted(
    ctx_with_lines, make_job_ctx
):
    ctx, lines = ctx_with_lines
    target = lines[1].id
    _draft_lines(ctx, [target], texts="Hello world")
    with ctx.Session() as db:
        db.get(Line, target).status = "accepted"
        for line in lines[2:]:
            db.get(Line, line.id).status = "approved"  # out of the run
        db.commit()
    runner = FakeFluencyRunner(actions={target: {"action": "rewrite", "text": "Hello, world!", "note": "polish"}})
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True, "fluency_accepted": True})

    run_job(ctx, job_id, runner, stage="fluency")

    assert [list(r.line_ids) for r in runner.requests] == [[target]]
    with ctx.Session() as db:
        line = db.get(Line, target)
        revision = db.query(Revision).filter_by(line_id=target, stage="fluency").one()
        response = db.query(AiResponse).filter_by(line_id=target, stage="fluency").one()
        assert (line.status, line.translation) == ("drafted", "Hello, world!")
        assert (response.action, response.revision_id) == ("rewrote", revision.id)


def test_a_fluency_run_sends_each_lines_source(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target = lines[1].id
    _fluency_lines_only(ctx, lines, 1, 2, "Draft text")
    with ctx.Session() as db:
        db.get(Line, target).source_raw = "日本語の原文"
        db.commit()
    runner = FakeFluencyRunner(actions={target: {"action": "rewrite", "text": "Polished text", "note": "smooth"}})
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    assert run_job(ctx, job_id, runner, stage="fluency") == "done"
    assert '"source": "日本語の原文"' in runner.requests[0].user
    with ctx.Session() as db:
        assert db.query(Revision).filter_by(line_id=target, stage="fluency").one().text == "Polished text"


def _fluency_sizes(ctx, lines, make_job_ctx, chunk_size):
    _draft_lines(ctx, [line.id for line in lines[1:]])
    runner = FakeFluencyRunner()
    runner.chunk_size = chunk_size
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    assert run_job(ctx, job_id, runner, stage="fluency") == "done"
    return [len(req.line_ids) for req in runner.requests]


def test_fluency_chunks_are_at_most_ten_lines(ctx_with_lines, make_job_ctx):
    from app.translation.chunker import FLUENCY_LINES
    ctx, lines = ctx_with_lines
    assert FLUENCY_LINES == 10
    assert _fluency_sizes(ctx, lines, make_job_ctx, 30) == [6]


def test_fluency_cap_splits_a_larger_runner_chunk(ctx_with_lines, make_job_ctx, monkeypatch):
    from app.translation import pipeline
    monkeypatch.setattr(pipeline, "FLUENCY_LINES", 5)
    ctx, lines = ctx_with_lines
    assert _fluency_sizes(ctx, lines, make_job_ctx, 30) == [5, 1]


def test_fluency_keeps_a_smaller_runner_chunk(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    assert _fluency_sizes(ctx, lines, make_job_ctx, 3) == [3, 3]


def test_review_chunks_keep_the_runner_size(ctx_with_lines, make_job_ctx):
    from tests.fakes import FakeReviewRunner
    ctx, lines = ctx_with_lines
    _draft_lines(ctx, [line.id for line in lines[1:]])
    runner = FakeReviewRunner()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    assert run_job(ctx, job_id, runner, stage="review") == "done"
    assert [len(req.line_ids) for req in runner.requests] == [6]


def test_fluency_request_has_fifteen_lines_of_context(ctx_with_lines, make_job_ctx, monkeypatch):
    from app.translation import fluency
    from app.translation.chunker import FLUENCY_HISTORY, FLUENCY_PREVIEW
    seen = []
    real = fluency.build_context

    def spy(*args, **kwargs):
        seen.append((kwargs.get("history_lines"), kwargs.get("preview_lines")))
        return real(*args, **kwargs)

    monkeypatch.setattr(fluency, "build_context", spy)
    ctx, lines = ctx_with_lines
    _fluency_sizes(ctx, lines, make_job_ctx, 30)
    assert (FLUENCY_HISTORY, FLUENCY_PREVIEW) == (15, 15)
    assert seen and set(seen) == {(15, 15)}


def test_a_ladder_step_also_cuts_the_fluency_preview(ctx_with_lines, monkeypatch):
    # The blocked-prompt ladder sends less context; the 15-line preview shrinks to the old 3 with it.
    from app.translation import fluency
    from app.translation.chunker import PREVIEW_LINES
    seen = []
    real = fluency._format_fluency_context

    def spy(context_lines, characters):
        seen.append(len(context_lines))
        return real(context_lines, characters)

    monkeypatch.setattr(fluency, "_format_fluency_context", spy)
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        chunk = [db.get(Line, lines[1].id)]
        fluency.build_fluency_request(db, project, chunk, SAMPLE_CONFIG)
        full_preview = seen[1]
        seen.clear()
        fluency.build_fluency_request(db, project, chunk, SAMPLE_CONFIG, history_lines=0)
    assert full_preview > PREVIEW_LINES == 3
    assert seen == [0, PREVIEW_LINES]


def test_the_fluency_context_event_reports_the_window_the_request_sends(ctx_with_lines, make_job_ctx):
    # The log used to rebuild a default 10-before/3-after context; Fluency sends up to 15 on each side.
    from app.translation.chunker import PREVIEW_LINES
    ctx, lines = ctx_with_lines
    _fluency_sizes(ctx, lines, make_job_ctx, 1)
    after = len(lines) - 2
    with ctx.Session() as db:
        first = db.query(JobEvent).filter_by(kind="context", stage="fluency").order_by(JobEvent.id).first()
    assert after > PREVIEW_LINES
    assert first.message.startswith(f"Context: 1 lines before, {after} after,")
