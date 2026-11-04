# Reference Fallback Runner Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Reference (prepare) run sends a request that still fails after its own retry once to the project's Fallback runner, and a reply in which no candidate parses counts as failed.

**Architecture:** All run logic stays in `app/translation/prepare.py`: `_Env` carries the fallback runner and a semaphore, `_retry` calls the fallback once per part that still yields nothing, and the record helpers name the fallback. `app/api/setup.py` `start_prepare` builds the fallback from `stage_runners.fallback` and passes it to `run_prepare`. `_fallback_for` is imported from `pipeline.py` (prepare already imports from it, so there is no cycle).

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; React + vitest for one copy change.

**Spec:** `docs/superpowers/specs/2026-11-04-reference-fallback-design.md`

## Global Constraints

- Every subagent runs on sonnet (owner rule, `AGENTS.md`).
- Tests first: each task writes its failing tests, sees them fail, then implements.
- Work on a branch in a worktree (`feat/reference-fallback`); other sessions commit to this checkout. Do not push.
- Commit messages `<type>: <description>`.
- No new DB column. The fallback reuses `stage_runners.fallback`.
- Log wording copies the pipeline's shapes: `<runner> blocked the prompt for <what>. Sending it to <fallback>`, `<runner> still failed on <what> (<error[:120]>). Sending it to <fallback>`, note sentences `(Answered by <fallback>: <runner> blocked the prompt.)` / `(Answered by <fallback>: <runner> failed.)`, failure `<error> (fallback <name> also failed: <fallback error>)`.
- An empty or unusable reply's error text is `empty reply` (as `_log_failed_request` writes it today); its kind is `failed`.
- Backend tests run from `backend/` with `.venv/bin/python -m pytest`; frontend from `frontend/` with `npx vitest run`.

## Review Focus

1. The fallback itself answers with nothing parseable: it is a failure, logged with both errors, and counts toward `FAILED_LIMIT` (test in Task 2).
2. Stop pressed while an agy fallback runs: its process is owned by the job so Stop kills it, and nothing of that batch is written (tests in Task 2).
3. The style guide batch fails twice: it goes to the fallback and the log names `the style guide` (test in Task 3).
4. Several Reference workers fail at once against a fallback with `max_concurrency` 1: fallback calls never overlap (test in Task 2).
5. Every batch fails on both runners: the run still halts after three batches and starts no fallback call after the halt (test in Task 2).

---

### Task 1: A reply in which no candidate parses counts as failed

**Files:**
- Modify: `backend/app/translation/prepare.py` (`_harvest_of`, about line 364)
- Test: `backend/tests/translation/test_prepare_job.py`

**Interfaces:**
- Produces: `_harvest_of(proposals) -> _Harvest` with `usable=bool(proposals)`. Task 2 relies on `_ask` returning `(None, Exception("unusable reply"))` for such a reply, which it already does once `usable` is False.

- [ ] **Step 1: Write the failing tests** in `test_prepare_job.py`

```python
def test_a_reply_where_no_candidate_parses_is_retried_as_halves(project_ctx):
    calls = []

    def answer(req):
        calls.append(len(req.line_ids))
        return {1: Reply("[]", "x")} if len(calls) == 1 else propose_all(req)  # cleans to nothing

    job = run(rows_for(10), PrepareRunner(answer))
    assert calls == [10, 5, 5] and job.status == "done" and len(proposals(project_ctx)) == 10


def test_replies_where_nothing_parses_count_toward_the_failed_limit(project_ctx):
    runner = PrepareRunner(lambda req: {1: Reply("[]", "x")})
    job = run(rows_for(40), runner)
    assert job.status == "failed" and len(runner.requests) == 9


def test_a_reply_with_one_declined_candidate_is_not_retried(project_ctx):
    runner = PrepareRunner(lambda req: {1: Reply("-", "ordinary")})
    job = run(rows_for(10), runner)
    assert len(runner.requests) == 1 and job.status == "done"
```

- [ ] **Step 2: Run them, expect FAIL** (the first two; the third already passes)

Run: `.venv/bin/python -m pytest tests/translation/test_prepare_job.py -k "no_candidate_parses or nothing_parses or one_declined" -v`

- [ ] **Step 3: Change `_harvest_of`** so `usable` is `bool(proposals)` (a declined proposal counts). Update its docstring. Leave `_collect_style_guide` as it is.

- [ ] **Step 4: Run all prepare and setup tests, expect PASS**

