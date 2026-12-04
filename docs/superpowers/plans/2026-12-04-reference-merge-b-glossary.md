# Reference merge, Part B: page frame and Glossary tab. Implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the new Reference page frame and its Glossary tab. The frame has the header, the ⋯ menu, the run line, four tabs with waiting counts, URL state, the unsaved-edit guard, the phone pattern and the nav badge. The Glossary tab is one list of waiting items and live entries, with one detail that reads first and edits on Edit.

**Architecture:**
- **Server:** one small backend task adds what Part A left out:
  - a `GET /reference/state` route (both latest jobs, the tab waiting counts, the Accept all, Reject all and declined counts);
  - `ProjectOut.reference_waiting` for the nav rail;
  - dates on proposals and glossary forms.
- **Page:** `pages/ReferencePage.tsx` replaces `pages/SetupPage.tsx`. It owns the URL (`tab`, `filter`, `item`), the state poll, the header actions and the guard.
- **Glossary tab:** `components/reference/` holds it.
  - It loads the glossary, the glossary proposals, pending forms, entry flags and audit rows.
  - A pure module merges them into rows.
  - The detail components render a live entry, a proposal or an edit form.
- **The other tabs, until their parts land:**
  - Characters and Style guide keep today's `ProposalList` and `ProposalDetail` inside a small `ProposalQueue`.
  - Audit keeps `AuditPanel`.
  - The Forms and Flagged tabs go away, because Glossary absorbs them.

**Tech Stack:** FastAPI, SQLAlchemy, pytest; React 19, react-router data router (`useBlocker`, `useSearchParams`), Tailwind 4, vitest + Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-04-reference-merge-design.md` (sections "Page", "Glossary tab", "Behaviour carried over", "Calls made without the owner"). Mockup: `docs/superpowers/specs/assets/2026-12-04-reference-merge-mockup-v2.html` (Glossary view, header, run states). Part A (server data) is on local `main` at `acf45b42`; its plan is `docs/superpowers/plans/2026-12-04-reference-merge-a-server.md`.

## Global Constraints

**UI rules:**
- No gradients or shadows, no emoji, robot or sparkle icons, no all-caps labels. IBM Plex Sans everywhere.
- Monospace only in tag chips, the in-game message window and History revision ids. The footer's `j` `k` and `/` keys are drawn in the sans font with a 1 px rule border.
- No captions, provenance headers or "applies from now on" hints: labels, data and actions only.
- Rounded flat cards: 10 px radius, 1 px rule. Controls are 6 px, and status chips are pills.

**Header:**
- The title **Reference**. On the same row, vertically centred: **Audit terms**, **Accept all waiting**, **Run Reference** (primary) and a **⋯** button with `aria-label` "More". No subtitle and no last-run date.
- The ⋯ menu:
  - **Ask declined terms again** with the declined count. Disabled while a run or an audit is going.
  - **Reject all waiting** in crimson with its count. Disabled while a run is going or when the count is 0.
  - It closes on Escape (focus back to ⋯) and on a click outside. Opening it focuses the first enabled item.
- While running: a red-outlined **Stop** replaces Run Reference, and Audit terms and Accept all waiting are disabled. While auditing: a red-outlined **Stop** replaces Audit terms, and Run Reference is disabled.

**Run line**, under the title, only when there is something to say:
- `Naming speakers`, `Batch N of M`, `Judging N terms` or `Judging N speaking styles`, then ` · <runner>`.
- `Stopped at batch N of M` or `Stopped`.
- `N batches failed` in crimson, then ` · ` and a `Logs` link.
- `Auditing terms · Batch N of M · <runner>`.
- No progress bar.

**Tabs:** **Glossary, Characters, Style guide, Audit**, each with its waiting count, ochre when above 0. The nav badge on Reference is the sum of the four.

**Glossary list:**
- Search placeholder "Search Japanese or English".
- Chips **All, Waiting, Flexible, Edited since accepted, Rejected**.
- Footer `j` `k` move, `/` search.
- Groups "Waiting for you N" (heading in ochre) and "In the glossary N".
- Waiting pills: Proposed, Flagged, New form. Live pills: "Edited since accepted", else "Flexible", else none.
- A waiting subline is `<English> · Reference`, or `· Fluency` for a new form. A live subline is the English and the other forms, joined by ` · `.

**Detail:**
- A labelled pair, `Japanese` over the term and `English` over the main form, with Edit and Delete.
- A facts strip of Category and Kind between two thin rules (no pills).
- Note, with `none` muted when empty.
- Forms, numbered, with `· main`, `· added by you` and `· added by the judge` as plain muted text.
- Lines: up to 5, then Show more.
- History, newest first.

**Edit:**
- Fields Japanese, English, Category (location, item, concept, other), Kind (fixed, flexible), Note, Excluded phrases. The Excluded phrases placeholder is "Longer phrases this term must not match, comma-separated".
- Buttons Cancel and **Save entry**. No "Editing" pill and no hint line.

**Show more:** loads the next 10 in place, shows only when more lines exist than are shown, and never leaves the page.

**Accepting:** the row leaves Waiting, the counts drop, and the entry lands in the live list with a short green highlight. All motion is off under `prefers-reduced-motion`.

**Japanese names** may break only after `・`, never mid-name. The last-resort break is `overflow-wrap: anywhere`, so nothing overflows its card.

**Phones (≤720 px):** the list, then the detail with a back link, as Scripts does.

**Code:** tests first; immutable updates; small files; commit `<type>: <description>` with no Co-Authored-By trailer. Never `git add -A`: other sessions share the checkout.

## Review Focus

1. **One entry with both a new form and an entry flag.** It gets two Waiting rows, and each opens the same entry with its own box highlighted. Tests: Task 2 (rows) and Task 6 (detail).
2. **An action someone else already settled (404 or 409).** Accept, Keep, Dismiss or Restore re-reads the lists. A 409 shows the server's detail; a 404 shows nothing, because the re-read shows that the item is gone. Test: Task 8.
3. **The 2-second poll during an open edit.** The edit form keeps what was typed, and the guard still blocks leaving. Test: Task 7.
4. **Search with fullwidth or halfwidth Japanese, and English in any case.** It matches after NFKC normalisation and lower-casing. Test: Task 2.
5. **An entry renamed since its proposal was accepted.** Its History still finds the proposal through `payload.live.entry.id`, not the key. Test: Task 2.

## Calls made in this plan (for the owner to check)

**Counts and dates:**
- **A new `GET /reference/state` route** feeds the header, the tabs and the poll. `ProjectOut.reference_waiting` feeds the nav badge. `pending_proposals` keeps its meaning (the Overview and Projects list read it). `GET /projects` leaves `reference_waiting` out, because the characters count groups every line by its trimmed speaker tag and the list opens all 36 projects.
- **Characters waiting count** = open character proposals plus unnamed tags that no open character proposal is keyed on, so a tag with a "New character" proposal counts once. The Characters tab still shows today's queue until Part C, so its count and its list differ until then. Part B is not deployed alone.
- **Pending forms and proposals get dates** (`created_at`), and proposals get `decided_at`, for "Fluency · date" and "Reference · date".

**Glossary tab, list:**
- **"Already in the glossary" box:** the judge stores no clashing entry. The box shows the first live entry whose Japanese holds the proposal's key, or sits inside it (the backend's `overlapping_glossary_entry` rule). When there is none, the box is left out.
- **Live entries are listed newest first**, so an accepted entry lands at the top of "In the glossary".
- **Entry flags** become Waiting rows with the "Flagged" pill and the subline `<form> · Judge`. Their detail is the entry, with a crimson-outlined box: the form the stage wanted, the judge's reason, the `#line` link and Dismiss.
- **Judge hints** (forms with status `suggested`) show in a "Hints" section of the entry with Remove. The spec does not mention them, and dropping them would hide what the judge added.

