# H1b Stop Kills the Running Call Implementation Plan

> **For the agent running this plan:** read `AGENTS.md`, then the spec below, then this plan. Do the tasks in order and tick the checkboxes (`- [ ]`) as you go. A task is done only when its tests pass and its commit is made; do not start the next task before that. Do not push or merge. After Task 5 step 4, stop and report to the owner.

**Goal:** Stop ends the agy call a job is running, at once; a process that will not die stays tracked for the exit handler; the Re-translate button's 409 text is pinned by tests.

**Architecture:** `core/proc.py` learns whose process each one is (a `(project slug, job id)` owner set through a context variable) and gains `kill_owned`. The Stop route writes the status first, then calls `kill_owned`; each worker thread and the speaker-naming call tag their agy processes with the job. H1a's worker already re-reads the status after a `RunnerError` and ends the chunk quietly, so a killed call needs nothing more there.

**Tech Stack:** Python 3.12 (pytest, FastAPI), React + Vitest.

**Spec:** `docs/superpowers/specs/2026-10-24-agy-hardening-design.md`, sections 2.5 to 2.7. H1a (2.1 to 2.4) is merged on `main`.

## Global Constraints

- Work on a new branch `h1b-stop-kills` made from `main` (this plan is already committed there). Commit messages `<type>: <description>` (feat, fix, refactor, test, docs). Do not commit `tools/VNTextPatch/names.xml`.
- Tests first: write the failing test, watch it fail, then implement.
- Spec 2.5 order: the Stop writes the status first and kills after. A worker that sees its call die re-reads the status and must find `cancelled`.
- The owner key is `(project slug, job id)`, never the job id alone: every project's database numbers its jobs from 1.
- A failed kill is logged and never fails the Stop; the process stays tracked. `kill_tree` is called only on a process whose `poll()` is `None` (a reaped pid may belong to someone else by now).
- Pause kills nothing. Re-translate is not a job and is not affected. API runners are unchanged (an API call ends within its own `timeout_s`). `app/extracting.py` keeps its own cancel handling; its processes carry no owner.
- Every subprocess gets an argument list, never a shell. Never store or log an access token or API key.
- Frontend: no cards, gradients or shadows; no emoji; no all-caps labels; IBM Plex Sans. Only tests are expected to change there.

## Review Focus

Spec-implied cases no obvious test covers, most likely first. Each has its test in the task named.

1. Job 3 of project A is stopped while project B also runs a job 3: B's agy call survives (Tasks 1 and 2).
2. A Stop that lands while a worker is preparing a call (after its chunk-level status check, before agy starts): the call is not started (Task 2). The few microseconds between the call's own status check and the process start stay open: that call then runs to its `timeout_s`. Accepted, marked with a `# ponytail:` comment in `_call`; a per-job stop flag would close it.
3. A Stop during the speaker-naming call ends quietly: no "Could not name" message, no chunk drafted (Task 2).
4. `taskkill` is refused: the Stop still answers `cancelled`, and the process stays tracked so the exit handler tries again (Tasks 1 and 2).
5. A second Stop, or a Stop on a finished job, answers 409 and kills nothing; a process that already ended is never killed (Tasks 1 and 2).

## File Structure

- Modify `backend/app/core/proc.py`: owner tags, `kill_owned`, keep a running process tracked.
- Modify `backend/app/api/jobs.py`: `_transition` calls `kill_owned` after a Stop.
- Modify `backend/app/translation/pipeline.py`: tag `_work_file` and the naming call; `_call` refuses to start a call for a cancelled job; `_name_speakers` ends quietly after a Stop.
- Tests: `backend/tests/core/test_proc.py`, `backend/tests/api/test_jobs_api.py`, `backend/tests/translation/test_pipeline.py`, new `backend/tests/translation/test_stop_kills.py`, `frontend/src/components/needs/NeedsYou.test.tsx`, `frontend/src/components/lines/LineGrid.test.tsx`.

