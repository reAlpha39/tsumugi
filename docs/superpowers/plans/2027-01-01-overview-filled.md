# Overview by route: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Overview shows how far each route and each script is, beside what waits, the last run and the usage.

**In short**

- Seven tasks. The old page stays in use until task 6 swaps it; each task leaves the app working.
- Part 2 of 3 of the design. It needs nothing from the sidebar part. It brings the card that the Reference part uses too.
- Nothing is pushed or deployed without the owner's word.

**Architecture:** `GET /overview` stays the page's one read and gives the figures per script and the saved routes; the page adds them up, so the title, the map and the table cannot differ. The map uses the layout code of Reference, Routes with other sizes. Sums, sorting and the choice of the first route are plain functions in one `.ts` file.

**Tech stack:** FastAPI, SQLAlchemy; React, react-router, Tailwind, Lucide; pytest, vitest, Playwright. No new dependency.

**Spec:** `docs/superpowers/specs/2027-01-01-overview-reference-home-design.md`, sections "Overview" and "How it works". **Mockup:** `.superpowers/overview-reference-mock/src/` in the main checkout (git-ignored): `OverviewPage.tsx` and `mock/{RouteMap,ScriptTable,side,progress}.tsx` are the source for sizes and classes, not for the figures.

## Global constraints

- Tests first: write it, see it fail, implement, see it pass. Commits `<type>: <description>`, no game names in them, nothing pushed.
- UI: no gradients, shadows, emoji or all-caps labels; no explaining captions; IBM Plex Sans; Light and Dark.
- Made-up names in tests and docs. The repo is public; the mockup shows real games, so copy no text from it.
- A line counts once: lines = done + drafted + triage + untranslated, where untranslated is what is left of the three.
- The query behind `files` asks the Triage rule once per line (`_segment` in `app/overview.py`).
- "By path" is the natural order of Routes: `0_2` before `0_10` (`byName` in `routesDraft.ts`).
- Exact texts: "8,120 of 9,400 lines done", "3 scripts not in a route", "Not in a route", "Edit", "Scripts", "42 scripts, 4,400 lines", "74 of 78", "No script files yet.", "No scripts in this route.", "Waiting for you", "Nothing is waiting for you.", "Not built", "Out of date", "Last run", "Started", "Took", "Lines", "Tokens", "No runs yet.", "Usage", "Total runs", "Total time", "Total tokens", "Total cost", "No usage yet.", "Could not load the overview."
- Functions that are not components live in `.ts` files (`react/only-export-components`); lint keeps its three known warnings.
- Run commands from `backend/` (`.venv/bin/python -m pytest <path>`) and `frontend/` (`npx vitest run <path>`, `npm run lint`, `npm run build`).

## Review focus

Cases the design implies but does not spell out. Each has a test in the task named.

1. During a run on the Windows server a read takes longer than the 5 s between two polls: today every such answer is thrown away. It must land (task 6).
2. A route without scripts: its card shows only its name, and the table says "No scripts in this route." (tasks 3 and 4).
3. The first routes are saved while the page is open during a run: the map appears and opens as it would have at the start (task 6).
4. A table the owner has sorted keeps its sorting when a live read lands (task 6).
5. 24 routes, several side by side: the map scrolls inside its card and the page does not get wider (task 7).

## Before task 1

Make the worktree `.claude/worktrees/overview-filled` on `feat/overview-filled` from `main` (superpowers:using-git-worktrees), set up as AGENTS.md says. The design and its three plans are uncommitted in the main checkout: unless another part has brought them to `main`, copy the four files over and commit them first, `docs: plan the filled Overview and Reference pages`. The main checkout holds uncommitted work of other sessions: leave it alone.

---

### Task 1: The server's answer

**Files:**
- Modify: `backend/app/overview.py`, `backend/app/overview_usage.py`
- Modify: `frontend/src/types.ts`, `frontend/src/test/factories.ts`
- Test: `backend/tests/test_overview.py`, `backend/tests/test_overview_usage.py`, `backend/tests/api/test_overview_api.py`

