# Lines per call and the runner card (R2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Each runner sets how many lines go in one request, left-out lines are split in halves instead of retried all at once, and the runner card gets a header, a JSON mode row and a stacked layout for a compact window.

**Architecture:** `RunnerConfig.chunk_lines` travels onto `ApiRunner`/`AgyRunner` as `chunk_lines`; `pipeline._run` picks the chunk size from the stage's own runner unless a test passes `chunk_size`. Left-out lines get a small recursive resend in `pipeline.py` next to `_finish`. The card is reworked in `RunnerEditor.tsx` with a Tailwind container query, like U2.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, SQLAlchemy, pytest; React, TypeScript, Tailwind v4 (`@container`, `@max-[Npx]:`), Vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-10-30-lines-per-call-design.md`

## Global Constraints

- `chunk_lines`: whole number 1 to 50, default 30. Escalate stays one line per call (`ESCALATE_CHUNK_SIZE`).
- History 10 before and preview 3 after are unchanged; the blocked ladder is unchanged.
- The fallback runner is never asked for left-out lines; a piece handed to it is sent whole.
- Stored kind stays `agy`; only the Kind select option label and the card header read `AGY`. Logs and errors keep `agy`.
- UI rules: no gradients, shadows (except popovers), emoji or all-caps words other than `API`/`AGY`; IBM Plex Sans; sentence case; tokens from `styles/tokens.css`.
- Copy, verbatim:
  - Stage line suffix: `of up to {n} lines` (see Task 2 for when).
  - Split note: `{runner} left {lines} out of its reply. Splitting: sending {lines}`.
  - Single left-out note (unchanged): `{runner} left {lines} out of its reply. Retrying them alone`.
  - Field label `Lines per call`; tooltip `How many lines go in one request. Lower it for a small model that drops lines; raise Parallel to keep the speed.`
  - Validation: `Runner {n}: lines per call must be 1 to 50.`
  - JSON mode hint: `Asks for a JSON reply. Turn it off if replies fail or come back short.`
  - Empty name header: `New runner`. Remove tooltip: `Remove runner`.
  - agy path hint: `Full path to agy.exe, or agy if it is on PATH. AGY runners and Let an agent extract use it.`
- Subagents run on sonnet (AGENTS.md). Commit messages `<type>: <description>`. Do not commit `tools/VNTextPatch/names.xml`.

## Review Focus

1. A `settings.json` written before this part (no `chunk_lines`) must load every runner with 30, not fail. Test in Task 1.
2. A reply that leaves out every line of a chunk must end with each line answered or failed once with `MISSING_ERROR`, and no line sent alone twice. Test in Task 3.
3. A Stop pressed between two split resends must end the run `cancelled` with no further runner call. Test in Task 3.
4. A runner error on one half of a split must fail only that half; the other half is still sent. Test in Task 3.
5. `Lines per call` typed as empty, `0`, `51` or `8.5` must block Save with the validation message and send nothing. Test in Task 4.

---

### Task 1: `chunk_lines` on the config and the runners

**Files:**
- Modify: `backend/app/core/config.py` (`RunnerConfig`)
- Modify: `backend/app/translation/runners.py` (`Runner` protocol, `ApiRunner.__init__`)
- Modify: `backend/app/translation/agy_runner.py` (`AgyRunner.__init__`)
- Modify: `backend/tests/fakes.py` (every fake runner class: `chunk_lines = 30` beside `max_concurrency`)
- Test: `backend/tests/core/test_config.py`, `backend/tests/translation/test_runners.py`, `backend/tests/translation/test_agy_runner.py`, `backend/tests/api/test_settings_api.py` (use the file where the `PUT /runners` tests live)

**Interfaces:**
- Produces: `RunnerConfig.chunk_lines: int = Field(default=30, ge=1, le=50)`; `Runner.chunk_lines: int` on the protocol; `ApiRunner.chunk_lines` and `AgyRunner.chunk_lines` set from `config.chunk_lines`.

- [ ] **Step 1: Write the failing tests**

```python
def test_runner_config_chunk_lines_defaults_to_30():
    assert RunnerConfig(name="x", type="agy", model="m").chunk_lines == 30

@pytest.mark.parametrize("bad", [0, 51])
def test_runner_config_refuses_chunk_lines_out_of_range(bad):
    with pytest.raises(ValidationError):
        RunnerConfig(name="x", type="agy", model="m", chunk_lines=bad)

def test_settings_file_without_chunk_lines_loads_30(tmp_path):
    # write a settings.json whose runner row has no chunk_lines, load it the way the app does
    ...
    assert settings.runners[0].chunk_lines == 30

def test_api_runner_carries_chunk_lines():      # test_runners.py
    assert ApiRunner(RunnerConfig(name="x", base_url="http://h", model="m", chunk_lines=8), None).chunk_lines == 8

def test_agy_runner_carries_chunk_lines():      # test_agy_runner.py, built like the existing attribute test
    assert r.chunk_lines == 30

def test_put_runners_refuses_chunk_lines_51(client):   # 422, settings unchanged
def test_put_runners_rename_keeps_chunk_lines(client): # save with chunk_lines 8, rename with previous_name, GET shows 8
```

