# Reference as pages in the sidebar: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Glossary, Characters, Style guide, Audit and Routes become sidebar items under Reference, and Reference gets a page of its own.

**In short**

- Eight tasks. The app works after each one, but it only looks finished after task 7.
- Work happens on the branch `feat/reference-pages` in its own worktree. No merge, push or deploy without the owner's word.
- The run-by-route part is being built at the same time and changes `RunHeader.tsx` and its test, `types.ts` and the two browser test files too. Task 2 runs after task 3 to give it time; if it is on `main` by then, this branch is rebased first. Otherwise the part that lands second is rebased.

**Architecture:** the pages keep today's `?tab=` addresses and one page component, `ReferencePage`, which owns the state, the poll and the question about unsaved edits. One function, `referenceView`, turns an address into a page for the sidebar, the drawer, the browser tab and the page itself. The server gives counts per page instead of a sum, and the figures of "In use now".

**Tech stack:** FastAPI, SQLAlchemy; React, react-router, Tailwind, Lucide; pytest, vitest, Playwright. No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-31-reference-pages-design.md`. **Mockup:** `docs/superpowers/specs/assets/2026-12-31-reference-pages-mock.html`, the source for sizes and spacing.

## Global constraints

- Tests first: write it, see it fail, implement, see it pass. Commits `<type>: <description>`, one or more per task, no game names in them, nothing pushed.
- UI: no gradients, shadows, emoji or all-caps labels; labels, data and actions only, no explaining captions; IBM Plex Sans; Light and Dark.
- Made-up names in tests and docs. The repo is public.
- Addresses stay `/p/<slug>/reference` plus `?tab=glossary|characters|style-guide|audit|routes`, `filter` and `item`.
- "Tab" stays in code names (`TabKey`, `setTab`, `GlossaryTab`); on screen the word is "page".
- Exact texts: "Waiting for you", "Nothing is waiting for you.", "4 more in Audit", "Last Reference run" / "Reference run", "Last term audit" / "Term audit", "In use now", "Not run yet", "Accept 3 waiting", "Accept all waiting", "Auditing", "Linking", "1 link added: X" / "2 links added: X, Y", "Not proven: X after Y", "Nothing missing".
- Functions that are not components live in `.ts` files: `react/only-export-components` warns otherwise, and lint keeps its three known warnings.
- Run commands from `backend/` (`.venv/bin/python -m pytest <path>`) and `frontend/` (`npx vitest run <path>`, `npm run lint`, `npm run build`).

## Review focus

Cases the design implies but does not spell out. Each has a test in the task named.

1. A double-click on Link routes starts the check and does not stop it again, although Stop takes the button's place (task 7).
2. One group of the waiting card fails to load: the others show, and that one says "Could not load." (task 6).
3. A slow old answer for the waiting rows arrives after a newer one: the newer one stays (task 6).
4. An old or failed run has no runner, no proposal count or no audit figures: the row is left out, never "undefined" (task 5).
5. A speaker name with `&`, `#` or a space opens the right item from the waiting card (task 6).

## Before task 1

Make the worktree `.claude/worktrees/reference-pages` on `feat/reference-pages` from `main` (superpowers:using-git-worktrees), set up as AGENTS.md says. The design, its mockup and this plan are uncommitted in the main checkout: copy the three files over and commit them first, `docs: plan Reference as pages`. The main checkout holds uncommitted work of other sessions, also in `AGENTS.md` and `docs/`: leave it alone.

---

### Task 1: The server gives counts per page and what is in use

**Files:**
- Modify: `backend/app/reference_counts.py`, `backend/app/overview.py`, `backend/app/api/setup.py` (`get_reference_state`)
- Modify: `frontend/src/types.ts`, `frontend/src/test/factories.ts`, `frontend/src/components/overview/LastRunCard.tsx`, `frontend/src/pages/OverviewPage.tsx`, `frontend/src/components/layout/NavRail.tsx`
- Test: `backend/tests/test_reference_counts.py`, `backend/tests/api/test_reference_state_api.py`, `backend/tests/test_overview.py`, `backend/tests/api/test_overview_api.py`, `frontend/src/components/overview/LastRunCard.test.tsx`

