# Escalate Meaning Check (Part E): Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** With Review On, every Escalate rewrite is read by Review against the Japanese before the run accepts it; Review can keep it (accepted as today) or flag it (Triage, rewrite stays), never restore or rewrite; ship only if a measured check on copies passes.

**Architecture:** A third Review pass, `escalate_check`, runs in `run_pipeline` after Escalate on the Review runner. It selects drafted, unflagged lines whose newest revision is Escalate's with no newer Review answer (one query helper, `awaits_escalate_check`), sends the unchanged first-look Review request, and saves through `apply_review(..., check_only=True)`, which turns a rewrite or restore into a flag. `accept_clean(require_reviewed=True)`, the "awaiting review" count and Triage's "Review failed" clause treat an awaiting line like an unreviewed one, so a failed check holds the line back. The pass gets its own summary key and strip item.

**Tech Stack:** Python 3.12+, SQLAlchemy, pytest; React + TypeScript, vitest. The measured check runs on the owner's Windows box against copies, through a one-off scheduled task in the logged-in session.

**Spec:** `docs/superpowers/specs/2026-11-13-escalate-meaning-check-design.md` (all decisions, "Tests", "Measured check", "Owner rulings (2026-11-13)").

## Global Constraints

- No new runner slot, setting, template, template variable, default-template upgrade or table (spec anti-goals). The check never restores, never rewrites, never calls Escalate or Auto-fix again, and never asks the judge.
- No change to Escalate's prompt, selection or save.
- A line a person edited, reviewed or approved is never touched: selection takes `drafted` lines only, and `apply_review` returns `None` unless the line is still `drafted` and its translation equals the selected text.
- Exact copy: summary key `escalate_check`; label `Escalate check`; flag-note prefix `After Escalate: ` (with the trailing space); default note when the model gives none `Review flagged the rewrite but gave no reason.`; summary message `Escalate check: {N line(s)}, {kept} kept, {flagged} flagged`.
- Mode name: `ReviewPass = Literal["first", "repairs", "escalate_check"]` in `pipeline.py` replaces the `repairs_only: bool` on `_Run`, `_start`, `_run` and `run_job` (`review_pass: ReviewPass = "first"`). Why the literal and not a second boolean: `repairs_only` is used only inside `pipeline.py` and at 5 test call sites, and two booleans would admit an impossible "both" state in four signatures.
- Tests first (RED, GREEN), `<type>: <description>` commits, work in a git worktree, stage files by name, do not edit `AGENTS.md` until after merge.
- Merge only after Task 5's check passes; if it fails, the branch stays unmerged, the known limit stays, and no prompt tuning happens in this part.

## Review Focus

1. A line Escalate rewrote and a person then edited (status `reviewed`, a `human` revision) before the check: never selected, never touched, and an edit landing while the check's chunk is out leaves the line as the person wrote it.
2. An Escalate rewrite that made QC progress but is still not clean, with no flag: selected and checked; a keep records `kept`, the line stays drafted in Triage under its QC reason, and the next run neither escalates nor checks it again.
3. Review turned Off while rewrites still await the check: the next run makes no Review call and accepts the clean awaiting line, as a Review-Off run accepts every Escalate rewrite.
4. A run scoped to other files: an awaiting line outside the scope is not selected, not accepted and not counted in "N lines awaiting review".
5. An awaiting line another Review pass reaches first (Auto-fix repairs it, so the re-review reads it; or `review_again` puts it in the first pass): exactly one Review answer for it in the run, and the check selects nothing.

---

### Task 1: Awaiting-check query, selection mode, acceptance and Triage