**Glossary tab, detail:**
- **Keep on a new form** needs a typed when-note, as today (owner ruling 2026-12-05): the ochre box has a required box "When should this form be used?", empty, under Draft's note. Keep is disabled while it is blank. Prompts read the when-note as a rule (`(when: …)` in `names.py`), so Draft's one-line note is never saved as it.
- **"Why Reference proposed it"** in History opens Reference's reason in place; it does not navigate.
- **Run line, failed:** `N` is `job.errors`, one entry per failed request. A failed job with no logged errors reads `Failed`.
- **The Logs link** goes to `/p/<slug>/logs`, because the Logs page takes no job parameter.
- **Stopped at batch N** uses `chunks_done`, the same number the running line showed.
- **Excluded phrases** split on commas and line breaks.

**Capabilities kept that the spec leaves out:**
- An **Add term** button on the list opens an empty edit form; Save entry creates the entry.
- Edit on a flexible entry shows today's `GlossaryForms` editor under the fields (add a form, edit a when-note).
- Without these, Part E would remove the only way to add an entry or a form by hand.

**Task count:**
- **This part has 9 tasks**, against the master plan's "about 8". Splitting the frame from the Glossary tab would leave an interim Glossary tab with nowhere to show new forms and flags.

---

## File structure

**Backend:**

| File | Change |
|---|---|
| `backend/app/reference_counts.py` | New: `reference_counts(db)`, `reference_waiting(db)` |
| `backend/app/api/setup.py` | `GET /reference/state`; `created_at`, `decided_at` on proposal out |
| `backend/app/api/glossary.py` | `created_at` on form out |
| `backend/app/api/projects.py` | `reference_waiting` on project out |

**Frontend, shared:**

| File | Change |
|---|---|
| `frontend/src/types.ts` | `ReferenceState`, the new fields, `summary.step`, `LinesParams.source` |
| `frontend/src/services/api.ts` | `getReferenceState` |

**Frontend, `components/reference/`:**

| File | Responsibility |
|---|---|
| `glossaryRows.ts` | Pure: merge the five sources into rows; filter and search |
| `dates.ts` | `shortDate` |
| `JaName.tsx` | Japanese name that breaks only after `・` |
| `runLine.ts` | Pure: the run line from both jobs |
| `ReferenceHeader.tsx`, `MoreMenu.tsx` | Header and ⋯ menu |
| `referenceUrl.ts` | `useReferenceUrl`: `tab`, `filter`, `item` |
| `ProposalQueue.tsx` | Interim Characters and Style guide queue |
| `GlossaryTab.tsx` | Loads the glossary sources; owns selection, actions and motion |
| `GlossaryList.tsx` | List card |
| `EntryDetail.tsx`, `EntryForms.tsx`, `EntryFlags.tsx`, `EntryHistory.tsx` | Live entry, read view |
| `SampleLines.tsx` | The Lines section with Show more |
| `EntryEdit.tsx` | Edit and Add term |
| `ProposalView.tsx` | Waiting, flagged and rejected proposal |

**Frontend, page and nav:**
- `frontend/src/pages/ReferencePage.tsx` is new. `App.tsx` routes `reference` to it.
- `frontend/src/components/layout/NavRail.tsx` gets the Reference badge.
- `frontend/src/styles/tokens.css` gets the leave and arrive keyframes.

**Deleted:**
- `pages/SetupPage.tsx` and `.test.tsx`;
- `components/setup/SetupHeader.tsx`, `FlaggedItems.tsx` and `PendingForms.tsx`, with their tests.

**e2e:** `frontend/e2e/layout.spec.ts` (and `e2e/seed.py` if a fixture is needed).

---

### Task 1: Server: Reference state route, nav count and dates

**Files:**
- Create: `backend/app/reference_counts.py`
- Modify: `backend/app/api/setup.py` (`_proposals_out`, new route), `backend/app/api/glossary.py` (`_form_out`), `backend/app/api/projects.py` (project out near line 133)
- Test: `backend/tests/test_reference_counts.py`, `backend/tests/api/test_reference_state_api.py`

**Interfaces:**
- Produces:
  - `reference_counts(db: Session) -> dict` with exactly these keys: `glossary`, `characters`, `style_guide`, `audit`, `accept_all`, `reject_all`, `declined`.
  - `reference_waiting(db: Session) -> int`: `glossary + characters + style_guide + audit`.
  - `GET /api/projects/{slug}/reference/state` → `{"job": <_job_out or null>, "audit_job": <_job_out or null>, "tabs": {glossary, characters, style_guide, audit}, "accept_all", "reject_all", "declined"}`.
  - `project_out(db, project, *, with_reference: bool = True)`; with it, project out gains `"reference_waiting": int`. `list_all` passes `with_reference=False`, so `GET /projects` has no `reference_waiting` key; every other caller keeps the default.
  - Each proposal out gains `"created_at": iso` and `"decided_at": iso | null`.
  - Each glossary form out gains `"created_at": iso`.

The counts, with `OPEN = ("pending", "flagged")`:
- `glossary`: open `glossary` proposals, plus `GlossaryForm` rows with status `pending`, plus rows with status `flagged`.
- `characters`: open `character` proposals, plus the tags from `unassigned_speakers(db)` that are not the key of an open character proposal.
- `style_guide`: open `style_guide` proposals.
- `audit`: open `audit` proposals.
- `accept_all`: `pending` glossary and character proposals.
- `reject_all`: open glossary, character and style_guide proposals.
- `declined`: `declined` glossary and character proposals.

- [ ] **Step 1: Write the failing tests** (`db` fixture as in `tests/test_style_guide_rejected.py`; lines with speaker tags seeded as `tests/test_line_scope.py` does)

```python
def test_each_tab_counts_what_waits_on_it(db):
    _proposal(db, "glossary", "常連", "pending"); _proposal(db, "glossary", "主", "flagged")
    _proposal(db, "glossary", "猫", "accepted"); _proposal(db, "style_guide", "style_guide", "pending")
    _proposal(db, "audit", "看板", "flagged"); _proposal(db, "audit", "店", "declined")
    entry = _entry(db, "叔母さん"); _form(db, entry, "pending"); _form(db, entry, "flagged"); _form(db, entry, "listed")
    counts = reference_counts(db)
    assert (counts["glossary"], counts["style_guide"], counts["audit"]) == (4, 1, 1)

def test_an_unnamed_tag_with_a_new_character_proposal_counts_once(db):
    _lines(db, speakers=["店長", "店長", "客"])
    _proposal(db, "character", "店長", "pending")
    assert reference_counts(db)["characters"] == 2  # the proposal, and 客

def test_accept_all_reject_all_and_declined(db):
    _proposal(db, "glossary", "a", "pending"); _proposal(db, "glossary", "b", "flagged")
    _proposal(db, "character", "c", "pending"); _proposal(db, "style_guide", "style_guide", "flagged")
    _proposal(db, "glossary", "d", "declined"); _proposal(db, "character", "e", "declined"); _proposal(db, "audit", "f", "declined")
    counts = reference_counts(db)
    assert (counts["accept_all"], counts["reject_all"], counts["declined"]) == (2, 4, 2)

def test_waiting_is_the_sum_of_the_tabs(db):
    _proposal(db, "glossary", "a", "pending"); _proposal(db, "audit", "b", "pending")
    assert reference_waiting(db) == 2
```

```python
def test_state_route_returns_jobs_tabs_and_counts(client, project_slug):
    body = client.get(f"/api/projects/{project_slug}/reference/state").json()
    assert set(body) == {"job", "audit_job", "tabs", "accept_all", "reject_all", "declined"}
    assert set(body["tabs"]) == {"glossary", "characters", "style_guide", "audit"}

def test_project_out_carries_reference_waiting(client, project_slug):
    assert client.get(f"/api/projects/{project_slug}").json()["reference_waiting"] == 0

def test_the_project_list_leaves_reference_waiting_out(client, project_slug):
    assert all("reference_waiting" not in p for p in client.get("/api/projects").json())

def test_proposals_carry_their_dates(client, project_slug, ctx_for):
    # seed one rejected glossary proposal with decided_at set, through ctx_for(project_slug)
    item = client.get(f"/api/projects/{project_slug}/proposals?kind=glossary").json()["items"][0]
    assert item["created_at"] and item["decided_at"]

def test_glossary_forms_carry_created_at(client, project_slug):
    # create an entry, add a form through POST /glossary/{id}/forms
    forms = client.get(f"/api/projects/{project_slug}/glossary").json()[0]["forms"]
    assert forms[0]["created_at"]
```

