# U3 Projects home and New project page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the page the access link opens (`/`) around what is waiting on the owner, with search, filters and sort, and move the new-project flow to its own page `/new` with a three-step thread and an explicit Open project step.

**Architecture:** Frontend only. Pure list logic (status, search, sort, waiting rows) lives in one tested module; the home page is split into small components that read it. `/new` reuses `ImportPanel` and `GetScriptsPanel` unchanged except one optional `onFailed` callback that Settings does not pass.

**Tech Stack:** React 19, react-router (data router, `useSearchParams`), TypeScript, Tailwind v4 with the Paper Soft tokens, lucide-react, vitest + Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-03-projects-home-design.md`. Mockups (reference for layout and states; the spec wins on copy): `.superpowers/brainstorm/55169-1793671100/content/projects-home-v3.html` and `new-project-v5.html`. Read both before Task 3 and Task 5.

## Global Constraints

- Paper Soft tokens from `frontend/src/styles/tokens.css` only (`bg-paper`, `bg-surface`, `border-rule`, `text-muted`, `text-indigo`, `bg-indigo-solid`, `bg-indigo-tint`, `text-moss-ink`, `bg-moss`, `text-ochre-ink`, `bg-ochre-tint`, `bg-need-bg`, `border-need-line`, `text-crimson`, `bg-bad-bg`, `border-bad-line`); IBM Plex Sans; cards `rounded-card` (10px), controls `rounded-control` (6px), status as pills.
- No gradients; no shadow except the ⋯ popover; no emoji, robot or sparkle icons; no all-caps labels; no middle-dot (`·`) meta strings; no `→` in link text.
- Every UI string is sentence case and copied from the spec where the spec gives it.
- Reuse `Card` (`components/common/Card`), `primaryButton` / `secondaryButton` / `dangerButton` (`components/common/buttons`), `ThemeSwitch`, `LAN_HINT`, `ImportPanel`, `GetScriptsPanel`.
- No backend change. No new npm dependency.
- Files stay small (under about 200 lines each); tests first, a passing and a failing case per rule.
- Settings → Game must render and behave exactly as before.
- Commit messages `<type>: <description>`. Do not commit `tools/VNTextPatch/names.xml`. Do not push.

## Review Focus

1. A project with `progress.total === 0` (failed or empty import): status Not started, progress bar at 0 without dividing by zero, "0 of 0 lines". Test in Task 1 and Task 3.
2. Search text with regex characters or a Windows path (`E:\Sharing\`, `D.C.5 (FL)`): plain substring match, no thrown `RegExp` error, highlight still correct. Test in Task 1.
3. A `?status=` / `?sort=` / `?engine=` value in the URL that is not a known one (old bookmark, typo): falls back to the default instead of an empty list. Test in Task 3.
4. A way that is Stopped (status `cancelled`) on `/new`: counts as a failure for step 3, and a later way that imports switches step 3 to success. Test in Task 4 and Task 5.
5. The ⋯ menu on the last row near the bottom of the window and on a phone width: stays inside the viewport and closes on Escape and on an outside click; focus returns to the ⋯ button. Test in Task 2 (keyboard and outside click) and the e2e layout sweep in Task 6 (`/` at 375 and 1440 px).

---

### Task 1: List logic

**Files:**
- Create: `frontend/src/components/projects/projectList.ts`
- Test: `frontend/src/components/projects/projectList.test.ts`

**Interfaces:**
- Produces:
  - `type ProjectStatus = 'running' | 'waiting' | 'progress' | 'new' | 'done'`
  - `type SortKey = 'recent' | 'title' | 'progress' | 'lines'`
  - `STATUS_TABS: { key: 'all' | ProjectStatus; label: string }[]` in the order All, Waiting on you, Running, In progress, Not started, Done (keys `all`, `waiting`, `running`, `progress`, `new`, `done`).
  - `SORTS: { key: SortKey; label: string }[]`: Last activity, Title, Progress, Most lines.
  - `ENGINE_LABELS: Record<string, string>`: `kirikiri` → `Kirikiri`, `bgi` → `BGI`, `yuris` → `Yu-ris`; an unknown engine shows its raw id.
  - `doneLines(p: ProjectOut): number` = `accepted + reviewed + approved`.
  - `projectStatus(p: ProjectOut): ProjectStatus`. First that applies: `running` when `last_run?.status` is `running`, `queued` or `paused`; `waiting` when `progress.needs_you > 0` or `pending_proposals > 0`; `new` when `progress.translated === 0`; `done` when `doneLines(p) >= progress.total`; else `progress`.
  - `lastActivity(p: ProjectOut): number`: the largest `Date.parse` of `last_run?.finished_at`, `last_run?.created_at`, `updated_at` (nulls skipped).
  - `matchesSearch(p: ProjectOut, query: string): 'title' | 'developer' | 'folder' | null`: case-insensitive `includes` on `title`, then `developer`, then `game_path`; an empty or blank query returns `'title'`.
  - `filterProjects(list: ProjectOut[], f: { q: string; status: 'all' | ProjectStatus; engine: string }): ProjectOut[]`
  - `statusCounts(list: ProjectOut[]): Record<'all' | ProjectStatus, number>` (call it on the list already filtered by search and engine).
  - `sortProjects(list: ProjectOut[], key: SortKey): ProjectOut[]`: returns a new array; `recent` newest `lastActivity` first; `title` by `localeCompare(b, 'ja')`; `progress` by `doneLines / total` descending, total 0 counts as 0; `lines` by `total` descending.
  - `splitMatch(text: string, query: string): [before: string, match: string, after: string] | null` for the `<mark>` highlight (first occurrence, case-insensitive, no RegExp).
  - `type WaitingRow = { project: ProjectOut; kind: 'running' | 'triage' | 'proposals'; label: string; detail: string; to: string; link: string }`
  - `waitingRows(list: ProjectOut[]): WaitingRow[]`, ordered by kind (running, triage, proposals), then by the list order. Labels and copy:
    - running: label `Running` (or `Paused` / `Queued` for those statuses), detail `Pipeline started HH:MM` (24-hour, from `last_run.created_at`, local time), `to` `/p/<id>/pipeline`, link `Open Pipeline`.
    - triage: label `<n> in Triage`, detail `<n> lines need you` (`1 line needs you` for one), `to` `/p/<id>/triage`, link `Open Triage`.
    - proposals: label `<n> proposals` (`1 proposal`), detail `Glossary, characters or style guide to review`, `to` `/p/<id>/reference`, link `Open Reference`.

- [ ] **Step 1: Write the failing tests** in `projectList.test.ts`, using `project()` from `src/test/factories` with overrides. Cases, each its own `test`:
  - `projectStatus`: running beats waiting (`last_run.status: 'running'` and `needs_you: 3` gives `'running'`); `paused` and `queued` give `'running'`; `needs_you: 1` gives `'waiting'`; `pending_proposals: 2` gives `'waiting'`; `translated: 0, total: 0` gives `'new'`; `total: 10, accepted: 6, reviewed: 2, approved: 2, translated: 10` gives `'done'`; `total: 10, accepted: 3, translated: 5` gives `'progress'`; a `done` last run does not make it running.
  - `matchesSearch`: `'circus'` matches developer `'CIRCUS'` as `'developer'`; `'sharing\\circus'` matches `game_path: 'E:\\Sharing\\Circus\\DC5FL'` as `'folder'`; `'(fl'` matches title `'D.C.5 (FL)'` without throwing; `'zzz'` gives `null`; `''` and `'  '` give `'title'`.
  - `filterProjects` combines search, status and engine (`engine: ''` means all).
  - `statusCounts` counts `all` and each status.
  - `sortProjects`: `recent` uses the newest of the three dates (a project with an old `updated_at` but a new `last_run.finished_at` comes first); `title` puts `'D.C.5'` before `'D.C.5 FL'`; `progress` with a `total: 0` project puts it last and does not produce `NaN` order; input array is not mutated.
  - `splitMatch('E:\\Sharing\\Circus', 'circus')` gives `['E:\\Sharing\\', 'Circus', '']`; no match gives `null`.
  - `waitingRows`: one running, one triage (`needs_you: 1`), one with both triage and proposals gives four rows in kind order with the exact labels and details above, including `1 line needs you` and `1 proposal`.

- [ ] **Step 2: Run** `cd frontend && npx vitest run src/components/projects/projectList.test.ts`. Expected: FAIL, module not found.

- [ ] **Step 3: Implement** the exports above in `projectList.ts`. Plain functions, no React.

- [ ] **Step 4: Run** the same command. Expected: PASS.

- [ ] **Step 5: Commit** `git add frontend/src/components/projects/projectList.ts frontend/src/components/projects/projectList.test.ts && git commit -m "feat: list logic for the projects home"`

---

### Task 2: App header, row menu, shared delete dialog

**Files:**
- Create: `frontend/src/components/layout/AppHeader.tsx`, `frontend/src/components/projects/RowMenu.tsx`, `frontend/src/components/projects/DeleteDialog.tsx`
- Modify: `frontend/src/pages/ProjectsPage.tsx` (import `DeleteDialog` from its new file; remove the local copy)
- Test: `frontend/src/components/projects/RowMenu.test.tsx`, `frontend/src/components/layout/AppHeader.test.tsx`

**Interfaces:**
- Produces:
  - `AppHeader(): JSX.Element`: `<header>` 48px, `bg-surface`, `border-b border-rule`, `px-6`; left a `Link` to `/` holding `Tsumugi` (14px semibold) and `<span lang="ja">紡ぎ</span>` (regular, muted); right `<ThemeSwitch />`.
  - `DeleteDialog({ project, onCancel, onDeleted }: { project: ProjectOut; onCancel: () => void; onDeleted: () => void })`: moved verbatim from `ProjectsPage.tsx:59-103`, behaviour and copy unchanged.
  - `RowMenu({ project, canDelete, onDelete }: { project: ProjectOut; canDelete: boolean; onDelete: () => void })`: a 32px icon button (lucide `Ellipsis`, `aria-label` `More for <title>`, `aria-haspopup="menu"`, `aria-expanded`) opening a `role="menu"` popover (`bg-surface border border-rule rounded-control p-1`, the only shadow in the part) with `role="menuitem"` entries: `Settings` (link to `/p/<id>/settings/game`), `Patch` (link to `/p/<id>/patch`), a separator, `Delete project…` (crimson, `disabled` when `!canDelete`). Opens right-aligned under the button; if that would cross the bottom of the viewport it opens above.

- [ ] **Step 1: Write the failing tests.**
  - `RowMenu.test.tsx`: clicking `More for Sample` shows the menu with the three items; `Escape` closes it and focus is back on the button; a click outside closes it; `ArrowDown` / `ArrowUp` move focus between items; choosing `Delete project…` calls `onDelete` and closes the menu; with `canDelete={false}` the delete item is disabled and `onDelete` is not called; `Settings` links to `/p/s/settings/game`.
  - `AppHeader.test.tsx`: the wordmark link has accessible name `Tsumugi 紡ぎ` and points to `/`; the theme switch button is present.

- [ ] **Step 2: Run** `cd frontend && npx vitest run src/components/projects/RowMenu.test.tsx src/components/layout/AppHeader.test.tsx`. Expected: FAIL, modules not found.

- [ ] **Step 3: Implement** the three components; move `DeleteDialog` and update the import in `ProjectsPage.tsx`.

- [ ] **Step 4: Run** the two test files and `npx vitest run src/pages/ProjectsPage.test.tsx`. Expected: all PASS (the page test still passes: the dialog is unchanged).

- [ ] **Step 5: Commit** `git commit -m "feat: app header, project row menu, shared delete dialog"` with the five files.

---

### Task 3: Projects home

**Files:**
- Create: `frontend/src/components/projects/WaitingCard.tsx`, `frontend/src/components/projects/ProjectsToolbar.tsx`, `frontend/src/components/projects/ProjectsTable.tsx`, `frontend/src/components/projects/useListFilters.ts`
- Modify: `frontend/src/pages/ProjectsPage.tsx` (rewrite; keep `LAST_RUN`, `formatDate`), `frontend/src/pages/ProjectsPage.test.tsx`
- Test: `frontend/src/pages/ProjectsPage.test.tsx`

**Interfaces:**
- Consumes: Task 1 (all exports), Task 2 (`AppHeader`, `RowMenu`, `DeleteDialog`).
- Produces:
  - `useListFilters(): { q: string; status: 'all' | ProjectStatus; engine: string; sort: SortKey; set(next: Partial<{ q: string; status: 'all' | ProjectStatus; engine: string; sort: SortKey }>): void; clear(): void }` on `useSearchParams`, keys `q`, `status`, `engine`, `sort`. Defaults (`''`, `'all'`, `''`, `'recent'`) are removed from the URL. An unknown `status` or `sort` value reads as the default; `engine` is used as given. Search typing uses `replace: true` so each keystroke is not a history entry.
  - `WaitingCard({ rows }: { rows: WaitingRow[] })`: renders nothing for `[]`; else `Card` with `bg-need-bg border-need-line`, `h2` `Waiting on you`, a `ul` of grid rows (status with an 8px dot, project title, detail, `Link`). Running dot pulses with `motion-safe:animate-pulse`.
  - `ProjectsToolbar({ counts, filters, searchRef }: …)`: search input (`type="search"`, `aria-label` `Search projects`, placeholder `Search title, developer or folder`, a `/` key hint that hides when the input has text); status pills (`aria-pressed`, label plus count; a 0-count status hidden unless selected; All always shown); `select` `Engine` (`All engines`, Kirikiri, BGI, Yu-ris); `select` `Sort` (the four `SORTS`).
  - `ProjectsTable({ projects, query, canDelete, onDelete }: …)`: the columns from the spec (Game, Progress, Triage, Patch, Last run, actions). Game shows the title link to `/p/<id>/overview` with the `splitMatch` highlight (`<mark className="bg-ochre-tint text-inherit rounded-sm">`), then a muted line `<engine label>` plus `, <developer>` when set (developer highlighted when it matched), then a third muted line with the highlighted `game_path` only when `matchesSearch` returned `'folder'`. Under `720px` the rows stack as the spec says, with `Triage:`, `Patch:` and `Last run:` prefixes.
  - Page layout: `AppHeader`; `main` max-width 1024, padding 24 (16 on narrow); title row `h1` `Projects` and a `Link` styled `primaryButton` `New project` to `/new`; `WaitingCard`; the list `Card` (toolbar, table, footer). `/` focuses the search unless focus is in an input, textarea or select; `Escape` in the search clears `q`.
  - Copy: no match with text `No project matches "<q>".`, with only filters `No project here.`, both followed by a button `Clear the search and filters` that calls `clear()` and focuses the search; footer `<n> projects` or `Showing <n> of <m> projects`; no projects at all: only `No projects yet.` and the New project link (no waiting card, no list card). `LAN_HINT` under the list when host actions are off, as today.

- [ ] **Step 1: Rewrite `ProjectsPage.test.tsx` first.** Render inside `MemoryRouter` (with `initialEntries` where a test needs a query) and `HostActionsContext.Provider`. Keep the three delete tests, now opening the dialog through `More for Sample` then `Delete project…`. Add:
  - `shows a waiting row per reason with its link` (a running project links `Open Pipeline` to `/p/<id>/pipeline`; `needs_you: 2` shows `2 in Triage` and `2 lines need you`).
  - `hides Waiting on you when nothing waits`.
  - `search matches the folder and shows it under the title` (type `sharing`; the row shows the path with a `mark`; footer `Showing 1 of 2 projects`).
  - `status pills count after the search and hide empty ones`.
  - `engine and sort read from the URL, and an unknown value falls back` (`/?engine=bgi&sort=lines` shows only BGI rows by size; `/?status=bogus&sort=bogus` shows every project in Last activity order).
  - `no match offers to clear the search and filters` (clicking it restores every row and focuses the search box).
  - `slash focuses the search, Escape clears it`.
  - `no projects shows only No projects yet and New project`.
  - `a project with no lines reads 0 of 0 lines and Not started` (status pill `Not started 1`).
  - `New project links to /new`.

- [ ] **Step 2: Run** `cd frontend && npx vitest run src/pages/ProjectsPage.test.tsx`. Expected: the new tests FAIL.

- [ ] **Step 3: Implement** the hook, the three components and the page. `NewProjectFlow` is no longer rendered on `/` (Task 5 mounts it on `/new`; until then the `/new` link has no route, which is fine inside this task).

- [ ] **Step 4: Run** the page test, then `npx vitest run` (whole suite) and `npm run lint`. Expected: PASS; lint shows only the three existing `set-state-in-effect` warnings in `GetScriptsPanel.tsx`.

- [ ] **Step 5: Commit** `git commit -m "feat: projects home with waiting card, search, filters and sort"`

---

### Task 4: `onFailed` on the ways to get the raw scripts

**Files:**
- Modify: `frontend/src/components/projects/GetScriptsPanel.tsx`
- Test: `frontend/src/components/projects/GetScriptsPanel.test.tsx`

**Interfaces:**
- Produces: `GetScriptsPanel({ slug, onImported, autoStart, onFailed }: { …existing; onFailed?: () => void })`. `onFailed` is passed to `JobWays`, `KirikiriWays`, each `ExtractJob` and `DumpByPlaying`.
  - `ExtractJob`: calls `onFailed` once per job when the job has `finished_at` and no import summary (status `failed`, `done_with_errors` or `cancelled`, or `done` with no import event). Same once-per-job guard as `reported` uses for `onImported`.
  - `DumpByPlaying`: calls `onFailed` when `finish()` throws, except for the `close the game first` answer (the dump is still running then).
  - Nothing else changes: no copy, style or button change.

- [ ] **Step 1: Write the failing tests** in `GetScriptsPanel.test.tsx`, using the existing stream fakes in that file:
  - `bundled tools that fail call onFailed once` (job stream ends `failed`; `onFailed` called 1 time, `onImported` 0).
  - `a stopped extraction calls onFailed` (`cancelled`).
  - `an extraction that imports does not call onFailed`.
  - `a BGI extraction that fails calls onFailed` (`EngineContext` `bgi`, `autoStart`).
  - `a dump whose import fails calls onFailed, close the game first does not`.
  - `without onFailed, a failed extraction still shows its message` (the existing Settings path; assert the failure text is shown and nothing throws).

- [ ] **Step 2: Run** `cd frontend && npx vitest run src/components/projects/GetScriptsPanel.test.tsx`. Expected: the new tests FAIL.

- [ ] **Step 3: Implement** the prop plumbing and the two call sites.

- [ ] **Step 4: Run** the file, then `npx vitest run src/pages/settings` (Settings → Game unchanged). Expected: PASS.

- [ ] **Step 5: Commit** `git commit -m "feat: tell the caller when a way to get the raw scripts ends without an import"`

---

### Task 5: New project page

**Files:**
- Create: `frontend/src/pages/NewProjectPage.tsx`, `frontend/src/components/projects/StepThread.tsx`, `frontend/src/components/projects/ImportOutcome.tsx`
- Modify: `frontend/src/components/projects/NewProjectFlow.tsx` (becomes the page body: step 1 form, step 2 mount, step 3 state), `frontend/src/App.tsx` (route `/new`), `frontend/src/components/projects/NewProjectFlow.test.tsx`
- Test: `frontend/src/components/projects/NewProjectFlow.test.tsx`, `frontend/src/components/projects/StepThread.test.tsx`

**Interfaces:**
- Consumes: Task 2 (`AppHeader`, `DeleteDialog`), Task 4 (`onFailed`), `ImportPanel` (`onImported`, `onFailed` exist), `getProject`, `getFiles`.
- Produces:
  - `type StepState = 'future' | 'active' | 'done' | 'failed'`
  - `StepThread({ steps }: { steps: { title: string; state: StepState; children: ReactNode }[] })`: an `<ol>`; each `<li>` is a 28px knot (`aria-hidden`; future: `border-2 border-step` muted number; active: `bg-indigo-solid` white number; done: `bg-moss` with lucide `Check`; failed: `border-2 border-crimson bg-surface` and `!`) plus `h2` title (future titles muted, weight 500), body under it; a 2px line in `bg-rule` from each knot to the next, overlaid by a `bg-moss` line whose height goes to 100% when the step is done (`transition-[height] duration-500 motion-reduce:transition-none`). Each `li` carries a visually hidden state word (`Done`, `Current step`, `Failed`, `Not started`) for screen readers.
  - `ImportOutcome({ slug, state, unreadable, onDeleted }: { slug: string; state: 'waiting' | 'imported' | 'failed'; unreadable: string[]; onDeleted: () => void })`: step 3's body. `waiting`: muted `Ready once the raw scripts are imported.`. `imported`: fetches `getProject(slug)` and `getFiles(slug)`, shows `<n> lines` (22px semibold, `progress.total` with `toLocaleString('en-GB')`), `from <m> files`, the unreadable count and list when non-empty, the muted line `Overview shows what to set up before the first run: the text box size, characters and a glossary.`, `Link` `Open project` (primary) to `/p/<slug>/overview` and `Link` `Back to projects` (secondary) to `/`; a fetch error shows `Could not load the project.` in crimson and keeps the Open project link. `failed`: `The project <slug> was created, but it has no lines yet.`, the muted line `Try another way above. You can also leave now and get the raw scripts later in the project's Settings, under Game.`, `Link` `Open project anyway` (secondary) and a `dangerButton` `Delete project…` that opens `DeleteDialog`; `onDeleted` navigates to `/`.
  - `NewProjectFlow` state: `outcome: 'waiting' | 'imported' | 'failed'`; `onImported` sets `imported` (and keeps `summary.unreadable`); `onFailed` sets `failed` only while it is not `imported`. Step 1 is `active` until created, then `done` and folds to one line (title, engine label, game folder, muted). Step 2: `future` before create, then `active`, then `done` on imported or `failed` on failed. Step 3 `future` until imported, then `active`. Step 2 mounts the panels exactly as today (BGI and Yu-ris `GetScriptsPanel autoStart` inside `EngineContext.Provider`; Kirikiri `ImportPanel autoStart`), passing `onFailed`. It never calls `navigate` after an import.
  - Form copy: labels `Title`, `Game folder` (help `The folder with the game's .exe and its archives. Your game files are never changed.`), a `<details>` `More options` holding `Raw scripts folder` (placeholder `Leave empty to get them in the next step`, existing help text) and `Game exe`; buttons `Create project` (primary, submit) and `Cancel` (`Link` to `/`). Create request, validation and error text unchanged.
  - `NewProjectPage(): JSX.Element`: `AppHeader`, `main` max-width 880, breadcrumb (`Link` `Projects` / `New project`, 12px muted), `h1` `New project`, then `NewProjectFlow`. Without host actions, the existing message replaces the thread.
  - `App.tsx`: `<Route path="/new" element={<NewProjectPage />} />` beside `/`.

