# H1a Failure Ladder Implementation Plan

> **For the agent running this plan:** read `AGENTS.md`, then the spec below, then this plan. Do the tasks in order and tick the checkboxes (`- [ ]`) as you go. A task is done only when its tests pass and its commit is made; do not start the next task before that. Do not push or merge, and do not start H1b. After Task 8 step 4, stop and report to the owner.

**Goal:** A failed or blocked agy chunk is retried, given less context, or split until its lines translate or each remaining line has a recorded reason; the Run log shows every step.

**Architecture:** `AgyRunner` classifies its errors with a `reason` and keeps agy's text in `detail`. The pipeline's per-chunk step (`_translate`) becomes a recursive per-piece solver (`_solve`) that acts on the reason. Pure parts (line description, splitting, context steps, run-wide streaks) live in a new `ladder.py`. One small frontend change shows the long text in the Verbose view.

**Tech Stack:** Python 3.12 (pytest, SQLAlchemy), React + Vitest.

**Spec:** `docs/superpowers/specs/2026-10-24-agy-hardening-design.md`, sections 2.1 to 2.4. Stop-kills, process tracking and the 409 test (2.5 to 2.7) are the separate H1b plan; do not start them here.

## Global Constraints

- Work on a new branch `h1a-failure-ladder` made from `main` (the spec and this plan are already committed there). Commit messages `<type>: <description>` (feat, fix, refactor, test, docs). Do not commit `tools/VNTextPatch/names.xml`.
- Tests first: write the failing test, watch it fail, then implement.
- API runners are unchanged: an error with no `reason` fails the chunk exactly as today (`Runner error: ...`, no retry, no split).
- A runner must never overwrite a line a human reviewed or approved; `_save`'s `_writable` check stays the only gate.
- Job log entries stay short (the error cut at 300 characters); the long text goes only in `JobEvent.data["detail"]`, cut to 2,000 characters, with the prompt's own text replaced by `<prompt>`.
- Every subprocess gets an argument list, never a shell. Never store or log an access token or API key.
- Frontend: no cards, gradients or shadows; no emoji; no all-caps labels; IBM Plex Sans (monospace only in tag chips and the message window).

## Review Focus

Spec-implied cases no obvious test covers, most likely first. Each has its test in the task named.

1. A job paused while a ladder step is running waits before the next call, like it does between chunks (Task 4).
2. A person reviews a line in the second half of a split while the first half is failing; that line keeps the person's text (Task 4).
3. Several workers failing at the same moment trip the run-wide halt once, and the first error names it (Task 6).
4. A real translation that contains the refusal phrase is not treated as a blocked prompt (Task 2).
5. A 2,000-character `detail` never reaches the job log and never carries the prompt (Tasks 2 and 3).

## File Structure

- Modify `backend/app/translation/runners.py`: `RunnerError.reason/detail`, `ChunkRequest.prompt_chars`.
- Modify `backend/app/translation/agy_runner.py`: reasons, blocked detection, `detail`.
- Create `backend/app/translation/ladder.py`: `describe_lines`, `split`, `Step`, `BLOCKED_STEPS`, `Streaks`, the two limits.
- Modify `backend/app/translation/chunker.py`: `with_history`.
- Modify `backend/app/translation/pipeline.py`: `Failure`, `_call`, `_note`, `_finish`, `_solve`, `_translate`, `_Run.streaks`, outcome `failed`.
- Modify `frontend/src/components/run/ActivityLog.tsx`: Verbose-only `detail`.
- Tests: `backend/tests/translation/{test_runners,test_agy_runner,test_ladder,test_prompt_chunker,test_pipeline}.py`, `backend/tests/fakes.py`, `frontend/src/components/run/ActivityLog.test.tsx`.

Commands: backend `cd backend && .venv/bin/python -m pytest <path> -v` (Windows: `backend\.venv\Scripts\python`); frontend `cd frontend && npx vitest run <path>`. In a fresh checkout run the dev setup from `AGENTS.md` first.

---

### Task 1: Runner errors carry a reason and a detail

**Files:** Modify `backend/app/translation/runners.py`; Test `backend/tests/translation/test_runners.py`.

