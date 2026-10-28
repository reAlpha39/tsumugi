# M3d1 Prompt Studio backend Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The backend of Prompt Studio: per-stage template read and save with checks, the exact prompt for one line rendered from any template text, a try that runs one or two template texts on up to 20 lines with a chosen runner and writes nothing, and random lines per stage.

**Architecture:** One shared template lookup (`active_template`) replaces the five copies in the stage builders, and every builder takes an optional `TemplateText`, so a run is unchanged and the Studio passes text instead of a row. `translation/studio.py` builds one line's request for a stage; `translation/studio_try.py` holds tries in server memory and runs their calls in a thread pool under their own process owner; `api/prompts.py` exposes it all.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2, SQLite, pytest.

**Spec:** `docs/superpowers/specs/2026-10-28-prompt-studio-design.md` (M3d). This plan is M3d1, the backend. The Settings screen is M3d2, planned separately.

## Global Constraints

- Tests first (RED, GREEN, refactor). Each new rule or branch gets a passing and a failing test. Run the backend suite with `cd backend && .venv/bin/python -m pytest`.
- Render and try write nothing: no `Revision`, `AiResponse`, `JobEvent` or `Job` row, no change to any `Line`. They never assign to an ORM attribute.
- One line per request: `{{lines}}` holds the one line; history and preview are its real neighbours.
- A review prompt is built with `ignore_reviews=True` (as a `review_again` run).
- At most 20 line ids per try; 1 or 2 template texts per try; Random lines returns at most 5 ids.
- Save is refused with 409 and the detail `a run is in progress; wait for it to finish` while a pipeline run is `queued`, `running` or `paused` (reuse `INTERRUPTED_STATUSES` and `PIPELINE_RUN`, as `api/qc.py` does).
- A try makes one runner call per cell: no ladder, no split, no missing-id retry.
- Every subprocess gets an argument list, never a shell. Never log or store an API key.
- Commit messages: `<type>: <description>` (feat, fix, refactor, test, docs, chore).

## Review Focus

1. A render or try that leaves a pending ORM change, so a later commit on the same session writes it: assert `not db.dirty and not db.new` after a render, and compare a line's columns before and after a try (Task 3, Task 5).
2. A Stop while calls are out: no call starts after the stop, every unstarted cell is `cancelled`, and the try's processes are killed through its own owner, never a job's (Task 5).
3. A template that would break every run: an unknown variable, `{{box}}` on review, no `{{lines}}`, an empty part: each refused with 422 and the reason (Task 1, Task 6).
4. A Save while a run is paused, not only running (Task 6).
5. Line ids from the client: duplicates collapse to one, an empty list or more than 20 is 422, an id that is not a line is 404, and a line with no translation is refused for every stage but draft (Task 3, Task 7).

---

### Task 1: Template text, per-stage variables and the Save check

**Files:**
- Modify: `backend/app/translation/prompt.py`
- Test: `backend/tests/translation/test_prompt_checks.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class TemplateText: system: str; user: str`
  - `active_template(db: Session, stage: str) -> TemplateText`: the oldest active `PromptTemplate` row of the stage (ordered by id), as text. Raises `LookupError` when the stage has none.
  - `STAGE_VARIABLES: dict[str, frozenset[str]]`: `draft`, `review`, `fluency`: every name in `VARIABLES` except `box`; `autofix`: `source_lang`, `target_lang`, `style_guide`, `characters`, `glossary`, `history`, `preview`, `lines`, `box`; `escalate`: whatever `build_escalate_request` fills (read its `values` dict). Task 2's drift test pins each set to its builder.
  - `CHIP_VARIABLES: dict[str, tuple[str, ...]]`: the names shown as chips, in `VARIABLES` order; equal to `STAGE_VARIABLES` except auto-fix leaves out `history` and `preview` (always empty there).
  - `check_template(stage: str, system: str, user: str) -> None`: raises `TemplateError` with one of these messages: `system prompt is empty`, `user template is empty`, `unknown variable for {stage}: {name}`, `user template must contain {{lines}}`.

