# UI redesign U1e2: The Logs page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Logs page (`/p/:slug/logs`, a nav item between Patch and Settings) lists every past run of the project with status chips and counts, and shows the selected run as a snapshot: a summary strip, a Decisions | Failures | Verbose switch, a Failures view that ties each failed or recovered chunk to its retries, a "no longer kept" fallback for runs whose events are gone, Refresh and Copy log.

**Architecture:** Frontend only; it builds on the U1e1 backend (`GET /jobs`, `runner` on `job_out`, `chunk_index` on chunk events, `summary.trimmed`). Pure helpers (`logs/format.ts`, `logs/filters.ts`, `logs/failures.ts`, `logs/logText.ts`) hold every decision that can be tested without a DOM. Two hooks (`useRunList`, `useRunDetail`) read the API with a stale-reply guard and keep what is on screen while they reload. `RunList` is built like the Needs you queue card (chips, rows, footer, a `ScrollRegion`); `RunDetail` is a `Card` with a fixed strip and bar and one `ScrollRegion` of entries. `ActivityLog`'s event row is moved out unchanged into `EventRow` so Decisions and Verbose look exactly like the Live log.

**Tech Stack:** React 19, TypeScript, Tailwind 4 with the U1a tokens, react-router 8.5, lucide-react, Vitest, Testing Library, Playwright. No new dependency, no backend change.

**Spec:** `docs/superpowers/specs/2026-10-25-ui-redesign-design.md`, section 2.8 (Logs), the nav in 2.2, section 6 (the Logs tests) and section 7 (done when); it wins over the mock `docs/superpowers/specs/2026-10-25-ui-redesign-mock.html` (screen 6, CSS blocks `/* logs */`, `/* logs: separate scrolls */`, `.fc`, `.qi`). The API this plan reads is pinned by the last section of `docs/superpowers/plans/2026-10-25-ui-redesign-u1e1-logs-backend.md` ("Hand-off to U1e2"). This is the second half of part U1e; U1e1 is merged first.

## Global Constraints

- Built on U1a, U1b, U1d and U1e1, all merged. Public pieces only: U1a tokens (`bg-paper`, `bg-surface`, `bg-input`, `text-ink`, `text-muted`, `border-rule`, `text-indigo`, `bg-indigo-solid`, `bg-indigo-tint`, `border-indigo-line`, `text-moss`, `text-moss-ink`, `bg-moss-tint`, `text-ochre-ink`, `bg-ochre-tint`, `text-crimson`, `bg-crimson-tint`, `bg-bad-bg`, `border-bad-line`, `bg-bad-why`, `bg-need-bg`, `border-need-line`, `bg-need-why`), radii `rounded-control` 6px, `rounded-card` 10px, `rounded-window` 8px, and `Card` (`{ as?: 'div' | 'section' | 'aside'; className?; children } & HTMLAttributes<HTMLElement>`), `Pill` (`{ tone?: PillTone; icon?; className?; children }`, `PillTone = 'neutral' | 'indigo' | 'moss' | 'ochre' | 'crimson'`), `ScrollRegion` (`{ label: string; className?; children; onScroll?; innerRef? }`, `role="region"`, `tabIndex={0}`, `min-h-0 overflow-y-auto`; the parent gives it its height) in `components/common/`; U1d's `FilterChips` (`{ chips: Chip[]; active: string; onChange: (key: string) => void; label: string }`, `Chip { key: string; label: string; count: number }`, it renders every chip it is given); U1b's `ActivityLog`, `RunHeader` and `RunSidebar`, which keep `Row`, `formatElapsed` and `compact` (Task 1 moves them). Read each file you edit as it stands.
- Routes and nav: the page is `/p/:slug/logs`; the nav item is `Logs` with the lucide `Clock` icon between Patch and Settings.
- Spec 2.8, verbatim where it fixes a value: "Chips with counts: All, Finished, Had failures, Stopped, Failed. They map from the job status: `done` is Finished, `done_with_errors` is Had failures, `cancelled` is Stopped, `failed` is Failed. A queued, running or paused job shows a Running or Paused pill and is in All only." All five chips are always shown, with counts, even at 0. The run list is a 380px card, "filter chips at the top, rows, 'n runs' at the bottom, the list scrolling on its own". Row: "a status pill (for Had failures, 'n chunks failed', n from the job's log), the start date and time on the right, a title and a summary line (stage, scope, lines, accepted, duration)"; the title is "Draft, 1 file" style; the selected row has the tint and the bar; the default selection is the newest run. Detail: "a fixed summary strip (Started, Runner, Lines, Failed chunks in crimson when above 0, Average reply), a fixed bar with the view switch Decisions | Failures | Verbose, the count 'n of m chunks' and Copy log, then the entries, which scroll. The default view is Failures when the run had failures, else Decisions." "A snapshot, not live": loaded when a run is selected, with a Refresh button; the Run page is the live view.
- Failures: "A *failed* chunk is an entry of the job's saved log (`Job.log`, what 'n chunks failed' counts). A *recovered* chunk is one the failure ladder rescued: it has retry or split events, and it is not in the saved log; it gets an ochre 'Recovered' pill and is not counted as failed. ... tied by `chunk_index` when an event has one, else by overlapping `line_ids`." When a run's events are gone: "Failures lists only the saved-log entries (the error text and the line ids), Decisions and Verbose show 'Details of this run are no longer kept', and figures that come from events (Average reply, tokens) show 'n/a'."
- U1e1 facts this plan relies on: `chunk_index` is 1-based and shared by the parts of a split chunk; a recovered chunk has `retry` events with non-empty `line_ids` and no log entry; the runner's own retries are `retry` events with empty `line_ids`; run-level failures (`line_ids: []`, "server restarted", "Internal error") are log entries too and are counted by `failed_chunks`; a run pruned before U1e1 has no events at all and no saved figures; `summary.trimmed` means its `chunk_sent`, `context` and `reply` events were pruned and every other event is kept.
- Look (spec 2.1): IBM Plex Sans, sentence case, no all-caps, no shadows, no gradients, no emoji, 1px `rule` borders, Lucide icons. Monospace only in tag chips, the message window and history ids. Colours only through token utilities, never a hex. A solid indigo fill is `bg-indigo-solid`, never `bg-indigo`; ochre text is `text-ochre-ink`, never `text-ochre`; text on `moss-tint` is `moss-ink`. Every text and background pair is at least 4.5:1 in both themes (use the token pairs of spec 2.1).
- "A two-column area inside a card stacks to one column under a 560px container width" (spec 2.1): the detail card is an `@container` and its summary strip is 3 columns below 560px and 5 from 560px up. The page itself does not scroll; the run list and the entries scroll in their own `ScrollRegion`s, which a reload, a refresh or a selection change never remounts.
- The owner opens the app over LAN `http`, where `navigator.clipboard` is undefined: Copy log uses it when present and falls back to a hidden textarea and `document.execCommand('copy')`, and says so when the copy fails.
- Every subagent runs on sonnet (owner rule, 2026-10-23). No new dependency. Tests first (RED, GREEN, refactor); every new branch has a passing and a failing test. Immutable updates, small files, errors handled explicitly. Commit messages `<type>: <description>`. Do not commit `tools/VNTextPatch/names.xml`. Do not push; ask the owner first.
- Commands: `cd frontend && npm test`, `npm run lint`, `npm run build`, `npm run e2e`. A pill is found in tests with `screen.getByText(label).closest('.rounded-full')`, and its tone is a class on that element (neutral `bg-paper`, indigo `bg-indigo-tint`, moss `bg-moss-tint`, ochre `bg-ochre-tint`, crimson `bg-crimson-tint`). In tests that print dates, call `freezeNow()` (Task 1) and build ISO strings with `localIso(...)`, so no test depends on the machine's time zone or on today's date.

## Review Focus

Failure modes the spec implies but its test list does not name, most likely first. Each has its test in the task named.

1. Clicking through runs quickly, or pressing Refresh twice: a slow reply for the earlier read must not replace the run on screen, and run 3 of one project must never show under run 3 of another (Tasks 4, 7, 8).
2. A run whose events are gone (pruned before U1e1) or trimmed: no crash, the saved-log failures still listed, "n/a" figures, the "no longer kept" notice, and a run that is still queued with no events yet is not told its details are gone (Tasks 3 and 7).
3. A run-level log entry with empty `line_ids` ("server restarted"): shown as a run-level failure, never matched to every retry event because an empty list "overlaps" nothing, and never "a chunk of 0 lines" (Tasks 3 and 7).
4. The list route fails, the project has no runs, or a chip hides the selected run: an error with Try again, an empty state, and the first run of the chip selected; the rest of the app keeps working (Tasks 5 and 8).
5. Copy log on LAN `http`: no `navigator.clipboard`, `writeText` rejecting, `execCommand` returning false or missing: always a visible "Could not copy the log." and never an uncaught error; focus returns to the button (Tasks 6 and 7).
6. A failed chunk of 107 lines: its line ids are cut to the first 8 and "and 99 more", and a 5,000-event Verbose view renders (Tasks 3 and 7).

