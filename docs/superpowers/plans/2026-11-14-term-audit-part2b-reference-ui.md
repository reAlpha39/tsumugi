# Term Audit, Part 2b: Reference UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reference gets an "Audit terms" button and an Audit tab that shows the owner only the audit proposals waiting for them, with each rendering, its count and `#line` links, and three actions; the rest sit collapsed, with Roll back on accepted ones.

**Architecture:** An own tab, like Forms and Flagged: `AuditPanel` (container: loads `GET /audit`, polls while the audit job runs, shows the job line and Stop, the waiting list and three collapsed sections) renders one `AuditCard` per proposal (presentational: renderings, links, actions). `SetupPage` adds the tab and its badge; `SetupHeader` adds "Audit terms" beside Rescan. Actions use the existing proposal routes. Built on Part 2a's API, unchanged.

**Tech Stack:** React, TypeScript, Vite, Tailwind, Vitest with Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-14-term-audit-design.md`, "What the owner sees". Part 2a's plan (`docs/superpowers/plans/2026-11-14-term-audit-part2a-backend.md`, Task 8) defines the routes and shapes used here; 2a must be merged first.

## Global Constraints

- By default only the proposals waiting for the owner show (status `pending` or `flagged`). Accepted, declined and rejected ones are listed collapsed; accepted ones have Roll back, disabled with its reason when the live entry was edited (a flexible audit entry always reads edited: its listed forms).
- Each proposal shows the term, each rendering with its count and `#line` links (to `/p/<slug>/lines?line=<id>`), the not-found lines, and the model's note.
- Actions: pick a rendering (accept as a fixed entry), keep several (accept as a flexible entry with those forms, 2 to `FORM_CAP` = 4 renderings in all), reject (not a term).
- UI rules (AGENTS.md): no gradients or shadows, no emoji or sparkle icons, no all-caps labels; IBM Plex Sans; monospace only where AGENTS.md allows it (not for `#line` ids); rounded flat cards (`Card`), status pills (`Pill`); Light and Dark at 896 and 1440 px with no horizontal overflow.
- Japanese text carries `lang="ja"`; long words wrap (`break-words [overflow-wrap:anywhere]`, as `FlaggedItems` does).
- Commit messages `<type>: <description>`; stage files by name; work in a worktree.

## Review Focus

- A proposal settled elsewhere (by the Judge, another device or the assistant) while the card is open: an action that gets 404 or 409 reloads the list and shows the server's reason, as `FlaggedItems` does. Pinned in Task 2.
- Keep several with more than 4 renderings selected: the button stays disabled and says why, and the server's 422 is shown if it comes anyway. Pinned in Task 1.
- A term with dozens of line ids or a rendering with no break opportunity must not widen the card or the page. Pinned in Task 4.
- The audit job starts while the Scan job's tab is open, or the Scan starts while the audit runs: the other button is disabled and a 409 shows as an error, not a crash. Pinned in Task 3.
- A waiting proposal with no group (decision `not_found` with nothing found): only "Not a term" is offered. Pinned in Task 1.

---

### Task 1: types, API calls and `AuditCard`

**Files:**
- Modify: `frontend/src/types.ts`, `frontend/src/services/api.ts`, `frontend/src/test/factories.ts`
- Create: `frontend/src/components/setup/AuditCard.tsx`
- Test: `frontend/src/components/setup/AuditCard.test.tsx`

**Interfaces:**
- Consumes (Part 2a, Task 8): `POST /api/projects/{slug}/audit` → `201 {"id": number}`; `GET /api/projects/{slug}/audit` → `{job, counts: {waiting, accepted, declined, rejected}, items}`; `POST /proposals/{id}/accept` with `{english?, kind?, forms?}`, `/reject`, `/restore`, `/rollback`, each returning the updated proposal.
- Produces, in `types.ts`:

