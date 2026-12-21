# Grouped Escalate Calls Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Escalate sends up to 5 lines of one file per call (first to last at most 20 lines apart), with one view of the scene. A project setting chooses the group size from 1 to 5, and 1 gives today's requests byte for byte.

**Architecture:**
- `make_escalate_chunks` groups the selected lines.
- `build_escalate_request` gets a second path for pieces of 2 or more lines, on a new `escalate_group` template stage, with a budget that depends on whether the runner caps its prompt.
- The pipeline passes the groups in, splits a group that is over budget, and skips the blocked-ladder steps for a multi-line piece.
- Prompt Studio gains a tab, and Settings > Pipeline a select.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy and SQLite (backend); React, Vite and Tailwind (frontend); pytest, vitest and Playwright.

**Spec:** `docs/superpowers/specs/2026-12-21-escalate-grouping-design.md` (read it with this plan). **Reference implementation:** the pilot harness `.superpowers/escalate-grouping/escgroup.py`: `group_lines`, `candidate_templates` (`SYSTEM_EDITS`, `USER_EDITS`) and `build_group_request`. It is git-ignored but present in this checkout.

## Global Constraints

- `ESCALATE_GROUP_SPAN = 20`; group size 1 to 5, default 5; `ESCALATE_GROUP_MAX_CHARS = 60_000`.
- A one-line piece renders byte-identical to today on every runner and at every group size.
- The grouped default template is today's `ESCALATE_SYSTEM`/`ESCALATE_USER` with exactly the pilot's anchored edits. It must equal `records/esc5-system.txt` and `records/esc5-user.txt` (copied into test fixtures in Task 2).
- `open_db` adds new columns and seeds new template rows (no migration tool).
- UI copy: the label is "Escalate lines per call" and the tab is "Escalate (grouped)". No helper or explainer text under either (owner rule: labels, data and actions only).
- Tests first in every task. Commit messages `<type>: <description>`.
- Never call `open_db` against a live project.

## Review Focus

1. **A group whose lines sit at ordinals far apart in a long file but within 20:** the span block holds every live line between them, and lines that no longer parse are left out. Pinned in Task 3: `test_group_span_skips_lines_that_no_longer_parse`.
2. **An owner-edited `escalate` template:** one-line pieces use it, and grouped pieces use `escalate_group`, never a copy of it. Pinned in Task 3: `test_edited_single_template_governs_only_one_line_pieces`.
3. **Group size changed during a run:** the stage reads it once at start. Pinned in Task 5: `test_group_size_is_read_once_per_stage`.
4. **A two-line half produced by an over-budget split on a capped runner still over budget:** it splits again down to singles, and only a single line fails with `ESCALATE_TOO_LONG`. Pinned in Task 5: `test_over_budget_group_splits_to_singles`.
5. **Prompt Studio on a line whose only neighbour is outside the 20-line span:** `NotRenderable` with the exact message. Pinned in Task 6: `test_grouped_tab_refuses_a_line_without_a_neighbour`.

---

### Task 1: Grouping rule

**Files:**
- Modify: `backend/app/translation/escalate.py` (constants near `ESCALATE_CHUNK_SIZE`, line 32)
- Test: `backend/tests/translation/test_escalate_chunks.py` (new)

**Interfaces:**
- Produces: `ESCALATE_GROUP_SPAN: int = 20`, `ESCALATE_GROUP_MAX: int = 5`, and `make_escalate_chunks(lines: list[Line], size: int, span: int = ESCALATE_GROUP_SPAN) -> list[list[Line]]`.

- [ ] **Step 1: Write the failing tests.** Use plain objects with `file_id` and `ordinal` (`types.SimpleNamespace`).
  - `test_groups_hold_one_file`: lines in files 1 and 2, all close together, never share a group.
  - `test_group_holds_at_most_size_lines`: ordinals 1 to 7, size 5, gives `[[1..5], [6, 7]]`.
  - `test_a_line_past_the_span_starts_a_group`: ordinals 1, 5, 21, 22 with span 20 give `[[1, 5, 21], [22]]`, because 21 − 1 = 20 is inside and 22 − 1 = 21 is outside.
  - `test_size_one_matches_make_chunks`: `make_escalate_chunks(lines, 1)` equals `make_chunks(lines, 1)` (from `chunker.py`) on a shuffled mixed-file input.
  - `test_output_is_in_file_and_position_order`: shuffled input comes back sorted by `(file_id, ordinal)`.