## File structure

- Create `frontend/src/components/run/figures.ts` (`compact`, `formatElapsed`, `formatTime`, moved) and `EventRow.tsx` (the event row, moved) with their tests.
- Create `frontend/src/components/common/copyText.ts` and its test.
- Create `frontend/src/components/logs/`: `format.ts`, `filters.ts`, `failures.ts`, `logText.ts`, `useRunList.ts`, `useRunDetail.ts`, `RunList.tsx`, `FailureCard.tsx`, `RunDetail.tsx`, each with a `.test` file.
- Create `frontend/src/pages/LogsPage.tsx` and `LogsPage.test.tsx`; `frontend/src/test/clock.ts` and `frontend/src/test/deferred.ts`.
- Modify `types.ts`, `services/api.ts` (+ `api.test.ts`), `test/factories.ts`, `components/run/ActivityLog.tsx`, `RunHeader.tsx`, `RunSidebar.tsx`, `useRunStream.ts`, `components/layout/NavRail.tsx` (+ test), `App.tsx`, `frontend/e2e/smoke.spec.ts`.
- Docs in the last task: the spec, the master plan, `AGENTS.md`.

---

### Task 1: Types, `listJobs`, the moved pieces and the test helpers

**Files:**
- Create: `frontend/src/components/run/figures.ts`, `figures.test.ts`, `EventRow.tsx`, `EventRow.test.tsx`, `frontend/src/test/clock.ts`, `frontend/src/test/deferred.ts`
- Modify: `frontend/src/types.ts`, `services/api.ts`, `services/api.test.ts`, `test/factories.ts`, `components/run/ActivityLog.tsx`, `components/run/RunHeader.tsx`, `components/run/RunSidebar.tsx`, `components/run/useRunStream.ts`

**Interfaces:**
- Produces in `types.ts`: `export interface JobRunner { name?: string; model?: string }`; `runner: JobRunner` on `JobOut`; `export interface RunListItem { id: number; stage: string; status: JobStatus; created_at: string; started_at: string | null; finished_at: string | null; runner: string | null; files: number; lines: number; failed_chunks: number; accepted: number | null }`; `export interface RunListPage { items: RunListItem[]; total: number }`.
- Produces in `api.ts`: ``export const listJobs = (slug: string, params: { limit?: number; offset?: number } = {}) => request<RunListPage>('GET', `${base(slug)}/jobs${query({ ...params })}`)``.
- Produces in `factories.ts`: `job()` gets `runner: {}`; `export function runItem(overrides: Partial<RunListItem> = {}): RunListItem`, defaults `{ id: 1, stage: 'draft', status: 'done', created_at: '2026-10-22T00:00:00Z', started_at: '2026-10-22T00:00:01Z', finished_at: '2026-10-22T00:00:26Z', runner: 'agy-gemini', files: 1, lines: 16, failed_chunks: 0, accepted: 16 }`.
- Produces `test/clock.ts`: `freezeNow(at: Date = new Date(2026, 9, 26, 9, 0)): void` (`vi.useFakeTimers({ toFake: ['Date'] })` then `vi.setSystemTime(at)`; tests call `vi.useRealTimers()` in `afterEach`) and `localIso(month: number, day: number, hour = 0, minute = 0, second = 0): string` (year 2026, month 0-based, `new Date(2026, month, day, hour, minute, second).toISOString()`). Produces `test/deferred.ts`: `deferred<T>(): { promise: Promise<T>; resolve: (value: T) => void; reject: (error: unknown) => void }` (if a `deferred` helper already exists in `src/test/`, use it and skip this file).
- Produces `components/run/figures.ts`: `compact(n: number): string`, `formatElapsed(ms: number): string`, `formatTime(iso: string): string` (24-hour `HH:mm:ss`, `en-GB`, from one module-level `Intl.DateTimeFormat`; keep the comment about building one per row costing ten times more).
- Produces `components/run/EventRow.tsx`: `export type LogView = 'decisions' | 'verbose'` and `export const EventRow = memo(function EventRow(props: { event: EventOut; view: LogView }): JSX.Element)`, a `li`.
- Produces in `useRunStream.ts`: `fullLog` becomes `export async function fullLog(slug: string, id: number): Promise<EventOut[]>` (add `export`, nothing else changes).

- [ ] **Step 1: Write the failing tests.**
  - `figures.test.ts`: `compact(999)` is `999`, `compact(1500)` `1.5k`, `compact(1000)` `1k`, `compact(1_200_000)` `1.2M`. `formatElapsed(0)` `0 s`, `(25_000)` `25 s`, `(59_999)` `59 s`, `(60_000)` `1 min 0 s`, `(65_000)` `1 min 5 s`, `(3_599_000)` `59 min 59 s`, `(5_040_000)` `1 h 24 min`, `(-5)` `0 s`. `formatTime(localIso(9, 22, 6, 5, 9))` is `06:05:09`.
  - `EventRow.test.tsx` (render inside an `ol`; `ev()` from factories): shows `formatTime(created_at)`, the stage label (`Draft`, `QC` for stage `qc`) and the message; a `failed` event's message has class `text-crimson`; a decision event with `data.note` shows the note in both views, a non-decision event with a note shows none; `data.detail` of a `failed` event shows in `verbose` and not in `decisions`; `detail` on a `retry` event shows in neither.
  - `api.test.ts`: `listJobs('s', { limit: 500, offset: 0 })` fetches `/api/projects/s/jobs?limit=500&offset=0` (zero is kept); `listJobs('s')` fetches `/api/projects/s/jobs`.
  - Unchanged and still passing, as the guard of the moves: `ActivityLog.test.tsx` (including "appending an event renders only the new row, times as HH:mm:ss"), `RunHeader.test.tsx`, any `RunSidebar` test, `useRunStream.test.ts`.
- [ ] **Step 2: Run them to verify they fail**

Run: `cd frontend && npx vitest run src/components/run/figures.test.ts src/components/run/EventRow.test.tsx src/services/api.test.ts`
Expected: FAIL (modules not found, `listJobs` not exported).