- [ ] **Step 1: Write the failing tests**

```python
def test_check_template_accepts_the_defaults():
    for stage, (_, system, user) in DEFAULT_TEMPLATES.items():
        check_template(stage, system, user)

@pytest.mark.parametrize("system,user,message", [
    ("", "{{lines}}", "system prompt is empty"),
    ("s", "  ", "user template is empty"),
    ("s", "{{lines}} {{box}}", "unknown variable for review: box"),
    ("s", "{{lines}} {{nope}}", "unknown variable for review: nope"),
    ("s", "{{history}}", "user template must contain {{lines}}"),
])
def test_check_template_refuses(system, user, message):
    with pytest.raises(TemplateError, match=re.escape(message)):
        check_template("review", system, user)

def test_box_is_allowed_for_autofix():
    check_template("autofix", "s", "{{lines}} {{box}}")

def test_autofix_chips_leave_out_history_and_preview():
    assert "history" not in CHIP_VARIABLES["autofix"] and "box" in CHIP_VARIABLES["autofix"]

def test_active_template_reads_the_oldest_active_row(db):
    # add a second active review row after the seeded one; the seeded text comes back
    ...
    assert active_template(db, "review") == TemplateText(*DEFAULT_TEMPLATES["review"][1:])
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prompt_checks.py -v`
Expected: FAIL with ImportError on `TemplateText`.

- [ ] **Step 3: Implement `TemplateText`, `active_template`, `STAGE_VARIABLES`, `CHIP_VARIABLES` and `check_template` in `prompt.py`**

`check_template` checks in the order of the messages above; variables are found with the existing `_VARIABLE` regex in both parts. `active_template` imports `PromptTemplate` inside the function if a module-level import would cycle.

- [ ] **Step 4: Run the tests to see them pass**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prompt_checks.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/prompt.py backend/tests/translation/test_prompt_checks.py
git commit -m "feat: template text, per-stage variables and the save check"
```

---

### Task 2: Every stage builder takes a template text

**Files:**
- Modify: `backend/app/translation/pipeline.py` (`_request`, `build_request`, `_build_draft_request`), `review.py` (`build_review_request`), `fluency.py` (`build_fluency_request`), `autofix.py` (`build_autofix_request`), `escalate.py` (`build_escalate_request`)
- Test: `backend/tests/translation/test_builder_templates.py`

**Interfaces:**
- Consumes: `TemplateText`, `active_template`, `STAGE_VARIABLES` (Task 1).
- Produces: each of `build_request(db, project, chunk, config, *, template=None)`, `build_review_request(..., template: TemplateText | None = None)`, `build_fluency_request(...)`, `build_autofix_request(...)`, `build_escalate_request(...)` gains a keyword `template: TemplateText | None = None`; `None` means `active_template(db, stage)`. `_request` takes the same keyword. The pipeline's `_build_*_request` wrappers pass nothing, so runs are unchanged.

- [ ] **Step 1: Write the failing tests**

```python
STAGES = ["draft", "review", "fluency", "autofix", "escalate"]

@pytest.mark.parametrize("stage", STAGES)
def test_builder_renders_the_given_text_not_the_row(stage, imported_lines, db, project):
    line = translated_line(db)  # helper: one line with a translation and, for autofix, a QC issue
    req = build_for(stage, db, project, line, TemplateText("SYS-X", "USER-X {{lines}}"))
    assert req.system == "SYS-X" and req.user.startswith("USER-X ")

@pytest.mark.parametrize("stage", STAGES)
def test_stage_variables_match_what_the_builder_fills(stage, imported_lines, db, project):
    line = translated_line(db)
    every = " ".join(f"{{{{{name}}}}}" for name in STAGE_VARIABLES[stage])
    build_for(stage, db, project, line, TemplateText("s", every))  # no KeyError
    with pytest.raises(KeyError):
        build_for(stage, db, project, line, TemplateText("s", every + " {{" + next(iter(VARIABLES - STAGE_VARIABLES[stage]), "zzz") + "}}"))