Build the objects the way the neighbouring tests in each file do (constructor arguments, settings loader, client fixture).

- [ ] **Step 2: Run them, expect FAIL**

Run: `cd backend && .venv/bin/python -m pytest tests/core/test_config.py tests/translation/test_runners.py tests/translation/test_agy_runner.py tests/api/test_settings_api.py -q`
Expected: the new tests fail (`chunk_lines` unknown).

- [ ] **Step 3: Add the field, the protocol attribute, the two runner attributes and `chunk_lines = 30` on every fake in `tests/fakes.py`**

- [ ] **Step 4: Run the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all pass (2 skipped). Ad-hoc fake runner classes defined inside test files do not need the attribute yet; Task 2 adds it where needed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/core/config.py backend/app/translation/runners.py backend/app/translation/agy_runner.py backend/tests
git commit -m "feat: lines per call on the runner config"
```

---

### Task 2: Each stage chunks by its own runner

**Files:**
- Modify: `backend/app/translation/chunker.py` (new `chunks_phrase`)
- Modify: `backend/app/translation/pipeline.py` (`_run`, `run_job`, `run_pipeline`, `_run_escalate`, the draft branch of `_start`, the two `chunks_word` sites in `_start_queued_stage` and the auto-fix branch)
- Test: `backend/tests/translation/test_prompt_chunker.py`, `backend/tests/translation/test_pipeline.py`

**Interfaces:**
- Consumes: `Runner.chunk_lines` (Task 1).
- Produces: `chunks_phrase(count: int, size: int) -> str` in `chunker.py`. `run_job(..., chunk_size: int | None = None, ...)` and `run_pipeline(..., chunk_size: int | None = None, ...)`: `None` means each stage uses its runner's `chunk_lines`; an int overrides every stage (kept for the existing tests). Escalate still passes `ESCALATE_CHUNK_SIZE`.

`chunks_phrase` rules: `count == 1` gives `1 chunk`; `size == 1` gives `{count} chunks` (so Escalate's line is unchanged); otherwise `{count} chunks of up to {size} lines`.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("count, size, text", [
    (1, 30, "1 chunk"), (4, 1, "4 chunks"), (15, 8, "15 chunks of up to 8 lines"),
])
def test_chunks_phrase(count, size, text):
    assert chunks_phrase(count, size) == text

def test_each_stage_chunks_by_its_own_runner(...):
    # draft runner chunk_lines=2, review runner chunk_lines=3, 6 untranslated lines in one file,
    # run_pipeline with no chunk_size: the draft runner gets 3 requests of 2 lines, the review runner 2 requests of 3
def test_draft_logs_its_stage_line(...):
    # 5 lines, draft runner chunk_lines=2: an info event "Draft: 5 lines, 3 chunks of up to 2 lines"
def test_queued_stage_line_names_the_size(...):
    # review runner chunk_lines=2, 3 lines: review_queued message ends ", 2 chunks of up to 2 lines"
def test_chunk_size_argument_still_overrides(...):
    # run_job(..., chunk_size=1) with a runner whose chunk_lines is 30 sends one line per request
```

Use the fake runners from `tests/fakes.py` and set `chunk_lines` on the instance.

- [ ] **Step 2: Run them, expect FAIL**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prompt_chunker.py tests/translation/test_pipeline.py -q`

- [ ] **Step 3: Implement**

- `chunks_phrase` in `chunker.py`; use it at both `chunks_word` sites.
- In `_run`, before calling `_start`: `size = chunk_size if chunk_size is not None else runner.chunk_lines`, and pass `size` down. Change the `chunk_size` defaults of `run_job` and `run_pipeline` to `None`; `_run_escalate` keeps passing what it gets (its stage ignores it).
- In the draft branch of `_start`, after the chunks are made and before `db.commit()`: `record(db, job_id, job.stage, "info", f"Draft: {lines_word}, {chunks_phrase(len(chunks), size)}")`, with `lines_word` as at the other sites. Skip the event when there are no lines.
- Ad-hoc fake runners inside test files that now fail with `AttributeError: chunk_lines` get `chunk_lines = 30`. Tests that list a run's events in order may need the new Draft info event added.

- [ ] **Step 4: Run the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all pass. Check `tests/translation/test_batch_draft.py` stays green: the batch draft takes its chunks from the draft branch, so it now follows the draft runner's value (the spec's builder check, closed here).

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/chunker.py backend/app/translation/pipeline.py backend/tests
git commit -m "feat: each stage chunks by its own runner's lines per call"
```