- [ ] **Step 2: Run it.** `cd backend && .venv/bin/python -m pytest tests/translation/test_escalate_chunks.py -q`. Expected: FAIL (ImportError).
- [ ] **Step 3: Implement `make_escalate_chunks`** in `escalate.py`, porting the harness's `group_lines` with `size` and `span` as parameters.
- [ ] **Step 4: Run it again.** Expected: 5 passed.
- [ ] **Step 5: Commit.** `feat: group Escalate lines of one file by size and span`

### Task 2: The `escalate_group` template stage

**Files:**
- Modify: `backend/app/translation/prompt.py`: add `span` to `VARIABLES` and `_VARIABLE_ORDER` (after `lines`), add `STAGE_VARIABLES["escalate_group"]`, add `ESCALATE_GROUP_SYSTEM`/`ESCALATE_GROUP_USER`, and add a `DEFAULT_TEMPLATES["escalate_group"]` entry.
- Modify: `backend/app/db/session.py:85`: `_seed_template(maker, "escalate_group")` after `"escalate"`.
- Create: `backend/tests/translation/fixtures/esc5-system.txt` and `esc5-user.txt`, copied from `.superpowers/escalate-grouping/records/`.
- Test: `backend/tests/translation/test_escalate_template.py` (extend)

**Interfaces:**
- Produces:
  - `grouped_escalate_templates(system: str, user: str) -> tuple[str, str]`, which applies the harness's `SYSTEM_EDITS` and `USER_EDITS` and raises `ValueError` naming the anchor when one is not found exactly once;
  - the constants `ESCALATE_GROUP_SYSTEM, ESCALATE_GROUP_USER = grouped_escalate_templates(ESCALATE_SYSTEM, ESCALATE_USER)`;
  - `STAGE_VARIABLES["escalate_group"] = STAGE_VARIABLES["escalate"] | {"span"}`;
  - `DEFAULT_TEMPLATES["escalate_group"] = ("Default escalate (grouped)", ESCALATE_GROUP_SYSTEM, ESCALATE_GROUP_USER)`.

- [ ] **Step 1: Write the failing tests.**
  - `test_grouped_default_equals_the_measured_template`: `ESCALATE_GROUP_SYSTEM == fixture("esc5-system.txt")` and the same for the user part.
  - `test_grouped_edits_fail_on_a_missing_anchor`: `pytest.raises(ValueError, match="anchor")` for `grouped_escalate_templates("no anchors", ESCALATE_USER)`.
  - `test_span_is_a_grouped_variable_only`: `"span" in STAGE_VARIABLES["escalate_group"]` and `"span" not in STAGE_VARIABLES["escalate"]`. `validate("escalate", ...)` on a template containing `{{span}}` reports it as unknown, the way an unknown variable is reported today; find that call in `test_prompt_checks.py`.
  - `test_open_db_seeds_the_grouped_template` (in `tests/test_projects_store.py` or beside the existing seed tests): a fresh database has one active `escalate_group` row with the default text, and reopening it does not add a second.
- [ ] **Step 2: Run it.** `cd backend && .venv/bin/python -m pytest tests/translation/test_escalate_template.py tests/translation/test_prompt_checks.py -q`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** as in the Interfaces block. Keep the edit list as module data in `prompt.py`.
- [ ] **Step 4: Run it again,** plus `tests/test_projects_store.py`. Expected: all pass.
- [ ] **Step 5: Commit.** `feat: escalate_group template stage with the measured grouped wording`

### Task 3: The grouped request and the budget by runner

**Files:**
- Modify: `backend/app/translation/escalate.py`: `build_escalate_request` and `over_budget`, plus a new `ESCALATE_GROUP_MAX_CHARS = 60_000`.
- Modify: `backend/app/translation/agy_runner.py`: the class attribute `prompt_cap = MAX_PROMPT_CHARS` on `AgyRunner`.
- Test: `backend/tests/translation/test_escalate_request.py` (extend)

**Interfaces:**
- Consumes: Task 2's `escalate_group` template; `active_template(db, "escalate_group")`.
- Produces:
  - `build_escalate_request(db, project, chunk, config, *, history_lines=None, characters=True, template=None, group_template=None, judge_on=False, capped=True) -> ChunkRequest`. A one-item `chunk` takes today's path untouched and ignores `group_template` and `capped`. Two or more items take the grouped path.
  - `over_budget(request: ChunkRequest, limit: int = ESCALATE_PROMPT_BUDGET) -> bool`.
  - `runner_prompt_cap(runner) -> int | None`, which is `getattr(runner, "prompt_cap", None)`.