- [ ] **Step 2: Run the tests and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_reference_counts.py tests/api/test_reference_state_api.py -q`
Expected: FAIL with `ModuleNotFoundError: app.reference_counts`, then 404 and missing keys.

- [ ] **Step 3: Implement**
  - `reference_counts` uses grouped `count` queries, `OPEN_STATUSES` from `app.proposals` and `unassigned_speakers` from `app.characters`.
  - The route sits in `api/setup.py`, beside `/proposals`. It reuses `latest_prepare_job`, `latest_audit_job` and `_job_out`.
  - Dates go out with `.isoformat()`.

- [ ] **Step 4: Run the tests and the touched suites**

Run: `cd backend && .venv/bin/python -m pytest tests/test_reference_counts.py tests/api -q -n auto`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/reference_counts.py backend/app/api/setup.py backend/app/api/glossary.py backend/app/api/projects.py backend/tests/test_reference_counts.py backend/tests/api/test_reference_state_api.py
git commit -m "feat: Reference state route, nav count and proposal and form dates"
```

---

### Task 2: Types, API client and the glossary row model

**Files:**
- Modify: `frontend/src/types.ts`, `frontend/src/services/api.ts`
- Create: `frontend/src/components/reference/glossaryRows.ts`, `frontend/src/components/reference/dates.ts`
- Test: `frontend/src/components/reference/glossaryRows.test.ts`, `frontend/src/components/reference/dates.test.ts`

**Interfaces:**
- Consumes: Task 1's JSON.
- Produces, in `types.ts`:
  - `export interface ReferenceState { job: PrepareJob | null; audit_job: AuditJob | null; tabs: Record<'glossary' | 'characters' | 'style_guide' | 'audit', number>; accept_all: number; reject_all: number; declined: number }`
  - `ProjectOut.reference_waiting?: number` (absent on the Projects list; NavRail reads `?? 0`)
  - `created_at: string; decided_at: string | null` on `GlossaryProposal`, `CharacterProposal`, `StyleGuideProposal` and `AuditProposal`
  - `GlossaryForm.created_at: string`
  - `PrepareJob['summary'].step?: { kind: 'naming' | 'batches' | 'judge_terms' | 'judge_styles'; runner: string; count: number | null }`
  - `LinesParams.source?: string`
- Produces, in `api.ts`: `getReferenceState(slug: string): Promise<ReferenceState>` (GET `reference/state`). `getLines` already passes every `LinesParams` key.
- Produces, in `dates.ts`: `shortDate(iso: string, now?: Date): string`. It gives `"Dec 2"` in the current year and `"Dec 2, 2025"` otherwise, in English month abbreviations.
- Produces, in `glossaryRows.ts`:

```ts
export type RowId = `e${number}` | `p${number}` | `f${number}` | `x${number}`
export type GlossaryRow =
  | { id: `p${number}`; kind: 'proposal'; proposal: GlossaryProposal; japanese: string; english: string }   // pending, flagged or rejected
  | { id: `f${number}`; kind: 'form'; form: PendingForm; entryId: number; japanese: string; english: string }
  | { id: `x${number}`; kind: 'flag'; flag: EntryFlag; entryId: number; japanese: string; english: string }
  | { id: `e${number}`; kind: 'entry'; entry: GlossaryOut; origin: EntryOrigin | null; japanese: string; english: string }
export type EntryOrigin = { by: 'reference' | 'audit'; proposal: GlossaryProposal | AuditProposal; edited: boolean }
export interface GlossarySources { entries: GlossaryOut[]; proposals: GlossaryProposal[]; forms: PendingForm[]; flags: EntryFlag[]; audit: AuditProposal[] }
export interface GlossaryRows { waiting: GlossaryRow[]; live: GlossaryRow[]; rejected: GlossaryRow[] }
export type GlossaryFilter = 'all' | 'waiting' | 'flexible' | 'edited' | 'rejected'
export function buildGlossaryRows(sources: GlossarySources): GlossaryRows
export function filterGlossaryRows(rows: GlossaryRows, filter: GlossaryFilter, query: string): GlossaryRows
export function rowPill(row: GlossaryRow): { label: string; tone: 'ochre' | 'crimson' | 'indigo' | 'neutral' } | null
export function rowSubline(row: GlossaryRow): string
export function findRow(rows: GlossaryRows, id: string | null): GlossaryRow | null
export function overlappingEntry(entries: GlossaryOut[], key: string): GlossaryOut | null
```

The rules the tests pin:
- **Waiting order:** pending and flagged proposals in server order, then forms by `created_at`, then flags by `created_at`.
- **Live order:** entries by `id`, descending.
- **Rejected:** rejected proposals.
- **`origin`:** the accepted glossary proposal, else the accepted audit proposal, whose `payload.live.entry.id === entry.id`. `edited` is `live.state === 'edited'`.
- **Pills:**

  | Row | Pill | Tone |
  |---|---|---|
  | proposal, pending | Proposed | ochre |
  | proposal, flagged | Flagged | crimson |
  | proposal, rejected | Rejected | neutral |
  | form | New form | ochre |
  | flag | Flagged | crimson |
  | entry, `origin?.edited` | Edited since accepted | indigo |
  | entry, flexible | Flexible | neutral |
  | entry, otherwise | none | |

- **Sublines:**
  - proposal: `` `${english} · Reference` ``;
  - form: `` `${form.text} · ${Origin}` `` (`fluency` gives Fluency, `escalate` gives Escalate);
  - flag: `` `${flag.text} · Judge` ``;
  - entry: `[target_term, ...listed form texts].join(' · ')`.
- **Search:** NFKC plus lower case. It matches the Japanese, the English and every form text.
- **Filters:**
  - `waiting` keeps only waiting;
  - `flexible` and `edited` keep only matching live rows;
  - `rejected` keeps only rejected;
  - `all` keeps waiting and live, never rejected.

- [ ] **Step 1: Write the failing tests**

```ts
test('one entry with a new form and a flag has two waiting rows that both name it', () => {
  const rows = buildGlossaryRows({ ...empty, entries: [entry(1)], forms: [form(92, 1)], flags: [flag(93, 1)] })
  expect(rows.waiting.map((r) => r.id)).toEqual(['f92', 'x93'])
  expect(rows.waiting.map((r) => (r.kind === 'form' || r.kind === 'flag') && r.entryId)).toEqual([1, 1])
})
test('a renamed entry finds its accepted proposal through live.entry.id', () => {
  const p = proposal(5, '叔母', 'accepted', { live: { state: 'edited', entry: { ...liveOf(entry(1)) } } })
  const row = buildGlossaryRows({ ...empty, entries: [entry(1, '叔母さん')], proposals: [p] }).live[0]
  expect(row.kind === 'entry' && row.origin).toEqual({ by: 'reference', proposal: p, edited: true })
})
test('search matches halfwidth against fullwidth and English in any case', () => {
  const rows = buildGlossaryRows({ ...empty, entries: [entry(1, 'ＡＢＣ', 'Cat Cafe')] })
  expect(filterGlossaryRows(rows, 'all', 'abc').live).toHaveLength(1)
  expect(filterGlossaryRows(rows, 'all', 'CAFE').live).toHaveLength(1)
})
test('live entries are listed newest first; All leaves rejected out', () => {
  const rows = buildGlossaryRows({ ...empty, entries: [entry(1), entry(7)], proposals: [proposal(3, 'x', 'rejected')] })
  expect(rows.live.map((r) => r.id)).toEqual(['e7', 'e1'])
  expect(filterGlossaryRows(rows, 'all', '').rejected).toEqual([])
  expect(filterGlossaryRows(rows, 'rejected', '').rejected.map((r) => r.id)).toEqual(['p3'])
})
test('pill: edited wins over flexible; a form subline names its stage', () => {
  const p = proposal(5, '叔母', 'accepted', { live: { state: 'edited', entry: liveOf(entry(1)) } })
  const rows = buildGlossaryRows({ ...empty, entries: [{ ...entry(1), kind: 'flexible' }], proposals: [p], forms: [form(92, 1, 'escalate')] })
  expect(rowPill(rows.live[0])?.label).toBe('Edited since accepted')
  expect(rowSubline(rows.waiting[0])).toBe('Auntie Mio · Escalate')
})
test('overlappingEntry finds a term that holds the key or sits inside it', () => {
  expect(overlappingEntry([entry(1, '飼い主くん')], '飼い主')?.id).toBe(1)
  expect(overlappingEntry([entry(1, '猫')], 'ご主人様')).toBeNull()
})
```