```ts
export type AuditStatus = ProposalStatus | 'declined'
export type AuditDecision = 'consistent' | 'majority' | 'no_majority' | 'not_found' | 'not_term'
export interface AuditGroup { spelling: string; spellings: string[]; count: number; line_ids: number[] }
export interface AuditPayload {
  english: string
  category: GlossaryCategory
  entry_note: string
  kind: GlossaryKind
  suggested: string
  decision: AuditDecision
  groups: AuditGroup[]
  not_found: number[]
  term_lines: number
  sample_line_ids: number[]
  forms?: string[]
  accepted_by?: 'audit'
  judged?: GlossaryPayload['judged']
  live?: LiveGlossary
}
export interface AuditProposal {
  id: number; kind: 'audit'; key: string; status: AuditStatus; note: string | null
  payload: AuditPayload; samples: ProposalSample[]
}
export type AuditSummary = Record<'checked' | 'accepted' | 'judged' | 'declined' | 'waiting' | 'sent_back', number>
export interface AuditJob extends Omit<PrepareJob, 'summary'> {
  summary: PrepareJob['summary'] & { audit?: AuditSummary }
}
export interface AuditOut {
  job: AuditJob | null
  counts: { waiting: number; accepted: number; declined: number; rejected: number }
  items: AuditProposal[]
}
```

  `ProposalEdit` gains `forms?: string[]`. In `api.ts`: `startAudit(slug: string): Promise<{ id: number }>` and `getAudit(slug: string): Promise<AuditOut>`. In `factories.ts`: `auditProposal(id: number, overrides?: Partial<AuditProposal>): AuditProposal` (default: key `羽休山${id}`, pending, decision `no_majority`, groups Haneyasumi 2 lines `[1, 2]` and Hayasume 2 lines `[3, 4]`, `term_lines` 4, `not_found` `[]`). `FORM_CAP = 4` exported from `AuditCard.tsx`.
- Produces: `AuditCard(props: AuditCardProps): JSX.Element` with

```ts
interface AuditCardProps {
  slug: string
  item: AuditProposal
  busy: boolean
  onAccept: (id: number, edit: ProposalEdit) => void | Promise<void>
  onReject: (id: number) => void | Promise<void>
  onRestore: (id: number) => void | Promise<void>
  onRollback: (id: number) => void | Promise<void>
}
```

Card copy, exactly: the article's accessible name `${key} audit proposal`; the term as `h2 lang="ja"`; per group a row `"{spelling}"`, `{count} line(s)`, then `#id` links (the first 12, then `and {n} more`); a not-found row `Not found in {n} line(s)` with links when `not_found` is non-empty; the note under `Note`. Why it waits (waiting cards): `no_majority` → `No rendering has a clear majority.`; `not_found` → `Too many lines leave it out or render it another way.`; `majority` → `Most lines agree, but the run did not settle it.`; `consistent` → `Every line agrees, but the run stopped before accepting it.`; flagged → `Flagged by the judge: {judged.reason}` (with the gate first when `judged.gate` is set, as `FlaggedItems` words it). Pills: waiting `Waiting` (ochre); accepted `Accepted automatically` (`accepted_by === 'audit'`), `Accepted by the judge` (`judged` set) or `Accepted by you`; `Declined` and `Rejected` (neutral); plus `Fixed` or `Flexible` on accepted ones.

Actions, exactly: on a waiting card, per group a button `Use this` with `aria-label="Use {spelling}"` → `onAccept(id, { english: spelling, kind: 'fixed' })`; per group a checkbox labelled with the spelling and a button `Keep selected as flexible` → `onAccept(id, { english: <selected spelling in group order first>, kind: 'flexible', forms: <the other selected spellings> })`, enabled only with 2 to `FORM_CAP` selected, and over the cap it is disabled with `At most 4 renderings.` beside it; a button `Not a term` → `onReject(id)`. With no group, only `Not a term`. Accepted: the entry's English and its forms, `Roll back` → `onRollback(id)`, disabled when `payload.live?.state === 'edited'` with `Edited in Glossary since it was accepted. Change it there.` Rejected: `Restore` → `onRestore(id)`. Declined: no action.

- [ ] **Step 1: Write the failing tests**

