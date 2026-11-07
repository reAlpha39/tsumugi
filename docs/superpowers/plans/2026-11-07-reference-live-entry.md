# Reference shows the live entry Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reference marks an accepted glossary or style guide proposal whose live copy was edited since, shows the live entry beside the frozen proposal, and disables Roll back on it.

**Architecture:** `GET /proposals` computes `payload.live` for accepted glossary and style guide proposals with the same rule Rollback uses (made public in `app/proposals.py`). The frontend reads `live` in the queue (pill, subtitle, an "Edited since" chip) and in the detail (two panels, link to Settings, Roll back disabled).

**Tech Stack:** FastAPI + SQLAlchemy (backend), React + Tailwind + vitest, Playwright e2e.

**Spec:** `docs/superpowers/specs/2026-11-07-reference-live-entry-design.md`

## Global Constraints

- Nothing is stored: `live` is computed per request. Only accepted proposals get `live`.
- One rule for "edited": the function Rollback uses. English, kind, category or note differ from the accepted payload, or the entry has a listed form; a missing entry with an overlapping entry (term contains or sits inside the key) is a rename and counts as edited.
- `live.state` is exactly `"same"`, `"edited"` or `"missing"` (glossary); `"same"` or `"edited"` (style guide).
- Copy, verbatim: pill "Edited in Glossary" (ochre) and "Removed from Glossary" (neutral); chip "Edited since"; detail header pill "Edited in Glossary since accepted"; panel titles "Proposed by the Scan" and "In the glossary now"; link "Open in Glossary" to `/p/<slug>/settings/glossary`; disabled-rollback line "Edited in Glossary since it was accepted. Change it there."; missing line "No longer in the glossary."; style guide note "The style guide was edited since this was accepted." with link "Open Style guide" to `/p/<slug>/settings/style-guide`; owner-form tag "added by you".
- UI rules (AGENTS.md): IBM Plex Sans, no gradients, shadows, emoji or all-caps; 10px cards, 6px controls, pill chips; Light and Dark; two layout modes split at Tailwind `xl`.
- Unchanged: Accept, Reject, Restore, Rollback's server-side refusal, character proposals, the Forms and Flagged tabs, the pipeline.

## Review Focus