```ts
test('shortDate omits the year only in the current year', () => {
  const now = new Date('2026-12-04T00:00:00Z')
  expect(shortDate('2026-12-02T10:00:00Z', now)).toBe('Dec 2')
  expect(shortDate('2025-11-06T10:00:00Z', now)).toBe('Nov 6, 2025')
})
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd frontend && npx vitest run src/components/reference`
Expected: FAIL, modules not found.

- [ ] **Step 3: Implement the types, `getReferenceState`, `shortDate` and `glossaryRows.ts`**

`String.prototype.normalize('NFKC')` does the normalisation; no new dependency.

- [ ] **Step 4: Run the tests and the type check**

Run: `cd frontend && npx vitest run src/components/reference && npx tsc -b --noEmit`
Expected: PASS, and no type errors. Fixtures that build proposals elsewhere may need `created_at` and `decided_at` added.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/types.ts frontend/src/services/api.ts frontend/src/components/reference
git commit -m "feat: glossary row model and Reference state client"
```

---

### Task 3: Header, ⋯ menu and run line

**Files:**
- Create: `frontend/src/components/reference/runLine.ts`, `ReferenceHeader.tsx`, `MoreMenu.tsx`
- Test: `frontend/src/components/reference/runLine.test.ts`, `ReferenceHeader.test.tsx`

**Interfaces:**
- Consumes: `ReferenceState`, `PrepareJob`, `AuditJob` (Task 2).
- Produces:

```ts
export interface RunLine { text: string; tone: 'muted' | 'crimson'; logs: boolean }
export function runLine(job: PrepareJob | null, audit: AuditJob | null): RunLine | null
export const isActive = (job: { status: string } | null): boolean  // queued, running or paused

export interface ReferenceHeaderProps {
  slug: string
  state: ReferenceState | null
  busy: boolean
  onRun: (includeDeclined: boolean) => void
  onStop: () => void
  onAudit: () => void
  onStopAudit: () => void
  onAcceptAll: () => void
  onRejectAll: () => void
}
export function ReferenceHeader(props: ReferenceHeaderProps): JSX.Element
```

The `runLine` rules, first match wins:
1. **An active audit:** `Auditing terms · Batch {done} of {total} · {runner}`. The runner comes from `summary.step?.runner ?? runner?.name`. Leave out the batch part while `chunks_total` is 0.
2. **An active Reference job, by `summary.step.kind`:**
   - `naming`: `Naming speakers · r`;
   - `batches`: `Batch {chunks_done} of {chunks_total} · r`;
   - `judge_terms`: `Judging {count} term(s) · r`;
   - `judge_styles`: `Judging {count} speaking style(s) · r`;
   - no step yet: `Starting`.
3. **Status `cancelled`:** `Stopped at batch {chunks_done} of {chunks_total}` when the step was `batches` and `chunks_total > 0`, else `Stopped`.
4. **Status `failed` or `done_with_errors` with `errors > 0`:** `` `${errors} batch${errors === 1 ? '' : 'es'} failed` ``, crimson, with Logs. Status `failed` with 0 errors: `Failed`, crimson, with Logs.
5. **Otherwise** `null`.

Whether a run is going follows the job status, not whether a step is shown.

- [ ] **Step 1: Write the failing tests**

```ts
test.each([
  [{ kind: 'naming' }, 'Naming speakers · neon'],
  [{ kind: 'batches' }, 'Batch 3 of 12 · neon'],
  [{ kind: 'judge_terms', count: 1 }, 'Judging 1 term · neon'],
  [{ kind: 'judge_styles', count: 4 }, 'Judging 4 speaking styles · neon'],
])('a running step reads %o', (step, text) => {
  expect(runLine(job({ status: 'running', chunks_done: 3, chunks_total: 12, summary: { step: { runner: 'neon', count: null, ...step } } }), null)?.text).toBe(text)
})
test('stopped, failed and auditing lines', () => {
  expect(runLine(job({ status: 'cancelled', chunks_done: 3, chunks_total: 12, summary: { step: { kind: 'batches', runner: 'r', count: null } } }), null)?.text).toBe('Stopped at batch 3 of 12')
  expect(runLine(job({ status: 'cancelled', summary: { step: { kind: 'naming', runner: 'r', count: null } } }), null)?.text).toBe('Stopped')
  expect(runLine(job({ status: 'done_with_errors', errors: 2 }), null)).toEqual({ text: '2 batches failed', tone: 'crimson', logs: true })
  expect(runLine(job({ status: 'done' }), job({ status: 'running', chunks_done: 2, chunks_total: 6, summary: { step: { kind: 'batches', runner: 'hy', count: null } } }))?.text).toBe('Auditing terms · Batch 2 of 6 · hy')
  expect(runLine(job({ status: 'done' }), null)).toBeNull()
})
```

```tsx
test('while running, Stop replaces Run Reference and Audit terms and Accept all waiting are disabled', ...)
  // render with state.job.status 'running': getByRole('button', { name: 'Stop' }); no 'Run Reference';
  // 'Audit terms' and 'Accept all waiting' disabled
test('while auditing, Stop replaces Audit terms and Run Reference is disabled', ...)
test('the More menu shows both counts, focuses its first enabled item and closes on Escape back to More', ...)
  // click More → menu items 'Ask declined terms again 6', 'Reject all waiting 9'; the first has focus;
  // Escape → no menu, More has focus
test('Reject all waiting is disabled at 0 and while running; Ask declined terms again while running or auditing', ...)
test('a click outside closes the menu', ...)
test('the failed line links to Logs', ...)
  // getByRole('link', { name: 'Logs' }) has href '/p/s/logs'; text '2 batches failed' has class text-crimson
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd frontend && npx vitest run src/components/reference/runLine.test.ts src/components/reference/ReferenceHeader.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implement**

Header layout follows the mockup's `.head`: a grid with the title and buttons on one row, and the run line spanning under them. The menu is a `role="menu"` with `role="menuitem"` buttons, each count in a muted span, and `aria-expanded` and `aria-controls` on ⋯. Use `BusyButton`, `primaryButton`, `secondaryButton` and `dangerButton` from `components/common`.

- [ ] **Step 4: Run them and see them pass**