**Interfaces, produced:**
- `files`: `{id, path, lines, done, drafted, triage}` each, sorted by path. `routes`: the project's saved routes as they are. `progress` stays until task 6.
- `usage.totals.runs`: jobs with a `started_at`, without extractions and the Assistant job.
- `waiting`: the count of `reference` is `sum(reference_waiting(db).values())`.
- Types: `OverviewFile` gains `drafted: number`, `OverviewData` gains `routes: StoryRoute[]`; `overview()` in the factories gives `routes: []`.

- [ ] **Step 1: Write the failing tests**

```python
def test_the_figures_of_a_script_add_up(db, imported_lines):
    ls = imported_lines
    for line, (status, text) in zip(ls, [("accepted", "a"), ("approved", "b"), ("reviewed", "c"), ("drafted", "d"), ("drafted", "e")]):
        line.status, line.translation = status, text
    ls[3].qc_status = "error"  # drafted and in triage: counts in triage only
    ls[5].status, ls[5].translation = ORPHANED, "old"  # left out
    db.flush()
    [row] = file_rows(db)
    assert (row["lines"], row["done"], row["drafted"], row["triage"]) == (6, 3, 1, 1)  # and one untranslated


def test_waiting_reference_is_the_sidebars_number(db, imported_lines, tmp_path):
    db.add(Proposal(kind="glossary", key="k", status="pending"))
    db.flush()
    # the fixture's two speakers have no character: they wait on Reference and are no proposals
    assert _kinds(db, tmp_path)["reference"]["count"] == sum(reference_waiting(db).values()) == 3


def test_runs_are_the_jobs_the_time_is_about(db, make_job):
    single = make_job(stage="fluency", options={})
    single.started_at, single.finished_at = T, T + timedelta(seconds=10)
    make_job(stage="draft", options={"pipeline": True}, status="running").started_at = T  # counts, adds no time yet
    make_job(stage="draft", options={"pipeline": True})  # never started
    make_job(stage="assistant", options={"assistant": True}).started_at = T
    db.flush()
    totals = usage(db)["totals"]
    assert (totals["runs"], totals["run_seconds"]) == (2, pytest.approx(10))
```

  Changed: `test_file_rows_put_triage_files_first_then_path_order` expects path order; `test_run_time_and_runs` expects 3 runs, because the Reference run counts too; `test_waiting_lists_only_what_has_something_waiting` first adds a `Character` for each of the fixture's two speakers; the documented shape gains `routes` and a file's `drafted`. New in the API test: a project with saved routes gets them back, without routes `[]`.

- [ ] **Step 2: See them fail:** `.venv/bin/python -m pytest tests/test_overview.py tests/test_overview_usage.py tests/api/test_overview_api.py`
- [ ] **Step 3: Implement.** `calls` stays in the rows of `usage`; the page stops showing it in task 5.
- [ ] **Step 4: See them pass,** then `npx vitest run src/pages src/components/overview` and `npm run build`
- [ ] **Step 5: Commit** `feat: Overview's answer has the drafted lines, the routes and every run`

---

### Task 2: The card of a right column

If the Reference part is merged first, it brings this task and it falls away here.

**Files:**
- Create: `frontend/src/components/common/SideCard.tsx`, `frontend/src/components/common/SideCard.test.tsx`

**Interfaces, produced:**

```tsx
export type SideRow = readonly [label: ReactNode, value: ReactNode, tone?: string]  // tone: classes of the value
interface SideCardProps {
  title: string
  aside?: ReactNode        // at the right of the title
  rows?: SideRow[] | null  // null: not read yet, bars stand for them
  empty?: string           // in place of no rows
  /** A list under the rows. With one the card fills the rest of its column and the list scrolls. */
  children?: ReactNode
}
export function SideCard(props: SideCardProps): JSX.Element
```

