# Project Overview, frontend (O1b) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A read-only Overview page at `/p/<slug>/overview`: progress, what is waiting for the owner, the last run with the Reference counts, what the project has cost, and the script files. It becomes the page a project opens on.

**Architecture:** `OverviewPage` loads `GET /api/projects/{slug}/overview` once through a small hook that polls every `RUN_POLL_MS` only while the latest run is live. Five small cards under `components/overview/` each take their slice of the response. The route, the nav item, the index redirect and the links that used to open Pipeline all move to `overview`.

**Tech Stack:** React, TypeScript, Vite, Tailwind v4 (`@container`, `@min-[Npx]:`), lucide-react, Vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-10-31-project-overview-design.md`. The backend half is `docs/superpowers/plans/2026-10-31-o1a-project-overview-backend.md`; it must be merged first.

**Precondition:** start from `main` after the rename commit (Setup to Reference, Run to Pipeline, Settings in the bottom nav block) is committed. Unrelated X3/X4 extract work is not part of this branch; do not touch it.

## Global Constraints

- **Look:** Paper Soft cards (`Card`), IBM Plex Sans, no gradients, shadows, emoji or all-caps; sentence case; tokens from `styles/tokens.css`; both themes. No charts beyond the one status bar and the per-file mini bars. The page leads with Progress and Waiting for you; Last run, Usage and Files are reference.
- **Compact layout (U2):** base classes are Compact, `xl:` classes are Wide; anything that depends on its own width uses a container query on the page (`@container`) with `@min-[Npx]:` or `@max-[Npx]:`. The page must pass `frontend/e2e/layout.spec.ts` at 896, 1024, 1280 and 1440 px.
- **Segment colours** (one status bar, mutually exclusive): accepted `bg-moss`, approved `bg-indigo-solid`, edited `bg-indigo-line`, triage `bg-ochre`, drafted `bg-step`, untranslated `bg-rule`. The bar is `aria-hidden`; the legend under it carries the counts as text.
- **Copy, verbatim:**
  - Nav item and page title `Overview`; headline `{done} of {total} lines`.
  - Segment legend labels: `Accepted`, `Approved`, `Edited`, `In Triage`, `Drafted`, `Untranslated`.
  - Waiting empty line `Nothing is waiting for you.` Items: `{n} lines in Triage` (link `/triage`), `{n} Reference proposals to review` (`/reference`), `{n} lines left to check in the Spot-check sample` (`/spot-check`), `The patch is not built yet` and `The patch is older than your latest translation changes` (`/patch`). Singular: `1 line in Triage`, `1 Reference proposal to review`, `1 line left to check in the Spot-check sample`.
  - Usage: cost `$3.41` (two decimals); a total with `cost_complete` false `$3.41 reported`; a total with `cost` null `not reported`; row labels `subscription` and `not reported` from `cost_label`; unknown calls `–` (`DASH` from `components/run/figures.ts`).
  - Files: `Show all ({n})` and `Show fewer`; the first `FILES_SHOWN = 8` rows show.
- Types of the response (`OverviewData`), mirrored from O1a:

```ts
interface OverviewProgress { total: number; done: number; accepted: number; approved: number; edited: number; triage: number; drafted: number; untranslated: number }
interface UsageRow { id: string; label: string; detail: string | null; kind: 'api' | 'agy' | null; stages: string[]; calls: number | null; tokens_in: number; tokens_out: number; cost: number | null; cost_label: 'subscription' | 'not_reported' | null }
interface UsageTotals { runs: number; run_seconds: number; tokens_in: number; tokens_out: number; cost: number | null; cost_complete: boolean }
interface WaitingItem { kind: 'triage' | 'reference' | 'spot_check' | 'patch'; count: number | null; reason: 'not_built' | 'stale' | null }
interface OverviewRun { id: number; status: JobStatus; created_at: string; started_at: string | null; finished_at: string | null; lines: number; tokens_in: number | null; tokens_out: number | null }
interface OverviewReference { characters: number; auto_named: number; glossary: number; style_guide_chars: number }
interface OverviewFile { id: number; path: string; lines: number; done: number; triage: number }
interface OverviewData { progress: OverviewProgress; usage: { totals: UsageTotals; rows: UsageRow[] }; waiting: WaitingItem[]; last_run: OverviewRun | null; reference: OverviewReference; files: OverviewFile[] }
```

- Reuse, do not rewrite: `Card`, `Pill` (`PillTone`), `runPill` (`components/logs/format.ts`; takes `status`, `finished_at`, `failed_chunks`: pass `failed_chunks: 0`), `compact`, `formatElapsed`, `DASH` (`components/run/figures.ts`), `formatStarted` (`components/logs/format.ts`), `stageOf` (`components/run/stages.ts`), `RUN_POLL_MS` (`context.ts`).
- Rules (AGENTS.md): every subagent runs on sonnet; tests first; `<type>: <description>` commits; no push; oxlint stays clean apart from the three known bounded synchronization warnings.

## Review Focus

1. **A project with no lines, no runs and no usage** must render without a division by zero, a `NaN%` or an empty card frame: bar at zero width, `0 of 0 lines`, "Nothing is waiting for you.", no Last run, no Usage rows, no Files rows. Test in Task 1 to Task 4.
2. **A cost total that is partial or missing** must say so (`$3.41 reported`, `not reported`), and an agy row must read `subscription`, never `$0.00`. Test in Task 3.
3. **A long file name or runner name** must truncate inside its card, not push the page sideways at 896 px. Covered by the layout sweep in Task 4 and a long-name test in Tasks 3 and 4.
4. **A run that finishes while the page is open:** polling must stop when the latest run is no longer live, and a request that resolves after the person left (slug change, unmount) must not set state. Test in Task 1.
5. **A failed load** shows one calm error line, not a blank page, and a later poll error keeps the last data on screen. Test in Task 1.

---

### Task 1: Route, nav, redirects, data hook and the Progress card

**Files:**
- Modify: `frontend/src/types.ts` (the interfaces above; `OverviewData` exported)
- Modify: `frontend/src/services/api.ts` (`getOverview`)
- Create: `frontend/src/components/overview/useOverview.ts`, `frontend/src/components/overview/ProgressCard.tsx`, `frontend/src/pages/OverviewPage.tsx`
- Modify: `frontend/src/App.tsx` (route `overview`; index redirect to `overview`)
- Modify: `frontend/src/components/layout/NavRail.tsx` (first item `Overview`, icon `LayoutDashboard`)
- Modify: `frontend/src/components/assistant/assistantContext.ts` (`PAGE_LABELS.overview = 'Overview'`, first)
- Modify: `frontend/src/pages/ProjectsPage.tsx` (project link), `frontend/src/components/projects/NewProjectFlow.tsx` (`onImported`)
- Test: `frontend/src/services/api.test.ts`, create `frontend/src/components/overview/useOverview.test.ts`, `frontend/src/components/overview/ProgressCard.test.tsx`, `frontend/src/pages/OverviewPage.test.tsx`; update `NavRail.test.tsx`, `ProjectsPage.test.tsx`, `NewProjectFlow.test.tsx`, `frontend/e2e/smoke.spec.ts` (`/pipeline$` becomes `/overview$` after the project is created), `frontend/e2e/assistant.spec.ts` (line 11, same), `frontend/e2e/layout.spec.ts` (line 112, same)

**Interfaces:**
- Produces: `getOverview = (slug: string) => request<OverviewData>('GET', `${base(slug)}/overview`)`.
- Produces: `useOverview(slug: string): { data: OverviewData | null; failed: boolean }`. Loads on mount and on slug change; while `data.last_run?.status` is `running`, `queued` or `paused` it re-reads every `RUN_POLL_MS`; a poll error keeps `data` and leaves `failed` false once data exists; ignores a response that arrives after unmount or a slug change.
- Produces: `ProgressCard({ progress }: { progress: OverviewProgress })`: heading `Progress` (`h3`, `text-pane font-semibold`), headline, the status bar, a legend of the six segments with counts (segments with 0 stay in the legend, at zero width in the bar).
- Produces: `OverviewPage({ slug })` as `<OverviewScreen key={slug} …/>` like `PatchPage`: wrapper `@container flex min-h-full flex-col gap-3 bg-paper p-5`, `h2` `Overview` (`whitespace-nowrap text-page font-semibold`), `Could not load the overview.` in `text-crimson` on first-load failure, `null` while loading. Later tasks add their cards under the Progress card in the order Waiting, Last run, Usage, Files.

- [ ] **Step 1: Write the failing tests**

```tsx
test('getOverview reads the overview route', ...)              // fetch '/api/projects/s/overview', GET
test('the hook polls only while the latest run is live', ...)  // fake timers: status 'running' -> 2nd call after RUN_POLL_MS; 'done' -> no 2nd call; goes live -> done stops the timer
test('the hook ignores a response after the slug changed or the page unmounted', ...)
test('a poll error keeps the data on screen', ...)
test('shows done of total, every legend count and bar widths that follow the counts', ...)   // widths via style
test('an empty project shows 0 of 0 lines and no NaN', ...)
test('the page shows an error line when the first load fails', ...)
test('the nav lists Overview first and links it to /overview', ...)                          // NavRail.test.tsx
test('a project opens on its overview', ...)                   // index route redirects /p/s to /p/s/overview (render App routes)
test('the Projects list and the post-import step go to overview', ...)
test('the assistant names the Overview page', ...)             // PAGE_LABELS.overview
```

- [ ] **Step 2: Run them, expect FAIL**

Run: `cd frontend && npx vitest run src/services/api.test.ts src/components/overview src/pages/OverviewPage.test.tsx src/components/layout/NavRail.test.tsx src/pages/ProjectsPage.test.tsx src/components/projects/NewProjectFlow.test.tsx`
Expected: the new and changed tests fail.

- [ ] **Step 3: Implement**

Bar widths are `count / total * 100` percent with `total === 0` giving 0 (guard once, in one helper in `ProgressCard.tsx`). The nav item takes no count and no run mark; the Pipeline item keeps its mark. Update the existing tests that expect `/pipeline` as the landing link; leave the nav-rail Run card and Pipeline links as they are.

- [ ] **Step 4: Run the frontend suite, type check and lint**

Run: `cd frontend && npm test && npm run build && npm run lint`
Expected: all pass, build clean, lint as before.

- [ ] **Step 5: Commit**

```bash
git add frontend/src frontend/e2e
git commit -m "feat: Overview page route, nav item and Progress card"
```

---

### Task 2: Waiting for you, Last run and Reference

**Files:**
- Create: `frontend/src/components/overview/WaitingCard.tsx`, `frontend/src/components/overview/LastRunCard.tsx`
- Modify: `frontend/src/pages/OverviewPage.tsx`
- Test: create `frontend/src/components/overview/WaitingCard.test.tsx`, `frontend/src/components/overview/LastRunCard.test.tsx`; extend `OverviewPage.test.tsx`

**Interfaces:**
- Consumes: `OverviewData` (Task 1), `runPill`, `Pill`, `formatStarted`, `formatElapsed`, `compact`, `DASH`.
- Produces: `WaitingCard({ slug, items }: { slug: string; items: WaitingItem[] })`: heading `Waiting for you`; one row per item with the copy in Global Constraints and a `Link` to `/p/<slug>/triage`, `/reference`, `/spot-check` or `/patch`; the empty list shows the calm line instead of a list.
- Produces: `LastRunCard({ slug, run, reference }: { slug: string; run: OverviewRun | null; reference: OverviewReference })`: heading `Last run`; with a run: `Run {id}`, status pill from `runPill({ status, finished_at, failed_chunks: 0 })`, started time with duration (`formatElapsed` of `finished_at - started_at`, nothing when either is null), `{lines} lines`, tokens as `{compact(in)} in, {compact(out)} out` or `DASH` when null, links `Pipeline` and `Logs`; without a run: `No runs yet.` Below, a `Reference` sub-heading (`h4`) with `{characters} characters ({auto_named} named automatically)` (the parenthesis only when `auto_named > 0`), `{glossary} glossary entries` and `Style guide set ({n} characters)` or `No style guide`, with a link `Reference` to `/p/<slug>/reference`.
- The page lays Waiting and Last run side by side at `@min-[860px]:grid-cols-2`, stacked below that.

- [ ] **Step 1: Write the failing tests**

```tsx
test('lists only the waiting items it is given, each linking to its page', ...)    // four hrefs
test('uses the singular for a count of one', ...)
test('says nothing is waiting for an empty list', ...)
test('patch items read not built and older than your changes', ...)
test('last run shows its number, status pill, duration, lines and tokens', ...)
test('a live run has no duration yet and a null token count reads as a dash', ...)
test('no run reads No runs yet and still shows Reference', ...)
test('reference mentions automatic naming only when there is some and says No style guide when the length is 0', ...)
test('the page shows both cards in a container-query grid', ...)                  // class contains @min-[860px]:grid-cols-2
```

- [ ] **Step 2: Run them, expect FAIL**

Run: `cd frontend && npx vitest run src/components/overview src/pages/OverviewPage.test.tsx`

- [ ] **Step 3: Implement the two cards and mount them**

- [ ] **Step 4: Run the suite and type check**

Run: `cd frontend && npm test && npm run build`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add frontend/src
git commit -m "feat: Overview waiting list, last run and Reference counts"
```