**Produces:** `Reason = Literal["failed", "timeout", "too_long", "blocked"]`; `RunnerError(message: str = "", *, reason: Reason | None = None, detail: str | None = None)` with attributes `.reason`, `.detail`; `ChunkRequest.prompt_chars -> int` (`len(system) + 2 + len(user)`, what the agy 30,000 cap measures). `InvalidReply` and every existing `RunnerError("text")` call keep working.

- [x] **Step 1: Write the failing tests** `test_runner_error_defaults_to_no_reason` (`RunnerError("x")`: `str == "x"`, `.reason is None`, `.detail is None`), `test_runner_error_keeps_reason_and_detail` (`RunnerError("x", reason="blocked", detail="raw")`), `test_invalid_reply_is_still_a_runner_error_without_a_reason`, `test_prompt_chars_counts_the_joined_prompt` (`ChunkRequest("ab", "cde", (1,)).prompt_chars == 7`).
- [x] **Step 2: Run** `tests/translation/test_runners.py`. Expected: the four new tests FAIL.
- [x] **Step 3: Implement** as in Produces. `RunnerError.__init__` calls `super().__init__(message)`.
- [x] **Step 4: Run** the file, then the whole backend suite. Expected: all PASS.
- [x] **Step 5: Commit** `feat: runner errors carry a reason and a detail`.

### Task 2: AgyRunner classifies its failures

**Files:** Modify `backend/app/translation/agy_runner.py`; Test `backend/tests/translation/test_agy_runner.py` (reuse its `agy` fixture, `FakeProc`, `envelope`, `runner(...)`).

**Consumes:** Task 1's `RunnerError(reason=, detail=)`.
**Produces:** constants `BLOCKED = "the prompt could not be submitted"`, `BLOCKED_MESSAGE = "blocked by agy's prompt filter"`, `DETAIL_MAX = 2_000`. `_error(what, text, prompt, reason)` keeps its 300-character message and adds `detail` (same text, prompt replaced by `<prompt>`, cut to `DETAIL_MAX`, `None` when empty).

Behaviour, by case:

| Case | reason | message / detail |
|---|---|---|
| hard kill (`TimeoutExpired`) | `timeout` | message as today |
| non-zero exit, no JSON envelope, `status` not SUCCESS, empty response | `failed`, but `timeout` when `finished - started >= timeout_s` | message as today; detail is agy's text |
| command line too long (both checks) | `too_long` | message `TOO_LONG` |
| path missing, program cannot start | none | as today |
| SUCCESS, no usable entry, response contains `BLOCKED` (compared lower-case) | `blocked` | message `BLOCKED_MESSAGE`, detail agy's full text |
| SUCCESS, no usable entry, anything else (prose, truncated JSON) | `failed` | message `agy reply had no usable entry: <text cut 300>`, detail the reply |
| SUCCESS, some usable entries | no error | a normal `RunnerResult`, as today |

The blocked check applies only when no entry parsed, so a real translation that contains the phrase is never blocked.

- [x] **Step 1: Write failing tests**, all through the `agy` fixture:
  - `test_a_hard_kill_has_the_timeout_reason`; `test_failures_have_the_failed_reason` (parametrize the four existing failure fakes; `.reason == "failed"`, `.detail` set, `PROMPT not in detail`); `test_a_failure_at_the_timeout_counts_as_a_timeout` (`runner(timeout_s=600, clock=iter([0.0, 600.0]).__next__)`, exit-code-1 fake, `.reason == "timeout"`); `test_a_failure_just_under_the_timeout_stays_failed` (`[0.0, 599.0]`).
  - `test_too_long_prompts_have_the_too_long_reason` (character check and command-line check); `test_a_missing_path_or_a_program_that_cannot_start_has_no_reason`.
  - `test_a_blocked_prompt_is_recognised`: response `"The prompt could not be submitted. The prompt contains sensitive words that violate Google's Generative AI Prohibited Use policy"` with zero usage; assert `.reason == "blocked"`, `str(error) == BLOCKED_MESSAGE`, `"sensitive words" in error.detail`.
  - `test_a_translation_containing_the_refusal_phrase_is_not_blocked` (Review Focus 4): response `{"1": "The prompt could not be submitted.", "2": "Bye"}` returns both replies.
  - `test_a_reply_with_no_usable_entry_is_a_failed_error_with_the_raw_text` (replaces `test_an_unparseable_reply_has_no_replies_but_keeps_the_usage`): `"I cannot help with that."` gives `.reason == "failed"`, message starts `agy reply had no usable entry`, `.detail == "I cannot help with that."`.
  - `test_detail_is_cut_to_2000_and_hides_the_prompt` (Review Focus 5): stderr `f"{PROMPT} {'x' * 5000}"`, exit 1; `len(detail) == 2000`, `PROMPT not in detail`, `len(str(error)) < 350`.