Run: the same command. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/reference/runLine.ts frontend/src/components/reference/runLine.test.ts frontend/src/components/reference/ReferenceHeader.tsx frontend/src/components/reference/ReferenceHeader.test.tsx frontend/src/components/reference/MoreMenu.tsx
git commit -m "feat: Reference header, More menu and run line"
```

---

### Task 4: Page frame: URL state, tabs, poll, guard, nav badge

**Files:**
- Create: `frontend/src/components/reference/referenceUrl.ts`, `frontend/src/components/reference/ProposalQueue.tsx`, `frontend/src/pages/ReferencePage.tsx`
- Modify: `frontend/src/App.tsx` (route `reference` to `ReferencePage`), `frontend/src/components/layout/NavRail.tsx` (Reference `count: project.reference_waiting ?? 0`)
- Delete: `pages/SetupPage.tsx`, `pages/SetupPage.test.tsx`, `components/setup/SetupHeader.tsx` and `.test.tsx`, `FlaggedItems.tsx` and `.test.tsx`, `PendingForms.tsx` and `.test.tsx`
- Test: `frontend/src/components/reference/referenceUrl.test.tsx`, `ProposalQueue.test.tsx`, `frontend/src/pages/ReferencePage.test.tsx`, `NavRail.test.tsx` (one new test)

**Interfaces:**
- Consumes: Tasks 2 and 3.
- Produces:

```ts
export type TabKey = 'glossary' | 'characters' | 'style-guide' | 'audit'
export const TAB_COUNT: Record<TabKey, keyof ReferenceState['tabs']>  // 'style-guide' → 'style_guide'
export function useReferenceUrl(): {
  tab: TabKey; filter: string | null; item: string | null
  setTab: (tab: TabKey) => void                                            // push; clears filter and item
  setFilter: (filter: string | null) => void                               // replace; clears item
  setItem: (item: string | null, opts?: { replace?: boolean }) => void     // push by default
}
// URL: /p/<slug>/reference?tab=characters&filter=waiting&item=e12. tab=glossary and filter=all are left out.
// An unknown tab reads as glossary.

export interface TabProps {             // in referenceUrl.ts; every tab component receives these
  slug: string
  reloadKey: number                     // bumps on each poll tick, after a header action and after an assistant change
  onChanged: () => void                 // the tab wrote something: the page re-reads its state and the shell
  onDirtyChange: (dirty: boolean) => void
}
export function ProposalQueue(props: TabProps & { kind: 'character' | 'style_guide' }): JSX.Element
```

The page (`ReferencePage({ slug })`) does the following:
- **State:** it loads `getReferenceState` on mount, on each `reloadKey` and after every write.
  - While `state.job` or `state.audit_job` is active, it re-reads every 2000 ms and bumps `reloadKey` each time.
  - After every write and whenever `tabs` change, it calls `useShellRefresh()()`, so the nav badge follows.
- **Header actions:**
  - Run: `startPrepare(slug, includeDeclined)`.
  - Stop: `stopJob(slug, state.job.id)`.
  - Audit: `startAudit(slug)` and `setTab('audit')`.
  - Stop audit: `stopJob(slug, state.audit_job.id)`.
  - Accept all: `acceptAllProposals(slug)`, then a `role="status"` line `N accepted, M skipped`, as today.
  - Reject all: `rejectRemaining(slug)`.
  - A failure shows the server detail in a `role="alert"` line under the header.
- **Tabs:** a `role="tablist"` with the four tabs and arrow, Home and End keys, as `SetupPage` has today. Each count pill is ochre when above 0.
  - Only the active tab is mounted.
  - Glossary mounts Task 5's `GlossaryTab`; until that task lands, a placeholder `<div />`.
  - Characters mounts `ProposalQueue kind="character"`.
  - Style guide mounts `ProposalQueue kind="style_guide"`.
  - Audit mounts `AuditPanel`, with `refreshKey` bumped after an audit starts.
- **Guard:** the page holds `dirty` from the tab's `onDirtyChange`.
  - The tab's `onDirtyChange(v)` sets `dirtyRef.current = v` at once, as well as the state that renders the prompt.
  - `useBlocker(({ currentLocation: a, nextLocation: b }) => dirtyRef.current && (a.pathname !== b.pathname || a.search !== b.search))`. The ref, not the rendered `dirty`, because a save calls `onDirtyChange(false)` and then navigates in the same handler, before a re-render.
  - Rule for every tab: after a write succeeds, call `onDirtyChange(false)` before `setItem` or `setTab`.
  - It renders `UnsavedPrompt` (`components/settings/UnsavedPrompt`) while blocked.
- **Assistant:** `useAssistantChanges` bumps `reloadKey`. Each tab calls `useAssistantFocus` for its own selection.
- **`ProposalQueue`:** today's queue for one kind, cut down from `SetupPage`.
  - It loads `getProposals(slug, kind)` on mount and on `reloadKey`.
  - Chips: Pending (pending plus flagged), Accepted, Rejected, and Edited since for `style_guide` only.
  - `ProposalList` plus `ProposalDetail`. Accept, reject, restore and roll back call the API, then `onChanged()`. j and k move.
  - Selection and filter are local state. This tab is replaced in Parts C and D.

- [ ] **Step 1: Write the failing tests**

```tsx
// referenceUrl.test.tsx (MemoryRouter + a probe component)
test('tab, filter and item read from the URL; glossary and all are the defaults', ...)
test('setTab clears filter and item; setFilter clears item; an unknown tab reads as glossary', ...)

// ProposalQueue.test.tsx
test('lists pending and flagged character proposals and accepts the selected one, then calls onChanged', ...)
test('style guide chips include Edited since; character chips do not', ...)

// ReferencePage.test.tsx (mock services/api; data router via createMemoryRouter so useBlocker works)
test('renders the four tabs with their counts; a count above 0 is ochre', ...)
  // getReferenceState → tabs { glossary: 4, characters: 0, style_guide: 1, audit: 3 }
test('?tab=audit opens the Audit tab; clicking Characters writes tab=characters to the URL', ...)
test('while a run is active the state is read again every 2 seconds and stops when it ends', ...)  // fake timers
test('a write refreshes the shell so the nav badge follows', ...)  // spy on the ShellContext refresh
test('with an open edit, switching tab asks before leaving; Stay keeps the tab, Discard switches', ...)
  // vi.mock('../components/reference/ProposalQueue') with a stub that calls onDirtyChange(true); open ?tab=characters
test('a tab that clears dirty and navigates in the same handler is not asked', ...)
  // the stub's button calls onDirtyChange(false) then navigates to ?tab=glossary in one handler; no alertdialog, tab switched

// NavRail.test.tsx
test('Reference shows the reference_waiting count', ...)  // project.reference_waiting 9 → badge 9 on the Reference link
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd frontend && npx vitest run src/components/reference src/pages/ReferencePage.test.tsx src/components/layout/NavRail.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implement the URL hook, `ProposalQueue` and the page; swap the route; add the badge; delete the old files**

- [ ] **Step 4: Run the frontend suite, build and lint**

