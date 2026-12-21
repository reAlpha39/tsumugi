import pytest

from app.db.models import AiResponse, Character, Job, JobEvent, Line, Project, Revision, ScriptFile
from app.qc.rules import apply_qc
from app.translation import ladder
from app.translation.escalate import ESCALATE_STEPS, ESCALATE_TOO_LONG
from app.translation.escalate_apply import BLOCKED_NOTE
from app.translation.ladder import BLOCKED_STEPS
from app.translation.pipeline import _Run, run_job, save_translation
from app.translation.runners import Reply
from tests.fakes import FakeEscalateRunner, FakeFluencyRunner, FakeReviewRunner, FlakyRunner
from tests.fixtures import SAMPLE_CONFIG

OLD_FLAG = {"stage": "review", "author": "agy", "note": "check this", "created_at": "2026-10-28T10:00:00Z"}


def _flag_lines(ctx, line_ids, texts=None, status="drafted", flagged=True):
    """Lines the stage selects: drafted, a translation, an agent flag, QC clean."""
    with ctx.Session() as db:
        for lid in line_ids:
            line = db.get(Line, lid)
            line.status = status
            line.translation = (texts or {}).get(lid, "Draft text.")
            line.flags = [dict(OLD_FLAG)] if flagged else []
        db.commit()


def _job(make_job_ctx, ctx, status="queued"):
    return make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status=status)


def _four(ctx, lines):
    """Four flagged lines and their answers: keep with a note, rewrite, flag, and a keep with no note."""
    keep, rewrite, flag, bare = (lines[i].id for i in (1, 2, 3, 4))
    _flag_lines(
        ctx,
        [keep, rewrite, flag, bare],
        texts={keep: "Good morning.", rewrite: "Original draft text.", flag: "Hard line.", bare: "Bare line."},
    )
    actions = {
        keep: {"action": "keep", "note": "the scene settles it"},
        rewrite: {"action": "rewrite", "text": "Rewritten text.", "note": "wrong subject"},
        flag: {"action": "flag", "note": "still ambiguous"},
        bare: {"action": "keep"},
    }
    return keep, rewrite, flag, bare, FakeEscalateRunner(actions=actions)


@pytest.mark.parametrize("chunk_size", [None, 30])
def test_one_runner_request_per_line_whatever_the_chunk_size(ctx_with_lines, make_job_ctx, chunk_size):
    ctx, lines = ctx_with_lines
    *_, runner = _four(ctx, lines)
    _group_size(ctx, 1)  # the project's group size decides, not the caller's chunk size
    job_id = _job(make_job_ctx, ctx)

    kwargs = {} if chunk_size is None else {"chunk_size": chunk_size}
    assert run_job(ctx, job_id, runner, stage="escalate", **kwargs) == "done"

    assert len(runner.requests) == 4
    assert all(len(req.line_ids) == 1 for req in runner.requests)
    with ctx.Session() as db:
        queued = db.query(JobEvent).filter_by(job_id=job_id, kind="escalate_queued").one()
        assert queued.message == "Escalate: 4 lines, 4 chunks"