- [ ] **Step 1: Write the failing tests,** on a seeded project of the kind the existing `test_escalate_request.py` builds.
  - `test_one_line_piece_is_byte_identical`: for one line, the request equals the request built before this task. Save a golden copy of `system`, `user`, `line_ids` and `window` for the existing test fixture first (record it from `main` before changing the code). Check it with `capped=True` and `capped=False`, and with a `group_template` given.
  - `test_group_renders_span_marks_and_boxes`: three drafted lines at ordinals 10, 14 and 18 of one file. `request.line_ids == (ids…)`. The user part holds `[#<id>]` once for each target and none for lines 11 to 17. The `lines` JSON parsed from the user part has a `box` on every item. Each target has its restore block when it has one.
  - `test_group_span_skips_lines_that_no_longer_parse`: a line between the targets whose source no longer parses is absent from the span block.
  - `test_capped_group_fits_the_budget`: with long scene text, `capped=True` gives `prompt_chars <= ESCALATE_PROMPT_BUDGET`, and history and preview are trimmed from the far ends down to `ESCALATE_MIN_BEFORE`/`ESCALATE_MIN_AFTER`.
  - `test_uncapped_group_keeps_a_single_lines_context`: with `capped=False`, the group's `window` equals the one-line request's `window` for its first line, and `prompt_chars` may pass `ESCALATE_PROMPT_BUDGET` but stays at or under `ESCALATE_GROUP_MAX_CHARS`.
  - `test_edited_single_template_governs_only_one_line_pieces`: an edited `escalate` row changes one-line requests and leaves grouped requests on `escalate_group`.
  - `test_group_template_override_reaches_grouped_pieces`: a `group_template=` with a marker string shows in a grouped request.
  - `test_unknown_variable_in_group_template_raises`: `{{nope}}` in the group template raises `KeyError`, as `render` does for the one-line template.
  - `test_agy_runner_reports_its_prompt_cap`: `AgyRunner.prompt_cap == MAX_PROMPT_CHARS`. `runner_prompt_cap(FakeRunner())` is None.
- [ ] **Step 2: Run it.** `cd backend && .venv/bin/python -m pytest tests/translation/test_escalate_request.py -q`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement the grouped path** by porting the harness's `build_group_request` into `escalate.py` as a private `_build_group_request`, called from `build_escalate_request` when `len(chunk) > 1`. Two differences from the harness:
  - **Room.** With `capped=True`, room is `ESCALATE_PROMPT_BUDGET − render_request([], []).prompt_chars`, as in the harness. With `capped=False`, room is `ESCALATE_PROMPT_BUDGET` minus the fixed part of the one-line request for `chunk[0]`, which is `build_escalate_request` of `[chunk[0]]` with empty history and preview. The trim stops at `ESCALATE_MIN_BEFORE`/`ESCALATE_MIN_AFTER` in both cases.
  - **Template.** Use `group_template or active_template(db, "escalate_group")`. `over_budget` gains the `limit` parameter. Add `prompt_cap` to `AgyRunner` and `runner_prompt_cap` to `escalate.py`.
- [ ] **Step 4: Run it again,** plus the whole `tests/translation/test_escalate_*.py`. Expected: all pass.
- [ ] **Step 5: Commit.** `feat: grouped Escalate request with a budget by runner`

### Task 4: The group size setting (backend)

**Files:**
- Modify: `backend/app/db/models.py:86`, beside `check_rereview_restores`: `escalate_group_size: Mapped[int] = mapped_column(Integer, default=5, server_default="5")`.
- Modify: `backend/app/api/projects.py:98-100`: `escalate_group_size: int | None = Field(default=None, ge=1, le=5)` in the PATCH body, applied as `check_rereview_restores` is. It is returned wherever `check_rereview_restores` is returned.
- Test: `backend/tests/api/test_projects_api.py` (extend) and `backend/tests/test_projects_store.py`.

**Interfaces:**
- Produces: `Project.escalate_group_size: int`, and the `escalate_group_size` field in project replies.

- [ ] **Step 1: Write the failing tests.**
  - `test_escalate_group_size_defaults_to_5`.
  - `test_patch_sets_escalate_group_size`: 1 and 5 save and read back.
  - `test_patch_refuses_escalate_group_size_out_of_range`: 0 and 6 give 422.
  - `test_open_db_adds_escalate_group_size_as_5`: an old database without the column gets 5.
- [ ] **Step 2: Run it.** Expected: FAIL.
- [ ] **Step 3: Implement** the column and the PATCH field.
- [ ] **Step 4: Run it again.** Expected: pass.
- [ ] **Step 5: Commit.** `feat: per-project Escalate group size`

