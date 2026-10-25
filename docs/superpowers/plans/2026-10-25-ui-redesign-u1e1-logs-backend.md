# UI redesign U1e1: Logs backend Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A run keeps what the Logs page needs after its bulky events are pruned (every decision, failure and retry event, a `chunk_index` on every chunk event, and the reply figures in `Job.summary`), and `GET /api/projects/{slug}/jobs` lists the past runs cheaply.

**Architecture:** `events.py` gains the retention rule (`prune_old_runs` deletes only `chunk_sent`, `context` and `reply` of runs older than the 5 newest, after saving their figures), a shared `event_figures` query and a `chunk_index` argument on `record`. The pipeline runs each chunk under a per-chunk copy of its `_Run` that carries the index, so every event written for the chunk gets it and parallel workers cannot mix indexes. `_finish_job` saves the figures to `Job.summary`; `job_out` reads them from there. A new list route reads the job columns it needs in one query and never calls the per-job statistics.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy (SQLite JSON columns), pytest. No new dependency, no frontend file.

**Spec:** `docs/superpowers/specs/2026-10-25-ui-redesign-design.md`, section 2.8 (the Backend and Retention bullets) and the Backend lines of section 6. The approved mock (`2026-10-25-ui-redesign-mock.html`, screen 6) shows the page this feeds. U1e is split in two because it is over 8 tasks: this plan (U1e1, the backend) goes first, then U1e2 (the Logs page, the nav item, the owner's D.C.5 field check and the docs update). Nothing in this plan changes what a run does to lines.

## Global Constraints

- Retention: "Pruning a run older than the 5 newest deletes only its bulky per-chunk events, kinds `chunk_sent`, `context` and `reply`. Every other event of every run is kept for good: decisions, `failed`, `retry`, `info`, `qc`."
- "Every event written for a chunk gets `chunk_index` in its `data` (today only `chunk_sent` has it), so a failure can be tied to its retries and splits."
- "The figures that come from `reply` events (tokens in and out, average reply time) and the retry count are written to `Job.summary` when a run finishes, and `job_out` reads them from there when the events are gone. A run whose events were already pruned before this change shows 'n/a' for them", so it returns null figures and no error.
- One new read-only route, `GET /api/projects/{slug}/jobs`: newest first, `limit` (default 50) and `offset`. The detail keeps using `GET /jobs/{id}` and `GET /jobs/{id}/log`. The route "does not compute the heavy per-job statistics for every row when a cheaper figure exists".
- Non-goal: "Any change to what a run does to lines." The only change to what a run records is the retention rule, `chunk_index` and the saved figures.
- Every subagent runs on sonnet (owner rule, 2026-10-23). Tests first (RED, GREEN, refactor); every new branch has a passing and a failing test. Immutable updates (`job.summary = {**job.summary, ...}`), small files, errors handled explicitly. Commit messages `<type>: <description>`.
- Do not commit the change VNTextPatch makes to `tools/VNTextPatch/names.xml`. Do not push; ask the owner first.
- Command: `cd backend && .venv/bin/python -m pytest`.

## Review Focus

Failure modes the spec implies but its test list does not name, most likely first. Each has its test in the task named.

1. A run that finished before this change has no saved figures; pruning it later must save them first, or its tokens and average reply are lost for good (Task 1).
2. A run pruned the old way has no events at all: reading it through `GET /jobs/{id}` and listing it returns 200 with null figures, not an error (Tasks 3 and 4).
3. Two workers drafting two files at once: each file's retry, failed and reply events carry that file's chunk index, never the other's (Task 2).
4. Pruning runs at every run start: a second call changes nothing, marks only runs it really trimmed, and leaves jobs that are not pipeline runs (extract and direct draft jobs) alone (Task 1).
5. A failed run's saved log can hold run-level entries with empty `line_ids` ("server restarted", "Internal error: ..."): `failed_chunks` counts them, as the spec says (`len(job.log)`), and a huge log never slows the list: it is counted in SQL, not loaded (Task 4). `limit=0` and `offset=-1` are 422, a huge `limit` is capped at `MAX_LIMIT` (500).

## File structure

- Modify `backend/app/translation/events.py`: `BULKY_KINDS`, `record(chunk_index=)`, `event_figures`, the new `prune_old_runs`.
- Modify `backend/app/queries.py`: `PIPELINE_RUN`, the one definition of "is a pipeline run" (events.py and jobs.py use it too).
- Modify `backend/app/translation/pipeline.py`: `_Run.chunk_index`, the per-chunk copy in `_chunk`, the index on every chunk event, the figures in `_finish_job`.
- Modify `backend/app/api/jobs.py`: `_stats` and `job_out`, the list route and `run_item`.
- Create `backend/tests/translation/test_events.py`; modify `backend/tests/translation/test_pipeline.py` and `backend/tests/api/test_jobs_api.py`.
- Docs in Task 5: the master plan and `AGENTS.md`.

---

### Task 1: Retention, `chunk_index` on `record`, the shared figures query

**Files:**
- Modify: `backend/app/translation/events.py`, `backend/app/queries.py`, `backend/app/api/jobs.py` (`_stats`: call `event_figures`, behaviour unchanged)
- Create: `backend/tests/translation/test_events.py`
- Modify: `backend/tests/translation/test_pipeline.py` (delete `test_prune_keeps_last_five_runs` at line 162, its replacement is the first prune test below; drop the imports that become unused)

**Interfaces:**
- Produces in `queries.py`: `PIPELINE_RUN` = `Job.options["pipeline"].as_boolean()`; `latest_pipeline_job` uses it.
- Produces in `events.py`:
  - `BULKY_KINDS: tuple[str, ...] = ("chunk_sent", "context", "reply")`
  - `record(db: Session, job_id: int, stage: str, kind: str, message: str, *, line_ids: Sequence[int] = (), data: dict | None = None, chunk_index: int | None = None) -> JobEvent`: a `chunk_index` that is not None is added to the event's `data` as `"chunk_index"`; None leaves `data` as it was.
  - `event_figures(db: Session, job_id: int) -> dict[str, int | None]`: the keys are exactly `retries`, `tokens_in`, `tokens_out`, `avg_latency_ms`, computed by the aggregate query `_stats` runs today (moved, not rewritten): `retries` counts `retry` events (0 for none), the tokens are sums over `reply` events (None when there is no reply), the latency is the average over `reply` events rounded to whole ms (None when there is no reply).
  - `prune_old_runs(db: Session, keep: int = 5) -> None` (the caller commits): for pipeline runs outside the `keep` newest, each run that still has a bulky event first gets `job.summary = {**job.summary, "figures": <its saved figures, else event_figures(db, job.id)>, "trimmed": True}`, then the `BULKY_KINDS` events of those runs are deleted. No other event is touched, no run inside the `keep` newest is touched, and a job that is not a pipeline run is never touched or counted.

- [ ] **Step 1: Check this plan is committed**

Run: `git log --oneline -1 -- docs/superpowers/plans/2026-10-25-ui-redesign-u1e1-logs-backend.md`
Expected: one commit. If there is none, commit the file with `docs: U1e1 plan`.

- [ ] **Step 2: Write the failing tests** in `test_events.py`. Use the `db` and `make_job` fixtures (`make_job(stage="draft", options={"pipeline": True})` flushes and returns the `Job`) and `record(db, job.id, "draft", kind, "m", data=...)`; a helper `kinds_of(db, job)` returns the set of event kinds of a job. `ALL = ("chunk_sent", "context", "reply", "info", "retry", "failed", "qc")`.
  - `test_record_adds_the_chunk_index_to_data`: `record(db, j.id, "draft", "retry", "m", data={"attempt": 1}, chunk_index=3).data == {"attempt": 1, "chunk_index": 3}`; `record(db, j.id, "draft", "info", "m").data == {}`; `record(..., data={"a": 1}).data == {"a": 1}`.
  - `test_event_figures_sum_the_replies_and_count_the_retries`: two `reply` events with data `{"latency_ms": 4000, "tokens_in": 100, "tokens_out": 20, "lines": 3}` and `{"latency_ms": 6000, "tokens_in": 50, "tokens_out": 10, "lines": 3}`, three `retry` events, one `info`: `event_figures(db, j.id) == {"retries": 3, "tokens_in": 150, "tokens_out": 30, "avg_latency_ms": 5000}`.
  - `test_event_figures_of_a_run_with_no_events`: `== {"retries": 0, "tokens_in": None, "tokens_out": None, "avg_latency_ms": None}`; and another job's reply events are not counted.
  - `test_prune_deletes_only_the_bulky_events_of_older_runs`: 7 pipeline jobs, each with one event of every kind in `ALL`; `prune_old_runs(db, keep=5)`. The two oldest have exactly `{"info", "retry", "failed", "qc"}` left; the five newest still have all 7 kinds and no `trimmed` key in their summary.
  - `test_prune_leaves_jobs_that_are_not_pipeline_runs_alone`: a job with `options={}` created first, then 6 pipeline jobs, all with every kind; after `keep=5` the first pipeline job lost its bulky events and the plain job still has all 7 kinds and no `trimmed`.
  - `test_prune_saves_the_figures_before_it_deletes_the_replies`: the oldest of 6 pipeline jobs has the two replies and three retries of the figures test; after the prune its `summary["figures"] == {"retries": 3, "tokens_in": 150, "tokens_out": 30, "avg_latency_ms": 5000}`, `summary["trimmed"] is True`, and no `reply` event is left.
  - `test_prune_keeps_figures_a_finished_run_already_saved`: the same job with `summary = {"figures": {"retries": 9, "tokens_in": 1, "tokens_out": 2, "avg_latency_ms": 3}}`; after the prune `figures` is still that dict and `trimmed` is True.
  - `test_prune_twice_changes_nothing_and_marks_only_trimmed_runs`: after one prune, a second call leaves every job's `summary` equal to a copy taken between the calls; an old job whose only event is an `info` has neither `trimmed` nor `figures`.

- [ ] **Step 3: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_events.py -v`
Expected: FAIL (`event_figures` and `BULKY_KINDS` cannot be imported; `record` has no `chunk_index`).

- [ ] **Step 4: Implement** as under Interfaces. `prune_old_runs`: build `old` and `recent` as today but with `PIPELINE_RUN`; select the distinct `job_id` of bulky events whose job is in `old`; load those jobs with `.all()` (the figures query runs inside the loop) and update their summaries; then execute the delete with `JobEvent.kind.in_(BULKY_KINDS)` and `JobEvent.job_id.in_(old)`. In `jobs.py`, `_stats` keeps its signature `_stats(db, job_id)` and returns `{"lines_processed": ..., "accepted": ..., **event_figures(db, job_id)}` (`test_the_missing_id_retry_is_logged_as_a_retry_event` calls it).

- [ ] **Step 5: Run to verify they pass, with the suites that touch these files**

Run: `cd backend && .venv/bin/python -m pytest tests/translation tests/api/test_jobs_api.py -q`
Expected: PASS (the old prune test is gone; the `_stats` retries test and the jobs API stats tests guard the refactor).

- [ ] **Step 6: Commit**

```bash
git add backend/app backend/tests
git commit -m "feat: pruning keeps decision and failure events and saves the figures first"
```

---

### Task 2: `chunk_index` on every chunk event

**Files:**
- Modify: `backend/app/translation/pipeline.py`
- Test: `backend/tests/translation/test_pipeline.py`

**Interfaces:**
- Consumes: `record(..., chunk_index=)` (Task 1).
- Produces: `_Run.chunk_index: int | None = None` (the last field of the frozen dataclass); `_chunk` starts with `run = replace(run, chunk_index=index)` (`dataclasses.replace` keeps the shared `crashed`, `streaks` and `pauses` objects, so only the index differs per chunk and a worker's copy is never seen by another worker); `_retry_hook(db, job_id, stage, runner, chunk_index: int | None = None) -> RetryHook`.
- Produces: after this task these events have `data["chunk_index"]`: `chunk_sent` (it already had it), `context`, every `retry` of a chunk (the runner's own retries through `_call` and the ladder's `_note` events), `reply`, the `info` "Translated n lines", the `qc` event, and a chunk's `failed` event (also from the parse-error path of `_chunk`). These do not: "Run started", "Paused" and "Resumed", "Skipped n lines", the naming call's events (including its retries), "Accepted n lines", "Stopped...", and the run-level `failed` events ("Run failed: Internal error..." and "Run stopped: ..." written by `_run`).

- [ ] **Step 1: Write the failing tests** in `test_pipeline.py` (helpers: `ctx_with_lines`, `make_job_ctx`, `FakeRunner`, `FlakyRunner`, `add_second_file`; the sample file's 6 draftable lines are `lines[1:]`, ordinals 1 to 6, so `chunk_size=2` gives the chunks (1,2), (3,4), (5,6)):
  - `test_every_chunk_event_carries_its_chunk_index`: `run_job(ctx, job_id, FakeRunner(retries=1), chunk_size=2)`; `[(e.kind, e.data.get("chunk_index")) for e in events of the job in id order]` equals, for `i` in 1, 2, 3, `("chunk_sent", i), ("context", i), ("retry", i), ("reply", i), ("info", i), ("qc", i)`.
  - `test_ladder_events_carry_the_chunk_index`: `FlakyRunner(fail=lambda req, n: "failed" if len(req.line_ids) > 1 else None)`, `run_job(..., chunk_size=3)`. From the `chunk_sent` events build `{chunk_index: (first_ordinal, last_ordinal)}`, which must be `{1: (1, 3), 2: (4, 6)}`. Every `retry` event has `line_ids` and its `chunk_index` is the one whose range holds the ordinals of all its lines (map line id to ordinal from `lines`); the retry events cover both chunk indexes.
  - `test_a_failed_chunk_and_its_retry_share_an_index`: `FakeRunner(drop={lines[3].id})`, `chunk_size=2`: the `retry` event (reason `missing ids`) and the `failed` event both have `chunk_index == 2`, while the `reply` events' indexes are `[1, 2, 2, 3]` (chunk 2 has two: its call and the retry alone).
  - `test_a_chunk_that_no_longer_parses_fails_with_its_index`: the setup of `test_parser_change_mid_run_fails_the_chunk_instead_of_the_job`; the single `failed` event has `data["chunk_index"] == 1` and `data["note"]` starts with `Re-import needed:`.
  - `test_parallel_workers_never_mix_chunk_indexes`: the setup of `test_files_run_in_parallel_without_losing_progress_or_errors` (second file, barrier runner, `drop={lines[3].id, other.id}`). From the `chunk_sent` events build `{data["file"]: chunk_index}`; for every `retry` and `failed` event, `data["chunk_index"]` equals the index of the file its first line id belongs to (`scenario/first.ks` for `lines[3].id`, `scenario/second.ks` for `other.id`); the four `reply` events (each file has its call and the retry alone) have indexes `[1, 1, 2, 2]`.
  - `test_run_level_events_carry_no_chunk_index`: `run_pipeline(ctx, job_id, FakeRunner())` with `options={"pipeline": True}`: the events whose message is `Run started` or starts with `Accepted ` have no `chunk_index` key. (The existing `test_a_retry_of_the_naming_call_is_logged_while_it_waits` already pins the naming retry's data without it, and `test_unexpected_error_fails_the_job_and_stops_the_run` pins the run-level `failed` event's data; leave them as they are.)

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_pipeline.py -k "chunk_index or chunk_event or ladder_events or share_an_index or no_longer_parses_fails or never_mix or run_level_events" -v`
Expected: FAIL (`KeyError`/`None` for `chunk_index` on every event but `chunk_sent`; the run-level test passes already, keep it as the guard).

- [ ] **Step 3: Implement.** Add the `_Run` field and the `replace` line; add the `chunk_index` argument to `_retry_hook` and pass `run.chunk_index` from `_call`; pass `chunk_index=run.chunk_index` at these `record` calls: the `context` event in `_announce`, `_note`, `_record_reply`, and the `info`, `qc` and `failed` events in `_save`. Leave `_announce`'s `chunk_sent` data and every other `record` call (`_PauseLog.mark`, `_start`, `_fails_job_on_error`, `_run`, the naming code, `run_pipeline`) as they are.

- [ ] **Step 4: Run to verify they pass, with the whole pipeline file**

Run: `cd backend && .venv/bin/python -m pytest tests/translation -q`
Expected: PASS (the crash, stop and pause tests guard that the per-chunk copy still shares the run's events).

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/pipeline.py backend/tests/translation/test_pipeline.py
git commit -m "feat: every chunk event carries its chunk_index"
```

---

### Task 3: Save the figures at the end of a run, read them back in `job_out`

**Files:**
- Modify: `backend/app/translation/pipeline.py` (`_finish_job`), `backend/app/api/jobs.py` (`_stats`, `job_out`)
- Test: `backend/tests/translation/test_pipeline.py`, `backend/tests/api/test_jobs_api.py`

**Interfaces:**
- Consumes: `event_figures` (Task 1).
- Produces: `_finish_job(db, job, status)` first sets `job.summary = {**job.summary, "figures": event_figures(db, job.id)}`. Every way a run ends goes through it (`run_job`, `run_pipeline`, `_fails_job_on_error`, and the agent extract in `extracting.py`, whose job gets the key too, harmlessly), so a finished, stopped or failed run all have `summary["figures"]` with the four keys of Task 1.
- Produces: `_stats(db, job_id)` returns `summary["figures"]` (when the job has it) for `retries`, `tokens_in`, `tokens_out`, `avg_latency_ms`, else `event_figures(db, job_id)` as before (a running job, a run finished before this change). `job_out` gains `"runner": job.runner` (a dict, `{"name": ..., "model": ...}`, or `{}`); its `summary` now carries `figures` and, after a prune, `trimmed`.
- A run whose events were pruned before this change has no `figures` and no events: `_stats` gives `retries` 0 and the other three figures None; no error. (`retries` stays a number, so the Run page's type does not change.)

- [ ] **Step 1: Write the failing tests.**
  - `test_pipeline.py`:
    - `test_a_finished_run_saves_its_figures_in_the_summary`: `run_job(ctx, job_id, FakeRunner(retries=1))`; `job.summary["figures"] == {"retries": 1, "tokens_in": 100, "tokens_out": 20, "avg_latency_ms": 5}`.
    - `test_a_run_that_stops_early_saves_its_figures_too`: the setup of `test_a_run_that_keeps_failing_stops_as_failed`; the job is `failed`, `set(job.summary["figures"]) == {"retries", "tokens_in", "tokens_out", "avg_latency_ms"}` and its `tokens_in` is None (no reply).
    - In `test_unexpected_error_fails_the_job_and_stops_the_run`, add `assert "figures" in job.summary` for the failed job (both entries).
  - `test_jobs_api.py`:
    - `test_stats_come_from_the_saved_figures_once_the_events_are_gone`: run a pipeline with `FakeRunner(retries=2)` through the API as `test_pipeline_stream_and_stats` does; read `stats` from `GET /jobs/{jid}`; delete the job's `reply` and `retry` events through `db_for`; `GET /jobs/{jid}` again has the same `stats` (`retries` 2, `tokens_in` 100, `tokens_out` 20, `avg_latency_ms` 5) and `summary["figures"]` holds those four.
    - `test_a_run_pruned_before_this_change_returns_null_figures`: `make_job_ctx(ctx_for(slug), stage="draft", options={"pipeline": True}, status="done")` (no events, no figures): `GET /jobs/{jid}` is 200 and `stats == {"lines_processed": 0, "accepted": 0, "retries": 0, "tokens_in": None, "tokens_out": None, "avg_latency_ms": None}`.
    - `test_a_running_run_still_reads_its_figures_from_the_events`: a job with a `reply` event (data `latency_ms` 4000, `tokens_in` 7, `tokens_out` 3) and no `figures`: `stats["tokens_in"] == 7` and `avg_latency_ms == 4000`.
    - `test_job_out_carries_the_runner`: a run through the API with the fake runner has `job["runner"] == {"name": "fake", "model": "fake-model"}`; a `make_job_ctx` job has `{}`.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_pipeline.py tests/api/test_jobs_api.py -k "figures or runner or pruned_before or still_reads" -v`
Expected: FAIL (`KeyError: 'figures'`, `KeyError: 'runner'`; the events-gone test returns `tokens_in` None).

- [ ] **Step 3: Implement** as under Interfaces. In `_stats`, read the saved figures from `db.get(Job, job_id).summary` (the job is already in the session).

- [ ] **Step 4: Run to verify they pass, with both suites**

Run: `cd backend && .venv/bin/python -m pytest tests/translation tests/api tests/test_extracting.py -q`
Expected: PASS (`test_single_stage_job_runs_without_acceptance` still sees `retries` 2 and the 100, 20, 5 figures, now from the summary).

- [ ] **Step 5: Commit**

```bash
git add backend/app backend/tests
git commit -m "feat: a run saves its reply figures in the job summary; job_out reads them and the runner"
```

---

### Task 4: `GET /jobs`, the run list

**Files:**
- Modify: `backend/app/api/jobs.py` (the route goes above `/jobs/latest`; `run_item` beside `job_out`)
- Test: `backend/tests/api/test_jobs_api.py`

**Interfaces:**
- Consumes: `PIPELINE_RUN` (Task 1), `MAX_LIMIT` from `app.api.lines` (already imported in `jobs.py`).
- Produces: `GET /api/projects/{slug}/jobs?limit=50&offset=0` returning `{"items": [RunItem, ...], "total": int}`; `total` counts every pipeline run, not the page. Only pipeline runs are listed (`PIPELINE_RUN`: the same set the Run page's `/jobs/latest` and the pruning use; agent-extract jobs and direct `POST /jobs` draft jobs are not runs of the pipeline). Newest first by `Job.id` descending. `limit` is `Query(50, ge=1)` and is capped at `MAX_LIMIT`; `offset` is `Query(0, ge=0)`; both out of range are 422.
- Produces: `run_item(row) -> dict`, one `RunItem` per job, exactly:
  `{"id": int, "stage": str, "status": str, "created_at": datetime, "started_at": datetime | None, "finished_at": datetime | None, "runner": str | None, "files": int, "lines": int, "failed_chunks": int, "accepted": int | None}` where `runner` is `job.runner.get("name")`, `files` and `lines` are the number of entries and the sum of `job.summary["files"]` (both 0 before the run has started), `failed_chunks` is `len(job.log)`, and `accepted` is `job.summary.get("accepted")` (set only when a run ends clean; None otherwise).
- How the list stays cheap: one `select` of the job columns (`id`, `stage`, `status`, the three times, `runner`, `summary`) plus `func.coalesce(func.json_array_length(Job.log), 0)` for `failed_chunks` (the log itself is never loaded), ordered, limited and offset in SQL, and one `count` for `total`. It never calls `_stats` or `_files`, which run a query per job. The tokens, average reply and retry figures are not in a row (the list does not show them, and a run finished before Task 3 would have none); the detail has them.

- [ ] **Step 1: Write the failing tests** in `test_jobs_api.py`. A local helper `add_job(ctx, **fields) -> int` creates a `Job` with `{"stage": "draft", "runner": {}, "scope": {}, "options": {"pipeline": True}, "log": []}` updated by `fields`, commits and returns the id (`ctx = ctx_for(project_slug)`). The route is `f"/api/projects/{project_slug}/jobs"`.
  - `test_jobs_list_is_newest_first_and_only_pipeline_runs`: three pipeline jobs, one with `options={"extract": True}`, one with `options={}`: `[i["id"] for i in items]` is the pipeline ids reversed and `total == 3`.
  - `test_jobs_list_pages`: five jobs: `limit=2` gives ids `[5, 4]` with `total == 5`; `limit=2&offset=2` gives `[3, 2]`; `offset=4` gives `[1]`; `offset=10` gives `[]` with `total == 5`. `limit=0`, `limit=-1` and `offset=-1` are 422; `limit=100000` is 200 and returns every job (capped, not refused).
  - `test_jobs_list_item_fields`: a job with `runner={"name": "agy-gemini", "model": "m"}`, `status="done_with_errors"`, `summary={"files": {"a.ks": 10, "b.ks": 5}, "accepted": 12}`, a log of two entries, `created_at`, `started_at` and `finished_at` set (`datetime(2026, 10, 24, 12, 38, tzinfo=UTC)` and later): the item has `runner == "agy-gemini"`, `files == 2`, `lines == 15`, `failed_chunks == 2`, `accepted == 12`, `status == "done_with_errors"`, `stage == "draft"`, and `datetime.fromisoformat(item["created_at"])` equals the value set; exactly these eleven keys and no `log`, `summary` or `stats`.
  - `test_a_job_that_never_started_lists_with_zeros_and_nulls`: `add_job` with the defaults (queued, `summary` empty, `runner` `{}`): `runner is None`, `files == 0`, `lines == 0`, `failed_chunks == 0`, `accepted is None`, `started_at is None`, `finished_at is None`.
  - `test_jobs_list_passes_every_status_through` (parametrized over `queued`, `running`, `paused`, `done`, `done_with_errors`, `failed`, `cancelled`): the item's `status` is the stored one.
  - `test_failed_chunks_counts_run_level_log_entries_too`: a job with a log of `[{"line_ids": [1, 2], "error": "x"}, {"line_ids": [], "error": "server restarted"}]` has `failed_chunks == 2`.
  - `test_the_list_does_not_run_the_per_job_statistics`: `monkeypatch.setattr("app.api.jobs._stats", boom)` and `monkeypatch.setattr("app.api.jobs._files", boom)` (each raises `AssertionError`); a request with three jobs, one with a log of 500 entries, is 200.
  - `test_jobs_list_of_an_empty_project`: `{"items": [], "total": 0}`.
  - `test_a_run_pruned_before_this_change_lists_without_error`: a finished `done` job with no events: 200, its item has `failed_chunks == 0`.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_jobs_api.py -k jobs_list -v`
Expected: FAIL (the route answers 405, `GET /jobs` has no handler).

- [ ] **Step 3: Implement** the route and `run_item` as under Interfaces. Name the handler `list_jobs`; read the session as the other routes do (`with ctx.Session() as db:`); keep it above `latest` so the order of the file reads list, latest, one.

- [ ] **Step 4: Run to verify they pass, then the whole backend**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: PASS. Note the backend test count for Task 5.

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/jobs.py backend/tests/api/test_jobs_api.py
git commit -m "feat: GET /jobs lists the past runs without the per-job statistics"
```

---

### Task 5: Docs

**Files:**
- Modify: `docs/superpowers/plans/2026-10-23-master-plan.md`, `AGENTS.md`

**Interfaces:** none (docs only).

- [ ] **Step 1: Run the whole backend suite and note the count.** Run: `cd backend && .venv/bin/python -m pytest -q` Expected: PASS. The frontend is untouched, so its test count stays as AGENTS.md has it.
- [ ] **Step 2: Update the docs.** No owner field check in this part (the owner checks on D.C.5 after U1e2). Do not touch the spec: its Status line is changed only by U1e2.
  - Master plan: in the U1 section mark the **U1e1 Logs backend** bullet done with today's date and add a one-line Built (the retention rule, `chunk_index` on every chunk event, `figures` and `trimmed` in `Job.summary`, `runner` on `job_out`, `GET /jobs`), linking this plan.
  - `AGENTS.md`: add U1e1 to the Done line; set Next to **U1e2** (the Logs page, plan `docs/superpowers/plans/2026-10-25-ui-redesign-u1e2-logs-page.md`), then M2c (replace the line a previous part left); refresh the backend test count with the number measured in Step 1 (do not invent numbers). Under "Data model and behaviour worth knowing" add: pruning (at the start of a pipeline run) deletes only the `chunk_sent`, `context` and `reply` events of runs older than the 5 newest, after saving their figures to `Job.summary["figures"]` and marking `trimmed`; every other event is kept; chunk events carry a 1-based `chunk_index`. Under "Known limits" add: a run pruned before this part has no saved figures (retries 0, tokens and average reply null) and keeps only its saved-log failures; `GET /jobs` lists only pipeline runs (agent-extract and direct draft jobs are not listed).
- [ ] **Step 3: Commit.**

```bash
git add docs AGENTS.md
git commit -m "docs: U1e1 done (Logs backend)"
```

---

## Hand-off to U1e2 (the contract it builds on)

- `GET /api/projects/{slug}/jobs` returns `{ items: RunListItem[]; total: number }`; `RunListItem` is `{ id: number; stage: string; status: JobStatus; created_at: string; started_at: string | null; finished_at: string | null; runner: string | null; files: number; lines: number; failed_chunks: number; accepted: number | null }`. Only pipeline runs, newest first.
- `GET /jobs/{id}` (the existing `JobOut`) gains `runner: { name?: string; model?: string }`; `summary` may hold `files` (path to line count), `accepted`, `skipped`, `figures` (`{ retries: number; tokens_in: number | null; tokens_out: number | null; avg_latency_ms: number | null }`) and `trimmed: true` (the run's `chunk_sent`, `context` and `reply` events were pruned). `stats` keeps its keys and types; for a run with no events and no saved figures the three event figures are null and `retries` is 0.
- `GET /jobs/{id}/log` is unchanged (pages with `after` and `limit`, default 200, maximum 500). Events written for a chunk have `data.chunk_index` (a 1-based number, unique in the run; the parts of a split chunk share it). Failed chunks are the entries of `job.log`; a log entry and the `failed` event written for it have the same `line_ids` and the entry's `error` equals the event's `data.note`. A run-level failure has a log entry with `line_ids: []` and a `failed` event with no `chunk_index`. A recovered chunk has `retry` events with non-empty `line_ids` (ladder steps) and no log entry. A run pruned before this change has no events at all.