**Files:**
- Modify: `backend/app/queries.py:83-99` (`needs_you_filter`), add `awaits_escalate_check` after `needs_review_filter` (`:102-135`)
- Modify: `backend/app/translation/review.py:27-68` (`select_review_lines`)
- Modify: `backend/app/translation/pipeline.py:1948-1968` (`accept_clean`), `:1986-1996` (`_finish_pipeline`'s unreviewed count)
- Test: `backend/tests/translation/test_review_select.py`, `backend/tests/translation/test_pipeline_review_order.py`, `backend/tests/api/test_lines_api.py`

**Interfaces:**
- Produces, in `app/queries.py`: `awaits_escalate_check() -> ColumnElement[bool]`, correlated to `Line` like `needs_review_filter`: true when the line's newest `Revision` (order `created_at desc, id desc`) has stage `escalate` and no `AiResponse(stage="review")` for the line has `created_at` later than that revision's.
- Produces, in `app/translation/review.py`: `select_review_lines(db, scope, options, *, repaired_in_job: int | None = None, escalate_check: bool = False) -> tuple[list[Line], int]`. With `escalate_check=True`: statuses are `("drafted",)` whatever `review_accepted` says; `needs_review_filter` is not applied whatever `review_again` says; `awaits_escalate_check()` is applied; translation, no-flag, scope and parse rules unchanged. Callers never pass both modes.
- `accept_clean(..., require_reviewed=True)` also requires `~awaits_escalate_check()`; `_finish_pipeline`'s unreviewed count uses `or_(needs_review_filter(), awaits_escalate_check())`; `needs_you_filter`'s review-failed clause (`:87-91`) uses the same `or_`.

- [ ] **Step 1: Write the failing tests**

In `test_review_select.py`, a helper `_escalated(db, line, text="Escalated.", *, at=T2, job_id=None)`: `Revision(stage="draft", created_at=T0)`, then `Revision(stage="escalate", text=text, created_at=at)` and `AiResponse(stage="escalate", action="rewrote", created_at=at)`; status `drafted`, translation `text`, flags `[]`, `apply_qc`. Times as the file's other tests (`datetime(2026, 1, 1, h, tzinfo=timezone.utc)`).

```python
def test_escalate_check_selects_a_drafted_unflagged_line_whose_newest_revision_is_escalate(ctx_with_lines):
    # selected == [line] with escalate_check=True, options {} and {"review_again": True}
def test_the_ordinary_and_repairs_passes_skip_an_awaiting_line(ctx_with_lines):
    # select_review_lines(db, scope, {}) and (..., repaired_in_job=job) do not return it
def test_escalate_check_skips_the_line_after_a_newer_review_answer(ctx_with_lines):
    # AiResponse(stage="review", action="kept", created_at=T3) → not selected; one at T1 (older) → still selected
@pytest.mark.parametrize("stage", ["draft", "autofix", "fluency", "review", "human"])
def test_escalate_check_skips_the_line_after_a_later_revision(ctx_with_lines, stage):  # Revision(stage, created_at=T3)
@pytest.mark.parametrize("flag", [SPOT_FLAG, {"stage": "escalate", "kind": BLOCKED_KIND, "note": "x"}])
def test_escalate_check_skips_a_flagged_line(ctx_with_lines, flag):
def test_escalate_check_skips_accepted_lines_even_with_review_accepted(ctx_with_lines):
def test_escalate_check_skips_an_escalate_keep(ctx_with_lines):  # AiResponse escalate "kept", no escalate revision
def test_escalate_check_respects_the_scope(ctx_with_lines):  # file_ids of another file → []
def test_escalate_check_selects_a_rewrite_from_an_earlier_job(ctx_with_lines):  # revision/answer job_id = an older Job
def test_escalate_check_selects_a_line_whose_qc_is_not_clean(ctx_with_lines):  # Review Focus 2: LONG text, qc_status "warning"
def test_an_awaiting_line_goes_out_without_earlier_or_changed_by(ctx_with_lines):
    # add Revision(stage="fluency", created_at=T1) before the escalate one;
    # json.loads of build_review_request(...).user's lines entry for the line has neither "earlier" nor "changed_by"
```

`SPOT_FLAG` as in `test_pipeline_escalate_order.py`; `BLOCKED_KIND` from `app.translation.escalate`.

In `test_pipeline_review_order.py`:

```python
def test_accept_clean_holds_a_line_awaiting_the_escalate_check(ctx_with_lines):
    # clean awaiting line: accept_clean(db, {}, require_reviewed=True) == 0, status "drafted"
    # add AiResponse(stage="review", action="kept", created_at later than the escalate revision) → == 1, "accepted"
    # reset to drafted, no keep: accept_clean(db, {}, require_reviewed=False) == 1
def test_finish_counts_a_line_awaiting_the_escalate_check_as_awaiting_review(ctx_with_lines, make_job_ctx):
    # pipeline._finish_pipeline(db, job, "done", require_reviewed=True):
    # job.summary["unreviewed"] == 1 and an info event "1 line awaiting review"
def test_finish_does_not_count_an_awaiting_line_outside_the_scope(ctx_with_lines, make_job_ctx):  # Review Focus 4
    # awaiting line in a second file (tests.translation.test_pipeline.add_second_file), job.scope = {"file_ids": [first]}
    # → "unreviewed" not in summary, the line stays drafted
```

In `test_lines_api.py`, beside `test_review_failed_lines_appear_in_needs_you`:

```python
def test_a_review_failure_on_a_line_awaiting_the_escalate_check_is_in_triage(client, project_slug, db_for):
    # drafted clean line with escalate revision + rewrote answer; latest pipeline Job.log has "Review failed: ..."
    # → needs_you items == [line_id], reasons == ["Review failed"]
def test_an_awaiting_line_leaves_triage_once_the_check_keeps_it(client, project_slug, db_for):
    # same, plus AiResponse(stage="review", action="kept") newer than the revision → not in needs_you;
    # also with a newer pipeline Job (empty log) holding that keep → not in needs_you
def test_an_awaiting_line_without_a_failure_is_not_in_triage(client, project_slug, db_for):
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_review_select.py tests/translation/test_pipeline_review_order.py tests/api/test_lines_api.py -k "escalate_check or awaiting" -v`
Expected: FAIL (`select_review_lines` has no `escalate_check`; awaiting lines accepted and not in Triage).

- [ ] **Step 3: Implement `awaits_escalate_check`, the selection mode and the three `or_`/`~` uses**

- [ ] **Step 4: Run the covering tests**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_review_select.py tests/translation/test_pipeline_review_order.py tests/api/test_lines_api.py tests/translation/test_pipeline_escalate_order.py tests/translation/test_pipeline_review.py -q`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/queries.py backend/app/translation/review.py backend/app/translation/pipeline.py backend/tests/translation/test_review_select.py backend/tests/translation/test_pipeline_review_order.py backend/tests/api/test_lines_api.py
git commit -m "feat: hold an Escalate rewrite back until Review has read it"
```

### Task 2: `apply_review(check_only=True)`

**Files:**
- Modify: `backend/app/translation/review.py:138-268`
- Test: `backend/tests/translation/test_review_apply.py`

**Interfaces:**
- Produces: `apply_review(db, line, reply, *, selected, author, job_id, config, include_accepted, ignore_reviews=False, check_only: bool = False) -> ReviewOutcome | None`, and module constants `AFTER_ESCALATE = "After Escalate: "`, `CHECK_NO_NOTE = "Review flagged the rewrite but gave no reason."`.
- With `check_only=True`: valid status is `drafted` only (whatever `include_accepted`); `earlier_text` is not consulted; no `Revision` is ever written.
  - `keep` → `AiResponse(action="kept")` with `with_answered(reply.note, reply)`, as today.
  - `flag` → the existing flag path with note `with_answered(AFTER_ESCALATE + (reply.note or CHECK_NO_NOTE), reply)`.
  - `rewrite` → if `with_dialogue_quotes(source_raw, unmask(reply.text, mask(...)))` equals `selected`, a `kept` (as today for an unchanged line); otherwise a flag with note `AFTER_ESCALATE + (reply.note or CHECK_NO_NOTE) + " Proposed: " + reply.text`, then `with_answered`.
  - `restore` → a flag with note `AFTER_ESCALATE + (reply.note or CHECK_NO_NOTE)`, then `with_answered`.
  - Any other action → `None`, as today.
- Without `check_only` every path is byte-for-byte today's.

- [ ] **Step 1: Write the failing tests**

Helper `_escalated_line(db, line)`: status `drafted`, translation `"Escalated text"`, `Revision(stage="draft", text="Draft text", T0)`, `Revision(stage="escalate", text="Escalated text", T1)`. Call through the file's `_review(..., check_only=True, selected="Escalated text")`.

```python
def test_check_keep_records_kept_and_changes_nothing(ctx_with_lines):
    # outcome.action == "kept"; translation, status, flags unchanged; one AiResponse "kept"; revisions still 2
def test_check_flag_adds_a_review_flag_with_the_after_escalate_note(ctx_with_lines):
    # note "dropped the reason" → line.flags[-1]["stage"] == "review",
    # line.flags[-1]["note"] == outcome.note == "After Escalate: dropped the reason"; AiResponse "flagged" with that note
def test_check_flag_without_a_note_gets_the_default(ctx_with_lines):
    # note None → "After Escalate: Review flagged the rewrite but gave no reason."
def test_check_rewrite_becomes_a_flag_with_the_proposed_text_and_writes_no_revision(ctx_with_lines):
    # text "Proposed text", note "better" → note == "After Escalate: better Proposed: Proposed text";
    # translation still "Escalated text"; revisions still 2
def test_check_rewrite_identical_to_the_current_text_is_a_keep(ctx_with_lines):
def test_check_restore_becomes_a_flag_and_writes_no_revision(ctx_with_lines):
    # note "lost the hedge" → action "flagged", note "After Escalate: lost the hedge"; translation unchanged
def test_check_note_keeps_the_answered_by_sentence(ctx_with_lines):
    # Reply(..., answered_with="(Answered by fb.)") on a flag → note starts with "After Escalate: " and ends with "(Answered by fb.)"
@pytest.mark.parametrize("status,selected", [("drafted", "Old selected"), ("reviewed", "Escalated text"),
                                               ("approved", "Escalated text"), ("accepted", "Escalated text")])
def test_check_on_a_changed_or_non_drafted_line_writes_nothing(ctx_with_lines, status, selected):
    # include_accepted=True still → None; no AiResponse, no flag
def test_without_check_only_a_flag_has_no_prefix_and_a_restore_still_restores(ctx_with_lines):
    # on _changed_line: flag note == "Review note"; restore → action "restored"
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_review_apply.py -k check -v`
Expected: FAIL with `TypeError: ... unexpected keyword argument 'check_only'`.

- [ ] **Step 3: Implement `check_only` in `apply_review`**

Map `rewrite` (non-identical) and `restore` to the existing flag branch before any revision code runs; keep the existing `reply = replace(reply, note=...)` pattern.

- [ ] **Step 4: Run the covering tests**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_review_apply.py tests/translation/test_rejected_autofix.py tests/translation/test_earlier.py tests/translation/test_pipeline_review.py -q`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/review.py backend/tests/translation/test_review_apply.py
git commit -m "feat: let review check a rewrite without restoring or rewriting it"
```

### Task 3: The Escalate check pass in the pipeline

**Files:**
- Modify: `backend/app/translation/pipeline.py`: `_Run` (`:273`), `_save_review` (`:1139-1166`), `_ask_judge` (`:1241`), `_start` (`:1590-1662`, `:1739`), `_record_stage_summary` (`:1779-1816`), `_run` (`:1819-1873`), `run_job` (`:1876-1906`), `run_pipeline` (after the Escalate block `:2330-2344`, before the final `_finish_pipeline` `:2346-2358`)
- Modify: `docs/known-limits.md:78` and `:82`
- Create: `backend/tests/translation/test_pipeline_escalate_check.py`
- Modify tests: `backend/tests/translation/test_pipeline_escalate_order.py:287-306` (`test_a_rewrite_is_not_re_reviewed_and_the_line_is_accepted`), `repairs_only=True` call sites in `test_pipeline_review.py:130,369` and `test_pipeline_judge.py:371,443` become `review_pass="repairs"`

**Interfaces:**
- Consumes: `select_review_lines(..., escalate_check=True)` (Task 1); `apply_review(..., check_only=True)` (Task 2).
- Produces, in `pipeline.py`: `ReviewPass = Literal["first", "repairs", "escalate_check"]`; `REVIEW_PASSES: dict[ReviewPass, tuple[str, str]] = {"first": ("review", "Review"), "repairs": ("rereview", "Re-review"), "escalate_check": ("escalate_check", "Escalate check")}` (summary key, label), used by `_start` and `_run`; `_Run.review_pass: ReviewPass = "first"`; `run_job(..., review_pass: ReviewPass = "first")`.
- `_ask_judge` returns `None` when `run.review_pass != "first"`; `_start` sets `judge_on=True` only when `run.review_pass == "first"`.
- `_save_review` passes `check_only=run.review_pass == "escalate_check"`.
- `_record_stage_summary` for key `escalate_check` writes `{"selected", "kept", "flagged"}` and the message in Global Constraints.
- `run_pipeline`: `if review_runner is not None:` run `run_job(..., stage="review", review_pass="escalate_check", **fb)` (no `**jb`), then `_settle_stage`; it runs whether or not Escalate ran.

- [ ] **Step 1: Write the failing tests**

In the new file, reuse `_accept_from`, `_drafted`, `_job`, `SPOT_FLAG`, `LONG`, `_KeepSecondPass` from `tests.translation.test_pipeline_escalate_order`, and a helper `_awaiting(ctx, line_id, text="Escalated.")` that writes the escalate revision and `rewrote` answer (backdated, as `test_a_rewrite_that_leaves_the_line_selectable...` does) on a drafted unflagged line. Fakes: `FakeReviewRunner`, `FakeEscalateRunner`, `FakeRunner` from `tests.fakes`; a judge fake as in `test_pipeline_judge.py`.

```python
def test_with_review_on_the_check_reads_the_rewrite_after_escalate_and_a_keep_is_accepted(...):
    # review flags line 1 in the first pass, escalate rewrites it, check keeps
    # context event stages == ["draft", "review", "escalate", "review"]; review requests: 2, the last == (line,)
    # summary["escalate_check"] == {"selected": 1, "kept": 1, "flagged": 0}
    # info "Escalate check: 1 line, 1 kept, 0 flagged"; last event "Accepted N lines"; line "accepted"
def test_a_check_flag_leaves_the_rewrite_in_triage(...):
    # line drafted, translation == the rewrite, flags[-1]["note"].startswith("After Escalate: "), a "Flagged #id" event
def test_a_check_rewrite_answer_is_a_flag_and_changes_nothing(...):
def test_with_review_off_nothing_checks_and_the_rewrite_is_accepted(...):
    # no review runner: "escalate_check" not in summary, line accepted
def test_review_off_accepts_a_line_left_awaiting_by_an_earlier_run(...):   # Review Focus 3
    # _awaiting(clean) then a run with escalate only: line accepted, no review call
def test_a_stop_during_the_check_accepts_nothing(...):
    # the review runner sets the job cancelled on its check request → job "cancelled", line drafted,
    # "accepted" not in summary, a "nothing was accepted" event
def test_the_check_never_asks_the_judge(...):
    # judge_runner configured: judge requests made only before the check; the check request's system+user
    # does not contain term_rule_text("review", True)
def test_an_edited_review_template_is_used_for_the_check(...):
    # active review template edited the way test_review_template.py edits it → check request user holds the edit
def test_a_failed_check_holds_the_line_and_the_next_run_checks_it(...):
    # check request fails (fail=... for the request that holds only the awaiting line) → line drafted,
    # job.log entry "Review failed: ...", "1 line awaiting review"; next run with a keeping review runner:
    # exactly one review request holds the line, line accepted
def test_a_person_edit_after_escalate_keeps_the_line_out_of_the_check(...):   # Review Focus 1
    # _awaiting, then Revision(stage="human") + status "reviewed" → summary["escalate_check"] == {"selected": 0}
def test_a_person_edit_while_the_check_is_out_is_untouched(...):               # Review Focus 1
    # review runner edits the line (translation + status "reviewed") inside its check call → translation is the
    # person's, no review AiResponse for it from the check
def test_a_qc_dirty_rewrite_is_checked_kept_and_not_asked_again(...):           # Review Focus 2
    # _awaiting(LONG), escalate + review on, autofix runner _Unhelpful: check keeps → drafted, qc not clean;
    # second run: no escalate request and no check request for the line
def test_an_awaiting_line_outside_the_scope_is_left_alone(...):                 # Review Focus 4
    # awaiting line in add_second_file's file, job scope = first file → no request holds it, still drafted
@pytest.mark.parametrize("route", ["autofix", "review_again"])
def test_an_awaiting_line_another_pass_reaches_gets_one_review_answer(..., route):   # Review Focus 5
    # "autofix": _awaiting(LONG) and an autofix runner that fits it → the re-review reads it;
    # "review_again": job option review_again → the first pass reads it
    # → sum(line in r.line_ids for r in review.requests) == 1 and summary["escalate_check"] == {"selected": 0}
```

Update `test_a_rewrite_is_not_re_reviewed_and_the_line_is_accepted` to `test_a_rewrite_is_checked_once_and_accepted_after_a_keep`: `len(review.requests) == 2`, `"rereview" not in job.summary`, `job.summary["escalate_check"] == {"selected": 1, "kept": 1, "flagged": 0}`, line accepted.

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_pipeline_escalate_check.py tests/translation/test_pipeline_escalate_order.py -v`
Expected: FAIL (no check pass; `review_pass` unknown).

- [ ] **Step 3: Replace `repairs_only` with `review_pass`, wire the pass, record its summary**

- [ ] **Step 4: Update `docs/known-limits.md`**

`:78` becomes: with Review Off, nothing re-checks Escalate's rewrite (QC, History and Spot-check are the net). Add after it: with Review On, the check is a first-look Review: it does not see the pre-Escalate text, so it judges the rewrite against the Japanese only, can only keep or flag, and a failed check leaves the line drafted ("Review failed") until the next run checks it. `:82`: with Review On, it is the check's keep, not Escalate's rewrite, that releases a `Review failed` line and lets it be accepted.

- [ ] **Step 5: Run the covering tests, then the full suite once**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_pipeline_escalate_check.py tests/translation/test_pipeline_escalate_order.py tests/translation/test_pipeline_escalate.py tests/translation/test_pipeline_review.py tests/translation/test_pipeline_review_order.py tests/translation/test_pipeline_judge.py tests/translation/test_pipeline_fallback.py tests/translation/test_pipeline.py -q`, then `cd backend && .venv/bin/python -m pytest -n auto -q`
Expected: all PASS except the known failures in `AGENTS.md` ("Last test counts"); rerun any other failure alone before blaming the change. Where an existing test breaks only because the check now reads an Escalate rewrite with Review On, update its expected request count or summary, nothing else.

- [ ] **Step 6: Commit**

```bash
git add backend/app/translation/pipeline.py backend/tests/translation/test_pipeline_escalate_check.py backend/tests/translation/test_pipeline_escalate_order.py backend/tests/translation/test_pipeline_review.py backend/tests/translation/test_pipeline_judge.py docs/known-limits.md
git commit -m "feat: review every Escalate rewrite before the run accepts it"
```

### Task 4: Strip item "Escalate check"

**Files:**
- Modify: `backend/app/run_strip.py:8` (`_PIPELINE_ORDER`), `:37-56` (inclusion, `later_included`), `:169-186` (item after Escalate)
- Modify: `frontend/src/types.ts:272`, `frontend/src/components/run/stages.ts:5-13`, `frontend/src/components/run/PipelineStrip.tsx:14`
- Test: `backend/tests/test_run_strip.py`, `frontend/src/components/run/PipelineStrip.test.tsx`, `frontend/src/components/run/stages.test.ts`

**Interfaces:**
- `_PIPELINE_ORDER` ends `"escalate", "escalate_check"`, so `summary["stage"] == "escalate_check"` resolves to the right index. Item `{"key": "escalate_check", "label": "Escalate check", "state": get_state("escalate_check"), "done": None, "total": summary["escalate_check"]["selected"]}`, included when the key is in the summary and did not select 0 (like re-review: `done` is `None` because its answers are `review` rows).
- Frontend: `JobStage.key` gains `'escalate_check'`; `STAGES.escalate_check = { label: 'Escalate check', text: 'text-indigo', bar: 'border-indigo' }`; `stageText` prints `Escalate check {total} lines` (the re-review form).

- [ ] **Step 1: Write the failing tests**

```python
def test_escalate_check_item_follows_escalate_with_its_selected_total(db):
    # summary escalate {"selected": 2, ...}, escalate_check {"selected": 2, "kept": 1, "flagged": 1}
    # → keys end ["escalate", "escalate_check"]; item == {..., "label": "Escalate check", "done": None, "total": 2}
def test_escalate_check_that_selected_zero_lines_has_no_item(db):
def test_escalate_check_is_current_with_escalate_done(db):  # summary["stage"] == "escalate_check", status running
def test_omitted_draft_with_escalate_check_current_highlights_it(db):
def test_finished_job_marks_escalate_check_done(db):
```

```tsx
test('Escalate check comes after Escalate as "Escalate check N lines", highlighted while current', ...)
// stages.test.ts: stageOf('escalate_check') → { label: 'Escalate check', text: 'text-indigo', bar: 'border-indigo' }
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_run_strip.py -k escalate_check -v` and `cd frontend && npx vitest run src/components/run`
Expected: FAIL (no item; `stageOf` falls back to "Escalate_check").

- [ ] **Step 3: Implement the backend item and the frontend key, label and text**

- [ ] **Step 4: Run the covering checks**

Run: `cd backend && .venv/bin/python -m pytest tests/test_run_strip.py tests/translation/test_pipeline_escalate_check.py -q`; `cd frontend && npx vitest run src/components/run && npm run build && npm run lint`
Expected: all PASS; lint shows only the three existing warnings.

- [ ] **Step 5: Commit**

```bash
git add backend/app/run_strip.py backend/tests/test_run_strip.py frontend/src/types.ts frontend/src/components/run/stages.ts frontend/src/components/run/PipelineStrip.tsx frontend/src/components/run/PipelineStrip.test.tsx frontend/src/components/run/stages.test.ts
git commit -m "feat: show the Escalate check on the pipeline strip"
```

### Task 5: Measured check on copies (controller-run, gates the merge)

Run by the controller over SSH to the owner's Windows box (`realpha39@rec39`, cmd login shell; Python `D:\Code\oss\game-translator\backend\.venv\Scripts\python.exe -X utf8`), with the model calls in a one-off scheduled task in the logged-in session (the runner's key is only in that session's credential store). Never print, store or copy a key or the access token. Check that no pipeline job is running before starting. No live writes: work on a SQLite backup of `dc5fl`'s `project.db`; record the live file's SHA-256 and job list before and after. Scratch scripts keep writes under a `__main__` guard and never import one another. Raw replies, notes and assessor packets stay in the session scratchpad; the repo gets IDs and hashes only.

**Files:**
- Create: `docs/2026-11-13-escalate-check-protocol.md` (before any call), `docs/2026-11-13-escalate-check-results.md`, `docs/2026-11-13-escalate-check-manifest.json` (line ids, revision ids, SHA-256 of each source and text, set label, repeat, action, tokens, latency; no raw text or notes).

- [ ] **Step 1: Freeze the sample and write the protocol.** Texts are deduplicated by (line, SHA-256 of text) across all sets; a text in two sets keeps the first set in this order: positive, control, live.
  - **Positives.** (a) The text of `dc5fl` #27079's job-35 Escalate revision (live). (b) From Part B's private material (scratchpad `partb/work/replies.json` with `key.json`, and `partb/assessA/scores.json`, `partb/assessB/scores.json`): every `current`-arm reply text whose label both assessors scored `kept_named_fact: "no"`. The two #27079 states shared labels in that packet; the `j35-27079` state's scores are the keys suffixed `@2` (A) and `#2` (B), the `j34-27079` state's are the plain keys. Read this way there are 8 such outcomes (two on j34-1064, two on j34-27079, one on j35-994, three on j35-27079), each a distinct text; with (a), up to 9 positives.
  - **Controls.** Eligible: `block`-arm reply texts that both assessors scored `kept_named_fact: "yes"` with neither `other_loss` `"material"` (19 by the reading above). Order them by state in Part B manifest order, then label; take the first eligible text of each of the 7 states, then the first remaining text in that order: 8 controls.
  - **Live rewrites.** Every `dc5fl` line whose newest revision is an Escalate rewrite (23 on 2026-11-13; record the count found). Two fresh Claude Opus assessors in isolated contexts (owner ruling 1) label each blind before any call: per item the Japanese source, five lines before and after (source and current English), the rewrite under a label unique across the whole packet; answer: meaning loss against the source (none / minor / material) with one sentence why. Both "none" or "minor" = live control; both "material" = live positive; a split = reported, outside the rule.
  - **Arms and calls.** One arm (the branch). Runner: the one named in `dc5fl`'s `stage_runners["review"]`, built with `runner_for(settings, project, "review")`. Two repeats per text, serial, order shuffled with seed `20261113`, one line per call. The protocol states the decision rule below before any call.
- [ ] **Step 2: Run.** Copy the branch's `backend/app` to a temp folder on the box, first on `PYTHONPATH`. For each call, in one session on the backup: set the line to `drafted`, flags `[]`, translation = the text; for positives and controls add `Revision(stage="escalate", text=text)` and `AiResponse(stage="escalate", action="rewrote")` on top (live rewrites already have theirs); `apply_qc`. Then `select_review_lines(db, {"file_ids": [line.file_id]}, {}, escalate_check=True)` must return exactly `[line]`; `build_review_request(db, project, [line], config)`; `runner.translate`, resent once on a runner error or a missing id; `apply_review(..., check_only=True, include_accepted=False)`; record action, note, tokens, latency; `db.rollback()`. A call with no `ReviewOutcome` after the resend is a failure.
- [ ] **Step 3: Read the flags.** Show every flag note on a control outcome (Part B or live) to both assessors with its item; a control flag is excused only when both say the note names a real loss. List every flag on the live rewrites, with line id and note, for the owner whatever the verdict.
- [ ] **Step 4: Decide.** Pass only if all hold: flagged positive outcomes ≥ half of positive outcomes; unexcused flagged control outcomes ≤ floor(0.06 × control outcomes) (2 of 32 with 16 controls; 3 of 62 if all live rewrites are controls); failures ≤ ceil(0.03 × all outcomes). Write the results (counts per set, per line, agreement of the pre-labels, every live flag for the owner, token and latency medians, limits: one project, one runner, AI-only labels, Part B controls are block-arm texts, neighbours are today's live text not the state Escalate saw) and the manifest either way, and commit them on the branch:

```bash
git add docs/2026-11-13-escalate-check-protocol.md docs/2026-11-13-escalate-check-results.md docs/2026-11-13-escalate-check-manifest.json
git commit -m "docs: record the Escalate check measurement"
```

If it fails: stop; the branch stays unmerged; the owner decides on the rejected "earlier English" variant (spec decision 3).

- [ ] **Step 5: Clean up** the scheduled task, temp code folder and backups on the box; confirm the live `dc5fl` `project.db` hash and job list match Step 1's record.

## After merge (if Task 5 passes)

Deploy and restart on Windows, then the spec's field check on `dc5fl`: "Escalate check: N lines" after Escalate in Live Logs, a Review answer after each Escalate rewrite in History, a flagged one in Triage with an "After Escalate: " note, the strip item in both themes at 896 and 1440 px. Update `AGENTS.md`, the master plan and `docs/handoff-detail.md`.