---

### Task 3: Split left-out lines in halves

**Files:**
- Modify: `backend/app/translation/pipeline.py` (`_finish`, a new helper beside it)
- Test: create `backend/tests/translation/test_pipeline_missing.py`

**Interfaces:**
- Consumes: `split`, `describe_lines` from `ladder.py`; `_call`, `_note`, `_proceed`, `_failure`, `_Stopped`, `MISSING_ERROR` in `pipeline.py`.
- Produces: `_resend_missing(db, run, job, project, config, lines: list[Line], left: list[Line], runner: Runner) -> tuple[list[RunnerResult], list[Failure]]`, called by `_finish` in place of today's one retry. `_finish`'s signature does not change.

Rule (this is the algorithm the tests pin):

```
_finish: left = lines of the piece missing from the reply
  len(left) == 1 -> send(left, note "Retrying them alone")
  len(left) >= 2 -> for part in split(left): send(part, note "Splitting: sending <part>")
send(part):
  halted -> Failure(part ids, "Run stopped: ...");  not _proceed -> raise _Stopped
  _call; RunnerError -> _failure(part, e) for this part only, go on with the next part
  still = part lines missing from this reply
  none            -> done
  len(part) == 1  -> Failure([id], MISSING_ERROR)          # sent alone once already
  len(still) == 1 -> send(still, "Retrying them alone")
  else            -> for half in split(still): send(half, "Splitting: ...")
```

The note kind stays `"missing ids"`; the split note text is `f"{runner.name} left {describe_lines(left_ids)} out of its reply. Splitting: sending {describe_lines(part_ids)}"`.