Run: `.venv/bin/python -m pytest tests/translation/test_prepare_job.py tests/translation/test_prepare_characters.py tests/translation/test_prepare_kinds.py tests/translation/test_prepare_requests.py tests/translation/test_prepare_style.py tests/api/test_setup_api.py tests/test_proposals_setup.py -q`

An existing test that relied on a zero-parse reply being usable is a test of the old rule: change its expectation to the new rule and say so in the commit body.

- [ ] **Step 5: Commit** `fix: count a Reference reply with no parsed candidate as failed`

---

### Task 2: Send a still-failing part to the fallback runner

**Files:**
- Modify: `backend/app/translation/prepare.py` (`_Env`, `_execute_subbatch`, `_ask`, `_retry`, `_run_batch`, `run_prepare`, `_plan` as needed)
- Modify: `backend/tests/prepare_helpers.py` (`run_prepare_job` gets `fallback: Any = None`, passed as `run_prepare(ctx, job_id, runner, fallback)`)
- Create: `backend/tests/translation/test_prepare_fallback.py`

**Interfaces:**
- Consumes: `_fallback_for(runner, fallback) -> Runner | None` from `app.translation.pipeline`.
- Produces:
  - `run_prepare(ctx: ProjectContext, job_id: int, runner: Runner, fallback: Runner | None = None) -> None`. It applies `_fallback_for(runner, fallback)`; the result goes on `_Env`.
  - `_Env.fallback: Runner | None = None` and `_Env.fallback_gate: threading.Semaphore | None = None` (one semaphore of `fallback.max_concurrency`, made once per run).
  - `_ask(env, batch, *, blocked: bool = False, runner: Runner | None = None)`: `runner=None` means `env.runner`.
  - `_FallbackKind = Literal["blocked", "failed"]` and `_fallback_kind(error: Exception | None) -> _FallbackKind`: `blocked` only for a `RunnerError` with `reason == "blocked"`.
  - `_log_failed_request(env, error, fallback_error: tuple[str, Exception | None] | None = None)`: the message gets ` (fallback <name> also failed: <text>)`, where `<text>` is `str(error)` or `empty reply`.

**Flow (in `_retry`, per part):** ask the Reference runner as today. If it yields nothing and `env.fallback` is set, ask the fallback once with `blocked=False` and `runner=env.fallback`, inside `env.fallback_gate`. The kind comes from the retry's error. If the fallback answers, its harvest is added. If it does not, log one failure with both errors. With no fallback, log as today. The first try in `_run_batch` never goes to the fallback directly; only parts of the retry do.

- [ ] **Step 1: Write the failing tests** in `test_prepare_fallback.py`. Use `PrepareRunner` and give the fallback another name: `fb = PrepareRunner(answer, max_concurrency=...); fb.name = "fb"`. Tests and their assertions:

```python
def test_without_a_fallback_a_part_that_fails_twice_is_only_logged(project_ctx): ...
    # runner always RunnerError("boom", reason="failed") on 10 terms -> 3 calls, job.log has "boom", no JobEvent kind="fallback"

def test_a_blocked_batch_goes_to_the_fallback_with_full_samples_after_its_retry(project_ctx):
    # runner blocks always; rows_for(2); fallback propose_all
    # runner sample counts [10, 6]; fb.requests has one request with req.user.count("\n   - ") == 10
    # proposals(project_ctx) has both terms; job.status == "done"

def test_only_the_failing_half_goes_to_the_fallback(project_ctx):
    # rows_for(10); runner fails the first try and any request holding term(0), answers otherwise
    # fb gets exactly one request with 5 line_ids, containing term(0); all 10 proposals stored

def test_the_fallback_also_failing_is_logged_with_both_errors(project_ctx):
    # runner RunnerError("boom"), fb RunnerError("bang"), rows_for(10)
    # job.log entries == 2 (one per half); each error contains "boom" and "(fallback fb also failed: bang)"

def test_a_fallback_reply_where_nothing_parses_is_a_failure(project_ctx):
    # fb answers {1: Reply("[]", "x")}; logged error contains "(fallback fb also failed: unusable reply)"

def test_a_fallback_answer_resets_the_failed_streak(project_ctx):
    # rows_for(50); runner always fails; fb answers only for the third batch (terms 20..29), fails otherwise
    # job.status == "done_with_errors" and job.chunks_done == 5

def test_every_batch_failing_on_both_still_halts_after_three(project_ctx):
    # rows_for(40); both always fail; job.status == "failed"; len(runner.requests) == 9 and len(fb.requests) == 6

def test_a_fallback_named_like_the_reference_runner_is_not_used(project_ctx):
    # fb.name = "fake" (same as runner); fb.requests == []

def test_stop_during_the_fallback_call_writes_nothing_of_that_batch(project_ctx):
    # rows_for(10); runner fails; fb answer calls stop_running(project_ctx) then propose_all
    # job.status == "cancelled" and proposals(project_ctx) == {}

def test_the_fallback_call_runs_owned_by_the_job(project_ctx):
    # fb answer records procs.current_owner.get(); == (project_ctx.slug, job.id) for each call

def test_fallback_calls_never_overlap_beyond_its_concurrency(project_ctx):
    # runner max_concurrency=3, always fails; fb max_concurrency=1 counts in-flight calls with a lock
    # and sleeps 0.05 s per call; max in-flight == 1; rows_for(30)
```