- [x] **Step 2: Run** the file. Expected: the new tests FAIL.
- [x] **Step 3: Implement** in `agy_runner.py`. `translate` computes the reason from the elapsed time it already measures (no extra clock reads, since tests feed `iter([...])` clocks two values). Remove the `except InvalidReply: replies = {}` swallow: an empty `replies` after parsing goes to the two rows above.
- [x] **Step 4: Run** the file and the whole backend suite. Expected: PASS (the speaker-naming tests use `FakeRunner` and are unaffected).
- [x] **Step 5: Commit** `feat: agy runner classifies failures and keeps agy's text`.

### Task 3: Per-piece missing-id retry, prompt length and `detail` in the pipeline

Refactors `_translate` into the solver shape the ladder needs, without any ladder behaviour yet.

**Files:** Create `backend/app/translation/ladder.py`, `backend/tests/translation/test_ladder.py`; Modify `backend/app/translation/pipeline.py`; Test `backend/tests/translation/test_pipeline.py`.

**Produces:**
- `ladder.describe_lines(ids: Sequence[int]) -> str`: 1 id `"line #5"`; 2 or 3 ids `"lines #5, #9"`; more `"30 lines, #101 to #130"`.
- `pipeline.Failure(NamedTuple)`: `line_ids: list[int]`, `error: str`, `detail: str | None = None`. Replace both tuple constructions in `_chunk` and `_translate`, and the `for line_ids, error in failures` unpacking in `_save`.
- `_call(db: Session, run: _Run, job: Job, request: ChunkRequest) -> RunnerResult` (builds `_retry_hook` and calls `run.runner.translate`).
- `_note(db, run, ids: list[int], text: str, request: ChunkRequest, reason: str, attempt: int) -> None`: records and commits a `retry` event, message `f"{text}, prompt {request.prompt_chars:,} characters"`, `line_ids=ids`, data `{"attempt": attempt, "wait": 0, "reason": reason, "prompt_chars": request.prompt_chars}`.
- `_failure(piece: list[Line], error: RunnerError) -> Failure`: `Failure([ids], f"Runner error: {error}", error.detail)`.
- `_finish(db, run, job, project, config, piece, result) -> tuple[list[RunnerResult], list[Failure]]`: if ids are missing from `result.replies`, one retry of those lines as their own request (`_request(db, project, sent, build_context(db, sent, config))`) with a `_note` before it (text `f"{run.runner.name} left {describe_lines(ids)} out of its reply. Retrying them alone"`, reason `"missing ids"`, attempt 1); a `RunnerError` on that retry gives `_failure(sent, e)`; ids still missing give `Failure(missing, MISSING_ERROR)`.
- `_solve(db, run, job, project, config, piece, context, request)`: for now `_finish(..., _call(...))`, errors fail the piece with `_failure(piece, e)`. `_translate(db, run, job, project, chunk, context, config, request)` calls it.
- `_announce` takes the built `request`; its `context` event message becomes `f"Context: {h} lines before, {p} after, style guide {style_guide}, prompt {n:,} characters"` with data `{"prompt_chars": n}`. `_chunk` builds the request before announcing.
- `_save` writes `data={"note": error}` plus `"detail": detail` when present; the job log entry stays `{"line_ids", "error"}`.

