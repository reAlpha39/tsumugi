# Fallback runner (P2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Every subagent runs on sonnet (AGENTS.md).

**Goal:** One optional fallback runner per project answers the lines a Run pipeline stage's own runner gave up on (blocked at once with the full prompt; failed after the usual retry, before the split).

**Architecture:** The fallback is resolved at run start like the optional stage runners and travels on `_Run` (with a per-run semaphore). `_solve` in `pipeline.py` hands a piece to it at most once; a fallback reply is tagged on `RunnerResult` and on each `Reply` (`answered_with` sentence, `answered_by` author), so every stage save path writes the fallback's author and sentence and `_save` counts it into `summary["fallback"]`. The frontend adds a Settings row, a strip line and an indigo log message.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; React, TypeScript, Tailwind, vitest.

**Spec:** `docs/superpowers/specs/2026-10-30-fallback-runner-design.md`

## Global Constraints

- A project with no fallback set behaves exactly as today: no extra call, no `fallback` event, no `summary["fallback"]` key. Every existing test passes unchanged.
- Stored as `stage_runners["fallback"]`; any runner kind; skipped when its name equals the stage runner's name; skipped for a batch draft runner (`is_batch_runner`), which never goes through `_solve`.
- Pipeline only (`POST /pipeline`); `POST /jobs` neither resolves nor checks it.
- 409 detail for a set but missing fallback: `no fallback runner`.
- Note sentences, exact: `(Answered by {fallback}: {runner} blocked the prompt.)` and `(Answered by {fallback}: {runner} failed.)`.
- Event kind `fallback` (a decision kind). Messages, exact: `{runner} blocked the prompt for {lines}. Sending it to {fallback} with the full prompt, {n:,} characters` and `{runner} still failed on {lines} ({reason}). Sending them to {fallback}`; `{lines}` is `describe_lines(ids)`, `{reason}` is `str(error)[:120]`.
- Failure text when the fallback also failed: `Runner error: {primary error} (fallback {name} also failed: {fallback error})`.
- Summary: `summary["fallback"] = {"answered": n, "blocked": a, "failed": b}`, counted per line the fallback returned an entry for.
- UI copy rules: sentence case, no emoji, IBM Plex Sans; existing tokens only.

## Review Focus

- A fallback that answers with ids the request never asked for, or an empty reply: treated as missing ids, not as answers, and not counted. Test in Task 2.
- Stop pressed while the fallback call is out: the job ends `cancelled` and nothing from that call is saved, as with a stage-runner call. Test in Task 2.
- Escalate blocked line, fallback fails, every ladder step blocked: the `Blocked by prompt filter` mark still lands (no regression of P1). Test in Task 2.
- A fallback reply the stage refuses (fluency guard trip, Escalate refused rewrite): the saved flag or note still carries the sentence and the fallback's author. Test in Task 3.
- The fallback runner deleted from Settings after the project names it: 409 at start, and the Settings row shows "Missing runner". Tests in Task 1 and Task 4.

---

### Task 1: Resolve the fallback and carry it to every stage

**Files:**
- Modify: `backend/app/api/jobs.py` (`_start`)
- Modify: `backend/app/translation/pipeline.py` (`_Run`, `run_pipeline`, `run_job`, `_run`, `_start`, `_start_queued_stage`, `_run_escalate`, and every `_Run(...)` construction)
- Modify: `frontend/src/components/run/RunHeader.tsx` (409 message map)
- Test: `backend/tests/api/test_pipeline_fallback_start.py`, `backend/tests/translation/test_pipeline_fallback.py` (new; Task 2 extends it)

**Interfaces:**
- Produces: `_Run.fallback: Runner | None = None`, `_Run.fallback_gate: threading.Semaphore | None = None` (shared by all stages of one run); `run_pipeline(..., fallback_runner: Runner | None = None)`; `run_job(..., fallback: Runner | None = None)` passed down to `_run` and `_start`. Helper `_fallback_for(runner: Runner, fallback: Runner | None) -> Runner | None` returns `None` when `fallback is None`, `fallback.name == runner.name`, or `is_batch_runner(runner)`.