Run: `cd frontend && npm test && npm run build && npm run lint`
Expected:
- the suite passes, apart from the known `NeedsYou.test.tsx` flake (rerun before blaming);
- the build is clean;
- lint shows only the three existing `set-state-in-effect` warnings in `GetScriptsPanel.tsx`.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/reference frontend/src/pages/ReferencePage.tsx frontend/src/pages/ReferencePage.test.tsx frontend/src/App.tsx frontend/src/components/layout/NavRail.tsx frontend/src/components/layout/NavRail.test.tsx
git rm frontend/src/pages/SetupPage.tsx frontend/src/pages/SetupPage.test.tsx frontend/src/components/setup/SetupHeader.tsx frontend/src/components/setup/SetupHeader.test.tsx frontend/src/components/setup/FlaggedItems.tsx frontend/src/components/setup/FlaggedItems.test.tsx frontend/src/components/setup/PendingForms.tsx frontend/src/components/setup/PendingForms.test.tsx
git commit -m "feat: Reference page frame with URL state, tabs, poll and guard"
```

---

### Task 5: Glossary tab data and list card

**Files:**
- Create: `frontend/src/components/reference/GlossaryTab.tsx`, `GlossaryList.tsx`, `JaName.tsx`
- Modify: `frontend/src/styles/tokens.css` (motion), `frontend/src/pages/ReferencePage.tsx` (mount `GlossaryTab`), `frontend/src/components/common/FilterChips.tsx` (optional count)
- Test: `frontend/src/components/reference/GlossaryList.test.tsx`, `GlossaryTab.test.tsx`, `JaName.test.tsx`

**Interfaces:**
- Consumes:
  - `TabProps` and `useReferenceUrl` (Task 4);
  - `buildGlossaryRows`, `filterGlossaryRows`, `findRow`, `rowPill` and `rowSubline` (Task 2);
  - `getGlossary`, `getProposals(slug, 'glossary')`, `getPendingForms`, `getEntryFlags`, `getAudit`.
- Produces:

```ts
export function GlossaryTab(props: TabProps): JSX.Element
export interface GlossaryListProps {
  rows: GlossaryRows               // already filtered
  liveTotal: number                // "In the glossary N" counts the filtered live rows
  selectedId: string | null
  leavingId: string | null         // a row leaving Waiting
  arrivedIds: ReadonlySet<string>  // rows that just landed (accept) or just arrived (a poll)
  query: string
  onQuery: (q: string) => void
  filter: GlossaryFilter
  onFilter: (f: GlossaryFilter) => void
  onSelect: (id: string) => void
  onAddTerm: () => void            // Task 7 wires the edit form; until then it selects nothing
}
export function JaName({ text }: { text: string }): JSX.Element  // <span lang="ja" class="ja-name">, with <wbr> after each ・
export const MOVE_MS = 260
```

**`GlossaryTab`:**
- **Loading:** it loads the five sources in parallel on mount and on each `reloadKey`, and keeps the last good set.
  - When a re-read fails, it shows "Could not load the glossary." and a Retry button, and keeps the rows.
  - Rows whose ids were not in the previous set join `arrivedIds` for 1400 ms. This does not happen on the first load.
- **Selection:** the shown item is `item ?? first waiting row ?? first live row`. On desktop the fallback is never written to the URL.
  - Selecting a row calls `setItem(id)`.
  - `j` and `k` call `setItem(next, { replace: true })`. They skip while typing, as `isTyping` decides.
  - `/` focuses search.
- **Layout:** the list card and the detail card sit in a grid, `360px minmax(0,1fr)` at 1280 px and wider, `288px minmax(0,1fr)` below.
  - The detail is a placeholder until Task 6.
  - At 720 px and below, the list is hidden when `item` is set; the detail is hidden when it is not.
- **The list card:**
  - `ScrollRegion`, the search input, then `FilterChips` with All, Waiting, Flexible, Edited since accepted and Rejected.
  - The groups "Waiting for you N" (ochre heading), "In the glossary N" and "Rejected N". An empty group is left out.
  - Each row has a `JaName` headword, a pill and a subline.
  - The footer reads `j` `k` move and `/` search.
  - **Add term** sits as a small secondary button beside the search.
  - The chips show no counts, as in the mockup: `Chip.count` in `components/common/FilterChips.tsx` becomes optional and is drawn only when given, so existing callers do not change.
- **Assistant:** `useAssistantFocus({ proposal_id })` names the shown row's proposal when it is a `p` row.
  - The selected row has an indigo left rule on an indigo tint and scrolls into view.

**Motion in `tokens.css`:**
- `@keyframes ref-leave` (to `opacity: 0`, with a collapsed height) and `@keyframes ref-arrive` (from `var(--moss-tint)` to transparent).
- The classes `.ref-leaving` (`MOVE_MS`, ease-in, forwards) and `.ref-arrived` (1400 ms, ease-out).
- Both get `animation: none` under `@media (prefers-reduced-motion: reduce)`.
- `.ja-name` is `word-break: keep-all; overflow-wrap: anywhere;`.

- [ ] **Step 1: Write the failing tests**

```tsx
test('groups waiting rows over live rows with their counts, pills and sublines', ...)
  // 'Waiting for you 2', 'In the glossary 3'; row '常連さん' pill 'Proposed', subline 'regular · Reference'
test('search and chips narrow the rows; Rejected shows only rejected proposals', ...)
test('j and k move the selection and / focuses search; typing in search does not move', ...)
test('the footer and the search placeholder read as the spec says', ...)
  // getByPlaceholderText('Search Japanese or English'); getByText('move'); getByText('search')
test('a leaving row and an arrived row carry the motion classes', ...)
test('JaName puts a break opportunity only after ・', ...)
  // render 'ニコラ・ケフェウス' → container.querySelectorAll('wbr').length === 1
test('GlossaryTab shows the first waiting row without writing it to the URL', ...)
test('GlossaryTab marks rows that arrive on a re-read, not on the first load', ...)
test('a failed re-read keeps the rows and offers Retry', ...)
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd frontend && npx vitest run src/components/reference`
Expected: FAIL.

- [ ] **Step 3: Implement**

- [ ] **Step 4: Run the tests and the build**

Run: `cd frontend && npx vitest run src/components/reference src/pages/ReferencePage.test.tsx && npm run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/reference frontend/src/styles/tokens.css frontend/src/pages/ReferencePage.tsx
git commit -m "feat: Glossary tab list with waiting and live groups"
```

---

### Task 6: Entry read view: forms, flags, lines, History

**Files:**
- Create: `frontend/src/components/reference/EntryDetail.tsx`, `EntryForms.tsx`, `EntryFlags.tsx`, `EntryHistory.tsx`, `SampleLines.tsx`
- Modify: `frontend/src/components/reference/GlossaryTab.tsx` (render `EntryDetail` for `entry`, `form` and `flag` rows)
- Test: `EntryDetail.test.tsx`, `EntryForms.test.tsx`, `EntryHistory.test.tsx`, `SampleLines.test.tsx` (all in `components/reference/`)

**Interfaces:**
- Consumes: `GlossaryRow` and `EntryOrigin` (Task 2); `shortDate`; `LineLink` (`components/common/LineLink`); `keepGlossaryForm`, `removeGlossaryForm`, `rollbackProposal`, `getLines`.
- Produces:

```ts
export interface EntryDetailProps {
  slug: string
  entry: GlossaryOut
  origin: EntryOrigin | null
  forms: PendingForm[]          // this entry's new forms
  flags: EntryFlag[]            // this entry's flags
  focus: { form?: number; flag?: number }   // highlight and scroll this box into view
  busy: boolean
  error: string | null
  onKeep: (form: PendingForm, whenNote: string) => void   // keepGlossaryForm(slug, id, { when_note: whenNote.trim() })
  onRollBackForm: (form: PendingForm) => void   // removeGlossaryForm
  onRemoveForm: (form: GlossaryForm) => void    // removeGlossaryForm; listed forms and hints
  onDismissFlag: (flag: EntryFlag) => void      // removeGlossaryForm(slug, flag.id)
  onRollBack: (proposal: GlossaryProposal | AuditProposal) => void  // rollbackProposal
  onEdit: () => void            // Task 7
  onDelete: () => void          // Task 7
}
export function SampleLines({ slug, term, forms }: { slug: string; term: string; forms: string[] }): JSX.Element | null
export function markTerms(text: string, terms: string[]): ReactNode[]  // wraps each case-insensitive hit in <b>
```

**`EntryDetail`, top to bottom:**
1. **Heading.** The pair `Japanese` over `JaName(source_term)` and `English` over `target_term`, with **Edit** and **Delete** at the right.
2. **Facts strip.** `<dl>` with Category and Kind.
3. **Flag boxes** (`EntryFlags`).
   - Each box: a crimson outline on `--bad-bg`, with the heading "Flagged by the judge".
   - Then the wanted form in bold, the reason, the `#line` link and **Dismiss**.