1. A renamed entry (`主くん` proposal, entry now `飼い主くん`): state `"edited"` with the renamed entry shown, not `"missing"`. Pinned in Task 1.
2. A settled proposal (Accept found the entry already there): compared the same way; untouched reads `"same"`. Pinned in Task 1.
3. The filter state: choosing "Edited since" and then a proposal must keep selection working the way the status chips do (the page filters by status today; `"edited"` is not a status). Pinned in Task 2.
4. An accepted proposal from before this part whose payload lacks `category` or `entry_note`: must not read as edited just because the key is absent. Pinned in Task 1 (the Rollback helper already defaults `category` to the entry's and `entry_note` to `""`).
5. Long Japanese terms and notes in the two panels at 896 px: no horizontal overflow. Pinned in Task 3's e2e test.

---

### Task 1: The proposals route computes `live`

**Files:**
- Modify: `backend/app/proposals.py` (rename `_edited_since_accept` to `glossary_edited_since_accept` and `_overlapping_entry` to `overlapping_glossary_entry`; update their callers in `_rollback_glossary`)
- Modify: `backend/app/api/setup.py` (`_proposals_out`, around lines 84–115)
- Test: `backend/tests/api/test_setup_api.py`

**Interfaces:**
- Produces: `glossary_edited_since_accept(db: Session, entry: GlossaryEntry, payload: Mapping[str, Any]) -> bool`; `overlapping_glossary_entry(db: Session, key: str) -> GlossaryEntry | None`.
- Produces (API): accepted glossary item `payload.live = {"state": "same"|"edited"|"missing", "entry": {"id", "source_term", "target_term", "category", "notes", "kind", "forms": [{"text", "when_note", "status", "origin"}]}}` (`entry` absent when missing; `forms` holds listed and pending forms, ordered by id); accepted style guide item `payload.live = {"state": "same"|"edited"}`.

- [ ] **Step 1: Write the failing tests** (use the file's existing `seed` helper or create `Proposal` and `GlossaryEntry` rows directly through `db_for`, accepting with `app.proposals.accept` so the payload is what Accept writes)

```python
def test_an_untouched_accepted_glossary_proposal_reads_same(...):
    assert item["payload"]["live"]["state"] == "same"
    assert item["payload"]["live"]["entry"]["target_term"] == "<the accepted english>"

def test_an_accepted_glossary_proposal_edited_in_the_glossary_reads_edited(...):
    # parametrize over: target_term changed, notes changed, category changed, a listed owner form added
    assert item["payload"]["live"]["state"] == "edited"

def test_an_edited_entry_lists_its_forms(...):
    # listed owner form "Auntie" with when_note, and a pending form
    assert [f["text"] for f in live["entry"]["forms"]] == ["Auntie", "<pending text>"]
    assert live["entry"]["forms"][0]["origin"] == "owner"

def test_a_renamed_entry_reads_edited_with_the_renamed_entry(...):
    # proposal 主くん accepted, then entry.source_term = "飼い主くん"
    assert live["state"] == "edited" and live["entry"]["source_term"] == "飼い主くん"

def test_a_deleted_entry_reads_missing(...):
    assert live == {"state": "missing"}

def test_a_settled_proposal_reads_same_until_edited(...):
    # entry existed before Accept (Accept settles it)

def test_an_old_payload_without_category_or_note_is_not_edited(...):
    # strip "category" and "entry_note" from the accepted payload; entry untouched
    assert live["state"] == "same"

def test_pending_and_rejected_proposals_carry_no_live(...):
    assert "live" not in item["payload"]

def test_a_style_guide_proposal_reads_same_then_edited(...):
    # accept a style_guide proposal; then change project.style_guide
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_setup_api.py -k live -v` (name the tests so `-k live` selects them, or list them)
Expected: FAIL (`KeyError: 'live'`).

- [ ] **Step 3: Rename the two helpers in `app/proposals.py`, keep `_rollback_glossary` using them, and in `_proposals_out` add `live` to the payload copy of each accepted glossary and style guide proposal.** Query the glossary once per request (entries by `source_term`, and the forms for those entries), not once per proposal. The style guide rule is `(project.style_guide or "") != payload.get("text")`.

- [ ] **Step 4: Run the tests and the rollback tests**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_setup_api.py tests/test_proposals_rollback.py tests/test_proposals.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/proposals.py backend/app/api/setup.py backend/tests/api/test_setup_api.py
git commit -m "feat: proposals say whether the live glossary entry was edited since"
```

### Task 2: The queue marks edited proposals

**Files:**
- Modify: `frontend/src/types.ts` (`GlossaryPayload`, `StyleGuidePayload`: optional `live`)
- Modify: `frontend/src/components/setup/ProposalList.tsx` (`proposalListPill`, the row subtitle)
- Modify: `frontend/src/pages/SetupPage.tsx` (chips around line 453, `filter` state and `handleFilterChange` around line 390, `filteredItems`)
- Test: `frontend/src/components/setup/ProposalList.test.tsx`, `frontend/src/pages/SetupPage.test.tsx` (or the page's existing test file)

**Interfaces:**
- Consumes: Task 1's `payload.live`.
- Produces: `type LiveGlossary = { state: 'same' | 'edited' | 'missing'; entry?: { id: number; source_term: string; target_term: string; category: GlossaryCategory; notes: string; kind: GlossaryKind; forms: { text: string; when_note: string; status: string; origin: string }[] } }` on `GlossaryPayload.live?`; `StyleGuidePayload.live?: { state: 'same' | 'edited' }`; an exported helper `isEditedSince(item: Proposal): boolean` (in `ProposalList.tsx` or a small `components/setup/live.ts`) used by Tasks 2 and 3.

- [ ] **Step 1: Write the failing tests**

```tsx
it('shows Edited in Glossary and the live entry for an edited proposal', () => {
  // accepted glossary item, live: edited, entry 飼い主くん → owner, payload.english 'Owner-kun'
  expect(screen.getByText('Edited in Glossary')).toBeInTheDocument()
  expect(row).toHaveTextContent('Now 飼い主くん → owner')
  expect(within(row).getByText('Owner-kun').tagName).toBe('S')
})
it('lists listed forms after the main English', () => {
  // entry Aunt with listed form Auntie → 'Now 叔母さん → Aunt, Auntie'
})
it('shows Removed from Glossary for a missing entry', ...)
it('keeps Accepted for a same proposal', ...)
// SetupPage:
it('the Edited since chip counts and lists only edited accepted proposals', ...)
it('selecting a proposal under Edited since keeps it selected', ...)
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd frontend && npx vitest run src/components/setup/ProposalList.test.tsx src/pages/SetupPage.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implement.** `filter` widens from `ProposalStatus` to `ProposalStatus | 'edited'`; `'edited'` selects `items.filter(isEditedSince)`, every other key keeps `i.status === filter`; the chip is `{ key: 'edited', label: 'Edited since', count: items.filter(isEditedSince).length }` after Rejected. `isEditedSince` is true for an accepted glossary or style guide proposal with `live.state === 'edited'`. Wherever the page derives the shown proposal from `filter` (`shownId`, `filteredItems`), use the same predicate.

- [ ] **Step 4: Run them and see them pass**

Run: `cd frontend && npx vitest run src/components/setup src/pages/SetupPage.test.tsx`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/types.ts frontend/src/components/setup frontend/src/pages/SetupPage.tsx frontend/src/pages/SetupPage.test.tsx
git commit -m "feat: Reference marks proposals edited in the Glossary since"
```

### Task 3: The detail shows both, and Roll back says why it is off

**Files:**
- Create: `frontend/src/components/setup/LiveEntryPanels.tsx` (the two panels for a glossary proposal)
- Modify: `frontend/src/components/setup/ProposalDetail.tsx` (header pill; render `LiveEntryPanels` in place of `GlossaryFields` when edited; the missing line; the style guide note; the Roll back footer around line 248)
- Test: `frontend/src/components/setup/ProposalDetail.test.tsx`, `frontend/src/components/setup/LiveEntryPanels.test.tsx`; `frontend/e2e/layout.spec.ts`

**Interfaces:**
- Consumes: Task 2's `LiveGlossary` type and `isEditedSince`.
- Produces: `LiveEntryPanels({ slug, proposed, live }: { slug: string; proposed: GlossaryPayload & { key: string }; live: LiveGlossary }): JSX.Element`.

- [ ] **Step 1: Write the failing tests**

```tsx
// LiveEntryPanels
it('shows the proposal and the live entry side by side, marking what changed', () => {
  expect(screen.getByRole('heading', { name: 'Proposed by the Scan' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'In the glossary now' })).toBeInTheDocument()
  // changed fields: proposed side struck (<s> or line-through class), live side marked
})
it('lists the live forms with their when-notes and tags an owner form', () => {
  expect(screen.getByText('added by you')).toBeInTheDocument()
})
it('links to the Glossary settings', () => {
  expect(screen.getByRole('link', { name: 'Open in Glossary' })).toHaveAttribute('href', '/p/x/settings/glossary')
})
// ProposalDetail
it('disables Roll back on an edited proposal and says why', () => {
  expect(screen.getByRole('button', { name: 'Roll back' })).toBeDisabled()
  expect(screen.getByText('Edited in Glossary since it was accepted. Change it there.')).toBeInTheDocument()
})
it('keeps Roll back enabled for a missing entry and says it is gone', ...)
it('notes an edited style guide, links to it and disables Roll back', ...)
it('leaves a same proposal exactly as today', ...)
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd frontend && npx vitest run src/components/setup/LiveEntryPanels.test.tsx src/components/setup/ProposalDetail.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implement `LiveEntryPanels` and wire it into `ProposalDetail`.** Panels sit in a two-column grid at `xl` and stack below it; each is a rounded-control bordered box like the existing "Why" block, the live one with the indigo line token. Use `react-router`'s `Link` for the two settings links; the slug comes from the page the detail already sits in (pass it as a prop if `ProposalDetail` does not have it). Japanese text keeps `lang="ja"`.

- [ ] **Step 4: Add the e2e layout test**

In `frontend/e2e/layout.spec.ts`, beside "Reference Forms and Glossary forms wrap long Japanese text and notes in both themes", add a test that route-mocks `/proposals?kind=glossary` with one accepted, edited proposal (a long Japanese term, a long note, two forms with long when-notes), opens `/p/layout/reference`, selects the Accepted… then the "Edited since" chip, and asserts no horizontal overflow (the helper the neighbouring test uses) at 896 and 1440 px in Light and Dark.

- [ ] **Step 5: Run the suites**

Run: `cd frontend && npm test && npm run build && npm run lint && npx playwright test e2e/layout.spec.ts`
Expected: vitest passes except the known `NeedsYou.test.tsx` flake (rerun before blaming); build passes; lint shows only the three existing warnings; the layout spec passes except the known `log prose stays whole while paths wrap inside a narrow pane`.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/setup frontend/e2e/layout.spec.ts
git commit -m "feat: Reference shows the live glossary entry beside the proposal"
```

## After the branch

Backend full suite (`cd backend && .venv/bin/python -m pytest -n auto`, known failures only), field check on `daunyasan` per the spec, then merge, update AGENTS.md (move the candidate out of "Candidates later" into the field-check list) and the master plan's candidate line.