- [ ] **Step 1: Write failing tests**
  - `test_a_missing_fallback_runner_refuses_the_run`: project `stage_runners={"draft": "fake", "fallback": "gone"}` → `POST /pipeline` is 409 with detail `no fallback runner`.
  - `test_jobs_route_ignores_the_fallback`: same project → `POST /jobs` is 201.
  - `test_the_fallback_reaches_every_stage_run` (in `test_pipeline_fallback.py`): monkeypatch `_solve` to record `run.stage, run.fallback.name if run.fallback else None`; run `run_pipeline` with draft, review, fluency and escalate runners and `fallback_runner=FakeRunner` renamed `fb`; assert every recorded stage has `fb`.
  - `test_no_fallback_for_the_same_runner`: fallback with the stage runner's name → `run.fallback is None` for that stage.
- [ ] **Step 2: Run them, expect FAIL** — `cd backend && .venv/bin/python -m pytest tests/api/test_pipeline_fallback_start.py tests/translation/test_pipeline_fallback.py -v`
- [ ] **Step 3: Implement.** In `_start` (jobs.py), when `pipeline` and `(project.stage_runners or {}).get("fallback")`, resolve with `runner_for(..., "fallback")` with the same `AgyPathError`/`LookupError` handling as the other optional runners (`no fallback runner`); add `"fallback": fallback_runner is not None` to `options`; pass `fallback_runner=` to `run_pipeline`. In `run_pipeline`, create one `threading.Semaphore(fallback_runner.max_concurrency)` and pass `fallback` and the gate through every stage start so each `_Run` gets `fallback=_fallback_for(stage_runner, fallback_runner)`. Add `'no fallback runner': 'Choose a fallback runner in Settings, or turn Fallback off.'` to the RunHeader map.
- [ ] **Step 4: Run the new tests and the full backend suite, expect PASS** — `.venv/bin/python -m pytest -q`
- [ ] **Step 5: Commit** — `feat: resolve the fallback runner and carry it to every stage`

### Task 2: Hand off in `_solve`

**Files:**
- Modify: `backend/app/translation/pipeline.py` (`_call`, `_finish`, `_solve`), `backend/app/translation/runners.py` (`Reply`, `RunnerResult`), `backend/app/translation/ladder.py` (`Streaks`), `backend/app/translation/events.py` (`DECISION_KINDS`)
- Test: `backend/tests/translation/test_pipeline_fallback.py`, `backend/tests/translation/test_ladder.py`

**Interfaces:**
- Consumes: `_Run.fallback`, `_Run.fallback_gate` (Task 1).
- Produces:
  - `Reply.answered_by: str | None = None` (author of the runner that answered, set by the pipeline only). `Reply.answered_with` (exists) now also carries the fallback sentence.
  - `RunnerResult.fallback: Literal["blocked", "failed"] | None = None`.
  - `Streaks.rescued() -> None`: resets the blocked count only.
  - `_call(db, run, job, request, runner: Runner | None = None) -> RunnerResult`: `runner` defaults to `run.runner`; a fallback call holds `run.fallback_gate` and on success calls `streaks.rescued()` instead of `streaks.reply()`; failures count as today.
  - `_finish(..., runner: Runner | None = None)`: the missing-ids retry goes to `runner`.
  - `Failure` unchanged; `failure.blocked` still drives Escalate's mark.