### Task 5: Pipeline wiring

**Files:**
- Modify: `backend/app/translation/pipeline.py`:
  - `_start_queued_stage` (line ~1705) and `_prepare_pipeline_stage` (line ~1636) gain `chunks: list[list[Line]] | None = None`. When given, it is used instead of `make_chunks(lines, chunk_size)`; when None, behaviour is unchanged.
  - The escalate branch (line ~1866) reads `size = db.get(Project, ctx.slug).escalate_group_size` once and passes `chunks=make_escalate_chunks(lines, size)`, with `chunk_size=size` for the queued log.
  - `build_request=partial(_build_escalate_request, capped=runner_prompt_cap(runner) is not None)`. `_build_escalate_request` (line ~217) gains `capped: bool = True` and passes it on.
  - `_chunk` (line ~1563): when an Escalate request is over its limit and the chunk has more than one line, call `_chunk` on each half from `ladder.split(chunk)` with the same `index` and return. The limit is `ESCALATE_GROUP_MAX_CHARS` for an uncapped runner with more than one line, else `ESCALATE_PROMPT_BUDGET`. A single line keeps today's `ESCALATE_TOO_LONG` failure.
  - `_solve` (line ~886): `steps = () if run.stage == "escalate" and len(piece) > 1 else (run.blocked_steps if first or len(piece) == 1 else ())`.
- Test: `backend/tests/translation/test_pipeline_escalate.py` (extend)

**Interfaces:**
- Consumes: `make_escalate_chunks` (Task 1), `build_escalate_request(..., capped=)`, `over_budget(request, limit)`, `runner_prompt_cap`, `ESCALATE_GROUP_MAX_CHARS` (Task 3), and `Project.escalate_group_size` (Task 4).