```tsx
it('shows each rendering with its count and line links', ...)
  // groups Haneyasumi [812, 813, 814], Hayasume [903] -> '"Haneyasumi"', '3 lines', link '#812' href '/p/dc5/lines?line=812', '1 line'
it('shows the first twelve links and how many more', ...)        // 15 ids -> 12 links and 'and 3 more'
it('shows the not-found lines', ...)                              // not_found [977] -> 'Not found in 1 line', link '#977'
it('says why a proposal waits', ...)                              // each decision's sentence; flagged -> 'Flagged by the judge: <reason>'
it('Use this accepts that rendering as a fixed entry', ...)
  // click 'Use Hayasume' -> onAccept(1, { english: 'Hayasume', kind: 'fixed' })
it('Keep selected as flexible accepts the selection with the first in group order as the main form', ...)
  // check Hayasume then Haneyasumi -> onAccept(1, { english: 'Haneyasumi', kind: 'flexible', forms: ['Hayasume'] })
it('Keep selected needs two to four renderings', ...)
  // 0 or 1 checked -> disabled; 5 groups all checked -> disabled and 'At most 4 renderings.'
it('Not a term rejects', ...)
it('a waiting proposal with no rendering offers only Not a term', ...)
it('an accepted proposal says who accepted it and offers Roll back', ...)
  // accepted_by 'audit' -> 'Accepted automatically'; judged -> 'Accepted by the judge'; neither -> 'Accepted by you'
it('Roll back is disabled with its reason when the entry was edited', ...)
it('a rejected proposal offers Restore and a declined one nothing', ...)
it('the Japanese term is marked lang ja', ...)
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd frontend && npx vitest run src/components/setup/AuditCard.test.tsx`
Expected: FAIL, `AuditCard` not found.

- [ ] **Step 3: Implement** the types, the two API calls, the factory and `AuditCard.tsx` (selection state local to the card; `Card`, `Pill`, `BusyButton`, `primaryButton`/`secondaryButton`, `Link` from `react-router` as `FlaggedItems` uses them).

- [ ] **Step 4: Run the tests to see them pass, and typecheck**

Run: `cd frontend && npx vitest run src/components/setup/AuditCard.test.tsx && npx tsc -b`
Expected: PASS, no type errors.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/types.ts frontend/src/services/api.ts frontend/src/test/factories.ts frontend/src/components/setup/AuditCard.tsx frontend/src/components/setup/AuditCard.test.tsx
git commit -m "feat: audit proposal card"
```

### Task 2: `AuditPanel`

**Files:**
- Create: `frontend/src/components/setup/AuditPanel.tsx`
- Test: `frontend/src/components/setup/AuditPanel.test.tsx`

**Interfaces:**
- Consumes: Task 1's `getAudit`, `AuditCard`, types; `acceptProposal`, `rejectProposal`, `restoreProposal`, `rollbackProposal`, `stopJob`, `ApiError`; `formatStarted` (`components/logs/format`), `scanJudgeCounts` (`components/common/judgeCounts`).
- Produces:

```ts
interface AuditPanelProps {
  slug: string
  /** Bumped by the page after it starts an audit, so the panel reads the new job at once. */
  refreshKey: number
  /** The waiting count, for the tab badge. */
  onWaitingCount?: (count: number) => void
  /** The latest audit job, so the header can disable Scan and Audit terms while it runs. */
  onJobChange?: (job: AuditJob | null) => void
}
export function AuditPanel(props: AuditPanelProps): JSX.Element
```

Copy, exactly: section `aria-label="Term audit"`; loading `Loading the term audit…`; load failure `Could not load the term audit.` with `Retry`; no items and no job `No audit yet. Audit terms reads the translated lines and proposes glossary entries for names rendered more than one way.`; nothing waiting `Nothing waits for you.`; job line while queued or running `Batch {done} of {total}` (`Starting` at 0 of 0) with a `Stop` button; after a run `Last audit {formatStarted(finished_at ?? started_at)}: {checked} terms checked, {accepted} accepted automatically, {judged} settled by the Judge, {declined} declined, {waiting} left for you, {sent_back} lines sent back`, then the judge counts line when `summary.judge` is set; a failed or cancelled job with `error`: `The last audit stopped: {error}`. Collapsed sections are `<details>` with summaries `Accepted ({n})`, `Declined ({n})`, `Rejected ({n})`, each rendered only when non-empty.

Behaviour: load on mount and whenever `slug` or `refreshKey` changes; poll every 2000 ms while the job is `queued` or `running` (as `SetupPage` polls); report `counts.waiting` and the job after each load. An action runs once at a time (`busy`), then reloads; a 404 or 409 reloads and shows the server's `detail` (a 404 shows nothing more), a 422 shows its `detail`, anything else a fallback (`Could not accept proposal.` and so on).

- [ ] **Step 1: Write the failing tests**

```tsx
it('lists only waiting proposals open and the rest collapsed', ...)
  // items pending, flagged, accepted, declined, rejected -> two open cards; 'Accepted (1)', 'Declined (1)', 'Rejected (1)' summaries