---

### Task 3: Usage

**Files:**
- Create: `frontend/src/components/overview/UsageCard.tsx`, `frontend/src/components/overview/format.ts`
- Modify: `frontend/src/pages/OverviewPage.tsx`
- Test: create `frontend/src/components/overview/UsageCard.test.tsx`, `frontend/src/components/overview/format.test.ts`; extend `OverviewPage.test.tsx`

**Interfaces:**
- Produces in `format.ts`: `costText(cost: number | null, complete: boolean): string` (`$3.41`, `$3.41 reported` when incomplete, `not reported` when null); `rowCost(row: UsageRow): string` (the amount, else `subscription` or `not reported` from `cost_label`); `stagesText(stages: string[]): string` (`stageOf(stage).label` joined by `, `).
- Produces: `UsageCard({ usage }: { usage: OverviewData['usage'] })`: heading `Usage`; a totals line `{runs} runs, {formatElapsed(run_seconds * 1000)}, {compact(in)} in, {compact(out)} out, {costText(...)}` (singular `1 run`); under it one row per `usage.rows` with label, `stagesText` (or `detail` for the special rows), `{calls} calls` (`DASH` when null), tokens in, tokens out, `rowCost`. No rows: `No usage yet.` Row layout: a grid at `@min-[640px]` with columns for label, calls, tokens in, tokens out, cost; below that each row stacks its figures on a second line. Names truncate (`truncate`, `min-w-0`) and carry a `title`.
- The card sits below Waiting and Last run, full width.