- [ ] **Step 2: Run them, expect FAIL** (`run_prepare` takes no fallback yet)

Run: `.venv/bin/python -m pytest tests/translation/test_prepare_fallback.py -v`

- [ ] **Step 3: Implement** the interfaces and flow above in `prepare.py` and the helper change in `prepare_helpers.py`. `_execute_subbatch` takes `runner: Runner` and builds its retry hook for that runner. The fallback call goes through `_ask`, so the existing halt, crash and Stop checks apply unchanged. Keep `prepare.py` under 800 lines.

- [ ] **Step 4: Run the new file and all prepare tests, expect PASS**

Run: `.venv/bin/python -m pytest tests/translation/test_prepare_fallback.py tests/translation/test_prepare_job.py -q`

- [ ] **Step 5: Commit** `feat: send a still-failing Reference request to the fallback runner`

---

### Task 3: Record what the fallback did

**Files:**
- Modify: `backend/app/translation/prepare.py` (`_retry` or a helper beside it, `_record_reply_event`)
- Test: `backend/tests/translation/test_prepare_fallback.py`

**Interfaces:**
- Consumes: Task 2's `_FallbackKind`, `env.fallback`, `_ask(..., runner=...)`.
- Produces:
  - `_describe(batch: _Batch) -> str`: `"<n> glossary term(s)"`, `"<n> character(s)"`, or `"the style guide"`; singular when n is 1.
  - `_record_fallback_event(env, batch, kind: _FallbackKind, error: Exception | None) -> None`: one `record(db, job_id, PREPARE_STAGE, "fallback", text, data={"kind": kind, "fallback": env.fallback.name})` before the fallback call. `text` takes the shapes in Global Constraints, with `env.runner.name`, `_describe(batch)` and `str(error)[:120]` (`empty reply` when `error` is None or not a `RunnerError`).
  - `_record_reply_event(env, res, *, fallback: Runner | None = None)`: when `fallback` is given, the text is `Reply in <s> s from <fallback.name>` and `data["fallback"] = True`.
  - The fallback's proposals (pending and declined) get the note sentence appended to `note` after one space (`f"{note} {sentence}".strip()`). These are fresh, unsaved rows, so setting `note` on them before they are stored is fine.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_blocked_part_logs_a_fallback_event_and_notes_the_proposals(project_ctx):
    # runner blocks always, rows_for(2), fb propose_all ("why" note)
    # one JobEvent kind="fallback", stage="prepare", data == {"kind": "blocked", "fallback": "fb"}
    # its message == "fake blocked the prompt for 2 glossary terms. Sending it to fb"
    # every stored proposal note == "why (Answered by fb: fake blocked the prompt.)"

def test_a_failed_part_logs_the_error_in_the_fallback_event(project_ctx):
    # runner RunnerError("boom", reason="failed"), rows_for(10), fb propose_all
    # two fallback events with kind "failed"; messages == "fake still failed on 5 glossary terms (boom). Sending it to fb"
    # a declined proposal from fb gets "(Answered by fb: fake failed.)" too

def test_a_fallback_reply_is_booked_under_fallback(project_ctx):
    # runner fails, fb propose_all with cost=0.02
    # the fb reply event data["fallback"] is True and its message ends with "from fb"
    # stage_figures(db, job.id)["fallback"]["cost"] == pytest.approx(0.02 * number of fb calls)