- [ ] **Step 1: Write failing tests** (a `Scripted` runner in the test file wraps `FakeRunner` and raises `RunnerError(reason=...)` from a per-call list; name `fb`, author `api:fb`, model `fb-model`)
  - `test_streaks_rescued_resets_only_blocked` (test_ladder.py): two `failed`, `rescued()`, more `failed` reach `FAILED_LIMIT` at the original count; blocked count back to 0.
  - `test_blocked_goes_to_the_fallback_with_the_same_request`: stage runner blocked once → fallback called once with `request.user == ` the stage runner's request; no `retry` event; one `fallback` event with the blocked message; result tagged `fallback="blocked"`, replies have `answered_by="api:fb"` and the blocked sentence.
  - `test_blocked_and_fallback_fails_runs_the_ladder`: fallback raises → stage runner then gets `BLOCKED_STEPS` in order; fallback called exactly once.
  - `test_escalate_blocked_everywhere_still_marks_blocked`: escalate stage, stage runner always blocked, fallback fails → `Failure.blocked is True` for the line (P1 path intact).
  - `test_failed_goes_to_the_fallback_after_the_retry_before_the_split`: 4-line chunk, stage runner `failed` twice → fallback gets one 4-line request; no `Splitting` retry event.
  - `test_failed_and_fallback_fails_splits_on_the_stage_runner`: fallback raises → split parts call only the stage runner; final failure text matches `Runner error: <primary> (fallback fb also failed: <fb error>)`.
  - `test_fallback_is_asked_once_per_piece`: fallback fails on a blocked 4-line chunk, a split part is then blocked again → fallback call count stays 1.
  - `test_partial_fallback_reply_retries_leftovers_on_the_fallback`: fallback drops one id twice → that line fails with `MISSING_ERROR`; stage runner not called again for it.
  - `test_unasked_ids_and_empty_replies_are_missing`: fallback answers an id outside the request and nothing else → treated as missing, no answers tagged.
  - `test_stop_during_the_fallback_call_saves_nothing`: fallback's `translate` sets the job `cancelled` before returning → `_Stopped` path, no revision written.
  - `test_halt_before_the_fallback_skips_it`: streaks halted → no fallback call.
  - `test_failed_streak_still_halts_with_a_working_fallback`: stage runner always times out, fallback always answers → run ends `failed` with the streak message after `FAILED_LIMIT` stage-runner failures.
  - `test_fallback_calls_respect_its_concurrency`: fallback `max_concurrency=1`, 4 files in parallel all blocked → the fallback never sees two calls at once (a counter inside `translate`).
  - `test_no_fallback_is_unchanged`: run with `fallback=None` → no `fallback` event; call sequence equals today's.
- [ ] **Step 2: Run them, expect FAIL** — `.venv/bin/python -m pytest tests/translation/test_pipeline_fallback.py tests/translation/test_ladder.py -v`
- [ ] **Step 3: Implement.** Add `"fallback"` to `DECISION_KINDS`. In `_solve`, keep a local `fallback_tried` flag (the piece is the one `_solve` was called with; the split recursion does not pass a fallback, so parts never call it). Order on the first call's error:
  - `blocked` and `run.fallback`: record the `fallback` event, call `_call(..., runner=run.fallback)` with the same request, then `_finish(..., runner=run.fallback)`; on success tag the result (below) and return; on `RunnerError` fall through to today's ladder.
  - `failed`: today's one retry; if it still fails and `run.fallback` and not tried, record the event and call the fallback the same way; on its failure keep the fallback error for the failure text, then split as today with no fallback.
  - other reasons (`timeout`, `too_long`, no reason): same as `failed` minus the retry (today they skip it).
  Tagging: `replace(result, fallback=kind, replies={lid: replace(r, answered_by=run.fallback.author, answered_with=SENTENCE) ...})`. `_Stopped`, `_proceed` and the halt checks run before the fallback call exactly as before a ladder step.
- [ ] **Step 4: Run the new tests and the full backend suite, expect PASS**
- [ ] **Step 5: Commit** — `feat: hand blocked and failed pieces to the fallback runner`

### Task 3: Save with the fallback's author and sentence, and count it

**Files:**
- Modify: `backend/app/translation/pipeline.py` (`_save`, `_save_draft`, `_save_autofix`, `_save_review`, `_save_fluency`, `_save_escalate`, `_record_outcome` callers), `backend/app/translation/escalate_apply.py` only if its `answered_with` handling needs the author, and the review/fluency/autofix apply helpers that write the note
- Test: `backend/tests/translation/test_pipeline_fallback.py`

**Interfaces:**
- Consumes: `Reply.answered_by`, `Reply.answered_with`, `RunnerResult.fallback` (Task 2).
- Produces: `with_answered(note: str | None, reply: Reply) -> str | None` in `runners.py`: `note` unchanged when `reply.answered_with` is None; the sentence alone when `note` is empty; else `f"{note} {reply.answered_with}"`. Every save path uses `reply.answered_by or run.runner.author` for the revision, the `AiResponse` and any flag, and the model from the `RunnerResult` that carried the reply.