- [ ] **Step 3: Implement.** Add the types, `listJobs`, `runItem`, `runner: {}` in `job()`, the two test helpers and the `fullLog` export. Create `figures.ts` by cutting `formatElapsed` out of `RunHeader.tsx`, `compact` out of `RunSidebar.tsx` and the `TIME` formatter out of `ActivityLog.tsx`, and import them back (`RunHeader` and `RunSidebar` import from `./figures`). Create `EventRow.tsx` by cutting `MESSAGE_TEXT`, `Note`, `Detail`, the memoized `Row` and the `LogView` type out of `ActivityLog.tsx`: rename `Row` to `EventRow` and replace `TIME.format(new Date(event.created_at))` with `formatTime(event.created_at)`; `ActivityLog.tsx` imports `EventRow` and `type LogView` and re-exports `export type { LogView }` (so `RunPage`'s import keeps working). Do not change any class, copy or behaviour: this is a move.
- [ ] **Step 4: Run to verify they pass, with everything that touches the moved code**

Run: `cd frontend && npx vitest run src/components/run src/services src/pages && npm run lint && npm run build`
Expected: PASS (the build proves nothing else read the removed locals).

- [ ] **Step 5: Commit**

```bash
git add frontend/src
git commit -m "refactor: move the event row and run figures out of the Run components; add listJobs and the run list types"
```

---

### Task 2: Display strings and filters

**Files:**
- Create: `frontend/src/components/logs/format.ts`, `format.test.ts`, `filters.ts`, `filters.test.ts`

**Interfaces:**
- Consumes: `RunListItem`, `JobOut`, `JobStats`, `JobStatus` (`types.ts`); `formatElapsed`, `compact` (`run/figures`); `stageOf` (`run/stages`); `PillTone` (`common/Pill`); `Chip` (`common/FilterChips`).
- Produces in `format.ts`:
  - `export type LogsView = 'decisions' | 'failures' | 'verbose'`.
  - `export const startedOf = (run: { started_at: string | null; created_at: string }): string` (`started_at ?? created_at`).
  - `export function formatStarted(iso: string, now: Date = new Date()): string`: `Today HH:mm` when the local date equals `now`'s, else `D Mon HH:mm` (`24 Oct 12:38`; day numeric and month short from `Intl.DateTimeFormat('en-GB')`), with the year inserted when it differs from `now`'s (`24 Oct 2025 12:38`); the time is 24-hour (`hourCycle: 'h23'`, so midnight is `00:05`).
  - `export function runTitle(run: Pick<RunListItem, 'stage' | 'files'>): string`: `${stageOf(stage).label}, ${files} file(s)`, just the stage label when `files` is 0.
  - `export function runSummary(run: RunListItem): string`: parts joined with `, `: `${lines.toLocaleString('en-US')} line(s)`, `${accepted.toLocaleString('en-US')} accepted` only when `accepted !== null`, and `formatElapsed(finished - startedOf)` only when `finished_at !== null`.
  - `export interface RunPill { tone: PillTone; label: string }` and `export function runPill(run: Pick<RunListItem, 'status' | 'finished_at' | 'failed_chunks'>): RunPill`: `queued` and `running` indigo `Running`; `paused` ochre `Paused`; `done` moss `Finished`; `done_with_errors` ochre `${n} chunks failed` (`1 chunk failed`; `Had failures` when `n` is 0); `cancelled` neutral `Stopped` (`Stopping` while `finished_at` is null); `failed` crimson `Failed`.
  - `export const replyText = (ms: number | null): string` (`n/a` for null; `+(ms / 1000).toFixed(1)` and ` s`: `54 s`, `5.3 s`); `export const tokensText = (stats: Pick<JobStats, 'tokens_in' | 'tokens_out'>): string` (`1.2M in, 88k out` with `compact`; `n/a` when either is null); `export const linesOf = (job: JobOut): number` (sum of `job.files[].total`); `export const isTrimmed = (job: JobOut): boolean` (`job.summary.trimmed === true`).
- Produces in `filters.ts`: `export type RunFilter = 'all' | 'done' | 'done_with_errors' | 'cancelled' | 'failed'`; `export const RUN_FILTERS: { key: RunFilter; label: string }[]` in the order All, Finished, Had failures, Stopped, Failed (labels exactly these); `export function runChips(runs: RunListItem[]): Chip[]` (all five, same order, `count` of runs with that status, `all` counts every run, queued, running and paused included); `export function filterRuns(runs: RunListItem[], filter: RunFilter): RunListItem[]`; `export function pickRun(visible: RunListItem[], picked: number | null): number | null` (`picked` when a visible run has that id, else the first visible id, else null).

- [ ] **Step 1: Write the failing tests** (`freezeNow()` first, so now is 26 Oct 2026 09:00 local; `afterEach(() => vi.useRealTimers())`).
  - `formatStarted`: `localIso(9, 26, 6, 44)` gives `Today 06:44`; `localIso(9, 25, 6, 12)` `25 Oct 06:12`; `new Date(2025, 9, 24, 12, 38).toISOString()` `24 Oct 2025 12:38`; `localIso(9, 24, 0, 5)` `24 Oct 00:05` (24-hour, zero padded).
  - `runTitle`: `Draft, 1 file`, `Draft, 30 files`, `Draft` for 0 files, `QC, 2 files` for stage `qc`.
  - `runSummary` (`runItem`): the defaults give `16 lines, 16 accepted, 25 s`; `lines: 1` `1 line, 16 accepted, 25 s`; `lines: 3556, accepted: 3359` `3,556 lines, 3,359 accepted, 25 s`; `accepted: null` drops the accepted part; `finished_at: null` drops the duration; `started_at: null` measures from `created_at`.
  - `runPill`: a `test.each` of the seven statuses with their tone and label, plus `done_with_errors` with 1, 3 and 0 failed chunks (`1 chunk failed`, `3 chunks failed`, `Had failures`) and `cancelled` with `finished_at: null` (`Stopping`).
  - `replyText(null)` `n/a`, `(54_000)` `54 s`, `(5_300)` `5.3 s`, `(0)` `0 s`; `tokensText` `{1_200_000, 88_000}` `1.2M in, 88k out`, either null `n/a`; `linesOf(job({ files: [a 10, b 5] }))` 15 and `0` for no files; `isTrimmed` true only for `summary.trimmed === true` (`'yes'` and a missing key are false).
  - `filters.test.ts`: for runs `[running 5, done 4, done 3, done_with_errors 2, failed 1]`, `runChips` is `All 5, Finished 2, Had failures 1, Stopped 0, Failed 1` with keys `all`, `done`, `done_with_errors`, `cancelled`, `failed`; an empty list gives the same five chips with count 0; a `queued`, `running` and `paused` run count only under All. `filterRuns` returns the matching statuses and, for `all`, every run in the given order. `pickRun`: a listed id wins, an id not in the list gives the first id, an empty list and `null` give `null`.
- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/logs`
Expected: FAIL (modules not found).

- [ ] **Step 3: Implement** both files to the signatures above.
- [ ] **Step 4: Run to verify they pass, then lint**

Run: `cd frontend && npx vitest run src/components/logs && npm run lint`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/logs
git commit -m "feat: display strings and status filters for the Logs page"
```

---

### Task 3: `buildFailures`

**Files:**
- Create: `frontend/src/components/logs/failures.ts`, `failures.test.ts`

**Interfaces:**
- Consumes: `EventOut`, `JobLogEntry` (`types.ts`).
- Produces: `export type FailureKind = 'failed' | 'run' | 'recovered'`; `export interface FailureEntry { key: string; kind: FailureKind; chunk: number | null; file: string | null; lineIds: number[]; error: string | null; detail: string | null; at: string | null; steps: EventOut[] }`; `export function buildFailures(log: JobLogEntry[], events: EventOut[]): FailureEntry[]`; `export function lineIdsText(ids: number[], max = 8): string`.
- Rules of `buildFailures`:
  1. One entry per log entry, in log order. `kind` is `run` when its `line_ids` is empty, else `failed`. `key` is `failed-${logIndex}`; `error` is the entry's `error`.
  2. Pairing: an entry's `failed` event is the first unused event of kind `failed` whose `line_ids` equal the entry's (same length, same order) and whose `data.note` **or** `message` equals the entry's `error` (the run-level "Run stopped:" entry is written with a `note` that lacks the prefix, `pipeline.py:530-532`, and a `message` equal to the error; each event is used once, so two identical entries pair with two events). A `failed` event no entry pairs with is ignored (the saved log is the truth). The pair gives `at` (the event's `created_at`), `detail` (`data.detail` when a string) and `chunk` (`data.chunk_index` when a number); an entry with no pair has `at`, `detail`, `chunk` and `file` null and no steps.
  3. `file` is `data.file` of the `chunk_sent` event with the same `data.chunk_index`, when `chunk` is known and that event is still kept.
  4. `steps` of a failed or run entry, oldest first by event id: when `chunk` is known, every `retry` event with that `data.chunk_index` (the runner's own retries with empty `line_ids` and the ladder's steps); when `chunk` is null, every `retry` event whose non-empty `line_ids` share an id with the entry's. An empty `line_ids` overlaps nothing, so a run-level entry has no steps. A chunk with two log entries lists the chunk's retries under both.
  5. A retry event no failed or run entry claimed, with non-empty `line_ids`, belongs to a recovered chunk. Recovered events group by `data.chunk_index` when they have one; else an event joins the first existing group whose line ids it overlaps, or starts a new group. A recovered entry is `kind: 'recovered'`, `error` null, `detail` null, `lineIds` the ascending union of its events' line ids, `chunk` its `chunk_index` (else null), `file` as in rule 3, `at` the first step's `created_at`, `key` `recovered-${first step id}`, and `steps` its events plus, when it has a `chunk_index`, that chunk's runner retries (empty `line_ids`), oldest first. Runner retries alone (empty `line_ids`, no ladder step) make no entry.
  6. Entries are ordered by the id of their `failed` event (a failed or run entry) or of their first step (a recovered one); entries with no event keep log order and come last.
- `lineIdsText(ids, max)`: `#4, #5`; more than `max` ids are cut to the first `max` and end with ` and ${rest} more` (`#1, #2, #3, #4, #5, #6, #7, #8 and 99 more` for 107); `[]` gives `''`.