- [x] **Step 1: Write failing tests.** `test_ladder.py`: `test_describe_lines` (the three shapes above). `test_pipeline.py`:
  - `test_the_context_event_states_the_prompt_length`: the `context` event's message ends `f"prompt {runner.requests[0].prompt_chars:,} characters"` and `data["prompt_chars"]` equals it.
  - `test_the_missing_id_retry_is_logged_as_a_retry_event`: `FakeRunner(drop={lines[3].id})`; one `retry` event with `line_ids == [lines[3].id]`, message starting `fake left line #` and ending `characters`, `data["reason"] == "missing ids"`; `_stats(db, job_id)["retries"] == 1` (`from app.api.jobs import _stats`).
  - `test_a_failure_keeps_its_detail_in_the_event_not_the_job_log` (Review Focus 5): a runner raising `RunnerError("short", detail="d" * 2000)` (no reason): the `failed` event has `data["detail"] == "d" * 2000`; `job.log[0]["error"] == "Runner error: short"` and `"detail" not in job.log[0]`.
- [x] **Step 2: Run** both files. Expected: new tests FAIL; existing ones still pass.
- [x] **Step 3: Implement** the Produces list. Existing tests that assert event kinds for flows with dropped ids may now see the extra `retry` event: update them to the new, intended sequence.
- [x] **Step 4: Run** `test_ladder.py`, `test_pipeline.py`, then the whole suite. Expected: PASS.
- [x] **Step 5: Commit** `refactor: per-piece solver, prompt length and error detail in the run log`.

### Task 4: Retry, split and stop-between-steps for `failed`, `timeout` and `too_long`

**Files:** Modify `ladder.py`, `pipeline.py`, `backend/tests/fakes.py`; Test `test_ladder.py`, `test_pipeline.py`.

**Consumes:** Tasks 1 and 3.
**Produces:**
- `ladder.split(piece: list[Line]) -> tuple[list[Line], list[Line]]`: halves at `len(piece) // 2`; callers never pass fewer than 2.
- `class _Stopped(Exception)` in `pipeline.py`. `_call` re-reads the job after a `RunnerError` (`db.refresh(job)`); `job.status == "cancelled"` raises `_Stopped`, otherwise it re-raises the error. `_translate` catches `_Stopped` and returns `([], [])`: no failure entry, nothing saved for that chunk.
- `tests/fakes.py` `FlakyRunner(FakeRunner)`: `FlakyRunner(fail: Callable[[ChunkRequest, int], str | None], **kw)`. For each chunk call (not the speaker-naming call), `fail(req, call_number)` (1-based) returning a reason raises `RunnerError(f"boom {call_number}", reason=reason, detail="raw text")` after recording the request; `None` answers like `FakeRunner`.

Algorithm for `_solve` (the part the signatures do not fix):

```
try: return _finish(..., _call(...request))
except RunnerError as first: error = first
if error.reason is None: return [], [_failure(piece, error)]      # API runners, config errors
plan = 1 retry of `request` for "failed"; none for "timeout"/"too_long"   # blocked comes in Task 5
for each planned retry:
    if streaks halted: give up the piece (Task 6)
    if not _proceed(db, job, run): raise _Stopped                # waits out a pause
    _note(... f"{runner} failed ({str(error)[:120]}). Retrying {describe} unchanged", request, error.reason, attempt)
    try: return _finish(..., _call(...request))
    except RunnerError as e:
        error = e
        if e.reason is None: return [], [_failure(piece, e)]
        if e.reason in ("timeout", "too_long"): break
if len(piece) == 1: return [], [_failure(piece, error)]
for part in split(piece):                                        # in order
    if not _proceed(...): raise _Stopped
    ctx = build_context(db, part, config); req = _request(db, project, part, ctx)
    _note(... f"Splitting {describe(piece)} after {str(error)[:120]}: sending {describe(part)}", req, "split", 1)
    r, f = _solve(db, run, job, project, config, part, ctx, req)  # each part gets its own full ladder
    accumulate
```