- [ ] **Step 1: Write the failing tests**

```tsx
test.each([[3.41, true, '$3.41'], [3.41, false, '$3.41 reported'], [null, false, 'not reported'], [12.5, true, '$12.50']])('costText %j', ...)
test('an agy row reads subscription and never a zero amount', ...)
test('an api row with no reported cost reads not reported', ...)
test('rows show runner label, stages, calls, tokens and cost; the Earlier runs row shows a dash for unknown calls', ...)
test('scan, speaker naming and assistant rows show their detail', ...)
test('the totals line is partial-aware and singular for one run', ...)
test('no rows reads No usage yet and the totals line reads 0 runs', ...)
test('a very long runner name truncates and keeps its full text in the title', ...)
```

- [ ] **Step 2: Run them, expect FAIL**

Run: `cd frontend && npx vitest run src/components/overview`

- [ ] **Step 3: Implement**

- [ ] **Step 4: Run the suite and type check**

Run: `cd frontend && npm test && npm run build`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add frontend/src
git commit -m "feat: Overview usage totals and per-runner rows"
```

---

### Task 4: Files, layout sweep and a look at it

**Files:**
- Create: `frontend/src/components/overview/FilesCard.tsx`
- Modify: `frontend/src/pages/OverviewPage.tsx`
- Modify: `frontend/e2e/layout.spec.ts` (add `'overview'` first in the `PAGES` id list)
- Modify: `frontend/e2e/smoke.spec.ts` (one new assertion: after the last existing step, open `/p/smoke/overview` and expect text matching `/\d+ of \d+ lines/`)
- Test: create `frontend/src/components/overview/FilesCard.test.tsx`; extend `OverviewPage.test.tsx`

**Interfaces:**
- Consumes: `OverviewFile[]` (already sorted by the backend: triage files first, then path).
- Produces: `FilesCard({ files }: { files: OverviewFile[] })`, `const FILES_SHOWN = 8`: heading `Files`; one row per file: name (`truncate`, `title` = full path), `{lines} lines`, a mini bar (`aria-hidden`, `bg-moss` fill on `bg-paper`), the percent text `Math.round(done / lines * 100)` followed by `%` (0 when `lines` is 0), and `{triage} in Triage` as an ochre `Pill` only when `triage > 0`. More than `FILES_SHOWN` files: a `Show all ({n})` button (`aria-expanded`) expands in place and turns into `Show fewer`. No files: `No script files yet.`

- [ ] **Step 1: Write the failing tests**

```tsx
test('shows the first eight files and a Show all button with the total', ...)
test('Show all expands in place and Show fewer collapses it', ...)
test('a file with triage lines shows its Triage pill; others show none', ...)
test('percent is rounded and a file with 0 lines reads 0%', ...)
test('a long file name truncates with the path in its title', ...)
test('no files reads No script files yet', ...)
```

- [ ] **Step 2: Run them, expect FAIL**

Run: `cd frontend && npx vitest run src/components/overview/FilesCard.test.tsx`

- [ ] **Step 3: Implement the card, mount it last, add `overview` to `PAGES` and the smoke assertion**

- [ ] **Step 4: Run the suite, lint, build and the layout sweep**

Run: `cd frontend && npm test && npm run lint && npm run build && npx playwright test e2e/layout.spec.ts e2e/smoke.spec.ts e2e/assistant.spec.ts`
Expected: all pass; the sweep visits `/p/layout/overview` at 896, 1024, 1280 and 1440 with no overflow; the other specs land on `/overview` after creating a project.

- [ ] **Step 5: Look at it**

Run the e2e build against the seeded `layout` project (it has a finished run) and screenshot `/p/layout/overview` at 896 and 1440 in both themes. Check: Progress and Waiting lead the page; the bar reads without its legend; no card runs off the right edge; the usage rows stack at 896; no all-caps, gradient or shadow. Then on D.C.5 once O1a is deployed: Progress matches Patch's counts, jobs from before O1a read as Earlier runs, the cost total shows `reported` while agy rows read `subscription`.

- [ ] **Step 6: Commit**

```bash
git add frontend/src frontend/e2e
git commit -m "feat: Overview files list and layout sweep"
```

---

## After the tasks

- Final whole-branch review (sonnet) over O1a and O1b together; D.C.5 field check as in Task 4 Step 5.
- On merge: set O1 in `docs/superpowers/plans/2026-10-23-master-plan.md`, move it to Done in `AGENTS.md` with the test counts, update the "Next" line, and note in `AGENTS.md` that a project now opens on `/p/<slug>/overview` and Pipeline is reached from the nav.