Commands: backend `cd backend && .venv/bin/python -m pytest <path> -v` (Windows: `backend\.venv\Scripts\python`); frontend `cd frontend && npx vitest run <path>`. In a fresh checkout run the dev setup from `AGENTS.md` first.

---

### Task 1: The live-process set knows its owners

**Files:** Modify `backend/app/core/proc.py`; Test `backend/tests/core/test_proc.py`.

**Produces:**
- `Owner = tuple[str, int]` (project slug, job id).
- `current_owner: ContextVar[Owner | None]`, default `None`; `owned_by(owner: Owner)`, a context manager that sets it for its block and resets it after. A new thread does not inherit it, so each thread sets its own (Task 2).
- `_live: dict[subprocess.Popen, Owner | None]` (was a set). `tracked(proc)` stores `current_owner.get()`. When its block ends it drops the process only if `proc.poll() is not None`; a process still running stays, for `kill_live`.
- `kill_owned(owner: Owner) -> None`: calls `kill_tree` on every live process of that owner whose `poll()` is `None`. A failure is logged with `logger.exception`, never raised, does not spare the others, and leaves the process in `_live`. It keeps no memory of the owner: a later project with the same slug and job id must not inherit a Stop.
- `kill_live()` skips a process whose `poll()` is not `None`.

- [x] **Step 1: Update the existing tests on purpose.** In `test_proc.py` the test `FakeProc` gains `poll()` (returns `None`, or `0` when built with `ended=True`); the tests that set `_live` use dicts (`{first: None, second: None}`); `test_tracked_adds_and_discards` expects `{fake: None}` inside the block and `{}` after it for an ended process.
- [x] **Step 2: Write the failing tests.**
  - `test_tracked_keeps_a_process_that_is_still_running_after_the_block`: after the block `live == {fake: None}`.
  - `test_tracked_drops_an_ended_process_even_when_the_block_raised`.
  - `test_owned_by_tags_tracked_processes_and_resets`: inside `with proc.owned_by(("p", 3))`, `live[fake] == ("p", 3)`; a process tracked after the block has owner `None`.
  - `test_kill_owned_kills_only_the_running_processes_of_that_job`: live: `("a", 1)` running, `("a", 1)` ended, `("a", 2)` running, `("b", 1)` running. `kill_owned(("a", 1))` kills exactly the first. (Review Focus 1, 5.)
  - `test_kill_owned_failure_is_logged_and_spares_nobody_and_keeps_the_process`: two processes of one owner, the first kill raises `OSError("Access is denied")`; both are tried, `caplog` holds "could not stop", both still in `_live`. (Review Focus 4.)
  - `test_kill_owned_remembers_nothing`: `kill_owned(("p", 1))` with nothing live, then `with proc.owned_by(("p", 1)), proc.tracked(fake)`: no kill. (A recreated project reuses the key.)
  - `test_kill_live_skips_an_ended_process`.
  - `test_kill_owned_ends_a_real_process`: no mocks; start `[sys.executable, "-c", "import time; time.sleep(60)"]` with `**proc.NEW_GROUP`, track it under an owner, `kill_owned`, `assert p.wait(10) is not None`.
- [x] **Step 3: Run** `tests/core/test_proc.py`. Expected: the new tests FAIL.
- [x] **Step 4: Implement** as in Produces. Keep `kill_tree` as it is.
- [x] **Step 5: Run** the file, then the whole backend suite. Expected: all PASS. If another test's fake process (`test_agy_runner.py`, `test_extracting.py`) lacks `poll()`, fix the fake, not the code.
- [x] **Step 6: Commit** `feat: tag live processes by job and keep a running one tracked`.

### Task 2: Stop kills the job's agy call

**Files:** Modify `backend/app/api/jobs.py`, `backend/app/translation/pipeline.py`; Test `backend/tests/api/test_jobs_api.py`, `backend/tests/translation/test_pipeline.py`.