- [ ] **Step 1: Write the failing tests:** it is a region named by its title; rows are a `dl` with the value's tone; `rows={null}` shows `.shown-late` bars and no `empty` text; `rows={[]}` shows `empty`; two rows with the same value both show; children stand in a scrolling region named like the card, and without children there is none.
- [ ] **Step 2: See them fail:** `npx vitest run src/components/common/SideCard.test.tsx`
- [ ] **Step 3: Implement** with the mockup's classes (`SideCard` and `UsageSide` in `mock/side.tsx`).
- [ ] **Step 4: See them pass.** **Step 5: Commit** `feat: a card for the right column of a page`

---

### Task 3: Figures and the scripts table

**Files:**
- Create in `frontend/src/components/overview/`: `figures.ts`, `LinesBar.tsx`, `ScriptTable.tsx`, and `figures.test.ts`, `ScriptTable.test.tsx`
- Modify: `frontend/src/components/routes/routesDraft.ts` (export `comparePaths = byName.compare`)

**Interfaces, produced:**

```ts
// figures.ts
export type Sum = Pick<OverviewFile, 'lines' | 'done' | 'drafted' | 'triage'>
export const sumOf = (files: OverviewFile[]): Sum
export const untranslated = (sum: Sum): number
export type SortKey = 'script' | 'progress' | 'drafted' | 'triage'
export interface ScriptSort { key: SortKey; dir: SortDir }
/** `files` stand in the order the Script heading means. The other keys put the most first ('desc'); equal ones go by path. */
export function sortScripts(files: OverviewFile[], sort: ScriptSort): OverviewFile[]
/** The name of the route the page opens on: most untranslated, then most in Triage, then the first in story order. */
export function firstRoute(draft: DraftRoute[], files: Map<number, OverviewFile>): string | null
```
```tsx
export function LinesBar({ sum, className }: { sum: Sum; className?: string }): JSX.Element  // done, then drafted and triage together
export function ScriptTable({ slug, title, files, isStory, empty }: { slug: string; title: string; files: OverviewFile[]; isStory: boolean; empty: string }): JSX.Element
```

- [ ] **Step 1: Write the failing tests**

```ts
const file = (id: number, path: string, lines: number, done = 0, drafted = 0, triage = 0): OverviewFile => ({ id, path, lines, done, drafted, triage })
const A = file(1, 'a_10', 90, 12, 70, 0)   // 8 untranslated
const B = file(2, 'a_2', 78, 74, 0, 4)     // none
const C = file(3, 'b_1', 85, 45, 40, 0)    // none, 40 drafted

test('Progress puts the most untranslated first, then the most drafted, then goes by path', () => {
  expect(sortScripts([B, C, A], { key: 'progress', dir: 'desc' })).toEqual([A, C, B])
  const done = [file(4, 'x_10', 5, 5), file(5, 'x_9', 5, 5)]
  expect(sortScripts(done, { key: 'progress', dir: 'desc' }).map((f) => f.path)).toEqual(['x_9', 'x_10'])
})
test('Script keeps the order it was given, and turns it round', () => {
  expect(sortScripts([C, A, B], { key: 'script', dir: 'asc' })).toEqual([C, A, B])
  expect(sortScripts([C, A, B], { key: 'script', dir: 'desc' })).toEqual([B, A, C])
})
```

  `firstRoute`: each of the three rules; all routes finished; a route without scripts never wins over one with work; no routes gives `null`. `ScriptTable`: the heading's "3 scripts, 253 lines" and "1 script, 1 line"; a cell reads "74 of 78"; a zero in Drafted and Triage is blank; each heading sorts, `aria-sort` says so and a second click turns it round; `isStory` opens on Script, otherwise on Progress; the script's link goes to `/p/s/lines?file=2`; no files shows `empty`; `LinesBar` gives the two widths from done and from drafted plus triage, and 0 for a script without lines.