- [ ] **Step 1: Write the failing tests.** Helpers: `const e = (id: number, kind: string, o: Partial<EventOut> = {}) => ev({ id, kind, created_at: localIso(9, 24, 12, id), ...o })`; `entry = (line_ids: number[], error: string) => ({ line_ids, error })`.
  - `ties a failed chunk to its retries by chunk_index`: log `[entry([5, 6], 'Runner error: HTTP 500')]`; events `e(1,'chunk_sent',{data:{chunk_index:3,file:'a.ks'}})`, `e(2,'retry',{line_ids:[],data:{chunk_index:3}})`, `e(3,'retry',{line_ids:[5,6],data:{chunk_index:3}})`, `e(4,'failed',{line_ids:[5,6],message:'Lines #5, #6 failed: Runner error: HTTP 500',data:{chunk_index:3,note:'Runner error: HTTP 500',detail:'agy said no'}})`, `e(5,'retry',{line_ids:[9],data:{chunk_index:4}})`. Result has two entries: the first `kind 'failed'`, `chunk 3`, `file 'a.ks'`, `lineIds [5, 6]`, `error 'Runner error: HTTP 500'`, `detail 'agy said no'`, `at` the failed event's time, `steps` ids `[2, 3]`; the second `kind 'recovered'` for chunk 4.
  - `without a chunk_index it falls back to overlapping line ids`: the same events without `chunk_index` anywhere: the failed entry has `chunk` null, `file` null, and `steps` ids `[3]` only (the runner retry with no line ids and no index is not attached); event 5 (`line_ids [9]`) is a recovered entry with `chunk` null.
  - `an empty line_ids overlaps nothing` (Review Focus 3): log `[entry([], 'Internal error: boom')]` with a `failed` event (`line_ids: []`, `message: 'Run failed: Internal error: boom'`, `data: {note: 'Internal error: boom'}`) and a ladder retry (`line_ids: [1, 2]`, no index): the entry is `kind 'run'`, `steps: []`, `lineIds: []`, `at` set, and the retry is a recovered entry.
  - `a run-level entry pairs by the event message too`: log `[entry([], 'Run stopped: agy kept failing')]`, `failed` event with `message: 'Run stopped: agy kept failing'` and `data.note: 'agy kept failing'`: its `at` is that event's time.
  - `a recovered chunk is the ladder's steps and is not a failure`: no log; `retry` events `(line_ids [1,2,3], chunk 7)`, `(line_ids [1,2], chunk 7)`, and `(line_ids [], chunk 7)` give one entry `kind 'recovered'`, `chunk 7`, `lineIds [1, 2, 3]`, `error null`, `steps` all three in id order, `at` the first one's time.
  - `runner retries alone are not a recovered chunk`: only `retry` events with empty `line_ids` (indexed): `[]`.
  - `events with no chunk_index group by overlap`: two recovered chunks without `chunk_index` (line ids `[1,2,3]`, `[1,2]`, and `[10,11]`): two entries, `lineIds [1,2,3]` and `[10,11]`.
  - `a run pruned before the change lists its saved log` (Review Focus 2): log `[entry([4, 5], 'No reply within 600 s.'), entry([], 'Run stopped: x')]`, no events: two entries in log order, kinds `failed` and `run`, `at`, `file`, `chunk`, `detail` null, `steps []`.
  - `a failed event with no log entry is not a failure`: events with a `failed` event and an empty log give `[]`.
  - `two entries with the same lines and error pair with two events`: two equal log entries, `failed` events 4 and 8: the entries' `at` are the two times in order.
  - `a chunk with two failures shows the chunk's retries under both`: two log entries `([1,2], 'x')`, `([3,4], 'y')`, failed events both `chunk_index 5`, one retry of chunk 5: both entries have that retry as a step and there is no recovered entry.
  - `entries are ordered by their events, saved-log-only ones last`: a recovered chunk whose step has id 2, a failed entry whose event has id 6, a third failed entry with no event: order recovered, failed, saved-only.
  - `lineIdsText`: `[4, 5]` gives `#4, #5`; 107 ids give `#1, #2, #3, #4, #5, #6, #7, #8 and 99 more`; exactly 8 ids give no `and`; `[]` gives `''`; `lineIdsText([1, 2, 3], 2)` gives `#1, #2 and 1 more`.
- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/logs/failures.test.ts`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement** `buildFailures` and `lineIdsText` as specified. Pure functions, no mutation of the arguments.
- [ ] **Step 4: Run to verify they pass**

Run: `cd frontend && npx vitest run src/components/logs`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/logs
git commit -m "feat: buildFailures ties failed and recovered chunks to their retries"
```

---

### Task 4: The two hooks

**Files:**
- Create: `frontend/src/components/logs/useRunList.ts`, `useRunList.test.ts`, `useRunDetail.ts`, `useRunDetail.test.ts`