- [ ] **Step 1: Write failing tests** (all via `run_job(ctx, job_id, FlakyRunner(...), chunk_size=...)` on `ctx_with_lines`, which has 6 translatable lines):
  - `test_a_failed_call_is_retried_once_unchanged`: fail only call 1 with `"failed"`; `runner.requests[0] == runner.requests[1]`; all 6 lines drafted; one `retry` event whose message contains `Retrying 6 lines` and `unchanged`; `job.log == []`.
  - `test_a_chunk_that_keeps_failing_is_split_to_single_lines`: fail whenever `len(req.line_ids) > 1`, reason `"failed"`; every line drafted; request sizes seen include 6, 3, 1; `job.status == "done"`.
  - `test_a_timeout_splits_without_a_retry`: fail call 1 with `"timeout"`; `requests[1].line_ids` is the first 3 ids (no repeat of the full chunk).
  - `test_a_too_long_prompt_splits_at_once` (same shape, reason `"too_long"`).
  - `test_a_line_that_fails_alone_is_given_up_with_its_reason`: fail only the request whose `line_ids == (lines[3].id,)`, always `"failed"`; that line stays `untranslated`; `job.log == [{"line_ids": [lines[3].id], "error": "Runner error: boom N"}]`; its `failed` event has `data["detail"] == "raw text"`; the other 5 are drafted; job `done_with_errors`.
  - `test_an_error_with_no_reason_fails_the_chunk_as_before`: the existing `FailsFirst` pattern keeps passing; add an assertion that no `retry` event and exactly one request exist.
  - `test_a_stop_during_a_step_ends_the_chunk_quietly`: the runner sets the job to `cancelled` inside call 1 and raises reason `"failed"`; no second request, no `failed` event, `job.log == []`, lines untouched, `chunks_done == 1`.
  - `test_a_pause_during_a_step_waits_before_the_next_call` (Review Focus 1): the runner sets the job `paused` inside call 1 and raises `"failed"`; a fake `sleep` sets it back to `running`; events contain `Paused` then `Resumed` before the retry's request, and all lines draft.
  - `test_a_line_reviewed_during_a_split_keeps_the_persons_text` (Review Focus 2): call 1 fails `"timeout"`; while the second half is called the runner sets `lines[5]` to `reviewed` with `"Mine"`; afterwards its translation is `"Mine"` with no `Revision` or `AiResponse` for it.
  - `test_split_halves_in_order`, `test_split_of_two_gives_two_singles` in `test_ladder.py`.
- [ ] **Step 2: Run** both files. Expected: new tests FAIL.
- [ ] **Step 3: Implement** per Produces and the algorithm. `_solve` keeps each part's context from `build_context(db, part, config)`; pieces are saved with the chunk, so a later part's history shows earlier parts' source without their new translations (spec 2.1).
- [ ] **Step 4: Run** both files and the suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat: retry and split a failed agy chunk`.

### Task 5: Blocked prompts take the context steps

**Files:** Modify `ladder.py`, `chunker.py`, `pipeline.py`; Test `test_ladder.py`, `test_prompt_chunker.py`, `test_pipeline.py`.

**Produces:**
- `chunker.with_history(context: ChunkContext, lines: int | None) -> ChunkContext`: `None` keeps the history; `0` empties it; `n` keeps the last `n` lines (take care: `history[-0:]` is the whole list).
- `ladder.Step` (frozen: `label: str`, `history: int | None`, `characters: bool`) and `BLOCKED_STEPS = (Step("4 lines of history", 4, True), Step("no history", 0, True), Step("no history and no characters block", 0, False))`. The steps are cumulative.
- `_request(db, project, chunk, context, *, characters: bool = True)`: with `False` the `characters` value is `names.EMPTY` (`"(none)"`); the glossary stays.
- In `_solve`, reason `"blocked"` uses `BLOCKED_STEPS` as its plan: each step builds its request from `with_history(context, step.history)` and `characters=step.characters`, with note text `f"{runner} blocked the prompt. Retrying {describe} with {step.label}"` and reason `"blocked"`. After the last step fails, split as in Task 4 (each half restarts at full context). A piece that is one line and still blocked gives `Failure([id], "Runner error: blocked by agy's prompt filter", detail)`.

- [ ] **Step 1: Write failing tests.** `test_prompt_chunker.py`: `test_with_history_keeps_the_last_lines` (10 history lines: `4` gives ids of the last 4 in order, `0` gives `[]`, `None` gives all 10, the other fields unchanged, the input unchanged). `test_pipeline.py` with `FlakyRunner`:
  - `test_a_blocked_prompt_is_never_sent_unchanged`: fail call 1 `"blocked"`; `requests[1] != requests[0]`; one `retry` event with `data["reason"] == "blocked"` and message containing `with 4 lines of history`; lines drafted.
  - `test_blocked_steps_run_in_order_then_split`: fail every call with more than 1 line; the `retry` messages for the first piece contain, in order, `with 4 lines of history`, `with no history`, `with no history and no characters block`, then a `Splitting` message; every line ends drafted.
  - `test_the_characters_block_is_dropped_in_the_last_step`: seed a character as `test_a_draft_request_carries_the_characters_and_glossary` does; `- 凛 → Rin` is in `requests[0].user` and absent from the third retry's request, while the glossary line stays.
  - `test_the_no_history_step_sends_no_history`: with `chunk_size=3`, a source line of chunk 1 appears in chunk 2's first request and not in its `no history` step's request.
  - `test_a_line_blocked_to_the_end_reaches_needs_you`: fail every request containing `lines[3].id` as `"blocked"`; that line stays `untranslated`; `job.log` error `Runner error: blocked by agy's prompt filter`; its `failed` event `data["detail"] == "raw text"`; `needs_you_filter(db)` (`from app.queries import needs_you_filter`) selects it.
  - `test_lines_translated_with_less_context_are_named_in_the_retry_event`: the `retry` event's `line_ids` equals the piece's ids.
