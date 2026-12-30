# Longest File First Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A stage hands out its longest files first, and the Pipeline page lists the files in that order.

**Architecture:** One stable sort in `pipeline._run` right before the worker pool. The order is saved on the job, and `api/jobs.py` `_files` sorts by it. No frontend change.

**Tech Stack:** Python, SQLAlchemy, pytest.

**Spec:** `docs/superpowers/specs/2026-12-30-longest-file-first-design.md`

## Global Constraints

- Sort only when `runner.max_concurrency > 1`, and only in the branch of `_run` that uses the pool.
- No test depends on thread timing: `pipeline.ThreadPoolExecutor` is replaced by a fake whose `map` runs the items one by one in order.
- No real game, project, character or file names in code, tests, docs or commits.
- Commit as `perf: ...` without a co-author line, after the `verify` skill.

## Review Focus

- An Auto-fix call holds lines of several files: a file that never starts a call must still be in the saved order.
- A stage with nothing selected: the list keeps the order of the stage before it, whose figures it still shows.
- The stage after a sorted one runs with one worker, by batch or as Read-through: the saved order must be gone.

### Task 1: Hand out the longest file first

**Files:**
- Modify: `backend/app/translation/pipeline.py` (`_run`)
- Test: `backend/tests/translation/test_pipeline_file_order.py` (new)

**Interfaces:**
- Produces: `_longest_first(by_file: list[FileChunks]) -> list[FileChunks]`

- [ ] **Step 1: Write the tests.** Files are made with different text each, so none is held back as a repeated scene.
  - Red before the change, for draft, review, fluency, re-review and escalate: sizes `[3, 5, 5, 9]` are started as files `[3, 1, 2, 0]` (longest first although it has the highest id, equal sizes in id order).
  - Red: sizes `[20, 25]` at 30 lines a call start as `[1, 0]` (lines are counted, not chunks).
  - Red: a continued Fluency run where file 0 has 12 lines, 10 of them answered, and file 1 has 5: starts as `[1, 0]`.
  - Guards, green before and after: the chunks of one file run in order; Auto-fix calls hold the same lines as `make_autofix_chunks` gives; one worker keeps id order.
- [ ] **Step 2: Run them.** `.venv/bin/python -m pytest tests/translation/test_pipeline_file_order.py`. Expected: the red ones fail on the order, the guards pass.
- [ ] **Step 3: Implement** `_longest_first` as one `sorted(..., reverse=True)` on the line count, called in `_run` before the pool when the runner has more than one worker.
- [ ] **Step 4: Run them again.** Expected: all pass.

### Task 2: The Files list in hand-out order

**Files:**
- Modify: `backend/app/translation/pipeline.py` (`_stage_files`, `_run`), `backend/app/api/jobs.py` (`_files`)
- Test: `backend/tests/translation/test_pipeline_file_order.py`, `backend/tests/api/test_jobs_api.py`

**Interfaces:**
- Consumes: `_longest_first`
- Produces: `job.summary["stage_order"]: list[str]`, the paths in hand-out order, `[]` for story order. `_stage_files` returns it empty, so every stage start clears it.

- [ ] **Step 1: Write the tests.**
  - After a Draft with two workers over sizes `[3, 5, 5, 9]`, `stage_order` is the paths of files `[3, 1, 2, 0]`; with one worker it is `[]`.
  - After a sorted Draft, a Fluency with one worker leaves `[]`; a Fluency with nothing selected leaves Draft's order.
  - After an Auto-fix whose one call holds lines of two files, both paths are in it.
  - API: files `a` (nothing to do), `b` (5 lines, waiting), `c` (2 of 2 done before a Stop, not in the order), `d` (9 lines) with `stage_order: [d, b]` come back as `c, d, b, a` while the job runs, and as `a, b, c, d` once its status is `done`.
- [ ] **Step 2: Run them.** Expected: all fail on the missing key or the order, except the ones that expect story order.
- [ ] **Step 3: Implement.** `_run` saves the unique paths of all lines in the sorted files, in order, only when there are files to do. `_files` sorts its rows by that order when it is not empty.
- [ ] **Step 4: Run the two test files, then the full backend suite** (`.venv/bin/python -m pytest -n auto`). Expected: only the 9 known Siglus failures; rerun the listed flakes alone.
- [ ] **Step 5: Run the `verify` skill, then commit** both tasks: `perf: start the longest files first in every stage`.
