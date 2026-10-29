# B1a: Draft by OpenRouter batch and run cost, backend — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Draft stage of a run whose Draft runner has `batch` on sends all its chunks as OpenRouter batches and saves the answers through the normal save path; every OpenRouter reply's `usage.cost` is recorded and summed per run.

**Architecture:** A small HTTP client (`translation/openrouter_batch.py`) for `/batches` shares headers, retry rules and redaction with `ApiRunner`. A stage module (`translation/batch_draft.py`) builds every request up front, submits, polls through `_proceed`, then hands each answer to the existing `_finish`/`_save`, falling back to `_solve` for a few failed chunks. `pipeline._run` branches to it only for `stage == "draft"` with a batch runner. Cost rides on `RunnerResult.cost`, the `reply` event's data and `event_figures`.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, httpx (`MockTransport` in tests), pytest.

**Spec:** `docs/superpowers/specs/2026-10-29-openrouter-batch-draft-design.md` (B1). The frontend is plan B1b (`2026-10-29-b1b-batch-draft-frontend.md`), built after this one.

## Global Constraints

- Every subagent runs on sonnet (owner rule, AGENTS.md).
- The API key never appears in an event, log line, summary, fixture, commit or error text; batch errors go through the same redaction as `ApiRunner._error_text`.
- A batch answer never overwrites a line a person edited or approved during the wait (`_writable` at save time).
- `summary["stage"]` stays `"draft"` during a batch draft; the waiting state lives in `job.summary["batch"]`.
- Poll interval 30 s; ten transient poll errors in a row fail the stage; no other wait cap.
- Cost is only what OpenRouter reports (`usage.cost`, USD, finite, ≥ 0); never tokens × price.
- Commit messages `<type>: <description>`; tests first.

## Review Focus

1. A person edits or approves a selected line while the batch is out: the batch answer must not replace it (Task 5 test `test_batch_answer_keeps_a_person_edit`).
2. Results arrive out of order and with `custom_id` as a string: matched by id, never by position (Task 5 test `test_results_out_of_order_save_to_their_chunks`).
3. Every result is an error (model refuses batch use): the run fails loudly and makes zero normal calls (Task 5 test `test_mostly_failed_batch_does_not_fall_back`).
4. Stop during the wait: run `cancelled`, nothing saved, the billed note in the log, polling ends within one interval (Task 4 test `test_stop_while_waiting_saves_nothing`).
5. `usage.cost` is a string, negative, `NaN` or missing: treated as no cost, never a crash or a negative total (Task 2 test `test_cost_ignores_bad_values`).

---

### Task 0: Probe OpenRouter's batch API with the owner's key

Not code for the app: records the real reply shapes the later tasks parse. Needs the owner (their OpenRouter runner and key live in the keyring on the Windows box, `ssh realpha39@rec39`, repo `D:\Code\oss\game-translator`). Ask the owner before running; never print, store or commit the key.

**Files:**
- Create: `backend/tests/data/openrouter_batch/` with `chat_reply.json`, `create.json`, `in_progress.json`, `completed.json`, `delete.json` (key-free)