**Consumes:** Task 1's `owned_by`, `kill_owned`. Import as `from app.core import proc as procs` (as `extracting.py` does).

**Produces:** `_transition` (jobs.py): for the action `stop`, when the status update changed a row, call `procs.kill_owned((ctx.slug, job_id))` after the commit and before building the response. No kill when the update changed nothing, and none for pause or resume. In `pipeline.py`, `_work_file` runs its body inside `procs.owned_by((ctx.slug, run.job_id))`, and the naming call in `_name_speakers` runs inside `procs.owned_by((ctx.slug, job_id))`. In `_name_speakers`, on a `RunnerError`, the job is re-read first: if it is `cancelled`, return with no event; otherwise the existing "Could not name ..." message. `_call` re-reads the job (`db.refresh(job)`) before it calls the runner and raises `_Stopped()` when the job is `cancelled`; this covers every call site (first call, ladder steps, missing-id retry) and shrinks the window in which a Stop can slip between a worker's last check and its process start.

- [x] **Step 1: Write the failing tests.**
  - `test_jobs_api.py::test_stop_kills_the_jobs_processes_after_the_status_is_written`: patch `app.api.jobs.procs.kill_owned` to record its argument and the job's status read from the database at call time. After the Stop: `[((project_slug, jid), "cancelled")]`.
  - `test_pause_resume_and_a_refused_stop_kill_nothing`: pause, resume, stop, stop again: the second Stop is 409 with `cannot stop a job that is cancelled`, and `kill_owned` was called once. (Review Focus 5.)
  - `test_a_failing_kill_does_not_fail_the_stop`: a fake process of the job's owner in `proc._live`, `proc.kill_tree` patched to raise `OSError`. The Stop answers `cancelled`; the process is still in `_live`. (Review Focus 4.)
  - `test_pipeline.py::test_agy_calls_are_tagged_with_the_job`: a runner that records `proc.current_owner.get()` inside `translate`, for a chunk call (it runs in a worker thread) and for the naming call. Both equal `(ctx.slug, job_id)`.
  - `test_pipeline.py::test_a_kill_during_the_naming_call_ends_quietly`: the naming call sets the job `cancelled` and raises `RunnerError("agy exited with code -9", reason="failed")`. After `run_pipeline`: job `cancelled`, no event message starts with `Could not name`, no chunk request was made. (Review Focus 3.)
  - `test_pipeline.py::test_a_call_is_not_started_for_a_cancelled_job`: wrap `pipeline._announce` (it runs between a chunk's status check and its first call) so it also sets the job `cancelled`. After `run_job`: the outcome is `cancelled`, `runner.requests == []`, no `failed` event, the lines are untouched. (Review Focus 2.)
  - `test_pipeline.py::test_a_naming_error_without_a_stop_still_says_so`: the same raise with the job running: the `Could not name` info event is there and drafting goes on.
- [x] **Step 2: Run** the three files. Expected: the new tests FAIL.
- [x] **Step 3: Implement** as in Produces.
- [x] **Step 4: Run** the three files, then the whole backend suite. Expected: all PASS.
- [x] **Step 5: Commit** `feat: Stop kills the agy call the job is running`.

### Task 3: A real Stop ends a real process

**Files:** Create `backend/tests/translation/test_stop_kills.py`. No product code is expected.

- [x] **Step 1: Write the test** `test_stop_ends_a_running_agy_call_at_once`. Use the API fixtures of `test_jobs_api.py` (`client`, `project_slug`, `ctx_for`, `make_job_ctx`) so the Stop goes through the real route, in a project with an untranslated line. The runner is a subclass of `AgyRunner` whose `command(prompt)` returns `[sys.executable, "-c", "import time; time.sleep(60)"]` (no agy needed, any platform), config `timeout_s=120`. Run `run_job` for the job in a daemon thread; wait (poll, up to 10 s) until `proc._live` holds a process owned by `(project_slug, jid)`, remember it; `client.post(.../stop)`; `thread.join(15)`. Assert: the thread has ended; the remembered process has `poll() is not None`; the job is `cancelled`; its `log` is `[]`; no `failed` or `retry` event; the lines are still untranslated. In a `finally`, call `proc.kill_live()` so a failure leaves no process behind.
- [x] **Step 2: Prove the test bites.** Comment out the `kill_owned` call in `_transition`, run the test, expect FAIL (the join times out, well under a minute); restore the call.
- [x] **Step 3: Run** the test and the whole backend suite. Expected: all PASS. A failure here is a bug in Task 1 or 2: fix it there.
- [x] **Step 4: Commit** `test: Stop ends a real running process`.

### Task 4: Re-translate shows the server's 409 text

**Files:** Test `frontend/src/components/needs/NeedsYou.test.tsx`, `frontend/src/components/lines/LineGrid.test.tsx`. Product code only if a test fails.

- [x] **Step 1: Write the tests.** `NeedsYou.test.tsx`, next to `an action that fails says why`: `a re-translate the server refuses shows its reason`: `retranslateLine` rejects with `new api.ApiError(409, { detail: 'no draft runner' })`; click `Re-translate`; the alert has text content containing `Could not re-translate the line.` and `no draft runner`. `LineGrid.test.tsx`, next to the Alt+R test and the `editLine` 409 test: the same rejection through Alt+R shows `no draft runner` in the element that 409 test asserts on.
- [x] **Step 2: Run** `npx vitest run src/components/needs/NeedsYou.test.tsx src/components/lines/LineGrid.test.tsx`. Expected: PASS (the spec expects the screens already show `detail`). If one fails, make that screen show the server's `detail` after its failure sentence, the way `NeedsDetail`'s `act` does, then re-run.
- [x] **Step 3: Run** `npm test`. Expected: all PASS.
- [x] **Step 4: Commit** `test: Re-translate shows the server's 409 text` (`fix:` if a component changed).

### Task 5: Docs and the field check

**Files:** Modify `docs/superpowers/plans/2026-10-23-master-plan.md`, `AGENTS.md`, `docs/superpowers/specs/2026-10-24-agy-hardening-design.md`.

- [x] **Step 1: Full verification.** Backend `cd backend && .venv/bin/python -m pytest`; frontend `npm test`, `npm run lint`, `npm run build`. Expected: all PASS. Record the new test counts.
- [x] **Step 2: Master plan.** In the H1 section mark H1b done (field check pending) and H1 as a whole done. Keep it short. Set the spec's `Status` line to `Built (H1a, H1b)`.
- [x] **Step 3: AGENTS.md.** "Where the plan stands": H1b joins Done (H1 complete) with the new test counts; Next becomes M2b. In "agy facts" replace "Stop is noticed only between chunks, so a running chunk finishes first" with: a Stop writes the status, then kills the job's agy process tree at once, and the worker ends the chunk quietly. In "Known limits" replace "Open agy follow-ups are listed under H1 in the master plan." with: the cause of the two chunks that stalled to the timeout in G1 was never found; the ladder rescues them.
- [x] **Step 4: Commit** `docs: H1b in the master plan and AGENTS.md`.
- [x] **Step 5: Field check. The owner does this, not the agent: do not run it; stop and report instead.** It needs the desktop-started server and a signed-in agy. After a restart: discard the translation of about 16 lines of one file (`PATCH /lines/{id}` with `{translation:""}`, see `AGENTS.md`), draft that file from the Run screen, and click Stop while the first chunk is running. Expect: the job is `cancelled` within a few seconds, not after the chunk; the log ends `Stopped. Finished lines are kept; nothing was accepted.`; no `failed` or `retry` event after the Stop; no `agy` process left on the box (Task Manager, Details tab: `agy.exe` and its children). Then draft the file again to restore the lines. Optional: the same with Pause first, then Stop. Report what the log showed; do not merge before it passes.