- [ ] **Step 2: See them fail:** `npx vitest run src/components/overview/figures.test.ts src/components/overview/ScriptTable.test.tsx`
- [ ] **Step 3: Implement.** A real `table` with `SortHeading`, its header sticky in a `ScrollRegion`. The link in the Script cell covers the whole row (`after:absolute after:inset-0`), so the row is one target and one tab stop. Up to 720 px the header and Drafted go and the bar stands under the name.
- [ ] **Step 4: See them pass,** and `npx vitest run src/components/routes`. **Step 5: Commit** `feat: a table of scripts with their progress`

---

### Task 4: The route map

**Files:**
- Create: `frontend/src/components/overview/RouteMap.tsx`, `frontend/src/components/overview/RouteMap.test.tsx`
- Modify: `frontend/src/components/routes/routeLayout.ts`, `frontend/src/components/routes/RouteChart.tsx`
- Test: `frontend/src/components/routes/routeLayout.test.ts`

**Interfaces:**
- Consumes: `sumOf`, `LinesBar` from task 3; `makeDraft`, `above` from `routesDraft.ts`; `useWidth`.
- Produces:

```ts
// routeLayout.ts
export interface ChartSizes { cardHeight: number; maxCard: number; rowGap: number; hasAdd: boolean }
export const EDITOR_SIZES: ChartSizes = { cardHeight: 48, maxCard: 168, rowGap: 38, hasAdd: true }   // today's
export const MAP_SIZES: ChartSizes = { cardHeight: 66, maxCard: 184, rowGap: 28, hasAdd: false }
export function layOut(draft: DraftRoute[], avail: number, isTree: boolean, sizes?: ChartSizes): RouteLayout  // default EDITOR_SIZES
// RouteLayout.add becomes Point | null: null without the place for "Add route"
```
```tsx
export function RouteMap({ slug, draft, files, restCount, picked, onPick }: {
  slug: string; draft: DraftRoute[]; files: Map<number, OverviewFile>; restCount: number
  picked: string | null                     // a route's name; null: the scripts in no route
  onPick: (name: string | null) => void
}): JSX.Element
```

- [ ] **Step 1: Write the failing tests.** `routeLayout.test.ts`: the two invariants ("every route ... inside the chart", "every arrow ... past the others") run for both sizes; without "Add route" the chart is not taller than its last card and not wider than its rightmost card or arrow; the other tests stay as they are. `RouteMap.test.tsx`:

```tsx
test('a card has its route, its Triage number, its lines and a tooltip', () => {
  show({ picked: 'Akari' })
  const card = screen.getByRole('button', { name: /^Akari/ })
  expect(card).toHaveAttribute('aria-pressed', 'true')
  expect(card).toHaveAttribute('title', '85 of 90 lines done')
  expect(card).toHaveTextContent(/^Akari\s*4\s*90 lines$/)
  expect(screen.getByRole('button', { name: /^Mio/ })).toHaveTextContent(/^Mio\s*1,200 lines$/) // nothing in Triage
})
```

  More cases: cards stand in story order; a click calls `onPick` with the name; the routes read before the picked one have the outline of Routes; "3 scripts not in a route" and "1 script not in a route" call `onPick(null)` and are pressed when `picked` is null; there is none for 0; "Edit" goes to `/p/s/reference?tab=routes`; a route without scripts shows its name alone; under 560 px of width it is the list (`useWidth` mocked as in `RouteChart.test.tsx`).

- [ ] **Step 2: See them fail:** `npx vitest run src/components/routes src/components/overview/RouteMap.test.tsx`
- [ ] **Step 3: Implement.** Without `hasAdd` neither the row or column for the card nor the 12 px for the plus is kept. The card takes at most 55% of the panel's height and scrolls inside; where the page stacks it has no limit.
- [ ] **Step 4: See them pass,** with no assertion of `RouteChart.test.tsx` changed. **Step 5: Commit** `feat: a map of the routes with their progress`

---

### Task 5: The right column

**Files:**
- Create: `frontend/src/components/overview/SideColumn.tsx`, `frontend/src/components/overview/SideColumn.test.tsx`