4. **Note** for a fixed entry, or **Forms** (`EntryForms`) for a flexible entry or one with new forms. The Forms list, numbered:
   - the main form with `· main` and `entry.notes` as its when-note;
   - each listed form, with `· added by you` (origin `owner`) or `· added by the judge` (origin `judge`), its when-note, the judge's `reason` muted when the judge added it, and **Remove**;
   - each new form in an ochre box (`--need-bg`, `--need-line`):
     - `` Fluency used it on #line. Draft's note: "…" `` (the stage from `origin`);
     - a required textarea labelled "When should this form be used?", empty, one per form (local state keyed by form id);
     - **Keep** (disabled while the textarea is blank after trim) and **Roll back**;
     - a quote with the line's Japanese, then its English with the form in a moss `<mark>`, read with `getLineDetail(slug, form.line_id)`. With no `line_id` there is no quote.
5. **Hints** (status `suggested`), when there are any: text and **Remove**.
6. **Lines** (`SampleLines`, with the term and `[target_term, ...listed forms]`).
   - It fetches `getLines(slug, { source: term, limit: 5, offset: 0 })`. Each row is the Japanese (muted) over the English, both through `markTerms`, then a `LineLink`.
   - **Show more** fetches `limit: 10` at the next offset and appends. It is shown only while `items.length < total`.
   - The section is left out when `total` is 0.
7. **History** (`EntryHistory`), newest first, as a timeline:
   - **Each new form:** "Fluency · {shortDate(created_at)}", then "Used the form **X** on #line; waiting for you." with an ochre dot.
   - **When `origin.edited`:** "After it was accepted", then "Edited: now **{target_term}**, fixed." or "Edited: now flexible with {1 + listed} forms.", then " Roll back is off while the entry differs from what was accepted."
   - **Otherwise:** "Now", then "As accepted." and a **Roll back** button.
   - **Last:** for `by: 'reference'`, "Reference · {date}", then "Proposed **{english}**, {kind}; accepted." and a "Why Reference proposed it" disclosure button that shows `proposal.note` in place. For `by: 'audit'`, "Term audit · {date}", then "Accepted **{english}**, automatically." or "…, by the judge." (from `payload.accepted_by`).
   - With no `origin`, the History section is left out.

The box that `focus` names gets `.ref-arrived` and `scrollIntoView({ block: 'center' })` once.

**`GlossaryTab` writes:**
- Each write runs through one `act(call)`: `busy`, then the call, then `onChanged()` and a re-read.
- A 404 re-reads and shows no message. Any other error, a 409 included, shows its detail in the detail card.
- Rolling back an entry selects `p<id>` of the returned proposal.

- [ ] **Step 1: Write the failing tests**

```tsx
test('a fixed entry shows the pair, the facts strip and Note none', ...)
  // getByText('Japanese'), getByText('English'), getByText('Category'), getByText('Kind'); Note reads 'none'
test('a flexible entry numbers its forms and marks main, added by you and added by the judge', ...)
test('a new form sits in an ochre box with a when-note box, Keep and Roll back; Keep waits for a when-note', ...)
  // Keep disabled while blank; type '  When Ria teases her  ' → click Keep → onKeep(form, '  When Ria teases her  ');
  // GlossaryTab test: keepGlossaryForm(slug, 92, { when_note: 'When Ria teases her' })
test('one entry with a new form and a flag: each row opens the entry with its own box focused', ...)  // Review Focus 1
test('History: an edited entry has no Roll back; an unedited one has Roll back; an audit origin reads Term audit', ...)
test('Why Reference proposed it opens the reason in place', ...)
test('SampleLines shows 5, Show more appends 10 and disappears at the end; none at all leaves the section out', ...)
  // getLines mocked: total 12 → 5 rows + Show more; click → 12 rows (one call with offset 5, limit 10); no Show more
test('markTerms bolds every form case-insensitively', ...)
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd frontend && npx vitest run src/components/reference`
Expected: FAIL.

- [ ] **Step 3: Implement**

- [ ] **Step 4: Run them and see them pass**

Run: the same command. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/reference
git commit -m "feat: glossary entry read view with forms, flags, lines and History"
```

---

### Task 7: Entry edit, Add term and Delete

**Files:**
- Create: `frontend/src/components/reference/EntryEdit.tsx`
- Modify: `frontend/src/components/reference/GlossaryTab.tsx`
- Test: `frontend/src/components/reference/EntryEdit.test.tsx`, `GlossaryTab.test.tsx` (edit cases)

**Interfaces:**
- Consumes: `createGlossaryEntry`, `updateGlossaryEntry`, `deleteGlossaryEntry`; `GlossaryForms` (`components/settings/GlossaryForms`) and `useReportDirty` (`components/settings/useDirty`); `TabProps.onDirtyChange`.
- Produces:

```ts
export interface EntryEditProps {
  slug: string
  entry: GlossaryOut | null        // null: a new term
  busy: boolean
  error: string | null
  onSave: (body: GlossaryBody) => void
  onCancel: () => void
  onFormsChanged: () => void
  onDirtyChange: (dirty: boolean) => void
}
export function EntryEdit(props: EntryEditProps): JSX.Element
export function exclusionsOf(text: string): string[]   // split on , and line breaks, trim, drop empties, dedupe
```

**The form:**
- The heading keeps the Japanese pair, with Cancel and **Save entry** at the right.
- The fields, two per row, with Note and Excluded phrases full width:
  - Japanese, English;
  - Category (`location`, `item`, `concept`, `other`), Kind (`fixed`, `flexible`);
  - Note (a textarea);
  - Excluded phrases, an input showing `source_exclusions.join(', ')` with the placeholder `Longer phrases this term must not match, comma-separated`.
- For a saved flexible entry, `GlossaryForms` renders under the fields, unchanged.
- It reports dirty, the forms editor's dirty included, through `onDirtyChange`.

**`GlossaryTab`:**
- **Edit** turns the detail into `EntryEdit`. Save calls `updateGlossaryEntry` and returns to the read view. A failure keeps the form open with the detail shown.
- **Add term** selects nothing and shows `EntryEdit` with `entry: null`. Save calls `createGlossaryEntry`, then `onDirtyChange(false)`, then `setItem('e<id>')`.
- **Delete** calls `deleteGlossaryEntry`, then `setItem(null)`.
- **Draft safety:**
  - The edit draft lives in `EntryEdit`, keyed by the entry id. A re-read (`reloadKey`) does not reset it.
  - The tab does not leave edit mode on a re-read unless the entry is gone.
  - When the entry is gone, a `role="alert"` line reads "This entry was deleted." and the form closes.

- [ ] **Step 1: Write the failing tests**

```tsx
test('Edit shows the six fields with the spec placeholder, and Cancel and Save entry', ...)
test('Save entry sends the edited body with exclusions split on commas', ...)
  // type '常連さんたち, 常連さん方' → updateGlossaryEntry(slug, 1, expect.objectContaining({ source_exclusions: ['常連さんたち', '常連さん方'] }))
test('a flexible entry shows the forms editor under the fields', ...)  // getByLabelText('New form')
test('Add term saves a new entry and opens it', ...)  // createGlossaryEntry → item=e9; onDirtyChange(false) was called before the URL changed
test('a poll while editing keeps the typed text and still reports dirty', ...)  // Review Focus 3: bump reloadKey, value kept, onDirtyChange(true) last
test('Delete removes the entry and clears the selection', ...)
test('exclusionsOf trims, drops empties and dedupes', ...)
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd frontend && npx vitest run src/components/reference`
Expected: FAIL.

- [ ] **Step 3: Implement**

- [ ] **Step 4: Run them and see them pass**

Run: the same command. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/reference
git commit -m "feat: glossary entry edit, Add term and Delete on Reference"
```

---

### Task 8: Proposal, flagged and rejected detail; accept motion

**Files:**
- Create: `frontend/src/components/reference/ProposalView.tsx`
- Modify: `frontend/src/components/reference/GlossaryTab.tsx`
- Test: `frontend/src/components/reference/ProposalView.test.tsx`, `GlossaryTab.test.tsx` (settle cases)

**Interfaces:**
- Consumes: `GlossaryFields` (`components/setup/fields/GlossaryFields`), `initialEdit` (`components/setup/proposalEdit`), `overlappingEntry` and `SampleLines`; `acceptProposal`, `rejectProposal` and `restoreProposal`.
- Produces:

```ts
export interface ProposalViewProps {
  slug: string
  proposal: GlossaryProposal
  against: GlossaryOut | null       // overlappingEntry(entries, proposal.key)
  busy: boolean
  error: string | null
  onAccept: (edit?: ProposalEdit) => void
  onReject: () => void
  onRestore: () => void
  onOpenEntry: (entryId: number) => void
  onDirtyChange: (dirty: boolean) => void
}
export function ProposalView(props: ProposalViewProps): JSX.Element
export function judgeSuggestion(p: GlossaryProposal): ProposalEdit | null  // moved here from the deleted FlaggedItems
```

**`ProposalView`:**
- **The band.** Ochre (`--need-bg` with `--need-line`), or crimson (`--bad-bg` with `--bad-line`) when the proposal is flagged.
  - The pair `Japanese` over `JaName(key)` and `English` over `payload.english`.
  - The facts strip, with Category and Kind.
  - The buttons, by status:
    - **pending:** **Accept** (primary), **Edit, then accept**, **Reject**.
    - **flagged:** a "Flagged by the judge" heading, the judge's `gate`, then its `reason` (each when present) as paragraphs.
      - Then the side-by-side boxes. "Already in the glossary" (when `against`) holds the pair and **Open entry**. "The judge suggests" (when `judgeSuggestion`) holds the English and the note.
      - Then **Accept suggestion** (primary, only with a suggestion), **Accept as proposed**, **Edit, then accept**, **Reject**. Without a suggestion, Accept as proposed reads **Accept** and is primary.
    - **rejected:** **Restore** only.
- **Edit, then accept** replaces the band's buttons with `GlossaryFields`, then **Accept** and **Cancel**, and reports dirty.
- **Below the band:** "**Why Reference proposed it.**" and `proposal.note`, on `--why`. Then `SampleLines` with the key and `[english]`.

**`GlossaryTab` settle:**
- **Accept:**
  1. Set `leavingId` to the row.
  2. Run `acceptProposal` and the `MOVE_MS` wait together (`Promise.all`; the wait is 0 when `matchMedia('(prefers-reduced-motion: reduce)')` matches). Clear `leavingId` in `finally`, so a refused call puts the row back.
  3. On success: `onChanged()`, then re-read.
  4. Put `e<payload.live.entry.id>` in `arrivedIds`, call `onDirtyChange(false)` (an Edit, then accept was open), then `setItem` it.
  - If the reply carries no live entry, select the next waiting row.
- **Reject:** the same leave motion beside `rejectProposal`, then select the next waiting row, else the first live row.
- **Restore:** `restoreProposal`, then select `p<id>`.
- **Errors:** a 404 or 409 re-reads (Review Focus 2). A 409 shows its detail; a 404 shows nothing.

- [ ] **Step 1: Write the failing tests**

```tsx
test('a pending proposal shows its band with Accept, Edit then accept and Reject, then the reason and lines', ...)
test('a flagged proposal shows the judge reason, the clashing entry with Open entry, and Accept suggestion first', ...)
test('a flagged proposal with no overlapping entry and no suggestion shows neither box and a primary Accept', ...)
test('a rejected proposal offers only Restore', ...)
test('Edit, then accept sends the edited fields', ...)  // acceptProposal(slug, 301, expect.objectContaining({ english: 'master' })); onDirtyChange(false) was called before the URL changed
test('accepting moves the row out of Waiting and selects the new entry with the arrive mark', ...)
  // reduced motion mocked to match → no wait; after accept, URL item=e12 and row e12 has class ref-arrived
test('an accept answered 409 re-reads and shows the detail; a 404 re-reads silently', ...)  // Review Focus 2; after the 409 the row p301 has no ref-leaving class
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd frontend && npx vitest run src/components/reference`
Expected: FAIL.

- [ ] **Step 3: Implement**

- [ ] **Step 4: Run the frontend suite, build and lint**

Run: `cd frontend && npm test && npm run build && npm run lint`
Expected: PASS. Lint as in Task 4.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/reference
git commit -m "feat: glossary proposal, flagged and rejected detail with accept motion"
```

---

### Task 9: Layout checks: both themes, two widths and a phone

**Files:**
- Modify: `frontend/e2e/layout.spec.ts`, and `frontend/e2e/seed.py` only if a fixture needs a field
- Test: the spec itself

**Interfaces:**
- Consumes: the `layout-forms.json` fixture (`japanese` is a 20-character term with no `・`, `long_reason`, `long_note`, `pending_forms`, `glossary`, and `flagged.proposals` and `flagged.entry_flags`).

**Changes:**
- **Remove** the Reference half of "Reference Forms and Glossary forms wrap long Japanese text and notes in both themes". That is the loop that clicks the Forms and Flagged tabs. The Settings half stays until Part E.
- **Remove** "Reference detail shows the live glossary entry beside the proposal in both themes".
- **Add** "Reference Glossary list and detail fit in both themes at 896 and 1440".
  - **Routes:**
    - `**/reference/state` returns tabs `{ glossary: 3, characters: 0, style_guide: 0, audit: 0 }` with no jobs;
    - `glossary` returns `[fixture.glossary]`, plus pending forms, flags and proposals;
    - `audit` returns empty;
    - `**/lines?*` returns 7 lines whose source holds `japanese`.
  - **For each theme and width, visit:**
    - `?item=f92`: the ochre box is visible and inside the detail card;
    - `?item=x93`: the flag box shows `long_reason` inside the card;
    - `?item=p301`: the band, the reason and Show more are inside the card;
    - `?item=e1`, then click Edit: the six fields fit and the forms editor shows.
  - **Each visit asserts:** document overflow ≤ 2 px; detail `scrollWidth - clientWidth` ≤ 2; the `h2` or headword `[lang="ja"]` inside the card; the list row title not wrapped onto a second line.
- **Add** "on a phone the Glossary list opens a detail with a back link" at 390 × 844, in both themes.
  - The list is visible and the detail hidden.
  - Clicking the first row shows the detail and hides the list.
  - The back link returns to the list, and the URL has no `item`.
  - Document overflow ≤ 2 px.
- **Add** `'/p/layout/reference?tab=glossary'` to `PAGES`, unless the existing `reference` path already covers it.

- [ ] **Step 1: Write the new checks (they fail on the old page)**

- [ ] **Step 2: Run them**

Run: `cd frontend && npm run build && npx playwright test e2e/layout.spec.ts`
Expected: the new checks pass, with only the known `log prose stays whole while paths wrap inside a narrow pane` failure. Fix layout in the components, not in the checks.

- [ ] **Step 3: Run the whole e2e suite**

Run: `cd frontend && npm run e2e`
Expected: everything passes apart from the known narrow-log failure.

- [ ] **Step 4: Commit**

```bash
git add frontend/e2e/layout.spec.ts frontend/e2e/seed.py
git commit -m "test: Reference Glossary layout in both themes, two widths and a phone"
```

---

## After the last task

- **Backend:** `cd backend && .venv/bin/python -m pytest -n auto`. Expect the known Siglus failures only; a checkout without `siglus_ssu` adds five extract-job tests.
- **Frontend:** `cd frontend && npm test && npm run build && npm run lint`.
- **AGENTS.md:** add a "Reference merge, Part B" entry under "Where the plan stands". It covers:
  - what the part built;
  - the calls above;
  - that Part B, like Part A, is not deployed until Part D;
  - the Characters count shown against the interim queue;
  - the test counts.
- **Field check** (owner's Windows box, with Part D): on `dc5fl` or `daunyasan`, in Light and Dark at 896 and 1440 px and on a phone, check:
  - a Run Reference with the run line through naming, batches and judge steps;
  - accepting a proposal and watching it land in the list;
  - Keep on a new form;
  - an edit with the guard on a tab switch.