def test_no_template_still_reads_the_active_row(...):  # one stage is enough: review
    ...
```

`build_for(stage, ...)` is a test helper mapping a stage name to its builder (review with `ignore_reviews=True`). For a stage whose set equals `VARIABLES` the second half uses an undeclared name (`zzz`), which also raises `KeyError` in `render`.

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_builder_templates.py -v`
Expected: FAIL with `TypeError: ... unexpected keyword argument 'template'`.

- [ ] **Step 3: Add the `template` keyword to the five builders and `_request`/`build_request`, replacing each builder's own `PromptTemplate` query with `template or active_template(db, stage)`**

`pipeline.py:102` used `.one()`; it now reads the oldest active row like the others (a duplicate active draft row no longer raises). Adjust `STAGE_VARIABLES["escalate"]` in Task 1's constant if the drift test shows a different set.

- [ ] **Step 4: Run the new tests and the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all pass (the earlier 1,877 plus the new ones; 2 skipped).

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation backend/tests/translation/test_builder_templates.py
git commit -m "refactor: stage builders take a template text, one shared active-template lookup"
```

---

### Task 3: One line's request, and random lines

**Files:**
- Create: `backend/app/translation/studio.py`
- Test: `backend/tests/translation/test_studio.py`

**Interfaces:**
- Consumes: the builders' `template` keyword (Task 2), `parser_config` (`app/projects.py`).
- Produces:
  - `STUDIO_STAGES = ("draft", "review", "fluency", "autofix", "escalate")`
  - `class NotRenderable(ValueError)` with messages `line has no source` and `line has no translation`.
  - `build_studio_request(db: Session, project: Project, stage: str, line: Line, template: TemplateText) -> ChunkRequest`: checks the structural reasons (no source for any stage; no translation for every stage but draft), then calls the stage's builder with `chunk=[line]`, `config=parser_config(project)`, `template=template`, and for review `ignore_reviews=True`. Never assigns to an ORM attribute.
  - `random_line_ids(db: Session, stage: str, count: int = 5, rng: random.Random | None = None) -> list[int]`: up to `count` random ids from the stage's pool: draft, lines with a non-empty source; review and fluency, lines with a translation; auto-fix, lines with a translation and `qc_status != "clean"`; escalate, `status == "drafted"` lines with a non-empty `flags` list or `qc_status != "clean"`. Fewer when the pool is smaller; `[]` when empty.

- [ ] **Step 1: Write the failing tests**

```python
def test_review_request_carries_earlier_even_after_a_review_answer(...):
    # line with a fluency revision after a review keep answer: earlier_text needs ignore_reviews
    req = build_studio_request(db, project, "review", line, active_template(db, "review"))
    assert '"earlier"' in req.user and '"changed_by": "fluency"' in req.user

def test_one_line_per_request(...):
    req = build_studio_request(db, project, "draft", line, active_template(db, "draft"))
    assert req.line_ids == (line.id,)

def test_untranslated_line_is_refused_except_for_draft(...):
    with pytest.raises(NotRenderable, match="line has no translation"):
        build_studio_request(db, project, "review", untranslated, active_template(db, "review"))
    build_studio_request(db, project, "draft", untranslated, active_template(db, "draft"))

def test_render_leaves_no_pending_change(...):
    build_studio_request(db, project, "escalate", line, active_template(db, "escalate"))
    assert not db.dirty and not db.new

def test_random_line_ids_per_stage_pool(...):
    # autofix pool: only translated lines with a QC issue; at most 5; [] when none
    ...
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_studio.py -v`
Expected: FAIL with ImportError on `app.translation.studio`.

- [ ] **Step 3: Implement `studio.py`**

- [ ] **Step 4: Run them to see them pass**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_studio.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/studio.py backend/tests/translation/test_studio.py
git commit -m "feat: build one line's prompt for a stage from template text; random lines per stage"
```