it('reports the waiting count and the job', ...)
it('shows the empty states', ...)
it('shows the last run summary line', ...)
  // summary.audit {checked 40, accepted 12, judged 3, declined 20, waiting 5, sent_back 18}
  // -> text containing '40 terms checked, 12 accepted automatically, 3 settled by the Judge, 20 declined, 5 left for you, 18 lines sent back'
it('polls while the job runs and stops when it ends', ...)          // fake timers; running -> second getAudit after 2000 ms; done -> no third
it('Stop stops the audit job', ...)                                  // stopJob('dc5', job.id)
it('an action reloads the list', ...)                               // Use this -> acceptProposal then getAudit again
it('a 409 reloads and shows why', ...)                              // ApiError(409, 'proposal is already accepted')
it('a 422 shows the server reason', ...)                            // 'at most 4 forms'
it('reloads when refreshKey changes', ...)
it('shows a load failure with Retry', ...)
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd frontend && npx vitest run src/components/setup/AuditPanel.test.tsx`
Expected: FAIL, `AuditPanel` not found.

- [ ] **Step 3: Implement** `AuditPanel.tsx`.

- [ ] **Step 4: Run the tests to see them pass**

Run: `cd frontend && npx vitest run src/components/setup/AuditPanel.test.tsx src/components/setup/AuditCard.test.tsx`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/setup/AuditPanel.tsx frontend/src/components/setup/AuditPanel.test.tsx
git commit -m "feat: term audit panel"
```

### Task 3: the Audit tab and the Audit terms button

**Files:**
- Modify: `frontend/src/pages/SetupPage.tsx`, `frontend/src/components/setup/SetupHeader.tsx`
- Test: `frontend/src/pages/SetupPage.test.tsx`, `frontend/src/components/setup/SetupHeader.test.tsx`

**Interfaces:**
- Consumes: Task 1's `startAudit`; Task 2's `AuditPanel`.
- Produces: `TabKey` gains `'audit'`; `TABS` becomes Glossary, Characters, Style guide, Audit, Forms, Flagged; `isOwnTab` includes `'audit'`; the Audit badge is the waiting count. `SetupHeaderProps` gains `onAudit: () => void | Promise<void>` and `auditRunning: boolean`.

Behaviour, exactly: `SetupHeader` shows `Audit terms` (secondary button, `title="Find names rendered more than one way in the translated lines"`) beside Rescan, disabled while `busy`, the Scan runs or `auditRunning`; Rescan and `Ask declined terms again` are also disabled while `auditRunning`. The empty Reference state (no proposals, no Scan job) shows `Audit terms` beside `Scan` and renders the Audit panel under its tab too. `SetupPage.handleAudit` calls `startAudit(slug)`, then switches to the Audit tab and bumps `refreshKey`; a failure shows `Could not start the term audit.` or the server's `detail` (a 409 `a run is already active` shows as that text). `AuditPanel` is mounted (hidden when another tab is active) in both branches, as `FlaggedItems` is, so the badge is known on page load.

- [ ] **Step 1: Write the failing tests**