def test_rows_events_and_summary_for_keep_rewrite_flag_and_a_note_less_keep(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    keep, rewrite, flag, bare, runner = _four(ctx, lines)
    job_id = _job(make_job_ctx, ctx)

    assert run_job(ctx, job_id, runner, stage="escalate") == "done"

    with ctx.Session() as db:
        k = db.get(Line, keep)
        assert (k.translation, k.status, k.flags) == ("Good morning.", "drafted", [])
        row = db.query(AiResponse).filter_by(line_id=keep, stage="escalate").one()
        assert (row.action, row.note, row.revision_id) == ("kept", "the scene settles it", None)

        r = db.get(Line, rewrite)
        assert (r.translation, r.status, r.flags) == ("Rewritten text.", "drafted", [])
        rev = db.query(Revision).filter_by(line_id=rewrite, stage="escalate").one()
        row = db.query(AiResponse).filter_by(line_id=rewrite, stage="escalate").one()
        assert (row.action, row.note, row.revision_id) == ("rewrote", "wrong subject", rev.id)

        f = db.get(Line, flag)
        assert f.translation == "Hard line."
        assert [(x["stage"], x["note"]) for x in f.flags] == [("escalate", "still ambiguous")]
        assert db.query(AiResponse).filter_by(line_id=flag, stage="escalate").one().action == "flagged"

        b = db.get(Line, bare)
        assert b.translation == "Bare line." and [x["stage"] for x in b.flags] == ["escalate"]
        assert db.query(AiResponse).filter_by(line_id=bare, stage="escalate").one().action == "flagged"

        settled = db.query(JobEvent).filter_by(job_id=job_id, kind="settled").one()
        assert settled.decision is True
        assert settled.line_ids == [keep]
        assert settled.message == f"Settled #{keep}: kept as it was"
        assert settled.data["note"] == "the scene settles it"

        rewrote = db.query(JobEvent).filter_by(job_id=job_id, kind="rewrote").one()
        assert rewrote.line_ids == [rewrite] and rewrote.message == f"Rewrote #{rewrite}"
        assert rewrote.data["diff"] == {"before": "Original draft text.", "after": "Rewritten text."}
        assert rewrote.data["note"] == "wrong subject"

        flagged = {e.line_ids[0]: e for e in db.query(JobEvent).filter_by(job_id=job_id, kind="flagged")}
        assert set(flagged) == {flag, bare}
        assert flagged[flag].message == f"Flagged #{flag}" and flagged[flag].data["note"] == "still ambiguous"
        assert "no reason" in flagged[bare].data["note"]

        job = db.get(Job, job_id)
        assert job.summary["stage"] == "escalate"
        assert job.summary["escalate"] == {"selected": 4, "kept": 1, "rewrote": 1, "flagged": 2, "blocked": 0}
        infos = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info", stage="escalate")]
        assert "Escalate: 4 lines, 1 kept, 1 rewritten, 2 flagged, 0 blocked" in infos


def test_a_stage_that_selects_nothing_writes_zero_and_makes_no_call(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines  # no line is drafted with a flag
    runner = FakeEscalateRunner()
    job_id = _job(make_job_ctx, ctx)

    assert run_job(ctx, job_id, runner, stage="escalate") == "done"

    assert runner.requests == []
    with ctx.Session() as db:
        assert db.get(Job, job_id).summary["escalate"] == {"selected": 0}
        assert db.query(JobEvent).filter_by(job_id=job_id, stage="escalate").count() == 0


@pytest.mark.parametrize("status", ["reviewed", "approved"])
def test_a_locked_line_is_never_selected(ctx_with_lines, make_job_ctx, status):
    ctx, lines = ctx_with_lines
    _flag_lines(ctx, [lines[1].id], status=status)
    runner = FakeEscalateRunner()
    job_id = _job(make_job_ctx, ctx)

    run_job(ctx, job_id, runner, stage="escalate")

    assert runner.requests == []
    with ctx.Session() as db:
        assert db.query(AiResponse).filter_by(stage="escalate").count() == 0


def test_note_less_keeps_are_saved_as_flags_and_the_stage_carries_on(ctx_with_lines, make_job_ctx, monkeypatch):
    # FakeEscalateRunner builds Reply objects directly, so this checks the stage's side only; that the parser lets
    # a note-less reply through (note_optional) is covered in test_review_reply.py and test_agy_runner.py.
    ctx, lines = ctx_with_lines
    ids = [lines[i].id for i in (1, 2, 3)]
    _flag_lines(ctx, ids)
    _group_size(ctx, 1)  # one call per line, so three note-less keeps make three calls
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    runner = FakeEscalateRunner()  # every reply is a keep with no note
    job_id = _job(make_job_ctx, ctx)

    assert run_job(ctx, job_id, runner, stage="escalate") == "done"

    assert len(runner.requests) == 3
    with ctx.Session() as db:
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="failed").count() == 0
        assert db.query(AiResponse).filter_by(stage="escalate", action="flagged").count() == 3


def _edit_while_out(ctx, target_id, edit):
    class Editing(FakeEscalateRunner):
        def translate(self, req, on_retry=None):
            with ctx.Session() as db:
                edit(db.get(Line, target_id))
                db.commit()
            return super().translate(req, on_retry)

    return Editing(actions={target_id: {"action": "rewrite", "text": "Rewritten!", "note": "n"}})


@pytest.mark.parametrize(
    ("edit", "translation", "status"),
    [
        (lambda line: setattr(line, "translation", "Human hand edit"), "Human hand edit", "drafted"),
        (lambda line: setattr(line, "status", "approved"), "Draft before.", "approved"),
    ],
    ids=["edited", "approved"],
)
def test_a_line_changed_while_its_call_was_out_is_untouched(ctx_with_lines, make_job_ctx, edit, translation, status):
    ctx, lines = ctx_with_lines
    target_id = lines[1].id
    _flag_lines(ctx, [target_id], texts={target_id: "Draft before."})
    runner = _edit_while_out(ctx, target_id, edit)
    job_id = _job(make_job_ctx, ctx)

    run_job(ctx, job_id, runner, stage="escalate")

    with ctx.Session() as db:
        line = db.get(Line, target_id)
        assert (line.translation, line.status) == (translation, status)
        assert db.query(Revision).filter_by(line_id=target_id, stage="escalate").count() == 0
        assert db.query(AiResponse).filter_by(line_id=target_id, stage="escalate").count() == 0
        kinds = {"rewrote", "flagged", "settled"}
        assert db.query(JobEvent).filter(JobEvent.job_id == job_id, JobEvent.kind.in_(kinds)).count() == 0


def test_a_failed_runner_call_is_logged_as_a_runner_error_with_no_stage_prefix(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_id = lines[1].id
    _flag_lines(ctx, [target_id])
    runner = FakeEscalateRunner(fail=lambda req, n: "failed")
    job_id = _job(make_job_ctx, ctx)

    assert run_job(ctx, job_id, runner, stage="escalate") == "done_with_errors"

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.log[0]["line_ids"] == [target_id]
        assert job.log[0]["error"].startswith("Runner error:")
        failed = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").one()
        assert failed.data["note"].startswith("Runner error:")
        assert db.get(Line, target_id).flags[0]["stage"] == "review"  # untouched: it stays where it was


def test_a_dropped_id_is_retried_once_then_logged_as_invalid(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_id = lines[1].id
    _flag_lines(ctx, [target_id])
    runner = FakeEscalateRunner(drop=[target_id])
    job_id = _job(make_job_ctx, ctx)

    assert run_job(ctx, job_id, runner, stage="escalate") == "done_with_errors"

    assert len(runner.requests) == 2
    with ctx.Session() as db:
        assert db.get(Job, job_id).log == [
            {"line_ids": [target_id], "error": "Invalid reply: no valid entry after one retry"}
        ]
    assert all(req.review is True and req.note_optional is True for req in runner.requests)


def _wide_file(ctx, count=100, target=50):
    """One file of accepted lines and a flagged one in the middle, spoken by a character."""
    with ctx.Session() as db:
        script = ScriptFile(relative_path="wide.ks", source_sha256="x")
        db.add(script)
        db.flush()
        rows = [
            Line(
                file_id=script.id,
                ordinal=i,
                line_type="narration",
                source_raw=f"行{i:03d}",
                source_hash=f"w{i}",
                status="accepted",
                translation=f"T{i:03d}",
            )
            for i in range(count)
        ]
        db.add_all(rows)
        character = Character(name_jp="凛", name_en="Rin")
        db.add(character)
        db.flush()
        rows[target].status, rows[target].flags, rows[target].character_id = "drafted", [dict(OLD_FLAG)], character.id
        db.commit()
        return rows[target].id


def test_a_line_over_the_budget_makes_no_call_and_the_next_line_is_still_sent(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    small = _wide_file(ctx, count=40, target=30)  # far enough from ordinal 0 to leave its floor window
    with ctx.Session() as db:
        big = db.query(Line).filter_by(ordinal=0, source_raw="行000").one()
        big.status, big.translation, big.flags = "drafted", "x" * 30_000, [dict(OLD_FLAG)]
        big_id = big.id
        db.commit()
    runner = FakeEscalateRunner()
    job_id = _job(make_job_ctx, ctx)

    assert run_job(ctx, job_id, runner, stage="escalate") == "done_with_errors"

    assert [req.line_ids for req in runner.requests] == [(small,)]
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.log == [{"line_ids": [big_id], "error": f"Runner error: {ESCALATE_TOO_LONG}"}]
        failed = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").one()
        assert failed.data["note"].endswith(ESCALATE_TOO_LONG)
        assert db.query(AiResponse).filter_by(line_id=big_id, stage="escalate").count() == 0
        assert job.chunks_done == 2


def test_the_context_event_reads_the_requests_window(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    _flag_lines(ctx, [lines[3].id])
    with ctx.Session() as db:
        db.query(Project).one().style_guide = "Be plain."
        db.commit()
    runner = FakeEscalateRunner()
    job_id = _job(make_job_ctx, ctx)

    run_job(ctx, job_id, runner, stage="escalate")

    before, after = runner.requests[0].window
    assert (before, after) != (0, 0)
    with ctx.Session() as db:
        event = db.query(JobEvent).filter_by(job_id=job_id, kind="context", stage="escalate").one()
    assert event.message.startswith(f"Context: {before} lines before, {after} after, style guide on, prompt ")
    assert event.message.endswith(f"prompt ~{runner.requests[0].estimated_prompt_tokens:,} tokens")


def test_a_blocked_prompt_answered_on_the_third_step_stays_at_ten_and_three(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    target = _wide_file(ctx)
    runner = FakeEscalateRunner(fail=lambda req, n: "blocked" if n <= 3 else None)
    job_id = _job(make_job_ctx, ctx)

    assert run_job(ctx, job_id, runner, stage="escalate") == "done"

    assert [req.window for req in runner.requests] == [(50, 49), (50, 16), (10, 3), (10, 3)]
    assert "- 凛 → Rin" in runner.requests[2].user and "- 凛 → Rin" not in runner.requests[3].user
    assert all(req.review is True and req.note_optional is True for req in runner.requests)
    with ctx.Session() as db:
        retries = db.query(JobEvent).filter_by(job_id=job_id, kind="retry").order_by(JobEvent.id).all()
        assert len(retries) == 3
        for event, step in zip(retries, ESCALATE_STEPS[:3], strict=True):
            retrying = f"fake-escalate blocked the prompt. Retrying line #{target} with {step.label}"
            assert event.message.startswith(retrying)
        assert db.query(AiResponse).filter_by(line_id=target, stage="escalate").count() == 1


def test_a_blocked_prompt_walks_down_to_no_context(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    target = _wide_file(ctx)
    runner = FakeEscalateRunner(fail=lambda req, n: "blocked" if n <= 5 else None)
    job_id = _job(make_job_ctx, ctx)

    assert run_job(ctx, job_id, runner, stage="escalate") == "done"

    assert [req.window for req in runner.requests] == [(50, 49), (50, 16), (10, 3), (10, 3), (3, 0), (0, 0)]
    assert "- 凛 → Rin" in runner.requests[4].user and "- 凛 → Rin" not in runner.requests[5].user
    with ctx.Session() as db:
        retries = db.query(JobEvent).filter_by(job_id=job_id, kind="retry").order_by(JobEvent.id).all()
        assert len(retries) == 5
        for event, step in zip(retries, ESCALATE_STEPS, strict=True):
            assert event.message.startswith(f"fake-escalate blocked the prompt. Retrying line #{target} with {step.label}")


@pytest.mark.parametrize(
    ("stage", "runner_class"), [("review", FakeReviewRunner), ("fluency", FakeFluencyRunner)]
)
def test_review_and_fluency_still_use_the_blocked_steps(ctx_with_lines, make_job_ctx, stage, runner_class):
    ctx, lines = ctx_with_lines
    _flag_lines(ctx, [lines[1].id], flagged=False)  # review and fluency select drafted lines that need them
    runner = runner_class(fail=lambda req, n: "blocked" if n == 1 else None)
    job_id = _job(make_job_ctx, ctx)

    run_job(ctx, job_id, runner, stage=stage)

    with ctx.Session() as db:
        retry = db.query(JobEvent).filter_by(job_id=job_id, kind="retry").one()
    assert f"with {BLOCKED_STEPS[0].label}" in retry.message


@pytest.mark.parametrize(
    ("stage", "runner_class", "prefix"),
    [
        ("review", FakeReviewRunner, "Review failed: "),
        ("fluency", FakeFluencyRunner, "Fluency failed: "),
        ("autofix", None, ""),
    ],
)
def test_other_stages_log_a_line_blocked_at_every_step_and_save_no_blocked_answer(
    ctx_with_lines, make_job_ctx, stage, runner_class, prefix
):
    ctx, lines = ctx_with_lines
    target = lines[1].id
    if stage == "autofix":
        with ctx.Session() as db:  # autofix selects a drafted line with an open QC issue
            line = db.get(Line, target)
            line.status, line.translation = "drafted", "word " * 60
            apply_qc(line, SAMPLE_CONFIG)
            db.commit()
        runner = FlakyRunner(fail=lambda req, n: "blocked")
    else:
        _flag_lines(ctx, [target], flagged=False)
        runner = runner_class(fail=lambda req, n: "blocked")
    job_id = _job(make_job_ctx, ctx)

    assert run_job(ctx, job_id, runner, stage=stage) == "done_with_errors"

    assert len(runner.requests) == len(BLOCKED_STEPS) + 1
    with ctx.Session() as db:
        assert db.get(Job, job_id).log == [
            {"line_ids": [target], "error": f"{prefix}Runner error: blocked by agy's prompt filter"}
        ]
        assert db.query(AiResponse).filter_by(action="blocked").count() == 0
        assert not any(f.get("kind") == "blocked" for f in db.get(Line, target).flags or [])


def test_a_run_holds_the_blocked_steps_unless_told_otherwise():
    assert _Run.__dataclass_fields__["blocked_steps"].default is BLOCKED_STEPS


def test_save_translation_clears_agent_flags_of_every_stage_and_keeps_spot_check(ctx_with_lines):
    ctx, lines = ctx_with_lines
    stamp = "2026-10-28T10:00:00Z"
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.flags = [
            {"stage": s, "author": "a", "note": f"{s} flag", "created_at": stamp}
            for s in ("review", "fluency", "escalate", "spot-check")
        ]
        db.commit()
        save_translation(
            db, line, Reply(text="Hello", note="n"), stage="draft", author="fake", job_id=None, config=SAMPLE_CONFIG
        )
        db.commit()
        assert [f["stage"] for f in line.flags] == ["spot-check"]


def test_an_answer_on_a_new_step_says_so(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    target = _wide_file(ctx)
    runner = FakeEscalateRunner(actions={target: {"action": "keep", "note": "fine"}}, fail=lambda req, n: "blocked" if n <= 4 else None)
    job_id = _job(make_job_ctx, ctx)
    assert run_job(ctx, job_id, runner, stage="escalate") == "done"
    with ctx.Session() as db:
        assert db.query(AiResponse).filter_by(line_id=target, stage="escalate").one().note == "fine (Answered with 3 lines before and 0 after.)"


def test_an_answer_on_the_last_step_says_no_context(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    target = _wide_file(ctx)
    runner = FakeEscalateRunner(
        actions={target: {"action": "keep", "note": "fine"}}, fail=lambda req, n: "blocked" if n <= 5 else None
    )
    job_id = _job(make_job_ctx, ctx)
    assert run_job(ctx, job_id, runner, stage="escalate") == "done"
    assert len(runner.requests) == 6
    with ctx.Session() as db:
        saved = db.query(AiResponse).filter_by(line_id=target, stage="escalate").one()
        assert saved.note == "fine (Answered with no context.)"


@pytest.mark.parametrize("first_line", [False, True])
def test_an_answer_on_an_old_step_or_the_first_request_has_no_sentence(ctx_with_lines, make_job_ctx, first_line):
    ctx, lines = ctx_with_lines
    target = lines[0].id if first_line else _wide_file(ctx)
    if first_line:
        _flag_lines(ctx, [target])
    runner = FakeEscalateRunner(actions={target: {"action": "keep", "note": "fine"}}, fail=lambda req, n: "blocked" if not first_line and n <= 3 else None)
    job_id = _job(make_job_ctx, ctx)
    assert run_job(ctx, job_id, runner, stage="escalate") == "done"
    with ctx.Session() as db:
        assert db.query(AiResponse).filter_by(line_id=target, stage="escalate").one().note == "fine"


def test_a_line_blocked_at_every_step_is_marked_once(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target = lines[1].id
    _flag_lines(ctx, [target])
    runner = FakeEscalateRunner(fail=lambda req, n: "blocked")
    job_id = _job(make_job_ctx, ctx)
    assert run_job(ctx, job_id, runner, stage="escalate") == "done"
    assert len(runner.requests) == 6
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.log == []
        assert db.query(AiResponse).filter_by(line_id=target, action="blocked").count() == 1
        assert any(f.get("kind") == "blocked" for f in db.get(Line, target).flags)
        event = db.query(JobEvent).filter_by(job_id=job_id, kind="flagged").one()
        assert event.message == f"Blocked #{target}: agy's prompt filter refused every window"
        assert event.data["note"] == BLOCKED_NOTE
        assert job.summary["escalate"] == {"selected": 1, "kept": 0, "rewrote": 0, "flagged": 0, "blocked": 1}
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="info", message="Escalate: 1 line, 0 kept, 0 rewritten, 0 flagged, 1 blocked").count() == 1


def test_failed_then_blocked_retry_remains_a_retryable_error(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target = lines[1].id
    _flag_lines(ctx, [target])
    runner = FakeEscalateRunner(fail=lambda req, n: "failed" if n == 1 else "blocked")
    job_id = _job(make_job_ctx, ctx)

    assert run_job(ctx, job_id, runner, stage="escalate") == "done_with_errors"
    assert len(runner.requests) == 2
    with ctx.Session() as db:
        assert db.get(Job, job_id).log
        assert db.query(AiResponse).filter_by(line_id=target, action="blocked").count() == 0
        assert not any(f.get("kind") == "blocked" for f in db.get(Line, target).flags)

    retry = FakeEscalateRunner(actions={target: {"action": "keep", "note": "fine"}})
    assert run_job(ctx, _job(make_job_ctx, ctx), retry, stage="escalate") == "done"
    assert len(retry.requests) == 1


def test_a_non_blocked_error_inside_the_ladder_never_marks_the_line(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target = lines[1].id
    _flag_lines(ctx, [target])
    runner = FakeEscalateRunner(fail=lambda req, n: "failed" if n == 4 else ("blocked" if n <= 6 else None))
    job_id = _job(make_job_ctx, ctx)

    assert run_job(ctx, job_id, runner, stage="escalate") == "done_with_errors"

    # The first request and ladder steps 1 and 2 are blocked, step 3 fails: the loop stops there (calls 5 and 6 are never made).
    assert len(runner.requests) == 4
    with ctx.Session() as db:
        assert db.query(AiResponse).filter_by(line_id=target, action="blocked").count() == 0
        assert not any(f.get("kind") == "blocked" for f in db.get(Line, target).flags)
        assert db.get(Job, job_id).log == [{"line_ids": [target], "error": "Runner error: boom 4"}]


def test_a_blocked_line_is_not_asked_again_until_it_changes(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target = lines[1].id
    _flag_lines(ctx, [target])
    runner = FakeEscalateRunner(fail=lambda req, n: "blocked")
    run_job(ctx, _job(make_job_ctx, ctx), runner, stage="escalate")
    runner = FakeEscalateRunner(fail=lambda req, n: "blocked")
    run_job(ctx, _job(make_job_ctx, ctx), runner, stage="escalate")
    assert not runner.requests
    with ctx.Session() as db:
        db.add(Revision(line_id=target, stage="autofix", author="agy", text="Changed"))
        db.commit()
    run_job(ctx, _job(make_job_ctx, ctx), runner, stage="escalate")
    assert len(runner.requests) == 6
    again = make_job_ctx(ctx, stage="draft", options={"pipeline": True, "escalate_again": True})
    run_job(ctx, again, runner, stage="escalate")
    assert len(runner.requests) == 12


def test_a_line_changed_while_its_blocked_calls_were_out_is_untouched(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target = lines[1].id
    _flag_lines(ctx, [target])
    runner = _edit_while_out(ctx, target, lambda line: setattr(line, "translation", "Human edit"))
    runner.fail = lambda req, n: "blocked"
    job_id = _job(make_job_ctx, ctx)
    run_job(ctx, job_id, runner, stage="escalate")
    assert len(runner.requests) == 6
    with ctx.Session() as db:
        assert db.query(AiResponse).filter_by(line_id=target, action="blocked").count() == 0
        assert not any(f.get("kind") == "blocked" for f in db.get(Line, target).flags)
        assert db.get(Job, job_id).log == []


def test_agy_blocking_everything_still_halts_the_run(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    ids = [line.id for line in lines[:6]]
    _flag_lines(ctx, ids)
    _group_size(ctx, 1)  # single lines walk the whole ladder
    runner = FakeEscalateRunner(fail=lambda req, n: "blocked")
    runner.max_concurrency = 1
    job_id = _job(make_job_ctx, ctx)
    assert run_job(ctx, job_id, runner, stage="escalate") == "failed"
    assert len(runner.requests) == 30
    with ctx.Session() as db:
        # The 30th call is line 5's last step: that call trips the halt, so line 5 is not marked.
        assert {row.line_id for row in db.query(AiResponse).filter_by(job_id=job_id, action="blocked")} == set(ids[:4])
        assert db.query(AiResponse).filter_by(line_id=ids[4], stage="escalate").count() == 0
        assert not any(f.get("kind") == "blocked" for f in db.get(Line, ids[4]).flags)
        # It falls through to the ordinary failure (the runner's own error text), asked again next run.
        assert db.get(Job, job_id).log == [
            {"line_ids": [ids[4]], "error": "Runner error: boom 30"},
            {"line_ids": [], "error": "Run stopped: agy blocks every prompt: raw text"},
        ]
        assert db.query(AiResponse).filter_by(line_id=ids[5], stage="escalate").count() == 0


# Grouped Escalate calls: up to Project.escalate_group_size lines of one file, at most ESCALATE_GROUP_SPAN apart.


def _group_file(ctx, targets, count=50, texts=None):
    """One file of accepted lines with the flagged ones at the ordinals in `targets`; returns their ids in order."""
    with ctx.Session() as db:
        script = ScriptFile(relative_path="group.ks", source_sha256="g")
        db.add(script)
        db.flush()
        rows = [
            Line(file_id=script.id, ordinal=i, line_type="narration", source_raw=f"群{i:03d}", source_hash=f"g{i}",
                 status="accepted", translation=f"G{i:03d}")
            for i in range(count)
        ]
        db.add_all(rows)
        for i in targets:
            rows[i].status, rows[i].flags = "drafted", [dict(OLD_FLAG)]
            rows[i].translation = (texts or {}).get(i, f"Draft {i}.")
        db.commit()
        return [rows[i].id for i in targets]


def _group_size(ctx, size):
    with ctx.Session() as db:
        db.query(Project).one().escalate_group_size = size
        db.commit()


def _keeps(ids):
    return {lid: {"action": "keep", "note": "fine"} for lid in ids}


class CappedEscalate(FakeEscalateRunner):
    prompt_cap = 30_000


class FallbackEscalate(FakeEscalateRunner):
    author, name, model = "api:fb", "fb-escalate", "fb-escalate-model"


def test_grouped_escalate_makes_one_call_per_group(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    ids = _group_file(ctx, [1, 3, 5, 7, 9, 40])
    runner = FakeEscalateRunner(actions=_keeps(ids))
    job_id = _job(make_job_ctx, ctx)

    assert run_job(ctx, job_id, runner, stage="escalate") == "done"

    assert sorted(req.line_ids for req in runner.requests) == sorted([tuple(ids[:5]), (ids[5],)])
    with ctx.Session() as db:
        for lid in ids:
            assert db.query(AiResponse).filter_by(line_id=lid, stage="escalate").count() == 1
        queued = db.query(JobEvent).filter_by(job_id=job_id, kind="escalate_queued").one()
        assert queued.message == "Escalate: 6 lines, 2 chunks of up to 5 lines"


def test_size_one_requests_match_today(ctx_with_lines, make_job_ctx):
    from app.translation.escalate import build_escalate_request
    from app.translation.pipeline import parser_config

    ctx, _ = ctx_with_lines
    ids = _group_file(ctx, [1, 3, 5])
    _group_size(ctx, 1)
    with ctx.Session() as db:
        project = db.query(Project).one()
        config = parser_config(project)
        expected = []
        for lid in ids:
            req = build_escalate_request(db, project, [db.get(Line, lid)], config)
            expected.append((req.system, req.user, req.line_ids))
    runner = FakeEscalateRunner(actions=_keeps(ids))
    job_id = _job(make_job_ctx, ctx)

    assert run_job(ctx, job_id, runner, stage="escalate") == "done"

    assert sorted((r.system, r.user, r.line_ids) for r in runner.requests) == sorted(expected)
    with ctx.Session() as db:
        queued = db.query(JobEvent).filter_by(job_id=job_id, kind="escalate_queued").one()
        assert queued.message == "Escalate: 3 lines, 3 chunks"


def test_group_size_is_read_once_per_stage(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    ids = _group_file(ctx, [1, 3, 5, 7, 9, 40])

    class Changing(FakeEscalateRunner):
        def translate(self, req, on_retry=None):
            if not self.requests:
                _group_size(ctx, 1)
            return super().translate(req, on_retry)

    runner = Changing(actions=_keeps(ids))
    runner.max_concurrency = 1
    assert run_job(ctx, _job(make_job_ctx, ctx), runner, stage="escalate") == "done"

    assert [req.line_ids for req in runner.requests] == [tuple(ids[:5]), (ids[5],)]


def test_over_budget_group_splits_to_singles(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    targets = [30, 31, 32, 33]
    ids = _group_file(ctx, targets, count=40, texts={i: "y" * 5_000 for i in targets})
    runner = CappedEscalate(actions=_keeps(ids))
    job_id = _job(make_job_ctx, ctx)

    run_job(ctx, job_id, runner, stage="escalate")

    assert runner.requests and all(len(req.line_ids) == 1 for req in runner.requests)
    with ctx.Session() as db:
        queued = db.query(JobEvent).filter_by(job_id=job_id, kind="escalate_queued").one()
        assert queued.message == "Escalate: 4 lines, 1 chunk"  # one group, split before any call
        job = db.get(Job, job_id)
        assert job.chunks_done == job.chunks_total  # each split adds the piece it makes
        log = job.log
        assert all(len(entry["line_ids"]) == 1 for entry in log)
        assert all(entry["error"] == f"Runner error: {ESCALATE_TOO_LONG}" for entry in log)
        failed = {entry["line_ids"][0] for entry in log}
        answered = {row.line_id for row in db.query(AiResponse).filter_by(job_id=job_id, stage="escalate")}
        assert answered | failed == set(ids) and not answered & failed
        assert answered  # a single line fits where its group did not


def test_a_stop_after_the_first_half_of_a_split_group_sends_no_second_call(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    targets = [30, 31, 32, 33]
    ids = _group_file(ctx, targets, count=40, texts={i: "y" * 4_000 for i in targets})
    job_id = _job(make_job_ctx, ctx)

    class StopsAfterFirst(CappedEscalate):
        def translate(self, req, on_retry=None):
            result = super().translate(req, on_retry)
            with ctx.Session() as db:
                db.get(Job, job_id).status = "cancelled"
                db.commit()
            return result

    runner = StopsAfterFirst(actions=_keeps(ids))
    runner.max_concurrency = 1

    run_job(ctx, job_id, runner, stage="escalate")

    assert [req.line_ids for req in runner.requests] == [tuple(ids[:2])]  # the second half was never sent
    with ctx.Session() as db:  # nor announced
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="chunk_sent").count() == 1


def test_an_uncapped_runner_sends_the_group_that_a_capped_one_splits(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    targets = [30, 31, 32, 33]
    ids = _group_file(ctx, targets, count=40, texts={i: "y" * 5_000 for i in targets})
    runner = FakeEscalateRunner(actions=_keeps(ids))  # no prompt cap: the ceiling is ESCALATE_GROUP_MAX_CHARS

    assert run_job(ctx, _job(make_job_ctx, ctx), runner, stage="escalate") == "done"

    assert [req.line_ids for req in runner.requests] == [tuple(ids)]


def test_blocked_group_splits_without_ladder_steps(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    ids = _group_file(ctx, [10, 11, 12, 13])
    singles = []

    def fail(req, n):
        if len(req.line_ids) > 1:
            return "blocked"
        singles.append(req.line_ids)
        return "blocked" if req.line_ids == (ids[0],) and singles.count((ids[0],)) == 1 else None

    runner = FakeEscalateRunner(actions=_keeps(ids), fail=fail)
    job_id = _job(make_job_ctx, ctx)

    assert run_job(ctx, job_id, runner, stage="escalate") == "done"

    multi = [req for req in runner.requests if len(req.line_ids) > 1]
    assert [req.line_ids for req in multi] == [tuple(ids), tuple(ids[:2]), tuple(ids[2:])]
    assert all(f"[#{lid}]" in req.user for req in multi[1:] for lid in req.line_ids)  # the halves are grouped
    with ctx.Session() as db:
        events = db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id).all()
        retries = [e for e in events if "Retrying" in (e.message or "")]
        assert retries and all(e.line_ids == [ids[0]] for e in retries)  # only the single line walked the ladder
        assert f"Retrying line #{ids[0]} with {ESCALATE_STEPS[0].label}" in retries[0].message
        for lid in ids:
            assert db.query(AiResponse).filter_by(line_id=lid, stage="escalate").count() == 1
        notes = [row.note or "" for row in db.query(AiResponse).filter_by(job_id=job_id, stage="escalate")]
        assert not any("Answered with" in note for note in notes if note)


def test_blocked_group_goes_whole_to_the_fallback(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    ids = _group_file(ctx, [10, 11, 12, 13])
    runner = FakeEscalateRunner(actions=_keeps(ids), fail=lambda req, n: "blocked")
    fallback = FallbackEscalate(actions=_keeps(ids))

    assert run_job(ctx, _job(make_job_ctx, ctx), runner, stage="escalate", fallback=fallback) == "done"

    assert [req.line_ids for req in fallback.requests] == [tuple(ids)]


def test_group_reply_missing_a_line_retries_only_it(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    ids = _group_file(ctx, [10, 11, 12])
    runner = FakeEscalateRunner(actions=_keeps(ids), drop=[ids[1]])

    run_job(ctx, _job(make_job_ctx, ctx), runner, stage="escalate")

    assert [req.line_ids for req in runner.requests] == [tuple(ids), (ids[1],)]


def test_quota_on_a_group_sends_all_its_lines_to_the_fallback(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    ids = _group_file(ctx, [10, 11, 12, 13])
    with ctx.Session() as db:
        db.query(Project).one().quota_action = "fallback"
        db.commit()
    runner = FakeEscalateRunner(actions=_keeps(ids), fail=lambda req, n: "quota")
    fallback = FallbackEscalate(actions=_keeps(ids))

    assert run_job(ctx, _job(make_job_ctx, ctx), runner, stage="escalate", fallback=fallback) == "done"

    assert [req.line_ids for req in fallback.requests] == [tuple(ids)]
    with ctx.Session() as db:
        for lid in ids:
            assert db.query(AiResponse).filter_by(line_id=lid, stage="escalate").one().author == "api:fb"


def test_one_refusal_leaves_the_neighbours_alone(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    ids = _group_file(ctx, [10, 11, 12])
    actions = {**_keeps(ids), ids[1]: {"action": "rewrite", "text": "word " * 80, "note": "longer"}}
    runner = FakeEscalateRunner(actions=actions)
    job_id = _job(make_job_ctx, ctx)

    run_job(ctx, job_id, runner, stage="escalate")

    assert [req.line_ids for req in runner.requests] == [tuple(ids)]
    with ctx.Session() as db:
        refused = db.get(Line, ids[1])
        assert refused.translation == "Draft 11." and any(f["stage"] == "escalate" for f in refused.flags)
        for lid in (ids[0], ids[2]):
            line = db.get(Line, lid)
            assert line.flags == []
            assert db.query(AiResponse).filter_by(line_id=lid, stage="escalate").one().action == "kept"
