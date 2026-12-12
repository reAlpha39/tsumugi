# Review and Fluency by OpenRouter batch (B2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A batch runner in the Review slot sends the first Review by batch and one in the Fluency slot sends Fluency by batch; the re-review always makes normal calls.

**Architecture:** B1's batch path (`app/translation/batch_draft.py`) becomes stage-aware: it builds each chunk's request with the stage's own builder, keeps the request and a snapshot of each line's English beside the policy stamps, parses answers against the real request, and saves file by file in parallel with the judge asked before each save. `pipeline._run` branches to it for `draft`, first `review` and `fluency`. The frontend shows the wait for the two new stages.

**Tech Stack:** Python 3.12, SQLAlchemy, pytest (backend); React, TypeScript, vitest (frontend).

**Spec:** `docs/superpowers/specs/2026-12-12-batch-review-fluency-design.md` (extends `docs/superpowers/specs/2026-10-29-openrouter-batch-draft-design.md`). Read both.

## Global Constraints

- The re-review (`stage == "review"` with `repairs_only=True`) never goes by batch.
- Fluency chunks stay at most `FLUENCY_LINES` (10) lines.
- No runner call while a write lock is held: commit before `_finish` and before `_ask_judge`; `_save` takes the lock first.
- A batch runner still gets no Fallback runner (`_fallback_for` unchanged).
- Event kinds stay `batch_sent`, `batch_status`, `batch_done`, `batch_stopped`.
- Checkbox label, exact: `Batch: about half price, answers in minutes to hours. Draft, Review and Fluency; other stages make normal calls.`
- Pills, exact: `Used by Draft`, `Used by Review`, `Used by Fluency` (one pill per slot the card holds).
- Tests: `cd backend && .venv/bin/python -m pytest <file>`; frontend `cd frontend && npx vitest run <file>`. Known flakes in AGENTS.md "Known limits"; rerun before blaming a change.
- Commits: `<type>: <description>`. Work on a branch `feat/batch-review-fluency` in a worktree (other sessions share this checkout).

## Review Focus

1. **A batch Review answer for a line whose English an Auto-fix or assistant edit changed during the wait, leaving it `drafted`** — the answer is skipped, not applied to the new English. Test in Task 1 (`test_english_changed_during_the_wait_is_not_overwritten`).
2. **A Fluency batch where the run was started with the Judge set and a reply asks a term question** — the judge is asked before the save, as in a normal run. Test in Task 2 (`test_batch_fluency_asks_the_judge_before_saving`).
3. **Stop pressed after the batch completed, during the save** — no further runner call, paid answers saved, run `cancelled`. Test in Task 2 (`test_stop_during_the_save_saves_without_follow_up_calls`).
4. **A model that answers prose to every batch request** — the stage stops instead of making one full-price call per chunk. Test in Task 3 (`test_mostly_unreadable_batch_does_not_fall_back`).
5. **The Pipeline page during a re-review that follows a batch Review** — no "Waiting for batch" (the re-review records no batch rows and its stage key is `rereview`). Test in Task 4 (`batchWait returns null during the re-review`).

---

### Task 1: Batch path for first Review and Fluency

Rename the module and make the build and parse stage-aware; branch to it from `_run`.