**Interfaces:**
- Consumes: `SideCard`, `SideRow`; `costText`, `rowCost`, `stagesText` from `overview/format.ts`; `runPill`, `formatStarted`, `startedOf` from `logs/format.ts`; `formatElapsed`, `DASH`; `TokenFigures`.
- Produces: `SideColumn({ slug, data }: { slug: string; data: OverviewData | null }): JSX.Element`, the three cards; `null` shows their frames with bars.

- [ ] **Step 1: Write the failing tests.** Take over what `WaitingCard`, `LastRunCard` and `UsageCard.test.tsx` say about the data, in the new form:
  - Waiting: a row per item with its number and a link named Triage, Reference, Spot-check or Patch to its page; "1,026"; "Not built" and "Out of date"; the empty text.
  - Last run: pill, Started, Took, Lines, Tokens; a live run has a dash for Took; "Pausing"; no run number and no links; the empty text.
  - Usage: the three totals; `["Total cost", "$2.19 reported"]` while a runner reports none, "$2.19" when all do, no such row when none does; a row has the runner, its cost or "subscription" / "not reported", its stages (else its detail) and its tokens; no number of calls anywhere; "No usage yet." with no rows; a long name is cut and whole in its title.
- [ ] **Step 2: See them fail.** **Step 3: Implement.** **Step 4: See them pass:** `npx vitest run src/components/overview/SideColumn.test.tsx`
- [ ] **Step 5: Commit** `feat: Overview's right column`

---

### Task 6: The page

**Files:**
- Create: `frontend/src/components/overview/GamePanel.tsx`, `frontend/src/components/overview/GamePanel.test.tsx`
- Modify: `frontend/src/pages/OverviewPage.tsx`, `frontend/src/components/overview/useOverview.ts`, `frontend/src/types.ts`, `frontend/src/test/factories.ts`, `backend/app/overview.py`
- Test: `frontend/src/pages/OverviewPage.test.tsx`, `frontend/src/pages/firstRead.test.tsx`, `frontend/src/components/overview/useOverview.test.ts`, `backend/tests/test_overview.py`, `backend/tests/api/test_overview_api.py`
- Delete: `ProgressCard`, `FilesCard`, `WaitingCard`, `LastRunCard`, `UsageCard` in `components/overview/` with their tests, `OverviewProgress`, `progress_segments`, and the exports of `overview/format.ts` nothing uses any more

**Interfaces:**
- Consumes: everything above; `PageHead`, `useLatestReply` from `components/reference/`; `useShellRefresh` from `context`.
- Produces: `GamePanel({ slug, files, routes }: { slug: string; files: OverviewFile[]; routes: StoryRoute[] }): JSX.Element`, the map and the table, or only the table.

- [ ] **Step 1: Write the failing tests.** `GamePanel.test.tsx`, rerendering for a live read:

```tsx
test('a live read keeps the picked route, found by its name', async () => {
  const { rerender } = render(ui(FILES, [START, AKARI, MIO]))
  await userEvent.click(screen.getByRole('button', { name: /^Mio/ }))
  rerender(ui(FILES, [START, { ...AKARI, name: 'Akari A' }, MIO]))
  expect(screen.getByRole('region', { name: 'Mio' })).toBeInTheDocument()
  rerender(ui(FILES, [START, { ...AKARI, name: 'Akari A' }, { ...MIO, name: 'Mio A' }]))
  expect(screen.getByRole('region', { name: 'Akari A' })).toBeInTheDocument() // gone: worked out again, most untranslated
})
```

  More cases: it opens on the first route and stays there when another becomes the one with the most work; a new sort survives a rerender and ends with another route; "Not in a route" lists the rest sorted by Progress, and when the last such script gets a route the first route is worked out again; no routes at first and some later opens as at the start; a script without lines is in no count; a saved script that no longer exists is skipped; without routes there is no map and the table is called "Scripts"; sorted by Script, `x_9` stands before `x_10`, without routes and for "Not in a route" (the files are given the other way round).

  `OverviewPage.test.tsx`: the title "8 of 10 lines done"; the error on a failed first read; a later failure keeps the page; `routes: []` and no files shows "No script files yet."; the shell's `refresh` is called once when a number under Waiting for you changes, and not on the first read or an equal one. `firstRead.test.tsx`: Overview's `cards` are `['Waiting for you', 'Last run', 'Usage']`. `useOverview.test.ts`:

```ts
test('a read slower than the poll still lands, and an older one never replaces a newer one', async () => {
  const [first, slow, late] = [deferred<OverviewData>(), deferred<OverviewData>(), deferred<OverviewData>()]
  vi.spyOn(api, 'getOverview').mockReturnValueOnce(first.promise).mockReturnValueOnce(slow.promise).mockReturnValueOnce(late.promise)
  const { result } = renderHook(() => useOverview('s'))
  first.resolve(withRun('running')); await tick(0)
  await tick(RUN_POLL_MS * 2)                       // two polls are out
  const [older, newer] = [withRun('running'), withRun('paused')]
  slow.resolve(older); await tick(0)
  expect(result.current.data).toBe(older)
  late.resolve(newer); await tick(0)
  expect(result.current.data).toBe(newer)
})
```

  and the other way round: `late` first, then `slow` changes nothing. Backend: the segment tests check `file_rows`; the shape has no `progress`; `test_a_count_asks_the_triage_rule_once_per_line` runs for `file_rows` and `ships`; an empty project gives `files == []`.

- [ ] **Step 2: See them fail:** `npx vitest run src/pages src/components/overview` and the three backend files
- [ ] **Step 3: Implement.** The server sorts by plain path, so `GamePanel` puts the files of a project without routes and those not in a route in the order of `comparePaths` before it passes them on. `useOverview` uses `useLatestReply` instead of cancelling, and its `ponytail` comment goes. The page is the mockup's frame: two columns, `minmax(0,1fr)` and 340 px, filling the window; under 1000 px of window width stacked, and the page scrolls. Before the data the main panel is one empty card with bars, without a title.
- [ ] **Step 4: See them pass,** then `npm run build`, `npm run lint`, and search for what was deleted: nothing may name it.
- [ ] **Step 5: Commit** `feat: Overview shows the routes and their scripts`

---

### Task 7: In the browser, and the docs

**Files:**
- Modify: `frontend/e2e/layout.spec.ts` (`smoke.spec.ts` should pass unchanged)
- Modify: `docs/architecture.md` ("Frontend"), `docs/known-limits.md`, `docs/status-log.md`, `AGENTS.md`

- [ ] **Step 1: Change and add the browser tests**
  - The title while it waits: `[aria-busy="true"] .text-page`, because Overview's title now stands in `PageHead`.
  - New: Overview with routes, in both themes at 390, 896, 1280 and 1440 px, with `/overview` answered by made-up data: 24 routes of which nine side by side, one with a name of 60 letters, 40 scripts, 12 usage rows. `sweep(page)` is empty, the page does not scroll sideways, the map scrolls inside its card, and at 1440 x 900 and 1366 x 768 the page itself does not scroll.
  - At 390 px the bar stands under the script's name and a tap on the row opens the script.
- [ ] **Step 2: Run them:** `npx playwright test e2e/layout.spec.ts`, then `npm run e2e` once.
- [ ] **Step 3: Look** at Light and Dark at 1440 x 900, 1366 x 768, 896 px and on a phone, with copies of real projects: one with saved routes, one without, one fresh. Compare with the mockup.
- [ ] **Step 4: Docs.** Architecture: Overview's one read and what the page works out itself. Known limits: the O1 entry (no Progress card, no Files list, no dash for calls; orphaned lines are left out of the map and the table and counted in Triage under Waiting for you); the limit about the Files card that moves goes. Status log: one entry. AGENTS.md: a field check (both kinds of project, and the time of the read on the Windows server during a run) and the test counts.
- [ ] **Step 5: All tests:** both suites, `npm run lint`, `npm run build`. Commit `docs: Overview by route`.