- [ ] **Step 1: Write the failing tests.**
  - `StepThread.test.tsx`: renders an `ol` with one `li` per step; the done step has the check and the screen-reader word `Done`; the failed step has `Failed`; future titles carry the muted class.
  - `NewProjectFlow.test.tsx`: rename every `create project and import` to `Create project`; change `renderFlow` to route `/new`. Replace the auto-navigate assertions with: `a Kirikiri import shows Open project and does not leave` (after `importProject` resolves, `Open project` links to `/p/sample/overview`, `29,382 lines` and `from 283 files` with `getProject` / `getFiles` mocked; the overview route is not rendered). Add: `a failed Kirikiri import shows the failure step with Delete project…`; `a BGI extraction that fails shows the failure, and a later import shows Open project` (stream fakes as in `GetScriptsPanel.test.tsx`); `unreadable scripts are listed in step 3`; `Delete project… deletes and goes back to the list`; `step 1 folds to the title, engine and folder after create`; keep the LAN and error tests.

- [ ] **Step 2: Run** `cd frontend && npx vitest run src/components/projects/NewProjectFlow.test.tsx src/components/projects/StepThread.test.tsx`. Expected: FAIL.

- [ ] **Step 3: Implement** `StepThread`, `ImportOutcome`, the reshaped `NewProjectFlow`, `NewProjectPage` and the route.