---

### Task 4: A runner by name

**Files:**
- Modify: `backend/app/translation/pipeline.py` (`runner_for`), `backend/app/translation/agy_runner.py`
- Test: `backend/tests/translation/test_runner_named.py`

**Interfaces:**
- Produces:
  - `runner_named(settings: Settings, name: str) -> Runner`: the configured runner of that name; `LookupError(f"no runner named {name}")` when none; `AgyPathError(NO_AGY)` when it is agy and agy is not found. `runner_for` keeps its behaviour and calls it.
  - `prompt_limit(settings: Settings, name: str) -> int | None`: `MAX_PROMPT_CHARS` (30,000) for an agy runner, `None` for an API runner; `LookupError` for an unknown name.
  - `NO_USABLE_ENTRY = "agy reply had no usable entry"` in `agy_runner.py`, used where that message is raised today, so a try can tell an unreadable reply from another runner error.

- [ ] **Step 1: Write the failing tests** (`runner_named` returns an `ApiRunner` for an API config and raises `LookupError` for an unknown name; `prompt_limit` is 30,000 for agy and `None` for API; `runner_for` still falls back from autofix to draft.)
- [ ] **Step 2: Run them to see them fail** — `cd backend && .venv/bin/python -m pytest tests/translation/test_runner_named.py -v`, expected ImportError.
- [ ] **Step 3: Implement `runner_named` and `prompt_limit`; make `runner_for` resolve the name and call `runner_named`; add `NO_USABLE_ENTRY`.**
- [ ] **Step 4: Run the new tests and `tests/translation/test_pipeline.py tests/api/test_jobs_api.py`** — expected PASS.
- [ ] **Step 5: Commit** — `git commit -m "refactor: resolve a runner by name; agy's prompt limit and no-usable-entry message as constants"`

---

### Task 5: Tries in server memory

**Files:**
- Create: `backend/app/translation/studio_try.py`
- Test: `backend/tests/translation/test_studio_try.py`

**Interfaces:**
- Consumes: `build_studio_request`, `NotRenderable` (Task 3); `Runner`, `RunnerError`, `RunnerResult` (`runners.py`); `NO_USABLE_ENTRY` (Task 4); `owned_by`, `kill_owned` (`app/core/proc.py`).
- Produces:
  - `@dataclass(frozen=True) class TryCell: line_id: int; column: int; status: str; action: str | None = None; text: str | None = None; note: str | None = None; detail: str | None = None; reason: str | None = None; tokens_in: int | None = None; tokens_out: int | None = None`. `status` is one of `pending`, `done`, `no_answer`, `failed`, `cancelled`.
  - `start_try(ctx: ProjectContext, stage: str, line_ids: list[int], runner: Runner, templates: list[TemplateText]) -> str`: returns a new try id (`uuid4().hex`), creates one `pending` cell per (line, column), and runs the cells in a background thread through a `ThreadPoolExecutor(runner.max_concurrency)`.
  - `get_try(try_id: str) -> dict | None`: `{"id", "stage", "done": bool, "cells": [asdict(cell), ...]}`; `None` when unknown.
  - `stop_try(try_id: str) -> bool`: sets the stop flag, calls `kill_owned` on the try's owner, marks every `pending` cell `cancelled`; `False` when unknown.
- Behaviour each worker follows: skip (leave `cancelled`) if the stop flag is set; else `with owned_by((f"try:{slug}", n))` (n a per-process counter), open its own `ctx.Session()`, build the request, close the session before calling the runner, call `runner.translate(req)` once. Map the outcome: an entry for the line → `done` with `action = reply.extra.get("action")`, `text`, `note`, tokens; no entry → `no_answer`; `RunnerError` whose message is `NO_USABLE_ENTRY` → `no_answer` with `detail = error.detail`; `RunnerError` with `reason == "blocked"` → `failed`, `reason="blocked"`, `detail` = its message; any other `RunnerError` → `failed` with the message; `NotRenderable` → `failed` with its message. A result that arrives after a stop is dropped (the cell stays `cancelled`).
- Cells are replaced, never mutated (`dataclasses.replace`), under one module lock. Keep the 20 newest tries and drop older ones (`# ponytail: the 20 newest tries in memory; drop on poll timeout if memory matters`).