def test_a_failing_style_guide_goes_to_the_fallback_and_says_so(project_ctx):
    # run_prepare_job(..., ask_style=True); the runner fails only style guide requests (use by_kind from prepare_helpers)
    # a fallback event message contains "the style guide"; a style_guide proposal is stored with the Answered-by note
```

- [ ] **Step 2: Run them, expect FAIL**

Run: `.venv/bin/python -m pytest tests/translation/test_prepare_fallback.py -k "logs or booked or style_guide" -v`

- [ ] **Step 3: Implement** the produced functions and call them from the Task 2 flow.

- [ ] **Step 4: Run the prepare tests and the events tests, expect PASS**

Run: `.venv/bin/python -m pytest tests/translation/test_prepare_fallback.py tests/translation/test_prepare_job.py tests/translation -k "prepare or figures" -q`

- [ ] **Step 5: Commit** `feat: log and note what the Reference fallback answered`

---

### Task 4: Start a Reference run with the fallback, and name Reference in the settings copy

**Files:**
- Modify: `backend/app/api/setup.py` (`start_prepare`, about lines 120-157)
- Modify: `frontend/src/components/settings/PipelineStages.tsx:263` and `PipelineStages.test.tsx:586,682`
- Test: `backend/tests/api/test_setup_api.py`

**Interfaces:**
- Consumes: `run_prepare(ctx, job_id, runner, fallback)` from Task 2; `runner_for(settings, project, "fallback")`; `runner_record`.
- Produces: a prepare job with `summary["runners"] == {"prepare": runner_record(runner), "fallback": runner_record(fallback)}` when a fallback is set (no `fallback` key otherwise) and `options` holding `"fallback": True | False`.

**Route behaviour:** when `(project.stage_runners or {}).get("fallback")` is set, build it with `runner_for(...)`. A `LookupError` answers 409 `no fallback runner`; an `AgyPathError` answers 409 with its text, as `api/jobs.py` does. The 409 stands even when `_fallback_for` will rule the fallback out later. Pass the fallback to the thread as the fourth `run_prepare` argument. `assistant/tools/run_control.py` is not changed.

- [ ] **Step 1: Write the failing tests** in `test_setup_api.py`
  - `test_prepare_with_a_missing_fallback_runner_is_409`: set `stage_runners = {"fallback": "gone"}` on the project, monkeypatch `prepare_runner_for` to a `PrepareRunner`; status 409, detail `no fallback runner`, no Job row.
  - `test_prepare_passes_the_fallback_and_records_it`: set `stage_runners = {"fallback": "fb"}`, monkeypatch `app.api.setup.runner_for` to return a `PrepareRunner` named `fb` for `"fallback"`, and monkeypatch `run_prepare` to capture its args. The captured fourth arg is that runner; `job.summary["runners"]["fallback"] == {"name": "fb", "kind": "api"}`; `job.options["fallback"] is True`.
  - Update the three `start_prepare_options` tests to expect `"fallback": False` in the dict.

- [ ] **Step 2: Run them, expect FAIL**

Run: `.venv/bin/python -m pytest tests/api/test_setup_api.py -v`

- [ ] **Step 3: Implement** the route change.

- [ ] **Step 4: Change the Fallback description** in `PipelineStages.tsx` to: `Takes over in two cases, in a run or on Reference: the runner was blocked by a prompt filter, or it failed after its retries. Put it on another provider, so the same block does not stop it too.` Update the two test expectations to the new text (the regex at line 682 becomes `/Takes over in two cases, in a run or on Reference/`).

- [ ] **Step 5: Run backend and frontend checks, expect PASS**

Run: `.venv/bin/python -m pytest tests/api/test_setup_api.py tests/assistant -q`, then from `frontend/`: `npx vitest run src/components/settings/PipelineStages.test.tsx` and `npm run lint`.

- [ ] **Step 6: Full suite before the branch review**

Run: `.venv/bin/python -m pytest -n auto -q` (known flakes and the two uv-Python failures in `AGENTS.md` are not regressions), and `npm test` and `npm run build` from `frontend/`.

- [ ] **Step 7: Commit** `feat: start Reference runs with the project's fallback runner`

---

### After the tasks

- Whole-branch review (sonnet), then merge to local `main` after the owner's go.
- Add the part to `AGENTS.md` under "Built, field check outstanding" with the field check from spec §5, and to the master plan. Note in `docs/known-limits.md` that a partly parsed Reference reply does not resend its unparsed candidates.