- [ ] **Step 1:** Write a throwaway script in the session scratchpad (not the repo) that loads the owner's runner with `app.translation.pipeline.runner_named`'s key lookup (`get_key(name, base_url)`), and with httpx against `https://openrouter.ai/api/v1`: (a) one `POST /chat/completions` (tiny prompt, the runner's model) — save the body; (b) `POST /batches` with `endpoint: "/v1/chat/completions"`, `model`, `requests` of 3 entries, the third deliberately invalid (`max_tokens: 10000000`), `custom_id` `"1"`, `"2"`, `"3"`; (c) `GET /batches/{id}` while not finished and again once `completed`; (d) `DELETE /batches/{id}`. Run it on the Windows box over SSH.
- [ ] **Step 2:** Strip anything key-like or account-identifying (`Authorization`, any `sk-or-` string, user ids) and save the five bodies as fixtures.
- [ ] **Step 3:** Write down in `backend/tests/data/openrouter_batch/README.md` the answers the plan depends on: whether `usage.cost` is in the plain chat reply without `"usage": {"include": true}`; the result entry shape (is `response` the chat-completion object or `{status_code, body}`); the error entry shape; the progress field (`request_counts.*`); whether each result carries its own `usage.cost`; the batch-level `usage.cost` key; the status strings seen.
- [ ] **Step 4:** Commit `test: record OpenRouter batch fixtures (B1 probe)`.

If a later task's assumption below differs from the README, the README wins; note the difference in that task's commit.

### Task 1: `batch` on the runner config

**Files:**
- Modify: `backend/app/core/config.py` (`RunnerConfig`), `backend/app/api/settings.py` (`put_runners`)
- Test: `backend/tests/api/test_settings_runners.py` (or the existing runners API test file)

**Interfaces:**
- Produces: `RunnerConfig.batch: bool = False`; `runners.is_openrouter(base_url: str | None) -> bool` (rename `_is_openrouter`, keep callers working).

- [ ] **Step 1: Failing tests:** `test_batch_saves_on_an_openrouter_runner` (PUT with `batch: true`, base_url `https://openrouter.ai/api/v1` → 200, GET returns `batch: true`); `test_batch_refused_on_agy` (422, detail `"batch needs an OpenRouter API runner"`); `test_batch_refused_on_other_host` (base_url `http://localhost:8080/v1` → same 422); `test_batch_defaults_off` (an existing settings.json without the field loads with `batch == False`).
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/api -k batch -v` → FAIL.
- [ ] **Step 3:** Add the field; refuse in `put_runners` (not a model validator, so a hand-edited settings.json still loads).
- [ ] **Step 4:** Run again → PASS. Run the whole `tests/api` → PASS.
- [ ] **Step 5:** Commit `feat: batch switch on OpenRouter runners`.

### Task 2: Cost on every OpenRouter reply and in the run figures

**Files:**
- Modify: `backend/app/translation/runners.py` (`RunnerResult`, `ApiRunner.translate`), `backend/app/translation/pipeline.py` (`_record_reply`), `backend/app/translation/events.py` (`event_figures`)
- Test: `backend/tests/translation/test_runners.py`, `backend/tests/translation/test_events.py`

**Interfaces:**
- Produces: `RunnerResult.cost: float | None = None`; `runners.result_from_completion(data: dict, req: ChunkRequest, *, model: str, latency_ms: int | None, openrouter: bool) -> RunnerResult` (the parse half of `translate`, used by Task 5); `reply` event data key `cost` (omitted when None) and `batch: True` for batch replies; `event_figures` keys `cost: float | None`, `batch_cost: float | None`, `cost_partial: bool`.

- [ ] **Step 1: Failing tests (runners):** `test_cost_read_from_openrouter_usage` (usage `{"prompt_tokens":10,"completion_tokens":5,"cost":0.0042}` on an openrouter base_url → `result.cost == 0.0042`); `test_cost_none_for_other_hosts` (same body, localhost → None); `test_cost_ignores_bad_values` (parametrize `"0.1"`, `-1`, `float("nan")` as JSON `NaN`, missing → None). If Task 0's README says cost needs `"usage": {"include": true}`, add `test_openrouter_payload_asks_for_usage` on `_payload`.
- [ ] **Step 2: Failing tests (events):** `test_figures_sum_cost` (two reply events 0.01 and 0.02 → `cost == 0.03`, `batch_cost is None`, `cost_partial is False`); `test_figures_batch_cost_counted_once` (batch reply events with `batch: True, cost` plus a `batch_done` event with `cost` and `counted: False` → total counts the replies only; and the variant where replies have no cost and the `batch_done` event has `counted: True` → total is that event's cost; `batch_cost` equals the batch part in both); `test_figures_partial_with_agy` (one reply with tokens and no cost, one with cost → `cost_partial is True`); `test_figures_no_cost_is_none` (only agy replies → `cost is None`, `cost_partial is True`); `test_prune_keeps_cost` (`prune_old_runs` saves `cost`, `batch_cost`, `cost_partial` into `summary["figures"]`).
- [ ] **Step 3:** Run `pytest tests/translation/test_runners.py tests/translation/test_events.py -v` → FAIL.
- [ ] **Step 4:** Implement. `cost` valid only when `isinstance(v, (int, float)) and not bool and math.isfinite(v) and v >= 0`. `event_figures` sums `data.cost` over `reply` events plus `data.cost` over `batch_done` events whose `data.counted` is true; `batch_cost` over replies with `batch` true plus counted `batch_done` events (None when no batch event exists); `cost_partial` = any `reply` without `batch` that has `tokens_in` and no `cost`. `_record_reply` adds `cost` to data when not None. Average reply already skips events without `latency_ms` (SQL AVG ignores NULL): keep it so.
- [ ] **Step 5:** Run the two files, then the whole backend suite → PASS.
- [ ] **Step 6:** Commit `feat: record OpenRouter cost per reply and per run`.

### Task 3: The batch HTTP client

**Files:**
- Create: `backend/app/translation/openrouter_batch.py`
- Modify: `backend/app/translation/runners.py` (expose the retrying POST/GET helper and redaction for reuse; no behaviour change)
- Test: `backend/tests/translation/test_openrouter_batch.py`

**Interfaces:**
- Consumes: `ApiRunner._payload(req)`, its headers, `_retry_after`, `MAX_ATTEMPTS`, redaction.
- Produces:
  - `class BatchClient(config: RunnerConfig, api_key: str | None, transport=None, sleep=time.sleep)`
  - `BatchClient.submit(bodies: list[tuple[str, dict]]) -> list[Submitted]` — `Submitted(id: str, custom_ids: tuple[str, ...])`; one POST, or several after `413` halving.
  - `BatchClient.get(batch_id: str) -> BatchState` — `BatchState(status: str, done: int | None, total: int | None, results: list[dict] | None, cost: float | None, error: str | None)`.
  - `BatchClient.delete(batch_id: str) -> None`
  - `class BatchError(RunnerError)` with `fatal: bool` (402 and other 4xx → fatal; network, 429, 5xx after retries → not fatal).

- [ ] **Step 1: Failing tests** with `httpx.MockTransport` and the Task 0 fixtures: `test_submit_body_shape` (keys in order `endpoint`, `model`, `requests`; `endpoint == "/v1/chat/completions"`; each request `{custom_id, body}` with `body == ApiRunner._payload(...)`, so JSON mode and reasoning carry over); `test_submit_splits_on_413` (first POST 413, the two halves 202 → two `Submitted` with the ids split in order); `test_submit_402_is_fatal_with_message` (message holds the response text, key redacted); `test_submit_retries_429_then_succeeds`; `test_get_parses_progress_and_results` (from `in_progress.json` and `completed.json`); `test_get_terminal_statuses` (`failed`, `expired`, `cancelled` keep `error`); `test_delete_409_raises_not_fatal`; `test_key_never_in_errors` (a 400 body echoing the key → `***`).
- [ ] **Step 2:** Run `pytest tests/translation/test_openrouter_batch.py -v` → FAIL.
- [ ] **Step 3:** Implement; base URL is the runner's `base_url` (`…/api/v1`) + `/batches`. Field order kept by building the dict in that order (httpx keeps insertion order).
- [ ] **Step 4:** Run → PASS; `tests/translation/test_runners.py` still PASS.
- [ ] **Step 5:** Commit `feat: OpenRouter batch client`.

### Task 4: The batch Draft stage: submit, wait, Pause, Stop

**Files:**
- Create: `backend/app/translation/batch_draft.py`
- Modify: `backend/app/translation/pipeline.py` (`_run`: branch for `stage == "draft"` and a batch runner)
- Test: `backend/tests/translation/test_batch_draft.py`

**Interfaces:**
- Consumes: `_start`, `_proceed`, `_announce`, `build_context`, `_request`, `record`, `BatchClient`.
- Produces: `run_batch_draft(ctx: ProjectContext, run: _Run, by_file: list[FileChunks], client: BatchClient, *, poll_s: float = 30, sleep=time.sleep) -> None`; `is_batch_runner(runner: Runner) -> bool` (an `ApiRunner` whose config has `batch` true; `ApiRunner` gains a read-only `config` property). Events: `batch_sent` (decision), `batch_status`, `batch_done` (decision), `batch_stopped`. `job.summary["batch"]`: list of `{"id", "chunks": [first, last], "status", "done", "total"}`.

- [ ] **Step 1: Failing tests** (fake `BatchClient` with scripted states, fake sleep, in-memory project with two files of 3 chunks each): `test_batch_draft_submits_every_chunk_once` (one submit with 6 bodies, `custom_id` = 1-based chunk index as string; one `chunk_sent` and one `context` event per chunk; one `batch_sent` event "Batch sent: 6 chunks, N lines, <runner> (<model>), batch <id>"); `test_status_event_only_on_change` (states in_progress 0, 0, 3, completed → two `batch_status` events); `test_pause_holds_polling` (job paused for two polls → no `get` calls during the pause); `test_stop_while_waiting_saves_nothing` (status set `cancelled` mid-wait → no line translated, one `batch_stopped` event "Stopped. Batch <id> keeps running at OpenRouter and is billed; its answers are not saved.", returns without saving); `test_ten_poll_errors_fail_the_stage` (10 non-fatal errors in a row → streak halt message "Batch <id>: OpenRouter could not be reached 10 times in a row"; 9 then success → continues); `test_summary_holds_batch_ids`; `test_review_slot_batch_runner_makes_normal_calls` (batch runner as the Review runner → `translate` called, no submit) and `test_autofix_fallback_to_batch_draft_runner_makes_normal_calls`.
- [ ] **Step 2:** Run `pytest tests/translation/test_batch_draft.py -v` → FAIL.
- [ ] **Step 3:** Implement up to the completed state (saving is Task 5; leave a call to `save_batch(...)` stubbed to raise `NotImplementedError` behind the test's fake). Halts reuse `run.streaks.halted` / `streaks.message` so `_run`'s existing halt path writes the `failed` event.
- [ ] **Step 4:** Run → PASS (the save-path tests come in Task 5).
- [ ] **Step 5:** Commit `feat: batch Draft stage submits and waits`.

### Task 5: Saving a completed batch, the fallback and its guard, delete

**Files:**
- Modify: `backend/app/translation/batch_draft.py`
- Test: `backend/tests/translation/test_batch_draft.py`

**Interfaces:**
- Consumes: `result_from_completion` (Task 2), `_finish`, `_save`, `_solve`, `_record_reply`, `BatchClient.delete`.
- Produces: `save_batch(ctx, run, chunks_by_id: dict[str, tuple[FileChunk...]], state: BatchState, client) -> None`.

- [ ] **Step 1: Failing tests:** `test_completed_batch_saves_like_a_normal_draft` (History stage `draft`, author `api:<model>`, AiResponse, QC run, `reply` events with `batch: True`, no `latency_ms`); `test_results_out_of_order_save_to_their_chunks`; `test_missing_ids_retried_as_a_normal_call` (a result answering 29 of 30 lines → `_finish` retries the one alone through `translate`); `test_error_entry_falls_back` (1 of 6 errored → that chunk through `_solve` after all batch answers are saved, event "Batch failed chunk 4 (<code>: <message>). Sending it as a normal call"); `test_missing_entry_falls_back`; `test_mostly_failed_batch_does_not_fall_back` (4 of 6 errored → 2 saved, 0 `translate` calls, run ends `failed` with "Batch <id>: 4 of 6 chunks failed; they were not sent as normal calls"); `test_expired_batch_does_not_fall_back` ("Batch <id> expired; 6 chunks were not sent as normal calls"); `test_batch_answer_keeps_a_person_edit`; `test_batch_errors_do_not_feed_streaks`; `test_batch_done_event` ("Batch <id> completed in 9 min 12 s: 5 answered, 1 failed, cost $1.84" with `data.cost`, `data.counted` per Task 2's rule from the README); `test_delete_after_save` and `test_delete_failure_is_info`; `test_file_chunks_saved_in_order`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement. Guard: `failed`/`expired`/`cancelled`, or errored + missing > half of the batch's chunks → save the answers that exist, then halt with the message. Fallback chunks rebuild their request (fresh history) and go through `_solve` in file order. Saving may run in one thread; each file's chunks in order.
- [ ] **Step 4:** Run the file → PASS; the whole backend suite → PASS (rerun once if `NeedsYou`-style known flakes appear; see AGENTS.md).
- [ ] **Step 5:** Commit `feat: save a completed batch, fall back for a few failed chunks`.

### Task 6: API surface and a manual run on the dev server

**Files:**
- Modify: `backend/app/api/jobs.py` only if `job_out`/`run_item` drop the new keys (they pass `summary` and `stats` through; add `cost`, `batch_cost`, `cost_partial` to `_stats` and to `run_item` if it builds stats itself)
- Test: `backend/tests/api/test_jobs.py`

- [ ] **Step 1: Failing tests:** `test_job_out_has_cost_figures`; `test_run_list_item_has_cost`; `test_job_out_summary_batch_passes_through`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS, whole backend suite → PASS.
- [ ] **Step 5:** Commit `feat: cost and batch state in the job API`.

## Self-review notes

Spec §3 steps 1–7 → Tasks 4–5; §2 Stop/Pause wording → Task 4; §7 cost → Task 2 and 6; §5 probe → Task 0; §1.3 anti-goals → Global Constraints and Review Focus 1; frontend (§2 UI, §7 UI) → plan B1b.