- [ ] **Step 1: Write failing tests**, one per stage, each with the stage runner blocked and the fallback answering (end-to-end through `run_pipeline` with fakes):
  - `test_draft_from_the_fallback`: the line's newest revision has author `api:fb`; its `AiResponse` note is the blocked sentence (draft reply had no note) and model `fb-model`.
  - `test_review_rewrite_from_the_fallback`, `test_fluency_rewrite_from_the_fallback`, `test_autofix_repair_from_the_fallback`: note ends with the blocked sentence; author `api:fb`.
  - `test_fluency_guard_trip_from_the_fallback_keeps_the_sentence`: fallback rewrite drops `-san` → the `fluency` flag note ends with the sentence; History entry author `api:fb`.
  - `test_escalate_noteless_reply_from_the_fallback`: becomes the "gave no reason" flag, note ends with the sentence.
  - `test_summary_counts_fallback_lines`: one blocked chunk of 3 lines and one failed line answered by the fallback → `summary["fallback"] == {"answered": 4, "blocked": 3, "failed": 1}`; a run with no fallback answers has no `fallback` key.
  - `test_failed_sentence`: the failed path's note uses `(Answered by fb: fake failed.)`.
- [ ] **Step 2: Run them, expect FAIL**
- [ ] **Step 3: Implement.** Route every note written from a reply through `with_answered` after the stage's own note-less rules (Escalate already appends `answered_with`; reuse `with_answered` there). In `_save`, after `db.refresh(job)`, add each result with `fallback` set to `job.summary["fallback"]` (`answered` += its reply count, the `blocked`/`failed` key likewise), creating the key on first use.
- [ ] **Step 4: Run the new tests and the full backend suite, expect PASS**
- [ ] **Step 5: Commit** — `feat: save fallback answers with their author, note and count`

### Task 4: Settings row, strip line and log colour

**Files:**
- Modify: `frontend/src/components/settings/PipelineStages.tsx`, `frontend/src/components/run/PipelineStrip.tsx`, `frontend/src/components/run/EventRow.tsx` (`MESSAGE_TEXT`)
- Test: `frontend/src/components/settings/PipelineStages.test.tsx`, `frontend/src/components/run/PipelineStrip.test.tsx`, `frontend/src/components/run/EventRow.test.tsx`

**Interfaces:**
- Consumes: `stage_runners.fallback` via `updateProject`; `job.summary.fallback` as `{answered: number; blocked: number; failed: number}` (Task 3).

- [ ] **Step 1: Write failing tests**
  - PipelineStages: a `Fallback` row after Escalate with select labelled `Fallback runner`, default option `Off (no fallback)`; choosing `deepseek` calls `updateProject` with `stage_runners` containing `fallback: 'deepseek'`; a saved name missing from runners shows `Missing runner`; the row text contains "a prompt filter block goes here at once with the full prompt" and the meta line "Lines it answers say so in their note and History."
  - PipelineStrip: a job with `summary.fallback = {answered: 2, blocked: 1, failed: 1}` renders `2 answered by fallback` and `(1 blocked, 1 failed)`; no `fallback` key renders neither.
  - EventRow: an event of kind `fallback` has message class `text-indigo`.
- [ ] **Step 2: Run them, expect FAIL** — `cd frontend && npx vitest run src/components/settings/PipelineStages.test.tsx src/components/run/PipelineStrip.test.tsx src/components/run/EventRow.test.tsx`
- [ ] **Step 3: Implement** the row with the spec's copy (section 2) through the existing `StageRunnerSelect` and `choose('fallback', name)`; the strip line in `text-indigo` before the accepted/need-you block, in both the stages and the no-stages branch; `fallback: 'text-indigo'` in `MESSAGE_TEXT`. Spec deviation, recorded: the log has no per-kind chips, so "its own chip" becomes the indigo message colour plus the Decisions filter (the backend decision kind).
- [ ] **Step 4: Verify** — `npm test`, `npm run build`, `npm run lint`, `npm run e2e` (the layout sweep covers Settings › Pipeline at 896 to 1440 px) all pass.
- [ ] **Step 5: Commit** — `feat: fallback runner row, strip count and log colour`

### After the tasks

Final whole-branch review (sonnet), then the D.C.5 field check: set Fallback to the OpenRouter `deepseek-4-1-1017` card, force a block (Escalate `escalate_again` on #3366 or a line with "loli" neighbours) and a failure (fallback-less timeout by a 1 s `timeout_s` on a throwaway draft runner), read the log, History, strip and Settings in both themes. Then merge, set P2 in the master plan and update AGENTS.md.