- [ ] **Step 1: Write the failing tests** (a fake runner whose answer function answers only the ids you choose and records every request's ids)

```python
def test_one_left_out_line_is_retried_once():
    # 3-line chunk, reply leaves out #c; then #c answered. requests: [a,b,c], [c]. note "Retrying them alone"
def test_several_left_out_lines_are_split_in_halves():
    # 6-line chunk, first reply answers only line 1; then everything is answered.
    # requests: [1..6], [2,3], [4,5,6]; two "Splitting: sending" notes
def test_a_line_never_answered_fails_once_and_is_not_sent_alone_twice():
    # 4-line chunk, the runner never answers any line.
    # each line ends in job.log with MISSING_ERROR; no request equals [x] twice for any x
def test_a_runner_error_fails_only_its_half():
    # 4-line chunk, first reply answers nothing; the [1,2] resend raises RunnerError, [3,4] is answered.
    # lines 3 and 4 drafted; 1 and 2 failed with the runner error
def test_a_stop_between_split_resends_sends_nothing_more():
    # first reply answers nothing; the answer function sets the job's status to cancelled while answering [1,2]
    # run outcome "cancelled"; no request after [1,2]
def test_left_out_lines_are_not_sent_to_the_fallback():
    # with a fallback runner set, the fallback gets no request
```

- [ ] **Step 2: Run them, expect FAIL**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_pipeline_missing.py -q`

- [ ] **Step 3: Implement `_resend_missing` and call it from `_finish`**

- [ ] **Step 4: Run the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all pass. Existing tests that assert one retry of several left-out lines change to the split behaviour; change them only where the spec changed it.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/pipeline.py backend/tests/translation
git commit -m "feat: split left-out lines in halves instead of one retry"
```

---

### Task 4: Lines per call in the runner form

**Files:**
- Modify: `frontend/src/types.ts` (`RunnerConfig.chunk_lines: number`)
- Modify: `frontend/src/components/settings/RunnerEditor.tsx` (`Row`, `RowSnapshot`, `toSnapshots`, `toRow`, `toConfigs`, the new-row default, the first field row)
- Test: `frontend/src/components/settings/RunnerEditor.test.tsx`; fix fixtures in `PipelineStages.test.tsx`, `AssistantSettingsForm.test.tsx`, `SettingsPage.test.tsx` that build a `RunnerConfig`

**Interfaces:**
- Consumes: the backend field `chunk_lines` (Task 1).
- Produces: `Row.chunk_lines: string`, sent as a number in `toConfigs`; a new row starts at `'30'` (`const LINES_PER_CALL = '30'`); the field's `aria-label` is `Runner ${n} lines per call`. Switching kind does not touch it.

- [ ] **Step 1: Write the failing tests**

```tsx
it('shows the saved lines per call and sends an edit', ...)
  // runner with chunk_lines 8 -> field shows "8"; change to 12, Save -> request body runner has chunk_lines 12
it('starts a new runner at 30 lines per call', ...)
it.each(['', '0', '51', '8.5'])('refuses lines per call %j', ...)
  // Save shows "Runner 1: lines per call must be 1 to 50." and no request is sent
it('counts a lines per call edit as unsaved', ...)   // onDirtyChange(true)
it('shows the tooltip text', ...)                     // title attribute equals the copy in Global Constraints
```

- [ ] **Step 2: Run them, expect FAIL**

Run: `cd frontend && npx vitest run src/components/settings/RunnerEditor.test.tsx`

- [ ] **Step 3: Implement** — validate with `Number.isInteger(n) && n >= 1 && n <= 50` and an empty-string check, after the parallel and timeout checks. The input is placed between Parallel and Timeout, `type="number"`, `min=1`, `max=50`, 96px wide, `title` = the tooltip.

- [ ] **Step 4: Run the frontend suite and the type check**

Run: `cd frontend && npm test && npm run build`
Expected: all pass, build clean.

- [ ] **Step 5: Commit**

```bash
git add frontend/src
git commit -m "feat: lines per call field on the runner card"
```

---

### Task 5: Runner card layout, labels and the agy path hint

**Files:**
- Modify: `frontend/src/components/settings/RunnerEditor.tsx`
- Modify: `frontend/src/components/settings/HostAccess.tsx`
- Test: `frontend/src/components/settings/RunnerEditor.test.tsx`, `frontend/src/components/settings/HostAccess.test.tsx`; `frontend/e2e/layout.spec.ts` must stay green

**Interfaces:**
- Consumes: Task 4's field.
- Produces: no new exports. Keeps every existing `aria-label` (`Runner N name`, `Remove runner N`, `Runner N JSON mode`, ...) so other tests keep working.

Layout (from the approved mockup, `Card` gets `@container`):
- Header: `<span>` with the name (`font-semibold`, truncate) or `New runner`, then `· API` / `· AGY` in `text-muted`; the remove button on the right with `title="Remove runner"`.
- First grid, Wide: `grid-cols-[176px_96px_minmax(192px,1fr)_80px_96px_96px]` (Name, Kind, Model, Parallel, Lines per call, Timeout). At `@max-[850px]:` three equal columns: Name spans 2 and Kind 1; Model spans 3; Parallel, Lines per call, Timeout.
- Second grid (API only): Endpoint `1fr` and Reasoning `128px`, both widths.
- JSON mode row (API only), below the second grid: checkbox and `JSON mode` in body text; under it, in `text-meta text-muted` and indented to the label, the hint. The reasoning hint for slow levels stays where it renders today.
- Kind select: `<option value="agy">AGY</option>`; `API` unchanged.
- HostAccess: under the `agy path` input, `<p className="text-meta text-muted">` with the hint; label unchanged.

- [ ] **Step 1: Write the failing tests**

```tsx
it('heads the card with the name and the kind', ...)   // "index-translate · API"; agy runner "· AGY"
it('heads an unnamed runner as New runner', ...)
it('labels the agy kind AGY and still sends agy', ...) // option text "AGY", saved body type "agy"
it('shows the JSON mode hint on an API card only', ...)
it('still removes a runner from the header button', ...)
it('shows the agy path hint', ...)                     // HostAccess.test.tsx
```

- [ ] **Step 2: Run them, expect FAIL**

Run: `cd frontend && npx vitest run src/components/settings/RunnerEditor.test.tsx src/components/settings/HostAccess.test.tsx`

- [ ] **Step 3: Implement the layout and copy**

- [ ] **Step 4: Run the suite, lint, build and the layout sweep**

Run: `cd frontend && npm test && npm run lint && npm run build && npx playwright test e2e/layout.spec.ts`
Expected: all pass; the sweep visits Settings › Pipeline at 896, 1024, 1280 and 1440 with no overflow.

- [ ] **Step 5: Look at it**

Run the e2e build or the dev server with the e2e fake backend and screenshot Settings › Pipeline at 896 and 1440 in both themes: one-row card at 1440, stacked at 896, no clipped select text (`AGY`, `Default`).

- [ ] **Step 6: Commit**

```bash
git add frontend/src
git commit -m "feat: runner card header, JSON mode row and compact layout"
```

---

## After the tasks

- Final whole-branch review (sonnet), then the D.C.5 field check in spec section 7.
- On merge: set R2's status in `docs/superpowers/plans/2026-10-23-master-plan.md`, move it to Done in `AGENTS.md` with the test counts, and add the spec's known limits there.