```tsx
// SetupHeader.test.tsx
it('shows Audit terms beside Rescan and calls onAudit', ...)
it('disables Audit terms while the scan or the audit runs, and Rescan while the audit runs', ...)
// SetupPage.test.tsx
it('has an Audit tab whose badge is the waiting count', ...)        // getAudit counts.waiting 3 -> tab 'Audit' shows 3
it('Audit terms starts the audit and opens the Audit tab', ...)      // startAudit('dc5'); the Audit tab is selected; getAudit read again
it('a refused start shows the server reason', ...)                   // ApiError(409, 'a run is already active')
it('the empty Reference state offers Audit terms and the Audit tab', ...)
it('arrow keys still move across all six tabs', ...)
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd frontend && npx vitest run src/pages/SetupPage.test.tsx src/components/setup/SetupHeader.test.tsx`
Expected: the new tests FAIL; the existing ones PASS (mock `getAudit` in their setup so the mounted panel has data).

- [ ] **Step 3: Implement** the tab, the badge, the header button and `handleAudit`.

- [ ] **Step 4: Run the frontend suite, build and lint**

Run: `cd frontend && npm test && npm run build && npm run lint`
Expected: all PASS (the known `NeedsYou.test.tsx` flake may need a rerun); build passes; lint shows only the three existing warnings.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/SetupPage.tsx frontend/src/pages/SetupPage.test.tsx frontend/src/components/setup/SetupHeader.tsx frontend/src/components/setup/SetupHeader.test.tsx
git commit -m "feat: Audit tab and Audit terms on Reference"
```

### Task 4: layout check in both themes and widths

**Files:**
- Modify: `frontend/e2e/layout.spec.ts`
- Modify: `AGENTS.md` (field-check line), `docs/superpowers/plans/2026-10-23-master-plan.md` (part status)

**Interfaces:**
- Consumes: Task 3's tab; the `GET /audit` shape (fulfilled by `page.route`, as the live-entry test fulfils `/proposals`). The page itself is already in the `PAGES` sweep (`/p/layout/reference`); the tab gets its own test, as Forms and Flagged have.

- [ ] **Step 1: Write the test**

`test('Reference Audit tab fits in both themes at both widths', ...)`: route `**/api/projects/layout/audit` to an `AuditOut` with: a waiting proposal whose key is `'秤事'.repeat(14)`, four groups (one spelling `'Hakarigoto'.repeat(12)`, no space), 40 line ids in one group including `123456789012`, 3 not-found ids and a 300-character note; a flagged one with a 300-character judge reason; an accepted one with `live.state` `edited`; a declined one. For `light` and `dark` and widths 896 and 1440: open `/p/layout/reference`, set the theme, click the `Audit` tab, open the three `<details>`; for every `article` in the panel assert every `h2, p, dd, a, button, label` stays inside the article's box (±1 px), `article.scrollWidth - article.clientWidth <= 2`, and document overflow `<= 2`; assert `#123456789012` and `and 28 more` are visible and `Roll back` is disabled; screenshot to `/tmp/term-audit-{theme}-{width}.png`.

- [ ] **Step 2: Run it**

Run: `cd frontend && npm run build && npx playwright test e2e/layout.spec.ts -g "Audit tab"`
Expected: PASS. Look at the four screenshots: no gradients or shadows, pills and cards as on Forms and Flagged, Japanese and long English wrapping inside their cards.

- [ ] **Step 3: Run the whole layout spec**

Run: `cd frontend && npx playwright test e2e/layout.spec.ts`
Expected: PASS except the known `log prose stays whole while paths wrap inside a narrow pane`.

- [ ] **Step 4: Update the docs.** In `AGENTS.md` under "Built, field check outstanding": the term audit (Parts 2a and 2b), with the field check: on the owner's box after deploying, run Audit terms on `dc5fl`, read the waiting list against the run's summary line, use each action once (pick, keep several, not a term) and Roll back an automatic one, and check the Audit tab in Light and Dark at 896 and 1440 px. Set the part's status in the master plan. Commit only this part's lines in `AGENTS.md` (the `git hash-object -w` / `git update-index --cacheinfo` method, as in Part 2a Task 9).

- [ ] **Step 5: Commit**

```bash
git add frontend/e2e/layout.spec.ts AGENTS.md docs/superpowers/plans/2026-10-23-master-plan.md
git commit -m "test: Audit tab layout in both themes"
```
