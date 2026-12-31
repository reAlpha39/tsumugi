# Run pipeline by route: implementation plan

> **For agentic workers:** run it with superpowers:subagent-driven-development, task by task.

**Goal:** Run pipeline opens a popup where the owner picks routes, and the run takes only those.

**Architecture:** One read-only server call counts lines per script. Pure functions on the page group and tick the routes.
The popup sends the `scope.file_ids` the server already takes. What a run selects, sends or accepts does not change.

**Tech stack:** FastAPI, SQLAlchemy, SQLite; React, TypeScript, Tailwind, vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-31-run-by-route-design.md`

## Global constraints

- Tests first. Immutable updates. Functions under 50 lines, files under 800. One commit per task, `<type>: <description>`.
- No name of a real game or its characters in code, tests, commits or docs. Made-up routes: Common, Aki, Haru, Epilogue.
- UI: no gradients, shadows, emoji or all-caps labels; flat cards; Light and Dark; no explainer lines beyond the spec's text.
- UI words, exactly: "Run pipeline", "Whole game", "Ready to run", "Scripts not in a route", "Needs another route first",
  "Needs Aki, Haru", "Finished", "Review accepted lines", "Polish accepted lines", "Run whole game", "Run 1 route",
  "Run 2 routes", "Run", "Routes", "1 other script", "3 other scripts".
- Never call `open_db` on a live project. No change to stage selection, sending or `accept_clean`.

## Review focus

- A number lower than what the run sends (task 1).
- A second press on the Run button while the start is under way: one run (task 4).
- The assistant starts a run while the popup is open: the start is refused and the ticks stay (task 4).
- The popup on a large project: Whole game works before the numbers arrive (task 4).
- 25 routes with long names on a phone (task 5).

### Task 1: count the lines (server)

**Files:** create `backend/app/translation/run_counts.py`; modify `backend/app/api/jobs.py`; test
`backend/tests/translation/test_run_counts.py` and `backend/tests/api/test_jobs_api.py`.

**Produces:**
- `class ScriptCount(TypedDict)`: `id: int`, `left: int`, `review: int`, `polish: int`, `both: int`, `blocks: bool`
- `script_counts(db: Session, project: Project) -> list[ScriptCount]`: every `ScriptFile`, by id, also those with all zeros
- `GET /api/projects/{slug}/pipeline/routes` answers
  `{"routes": project.routes or [], "route_review": bool, "scripts": list[ScriptCount]}`

**Rules (spec, rules 1 to 3):**
- `left` is the number of distinct lines that are one of:
  - `untranslated`, source parses with the project's config (a source with no text counts: Draft accepts it);
  - `drafted`, `qc_status == "clean"`, no flag;
  - `drafted` with a flag or a QC issue, source parses, and a stage takes it: `select_autofix_lines(db, {})`;
    `select_escalate_lines(db, {}, {})` when the `escalate` slot is set, else only those in a script of a route when
    `route_review` is on; and lines without a flag that `needs_review_filter()` takes when the `review` slot is set, or
    `needs_polish_filter()` when the `fluency` slot is set.
- `review` is the number of `accepted` lines "Review accepted lines" adds: has a translation, no flag, `needs_review_filter()`,
  source has text and parses; 0 when the `review` slot is empty. `polish` is the same with `needs_polish_filter()` and the
  `fluency` slot. `both` counts a line that is in either once.
- `blocks` is true when the script has an untranslated line that parses and none of its live (not `ORPHANED`) lines has a
  translation.
- Candidates come from SQL with only the columns needed. A `needs_*` filter is not repeated per output column
  (`tests/test_overview.py` records the slowdown). Reuse `_parses` and `blank_source`.

- [x] Write the failing tests: each kind above with one line that counts and one that does not; Triage lines Auto-fix kept and
  Escalate answered do not count; Escalate off with Read-through on counts a flagged line in a route and not one outside;
  orphaned lines count nowhere and do not lift or set `blocks`; a copy of a repeated scene counts as left, and an accepted
  copy counts for both options; both options count a line once.
- [x] Write the comparison test: on one mixed project without repeated scenes, the ids Draft (`select_lines`), Auto-fix, Review,
  Fluency and Escalate select, plus the clean drafts, give the same number per script as `left`; and with `review_accepted`
  and `fluency_accepted` on, as `left + both`.
- [x] Write the API test: the shape above, a project without routes, and 401 without a session as other routes have it.
- [x] Implement, run `.venv/bin/python -m pytest tests/translation/test_run_counts.py tests/api/test_jobs_api.py`, then all
  backend tests with `-n auto`.
- [x] Time `script_counts` on a made-up database of 90,000 lines in 600 scripts, once all drafted and once all accepted, in a
  temporary folder, not as a committed test. Report both. Over 2 seconds: report DONE_WITH_CONCERNS.
- [x] Commit `feat: count the lines a run has work for, per script`.

### Task 2: name the routes of a run (server)

**Files:** modify `backend/app/routes.py`, `backend/app/api/jobs.py`; test `backend/tests/test_routes.py`,
`backend/tests/api/test_jobs_api.py`.

**Produces:** `scope_names(routes: list[dict], file_ids: list[int] | None, script_ids: set[int]) -> list[str] | None` in
`app/routes.py`, stored by `_start` as `summary["scope_names"]` for a pipeline run, left out of the summary when it is None.

**Rules (spec, rule 5):** None without routes. `["Whole game"]` when `file_ids` is None. Else, in the order of `routes`, each route
that has scripts and all of them in the scope; then "Scripts not in a route" when the project has such scripts and all are in the
scope; then what is left over as "1 other script" or "3 other scripts". `script_ids` is every script of the project; an id
outside it is ignored.

- [x] Write the failing tests: every case above, one script of a route, and both rests together.
- [x] Write the failing API tests: a started run has the names with Read-through on and off; they stay after Stop and Continue, and
  after the route is renamed.
- [x] Implement, run both test files, then all backend tests.
- [x] Commit `feat: a run remembers the names of its routes`.

### Task 3: group and tick (page, no screen yet)

**Files:** create `frontend/src/components/run/runRoutes.ts` and `runRoutes.test.ts`; modify `frontend/src/types.ts`,
`frontend/src/services/api.ts` (and `api.test.ts`), `frontend/src/components/routes/routesDraft.ts`.

**Consumes:** the answer of task 1. `makeDraft` and `above` from `routesDraft.ts`; loosen the `files` parameter of `makeDraft` to
`{ id: number }[]`.

**Produces:**
- types: `ScriptCount { id, left, review, polish, both: number; blocks: boolean }`,
  `RunRoutes { routes: StoryRoute[]; route_review: boolean; scripts: ScriptCount[] }`
- `getRunRoutes(slug: string): Promise<RunRoutes>`
- `OTHER = -1`, the key of "Scripts not in a route"; a route's key is its index in `routes`
- `RunOptions { review: boolean; polish: boolean }`
- `RunRow { key: number; name: string; lines: number; needs: { key: number; name: string }[] }`
- `RunRows { ready: RunRow[]; waiting: RunRow[]; finished: RunRow[]; total: number }`
- `runRows(answer: RunRoutes, options: RunOptions): RunRows`
- `tick(rows: RunRows, ticked: ReadonlySet<number>, key: number): Set<number>` and `untick(...)`, same parameters
- `keepOpen(rows: RunRows, ticked: ReadonlySet<number>): Set<number>` drops ticks of rows that have no box
- `scopeOf(answer: RunRoutes, ticked: ReadonlySet<number>, whole: boolean): RunScope`

**Rules (spec, The popup and rules 2 to 4):** `lines` is `left` plus `review`, `polish` or `both` for the options that are on,
summed over the scripts. A row with 0 lines is finished; OTHER with 0 lines is left out. A route without scripts is left out.
`needs` lists every route read before (`above`) with a script that `blocks`, in the order of `routes`, and is empty with
`route_review` off. Rows keep the order of `routes`; OTHER is last in `ready`. `tick` adds the key and its `needs`. `untick`
removes the key and every row that needs it, and leaves what the row itself needs. `scopeOf` with `whole` is `{}`; else
`file_ids` holds all scripts of the ticked routes, and for OTHER the scripts in no route, ascending.

- [x] Write the failing tests: a chain Common, Aki, Epilogue with Common blocking, and with Common finished; a finished route in the
  middle of a chain whose first route blocks; Read-through off; each option and both; an option turned off with `keepOpen`; a
  route without scripts; OTHER with and without lines; `scopeOf` for each case.
- [x] Implement, run `npx vitest run src/components/run/runRoutes.test.ts src/components/routes src/services`, `npm run lint`,
  `npx tsc -b`.
- [x] Commit `feat: group the routes a run can take`.

### Task 4: the popup

**Files:** create `frontend/src/components/run/RunDialog.tsx` and `RunDialog.test.tsx`; modify `common/FormDialog.tsx`,
`run/RunHeader.tsx`, `run/RunSidebar.tsx`, `run/useRunStream.ts`, `pages/RunPage.tsx`, and their tests.

**Consumes:** everything task 3 produces; `job.summary.scope_names` of task 2.

**Produces:**
- `FormDialog` props `narrow?: boolean` (at most 480 px wide from 721 px on) and `strip?: ReactNode` (between the body and the
  footer, outside what scrolls). Without them it looks as before.
- `RunDialog({ slug, reviewReady, fluencyReady, busy, onRun, onClose })`, with
  `onRun(scope: RunScope, options: { review_accepted: boolean; fluency_accepted: boolean })`
- `RunHeader` takes `slug`, and `onStart(scope, options)`; `useRunStream.start(scope, options)`

**Rules (spec, The popup):**
- Run pipeline opens the dialog; the ⋯ menu leaves the header. Resume, Pause and Stop stay.
- `getRunRoutes` is read when the dialog opens, with `WaitBars` below the Whole game row while it loads. Whole game has the focus,
  is there from the start without a number, and can start a run before the answer comes. When the read fails, the dialog says
  "Could not count the lines." and Whole game still works.
- Whole game ticks every box and is ticked when every box is; with no box at all it holds its own tick. Turning an option on while
  Whole game is ticked keeps it ticked. Without routes in the answer it starts ticked and there are no groups.
- An option shows when its runner is set, and is disabled when the answer holds no line for it. Both go off when the dialog closes.
- The left of the footer shows the lines ticked. The Run button is off while nothing is ticked or a start is under way.
- The dialog is never dirty. A refused start shows its toast through the messages `RunHeader` has and keeps dialog and ticks.
- `RunSidebar` shows a first row "Routes" with the names joined by ", " when `summary.scope_names` is a list of strings.

- [x] Write the failing tests for each rule, two presses on Run giving one start, and a 409 "a run is already active".
- [x] Move the option tests of `RunHeader.test.tsx` and `RunPage.test.tsx` to the dialog; do not drop a case that still holds.
- [x] Implement. Remove what only the ⋯ menu of this header used, if nothing else uses it.
- [x] Run all of vitest, lint and `npm run build`.
- [x] Commit `feat: Run pipeline asks which routes to run`.

### Task 5: browser tests

**Files:** modify `frontend/e2e/smoke.spec.ts`, `frontend/e2e/layout.spec.ts`.

- [x] `smoke.spec.ts`: Run pipeline, then "Run whole game" in the dialog.
- [x] `layout.spec.ts`: replace "the accepted-lines menu fits the Pipeline header" with a test of the dialog at 360, 896 and 1440 px in
  both themes, with a mocked answer of 25 routes with long names (each group filled) and both runners set: the list scrolls, the
  options and buttons stay in view, nothing scrolls sideways, `sweep(page)` is clean; and the header with Resume beside Run
  pipeline still fits.
- [x] Run `npm run e2e`. Save screenshots of the dialog at 390, 896 and 1440 px in both themes to the plan's workspace.
- [x] Commit `test: the run popup in the browser`.

## After the tasks

Whole-branch review, then one docs commit (status log, architecture, known limits, open field check, test counts), then a merge
to local `main`. Push and deploy only when the owner says so.