**Files:**
- Rename: `backend/app/translation/batch_draft.py` → `backend/app/translation/batch_stage.py` (`git mv`); rename `run_batch_draft` → `run_batch_stage`.
- Rename: `backend/tests/translation/test_batch_draft.py` → `backend/tests/translation/test_batch_stage.py` (fix its imports and the `saved` fixture's signature).
- Modify: `backend/app/translation/pipeline.py` (`_run` branch near line 1991; `_fallback_for` import near 1640; `_save`, `_save_review`, `_save_fluency`).
- Create: `backend/tests/translation/test_batch_review_fluency.py` (imports `FakeBatchClient`, `BatchRunner`, `_state`, `_done`, `_err` from `tests.translation.test_batch_stage`).

**Interfaces:**
- Produces, in `batch_stage.py`:
  ```python
  class BuiltChunk(NamedTuple):
      index: int                        # the chunk's 1-based index in the job (= custom_id)
      lines: list[Line]
      request: ChunkRequest             # the stage's real request; answers are parsed against it
      context: ChunkContext | None
      policies: dict[int, PolicyStamp]
      selected: dict[int, str | None]   # each line's translation when the request was built
  Built = dict[str, BuiltChunk]         # keyed by custom_id (str(index))
  def batch_stage(stage: str, repairs_only: bool) -> bool   # draft, fluency, or review without repairs_only
  def run_batch_stage(ctx, run, by_file, client, *, poll_s=BATCH_POLL_S, sleep=time.sleep) -> None
  def save_batch(ctx, run, built: Built, state: BatchState, client: BatchClient, *, batch_id: str, elapsed_s: float) -> None
  ```
  `ChunkEntry`, `chunks_by_id` and `policies_by_id` go away; `save_batch` reads everything from `built`.
- Produces, in `pipeline.py`: `_save(..., selected: dict[int, str | None] | None = None)`, passed on to `_save_review(..., selected=None)` and `_save_fluency(..., selected=None)`; when given it replaces `{line.id: line.translation for line in chunk}`.

- [ ] **Step 1: Rename the module and test file; run the renamed tests**

`git mv` both files, update `pipeline.py`'s two imports and the tests' imports, rename `run_batch_draft` to `run_batch_stage`.
Run: `.venv/bin/python -m pytest tests/translation/test_batch_stage.py tests/translation/test_openrouter_batch.py`
Expected: all pass.

- [ ] **Step 2: Write the failing tests in `test_batch_review_fluency.py`**

Fixture: the `two_files` lines set to `drafted` with `translation = f"Draft {id}"` and QC applied (as `test_review_slot_batch_runner_makes_normal_calls` does). Answer bodies use the review reply shape: `{"<id>": {"action": "keep"}}`, `{"<id>": {"action": "rewrite", "text": "Better <id>", "note": "why"}}`, `{"<id>": {"action": "flag", "note": "check"}}`.

```python
def test_batch_review_submits_every_chunk_and_saves_its_actions(...):
    # run_job(ctx, job_id, BatchRunner(FakeReviewRunner(), client), chunk_size=2, stage="review")
    assert len(client.submits) == 1 and len(client.submits[0]) == 6
    # a rewrite saved with stage "review"; a flag sends its line to Triage; keep leaves the English
    assert db.get(Line, rewritten).translation == f"Better {rewritten}"
    assert db.query(AiResponse).filter_by(line_id=flagged, stage="review").one().action == "flagged"
    assert db.get(Line, kept).translation == f"Draft {kept}"
    assert all(e.data["batch"] is True for e in _events(ctx, job_id, "reply"))

def test_batch_fluency_chunks_are_at_most_ten_lines(...):
    # 12 drafted lines in one file, run_job(..., chunk_size=30, stage="fluency")
    assert len(client.submits[0]) == 2   # 10 + 2

def test_batch_fluency_saves_a_rewrite_through_the_guard(...):
    # a rewrite saved with stage "fluency"; db.get(Job, job_id).summary["fluency"]["rewrote"] == 1

def test_rereview_with_a_batch_review_runner_makes_normal_calls(...):
    # run_job(..., stage="review", repairs_only=True) -> client.submits == [] and inner.requests != []

def test_english_changed_during_the_wait_is_not_overwritten(...):
    # in the FakeBatchClient's first get(): set one line's translation to "Edited" (status stays "drafted")
    # its batch "rewrite" answer is skipped: translation == "Edited"
```

Rename `test_review_slot_batch_runner_makes_normal_calls` in `test_batch_stage.py` to cover the re-review only (`repairs_only=True`), since first Review now batches.

- [ ] **Step 3: Run them to verify they fail**

Run: `.venv/bin/python -m pytest tests/translation/test_batch_review_fluency.py -v`
Expected: FAIL (no submit for `stage="review"`; answers misparsed against the blank request).

- [ ] **Step 4: Implement**

- `_run`: `if is_batch_runner(runner) and batch_stage(stage, repairs_only): run_batch_stage(...)`.
- `_build`: for `draft` keep `pipeline._request`; for `review` and `fluency` use `run.build_request(db, project, chunk, config, None, True)` with `build_context(db, chunk, config, engine=project.engine)` for the Context event, as `_chunk` does. Fill `selected` from the chunk's lines as built.
- `save_batch`: parse each completion with `result_from_completion(completion, built[cid].request, ...)`; call `pipeline._save(..., policies=b.policies, selected=b.selected)`.
- `_save` / `_save_review` / `_save_fluency`: the `selected` parameter as in Interfaces. Normal calls pass nothing, so they are unchanged.

- [ ] **Step 5: Run the new and the B1 tests**

Run: `.venv/bin/python -m pytest tests/translation/test_batch_review_fluency.py tests/translation/test_batch_stage.py tests/translation/test_pipeline_review_order.py tests/translation/test_pipeline_fluency.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add -A backend/app/translation backend/tests/translation
git commit -m "feat: first Review and Fluency go by OpenRouter batch"
```

---

### Task 2: Save phase: judge, files in parallel, Pause and Stop

**Files:**
- Modify: `backend/app/translation/batch_stage.py` (`save_batch`)
- Test: `backend/tests/translation/test_batch_review_fluency.py`

**Interfaces:**
- Consumes: `BuiltChunk`, `Built` (Task 1); `pipeline._finish`, `pipeline._ask_judge(db, run, job, project, chunk, config, results) -> Judged | None`, `pipeline._save(..., judged, policies, selected=)`, `pipeline._proceed`, `procs.owned_by`.
- Produces: `_save_chunk(db, run, job, project, b: BuiltChunk, answer: RunnerResult, *, calls: bool) -> None` (finish, judge, save in that order; `calls=False` skips `_finish` and the judge) and `_save_files(ctx, run, answers: list[tuple[BuiltChunk, RunnerResult]], *, calls: bool) -> None` (groups by `b.lines[0].file_id`, preserving chunk order; one worker per file in a `ThreadPoolExecutor(run.runner.max_concurrency)`, each with its own `ctx.Session()` inside `procs.owned_by((ctx.slug, run.job_id))`; a worker that raises sets `run.crashed` and re-raises, as `_work_file` does).

- [ ] **Step 1: Write the failing tests**

```python
def test_batch_fluency_asks_the_judge_before_saving(...):
    # stage="fluency" with a judge runner on the run (pass judge= to run_job) and a glossary entry;
    # the batch answer carries an "ask" on one line; the fake judge answers it
    assert judge.requests                      # asked once, as a normal call
    # the verdict lands as in tests/translation/test_pipeline_judge*.py (a "judge" reply event, the chosen text saved)

def test_batch_review_saves_files_in_parallel_each_in_order(...):
    # two files; record the order _save sees chunks per file (monkeypatch pipeline._save to append then call through)
    assert order_for_file_1 == [1, 2, 3] and order_for_file_2 == [4, 5, 6]

def test_pause_during_the_save_holds_before_the_next_chunk(...):
    # set the job paused when chunk 1 saves; sleep() sets it running again after 2 ticks
    # chunks after 1 save only after the job is running again (record job status at each _save)

def test_stop_during_the_save_saves_without_follow_up_calls(...):
    # answers leave one line out of chunk 3 (would trigger a _finish resend); Stop set when chunk 1 saves
    assert inner.requests == []                # no resend, no judge
    assert every answered line of chunks 2..6 is saved
    assert job.status == "cancelled"
```

- [ ] **Step 2: Run them to verify they fail**

Run: `.venv/bin/python -m pytest tests/translation/test_batch_review_fluency.py -k "judge or parallel or pause_during or stop_during" -v`
Expected: FAIL.

- [ ] **Step 3: Implement `_save_chunk` and `_save_files`; `save_batch` uses them**

Per chunk: `calls_now = calls and pipeline._proceed(db, job, run) and policies still match`; commit before `_finish`/judge; `results, failures = _finish(...)` when `calls_now`; `judged = _ask_judge(...)` when `calls_now`; then `_save(...)`. Once `_proceed` returns False because the job is cancelled, later chunks of every file save with `calls=False`. The existing `no_calls` (guard tripped or run halted) passes `calls=False` for all.

- [ ] **Step 4: Run the batch tests**

Run: `.venv/bin/python -m pytest tests/translation/test_batch_review_fluency.py tests/translation/test_batch_stage.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git commit -am "feat: batch save asks the judge and saves files in parallel"
```

---

### Task 3: Unreadable answers count as failed for the guard

Applies to every batch stage, Draft included.

**Files:**
- Modify: `backend/app/translation/batch_stage.py` (`save_batch`'s answer loop)
- Test: `backend/tests/translation/test_batch_stage.py`

**Interfaces:**
- Consumes: `RunnerResult.diagnostic_reason` (set by `result_from_completion` when `parse_reply` raised `InvalidReply`, with `replies == {}`).
- Produces: such a chunk goes into `problems` with the reason `f"unreadable answer ({redact(diagnostic_reason, key, 200)})"`; it is not in `answers`.

- [ ] **Step 1: Write the failing tests** (Draft batch, `two_files`, 6 chunks; an unreadable entry is `_ok` with content `"not json"`)

```python
def test_mostly_unreadable_batch_does_not_fall_back(...):
    # 4 of 6 entries unreadable
    assert inner.requests == []                       # no normal call
    (failed,) = _events(ctx, job_id, "failed")
    assert "4 of 6 chunks failed" in failed.message

def test_one_unreadable_answer_falls_back_as_a_normal_call(...):
    # 1 of 6 unreadable -> one normal call for that chunk's lines
    assert [req.line_ids for req in inner.requests] == [tuple(chunks[2])]
    infos = [e.message for e in _events(ctx, job_id, "info")]
    assert any(m.startswith("Batch failed chunk 3 (unreadable answer") for m in infos)
```

- [ ] **Step 2: Run them to verify they fail**

Run: `.venv/bin/python -m pytest tests/translation/test_batch_stage.py -k unreadable -v`
Expected: FAIL.

- [ ] **Step 3: Implement** in `save_batch`: after `result_from_completion`, a result with `diagnostic_reason` and no replies is a problem, not an answer.

- [ ] **Step 4: Run** `.venv/bin/python -m pytest tests/translation/test_batch_stage.py tests/translation/test_batch_review_fluency.py` — Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git commit -am "fix: an unreadable batch answer counts as failed for the guard"
```

---

### Task 4: Pipeline page and runner card

**Files:**
- Modify: `frontend/src/components/run/stages.ts` (`batchWait`), `frontend/src/components/settings/RunnerEditor.tsx` (`BATCH_LABEL`, `usedByDraft` → `usedBy`), `frontend/src/pages/settings/PipelinePage.tsx`
- Test: `frontend/src/components/run/stages.test.ts`, `frontend/src/components/settings/RunnerEditor.test.tsx`, `frontend/src/pages/SettingsPage.test.tsx`

**Interfaces:**
- Produces: `RunnerEditorProps.usedBy?: Partial<Record<'draft' | 'review' | 'fluency', string>>` (stage → runner name), replacing `usedByDraft`. `PipelinePage` keeps the whole `stage_runners` map in state (from `onChanged`) and passes `usedBy={{ draft, review, fluency }}`.

- [ ] **Step 1: Write the failing tests**

```ts
// stages.test.ts — replace 'returns null when the current stage is not draft'
test('counts an open batch during Review and Fluency', () => {
  for (const key of ['review', 'fluency'] as const) {
    const stages = [{ key, label: key, state: 'current' as const, done: 0, total: 980 }]
    expect(batchWait(waiting([row()], { stages, summary: { stage: key, batch: [row()] } }))).toEqual({ done: 412, total: 980 })
  }
})
test('batchWait returns null during the re-review', () => {
  const stages = [{ key: 'rereview' as const, label: 'Re-review', state: 'current' as const, done: 0, total: 5 }]
  expect(batchWait(waiting([row()], { stages }))).toBeNull()
})

// RunnerEditor.test.tsx
// the label test (line ~831) expects the new BATCH_LABEL text from Global Constraints
test('usedBy puts one pill per slot on the matching saved runner', () => {
  // usedBy={{ draft: 'local', review: 'local', fluency: 'agy' }}
  // card local: 'Used by Draft' and 'Used by Review'; card agy: 'Used by Fluency' only
})
// SettingsPage.test.tsx 'Used by Draft pill tracks ...': also checks 'Used by Fluency' moves when the Fluency select changes
```

- [ ] **Step 2: Run them to verify they fail**

Run: `cd frontend && npx vitest run src/components/run/stages.test.ts src/components/settings/RunnerEditor.test.tsx src/pages/SettingsPage.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implement**: `batchWait` accepts `draft`, `review`, `fluency`; the label; the pills (same `Pill tone="indigo"`, side by side); `PipelinePage` state.

- [ ] **Step 4: Run the tests, the build and lint**

Run: `cd frontend && npx vitest run src/components/run src/components/settings src/pages/SettingsPage.test.tsx && npm run build && npm run lint`
Expected: tests PASS, build clean, lint only the three existing warnings.

- [ ] **Step 5: Commit**

```bash
git commit -am "feat: Pipeline page and runner card show batch Review and Fluency"
```

---

### Task 5: Known limits and the whole suite

**Files:**
- Modify: `docs/known-limits.md` (new section `## Review and Fluency by batch`)

- [ ] **Step 1: Add the section** with the spec's section 6 limits, one line each: older English and the term/character blocks as at submit; up to three waits per run; a restart during any wait fails the job and the batch is billed; batch cards need a model id, not a preset; the agy Review/Fluency slots save nothing until an OpenRouter batch card is put there; the batch provider is OpenRouter's choice.

- [ ] **Step 2: Run the whole backend and frontend suites**

Run: `cd backend && .venv/bin/python -m pytest -n auto` and `cd frontend && npm test`
Expected: only the known failures listed in AGENTS.md (the nine Siglus failures, `test_xp3_brute_is_bundled_with_its_license_and_provenance`, known flakes that pass alone).

- [ ] **Step 3: Commit**

```bash
git commit -am "docs: known limits for Review and Fluency by batch"
```

The field check (spec section 8, item 3) runs after deploy on the owner's Windows box, on a copy of a project.