- [ ] **Step 2: Run** the three files. Expected: new tests FAIL.
- [ ] **Step 3: Implement** per Produces.
- [ ] **Step 4: Run** the three files and the suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat: retry a blocked prompt with less context`.

### Task 6: Run-wide streaks stop a run that cannot succeed

**Files:** Modify `ladder.py`, `pipeline.py`; Test `test_ladder.py`, `test_pipeline.py`.

**Produces:**
- `ladder.FAILED_LIMIT = 15`, `ladder.BLOCKED_LIMIT = 30`, read as module attributes at call time so tests can lower them.
- `ladder.Streaks` (thread-safe, one lock): `reply()` resets both counts; `failed(error: str)` adds one to the failed count and, on reaching `FAILED_LIMIT`, sets `message = f"agy keeps failing: {error}"`; `blocked(text: str)` zeroes the failed count, adds one to the blocked count and, on reaching `BLOCKED_LIMIT`, sets `message = f"agy blocks every prompt: {text}"`. Both set `halted: threading.Event`; the first message is kept.
- `_Run.streaks: Streaks = field(default_factory=Streaks)`. `_call` counts: after a non-stop `RunnerError`, reason `failed` or `timeout` calls `streaks.failed(str(e)[:200])`, reason `blocked` calls `streaks.blocked((e.detail or str(e))[:200])`; a result with non-empty `replies` calls `streaks.reply()`.
- `_proceed` also returns `False` once `run.streaks.halted` is set, so no new chunk starts. In `_solve`, before each further call (retry, step, part), a halted run gives up the rest of the piece: `Failure(ids, f"Run stopped: {message}")`, no call.
- Outcome `"failed"`: `_run` returns it when halted (job not cancelled), after recording a `failed` event `f"Run stopped: {message}"` (`data={"note": ...}`) and a job log entry `{"line_ids": [], "error": ...}`. `run_job` finishes the job as `failed`. `run_pipeline` skips `accept_clean` for `failed`, recording `info` `"The run stopped early. Finished lines are kept; nothing was accepted."`.

- [ ] **Step 1: Write failing tests.** `test_ladder.py`: `test_a_reply_resets_both_streaks`, `test_failed_calls_halt_at_the_limit_with_the_last_error` (monkeypatch `FAILED_LIMIT = 3`), `test_a_blocked_call_resets_the_failed_streak`, `test_blocked_calls_halt_at_their_own_limit` (`BLOCKED_LIMIT = 3`; message starts `agy blocks every prompt:`), `test_the_first_halt_message_is_kept`, `test_threads_failing_together_halt_once` (Review Focus 3: 4 threads call `failed("x")` 10 times each with `FAILED_LIMIT = 15`; `halted.is_set()` and `message == "agy keeps failing: x"`). `test_pipeline.py` (monkeypatch the limit to 3, `FlakyRunner` always failing `"failed"`, `chunk_size=2`, via `run_pipeline`):
  - `test_a_run_that_keeps_failing_stops_as_failed`: `job.status == "failed"`; chunk 3 never announced (no `chunk_sent` for it); the lines of the stopped chunk have failure entries starting `Run stopped: agy keeps failing: boom`; a `failed` event `Run stopped: agy keeps failing`; the lines are in `needs_you_filter`.
  - `test_a_stopped_run_accepts_nothing_and_keeps_finished_lines`: a runner that succeeds for chunk 1 then fails; chunk 1's lines stay `drafted`, not `accepted`; `summary` has no `accepted`.
  - `test_a_blocked_run_stops_at_the_blocked_limit` (`BLOCKED_LIMIT = 4`, always `"blocked"`): `failed` event starts `Run stopped: agy blocks every prompt`.
  - `test_a_run_that_recovers_is_not_halted`: failures interleaved with successes never reach the limit; `job.status == "done"`.
- [ ] **Step 2: Run** both files. Expected: new tests FAIL.
- [ ] **Step 3: Implement** per Produces. `Outcome` gains `"failed"`; check `frontend/src` still handles a `failed` job (it already does for crashes; no change expected).
- [ ] **Step 4: Run** both files and the suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat: stop a run that keeps failing or keeps being blocked`.