- [ ] **Step 1: Write the failing tests** with the existing pipeline test fakes (`tests/fakes.py` `FakeRunner` and `FlakyRunner`). `FakeRunner` answers `EN{id}`; give it Escalate's `extra={"action": "keep"}` the way the existing `test_pipeline_escalate.py` does.
  - `test_grouped_escalate_makes_one_call_per_group`: 6 flagged lines at ordinals 1, 3, 5, 7, 9 and 40, size 5. The runner gets 2 requests, with line ids `(1..9 group)` and `(40,)`, and each line gets one `AiResponse(stage="escalate")`. The queued log reads `"Escalate: 6 lines, 2 chunks of up to 5 lines"`.
  - `test_size_one_requests_match_today`: with size 1, the requests (system, user, line ids) equal those from a run on `main`'s behaviour. Compare against one-line `build_escalate_request` output per line.
  - `test_group_size_is_read_once_per_stage`: changing `escalate_group_size` after the stage starts (change it inside the fake runner's first call) does not change the chunks of that run.
  - `test_over_budget_group_splits_to_singles`: with a capped fake runner (`prompt_cap = 30_000`) and source text long enough that a 4-line group and its 2-line halves go over, every line ends up answered by a one-line call or failed with `ESCALATE_TOO_LONG`, and none is failed as a group.
  - `test_blocked_group_splits_without_ladder_steps`: a `FlakyRunner` that raises `RunnerError(reason="blocked")` for any request with more than one line id, and no fallback set. No `JobEvent` message contains "Retrying" for a multi-line piece. The halves are grouped requests and the single lines get today's ladder.
  - `test_blocked_group_goes_whole_to_the_fallback`: the same with a fallback runner. The fallback receives the whole group's line ids in one request.
  - `test_group_reply_missing_a_line_retries_only_it`: the runner leaves one id out, and the retry request holds only that id.
  - `test_quota_on_a_group_sends_all_its_lines_to_the_fallback`: a `RunnerError(reason="quota", reset_s=None)` with a fallback, and the project's `quota_action` is `fallback`. Every line in the group is answered by the fallback.
  - `test_one_refusal_leaves_the_neighbours_alone`: a group where one line's rewrite fails QC (an over-long text). That line is flagged, and the other lines' keeps are saved.
- [ ] **Step 2: Run it.** `cd backend && .venv/bin/python -m pytest tests/translation/test_pipeline_escalate.py -q`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the changes listed under Files.
- [ ] **Step 4: Run the backend suite.** `cd backend && .venv/bin/python -m pytest -n auto -q`. Expected: only the known failures (the nine Siglus tests, `test_xp3_brute_is_bundled_with_its_license_and_provenance`, and the flakes listed in AGENTS.md, which pass alone).
- [ ] **Step 5: Commit.** `feat: Escalate runs grouped chunks, splits over-budget and blocked groups`

### Task 6: Prompt Studio's grouped tab (backend)

**Files:**
- Modify: `backend/app/translation/studio.py`:
  - add `"escalate_group"` to `STUDIO_STAGES` and a builder to `_BUILDERS`;
  - `build_studio_request` gains `capped: bool = True` and passes it to the grouped builder;
  - the `random_line_ids` pool for `escalate_group` keeps only lines whose Escalate chunk has two or more lines.
- Modify: `backend/app/api/prompts.py`: the render and try routes pass `capped`. It is true unless the project's `escalate` stage slot names a runner whose `prompt_limit(settings, name)` is None.
- Test: `backend/tests/translation/test_studio.py` and `backend/tests/api/test_prompts_api.py` (extend)

**Interfaces:**
- Produces:
  - `studio_group(db: Session, project: Project, line: Line) -> list[Line]`, the chunk holding `line` from `make_escalate_chunks(select_escalate_lines(db, {"file_ids": [line.file_id]}, {"escalate_again": True})[0], project.escalate_group_size)`;
  - `GROUP_NOT_RENDERABLE = "No other Escalate line within 20 lines."`.

- [ ] **Step 1: Write the failing tests.**
  - `test_grouped_tab_renders_the_lines_group`: two flagged lines 5 apart. Rendering `escalate_group` for the first gives `line_ids` with both, and uses the given template text.
  - `test_grouped_tab_refuses_a_line_without_a_neighbour`: a flagged line whose nearest other flagged line is 25 away raises `NotRenderable(GROUP_NOT_RENDERABLE)`.
  - `test_grouped_random_pool_picks_grouped_lines`: `random_line_ids(db, "escalate_group")` returns only ids from groups of 2 or more.
  - `test_prompts_api_lists_escalate_group`: `GET /prompts` holds `escalate_group` with the default text. `PUT` saves an edited template.
- [ ] **Step 2: Run it.** Expected: FAIL.
- [ ] **Step 3: Implement** as in the Interfaces block. `_stage(stage)` in `prompts.py` already accepts any member of `STUDIO_STAGES`.
- [ ] **Step 4: Run it again.** Expected: pass.
- [ ] **Step 5: Commit.** `feat: Prompt Studio tab for grouped Escalate`

### Task 7: Frontend, known limits and handoff

**Files:**
- Modify: `frontend/src/types.ts:868-871`:
  - add `'escalate_group'` to `PromptStage` and `PROMPT_STAGES`, after `'escalate'`;
  - `STAGE_LABELS.escalate_group = 'Escalate (grouped)'`;
  - add `escalate_group_size: number` to the project type, beside `check_rereview_restores`;
  - add it to `frontend/src/test/factories.ts`.
- Modify: `frontend/src/components/settings/PipelineStages.tsx`:
  - a new prop `escalateGroupSize = 5`;
  - a `<select>` labelled "Escalate lines per call", options 1 to 5, beside the "Check re-review restores" control. It saves at once through `updateProject(slug, { escalate_group_size })` and is disabled when the Escalate slot is Off.
  - `frontend/src/pages/settings/PipelinePage.tsx` passes it in, as it does `checkRereviewRestores`.
- Modify: `docs/known-limits.md`: a "Grouped Escalate" section with the spec's Limits.
- Modify: `AGENTS.md`: a status entry for this part.
- Test: `frontend/src/components/settings/PipelineStages.test.tsx` (extend); the e2e sweep `frontend/e2e/layout.spec.ts` (run only).

- [ ] **Step 1: Write the failing tests.**
  - `saves the Escalate lines per call`: choosing 3 calls `updateProject` with `{ escalate_group_size: 3 }` and shows 3.
  - `disables Escalate lines per call when Escalate is Off`.
  - Prompt Studio shows an "Escalate (grouped)" tab. Extend the existing Prompt Studio tab test that lists `STAGE_LABELS`.
- [ ] **Step 2: Run it.** `cd frontend && npx vitest run src/components/settings/PipelineStages.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement** the type, the select and the label.
- [ ] **Step 4: Verify.** `cd frontend && npm test && npm run build && npm run lint && npm run e2e`. Expected: all pass, and lint shows only the three existing warnings.
- [ ] **Step 5: Write** the known-limits section and the AGENTS.md entry (what was built, the test counts, and the field check from the spec).
- [ ] **Step 6: Commit.** `feat: Escalate lines per call setting and grouped tab label`, then `docs: grouped Escalate limits and handoff`.