- [ ] **Step 1: Write the failing tests**

```python
def test_two_columns_run_each_line_once_per_template(ctx_with_lines):
    runner = RecordingRunner()  # replies {"action": "keep", "note": "n"} per id, records each request
    try_id = start_try(ctx, "review", [a, b], runner, [saved, edit])
    wait_done(try_id)
    cells = get_try(try_id)["cells"]
    assert len(runner.requests) == 4 and {c["status"] for c in cells} == {"done"}
    assert {r.system for r in runner.requests} == {saved.system, edit.system}

def test_try_writes_nothing(ctx_with_lines):
    before = snapshot(db)  # counts of Revision, AiResponse, JobEvent, Job, and each line's translation/status/flags
    ... run a try ...
    assert snapshot(db) == before

def test_missing_entry_is_no_answer_and_unreadable_keeps_detail(...): ...
def test_blocked_is_failed_with_reason(...): ...

def test_stop_cancels_unstarted_cells_and_kills_by_try_owner(monkeypatch, ...):
    runner = BlockingRunner(max_concurrency=1)  # first call waits on an Event
    try_id = start_try(ctx, "draft", [a, b, c], runner, [saved])
    runner.started.wait(1)
    killed = []; monkeypatch.setattr(studio_try, "kill_owned", killed.append)
    assert stop_try(try_id)
    runner.release.set(); wait_done(try_id)
    cells = get_try(try_id)["cells"]
    assert [c["status"] for c in cells] == ["cancelled"] * 3 and len(runner.requests) == 1
    assert killed and killed[0][0] == f"try:{ctx.slug}"
```

- [ ] **Step 2: Run them to see them fail** — `cd backend && .venv/bin/python -m pytest tests/translation/test_studio_try.py -v`, expected ImportError.
- [ ] **Step 3: Implement `studio_try.py`.**
- [ ] **Step 4: Run them to see them pass, five times in a row to catch thread-timing flakes** — `cd backend && for i in 1 2 3 4 5; do .venv/bin/python -m pytest tests/translation/test_studio_try.py -q || break; done`, expected PASS each time.
- [ ] **Step 5: Commit** — `git commit -m "feat: run a prompt try in server memory, stoppable, writing nothing"`

---

### Task 6: Prompts API: read, save, render, random lines

**Files:**
- Create: `backend/app/api/prompts.py`
- Modify: `backend/app/main_app.py` (include the router with `Depends(require_session)`, as the others)
- Test: `backend/tests/api/test_prompts_api.py`

**Interfaces:**
- Consumes: Tasks 1, 3, 4; `project_ctx`, `_project` (`app/api/projects.py`); the 409 check pattern of `api/qc.py` (`_refuse_if_pipeline_running`; move it to a shared place such as `app/queries.py` and import it in both, rather than copying it).
- Produces (prefix `/api/projects/{slug}/prompts`; an unknown stage is 404 `unknown stage`):
  - `GET ""` → `{"stages": {stage: {"system", "user", "default_system", "default_user", "is_default": bool, "variables": [...chips in order]}}}` for the five `STUDIO_STAGES`.
  - `PUT "/{stage}"` body `{"system": str, "user": str}` → 409 during a pipeline run (the global detail text); 422 with `check_template`'s message; else writes both texts to the oldest active row and returns the stage's entry as in GET.
  - `POST "/{stage}/render"` body `{"line_id": int, "system": str, "user": str, "runner": str | None}` → `{"system": str, "user": str, "chars": int, "limit": int | None}` where `chars` is `ChunkRequest.prompt_chars` and `limit` is `prompt_limit(...)` when `runner` is given, else `None`. 404 `line not found`; 409 with the `NotRenderable` message; 422 when the text uses a variable the stage does not supply (run `check_template` first, so a half-typed template gets a readable reason instead of a `KeyError`).
  - `GET "/{stage}/random-lines"` → `{"line_ids": [...]}`.

