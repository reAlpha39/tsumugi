# Notes layer, part 1b: API and screens Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The owner can see and rule on what the notes layer produces: switch an entry between fixed and flexible, manage its forms and when-notes, keep or roll back pending forms, read Draft's notes, and see a proposal's kind on Reference.

**Architecture:** The glossary routes in `app/api/glossary.py` gain the kind, the forms and the notes, plus small form routes that call `recheck_terms` like every glossary change. Settings > Glossary edits kinds and forms; Reference gets a "Forms" tab for pending forms and notes; the glossary proposal fields show the kind.

**Tech Stack:** FastAPI, pydantic, SQLAlchemy; React, Vite, Tailwind, Lucide, vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-05-reference-pipeline-loop-design.md` (Part 1, "What the owner sees", Judge Off). Builds on `docs/superpowers/plans/2026-11-05-notes-layer-part1a-backend.md`, which must be merged into the branch first.

## Global Constraints

- Same branch and worktree as part 1a: `feat/glossary-notes-layer`. Every subagent on sonnet.
- Tests first; each new rule or branch gets a passing and a failing test.
- UI must not look AI-generated: no gradients or shadows, no emoji, robot or sparkle icons, no all-caps labels; IBM Plex Sans; rounded flat cards (10px radius, 1px rule, no shadow), controls 6px, status chips are pills; Light and Dark themes.
- Every glossary write that can change what QC accepts calls `recheck_terms(db, [entry.source_term], cause)`, as the existing create, edit and delete routes do.
- At most 4 forms per entry (`FORM_CAP`), main form included; the main form stays `target_term` and its when-note stays `notes`.
- Deleting an entry calls `delete_entry_children` before the delete.
- All HTTP goes through `request()` in `frontend/src/services/api.ts`.
- Check both themes at 896 and 1440 px; `e2e/layout.spec.ts` must keep passing.

## Review Focus

1. Switching a flexible entry that has forms back to fixed: lines using a non-main form go back to `drafted` through the re-check, and switching to flexible again restores the forms. (Test in Task 1.)
2. Rolling back a pending form used by accepted lines sends those lines back to `drafted`, and nothing else. (Test in Task 1.)
3. A Keep or Roll back on a form another tab already removed answers 404, and the screen refreshes rather than showing a stale row. (Tests in Tasks 1 and 3.)
4. A long Draft note or reason (300 characters) and a Japanese term wrap inside the card at 896 px with no horizontal scroll. (Check in Task 3's e2e step.)
5. The form cap on the owner's own "Add form": a fifth form is refused with the reason shown, not dropped silently. (Tests in Tasks 1 and 2.)

---

### Task 1: Glossary API for kinds, forms and notes

**Files:**
- Modify: `backend/app/api/glossary.py`
- Modify: `backend/app/glossary_forms.py` (add `keep_form`, `remove_form`, `add_owner_form`)
- Test: `backend/tests/api/test_glossary_api.py`

**Interfaces:**
- Consumes: part 1a's `GlossaryForm`, `TermNote`, `KINDS`, `FORM_CAP`, `form_count`, `delete_entry_children`; `recheck_terms`.
- Produces (all under `/api/projects/{slug}`):
  - `GET /glossary` items gain `kind: str`, `forms: list[FormOut]`, `note_count: int`; `FormOut = {id, text, when_note, status, origin, line_id, reason, draft_note}`.
  - `GlossaryBody` and `GlossaryPatch` gain `kind` (validated against `KINDS`).
  - `POST /glossary/{entry_id}/forms` body `{text, when_note}` → 201 `FormOut` (status `listed`, origin `owner`); 409 `"entry is fixed"`, 409 `"entry already has 4 forms"`, 409 `"form already exists"`.
  - `POST /glossary/forms/{form_id}/keep` body `{when_note}` → `FormOut` with status `listed`; 409 when not pending.
  - `PATCH /glossary/forms/{form_id}` body `{when_note}` → `FormOut`.
  - `DELETE /glossary/forms/{form_id}` → 204 (roll back a pending form or remove a listed one).
  - `GET /glossary/pending-forms` → `list[PendingFormOut]` (`FormOut` plus `entry_id`, `source_term`, `main_form`), oldest first.
  - `GET /glossary/{entry_id}/notes` → `list[{line_id, note, created_at}]`, newest first.
  - Each write calls `recheck_terms` with cause `"Glossary form"` or `"Glossary kind"`; a missing form or entry answers 404.

- [ ] **Step 1: Write the failing tests** in `test_glossary_api.py`, one per route and each error above, plus:
  - `test_switching_to_fixed_sends_lines_using_a_form_back` — accepted line using `"the great me"`, PATCH kind `fixed` → the line is `drafted` with a glossary issue; PATCH kind `flexible` → the forms are still listed.
  - `test_rolling_back_a_pending_form_sends_only_its_lines_back`.
  - `test_keep_on_a_removed_form_is_404`.
  - `test_deleting_an_entry_removes_its_forms_and_notes`.
  - `test_a_fifth_owner_form_is_refused`.

- [ ] **Step 2: Run them to verify they fail** — `cd backend && .venv/bin/python -m pytest tests/api/test_glossary_api.py -v` — Expected: FAIL.

- [ ] **Step 3: Implement** the routes and the three helpers; `_out` gains the new fields.

- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/api tests/assistant/test_rights.py -v` — Expected: PASS (the assistant rights test pins the tool-to-route set; update it only if a new route must stay off the assistant, and say so in the commit).