**Interfaces, produced:**
- `reference_waiting(db: Session) -> dict[str, int]` with the keys `glossary`, `characters`, `style_guide`, `audit`. The project answer keeps the field name `reference_waiting`.
- `reference_in_use(db: Session) -> dict[str, int]` with the keys `glossary`, `characters`, `auto_named`, `style_guide_chars`, `style_guide_max`, `routes`, `route_scripts`; served as `in_use` by `GET /reference/state`.
- Types: `ReferenceCounts = Record<'glossary' | 'characters' | 'style_guide' | 'audit', number>` (used by `ReferenceState.tabs` and `ProjectOut.reference_waiting?`), `ReferenceInUse`, `ReferenceState.in_use`.
- `referenceState(over?: Partial<ReferenceState>): ReferenceState` in `test/factories.ts`, all zero by default. The three tests that build a state by hand use it.
- `OverviewReference` and `OverviewData.reference` are gone.

- [ ] **Step 1: Write the failing tests**

```python
def test_waiting_gives_one_count_per_page(db):
    _proposal(db, "glossary", "a", "pending"); _proposal(db, "audit", "b", "flagged")
    assert reference_waiting(db) == {"glossary": 1, "characters": 0, "style_guide": 0, "audit": 1}

def test_in_use_counts_what_the_pages_list(db, project):
    script = ScriptFile(relative_path="a.ks", source_sha256="x")
    db.add_all([script, Character(name_jp="a", auto_named=True), Character(name_jp="b"),
                GlossaryEntry(source_term="s", target_term="t"),
                GlossaryEntry(source_term="p", target_term="q", category="person")])
    db.flush()
    project.style_guide = "12345"
    project.routes = [{"name": "Common", "before": [], "scripts": [script.id, 9999]}]  # 9999 left the project
    db.flush()
    assert reference_in_use(db) == {"glossary": 1, "characters": 2, "auto_named": 1, "style_guide_chars": 5,
                                    "style_guide_max": 10500, "routes": 1, "route_scripts": 1}
```

In `test_reference_state_api.py`: the state's keys gain `in_use`; `reference_waiting` of the project equals the state's `tabs`. The other tests of `reference_waiting` compare `sum(reference_waiting(db).values())`. Overview's answer no longer has `reference`; `test_reference_counts_characters_auto_named_...` in `test_overview.py` goes. In `LastRunCard.test.tsx`: `expect(screen.queryByRole('heading', { name: 'Reference' })).toBeNull()`, and the tests of the Reference figures go.

- [ ] **Step 2: See them fail:** `.venv/bin/python -m pytest tests/test_reference_counts.py tests/api/test_reference_state_api.py tests/test_overview.py tests/api/test_overview_api.py`
- [ ] **Step 3: Implement.** Import `STYLE_GUIDE_CUT` inside `reference_in_use`, as `proposals.py` does. Until task 3 the rail adds the four counts up: `Object.values(project.reference_waiting ?? {}).reduce((a, b) => a + b, 0)`.
- [ ] **Step 4: See them pass:** the same command, then `npx vitest run src/components/overview src/components/layout src/pages src/components/reference` and `npm run build`
- [ ] **Step 5: Commit** `feat: count what waits per Reference page and what is in use`

---

### Task 2: The run state and its time become shared

**Files:**
- Create: `frontend/src/components/run/runLook.ts`, `frontend/src/components/run/RunState.tsx`, and a test for each
- Modify: `frontend/src/components/run/RunHeader.tsx`, `frontend/src/components/logs/format.ts` (and its test), `frontend/src/components/overview/LastRunCard.tsx`

**Interfaces, produced:**

```ts
// runLook.ts
export interface RunLook { word: string; tone: PillTone; Icon?: LucideIcon; hollow?: boolean }
export function runLook(job: { status: string; pausing?: boolean; finished_at: string | null } | null): RunLook  // today's runState
// RunState.tsx (RunStatus.tsx is another component)
export function StatePill({ look }: { look: RunLook }): JSX.Element                 // the dot or icon, and the word
export function LiveTime({ begun, ended, className }: { begun: string; ended?: string | null; className?: string }): JSX.Element
// "1 min 32 s, started 14:05"; ticks each second while `ended` is empty
// logs/format.ts
export function formatRun(run: { started_at: string | null; created_at?: string; finished_at: string | null }): string
// "Today 10:00, 6 min 12 s"; no duration without both times; '' without a start
```

