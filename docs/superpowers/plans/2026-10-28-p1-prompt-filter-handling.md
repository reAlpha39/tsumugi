# P1 Prompt-filter handling Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Every subagent runs on sonnet (owner's rule).

**Goal:** Escalate gets two more blocked-prompt steps below its 10 and 3 floor, and a line blocked at every step is marked "Blocked by prompt filter" once instead of failing as a `Runner error` every run.

**Architecture:** The steps live in `ESCALATE_STEPS` (`translation/escalate.py`); a history value under the floor asks for an exact window. A step can carry an "answered with" sentence that `_solve` passes to the save through `Reply.extra`. A single-line blocked failure becomes `Failure(..., blocked=True)`; Escalate's save turns it into a `blocked` `AiResponse` plus a flag with `kind` `blocked` (`translation/escalate_apply.py`) instead of a `job.log` entry. The existing "already answered" selection rule stops the re-ask; Needs you and History get one label each.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, SQLite, pytest; React, TypeScript, vitest.

**Spec:** `docs/superpowers/specs/2026-10-28-prompt-filter-handling-design.md`

## Global Constraints

- Escalate only. `BLOCKED_STEPS` in `translation/ladder.py` (the other stages' ladder) must not change.
- New step labels, verbatim: `3 lines before and 0 after`, `no context and no characters block`.
- Answered-with sentences, verbatim: `(Answered with 3 lines before and 0 after.)`, `(Answered with no context.)`, appended to the saved note after one space.
- Blocked note, verbatim: `agy's prompt filter refused every prompt for this line, down to no context. Shorten or reword it by hand, add a glossary entry for the term that trips the filter, or approve it.`
- Blocked event message, verbatim: `Blocked #<id>: agy's prompt filter refused every window`.
- Needs you label `Blocked by prompt filter`, reason group key `blocked`, placed right after `flag`. History title `Blocked by prompt filter`.
- Summary line: `Escalate: 5 lines, 1 kept, 3 rewritten, 0 flagged, 1 blocked`; `flagged` never counts blocked lines.
- The run-wide blocked streak (`Streaks`, `BLOCKED_LIMIT` 30) is unchanged; a blocked mark does not reset it.
- Tests first (RED, GREEN). Commits `<type>: <description>`. No new dependencies.
- Commands: `cd backend && .venv/bin/python -m pytest`; `cd frontend && npm test`, `npm run build`, `npm run lint`.

## Review Focus

1. A person edits or approves the line while its six blocked calls are out: nothing is written (no `blocked` row, no flag). Test in Task 4.
2. agy blocks every prompt (an account problem): the streak still halts the run (`failed`); about five lines are marked and the next one gets "Run stopped", not a mark. Test in Task 4.
3. A blocked line that already holds a review flag keeps it; a second blocked result leaves one blocked flag, not two. Tests in Task 3.
4. The blocked flag never reaches the runner when the line is asked again. Test in Task 3.
5. The first line of a file (no lines before it) answered on the first request gets no answered-with sentence: the sentence comes from the step, never from the window size. Test in Task 2.

---

### Task 1: Two more Escalate steps with exact windows

**Files:**
- Modify: `backend/app/translation/escalate.py` (`ESCALATE_STEPS`, `window_caps`)
- Test: `backend/tests/translation/test_escalate_request.py`, `backend/tests/translation/test_pipeline_escalate.py`

**Interfaces:**
- Produces: `ESCALATE_STEPS` with five steps; `window_caps(history_lines)` returns `(history_lines, 0)` for a value under `ESCALATE_MIN_BEFORE` (10), today's result otherwise.

- [ ] **Step 1: Update the failing tests**

In `test_escalate_request.py`, `test_steps` expects two more entries after the three: `Step("3 lines before and 0 after", 3, True)` and `Step("no context and no characters block", 0, False)` (Task 2 adds a field to these two; write them without it here). `test_window_caps` parameters become `(None, (150, 50)), (50, (50, 16)), (10, (10, 3)), (300, (300, 50)), (4, (4, 0)), (3, (3, 0)), (0, (0, 0))`. Add `test_a_step_window_under_the_floor_is_never_trimmed`: with a style guide large enough that the 10 and 3 window would be trimmed, `build_escalate_request(..., history_lines=3)` has `window == (3, 0)` and `history_lines=0, characters=False` has `window == (0, 0)` and no characters block.

In `test_pipeline_escalate.py`, add `test_a_blocked_prompt_walks_down_to_no_context`: `_wide_file(ctx)`, `FakeEscalateRunner(fail=lambda req, n: "blocked" if n <= 5 else None)`; the run is `"done"`; `[req.window for req in runner.requests] == [(50, 49), (50, 16), (10, 3), (10, 3), (3, 0), (0, 0)]`; the glossary/characters marker the existing test checks is in request 4 and not in request 5; five `retry` events whose messages start with `fake-escalate blocked the prompt. Retrying line #<target> with <label>` for the five labels in order. Rename `test_a_blocked_prompt_walks_the_escalate_steps_and_never_goes_below_ten_and_three` to `test_a_blocked_prompt_answered_on_the_third_step_stays_at_ten_and_three` (its assertions stand).

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_escalate_request.py tests/translation/test_pipeline_escalate.py -q`
Expected: `test_steps`, the new `test_window_caps` cases and the two new tests fail.

- [ ] **Step 3: Implement**

Add the two steps to `ESCALATE_STEPS`. In `window_caps`, a `history_lines` under `ESCALATE_MIN_BEFORE` returns `(history_lines, 0)`; update its docstring. The trim loop in `build_escalate_request` already keeps `min(len(history), ESCALATE_MIN_BEFORE)` lines, which is every line of a window under the floor, so it needs no change; confirm with the new test.

- [ ] **Step 4: Run the backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

`git commit -m "feat: two more Escalate steps below the 10 and 3 floor"`

---

### Task 2: An answer from a new step says so in its note

**Files:**
- Modify: `backend/app/translation/ladder.py` (`Step`), `backend/app/translation/escalate.py` (`ESCALATE_STEPS`), `backend/app/translation/pipeline.py` (`_solve`), `backend/app/translation/escalate_apply.py` (`apply_escalate`)
- Test: `backend/tests/translation/test_escalate_apply.py`, `backend/tests/translation/test_pipeline_escalate.py`, `backend/tests/translation/test_escalate_request.py`

**Interfaces:**
- Consumes: `ESCALATE_STEPS` from Task 1.
- Produces: `Step.answered_with: str | None = None`; key `"answered_with"` in `Reply.extra`, read by `apply_escalate`.

- [ ] **Step 1: Write the failing tests**

`test_escalate_request.py::test_steps`: the fourth step is `Step("3 lines before and 0 after", 3, True, "(Answered with 3 lines before and 0 after.)")`, the fifth `Step("no context and no characters block", 0, False, "(Answered with no context.)")`; the first three have `answered_with is None`.

`test_escalate_apply.py`, parametrised over a keep with a note, a rewrite with a note, a flag with a note, a note-less keep, and a rewrite refused by QC: a `Reply` whose `extra` holds `"answered_with": "(Answered with no context.)"` saves an `AiResponse.note` (and, for the flag outcomes, the flag's note) that ends with `" (Answered with no context.)"`, and a note-less keep is still saved as a flag (`NO_REASON_KEEP` followed by the sentence). The same replies without the key save exactly today's notes.

`test_pipeline_escalate.py::test_an_answer_on_a_new_step_says_so`: `fail=lambda req, n: "blocked" if n <= 4 else None` with a reply that keeps with note `"fine"`; the line's escalate `AiResponse.note == "fine (Answered with 3 lines before and 0 after.)"`. `test_an_answer_on_an_old_step_or_the_first_request_has_no_sentence`: blocked `n <= 3`, and separately a target that is the first line of its file answered on the first request; both notes equal the reply's note.

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_escalate_request.py tests/translation/test_escalate_apply.py tests/translation/test_pipeline_escalate.py -q`
Expected: the new and changed tests fail.

- [ ] **Step 3: Implement**

`Step` gains `answered_with: str | None = None` (frozen dataclass; `BLOCKED_STEPS` is untouched). In `_solve`'s blocked loop, when a step's call returns, and `step.answered_with` is set, replace each reply in the `RunnerResult` with one whose `extra` adds `"answered_with"` (`dataclasses.replace`, no mutation) before passing it to `_finish`. In `apply_escalate`, every note it saves (keep, rewrite, flag, the note-less flags, the refused-rewrite flag) gets `" " + answered_with` appended when the key is present; the note-less checks still look at `reply.note`, never at the sentence.

- [ ] **Step 4: Run the backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

`git commit -m "feat: an Escalate answer from a small step says which window it had"`

---

### Task 3: The blocked result and its flag

**Files:**
- Modify: `backend/app/translation/escalate_apply.py`, `backend/app/translation/escalate.py` (`build_escalate_request`)
- Test: `backend/tests/translation/test_escalate_apply.py`, `backend/tests/translation/test_escalate_request.py`

**Interfaces:**
- Produces: `BLOCKED_KIND = "blocked"` and `BLOCKED_NOTE` (the Global Constraints text) in `escalate_apply.py`; `EscalateOutcome.action` gains `"blocked"`; `apply_blocked(db: Session, line: Line, *, selected: str, author: str, job_id: int | None) -> EscalateOutcome | None`.

- [ ] **Step 1: Write the failing tests**

In `test_escalate_apply.py`:
- `test_apply_blocked_writes_a_blocked_answer_and_flag`: on a `drafted` line, returns `EscalateOutcome("blocked", BLOCKED_NOTE, selected, selected)`; one `AiResponse` (stage `escalate`, action `blocked`, note `BLOCKED_NOTE`, the author and job); the line's flags end with `{"stage": "escalate", "kind": "blocked", "author": ..., "note": BLOCKED_NOTE, "created_at": ...}`; translation, status and `qc_issues` unchanged.
- `test_apply_blocked_keeps_a_review_flag_and_replaces_an_older_blocked_flag`: a line holding a `review` flag and an older blocked flag ends with the review flag and exactly one blocked flag (the new one).
- `test_apply_blocked_writes_nothing_on_a_changed_line`: status `reviewed`, or a translation different from `selected`: returns `None`, no `AiResponse`, flags unchanged.

In `test_escalate_request.py`, `test_a_blocked_flag_is_never_sent`: a target holding a review flag and a blocked flag; the `flags` list in the request's `{{lines}}` JSON holds only the review flag.

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_escalate_apply.py tests/translation/test_escalate_request.py -q`
Expected: ImportError or failures on the new tests.

- [ ] **Step 3: Implement**

`apply_blocked` follows `apply_escalate`'s stale check and one-tick `now`, reuses `_record`, and builds the new flags list without mutating the old one. In `build_escalate_request`, the target's `flags` list skips entries whose `kind` is `BLOCKED_KIND` (import it from `escalate_apply`, or move the constant to `escalate.py` if the import would be circular).

- [ ] **Step 4: Run the backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

`git commit -m "feat: a blocked Escalate result with its own flag"`

---

### Task 4: The pipeline saves a blocked line instead of failing it

**Files:**
- Modify: `backend/app/translation/pipeline.py` (`Failure`, `_solve`, `_save`/`_save_escalate`, `_record_outcome`, `_record_stage_summary`)
- Test: `backend/tests/translation/test_pipeline_escalate.py`, plus the existing test file that covers `needs_review_filter` and `needs_polish_filter` (find it with `grep -rln needs_review_filter backend/tests`)

**Interfaces:**
- Consumes: `apply_blocked`, `BLOCKED_KIND`, `EscalateOutcome("blocked", ...)` from Task 3; the five steps from Task 1.
- Produces: `Failure.blocked: bool = False`.

- [ ] **Step 1: Write the failing tests**

In `test_pipeline_escalate.py`:
- `test_a_line_blocked_at_every_step_is_marked_once`: `fail=lambda req, n: "blocked"`; six requests; the run is `"done"` (not `done_with_errors`); `job.log == []`; one `AiResponse` with action `blocked`; a blocked flag on the line; one `flagged` event with message `Blocked #<id>: agy's prompt filter refused every window` and `data["note"] == BLOCKED_NOTE`; `summary["escalate"]` equals `{"selected": 1, "kept": 0, "rewrote": 0, "flagged": 0, "blocked": 1}`; an `info` event `Escalate: 1 line, 0 kept, 0 rewritten, 0 flagged, 1 blocked`.
- `test_a_blocked_line_is_not_asked_again_until_it_changes`: after that run, a second escalate job makes no runner call; after an `autofix` `Revision` is added to the line, a third job asks it again; a job with `options={"escalate_again": True}` asks it again too.
- `test_a_line_changed_while_its_blocked_calls_were_out_is_untouched`: reuse `_edit_while_out` so the edit lands during the calls; no `blocked` `AiResponse`, no blocked flag.
- `test_agy_blocking_everything_still_halts_the_run`: six flagged lines in one file (one worker, file order), every call blocked; the run is `"failed"`; the first five lines hold a blocked answer (30 blocked calls reach `BLOCKED_LIMIT` on the fifth line's last step) and the sixth holds none. Do not assert a `job.log` entry for the sixth: the worker may stop before sending it.
- Existing escalate summary assertions (for example in `test_rows_events_and_summary_for_keep_rewrite_flag_and_a_note_less_keep`) gain `"blocked": 0` and the `, 0 blocked` suffix.

In the filter test file: `test_a_blocked_escalate_answer_stands_in_for_no_review_or_polish`: a line with a `draft` revision and an escalate `AiResponse` with action `blocked` still matches `needs_review_filter` and `needs_polish_filter`.

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_pipeline_escalate.py -q` and the filter test file.
Expected: the new tests fail (the blocked line is in `job.log`, the summary has no `blocked`); the filter test may already pass, which pins today's behaviour.

- [ ] **Step 3: Implement**

`Failure` gains `blocked: bool = False`; `_solve`'s single-line blocked branch sets it. In `_save`, for the `escalate` stage only, take the blocked failures out before `_record_failures`, call `apply_blocked` for each line still in the chunk (selected text from the chunk, as `_save_escalate` does) and record the outcome with `_record_outcome`; other stages keep today's path. `_record_outcome` maps action `blocked` to event kind `flagged` with the Global Constraints message and the note. `_record_stage_summary` adds `blocked` for the escalate stage only, placed after `flagged` in both the dict and the message.

- [ ] **Step 4: Run the backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all pass. A failure in `test_a_crash_ends_a_worker_waiting_out_a_pause` is a known timing flake (AGENTS.md); rerun before blaming the change.

- [ ] **Step 5: Commit**

`git commit -m "feat: Escalate saves a line blocked at every step instead of failing it"`

---

### Task 5: Needs you and History show the blocked mark

**Files:**
- Modify: `backend/app/needs_reasons.py` (`REASON_GROUPS`), `backend/app/api/lines.py` (`_reasons`), `frontend/src/components/lines/historyModel.ts` (`ACTION_TITLES`)
- Test: `backend/tests/api/test_lines_api.py`, the existing `needs_reasons` test (find with `grep -rln REASON_GROUPS backend/tests`), `frontend/src/components/lines/historyModel.test.ts`

**Interfaces:**
- Consumes: `BLOCKED_KIND` from Task 3.

- [ ] **Step 1: Write the failing tests**

- `_reasons` gives a flag with `kind` `blocked` the label `Blocked by prompt filter`, and a plain escalate flag still `Flag`. Through the API: the Needs you list shows the line with that label and the reason counts hold `{"key": "blocked", "label": "Blocked by prompt filter", "count": 1}`.
- `REASON_GROUPS` has `("blocked", "Blocked by prompt filter")` right after `("flag", "Flag")`; `reason_group("Blocked by prompt filter") == "blocked"`.
- `historyModel.test.ts`: an entry with action `blocked` has the title `Blocked by prompt filter`.

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_lines_api.py -q` and the reasons test; `cd frontend && npm test -- historyModel`
Expected: the new tests fail.

- [ ] **Step 3: Implement**

One label branch in `_reasons` (checked before the Sent back test), one entry in `REASON_GROUPS`, one entry in `ACTION_TITLES`. `reasonTone` already returns crimson for an unknown label; leave it.

- [ ] **Step 4: Run everything**

Run: `cd backend && .venv/bin/python -m pytest -q`; `cd frontend && npm test && npm run build && npm run lint`
Expected: all pass, build and lint clean. `NeedsYou.test.tsx` "a group that empties falls back to All" is a known flake; rerun before blaming the change.

- [ ] **Step 5: Commit**

`git commit -m "feat: Needs you and History show Blocked by prompt filter"`

---

After the final whole-branch review: the D.C.5 field check in spec section 6 (owner's server, `escalate_again` on file 29), then merge to `main` and update the master plan and AGENTS.md (P1 to Done, test counts, Escalate known limits).
