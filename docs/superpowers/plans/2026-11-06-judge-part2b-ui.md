# The judge, part 2b: screens Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The owner can set the Judge runner, edit its prompt, see what it flagged on Reference and act on it, see which forms and hints it added and why, and read its counts on a run.

**Architecture:** Settings > Pipeline gains a Judge row; Prompt Studio gains a `judge` stage; Reference gains a Flagged tab listing flagged glossary proposals (accept, edit, reject as a pending one) and the entry flags the judge left (`GlossaryForm` status `flagged`, dismissed through the existing form DELETE route); forms with origin `judge` and hints (`suggested`) show on Settings > Glossary and Reference > Forms; the Pipeline strip and History show the judge.

**Tech Stack:** FastAPI, React, Vite, Tailwind, Lucide, vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-05-reference-pipeline-loop-design.md` ("Settings", "What the owner sees"). Builds on `docs/superpowers/plans/2026-11-06-judge-part2a-backend.md`, same branch.

## Global Constraints

- Same branch as part 2a, `feat/glossary-judge`. Every subagent on sonnet. Do not push or merge.
- Tests first; each new rule or branch gets a passing and a failing test.
- UI must not look AI-generated: no gradients or shadows; no emoji, robot or sparkle icons; no all-caps labels; sentence case; IBM Plex Sans; flat cards (10px radius, 1px rule, no shadow), 6px controls, status chips as pills; Light and Dark themes. The judge is a role, not a character: no gavel or scale icon either.
- All HTTP through `request()` in `frontend/src/services/api.ts`.
- Check both themes at 896 and 1440 px; `e2e/layout.spec.ts` must keep passing, with the new tab in its Reference check.

## Review Focus

1. A flagged proposal accepted from the Flagged tab disappears from it and shows under accepted, and the tab counts update without a reload. (Task 2.)
2. An entry flag dismissed in one tab and dismissed again in another answers 404 and the list refreshes. (Task 2.)
3. A judge reason of 300 characters, a Japanese term and a long line link wrap inside the card at 896 px. (Task 2's e2e step.)
4. A project with no Judge runner shows no judge text anywhere in a run (no empty "Judge" row in the strip). (Task 3.)
5. Prompt Studio's Restore on the judge stage returns the default and Try works with a line that has no flexible entry (the sample question uses the line's translation as the baseline). (Task 1.)

---

### Task 1: The Judge slot and its prompt

**Files:**
- Modify: `frontend/src/components/settings/PipelineStages.tsx` (a Judge `StageRow` after Escalate, before Fallback; Off option `"Off, new forms wait for you"`)
- Modify: `frontend/src/components/run/RunHeader.tsx` (`MESSAGES` gains `'no judge runner'`)
- Modify: `frontend/src/types.ts` (`PromptStage` and `PROMPT_STAGES` gain `'judge'`, `STAGE_LABELS.judge = 'Judge'`)
- Modify: `backend/app/translation/studio.py` (`STUDIO_STAGES` and `_BUILDERS` gain `judge` with `build_judge_studio_request(db, project, line, template)`)
- Test: `PipelineStages.test.tsx`, `PromptsPage.test.tsx`, `backend/tests/translation/test_studio.py`

**Interfaces:**
- Consumes: part 2a's `build_judge_request`, `Ask`, `Option`.
- Produces: `build_judge_studio_request` builds one `Ask` for the line (baseline = its translation, one option = the same sentence with the reason `"sample question"`, entry = the first glossary entry found in its source, else a placeholder entry block `(no entry in this line)`).

- [ ] **Step 1: Write the failing tests:** the Judge select saves `stage_runners.judge` through `updateProject` and Off saves `""`; the description reads `"Rules once on term questions from Review, Fluency and Escalate, and on Scan proposals. No fallback."`; Prompt Studio lists a Judge tab whose Restore calls the existing restore path; `test_studio.py`: render and Try work for `judge` on a line with and without a glossary entry.
- [ ] **Step 2: Run** `cd frontend && npx vitest run src/components/settings src/pages/settings` and `cd backend && .venv/bin/python -m pytest tests/translation/test_studio.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `cd frontend && npm test && npm run build && npm run lint` and the backend test file — Expected: PASS (lint: only the three existing warnings).
- [ ] **Step 5: Commit** — `git commit -m "feat: set the judge runner and edit its prompt"`

### Task 2: Reference shows what the judge flagged