- [ ] **Step 5: Commit** — `git commit -m "feat: add glossary routes for kinds, forms and term notes"`

### Task 2: Settings > Glossary edits kinds and forms

**Files:**
- Modify: `frontend/src/types.ts` (`GlossaryBody`, `GlossaryOut`, new `GlossaryForm`, `PendingForm`, `TermNoteOut`), `frontend/src/services/api.ts`
- Modify: `frontend/src/components/settings/GlossaryEditor.tsx`
- Create: `frontend/src/components/settings/GlossaryForms.tsx`
- Test: `frontend/src/services/api.test.ts`, `frontend/src/components/settings/GlossaryEditor.test.tsx`, new `GlossaryForms.test.tsx`

**Interfaces:**
- Consumes: Task 1's routes.
- Produces in `api.ts`: `addGlossaryForm(slug, entryId, {text, when_note})`, `keepGlossaryForm(slug, formId, {when_note})`, `updateGlossaryForm(slug, formId, {when_note})`, `removeGlossaryForm(slug, formId)`, `getPendingForms(slug)`, `getTermNotes(slug, entryId)`. `GlossaryForms` props: `{slug: string; entry: GlossaryOut; onChanged: () => void}`.

- [ ] **Step 1: Write the failing tests:**
  - `api.test.ts`: each new function calls the route and method in Task 1.
  - `GlossaryEditor.test.tsx`: a Kind select (`Fixed` / `Flexible`) per row saves through `updateGlossaryEntry` and marks the row dirty like the other fields; a flexible row can expand to its forms.
  - `GlossaryForms.test.tsx`: lists the main form with the entry's notes as its when-note, listed forms with editable when-notes, pending forms with a `Pending` pill; Add form calls `addGlossaryForm`; the 409 text `"entry already has 4 forms"` is shown; Remove calls `removeGlossaryForm` then `onChanged`.

- [ ] **Step 2: Run them to verify they fail** — `cd frontend && npx vitest run src/services/api.test.ts src/components/settings` — Expected: FAIL.

- [ ] **Step 3: Implement.** `Row`, `fieldsOf`, `toBody` and `isRowDirty` gain `kind`. Column label "Kind"; sentence case everywhere.

- [ ] **Step 4: Run** `cd frontend && npm test && npm run build && npm run lint` — Expected: PASS (lint: only the three existing `set-state-in-effect` warnings).

