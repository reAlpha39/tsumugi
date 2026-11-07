# Runner salvage, part A (backend) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Keep the complete lines of a cut-off or timed-out reply, let a quota hit wait or go to the fallback by the project's choice (answerable while the run waits), and stop the blocked ladder from re-running its context steps on every split half.

**Architecture:** `parse_reply` learns to walk an unclosed reply entry by entry; `AgyRunner` parses stdout even on a non-zero exit and names a quota error with its reset time. A new `app/translation/quota.py` holds one run-wide quota gate that `_call` consults before and after every runner call; the owner's choice lives on `Project`, the open question and its answer on `Job`, answered through `POST /jobs/{id}/quota`. `_solve` keeps its ladder but runs `BLOCKED_STEPS` only on the first piece and on single lines.

**Tech Stack:** Python 3.12+, FastAPI, SQLAlchemy (SQLite, columns added by `open_db`), pytest.

**Spec:** `docs/superpowers/specs/2026-11-07-runner-salvage-design.md`

## Global Constraints

- Work on branch `feat/runner-salvage` in `/Users/spica/code/oss/game-translator-judge`. Do not push or merge.
- Tests first: each new rule gets a failing test, seen failing, then the code.
- A runner never overwrites a line a person reviewed or approved; salvaged replies go through the existing save paths unchanged.
- Every subprocess gets an argument list, never a shell.
- Never write an access token or API key anywhere.
- Do not commit `tools/VNTextPatch/names.xml`, `aa.txt`, `style-guide.md`, `docs/superpowers/specs/2026-11-04-black-dark-theme-design.md` or `.gitignore`.
- Settings values, exactly: `quota_action` is `"ask"`, `"wait"` or `"fallback"` (default `"ask"`); `quota_max_wait_min` is an int from 5 to 240 (default 60).
- Log copy, exactly (times are the server's local `HH:MM`, minutes rounded up):
  - `agy timed out; kept 18 of 30 lines from its partial reply` (runner name, counts filled in);
  - `agy quota reached. Waiting until 14:32 (21 min), then sending #7803 to #7908 again` (the `#…` part from `describe_lines`);
  - `agy quota reached. Sending lines to deepseek-4-1-1017 until 14:32`;
  - `agy quota reached and resets in 3 h, past the 60 min limit; sending the lines to deepseek-4-1-1017`, with `no reset time given` in place of `resets in 3 h` when agy names none. In those messages `agy` is the runner's name.
- Known failures that are not yours: backend, 9 Siglus tests (5 need `siglus-ssu`, 4 `...differently_spelled_record`), plus flakes `test_post_routes_honour_after` and `test_a_crash_ends_a_worker_waiting_out_a_pause`.

## Review Focus

1. Two files' workers meet the same quota at nearly the same moment: one hit, one log line, one question, both resend after the same reset.
2. The owner answers "fallback" while workers are mid-wait: the waiting workers switch within about a second, and after the reset the run returns to the stage's own runner.
3. Stop pressed during a 20-minute wait ends the run within about a second, kills nothing new, and leaves no open question on the job.
4. A cut-off reply whose last complete entry fails the stage's own check (a `rewrite` with empty text): skipped, the earlier entries kept.
5. A project with no Fallback runner and `quota_action: "fallback"` (set before the runner was removed): it waits, and a reset past the limit fails the lines as today.

---

### Task 1: Record what agy prints when its print timeout cuts a turn

**Files:**
- Create: `backend/tests/translation/fixtures/agy_print_timeout/stdout.txt`, `stderr.txt`, `exit_code.txt`, `README.md`

This task needs the owner's Windows box (`ssh realpha39@192.168.1.2`; the login shell is cmd, so write a UTF-8-with-BOM `.ps1`, `scp` it and run it with `powershell -NoProfile -File`). Use the agy path and model of the runner `agy-gemini-medium` from `%APPDATA%\GameTranslator\settings.json` (read the runner entry only; never copy any key or token).

- [ ] **Step 1:** Build the argv `AgyRunner.command(prompt)` builds (`backend/app/translation/agy_runner.py`), with `--print-timeout 8s` in place of the runner's timeout and a prompt that asks for a JSON object mapping the ids 1 to 40 to `{"text": "<a 40-word English sentence>"}`, so the turn outlives 8 s.
- [ ] **Step 2:** Run it once; save stdout, stderr and the exit code byte for byte into the fixture files. Run it a second time with `--print-timeout 600s` to confirm a full turn exits 0 (record only the exit code in the README).
- [ ] **Step 3:** Write `README.md`: the command shape (no paths with user names, no keys), the agy version (`agy --version`), and one paragraph saying which of these holds: stdout is the JSON envelope with a partial `response`; stdout is bare reply text; stdout holds nothing usable.
- [ ] **Step 4:** If stdout holds nothing usable, edit the spec section 2 to say "Measured 2026-11-07: agy prints nothing usable at its print timeout; this section is dropped", and mark Task 3's partial-output steps as skipped in the ledger. Commit either way:

```bash
git add backend/tests/translation/fixtures/agy_print_timeout docs/superpowers/specs/2026-11-07-runner-salvage-design.md
git commit -m "test: record agy's output at its print timeout"
```

---

### Task 2: `parse_reply` keeps the complete entries of a cut-off reply

**Files:**
- Modify: `backend/app/translation/runners.py` (`_objects`, `_entries`, `parse_reply`)
- Test: `backend/tests/translation/test_runners.py`

**Interfaces:**
- Produces: `parse_reply(content, line_ids, *, review=False, note_optional=False, restore=False) -> dict[int, Reply]` (signature unchanged) now returns the complete entries of an unclosed map or list.

- [ ] **Step 1: Write the failing tests**

```python
CUT_MAP = '{\n "2309": {"action": "keep", "note": ""},\n "2310": {"action": "keep", "note": ""},\n "2311": {"action": "rewr'

def test_a_map_cut_inside_the_third_entry_keeps_the_first_two():
    assert set(parse_reply(CUT_MAP, [2309, 2310, 2311], review=True)) == {2309, 2310}

def test_a_map_cut_inside_a_key_keeps_the_entries_before_it():
    assert set(parse_reply('{"1": {"text": "a"}, "2": {"text": "b"}, "3', [1, 2, 3])) == {1, 2}

def test_a_list_cut_inside_the_third_object_keeps_two():
    text = '[{"id": 1, "text": "a"}, {"id": 2, "text": "b"}, {"id": 3, "te'
    assert set(parse_reply(text, [1, 2, 3])) == {1, 2}

def test_a_complete_entry_that_fails_the_stage_check_is_skipped_and_the_walk_goes_on():
    text = '{"1": {"action": "rewrite", "text": ""}, "2": {"action": "keep"}, "3": {"act'
    assert set(parse_reply(text, [1, 2, 3], review=True, note_optional=True)) == {2}

def test_a_cut_reply_inside_a_code_fence_is_walked_too():
    assert set(parse_reply('```json\n{"1": {"text": "a"}, "2": {"te', [1, 2])) == {1}
```

- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/translation/test_runners.py -v`. Expected: the five new tests FAIL (empty result); every existing test passes.
- [ ] **Step 3: Implement.** In `_objects`, when `raw_decode` fails at a `{` that opens a top-level map, walk it: skip whitespace and commas, read a JSON string key, expect `:`, `raw_decode` the value, yield `(key, value)`, and stop at the first key or value that does not decode. Treat the walked pairs as one object for `_entries`. For `[`, `raw_decode` each element the same way and stop at the first that fails. A reply that walks to no pair still raises `InvalidReply("reply is not JSON")` exactly as today. Keep whole-object decoding first so complete replies parse exactly as before.
- [ ] **Step 4:** Run the file again. Expected: all PASS.
- [ ] **Step 5:** Commit: `git commit -am "feat: keep the complete entries of a cut-off reply"`

---

### Task 3: `AgyRunner` reads a partial reply on a non-zero exit, and names a quota error

**Files:**
- Modify: `backend/app/translation/runners.py` (`Reason`, `RunnerError`), `backend/app/translation/agy_runner.py`
- Test: `backend/tests/translation/test_agy_runner.py`

**Interfaces:**
- Consumes: Task 1's fixtures; Task 2's `parse_reply`.
- Produces:
  - `Reason = Literal["failed", "timeout", "too_long", "blocked", "quota"]`;
  - `RunnerError(..., reset_s: int | None = None)` — seconds until the quota resets, set only for `reason="quota"`;
  - `quota_reset_seconds(text: str) -> int | None` in `agy_runner.py`;
  - `RunnerResult.diagnostic_reason == "partial reply after agy exited with code <n>"` when a non-zero exit still gave entries.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("text, seconds", [
    ("Individual quota reached. Resets in 21m26s.", 1286),
    ("quota reached. Resets in 1h2m", 3720),
    ("RESOURCE_EXHAUSTED (code 429): Resets in 45s", 45),
    ("RESOURCE_EXHAUSTED (code 429): Individual quota reached.", None),
])
def test_quota_reset_seconds(text, seconds):
    assert quota_reset_seconds(text) == seconds

def test_a_quota_exit_raises_quota_with_its_reset():
    # fake agy exits 3 with stderr "error: Individual quota reached. ... Resets in 21m26s.\nAGY_ERROR: {...RESOURCE_EXHAUSTED (code 429)...}"
    with pytest.raises(RunnerError) as e:
        runner.translate(request)
    assert e.value.reason == "quota" and e.value.reset_s == 1286

def test_a_print_timeout_with_partial_output_returns_the_usable_entries():
    # fake agy replays tests/translation/fixtures/agy_print_timeout (stdout, stderr, exit code), request ids taken from the fixture's reply
    result = runner.translate(request)
    assert result.replies and set(result.replies) < set(request.line_ids)
    assert result.diagnostic_reason == "partial reply after agy exited with code 3"

def test_a_non_zero_exit_with_nothing_usable_raises_as_today():
    with pytest.raises(RunnerError) as e:
        runner.translate(request)  # exit 3, stdout "", stderr "print timeout"
    assert e.value.reason in ("failed", "timeout") and e.value.reset_s is None
```

Use the fake-agy pattern the file already uses. Skip `test_a_print_timeout_with_partial_output_returns_the_usable_entries` (and Step 3's partial part) if Task 1 dropped spec section 2.

- [ ] **Step 2:** Run `.venv/bin/python -m pytest tests/translation/test_agy_runner.py -v`. Expected: new tests FAIL.
- [ ] **Step 3: Implement.** `quota_reset_seconds` reads `Resets in` followed by any of `<n>h`, `<n>m`, `<n>s`. In `translate`, on `code != 0`: first, if stderr or stdout says `RESOURCE_EXHAUSTED` or `quota reached` (case-insensitive), raise `_error(..., reason="quota")` carrying `reset_s`; else parse stdout as the envelope (its `response`) or as raw text with `parse_reply`, and return a `RunnerResult` when that yields any entry (usage from the envelope when present); else raise as today. A quota error on a zero exit with `status != "SUCCESS"` gets the same `quota` reason.
- [ ] **Step 4:** Run the file. Expected: PASS.
- [ ] **Step 5:** Commit: `git commit -am "feat: read agy's partial reply on a non-zero exit and name its quota errors"`

---

### Task 4: The blocked ladder runs its context steps only on the first piece and on single lines

**Files:**
- Modify: `backend/app/translation/pipeline.py` (`_solve`)
- Test: `backend/tests/translation/test_pipeline_fallback.py` (or the file holding the blocked-ladder pipeline tests, if a closer one exists)

**Interfaces:**
- Produces: `_solve(..., use_fallback=True, fallback_error=None, diagnostics=None, first=True)` — a new keyword `first: bool`; split parts are solved with `first=False`.

- [ ] **Step 1: Write the failing test**

```python
def test_one_blocked_line_in_thirty_takes_the_steps_only_on_the_first_piece_and_that_line():
    # fake stage runner blocks any request holding line index 7, answers every other line; no fallback runner
    calls = run_review_on_30_lines(blocked_index=7)
    step_calls = [c for c in calls if c.history != None or not c.characters]  # requests built with a context step
    assert len(step_calls) == 6          # 3 on the 30-line piece, 3 on the single line
    assert len(calls) == 1 + 3 + 10 + 3  # first call, its steps, one plain call per split piece on the way down, the line's steps
    assert failure_for(line_index=7).blocked is True
```

Pin the exact `len(calls)` the halving of 30 produces with the new rule; write it as a literal with a one-line comment showing the count.

- [ ] **Step 2:** Run it. Expected: FAIL (about 50 calls today).
- [ ] **Step 3: Implement.** In `_solve`, run the `blocked_steps` loop only when `first` is true or `len(piece) == 1`; otherwise a blocked part goes straight to the split (single lines still end marked `Blocked by prompt filter` after their steps). Pass `first=False` in the split recursion. Escalate's own `blocked_steps` follow the same rule.
- [ ] **Step 4:** Run `.venv/bin/python -m pytest tests/translation -n auto -q`. Expected: all pass except tests that pinned the old call count; update those counts only, with the reason in the commit body.
- [ ] **Step 5:** Commit: `git commit -am "perf: run the blocked steps only on the first piece and on single lines"`

---

### Task 5: The quota setting on the project, the question on the job, and the answer route

**Files:**
- Modify: `backend/app/db/models.py` (`Project`, `Job`), `backend/app/api/projects.py` (`ProjectPatch`), `backend/app/api/jobs.py` (`job_out`, new route)
- Test: `backend/tests/api/test_projects.py`, `backend/tests/api/test_jobs.py` (or the files that test `PATCH /projects/{slug}` and the job routes)

**Interfaces:**
- Produces:
  - `Project.quota_action: str` (`server_default "ask"`), `Project.quota_max_wait_min: int` (`server_default 60`); both in `project_out` through its column loop.
  - `ProjectPatch.quota_action: Literal["ask", "wait", "fallback"] | None`, `ProjectPatch.quota_max_wait_min: int | None = Field(None, ge=5, le=240)`.
  - `Job.quota: dict | None` (JSON, `{"runner": str, "resets_at": ISO str, "fallback": str | None}`), `Job.quota_choice: str | None`.
  - `job_out(...)["quota"]`: `None`, or `{"runner", "resets_at", "fallback", "decided"}` where `decided` is `quota_choice`.
  - `POST /api/projects/{slug}/jobs/{job_id}/quota` with `{"choice": "wait" | "fallback"}` returns `job_out`.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_project_reads_ask_and_60_until_set(client, slug):
    p = client.get(f"/api/projects/{slug}").json()
    assert (p["quota_action"], p["quota_max_wait_min"]) == ("ask", 60)

def test_patch_saves_the_quota_choice_and_refuses_bad_values(client, slug):
    assert client.patch(f"/api/projects/{slug}", json={"quota_action": "wait", "quota_max_wait_min": 90}).status_code == 200
    assert client.patch(f"/api/projects/{slug}", json={"quota_action": "never"}).status_code == 422
    assert client.patch(f"/api/projects/{slug}", json={"quota_max_wait_min": 4}).status_code == 422
    assert client.patch(f"/api/projects/{slug}", json={"quota_max_wait_min": 241}).status_code == 422

def test_quota_answers_once(client, slug, running_job_with_open_quota):
    url = f"/api/projects/{slug}/jobs/{running_job_with_open_quota}/quota"
    assert client.post(url, json={"choice": "fallback"}).json()["quota"]["decided"] == "fallback"
    assert client.post(url, json={"choice": "wait"}).status_code == 409

def test_quota_refuses_a_job_with_no_open_question(client, slug, running_job):
    assert client.post(f"/api/projects/{slug}/jobs/{running_job}/quota", json={"choice": "wait"}).status_code == 409

def test_quota_refuses_fallback_when_the_question_offers_none(client, slug, running_job_with_open_quota_no_fallback):
    assert client.post(..., json={"choice": "fallback"}).status_code == 422

def test_quota_follows_the_stop_access_rules(...):
    # whatever test proves POST /jobs/{id}/stop's access (session, host rules) is repeated for /quota
```

- [ ] **Step 2:** Run the two test files. Expected: new tests FAIL.
- [ ] **Step 3: Implement.** Columns with `server_default` so `open_db` adds them to old databases. The route answers with one `UPDATE job SET quota_choice=:c WHERE id=:id AND status IN ('running','paused') AND quota IS NOT NULL AND quota_choice IS NULL`; rowcount 0 gives 409 `no open quota question`. `"fallback"` when `quota["fallback"]` is null gives 422 `this run has no fallback runner`. Same dependencies as `/stop`.
- [ ] **Step 4:** Run the two files. Expected: PASS.
- [ ] **Step 5:** Commit: `git commit -am "feat: store the quota choice per project and answer a run's quota question"`

---

### Task 6: The run-wide quota gate in the pipeline

**Files:**
- Create: `backend/app/translation/quota.py`
- Modify: `backend/app/translation/pipeline.py` (`_Run`, `_call`, the places that build `_Run`, and `_solve` / `_resend_missing` where a quota hand-off lands)
- Test: `backend/tests/translation/test_quota.py`, `backend/tests/translation/test_pipeline_quota.py`
- Docs: `AGENTS.md` (Translation pipeline paragraph and the field-check list), `docs/superpowers/plans/2026-10-23-master-plan.md` (a "Runner salvage" section), `docs/known-limits.md` (one line: the quota wait is per run, a new run starts with no gate)

**Interfaces:**
- Consumes: Task 3's `reason="quota"` and `reset_s`; Task 5's columns and route.
- Produces, in `quota.py`:
  - `class QuotaGate` (one per run, thread-safe), built from `(action: str, max_wait_s: int, clock: Callable[[], datetime])`;
  - `QuotaGate.hit(runner: str, reset_s: int | None, fallback: str | None) -> Hit`, where `Hit` is a frozen dataclass `(runner, resets_at: datetime | None, decision: Literal["wait", "fallback", "fail"], opened: bool)`; `opened` is true only for the call that opened the hit, so only it logs and asks;
  - `QuotaGate.route(runner: str) -> Literal["go", "wait", "fallback"]` for a call about to be made;
  - `QuotaGate.decide(runner: str, choice: Literal["wait", "fallback"])` and `QuotaGate.close(runner: str)`.
- `_Run.quota: QuotaGate`, one shared by every `_Run` of a pipeline run (built where `fallback_gate` is).

Rules the gate encodes (from the spec):
- decision on `hit`: no reset, or reset past `max_wait_s` → `"fallback"` when a fallback exists, else `"fail"`; else `action == "fallback"` and a fallback exists → `"fallback"`; else `"wait"` (this covers `"ask"`, `"wait"`, and `"fallback"` with no fallback runner);
- a hit open for that runner is joined, not reopened; after `resets_at`, `route` returns `"go"` and the hit closes.

- [ ] **Step 1: Write the failing unit tests** in `test_quota.py`: each row of the rules above as one test with a fake clock (`wait`, `fallback` by setting, `fallback` past the limit, `fail` past the limit with no fallback, `wait` for `"fallback"` with no fallback runner, a second `hit` joins with `opened=False`, `decide("fallback")` turns a waiting hit's `route` into `"fallback"`, `route` returns `"go"` after the reset).
- [ ] **Step 2: Write the failing pipeline tests** in `test_pipeline_quota.py` with fake runners, a fake clock and a recording `run.sleep`:
  - two files under `max_concurrency=2` meet a quota with `reset_s=60`: one `quota` event, one `Job.quota` question (Ask me), both chunks resent unchanged after the clock passes the reset, no `split`, no fallback call, `Streaks` untouched;
  - Ask me with no answer: the run waits and resends;
  - the owner posts `fallback` mid-wait: waiting chunks go to the fallback with replies marked as the fallback's, and a chunk after the reset goes to the stage runner;
  - `quota_action="fallback"`: no wait, no question, lines answered by the fallback;
  - `reset_s=None` and `reset_s=3*3600` with a fallback: logged with the exact limit copy, sent to the fallback; without a fallback: lines fail with the quota error;
  - Stop during a wait: the run ends within two `sleep(1)` calls and `Job.quota` is cleared;
  - Pause during a wait holds; Resume carries on waiting until the reset;
  - an agy judge that meets the quota while the stage runner is fine waits on its own hit and the stage carries on;
  - the log lines match the Global Constraints copy exactly.
- [ ] **Step 3:** Run both files. Expected: FAIL.
- [ ] **Step 4: Implement.** `_call`: before calling a runner, ask `run.quota.route(runner.name)`; `"wait"` loops `run.sleep(1)` with `_proceed`'s Pause/Stop checks and a `db.refresh(job)` that reads `job.quota_choice` into `run.quota.decide`; `"fallback"` (only for the stage's own runner, when `run.fallback` exists) sends the request to `run.fallback` and tags replies the way `_hand_off` does (kind `"failed"`, sentence `(Answered by <fallback>: <runner> reached its quota.)`). On a `RunnerError` with `reason == "quota"`: `hit` the gate; the call that opened it records the log line and, under Ask me, writes `Job.quota` (and clears `quota_choice`); then the same request goes round again through `route`. `"fail"` raises the error as today. Quota errors never call `run.streaks.failed` or `.blocked`. The judge's call (`_judge_call`) and every fallback call route through the same gate by runner name, so an agy judge or an agy fallback waits on the same hit. Clear `Job.quota` and `quota_choice` when the hit closes and when the run ends for any reason.
- [ ] **Step 5:** Run `.venv/bin/python -m pytest -n auto -q`. Expected: only the known failures.
- [ ] **Step 6:** Update the three docs (keep AGENTS.md short: one sentence in the Translation pipeline paragraph, one field-check bullet "Runner salvage part A … built, field check outstanding" with the spec's field-check steps). Commit:

```bash
git add backend/app/translation/quota.py backend/app/translation/pipeline.py backend/tests/translation/test_quota.py backend/tests/translation/test_pipeline_quota.py AGENTS.md docs/superpowers/plans/2026-10-23-master-plan.md docs/known-limits.md
git commit -m "feat: one run-wide quota gate that waits or uses the fallback by the project's choice"
```