**Files:**
- Modify: `backend/app/api/glossary.py` (`GET /glossary/flags` → `list[{id, entry_id, source_term, main_form, text, reason, line_id, created_at}]` of `flagged` rows, oldest first; `FormOut` and pending lists unchanged)
- Modify: `frontend/src/pages/SetupPage.tsx` (`TABS` gains `{key: 'flagged', label: 'Flagged'}` with a count of flagged proposals plus entry flags)
- Create: `frontend/src/components/setup/FlaggedItems.tsx`
- Modify: `frontend/src/types.ts` (`ProposalStatus` gains `'flagged'`; `EntryFlag`), `frontend/src/services/api.ts` (`getEntryFlags(slug)`)
- Test: `backend/tests/api/test_glossary_api.py`, `FlaggedItems.test.tsx`, `SetupPage.test.tsx`; e2e `layout.spec.ts` and `seed.py`

**Interfaces:**
- Consumes: part 2a's flagged proposals and `GlossaryForm(status="flagged")`; the existing proposal accept/reject routes and `DELETE /glossary/forms/{id}`.

- [ ] **Step 1: Write the failing tests:**
  - backend: `test_entry_flags_lists_only_flagged_rows`.
  - `FlaggedItems.test.tsx`: a flagged proposal shows its term, English, kind and the judge's reason, and Accept, Edit and Reject act as on a pending one; an entry flag shows the term, the form the stage wanted, the reason (`"entry already has 4 forms"`, `"a character's name stays fixed"`) and a `#<line>` link, with Dismiss calling `removeGlossaryForm`; a 404 refreshes the list; empty state `"Nothing flagged."`
  - `SetupPage.test.tsx`: the Flagged tab exists with its count.
- [ ] **Step 2: Run** `cd frontend && npx vitest run src/components/setup src/pages/SetupPage.test.tsx` and the backend test — Expected: FAIL.
- [ ] **Step 3: Implement**, following `PendingForms` for layout and refresh. Flagged proposals reuse `ProposalDetail` for their edit fields.
- [ ] **Step 4: Run** `cd frontend && npm test && npm run build && npm run lint && npm run e2e` — Expected: PASS apart from the known `log prose` e2e failure; check both themes at 896 and 1440 px with a 300-character reason in the seed.
- [ ] **Step 5: Commit** — `git commit -m "feat: show what the judge flagged on reference"`

### Task 3: The judge's forms, hints and counts

**Files:**
- Modify: `frontend/src/components/settings/GlossaryForms.tsx` and `frontend/src/components/setup/PendingForms.tsx` (a form with origin `judge` shows `"Added by the judge"` with its reason and line link; hints (`suggested`) show as `"Hint: …"` with Remove)
- Modify: `frontend/src/components/run/PipelineStrip.tsx` (a `judgeCounts(job)` line when `summary.judge` exists: `"Judge: 12 asked, 5 added, 1 made flexible, 4 baseline, 2 suggested"`, leaving out zero parts except asked)
- Modify: `frontend/src/components/lines/historyModel.ts` (labels for judge `picked` / `baseline` / `failed`)
- Modify: `backend/app/api/glossary.py` (`_out` includes `suggested` rows in `forms` so the editor can show and remove them)
- Test: `GlossaryForms.test.tsx`, `PendingForms.test.tsx`, `PipelineStrip.test.tsx`, `historyModel.test.ts`, `test_glossary_api.py`

- [ ] **Step 1: Write the failing tests** for each display above, plus `test_a_run_without_a_judge_shows_no_judge_line` and the Scan summary (`"Judge: 8 asked, 6 accepted, 2 flagged"`) on the Reference job line.
- [ ] **Step 2: Run** the vitest files and the backend test — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `cd frontend && npm test && npm run build && npm run lint` — Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat: show the judge's forms, hints and counts"`

### Task 4: Hand-off and field check list

**Files:**
- Modify: `AGENTS.md` (the part under "Built, field check outstanding", test counts, the architecture paragraph on `judge.py`, `judge_evidence.py` and the slot)
- Modify: `docs/superpowers/plans/2026-10-23-master-plan.md` (the part's entry)
- Modify: `docs/known-limits.md` (one question per line; the Scan's judge runs only as the last phase, so a Stop before it leaves proposals pending; a judge reply that cannot be read saves the baseline)

- [ ] **Step 1: Run the full suites** — `cd backend && .venv/bin/python -m pytest -n auto`; `cd frontend && npm test && npm run build && npm run lint && npm run e2e` — and record the counts.
- [ ] **Step 2: Write the docs**, with this field check on `dc5`: set the Judge to `agy-gemini-medium`; give entry 46 `あたしちゃん様` a second form; re-run a file holding it; see a judge question in the run, the verdict in History, a form added by the judge or a baseline with its reason, and the Judge counts on the strip; a Rescan judges pending glossary proposals and flags at least one for the owner on Reference > Flagged, where Accept and Reject work; set the Judge to Off and see part 1's behaviour; Settings > Pipeline, Prompt Studio's Judge tab, Reference > Flagged in both themes at 896 and 1440 px.
- [ ] **Step 3: Commit** — `git commit -m "docs: record the judge and its field check"`