- [ ] **Step 1: Write the failing tests**: GET lists five stages with `is_default` true on a new project; PUT saves, then GET shows `is_default` false; PUT with `{{box}}` on review is 422 with `unknown variable for review: box`; PUT is 409 for a job in each of `queued`, `running`, `paused` with `options={"pipeline": True}`; render returns the text with the edit and `chars`; render with an agy runner name returns `limit` 30000; render of a missing line is 404 and of an untranslated line on review is 409; render does not change `GET` (the row is untouched); random-lines on auto-fix with no QC issue returns `[]`; an unknown stage is 404.
- [ ] **Step 2: Run them to see them fail** — `cd backend && .venv/bin/python -m pytest tests/api/test_prompts_api.py -v`, expected 404s.
- [ ] **Step 3: Implement `api/prompts.py`, move the run check to a shared helper, include the router.**
- [ ] **Step 4: Run the new tests and `tests/api/test_qc_api.py`** — expected PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat: prompts API to read, save, render and pick random lines"`

---

### Task 7: Prompts API: try, poll, stop

**Files:**
- Modify: `backend/app/api/prompts.py`
- Test: `backend/tests/api/test_prompts_try_api.py`

**Interfaces:**
- Consumes: `start_try`, `get_try`, `stop_try` (Task 5); `runner_named` (Task 4).
- Produces:
  - `POST "/{stage}/try"` body `{"line_ids": list[int], "runner": str, "templates": [{"system", "user"}, ...]}` → `{"id": str}`. Line ids are de-duplicated in order; empty or more than 20 → 422; `templates` empty or more than 2 → 422; each template passes `check_template` or 422; any id that is not a line → 404 `line not found`; an unknown runner → 404 `no runner named {name}`; agy not found → 409 with `NO_AGY`. Allowed while a pipeline run is active.
  - `GET "/{stage}/try/{try_id}"` → `get_try(...)`, or 404 `try not found`; a try of another project slug is also 404.
  - `POST "/{stage}/try/{try_id}/stop"` → `{"stopped": true}`, or 404.

- [ ] **Step 1: Write the failing tests** with `FakeRunner` patched in through `runner_named` (monkeypatch `app.api.prompts.runner_named`): a two-template try on two lines finishes with four `done` cells; duplicates collapse (`[1, 1, 2]` makes 2 lines); 21 ids → 422; 3 templates → 422; a missing id → 404; an unknown runner → 404; a try during a `running` pipeline job is accepted; stop returns `{"stopped": true}` and the try ends `done`; polling another project's try id is 404; after the try, no `Revision`, `AiResponse`, `JobEvent` or `Job` row was added.
- [ ] **Step 2: Run them to see them fail** — `cd backend && .venv/bin/python -m pytest tests/api/test_prompts_try_api.py -v`.
- [ ] **Step 3: Implement the three routes.**
- [ ] **Step 4: Run the whole backend suite** — `cd backend && .venv/bin/python -m pytest -q`, expected all pass.
- [ ] **Step 5: Commit** — `git commit -m "feat: prompts API to start, poll and stop a try"`

---

## After the last task

- Final whole-branch review (sonnet), with the Review Focus list in the brief and an offline probe: start a try on a fake runner that sleeps, stop it, and check no thread or process is left and no row was written.
- M3d1 changes no screen and no run, so it has no D.C.5 field check of its own; M3d2's field check covers both. Merge M3d1 to `main` only together with M3d2, or merge it alone if the owner prefers (the API is unused until M3d2).