- [ ] **Step 1: Write the failing tests.** `runLook` for each status, `cancelled` with and without `finished_at` ("Stopped", "Stopping"), and `null` ("Not run yet", hollow). `LiveTime` with fake timers: "1 min 32 s, started 14:05" becomes "1 min 33 s, ..." after a second, and stands still with `ended`. `formatRun` for today, an older day, no end, no start.
- [ ] **Step 2: See them fail:** `npx vitest run src/components/run/runLook.test.ts src/components/run/RunState.test.tsx src/components/logs`
- [ ] **Step 3: Move the code** out of `RunHeader.tsx` (`runState`, `formatClock`, `useNow`, the pill's markup) and `LastRunCard.tsx` (`startedText`). Both use the shared parts and look the same as before.
- [ ] **Step 4: See them pass,** with no assertion of `RunHeader.test.tsx` or `LastRunCard.test.tsx` changed: `npx vitest run src/components/run src/components/logs src/components/overview`
- [ ] **Step 5: Commit** `refactor: share the run state pill and its time`

---

### Task 3: Addresses and the sidebar

**Files:**
- Create: `frontend/src/components/reference/referencePages.ts`
- Modify: `frontend/src/components/reference/referenceUrl.ts`, `frontend/src/components/layout/NavRail.tsx`, `frontend/src/components/layout/NavDrawer.tsx`, `frontend/src/pages/ReferencePage.tsx`, `frontend/src/components/needs/NeedsDetail.tsx`, `frontend/src/components/reference/AuditDetail.tsx`, `frontend/src/pages/settings/settingsRoute.tsx`
- Test: the tests beside them

**Interfaces, produced:**

```ts
// referenceUrl.ts
export type ReferenceView = 'home' | TabKey
export function referenceView(params: URLSearchParams): ReferenceView
export const referencePath = (slug: string, view: ReferenceView): string  // `/p/s/reference`, `/p/s/reference?tab=glossary`
// useReferenceUrl() returns `view` in place of `tab`; setTab, setFilter and setItem keep their names
// referencePages.ts
export const REFERENCE_PAGES: { key: TabKey; label: string; icon: LucideIcon }[]
// Glossary BookOpen, Characters Users, Style guide PenLine, Audit SearchCheck, Routes GitBranch, in this order
// NavDrawer.tsx
export interface NavItem { to: string; label: string; icon: LucideIcon; count?: number; isActive?: boolean; pages?: NavItem[] }
```

- [ ] **Step 1: Write the failing address tests**

```ts
test.each([
  ['', 'home'], ['tab=glossary', 'glossary'], ['tab=routes', 'routes'], ['tab=nope', 'home'], ['tab=nope&item=e5', 'home'],
  ['item=e5', 'glossary'], ['filter=waiting', 'glossary'], ['tab=audit&item=a1', 'audit'],
])('?%s opens %s', (search, view) => expect(referenceView(new URLSearchParams(search))).toBe(view))

test('an old item link stays on Glossary when the entry is closed or the filter cleared', () => {
  renderAt('/p/s/reference?item=e5')
  act(() => url.setItem(null))
  expect(screen.getByTestId('probe')).toHaveTextContent('glossary|-|-|?tab=glossary')
  act(() => url.setFilter('all'))
  expect(screen.getByTestId('probe')).toHaveTextContent('glossary|-|-|?tab=glossary')
})
```

`setTab('glossary')` writes `?tab=glossary`. `setTab('glossary')` followed by `setItem('e1')` in one event gives `?tab=glossary&item=e1` (`CharactersTab.openEntry` does this).

- [ ] **Step 2: Write the failing sidebar tests** in `NavRail.test.tsx`
  - With `reference_waiting: { glossary: 4, characters: 2, style_guide: 0, audit: 7 }`: links named "Glossary 4", "Characters 2", "Style guide", "Audit 7", "Routes", and "Reference" without a number.
  - The order test holds the five after Reference; each has its `title` and its `href`.
  - `test.each` over `/p/s/reference`, `?tab=glossary`, `?item=e5` and `?tab=routes`: exactly one link in the rail has `aria-current="page"`, and it is Reference, Glossary, Glossary, Routes. `document.title` starts with the same name.
  - On `/p/s/lines` only Scripts is current.
  - The drawer shows the same five with counts and closes when one is chosen.
- [ ] **Step 3: See them fail:** `npx vitest run src/components/reference/referenceUrl.test.tsx src/components/layout`
- [ ] **Step 4: Implement**
  - In `set()`, `tab` is written from `referenceView(current)` unless that is `home`, so every later write keeps the page.
  - The six Reference rows are `Link`s with `aria-current={isActive ? 'page' : undefined}`; `NavLink` compares only the path. The others stay `NavLink`s.
  - The five stand in `<div role="group" aria-label="Reference pages">`. Wide: 28 px high, 24 px indented. Icons only: a 1 px outline with the control radius, 2 px padding. Drawer: 36 px high, 28 px indented.
  - The page list of the rail and of the drawer gets `min-h-0 flex-1 overflow-y-auto`; what is under it stays. The current item gets `ref={revealTab}`. Check that the counts at the icons are not cut by the scroll box.
  - Links that mean Glossary carry `tab=glossary`: `NeedsDetail.tsx:46`, `AuditDetail.tsx:105`, the `glossary` row of `settingsRoute.tsx`.
  - Until task 4 `ReferencePage` shows Glossary for `home`, and its tab row stays.
- [ ] **Step 5: See them pass:** `npx vitest run src/components/reference src/components/layout src/components/needs src/pages`, then `npm run build`
- [ ] **Step 6: Look at it in a real browser.** jsdom has no layout, and a list with `overflow-y: auto` also clips sideways. Start the seeded server as `playwright.config.ts` does (first check that ports 8765 and 8799 are free, because another worktree may be using them), then take screenshots with Playwright at 896 x 900 (icons only), 1280 x 900, 1280 x 600 and 390 x 844 (drawer open), in Light and Dark. No count badge or focus ring is cut, the current item is in view, and Settings and the run card are in view at 600 px height. Stop the server afterwards.
- [ ] **Step 7: Commit** `feat: Reference pages in the sidebar`

---

### Task 4: One frame for the six pages

**Files:**
- Create: `frontend/src/components/reference/PageHead.tsx`, `frontend/src/components/reference/activity.ts`, `frontend/src/components/reference/ActivityPill.tsx`, `frontend/src/components/reference/ActivityPill.test.tsx`
- Modify: `frontend/src/pages/ReferencePage.tsx`, `frontend/src/components/reference/ReferenceHeader.tsx`, `frontend/src/components/reference/runLine.ts`
- Test: `ReferencePage.test.tsx`, `ReferenceHeader.test.tsx`

**Interfaces:**
- Consumes: `referenceView`, `REFERENCE_PAGES`, `referencePath`, `runLook`, `StatePill`, `LiveTime`, `formatRun`.
- Produces:

```ts
export function PageHead(props: { title: string; children?: ReactNode; actions?: ReactNode }): JSX.Element
// h1, then `children` beside it (pill, time, result; long text wraps), `actions` at the right; on a phone the actions go below
export const isLive = (job: Pick<PrepareJob, 'status' | 'finished_at'> | null): boolean  // runLine.ts: isActive, or cancelled without finished_at
// activity.ts
export function activityOf(view: Exclude<ReferenceView, 'routes'>, state: ReferenceState): { job: PrepareJob | null; isAudit: boolean } | null
// ActivityPill.tsx
export function ActivityPill(props: { slug: string; view: Exclude<ReferenceView, 'routes'>; state: ReferenceState | null }): JSX.Element | null
```

- [ ] **Step 1: Write the failing tests for the pill,** as a table over a live run, a live audit and neither:

| View | Live run | Live audit | Neither |
|---|---|---|---|
| home | Running | Auditing | the last run: Finished, Stopped, Failed, Finished with errors, Not run yet |
| glossary | Running | Auditing | nothing |
| characters, style-guide | Running | nothing | nothing |
| audit | nothing | Auditing | nothing |

Also: paused reads "Paused" and cancelled without an end "Stopping", in an audit too. Queued without `started_at` shows no time. A live job shows `LiveTime`, an ended one `formatRun`. On every view but home the pill is a link to `/p/s/reference` with the title "Open Reference". Without a state it renders nothing.

- [ ] **Step 2: Write the failing page tests**
  - No `tab` or `tablist` role is left. The `h1` is "Reference", "Glossary", "Characters", "Style guide", "Audit", "Routes" for the six addresses.
  - Run Reference, Audit terms and the ⋯ menu are on `/reference` only.
  - Starting an audit leaves the address alone.
  - The button reads "Accept 2 waiting" with `accept_all: 2`, and "Accept all waiting", disabled, with 0.
  - A move from Glossary to Audit reads the state again, and new counts call the shell's `refresh`.
  - A job `cancelled` without `finished_at` is polled every 2 seconds until `finished_at` is there.
  - With an open edit, a click on a sidebar link that changes only `?tab=` asks first; Stay keeps the page, Discard goes.
  - The state fails to load: "Could not load Reference." under the title.
- [ ] **Step 3: See them fail:** `npx vitest run src/pages/ReferencePage.test.tsx src/components/reference/ActivityPill.test.tsx src/components/reference/ReferenceHeader.test.tsx`
- [ ] **Step 4: Implement**
  - `ReferenceHeader` uses `PageHead` and `ActivityPill`; the line under the title goes (task 5 shows its content in the cards).
  - The state effect also depends on `view`. The existing effect on the counts refreshes the shell, so nothing else is needed for the sidebar.
  - The poll runs while `isLive(job) || isLive(audit_job)`; the buttons keep `isActive`, so a new run can start as soon as today.
  - The tab row, its key handling and the tab tests go. The blocker stays as it is.
  - `home` shows no page below the actions yet; task 5 adds it. The mapping of `home` to Glossary goes.
- [ ] **Step 5: See them pass:** `npx vitest run src/pages src/components/reference`, then `npm run lint` and `npm run build`
- [ ] **Step 6: Commit** `feat: a title and a status pill on every Reference page`

---

### Task 5: The run cards and In use now

**Files:**
- Create: `frontend/src/components/reference/ReferenceHome.tsx`, `frontend/src/components/reference/RunCards.tsx`, `frontend/src/components/reference/InUseCard.tsx`, and a test for the last two
- Modify: `frontend/src/components/reference/runLine.ts` and its test, `frontend/src/pages/ReferencePage.tsx`

**Interfaces:**
- Consumes: `isLive`, `StatePill`, `runLook`, `formatRun`, `ReferenceInUse`.
- Produces:

```ts
export function ReferenceHome(props: { slug: string; state: ReferenceState | null }): JSX.Element  // task 6 adds changeKey and the left column
export const stepRow = (job: PrepareJob): [label: string, value: string]  // ['Batch', '3 of 12'], else ['Step', 'Naming speakers' | 'Judging 4 terms' | ... | 'Starting']
export const failText = (job: PrepareJob): string | null                  // failed: job.error or 'Failed'; done_with_errors: '2 batches failed'
```

`runLine` and `RunLine` go; `stepRow` keeps the wording of `stepLine` without the runner. An audit without a step but with a batch count reads as a batch.

- [ ] **Step 1: Write the failing tests** for the rows of each card

| State | Reference run card | Audit card |
|---|---|---|
| none yet | "Last Reference run", "Not run yet", no other row, no Logs | "Last term audit", the same |
| live | "Reference run", bar (`role="progressbar"`, value and maximum from the batches), step row, Runner, "Proposed so far" | "Term audit", bar, batch, Runner |
| done | Runner, Proposed, Logs to `/p/s/logs?run=<id>` | pill, Started `formatRun`, Runner, Terms checked, Logs |
| stopped | also the batch it stopped at, "3 of 12" | also the batch; no Terms checked |
| failed, or done with errors | also `failText` in crimson above Logs | the same |

Also: during a live audit the Reference run card shows its own pill and Started row. A job with an empty `summary` and no `runner` shows neither row, and the text "undefined" is nowhere. In use now: "86 entries", "1 entry", "9, 2 named automatically", "9", "8,926 of 10,500 characters", "Not set", "4 routes, 49 scripts", "None".

- [ ] **Step 2: See them fail:** `npx vitest run src/components/reference/RunCards.test.tsx src/components/reference/InUseCard.test.tsx src/components/reference/runLine.test.ts`
- [ ] **Step 3: Implement.** Cards are `Card as="section"` with an `h2`, rows a `dl`, the bar as in `RunCard.tsx`. Error text wraps anywhere. The grid is `minmax(0,1fr) 360px`, 300 px in a narrower window, one column on a phone. While the state loads, each card shows its title and `WaitBars`.
- [ ] **Step 4: See them pass,** then `npm run build`
- [ ] **Step 5: Commit** `feat: the last runs and what is in use on the Reference page`

---

### Task 6: Waiting for you

**Files:**
- Create: `frontend/src/components/reference/waitingRows.ts`, `frontend/src/components/reference/WaitingForYou.tsx` (Overview has a `WaitingCard`), and their tests
- Modify: `frontend/src/components/reference/ReferenceHome.tsx`, `frontend/src/components/reference/CharactersList.tsx` (its `titleOf` moves to `characterRows.ts` and is exported), `frontend/src/pages/ReferencePage.tsx`

**Interfaces, produced:**

```ts
export type WaitingPage = Exclude<TabKey, 'routes'>
export interface WaitingRow { id: string; item: string | null; first: string; isJapanese: boolean; second: string; pill: { label: string; tone: PillTone } | null }
/** One promise per page with something waiting; the others are absent. */
export function loadWaiting(slug: string, counts: ReferenceCounts): Partial<Record<WaitingPage, Promise<WaitingRow[]>>>
export function WaitingForYou(props: { slug: string; state: ReferenceState | null; changeKey: number }): JSX.Element
```

**What each group reads,** and nothing else. A group whose count is 0 reads nothing.

| Group | Calls |
|---|---|
| Glossary | `getProposals(slug, 'glossary')`, `getPendingForms`, `getEntryFlags` |
| Characters | `getProposals` for `character`, `family_name`, `identity` and `glossary` (people's names; the same promise as Glossary's), `getSpeakers`, `getCharacters` (a style proposal shows the character's name of today) |
| Style guide | `getProposals` for `style_guide` and `context` |
| Audit | `getAudit(slug, 'pending')`, `getAudit(slug, 'flagged')` |

The builders get `[]` for `entries`, `audit` and everything else, which only feeds rows that do not wait. The headings show the server's count, the same number as the sidebar, and "N more" is that count minus the rows shown.

- [ ] **Step 1: Write the failing tests for the rows.** One per kind of the design's table, for example:

```ts
expect(await rows.glossary).toEqual([{ id: 'p1', item: 'p1', first: '灯守り', isJapanese: true, second: 'lamp keeper', pill: { label: 'Flagged', tone: 'crimson' } }])
expect(auditRow).toMatchObject({ first: '部室', second: 'clubroom, 3 other renderings', pill: null })  // one other: "1 other rendering"; none: "clubroom"
expect(guideRow).toMatchObject({ item: null, first: 'Style guide', isJapanese: false, second: 'Keep honorifics.', pill: { label: 'Proposed', tone: 'ochre' } })
```

Also: with only audit terms waiting, only `getAudit(slug, 'pending')` and `getAudit(slug, 'flagged')` are called. With all four waiting, `getProposals(slug, 'glossary')` is called once, and `getAudit` without a status, `getStyleGuideHistory` and `getGlossary` never. Pending and flagged audit terms come in the order of the Audit page (`term_lines` down, then `id`). One test holds an item of every waiting kind, among them a person's name, a tag that also has an open proposal and one accepted and one rejected proposal of each kind, and checks that each page's number of rows is the count `reference_counts.py` would give: Glossary 3, Characters 5, Style guide 2, Audit 2.

- [ ] **Step 2: Write the failing tests for the card**
  - Counts 4, 2, 0 and 7: the badge says 13; the headings are links "Glossary", "Characters" and "Audit" with their counts; there is no Style guide group. Glossary shows 4 rows. Audit shows 3 rows and the link "4 more in Audit".
  - All zero: "Nothing is waiting for you.", no request.
  - A row links to `/p/s/reference?tab=characters&item=...`; the tag `A&B #1` arrives whole when the address is read back with `URLSearchParams`. A style guide row links to `?tab=style-guide`.
  - Rows are read again when a count, a job's `status`, `chunks_done` or step kind, or `changeKey` changes, and not when a poll brings the same state.
  - While rows are read again the old ones stay. An older answer that lands last changes nothing.
  - The audit read fails: its group says "Could not load.", the others show their rows.
- [ ] **Step 3: See them fail:** `npx vitest run src/components/reference/waitingRows.test.ts src/components/reference/WaitingForYou.test.tsx`
- [ ] **Step 4: Implement**
  - Rows come from `buildGlossaryRows`, `buildCharacterRows` and `buildAuditRows` (their `waiting` part, with empty lists for what is not read), pills from `rowPill`, `characterPill` and `auditPill`.
  - A style guide proposal shows its first rule, or the first line of its `text`; a Context proposal the first line of its `text`.
  - Each group applies its answer through its own `useLatestReply`.
  - `ReferencePage` raises `changeKey` after a header action and in `useAssistantChanges`, not on a poll.
  - Japanese text gets `lang="ja"`. The row's grid is `minmax(90px,160px) minmax(0,1fr) auto`; the second text is cut with an ellipsis.
- [ ] **Step 5: See them pass:** `npx vitest run src/components/reference src/pages`, then `npm run lint` and `npm run build`
- [ ] **Step 6: Commit** `feat: Reference lists what waits, by page`

---

### Task 7: Routes

**Files:**
- Modify: `frontend/src/components/reference/RoutesTab.tsx`, `frontend/src/components/routes/RouteChart.tsx`, `frontend/src/components/routes/RouteEditor.tsx`, `frontend/src/pages/ReferencePage.tsx`
- Test: `RoutesTab.test.tsx`, `RouteChart.test.tsx`

**Interfaces:**
- Consumes: `PageHead`, `StatePill`, `LiveTime`.
- Produces: `RouteChartProps` gains `tools: ReactNode` (right side of the bar) and `isLocked: boolean`; `RouteEditorProps` gains `isLocked: boolean`. `RoutesTab` takes `onChanged` too and draws the `PageHead` itself, in every state; `ReferencePage` no longer draws one for `routes`.

- [ ] **Step 1: Write the failing tests**

```ts
test('Link routes turns into Stop under the same focus, and back', async () => {
  answers({ done: false })
  vi.spyOn(api, 'stopOrderCheck').mockResolvedValue({ stopped: true })
  await renderPage()
  const link = button('Link routes')
  await check()
  expect(button('Stop')).toBe(link)
  expect(link).toHaveFocus()
  expect(link.closest('[inert]')).toBeNull()
  expect(nameField().closest('[inert]')).not.toBeNull()
  expect(screen.getByText('Linking')).toBeInTheDocument()
  expect(screen.getByText(/^0 s, started \d\d:\d\d$/)).toBeInTheDocument()
  await userEvent.click(link)
  expect(button('Link routes')).toHaveFocus()
})

test('a double-click starts the check and does not stop it', async () => {
  answers({ done: false })
  const stop = vi.spyOn(api, 'stopOrderCheck')
  await renderPage()
  await userEvent.dblClick(button('Link routes'))
  expect(button('Stop')).toBeInTheDocument()
  expect(stop).not.toHaveBeenCalled()
})

test('a check that finds nothing after a Save says so', async () => {
  answers({})
  vi.spyOn(api, 'updateProject').mockResolvedValue(project({}, { routes: [{ ...ROUTES[0], name: 'Prologue1' }, ...ROUTES.slice(1)] }))
  await renderPage()
  await userEvent.type(nameField(), '1')
  await userEvent.click(button('Save'))
  await check()
  expect(await screen.findByRole('status')).toHaveTextContent('Nothing missing')
})
```

Also: "1 link added: Ran A" and "2 links added: ...". The result goes after Save, Discard, Group scripts and at the next check. The focus stays when a check ends by itself, and on Group scripts and Save while their request is out. "Answers:" is nowhere. A Save calls `onChanged`. The title "Routes" is there while the routes load and when they fail to. Leaving Routes for Glossary by the address stops the check. The existing tests keep passing with the new texts.

- [ ] **Step 2: See them fail:** `npx vitest run src/components/reference/RoutesTab.test.tsx src/components/routes`
- [ ] **Step 3: Implement**
  - `inert` leaves the shared wrapper. `isLocked` puts it on "Not in a route" and the flowchart, and on the editor's card. The tools stand beside them in the bar, never inside.
  - Link routes and Stop are one `<button>` with one `ref`. A click with `event.detail > 1` is ignored: the second click of a double-click would stop the check. Minimum width 92 px, so the label change moves nothing; the look of Stop is `dangerButton`.
  - Beside the title: `<span role="status">` holds the Linking pill or the result; `LiveTime` stands outside it, or a screen reader would read every second. The start is `new Date().toISOString()` at the click.
  - The result shows whenever `reasons` is set. Its extra condition on `state.saved` goes; Save, Discard, Group scripts and a new check already clear `reasons`.
- [ ] **Step 4: See them pass:** `npx vitest run src/components/reference src/components/routes src/pages`, then `npm run lint` and `npm run build`
- [ ] **Step 5: Commit** `feat: Routes tools on the flowchart, Discard and Save on their own`

---

### Task 8: Browser tests, wording, a look at every screen, docs

**Files:**
- Modify: `frontend/e2e/layout.spec.ts`, `frontend/e2e/smoke.spec.ts`, `frontend/src/components/settings/PipelineStages.tsx:484`, `backend/app/assistant/tools/setup_names.py`, `backend/tests/assistant/test_setup_names_tools.py`
- Modify: `AGENTS.md`, `docs/architecture.md`, `docs/known-limits.md`, `docs/status-log.md`

- [ ] **Step 1: Change the browser tests**
  - `PAGES` gains `{ path: '/p/layout/reference?tab=glossary', name: 'reference glossary' }`. The headings test decides what `SKIPS_A_LEVEL` needs.
  - The test of the tab row on a phone becomes one of the drawer: the five are there with one height, and `main` does not scroll sideways. "a selected Reference tab past the edge" becomes: at 1280 x 600 the current sidebar item Routes is in view, and so is Settings.
  - The title test keeps `/reference`. The Link routes test expects "2 links added: Gep. ...".
  - `smoke.spec.ts`: the old Settings address ends on `/reference?tab=glossary` with the heading "Glossary".
  - New: Reference with 4, 2 and 7 waiting, a 200-character error and long names, at 390, 896, 1280 and 1440 px in Light and Dark, `sweep(page)` empty. The rail icons only at 896 px: no count is cut.
- [ ] **Step 2: Run them:** `npm run e2e`. Expected: all pass. A failure is run alone before it is blamed on the change (AGENTS.md lists the known flakes).
- [ ] **Step 3: "Tab" becomes "page"** in the Link routes text of Settings ("for the Routes page") and in the assistant's four texts, with their tests.
- [ ] **Step 4: Look at each page** (the controller does this, not the implementer) in the seeded browser app against the mockup: Light and Dark at 896 and 1440 px, icons only, 390 px; idle, during a run, an audit and Link routes, and after each. Fix what differs.
- [ ] **Step 5: Docs,** as the last commit of the branch and on its own, because the same files are changed and uncommitted in the main checkout. AGENTS.md: the screen names, the test counts and a line under "Open field checks" (the six pages on the server during a real run, an audit and Link routes; a real phone). `docs/architecture.md`: the frontend paragraph. `docs/known-limits.md`: the toast line keeps only the Settings menu; new: ticked renderings on Audit are lost when the page is left. `docs/status-log.md`: the entry.
- [ ] **Step 6: Run everything:** backend `.venv/bin/python -m pytest -n auto`, frontend `npm test`, `npm run lint`, `npm run build`. Compare failures with the known list in AGENTS.md.
- [ ] **Step 7: Commit** `test: Reference pages in the browser` and `docs: Reference as pages in the sidebar`