**Interfaces:**
- Consumes: `listJobs`, `getJob` (`services/api`), `fullLog` (`run/useRunStream`), `RunListItem`, `JobOut`, `EventOut`.
- Produces: `export const RUNS_PAGE = 500` (the route's cap, `MAX_LIMIT`); `export type ReadStatus = 'loading' | 'ready' | 'failed'`, defined in `useRunList.ts` and imported by `useRunDetail.ts`.
  - `export interface RunListState { runs: RunListItem[]; status: ReadStatus; reload: () => void }` and `export function useRunList(slug: string): RunListState`. It reads every page of `listJobs(slug, { limit: RUNS_PAGE, offset })` (offset = runs read so far) until the runs read reach the page's `total` or a page is empty; `runs` is newest first as the route gives it. `status` is `loading` until the first read of that slug ends, `ready` after a read that succeeds, `failed` after one that fails; a failure keeps the runs already read; `reload()` reads again without changing `runs` or `status` until the reply. A reply for an older read or another slug is dropped; after a slug change `runs` is `[]` and `status` `loading` until the new slug's first read ends. // ponytail: loads every run, 500 per request; the rows are small (no log), so a project with thousands of runs would want paging in the UI.
  - `export interface RunDetailState { job: JobOut | null; events: EventOut[]; status: ReadStatus; refreshing: boolean; refresh: () => void }` and `export function useRunDetail(slug: string, id: number): RunDetailState`. One read is `Promise.all([getJob(slug, id), fullLog(slug, id)])`. `job` is the last snapshot of this slug and id (null until the first read succeeds; null again, with `status` `loading`, as soon as slug or id change); a failed read keeps the snapshot and sets `status` `failed`; `refresh()` sets `refreshing` true, reads again and keeps the snapshot meanwhile; `refreshing` is false after the reply either way. A reply for an older read, another id or another slug is dropped. The effect only sets state in promise callbacks; `refresh` sets state from the click handler (the repo's lint rule forbids a synchronous `setState` in an effect).

- [ ] **Step 1: Write the failing tests** (`renderHook`; `vi.spyOn(api, 'listJobs')`, `getJob`, `getJobLog`; `deferred` from `test/deferred`).
  - `useRunList`: starts `loading` with `[]`, then `ready` with the runs; one page when `total` equals the items (`listJobs` called once with `('s', { limit: 500, offset: 0 })`); with `total: 3` and pages of 2 and 1 it calls again with `offset: 2` and returns three runs; an empty second page with `total: 5` stops (two calls, no loop); a rejection gives `failed` and `[]`; `reload()` keeps the old runs and `ready` while the new read is pending, then shows the new runs; a failing reload keeps the old runs and sets `failed`; two reloads whose replies arrive in reverse order show the second's runs (Review Focus 1); a late reply of the previous slug after `rerender` with another slug is ignored and the new slug's runs show; the next successful read after `failed` gives `ready`.
  - `useRunDetail`: starts `loading` with `job: null`; after the read `ready` with the job and its events; a log of 200 events (ids 1 to 200) followed by 5 more calls `getJobLog('s', 9, { after: 0 })` then `{ after: 200 }` and returns 205 events; `getJob` rejecting or `getJobLog` rejecting gives `failed` with `job: null`; `refresh()` sets `refreshing` true with the old `job` and `events` still returned, then the new ones with `refreshing` false; a failing `refresh()` keeps the snapshot, `status` `failed`, `refreshing` false; two `refresh()` calls resolved in reverse order show the second's job (Review Focus 1); `rerender` from id 1 to id 2 gives `job: null` and `loading` at once, and when the reply for id 2 arrives first and the one for id 1 last only id 2's job is returned; the same id under another slug does the same.
- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/logs/useRunList.test.ts src/components/logs/useRunDetail.test.ts`
Expected: FAIL (modules not found).

- [ ] **Step 3: Implement** both hooks as specified (a `current` flag cleared in the effect cleanup plus a read counter in the deps, as `NeedsYouPage` and `useRunStream` do).
- [ ] **Step 4: Run to verify they pass, then lint**

Run: `cd frontend && npx vitest run src/components/logs && npm run lint`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/logs
git commit -m "feat: useRunList and useRunDetail with stale-reply guards"
```

---

### Task 5: The run list card

**Files:**
- Create: `frontend/src/components/logs/RunList.tsx`, `RunList.test.tsx`

**Interfaces:**
- Consumes: `Card`, `Pill`, `ScrollRegion` (U1a); `FilterChips` (U1d); `runChips`, `filterRuns`, `RunFilter` (`filters`); `runPill`, `runTitle`, `runSummary`, `formatStarted`, `startedOf` (`format`); `RunListItem`.
- Produces: `export function RunList(props: { runs: RunListItem[]; filter: RunFilter; onFilter: (filter: RunFilter) => void; selectedId: number | null; onSelect: (id: number) => void; note?: string }): JSX.Element`. `runs` is every loaded run; the component filters them itself with `filterRuns`. A `Card` (`flex min-h-0 flex-col overflow-hidden`) holding, top to bottom: the chips in a `border-b border-rule p-3` block (`FilterChips label="Filter by status"`, chips from `runChips(runs)`, `onChange` calls `onFilter(key as RunFilter)`), `note` as a muted `text-meta` line when given, the rows in `ScrollRegion label="Run list"` (`flex-1`), and a footer (`border-t border-rule px-4 py-2.5 text-meta text-muted`) reading `${n} run(s)` for the filtered count (`1 run`, `0 runs`). The page gives the card its 380px width. Row: an `li` with a `button` (`type="button"`, `aria-current="true"` when selected, `flex w-full flex-col gap-1 px-4 py-3 text-left hover:bg-paper`), the `li` `border-b border-rule border-l-[3px]` plus `border-l-indigo-solid bg-indigo-tint` when selected, else `border-l-transparent` (as the Needs you queue). Inside the button: a first line with `<Pill tone={pill.tone}>{pill.label}</Pill>` and on the right (`ml-auto text-meta text-muted`) `formatStarted(startedOf(run))`; then `runTitle(run)` (`truncate text-body`); then `runSummary(run)` (`truncate text-meta text-muted`). The selected row scrolls into view with `scrollIntoView?.({ block: 'nearest' })` (jsdom has none). An empty filter shows `No runs with this status.` in the region.

- [ ] **Step 1: Write the failing tests** (`freezeNow()`; `runItem` with distinct ids; `render(<RunList .../>)`).
  - `all five chips are shown with counts, even at 0`: runs `[running 5, done 4, done 3, done_with_errors 2 (failed_chunks 3), failed 1]`: buttons `All 5`, `Finished 2`, `Had failures 1`, `Stopped 0`, `Failed 1` exist in the group `Filter by status`; the one matching `filter` has `aria-pressed="true"`; clicking `Stopped 0` calls `onFilter('cancelled')`, clicking `All 5` `onFilter('all')`.
  - `the rows follow the filter and the footer counts them`: `filter="done"` shows two rows and `2 runs`; `filter="cancelled"` shows the `No runs with this status.` message and `0 runs`; one row gives `1 run`.
  - `a row shows its pill, date, title and summary`: a `done_with_errors` run with 7 failed chunks started `localIso(9, 24, 12, 38)`, 3,556 lines, accepted 3,359: the row button's text contains `7 chunks failed`, `24 Oct 12:38`, `Draft, 1 file`, `3,556 lines, 3,359 accepted`; its pill has class `bg-ochre-tint`; a `running` run shows `Running` (`bg-indigo-tint`) and a `paused` one `Paused`; a `failed` run `Failed` (`bg-crimson-tint`); a `cancelled` run `Stopped`; a `done` run `Finished` (`bg-moss-tint`).
  - `the selected row has the tint and the bar`: `selectedId` row's button has `aria-current="true"` and its `li` has `bg-indigo-tint` and `border-l-indigo-solid`; another row has `border-l-transparent`; clicking a row calls `onSelect(id)`.
  - `the run list is one labelled scroll region`: `getByRole('region', { name: 'Run list' })` has `tabindex="0"`, contains the rows and contains neither the chips nor the footer.
  - `note shows only when given`.
- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/logs/RunList.test.tsx`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement `RunList`** as under Interfaces.
- [ ] **Step 4: Run to verify they pass, then lint**

Run: `cd frontend && npx vitest run src/components/logs && npm run lint`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/logs
git commit -m "feat: RunList card with status chips, rows and a footer"
```

---

### Task 6: Copy text and the log text

**Files:**
- Create: `frontend/src/components/common/copyText.ts`, `copyText.test.ts`, `frontend/src/components/logs/logText.ts`, `logText.test.ts`

**Interfaces:**
- Consumes: `JobOut`, `EventOut`, `FailureEntry`, `lineIdsText`, `LogsView`, `runPill`, `replyText`, `tokensText`, `linesOf`, `formatStarted`, `startedOf`, `stageOf`, `formatTime`.
- Produces: `export async function copyText(text: string): Promise<boolean>`: when `navigator.clipboard?.writeText` exists it is awaited; a missing API or a rejection falls back to a hidden `textarea` (`readOnly`, `aria-hidden="true"`, `position: fixed`, `opacity: 0`, appended to `document.body`, selected) and `document.execCommand('copy')`; the textarea is always removed and focus goes back to the element that had it; the result is `true` only when a copy happened, `false` when `execCommand` returns false, throws or does not exist. It never throws.
- Produces: `export function logText(input: { job: JobOut; view: LogsView; events: EventOut[]; failures: FailureEntry[] }): string`. `events` is every event of the run; the function filters for `decisions` itself. Layout, lines joined with `\n`:
  1. `Run #${job.id}, ${stageOf(job.stage).label}, ${job.runner.name ?? 'n/a'}, started ${formatStarted(startedOf(job))}, ${runPill({ status, finished_at, failed_chunks: job.log.length }).label}`.
  2. `Lines ${linesOf(job)}, failed chunks ${job.log.length}, average reply ${replyText(job.stats.avg_latency_ms)}, tokens ${tokensText(job.stats)}`.
  3. An empty line, then the body.
  - `failures` body: per entry a header `${label}${chunk}${file}${lines}${time}` with `label` `Failed`, `Run failed` or `Recovered`, `chunk` `, chunk ${n}` when known, `file` `, ${file}` when known, `lines` `, lines ${lineIdsText(lineIds)}` when it has ids, `time` ` at ${formatTime(at)}` when known; then, each indented by two spaces and each on its own line: the `error`, every line of the `detail`, and `${formatTime(step.created_at)} ${step.message}` per step. Entries are separated by an empty line. No entries gives `No failures in this run.`
  - `decisions` and `verbose` body: one line per event (`decisions` keeps only `event.decision`): `${formatTime(created_at)} ${stageOf(stage).label} ${message}`, followed by `  ${data.note}` for a decision event with a string `note`, and in `verbose` by every line of `data.detail` (indented two spaces) for a `failed` event with a string `detail`. No events gives `Details of this run are no longer kept.` when `job.finished_at` is set, else `No events yet.`

- [ ] **Step 1: Write the failing tests.**
  - `copyText.test.ts` (stub `navigator` with `vi.stubGlobal('navigator', { clipboard: { writeText } })`; assign `document.execCommand = vi.fn(...)` since jsdom has none, and `delete` it in `afterEach`):
    - uses `navigator.clipboard.writeText` when present: resolves `true`, called with the text, `execCommand` not called.
    - `no clipboard API (LAN http)`: `navigator` stubbed without `clipboard`, `execCommand` returns true: resolves `true`; `execCommand` called with `'copy'`; inside the stub `document.activeElement` is a `TEXTAREA` whose value is the text; afterwards `document.querySelector('textarea')` is null.
    - `writeText rejects (permission refused)`: falls back and resolves `true`.
    - `execCommand returns false`: resolves `false`; `execCommand` throwing resolves `false`; `document.execCommand` missing resolves `false`; in all three no textarea is left.
    - focus: a button focused before the call has focus again after it.
  - `logText.test.ts` (`freezeNow()`; `job({ id: 12, status: 'done_with_errors', started_at: localIso(9, 24, 12, 38), finished_at: localIso(9, 24, 14, 2), runner: { name: 'agy-gemini' }, files: [{ path: 'a.ks', total: 3556, processed: 3556 }], log: [{ line_ids: [1, 2], error: 'Runner error: x' }], stats: { ..., avg_latency_ms: 54000, tokens_in: 1_200_000, tokens_out: 88_000 } })`):
    - the first two lines are exactly `Run #12, Draft, agy-gemini, started 24 Oct 12:38, 1 chunk failed` and `Lines 3556, failed chunks 1, average reply 54 s, tokens 1.2M in, 88k out`; the third is empty; a job with no runner name and null figures gives `n/a` three times.
    - `failures`: an entry (`kind 'failed'`, `chunk 3`, `file 'a.ks'`, `lineIds [1, 2]`, `error 'Runner error: x'`, `detail` two lines `agy said` and `no`, `at` `localIso(9, 24, 12, 51, 3)`, one step at `12:49:00` with message `Retrying 2 lines alone`) gives the lines `Failed, chunk 3, a.ks, lines #1, #2 at 12:51:03`, `  Runner error: x`, `  agy said`, `  no`, `  12:49:00 Retrying 2 lines alone`; a `recovered` entry's header starts `Recovered` and has no error line; a `run` entry's starts `Run failed` and has no `lines`; no entries gives `No failures in this run.`
    - `decisions` keeps only decision events and adds the note line; `verbose` lists every event, adds a `failed` event's detail lines and not a `retry` event's; the line shape is `HH:mm:ss Draft message`.
    - no events: finished job gives `Details of this run are no longer kept.`; `finished_at: null` gives `No events yet.`
- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/common/copyText.test.ts src/components/logs/logText.test.ts`
Expected: FAIL (modules not found).

- [ ] **Step 3: Implement** both as specified.
- [ ] **Step 4: Run to verify they pass, then lint**

Run: `cd frontend && npx vitest run src/components/common src/components/logs && npm run lint`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src
git commit -m "feat: copyText with an execCommand fallback for LAN http, and the Logs log text"
```

---

### Task 7: The failure card and the run detail

**Files:**
- Create: `frontend/src/components/logs/FailureCard.tsx`, `FailureCard.test.tsx`, `RunDetail.tsx`, `RunDetail.test.tsx`

**Interfaces:**
- Consumes: `Card`, `Pill`, `ScrollRegion`, `secondaryButton` (`common/buttons`); `EventRow`, `LogView` (`run/EventRow`); `useRunDetail` (Task 4); `buildFailures`, `lineIdsText`, `FailureEntry` (Task 3); `logText` and `copyText` (Task 6); `format` helpers; `Link` from react-router.
- Produces: `export function FailureCard(props: { entry: FailureEntry }): JSX.Element`, an `li`:
  - `failed` and `run` entries: `rounded-window border border-bad-line bg-bad-bg px-3.5 py-2.5`, steps as `rounded-r-control border-l-[3px] border-crimson bg-bad-why px-2.5 py-1 text-meta text-muted`; `recovered`: `border border-need-line bg-need-bg`, steps `border-ochre bg-need-why`.
  - Top line (`flex flex-wrap items-center gap-x-2 gap-y-1 text-meta text-muted`): a `Pill` (`Failed` crimson, `Run failed` crimson, `Recovered` ochre) and one text of the known parts joined by `, `: `formatTime(at)`, the file, `Chunk ${chunk}`, `${n} line(s)` (`n = lineIds.length`, omitted at 0), `Whole run` for a `run` entry.
  - Then, when present: `Lines ${lineIdsText(lineIds)}` (muted, `text-meta`); the `error` as a `p`; the `detail` as a muted `whitespace-pre-wrap break-words` `p`; the steps as a `ul`, each `li` `${formatTime(step.created_at)}` then the message.
- Produces: `export function RunDetail(props: { slug: string; runId: number; onRefresh?: () => void }): JSX.Element`, a `Card as="section" aria-label="Run detail"` with classes `@container flex min-h-0 flex-col overflow-hidden`. States: `loading` (no snapshot yet) shows `Loading the run.`; `failed` with no snapshot shows `<p role="alert">Could not load this run.</p>` and a `Try again` button (`refresh`); with a snapshot, a `failed` status adds `role="alert"` text `Could not refresh the run. Showing the last snapshot.` above the entries. With a snapshot:
  - **Strip**: `<dl>` of five cells, `grid grid-cols-3 @min-[560px]:grid-cols-5`, each `div` a `dt` (`text-meta text-muted`) and a `dd` (`text-pane font-semibold`), cells separated by 1px `rule` lines: `Started` `formatStarted(startedOf(job))`; `Runner` `job.runner.name ?? 'n/a'`; `Lines` `linesOf(job)` with `toLocaleString('en-US')`; `Failed chunks` `job.log.length` (class `text-crimson` when above 0); `Average reply` `replyText(job.stats.avg_latency_ms)` with, under it in the same `dd`, a block `text-meta font-normal text-muted` holding `tokensText(job.stats)`.
  - **Bar** (fixed, `flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-rule px-4 py-3`): a `role="group"` named `View` of three `aria-pressed` buttons `Decisions`, `Failures`, `Verbose` (the same track and pressed classes as U1b's Decisions | Verbose switch in `ActivityLog`: a `bg-paper` track with a 1px `rule` border, `rounded-control`, 2px padding, the pressed button `bg-surface font-medium text-ink`, the others `text-muted`); on the right the count, a `Refresh` button (`secondaryButton`, `disabled` while `refreshing`, calls `refresh` and then `onRefresh?.()`), a `Copy log` button (`secondaryButton`) and its `role="status"` text. Count: `failures` view `${failed} of ${job.chunks_total} chunks failed` (`${failed} failed` when `chunks_total` is 0), plus `, ${recovered} recovered` when above 0, `failed` being the entries that are not recovered; `decisions` and `verbose` `${n} event(s)` for the events shown.
  - **View**: `picked ?? (job.log.length > 0 ? 'failures' : 'decisions')`, `picked` a `useState<LogsView | null>(null)`.
  - **Entries** in `ScrollRegion label="Run entries"` (`flex-1 px-4 py-3`), always the same node. Notices first (muted `text-meta`, in this order): when the job is finished (`finished_at !== null`) and there are no events, `Details of this run are no longer kept.` (every view); when `finished_at` is null, `This run is still going, so this is a snapshot. The Run page shows it live.` with `Run page` a `Link` to `/p/${slug}/run`; in `verbose`, when `isTrimmed(job)` and there are events, `Chunk, context and reply events of this run are no longer kept. Decisions, retries and failures are.` Then `failures`: an `ol` of `FailureCard` for `buildFailures(job.log, events)` (key `entry.key`), or `No failures in this run.`; `decisions`: an `ol` of `EventRow` (`view="decisions"`) for the events with `decision` true, or, when events exist, `No decisions in this run. Switch to Verbose to see every step.`; `verbose`: an `ol` of every event (`view="verbose"`), or `No events yet.` when the job is not finished and there are none. // ponytail: renders every event; virtualize if a run's Verbose view gets slow.
  - **Copy log**: `copyText(logText({ job, view, events, failures }))`; on `true` the status reads `Copied`, on `false` `Could not copy the log.`; the status clears after `COPY_STATUS_MS = 3000` and when the view changes; the timer is cleared on unmount.

- [ ] **Step 1: Write the failing tests.**
  - `FailureCard.test.tsx` (inside an `ol`; `freezeNow()`; an `entry()` helper with the `FailureEntry` fields): a `failed` entry shows pill `Failed` (`bg-crimson-tint`), the meta text `12:51:03, a.ks, Chunk 12, 26 lines`, the error, the detail (multi-line kept), the steps with their times, and `Lines #1, #2, ...`; the `li` has `bg-bad-bg`; a saved-log-only entry (all nulls, 2 line ids) shows `2 lines` as its whole meta text, no time, file or chunk; a `recovered` entry has pill `Recovered` (`bg-ochre-tint`), `bg-need-bg`, no error paragraph and its steps with `border-ochre`; a `run` entry has pill `Run failed`, `Whole run`, no `Lines` text and no `line` count; 107 line ids show `and 99 more`; one line gives `1 line`.
  - `RunDetail.test.tsx` (`MemoryRouter`; `freezeNow()`; spies `getJob`, `getJobLog`; `copyText` spied from `common/copyText`; a `showRun(job, events)` helper; `entries = () => screen.getByRole('region', { name: 'Run entries' })`):
    - `the strip shows the run's figures`: for the `logText` job (7 log entries, `chunks_total` 132, `avg_latency_ms: 54000`, tokens `1.2M`/`88k`, runner `agy-gemini`, 3,556 lines): `Started` `24 Oct 12:38`, `Runner` `agy-gemini`, `Lines` `3,556`, `Failed chunks` `7` with class `text-crimson`, `Average reply` `54 s` and, in the same cell, `1.2M in, 88k out`; with no failed chunks the value is `0` and not crimson; the strip `dl` has `grid-cols-3` and `@min-[560px]:grid-cols-5` and the card has `@container`.
    - `figures that come from events show n/a`: null `avg_latency_ms`, `tokens_in`, `tokens_out`: the `Average reply` cell contains `n/a` twice; the `Runner` cell is `n/a` for `runner: {}`.
    - `the default view is Failures when the run had failures, else Decisions`: `aria-pressed="true"` on `Failures` with one log entry, on `Decisions` with none; picking a view keeps it after `Refresh`.
    - `Failures lists failed and recovered chunks and counts only the failed ones`: a log with one entry (`line_ids [5, 6]`, error `Runner error: x`) and a `failed` event with `chunk_index 3`, two retries of chunk 3, and a ladder retry of chunk 9 (`line_ids [20]`) with no log entry: two cards, the first with the error and `Chunk 3`, the second `Recovered` (`Chunk 9`); the count reads `1 of 132 chunks failed, 1 recovered`; the strip `Failed chunks` is `1`; with `chunks_total: 0` the count reads `1 failed`.
    - `Decisions and Verbose show the run's events like the Live log`: three events (a `failed` decision with a note, an `info`, a `chunk_sent`): Decisions shows only the first with its note and the count `1 event`; Verbose shows all three and `3 events`; a failed event's `detail` shows only in Verbose; `Failures` does not render `EventRow`s.
    - `a run whose events are gone` (Review Focus 2): a `done_with_errors` job with two log entries (`[4, 5]` `No reply within 600 s.`, `[]` `Run stopped: x`) and no events: Failures lists both cards (the error text and `Lines #4, #5`, and `Whole run`), none with a time, file or chunk, plus the notice `Details of this run are no longer kept.`; Decisions and Verbose show that notice and no rows and no `No decisions in this run` text; `Average reply` is `n/a`.
    - `a run still going with no events yet is not told its details are gone`: `status: 'running'`, `finished_at: null`, no events: no `no longer kept` text; Verbose shows `No events yet.`; the snapshot notice shows with a `Run page` link whose `href` is `/p/s/run`; it is absent for a finished run.
    - `a trimmed run explains a thin Verbose view`: `summary: { trimmed: true }` with one `info` event: the `Chunk, context and reply events` notice shows in Verbose and not in Decisions or Failures; without `trimmed` it never shows.
    - `Refresh reads the run again and keeps what is on screen`: click `Refresh`: `getJob` called twice, the button is disabled and the old entries are still shown until the reply, then the new ones show; `onRefresh` is called once per click; the `Run entries` region is the same element (`toBe`) before and after.
    - `a failed load says so and Try again reads again`: `getJob` rejects: `findByRole('alert')` has `Could not load this run.`; clicking `Try again` calls `getJob` again and the strip shows; a failing `Refresh` after a good read keeps the rows and shows `Could not refresh the run. Showing the last snapshot.`
    - `a slower reply for another run does not show` (Review Focus 1): render run 1, `rerender` with `runId` 2, resolve 2 first and 1 last (deferred): only run 2's runner and entries show.
    - `Copy log`: clicking calls `copyText` with a text that starts `Run #12, Draft` and has the view's body, shows `Copied` in the `status` role, and the status is gone after 3,000 ms (load the run with real timers first, then `vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })`, `fireEvent.click`, `await act(async () => {})`, check the status, `act(() => vi.advanceTimersByTime(3000))`, check it is gone; `vi.useRealTimers()` in `afterEach`); `copyText` resolving `false` shows `Could not copy the log.`; after unmount `vi.getTimerCount()` is 0 (same fake-timer setup).
    - `the strip and the bar stay outside the scroll region`: `entries()` has `tabindex="0"`, contains neither the `Refresh` button, the `Copy log` button, the `View` group nor the strip's `Started` text; a Verbose view of 5,000 events renders 5,000 list items without error (Review Focus 6).
- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/logs/FailureCard.test.tsx src/components/logs/RunDetail.test.tsx`
Expected: FAIL (modules not found).

- [ ] **Step 3: Implement** `FailureCard` and `RunDetail` as under Interfaces. `RunDetail` computes `buildFailures` once per snapshot (`useMemo` on `job` and `events`).
- [ ] **Step 4: Run to verify they pass, then lint and build**

Run: `cd frontend && npx vitest run src/components/logs && npm run lint && npm run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/logs
git commit -m "feat: run detail with a summary strip, Decisions, Failures and Verbose views, Refresh and Copy log"
```

---

### Task 8: The Logs page, the route, the nav item and the e2e smoke

**Files:**
- Create: `frontend/src/pages/LogsPage.tsx`, `LogsPage.test.tsx`
- Modify: `frontend/src/App.tsx`, `frontend/src/components/layout/NavRail.tsx`, `NavRail.test.tsx`, `frontend/e2e/smoke.spec.ts`

**Interfaces:**
- Consumes: `useRunList`, `RunList`, `RunDetail`, `filterRuns`, `pickRun`, `RunFilter`, `Card`.
- Produces: `export function LogsPage({ slug }: { slug: string }): JSX.Element`. State: `filter: RunFilter` (`'all'`), `picked: number | null`; `selectedId = pickRun(filterRuns(runs, filter), picked)`. Layout: root `flex h-full min-h-0 flex-col gap-3.5 p-5`; the header row (`h1` `Logs` in `text-page font-semibold` and a `text-body text-muted` line `Past runs of this project. The Run page keeps showing the latest one live.`); then, once the first read ended, `grid min-h-0 flex-1 grid-cols-[380px_minmax(0,1fr)] grid-rows-[minmax(0,1fr)] gap-3.5` holding `<RunList ... note={status === 'failed' ? 'Could not refresh the list.' : undefined} />` and, when `selectedId !== null`, `<RunDetail key={...} slug runId={selectedId} onRefresh={reload} />` with the key built from the slug and the id (`s:7`, so run 7 of another project remounts), else a `Card` with the muted text `No run selected.` States: `loading` renders only the header; `failed` with no runs renders `<p role="alert">Could not load the runs.</p>` and a `Try again` button (`reload`); no runs renders `Card` with `No runs yet.` and a `Link` `Go to Run` to `/p/${slug}/run`.
- Produces in `NavRail.tsx`: one more entry in `items`, ``{ to: `/p/${slug}/logs`, label: 'Logs', icon: Clock }``, between Patch and Settings (import `Clock` from `lucide-react`). In `App.tsx`: `<Route path="logs" element={<WithSlug page={LogsPage} />} />` after the `patch` route.

- [ ] **Step 1: Write the failing tests.**
  - `LogsPage.test.tsx` (`MemoryRouter`; `freezeNow()`; spy `listJobs`, `getJob`, `getJobLog`; `runItem` and `job` factories; `renderPage = () => render(<MemoryRouter><LogsPage slug="s" /></MemoryRouter>)`):
    - `the chips count the runs by status`: five chips with their counts, all shown, `Stopped 0` included.
    - `the newest run is selected and its detail loaded`: runs `[id 7 (newest), id 6]`: `getJob` called with `('s', 7)`; row 7 has `aria-current`; the detail's `Runner` shows.
    - `the default view follows the failures` (Failures for a job whose log has an entry, Decisions for one without), through the page.
    - `picking another run loads it and moves the bar`: click row 6: `getJob` called with `('s', 6)`, row 6 is current and the detail shows run 6's runner.
    - `a chip keeps the selection when it is still listed, else selects the first` (click `Finished` with the selected run `done`: still selected; click `Failed 1` when the selected is `done`: the failed run is selected and loaded; `Stopped 0`: the list shows `No runs with this status.` and the detail card shows `No run selected.` and no request is made).
    - `a running run is listed as Running and only in All`.
    - `Refresh reloads the detail and the list`: clicking `Refresh` calls `getJob` and `listJobs` again and a status that changed (running to done) shows in the list row.
    - `a list that fails shows an error and Try again` (Review Focus 4): `listJobs` rejects: `Could not load the runs.` alert, the heading `Logs` is still there; `Try again` calls `listJobs` again and the rows show; a failing reload after rows were read keeps the rows and shows `Could not refresh the list.`
    - `a project with no runs shows the empty state`: `No runs yet.` and the `Go to Run` link with `href` `/p/s/run`, no chips.
    - `a slower reply for the previously selected run does not show` (Review Focus 1): click row A then row B quickly with deferred `getJob`; resolve B then A: only B's detail shows.
    - `the same run id under another project shows the new project's run`: `rerender` with `slug="t"` whose list has id 7 too: `getJob` called with `('t', 7)` and the old project's detail is gone.
  - `NavRail.test.tsx`: update the link-order assertion to `Run, Needs you, All lines, Patch, Logs, Settings`, then `All projects`; add: the `Logs` link has `href="/p/s/logs"` and, on `/p/s/logs`, `aria-current="page"` and the `bg-indigo-tint` class.
  - e2e (`smoke.spec.ts`), inserted immediately before the click on the `Patch` link, after the `Nothing needs you` step and after the All lines steps U1b added (the run is long finished by then): `await page.getByRole('link', { name: 'Logs' }).click()`; `await expect(page.getByRole('heading', { name: 'Logs' })).toBeVisible()`; `const runs = page.getByRole('region', { name: 'Run list' })`; `await expect(runs.getByRole('button', { name: /Draft, 1 file/ })).toContainText('Finished')`; `const detail = page.getByRole('region', { name: 'Run detail' })`; `await detail.getByRole('button', { name: 'Verbose' }).click()`; `await expect(detail.getByText(/Chunk 1 of 1 sent/)).toBeVisible()`; then `expect(await page.locator('main').evaluate((el) => el.scrollHeight <= el.clientHeight)).toBe(true)` with the comment `the page does not scroll; the run list and the entries do`.
- [ ] **Step 2: Run them to verify they fail**

Run: `cd frontend && npx vitest run src/pages/LogsPage.test.tsx src/components/layout/NavRail.test.tsx`
Expected: FAIL (module not found, no Logs link).

- [ ] **Step 3: Implement** the page, the nav entry and the route as under Interfaces; add the e2e lines.
- [ ] **Step 4: Run everything**

Run: `cd frontend && npm test && npm run lint && npm run build && npm run e2e`
Expected: PASS. The e2e is also the route's test (`App.test.tsx`, from U1c, covers only the session and the Projects page).

- [ ] **Step 5: Commit**

```bash
git add frontend
git commit -m "feat: the Logs page, its route and nav item"
```

---

### Task 9: Whole-part checks, the owner's D.C.5 field check, docs

**Files:**
- Modify: `docs/superpowers/specs/2026-10-25-ui-redesign-design.md`, `docs/superpowers/plans/2026-10-23-master-plan.md`, `AGENTS.md`

- [ ] **Step 1: Run every suite and note the counts**

Run: `cd backend && .venv/bin/python -m pytest -q`; `cd frontend && npm test && npm run lint && npm run build && npm run e2e`
Expected: all PASS. Write down the backend and frontend test counts.

- [ ] **Step 2: Stop for the owner's D.C.5 field check.** Report that U1e is ready (U1e1 and U1e2). The owner pulls, restarts the server on Windows with `start.bat` (the backend changed), and checks everything the redesign built, in both themes, with spec section 7:
  - Run: the Live log and the Files with "x of y" each scroll on their own while Pause and Stop stay in place; a short 16-line draft runs to the end.
  - All lines: the 360px inspector with its History as a git log; the State column pills and Approve.
  - Needs you: filter chips with counts, Approve and next stays in reach.
  - Settings: every section is one page; Characters edits from one list.
  - History: git style, the id, `Current`, the diff.
  - Logs: the nav item sits between Patch and Settings; the new 16-line run is first in the list, `Finished`, with its figures (Average reply and tokens, Verbose events); the 24 Oct first full draft shows `7 chunks failed` and, because its events were pruned long ago, its Failures view lists the 7 saved entries (error and line ids, no file or time), Decisions and Verbose say `Details of this run are no longer kept`, and Average reply and tokens read `n/a`; the five chips add up (All is every run); Refresh works; Copy log pastes the text from the LAN address (`http://192.168.1.2:8765`) as well as from `localhost`; the run list and the entries scroll separately.
  - The run card follows you to All lines, Needs you, Logs and Settings during a run.
  - No text is hard to read in dark mode, anywhere.
  Do not go on until the owner reports.
- [ ] **Step 3: After the check passes, update the docs.**
  - Spec: set the Status line to `Built`. In section 2.8 add a short "Built" note with what differs from the text above: the run list loads every run (pages of 500) so the chips count all runs; Refresh reloads the detail and the list; the count in the bar reads `n of m chunks failed` (and `, n recovered`); tokens sit under Average reply; a failed chunk shows its file and time only when its events are kept; the `Run stopped:` run-level entry is matched to its event by the event's message, not its note.
  - Master plan: in the U1 section mark the **U1e2 Logs page** bullet done with the date and a one-line Built (the Logs page, its route, the nav item, the Failures view, Refresh and Copy log; U1e1 was marked by its own plan), and mark U1 as a whole done (field-checked on D.C.5 in both themes). Link this plan.
  - `AGENTS.md`: under Done add U1 (the UI redesign, U1a to U1e, field-checked on D.C.5 in both themes); set Next to M2c (Spot-check), replacing the Next line the previous part left; refresh the backend and frontend test counts from Step 1. Under "Known limits" add (the pre-U1e1 pruned-run limit was added by U1e1): the Logs list loads every run at once (500 per request); a chunk that fails in two parts lists the chunk's retry steps under both entries; Copy log over LAN http relies on `document.execCommand`. Add any limit the field check found.

```bash
git add docs AGENTS.md
git commit -m "docs: U1 done (UI redesign), field-checked on D.C.5"
```

---

## Self-review

- **Spec coverage (2.8 and 6):** the nav item and route (Task 8); the list card with chips, mapping, counts, rows, pill, date, title and summary, default selection, footer and its own scroll (Tasks 2, 5, 8); the detail strip, bar, views, default view, count, Copy log (Tasks 6, 7); snapshot with Refresh and the Run page link (Tasks 4, 7); Failures with failed, recovered, `chunk_index` and line-id grouping (Task 3); events gone, `trimmed` and `n/a` (Tasks 2, 7); empty and failed states (Task 8); 560px container (Task 7); contrast and tokens by construction (Global Constraints). Section 6's Logs test list: chips and counts (Tasks 2, 5, 8), default selection and view (Task 8), grouping by `chunk_index` and by line ids (Task 3), recovered not counted (Tasks 3, 7), events gone (Tasks 3, 7), Refresh (Tasks 4, 7, 8), empty project and failed list (Task 8). The backend items (retention, `GET /jobs`) are U1e1.
- **Type consistency:** `RunListItem`, `RunListPage`, `listJobs` (Task 1) feed `useRunList` (Task 4) and `RunList` (Task 5); `RunFilter`, `RUN_FILTERS`, `runChips`, `filterRuns`, `pickRun` (Task 2) are used by `RunList` and `LogsPage`; `LogsView` (Task 2) by `logText` (Task 6) and `RunDetail` (Task 7); `FailureEntry`, `buildFailures`, `lineIdsText` (Task 3) by `logText`, `FailureCard` and `RunDetail`; `RunDetailState` fields match what `RunDetail` reads; `EventRow` and `LogView` (Task 1) are what `ActivityLog` and `RunDetail` import; `formatTime`, `formatElapsed`, `compact` (Task 1) are what Tasks 2, 6 and 7 import.
- **Proportion:** bodies appear only where the signature and tests leave a choice; the rules of `buildFailures` and the layout of `logText` are the two places the tests could not determine the code alone.

## Calls made in this plan (the owner may overrule)

- The run list loads every run in pages of 500 when the page opens, so the chips count all runs exactly and there is no "Load more" or infinite scroll; filtering is in the browser.
- Refresh in the detail also reloads the list, so a run that finished since shows its new status.
- A failed chunk shows its file and time when its `failed` and `chunk_sent` events are still kept (the five newest runs, and `failed` for good); old runs show the line ids and error only, as decided.
- The `failed` event of a log entry is matched by equal `line_ids` and by `data.note` or `message` equal to the entry's error, because the run-level "Run stopped:" entry is written with a `note` that lacks the prefix (this differs from the U1e1 hand-off, which says `note` only).
- One Failures entry per saved-log entry; a chunk with two failures lists the chunk's retry steps under both. A recovered chunk is one with ladder steps (non-empty `line_ids`) and no log entry; runner-only retries make no entry.
- The bar's count reads `n of m chunks failed` (plus `, n recovered`) in Failures and `n events` in Decisions and Verbose; the spec's "n of m chunks" is ambiguous outside Failures.
- Tokens sit under Average reply in the same cell, and the strip is 3 columns under a 560px container and 5 above (the mock has five cells in a fixed row).
- The default view is Failures when `job.log` has an entry; a run with only recovered chunks opens on Decisions.
- A snapshot of a run that is still going says so and links to the Run page; "Details of this run are no longer kept" shows in all three views for a finished run with no events.
- Copy log copies the current view as plain text (a two-line run header, then the view's entries); its status clears after 3 seconds.
- `compact`, `formatElapsed` and the `HH:mm:ss` formatter moved to `components/run/figures.ts` so Logs and the Run page share them.
- Logs has no stage chips (the Live log has them); Decisions and Verbose are the events only.