- [ ] **Step 4: Run** the two files, then `npx vitest run`, `npm run build`, `npm run lint`. Expected: PASS; build passes; lint only the three existing warnings.

- [ ] **Step 5: Commit** `git commit -m "feat: new project page with the step thread and an explicit open step"`

---

### Task 6: e2e, docs

**Files:**
- Modify: `frontend/e2e/layout.spec.ts`, `frontend/e2e/smoke.spec.ts`, `frontend/e2e/assistant.spec.ts`, `docs/superpowers/plans/2026-10-23-master-plan.md`, `AGENTS.md`

**Interfaces:**
- Consumes: Tasks 3 and 5.

- [ ] **Step 1: Update the seeds.** In each of the three specs, go to `/new?token=e2e-token` (layout: `/new` after the session post it already does), fill `Title` and `Game folder`, click `Create project`, wait for the `Open project` link, click it, then `expect(page).toHaveURL(/\/p\/<slug>\/overview$/)` as before. Add `{ path: '/new', name: 'new project' }` to `PAGES`. Keep `/` in `PAGES` (asserted at `layout.spec.ts:94`).

- [ ] **Step 2: Run** `cd frontend && npm run e2e`. Expected: PASS, including the `/` and `/new` sweeps at every width in the spec.

- [ ] **Step 3: Docs.** Master plan: add a `U3 Projects home and New project page` section (built 2026-11-03, field check outstanding; check: open the link on the owner's box, search and filter the real list, create a project on an encrypted Kirikiri game and see step 3 for both outcomes, Light and Dark at 896 and 1440 px). `AGENTS.md`: add U3 to "Built, field check outstanding" with the spec path and that check; refresh "Last test counts" with this branch's numbers; in "Architecture → Frontend" note that `/` is `ProjectsPage` and `/new` is `NewProjectPage`.

- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -n auto -q` and `cd frontend && npx vitest run && npm run build && npm run lint`. Expected: backend unchanged and passing; frontend passing. Record both counts in `AGENTS.md`.

- [ ] **Step 5: Commit** `git commit -m "test: e2e seeds use the new project page; docs: U3 built"`