- [ ] **Step 5: Commit** — `git commit -m "feat: edit glossary kinds and forms in settings"`

### Task 3: Reference shows pending forms, notes and the proposal kind

**Files:**
- Modify: `frontend/src/pages/SetupPage.tsx` (`TABS`), `frontend/src/components/setup/fields/GlossaryFields.tsx`, `frontend/src/components/setup/proposalEdit.ts`, `frontend/src/types.ts` (`GlossaryPayload.kind`, `ProposalEdit`)
- Create: `frontend/src/components/setup/PendingForms.tsx`
- Test: `frontend/src/pages/SetupPage.test.tsx`, `frontend/src/components/setup/ProposalDetail.test.tsx`, new `PendingForms.test.tsx`; e2e `frontend/e2e/layout.spec.ts` (Reference is already in `PAGES`; add the Forms tab state to its Reference check), seed in `frontend/e2e/seed.py`

**Interfaces:**
- Consumes: Task 2's API functions and types.
- Produces: a `Forms` tab on Reference with a pending count badge like the other tabs; `PendingForms` props `{slug: string}`.

- [ ] **Step 1: Write the failing tests:**
  - `PendingForms.test.tsx`: each pending form shows the term, main form, the new form, the stage that used it, the reason, Draft's note and a `#<line id>` link to `/p/<slug>/lines?line=<id>`; Keep asks for a when-note (required, non-empty) and calls `keepGlossaryForm`; Roll back calls `removeGlossaryForm`; a 404 on either refreshes the list; an empty list says `No pending forms.`
  - `PendingForms.test.tsx`: under each flexible entry, its Draft notes load from `getTermNotes`, newest first.
  - `ProposalDetail.test.tsx`: a glossary proposal shows its kind as a Fixed / Flexible select, and the edit sent to `acceptProposal` carries `kind`.
  - `SetupPage.test.tsx`: the Forms tab exists and shows the pending count.

- [ ] **Step 2: Run them to verify they fail** — `cd frontend && npx vitest run src/components/setup src/pages/SetupPage.test.tsx` — Expected: FAIL.

- [ ] **Step 3: Implement**, following `ProposalList` / `ProposalDetail` for layout and keyboard handling.

- [ ] **Step 4: Run** `cd frontend && npm test && npm run build && npm run lint && npm run e2e` — Expected: PASS; then check both themes at 896 and 1440 px with a 300-character note and reason in the seed.

- [ ] **Step 5: Commit** — `git commit -m "feat: show pending glossary forms and term notes on reference"`

### Task 4: Hand-off and field check list

**Files:**
- Modify: `AGENTS.md` (status summary: the part under "Built, field check outstanding", Next, test counts; the architecture paragraph on `glossary_forms.py`, `glossary_form`, `term_note`)
- Modify: `docs/superpowers/plans/2026-10-23-master-plan.md` (the part's entry and its field check)
- Modify: `docs/known-limits.md` (with the Judge Off, a Draft runner that returns no notes means no new forms; lines accepted before a form was added are not revisited)

- [ ] **Step 1: Run the full suites** — `cd backend && .venv/bin/python -m pytest -n auto`; `cd frontend && npm test && npm run build && npm run lint && npm run e2e` — record the counts.

- [ ] **Step 2: Write the docs**, with this field check on `dc5` (Windows box): make `あたしちゃん様` flexible in Settings, draft one file holding it with a Draft runner that returns notes, run Fluency, see a pending form on Reference with Draft's note and the line, Keep it with a when-note, re-run Fluency on another line and see the form offered; Roll back a form and see its lines go to Triage; switch the entry back to fixed; a Rescan shows a kind on new proposals; Settings > Glossary and Reference > Forms in both themes at 896 and 1440 px.

- [ ] **Step 3: Commit** — `git commit -m "docs: record the glossary notes layer and its field check"`
