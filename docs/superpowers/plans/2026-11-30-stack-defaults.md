# Stacked translation defaults: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** make the stacked pilot's guide, Review, Fluency brief and Fluency unit the defaults for every project.

**Architecture:**
- The defaults are text constants and a markdown file; `open_db` upgrades untouched templates.
- The Fluency stage caps its chunk size and widens its context in code.

**Tech stack:** Python 3.12+, SQLAlchemy, pytest.

**Spec:** `docs/superpowers/specs/2026-11-30-stack-defaults-design.md`.

## Global constraints

- The texts are byte-equal to the pilot's:
  - `.superpowers/stack-pilot/win/candidate-review-system.txt`;
  - `candidate-fluency-system.txt`;
  - the guide edits in `.superpowers/stack-doinaka/build_guides.py`.
- An edited template or guide is never overwritten.
- `BASE_GUIDE_CUT` is 9000 and `STYLE_GUIDE_CUT` is 10500.
- `FLUENCY_LINES` is 5, and `FLUENCY_HISTORY` and `FLUENCY_PREVIEW` are 15.

## Review focus

1. **A project with an edited Review or Fluency template** keeps it on open.
2. **A project on a pre-certainty or pre-notes default** ends on the new default: the chains still end at the current default.
3. **A runner with Lines per call below 5** still decides the Fluency chunk (min, not override).
4. **The failure ladder's smaller history** still applies to Fluency.
5. **A saved base-guide override** (`Settings.base_style_guide`) longer than 9000 is refused with the limit named.

---

### Task 1: Base guide and limits

**Files:** `backend/app/translation/base_style_guide.md`, `backend/app/translation/prepare_style.py`, tests `tests/translation/test_prepare_base_guide.py`.

- [ ] **Test:** `test_shipped_base_guide_carries_the_stack`. The guide holds "the way a professional English localizer would ship it", "What stays exact", `write "you" and drop the name`, 16 `→` example lines and 8 `(not: ` lines, and `len(BASE_STYLE_GUIDE) <= BASE_GUIDE_CUT == 9000`. `STYLE_GUIDE_CUT == 10500`.
- [ ] Run it and watch it fail.
- [ ] Write the guide with the build_guides edit list applied to the current file, then set the two constants.
- [ ] Run the base-guide, prepare-style and settings tests, and update any that pinned the old text or limits.
- [ ] Commit: `feat: stacked base style guide and wider guide limits`.

### Task 2: Review and Fluency defaults with upgrades

**Files:** `backend/app/translation/prompt.py`, `backend/app/db/session.py`, tests `tests/translation/test_notes_templates.py` and the review and fluency template tests.

**Interfaces:**
- `REVIEW_SYSTEM_PRE_STACK` is the old `REVIEW_SYSTEM`.
- `FLUENCY_SYSTEM_PRE_STACK` is the old `FLUENCY_SYSTEM`.
- `REVIEW_SYSTEM` and `FLUENCY_SYSTEM` become the pilot texts.
- `_upgrade_stack_templates(maker)` runs last in `open_db`.

- [ ] **Tests:**
  - `test_open_db_upgrades_the_pre_stack_review_and_fluency_defaults`: a DB whose active review and fluency templates are the old defaults ends on the new ones.
  - `test_open_db_keeps_an_edited_fluency_template`.
  - `test_default_review_has_no_certainty_rule`.
  - `test_new_defaults_match_the_pilot_texts`, which reads the two `.txt` files when they are present and skips otherwise.
- [ ] Run them and watch them fail.
- [ ] Implement.
- [ ] Run the template and review tests, and update the certainty-rule tests to use an explicit `{{certainty_rule}}` template.
- [ ] Commit: `feat: stacked Review and Fluency defaults`.

### Task 3: Fluency unit

**Files:** `backend/app/translation/pipeline.py` (`_run` size), `backend/app/translation/fluency.py` (`build_context` call), `backend/app/translation/chunker.py` (constants), tests under `tests/translation/`.

- [ ] **Tests:**
  - `test_fluency_chunks_are_at_most_five_lines`: a runner with `chunk_size` 30 gives Fluency requests of 5 lines or fewer, while Draft and Review stay at 30.
  - `test_fluency_keeps_a_smaller_runner_chunk`: `chunk_size` 3 gives 3.
  - `test_fluency_request_has_fifteen_lines_of_context`: history and preview each hold up to 15 lines.
- [ ] Run them and watch them fail.
- [ ] Implement: `size = min(size, FLUENCY_LINES)` when `stage == "fluency"`, and `build_context(..., history_lines=FLUENCY_HISTORY, preview_lines=FLUENCY_PREVIEW)` in the Fluency request.
- [ ] Run the full backend suite with `-n auto`. The known failures are listed in `AGENTS.md`.
- [ ] Commit: `feat: Fluency at 5 lines per call with 15 lines of context`.

### Task 4: Docs and the saved-guide script

- [ ] **Script:** `.superpowers/stack-defaults/apply_guides.py` (git-ignored, run after deploy). For each project in the workspace it:
  - backs the database up with the sqlite backup API;
  - applies the edit list to a guide only when all four anchors match, and writes the new guide;
  - saves `{slug: old guide}` to a JSON file;
  - prints the skipped projects.
  - It has a `--dry-run`, which runs first.
- [ ] **Docs:** `AGENTS.md` status, and a `docs/known-limits.md` line on Fluency cost.
- [ ] Commit: `docs: stacked defaults`.

Final: one fresh reviewer on the branch, then merge to `main` locally. The owner decides on push and deploy.