### Task 7: The Verbose log shows the long failure text

**Files:** Modify `frontend/src/components/run/ActivityLog.tsx`; Test `frontend/src/components/run/ActivityLog.test.tsx` (use the `ev` factory).

**Produces:** a `Detail` component rendered by `Row` under a `failed` event whose `data.detail` is a string, only when the log view is `verbose`; `Row` receives `view`. Style as `Note` (left rule in the stage colour, `ml-36`, `pl-3`) with `whitespace-pre-wrap break-words text-muted`; no monospace, no cards.

- [ ] **Step 1: Write failing tests:** `verbose view shows the detail under a failed event` (render with `view="verbose"`, event `ev({ kind: 'failed', decision: true, message: 'Lines #3 failed: x', data: { note: 'x', detail: 'agy said: no' } })`, `getByText('agy said: no')`); `decisions view hides the detail` (same event, `queryByText` is null while the `note` still shows); `a failed event without a detail renders as before`; `detail on another kind of event is not shown` (kind `retry`, verbose view).
- [ ] **Step 2: Run** `npx vitest run src/components/run/ActivityLog.test.tsx`. Expected: the first test FAILS.
- [ ] **Step 3: Implement** `Detail` and the `view` prop (keep `memo`; the existing "renders only the new row" test must still pass).
- [ ] **Step 4: Run** the file, then `npm test`, `npm run lint`, `npm run build`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: show the long failure text in the Verbose log`.

### Task 8: Docs and the field check

**Files:** Modify `docs/superpowers/plans/2026-10-23-master-plan.md`, `AGENTS.md`.

- [ ] **Step 1: Full verification.** Backend `cd backend && .venv/bin/python -m pytest`; frontend `npm test`, `npm run lint`, `npm run build`. Expected: all PASS. Record the new test counts.
- [ ] **Step 2: Master plan.** In the H1 section state the split: H1a (this plan: the three items added after G1 plus prompt length and the `ActivityLog` text) and H1b (Stop kills the call, process tracking, the 409 test), with H1a's status. Keep it short.
- [ ] **Step 3: AGENTS.md.** In "Where the plan stands": H1a joins Done with the new test counts; Next becomes H1b, then M2b; the agy-facts line stays (Stop behaviour changes only in H1b).
- [ ] **Step 4: Commit** `docs: H1a in the master plan and AGENTS.md`.
- [ ] **Step 5: Field check. The owner does this, not the agent: do not run it; stop and report instead.** It needs the desktop-started server and a signed-in agy. After a restart: (a) set `agy-gemini` `timeout_s` to 20 and draft one file: expect `retry` events saying `Splitting`, lines drafted, a `failed` event with agy's text under it in Verbose; (b) restore `timeout_s` to 300; (c) optional, only if you are willing to edit the style guide for a moment: re-run the file of #3399 (the chunk G1 had blocked) with the fiction-context note taken out, and expect `blocked the prompt` steps, or a `failed` line carrying the blocked text; then put the note back. Report what the log showed; do not merge before (a) passes.
