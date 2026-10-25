# UI redesign U1b, Run and All lines: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Run screen shows a "Live log" and a Files list with "x of y" that scroll on their own while the controls stay put; All lines gets a State column with a pill and a small Approve button, a 360px flat inspector, and a message window that states its longest row.

**Architecture:** Frontend only. `RunPage` becomes a grid that does not scroll (header, stage strip, then the log card and a 340px column); the log card and a new `RunFiles` card each hold a fixed header and one `ScrollRegion`. On All lines, `StateCell` renders a `Pill` with today's icon, `AllLinesPage` puts the grid in a `Card` beside a full-height 360px `LineInspector`, and `MessageWindow` gains a `size` prop and the longest-row caption that U1d reuses in Needs you.

**Tech Stack:** React 19, TypeScript, Tailwind 4 with the U1a tokens, Vitest, Testing Library, Playwright. No new dependency, no backend change.

**Spec:** `docs/superpowers/specs/2026-10-25-ui-redesign-design.md`, sections 2.3, 2.4 and 6 (the Run and All lines tests); it wins over the mock. Mock: `docs/superpowers/specs/2026-10-25-ui-redesign-mock.html` (CSS blocks `/* run */`, `/* all lines */`, `/* shared message window */`, `/* run: separate scrolls */`). Read both first; section numbers below are the spec's.

## Global Constraints

- Built on U1a, which is merged. Use only its public pieces: tokens (`bg-paper`, `bg-surface`, `bg-input`, `text-ink`, `text-muted`, `border-rule`, `text-indigo`, `bg-indigo-solid`, `bg-indigo-tint`, `border-indigo-line`, `text-moss`, `bg-moss-tint`, `text-ochre-ink`, `bg-ochre-tint`, `text-crimson`, `bg-crimson-tint`, `bg-textbox`, `text-textbox-ink`, `border-textbox-line`), radii `rounded-control` 6px, `rounded-card` 10px, `rounded-window` 8px, and `components/common/Card.tsx` (`Card({ as?: 'div' | 'section' | 'aside'; className?; children } & HTMLAttributes<HTMLElement>)`), `Pill.tsx` (`Pill({ tone?: PillTone; icon?: LucideIcon; className?; children })`, `PillTone = 'neutral' | 'indigo' | 'moss' | 'ochre' | 'crimson'`, a `rounded-full` chip; neutral is `bg-paper` with muted text, indigo `bg-indigo-tint`, moss `bg-moss-tint`, ochre `bg-ochre-tint`, crimson `bg-crimson-tint`), `ScrollRegion.tsx` (`ScrollRegion({ label: string; className?; children; onScroll?: UIEventHandler<HTMLDivElement>; innerRef?: Ref<HTMLDivElement> })`, `role="region"`, `tabIndex={0}`, `overflow-y-auto`, `min-h-0`; the parent gives it its height).
- U1a restyled every file this plan edits. Read each file as it stands before editing it. Where this plan names a target class and the file already has it, leave it.
- A solid indigo fill is `bg-indigo-solid` (or `border-l-indigo-solid`, `accent-indigo-solid`), never `bg-indigo`; indigo text stays `text-indigo`. Ochre text and icons are `text-ochre-ink` (U1a's guard test `styles/guards.test.ts` fails on `text-ochre`, on `bg-indigo` and on any hard-coded hex in a component; `bg-ochre` and `border-ochre` stay for bars). Text on `moss-tint` is `moss-ink`. Every text and background pair is at least 4.5:1 in both themes.
- Same look as today: IBM Plex Sans, sentence case, no all-caps, no shadows, no gradients, 1px `rule` borders, 12px gaps between cards, Lucide icons as elsewhere (U1a owns the 1.75 stroke; do not set `strokeWidth` per icon). Monospace only in tag chips and the message window. Nothing scrolls sideways except the All lines grid.
- Page is `paper` (the body colour; do not paint a page `bg-surface`); regions are `Card`s; the inspector is a flat pane docked to the right edge (1px `rule` on its left, no radius). Scroll regions are focusable and labelled (`ScrollRegion`).
- Hotkeys and focus rules are unchanged (Ctrl+Enter, Alt+R, Alt+Up, Alt+Down). A runner never overwrites a reviewed or approved line; the grid keeps refusing to approve a QC-error line.
- Every subagent runs on sonnet (owner rule, 2026-10-23). Tests first (RED, GREEN, refactor); each new branch gets a passing and a failing test. Immutable updates, small files. Commit messages `<type>: <description>`. Do not commit `tools/VNTextPatch/names.xml`. Do not push; ask the owner first.
- Commands: `cd frontend && npm test`, `npm run lint`, `npm run build`, `npm run e2e`.

## Review Focus

Behaviours the spec implies but its test list does not name, most likely first. Each has its test in the task named.

1. A stream tick replaces `job` with new progress numbers while the owner has scrolled the Files list: the list must not jump back to the running file (Task 2).
2. A file with `total` 0, or `processed` above `total`: it counts as done, its bar is 100% wide, never NaN and never wider (Task 2).
3. A run that does not exist yet (the latest-job request answers 404): the Run page shows "Not run yet", "Run pipeline" and an empty Files card, and the rest of the page works (Task 4).
4. A row wider than the box, or a row of astral characters: the caption stays "Fits in" when the rows fit, and counts characters, not UTF-16 units (Task 1).
5. A row with a QC warning, a flag and an agent note: pill, all three marks and the Approve button are still there (Task 5).

## File structure

- Create `frontend/src/components/run/RunFiles.tsx` (the Files card) with `RunFiles.test.tsx`.
- Create `frontend/src/components/run/PipelineStrip.test.tsx` and `frontend/src/pages/RunPage.test.tsx`.
- Modify `components/run/RunSidebar.tsx` (the right column), `ActivityLog.tsx`, `RunHeader.tsx`, `PipelineStrip.tsx`, `pages/RunPage.tsx`.
- Modify `components/lines/MessageWindow.tsx`, `LineGrid.tsx`, `LineInspector.tsx`, `FilterBar.tsx`, `pages/AllLinesPage.tsx`.
- Modify the tests `MessageWindow.test.tsx`, `ActivityLog.test.tsx`, `RunHeader.test.tsx`, `LineGrid.test.tsx`, `AllLinesPage.test.tsx`, and `frontend/e2e/smoke.spec.ts`.
- Docs in the last task: `AGENTS.md` and the master plan (the spec is not edited: its Status line is changed only by U1e2, and section 2.4 already says about 1370px).

What already exists, so the plan changes only the difference: the log panel already scrolls on its own and follows live (`ActivityLog.tsx`, `UNFOLLOW_PX = 40`, a `scrollIntoView` sentinel); the whole right column scrolls as one (`RunSidebar.tsx`, `aside` with `overflow-auto`), so This run scrolls away with Files; a file shows the word `done`, a percentage or `waiting`; the grid already has the active row, `compact`, the Line column that hides, and a sideways scroll at `min-w-[770px]`; the inspector is 340px.

---

### Task 1: MessageWindow, size and the longest-row caption

**Files:**
- Modify: `frontend/src/components/lines/MessageWindow.tsx`
- Test: `frontend/src/components/lines/MessageWindow.test.tsx`

**Interfaces:**
- Consumes: `Preview` from `types.ts` (`{ lines; fits; chars_per_line; lines_per_box }`).
- Produces: `export type MessageWindowSize = 'pane' | 'wide'` and `MessageWindow(props: { speaker: string | null; preview: Preview; size?: MessageWindowSize }): JSX.Element`, `size` defaulting to `'pane'`. `'pane'` is 11px mono (the inspector), `'wide'` is 12px mono (U1d uses it in Needs you). Both captions are one text node: `Fits in ${n} of ${m} lines, longest row ${a} of ${b}` (`text-muted`) or `Overflows: ${n} of ${m} lines, longest row ${a} of ${b}` (`text-crimson`), with `n = lines.length`, `m = lines_per_box`, `b = chars_per_line`, `a` the longest row counted in characters (`[...row].length`). `fits` stays the backend's value. Callers `LineInspector` and `NeedsDetail` pass no `size` and keep working.

- [ ] **Step 1: Write the failing tests** in `MessageWindow.test.tsx`. Change the two existing caption assertions to `Fits in 2 of 3 lines, longest row 40 of 60` and `Overflows: 4 of 3 lines, longest row 1 of 60` (still `text-crimson`), and add to the "no translation" test `expect(screen.queryByText(/longest row/)).not.toBeInTheDocument()`. Add:
  - `the longest row counts characters, so an astral character is one`: lines `['𠮷𠮷𠮷', 'ab']` give `Fits in 2 of 3 lines, longest row 3 of 60`.
  - `a row wider than the box still fits by rows and says how wide it is`: `{ lines: ['x'.repeat(52)], fits: true, chars_per_line: 46, lines_per_box: 3 }` gives `Fits in 1 of 3 lines, longest row 52 of 46` with class `text-muted`.
  - `pane is the default size and wide is 12px`: with `box = () => screen.getByTestId('message-text').parentElement!`, the default box has `font-mono` and `text-[11px]` and not `text-[12px]`; `rerender` with `size="wide"` has `text-[12px]` and not `text-[11px]`, and the caption text is unchanged.
  - `the speaker tab is a solid indigo fill`: `screen.getByText('Ren')` has class `bg-indigo-solid`.

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/lines/MessageWindow.test.tsx`
Expected: FAIL (old caption, no `size`). The speaker-tab test already passes after U1a (it changed `bg-indigo` to `bg-indigo-solid`); it stays as a guard.

- [ ] **Step 3: Implement** in `MessageWindow.tsx`. Box (the parent of `data-testid="message-text"`, still `overflow-x-auto`): `rounded-window` (plus `rounded-tl-none` with a speaker), `border border-textbox-line bg-textbox px-3 py-2.5 font-mono leading-[18px] text-textbox-ink`, with `text-[11px]` for `'pane'` and `text-[12px]` for `'wide'` in place of `text-body`; rows `min-h-[18px] whitespace-pre`. Tab: `rounded-t-control bg-indigo-solid px-2.5 text-meta font-medium text-white`. Why 12px of padding and not more: at 11px IBM Plex Mono 46 characters are 46ch = 303.6px, the box adds 2 x 12 padding and 2 x 1 border, so 329.6px, which must fit the pane's content width of 360 - 1 - 2 x 12 = 335px (Task 6 sets that padding).

- [ ] **Step 4: Run to verify they pass, and that the pages that use it still do**

Run: `cd frontend && npx vitest run src/components/lines src/components/needs src/pages/AllLinesPage.test.tsx`
Expected: PASS (`toHaveTextContent('Fits in 1 of 3 lines')` in `AllLinesPage.test.tsx` is a substring and still matches).

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/lines/MessageWindow.tsx frontend/src/components/lines/MessageWindow.test.tsx
git commit -m "feat: message window sizes and the longest-row caption"
```

---

### Task 2: The Files card

**Files:**
- Create: `frontend/src/components/run/RunFiles.tsx`, `frontend/src/components/run/RunFiles.test.tsx`
- Modify: `frontend/src/components/run/RunSidebar.tsx`

**Interfaces:**
- Consumes: `Card`, `ScrollRegion`; `JobOut`, `JobFile` (`{ path; total; processed }`) from `types.ts`.
- Produces: `export const FILES_LEAD_PX = 80` and `RunFiles(props: { job: JobOut | null }): JSX.Element`: a `Card as="section" aria-labelledby="run-files"` (`flex min-h-0 flex-1 flex-col`) with a fixed header (`h2#run-files` "Files", and on the right `${done} of ${files.length} done` in `text-meta text-muted`, omitted when there are no files) and one `ScrollRegion label="File list"` holding a `ul`, or, when there are no files, the paragraph `No files yet.` (the region is always rendered). `RunSidebar(props: { job: JobOut | null; progress: Progress | null })` keeps its signature and becomes `<aside className="flex min-h-0 flex-col gap-3">` holding the "This run" card (fixed, `shrink-0`) and `<RunFiles job={job} />`.
- File state, one rule for the header and the rows: `done` when `processed >= total`, `running` when `processed > 0` and not done, else `waiting`. Row: `li` with `data-state`; name (`truncate`, `title` = path) and, on the right, `${processed} of ${total}` (`text-moss` done, `text-indigo` running with `font-medium`, `text-muted` waiting); under them a `role="progressbar"` track (`aria-label` = path, `aria-valuemin` 0, `aria-valuenow` = processed, `aria-valuemax` = total, `h-1.5 rounded-full bg-paper`) whose only child is the fill (`h-full rounded-full`, `bg-moss` done, `bg-indigo-solid` running, width `${Math.min(100, Math.floor((processed / total) * 100))}%`, and `100%` when done, `0%` when waiting).

- [ ] **Step 1: Write the failing tests** in `RunFiles.test.tsx`. Helpers: `f = (path, processed, total): JobFile`, `run = (id, files) => job({ id, files })` (from `test/factories`), `list = () => screen.getByRole('region', { name: 'File list' })`, `bar = (path) => screen.getByRole('progressbar', { name: path })`. For layout, `layoutRows()` spies `vi.spyOn(HTMLElement.prototype, 'offsetTop', 'get')` returning `Array.from(this.parentElement.children).indexOf(this) * 40`, and `tenFiles(running)` builds ten files: done (10 of 10) before index `running`, 4 of 10 at it, 0 of 10 after.
  - `shows x of y and counts finished files`: files `a.ks 10/10`, `b.ks 5/20`, `c.ks 0/8` show `10 of 10` (class `text-moss`), `5 of 20` (`text-indigo`), `0 of 8` (`text-muted`) and `1 of 3 done`.
  - `bars: moss when done, indigo while running, empty when waiting`: `bar('a.ks').firstElementChild` has `bg-moss` and width `100%`; `b.ks` has `bg-indigo-solid`, width `25%`, `aria-valuenow` `5`, `aria-valuemax` `20`; `c.ks` has width `0%`.
  - Review Focus 2, `a file with no lines, or more processed than total, is done and never overflows`: `z.ks 0/0` and `o.ks 12/10` give `2 of 2 done` and both fills `100%`.
  - `no job or no files says so and shows no count`: `job={null}` and `job({ files: [] })` both show `No files yet.` and no text ending in `done`; the `File list` region exists.
  - `opens with the running file FILES_LEAD_PX below the top`: with `layoutRows()`, `tenFiles(6)` gives `list().scrollTop === 6 * 40 - FILES_LEAD_PX`; `tenFiles(1)` gives `0` (never negative); `tenFiles(10)` (all done) gives `0`.
  - Review Focus 1, `a progress update keeps where the owner scrolled, a new run places the list again`: render `run(1, tenFiles(6))`, set `list().scrollTop = 33`, `rerender` with `run(1, tenFiles(7))`: still `33`; `rerender` with `run(2, tenFiles(8))`: `8 * 40 - FILES_LEAD_PX`.

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/run/RunFiles.test.tsx`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement `RunFiles`** as under Produces. Placement: pass `innerRef` and `className="relative px-4 pt-1"` to `ScrollRegion` (`relative` makes it the `offsetParent`); in an effect keyed on the job id, when the job has files and the list has not yet been placed for that id (a `useRef<number | null>` holds the id), set `scrollTop = Math.max(0, row.offsetTop - FILES_LEAD_PX)` where `row` is the first `li:not([data-state="done"])`; do nothing when there is none. So the list is placed once per run and the owner's scroll is never taken back.

- [ ] **Step 4: Rewrite `RunSidebar`.** Keep `compact()` and `tokens()`; delete `FileRow`. The "This run" card is `Card as="section" aria-labelledby="this-run"` with `shrink-0 p-4`: `h2#this-run` "This run" with `border-b border-rule pb-2`, then the same six rows as a `dl` without per-row borders (`flex justify-between py-1`); "Accepted so far" is `text-moss`, "Need you" is `text-ochre-ink`.

- [ ] **Step 5: Run to verify they pass**

Run: `cd frontend && npx vitest run src/components/run && npm run lint`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/run
git commit -m "feat: Files card with x of y, finished count and its own scroll"
```

---

### Task 3: Live log

**Files:**
- Modify: `frontend/src/components/run/ActivityLog.tsx`
- Test: `frontend/src/components/run/ActivityLog.test.tsx`

**Interfaces:**
- Consumes: `Card`, `ScrollRegion`.
- Produces: `ActivityLog` keeps its props (`events`, `view`, `onViewChange`, `running?`) and `LogView`. It renders `Card as="section" aria-labelledby="live-log"` (`flex min-h-0 min-w-0 flex-col`): a fixed header bar and one `ScrollRegion label="Live log entries"` with `onScroll`. The heading is `h2#live-log` "Live log" (it was "What the agents are doing").

- [ ] **Step 1: Write the failing tests** in `ActivityLog.test.tsx` (import `fireEvent` too; `log = () => screen.getByRole('region', { name: 'Live log entries' })`). Keep every existing test unchanged.
  - `the heading is Live log`: `getByRole('heading', { name: 'Live log' })` exists and `queryByText('What the agents are doing')` does not.
  - `only the entries scroll`: `log()` has `tabindex="0"` and contains the row text; it does not contain the `Live log` heading, the `Verbose` button, the `All` stage chip or the `Follow live` switch.
  - `scrolling up 40px keeps Follow live on, 41px turns it off`: `scrolledTo(d)` defines `scrollHeight` 1000 and `clientHeight` 400 on the region with `Object.defineProperty(..., { configurable: true })`, sets `scrollTop = 1000 - 400 - d` and `fireEvent.scroll(region)`; after `scrolledTo(40)` the switch is checked, after `scrolledTo(41)` it is not.

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/run/ActivityLog.test.tsx`
Expected: the new tests FAIL, the old ones pass.

- [ ] **Step 3: Implement.** One header bar `flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-rule px-4 py-3` (it wraps at the 1100px window, where the card is about 500px wide; the stage chips move into it, as in the mock): the heading; the Decisions | Verbose switch (a `bg-paper` track with a 1px `rule` border, `rounded-control`, 2px padding; the pressed button is `bg-surface text-ink font-medium`, the other `text-muted`); on the right (`ml-auto flex flex-wrap items-center gap-3`) the stage chips (a pressed chip is `bg-indigo-tint text-indigo font-medium`, others `text-muted`, `rounded-full px-2.5 text-meta`) and Follow live (`accent-indigo-solid`). Entries live in the `ScrollRegion` (`className="flex-1 px-4 py-2"`), with the empty-state paragraph, the `ol`, the Waiting row (dot `bg-indigo-solid`) and the `end` sentinel inside it, so the `scrollIntoView({ block: 'end' })` follow effect and `UNFOLLOW_PX` are unchanged. `aria-pressed` on every toggle stays. Entry rows keep today's layout and tests (the mock draws entries as cards; the spec does not ask for it); `MESSAGE_TEXT.retry` is already `text-ochre-ink` after U1a.

- [ ] **Step 4: Run to verify they pass**

Run: `cd frontend && npx vitest run src/components/run`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/run/ActivityLog.tsx frontend/src/components/run/ActivityLog.test.tsx
git commit -m "feat: Live log card with a fixed header and its own scroll"
```

---

### Task 4: Run page, header and stage strip

**Files:**
- Modify: `frontend/src/pages/RunPage.tsx`, `frontend/src/components/run/RunHeader.tsx`, `frontend/src/components/run/PipelineStrip.tsx`
- Test: `frontend/src/components/run/RunHeader.test.tsx`; create `frontend/src/components/run/PipelineStrip.test.tsx`, `frontend/src/pages/RunPage.test.tsx`

**Interfaces:**
- Consumes: `Card`, `Pill`/`PillTone`, `primaryButton` and `secondaryButton` from `components/common/buttons.ts`, `ActivityLog` and `RunSidebar` (Tasks 2 and 3).
- Produces: `RunHeader` and `PipelineStrip` keep their props. `runState(job: JobOut | null): { word: string; tone: PillTone; Icon?: LucideIcon; hollow?: boolean }` (internal): no job `Not run yet`, neutral, hollow dot; queued or running `Running, ${stage} stage`, indigo; paused `Paused`, ochre; cancelled `Stopped` (`Stopping` while `finished_at` is null), neutral; failed `Failed`, crimson; done_with_errors `Finished with errors`, ochre, `TriangleAlert` and no dot; done `Finished`, moss.

- [ ] **Step 1: Write the failing tests.**
  - `RunHeader.test.tsx`: add `test.each` over the six states above (`[job, word, tone class]`: `bg-indigo-tint`, `bg-ochre-tint`, `bg-crimson-tint`, `bg-moss-tint`, `bg-paper` for stopped, `bg-paper` for `null`); each asserts `screen.getByText(word).closest('.rounded-full')` has the tone class and none of the other four. Rewrite the "finished with errors" test: `state = getByText('Finished with errors')` has an `svg` descendant and no `.rounded-full` descendant, and `state.closest('.rounded-full')` has `bg-ochre-tint`. The other tests stay as they are.
  - `PipelineStrip.test.tsx`: with `stats = (n) => ({ lines_processed: n, accepted: 0, retries: 0, tokens_in: null, tokens_out: null, avg_latency_ms: null })` and `files = [{ path: 'a.ks', total: 3580, processed: 1420 }]`: running gives `getByText('Draft 1,420 of 3,580')` with `bg-indigo-tint` and `text-indigo`, and `QC 1,420 checked` without the tint; a `null` job gives `Draft 0 of 0` without the tint; a `done` job gives the same text without the tint and `getByLabelText('done')`; `progress={project({ accepted: 1376, needs_you: 24 }).progress}` gives `1,376 accepted` (`text-moss`) and `24 need you` (`text-ochre-ink`).
  - `RunPage.test.tsx` (wrap in `MemoryRouter`; spy `getProject` to `project()`, `getLatestJob`, `getJobLog`, `openJobStream` returning `() => {}`): with a running job (`id: 9`, files `a.ks 10/10` and `b.ks 5/20`) and one decision event: `findByRole('heading', { name: 'Live log' })`; `queryByText('What the agents are doing')` absent; `Files` shows `1 of 2 done`; the regions `Live log entries` and `File list` both have `tabindex="0"`, neither contains the other, and none of the `Pause` button, the `Stop` button, the `This run` heading, the `Files` heading and the `Live log` heading is inside either. Review Focus 3, `no run yet`: `getLatestJob` rejects with `new api.ApiError(404, null)`: `findByRole('button', { name: 'Run pipeline' })`, `Not run yet` and `No files yet.` are shown and `getJobLog` was not called.

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/run src/pages/RunPage.test.tsx`
Expected: the new and rewritten tests FAIL.

- [ ] **Step 3: Implement `RunHeader`.** Drop `border-b px-6 py-4`. Row: `<div className="flex flex-wrap items-center gap-3">` with the `h1` "Run", `<Pill tone={tone}>` whose children are the marker then the word (the marker is `<Icon size={14} aria-hidden="true" className="shrink-0" />`, else `<span aria-hidden="true" className="inline-block size-2 shrink-0 rounded-full ...">` with `bg-current`, or `border border-current` when `hollow`), the muted elapsed text exactly as today (`formatElapsed`, `started HH:mm`), and `<div className="ml-auto flex items-center gap-2">` with the buttons. The hint line stays under it (`mt-1 text-meta text-muted`), then the alert. Run pipeline and Resume use `primaryButton`, Pause uses `secondaryButton`, Stop keeps `stopClass` (crimson outline); remove the `buttonClass` import from `ImportPanel`.

- [ ] **Step 4: Implement `PipelineStrip`** as `<Card className="flex flex-wrap items-center gap-2.5 px-4 py-2.5">`. Steps `rounded-control px-2.5 py-0.5`: Draft is `bg-indigo-tint font-medium text-indigo` while running, otherwise `text-muted`; QC is `text-muted`; each step's text is one string (`Draft ${n} of ${total}`, `QC ${n} checked`), with numbers through `toLocaleString('en-US')`; the Check icon keeps its `aria-label="done"`. Totals on the right (`ml-auto flex gap-4 font-medium`): `${accepted} accepted` `text-moss`, `${needs_you} need you` `text-ochre-ink`, both grouped.

- [ ] **Step 5: Implement `RunPage`.** Root `<div className="flex h-full min-h-0 flex-col gap-3.5 p-5">` (no `bg-surface`, no `overflow-hidden`: if a window is too short, the shell's `main` scrolls instead of clipping the controls); the header; the strip; then `<div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)_340px] grid-rows-[minmax(0,1fr)] gap-3">` with `ActivityLog` and `RunSidebar` (the explicit row is what bounds the grid to the page; an `auto` row would grow with the log). Loading and failure branches are unchanged.

- [ ] **Step 6: Run to verify they pass**

Run: `cd frontend && npm test && npm run lint && npm run build`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add frontend/src
git commit -m "feat: Run page with a status pill, stage strip card and two scrolling cards"
```

---

### Task 5: State column, pills and the soft grid rows

**Files:**
- Modify: `frontend/src/components/lines/LineGrid.tsx`
- Test: `frontend/src/components/lines/LineGrid.test.tsx`

**Interfaces:**
- Consumes: `Pill`, `PillTone`.
- Produces: no new export. `STATUS: Record<LineStatus, { label: string; Icon: LucideIcon; tone: PillTone }>`: untranslated `Circle` neutral, drafted `Triangle` indigo, accepted `Square` indigo, reviewed `Diamond` indigo, approved `CircleCheck` moss, orphaned `Hexagon` neutral. `RowCells` gets `active: boolean`.

- [ ] **Step 1: Write the failing tests** in `LineGrid.test.tsx` (existing tests unchanged except the active-row one below; the `qcError` constant is already in the file).
  - `each status shows its pill, icon and tone`: render six lines (ids 0 to 5, `translation: 'x'` except `null` for the orphaned one) with `compact: true` (so `Orphaned` is not also in the Line column), in the order of the table below; for each, `pill = screen.getByText(label).closest('.rounded-full')` has the tone class and its `svg` has the icon class: `Untranslated` `lucide-circle` `bg-paper`; `Drafted` `lucide-triangle` `bg-indigo-tint`; `Accepted` `lucide-square` `bg-indigo-tint`; `Reviewed` `lucide-diamond` `bg-indigo-tint`; `Approved` `lucide-circle-check` `bg-moss-tint`; `Orphaned` `lucide-hexagon` `bg-paper`.
  - `Approve shows only on a row that can be approved`: rows `line(0)` (translation null), `line(1, { translation: 'Hi', status: 'approved' })`, `line(2, { translation: 'Hi', status: 'orphaned' })`, `line(3, { translation: 'Hi', ...qcError })`, `line(4, { translation: 'Hi', status: 'accepted' })`: exactly one `Approve` button, and its `closest('[data-index]')` has `data-index="4"`.
  - Review Focus 5, `a row with QC warning, flag and note keeps three marks, the pill and Approve`: `line(0, { translation: 'Hi', qc_status: 'warning', qc_issues: [{ rule: 'R', message: 'Long row', severity: 'warning' }], flags: [{ note: 'Check tone' }], note: 'Kept honorific' })` shows `getByRole('img', { name: 'QC warning: Long row' })`, `'Flagged: Check tone'`, `'Agent note: Kept honorific'`, the `Drafted` pill and the `Approve` button.
  - Active row: change the existing `toContain('border-l-indigo')` to `toContain('border-l-indigo-solid')`; add `the active row's English box has the indigo-line border`: with `activeId: 1`, `boxes()[1]` has `border-indigo-line` and `boxes()[0]` has `border-rule`.
  - `compact sets the grid's minimum width, the full grid does not`: `container.querySelector('.min-w-\\[770px\\]')` is not null with `compact: true` and null without.

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/lines/LineGrid.test.tsx`
Expected: the pill, active-box and `border-l-indigo-solid` tests FAIL; the Approve-rule, marks and min-width tests pass (they pin today's behaviour).

- [ ] **Step 3: Implement.**
  - `StateCell`: `<div className="flex flex-col items-start gap-1.5">`; first row `<div className="flex flex-wrap items-center gap-1.5">` with `<Pill tone={tone} icon={Icon}>{label}</Pill>` and the same four `Mark`s, in the same order and with the colours U1a left them (ochre ones are `text-ochre-ink`), as today; the Approve button and its condition are unchanged (`${secondaryButton} h-6 px-2 text-meta`). The State column stays 170px; marks that do not fit wrap under the pill. Remove `color` from `STATUS`.
  - Rows: the active row is `border-l-indigo-solid bg-indigo-tint` (the 3px bar and tint as today, the bar now a solid fill); the textarea is `rounded-control border bg-input p-2 text-body` with `border-indigo-line` on the active row and `border-rule` otherwise (pass `active` into `RowCells`); the header row is 36px (`h-9 items-center`, replacing `py-2`). `ROW_HEIGHT` stays 64: it is only the estimate and floor (rows are measured), and the State cell is 22px pill + 6px gap + 24px button = 52px, the textarea's `min-h-[52px]`, so the row does not grow.
  - The grid's own root keeps `h-full min-h-0` and gains `flex-1` (it now sits in a card that is a flex column, Task 6). Add a comment on `min-w-[770px]`: `208 rail + 360 pane + 32 page padding + 2 card border + 770 = 1372px`.

- [ ] **Step 4: Run to verify they pass**

Run: `cd frontend && npx vitest run src/components/lines && npm run lint`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/lines/LineGrid.tsx frontend/src/components/lines/LineGrid.test.tsx
git commit -m "feat: State column with a status pill, Approve rules unchanged"
```

---

### Task 6: The 360px inspector and the All lines page

**Files:**
- Modify: `frontend/src/components/lines/LineInspector.tsx`, `frontend/src/components/lines/FilterBar.tsx`, `frontend/src/pages/AllLinesPage.tsx`
- Test: `frontend/src/pages/AllLinesPage.test.tsx`

**Interfaces:**
- Consumes: `Card`, `MessageWindow` (Task 1, default size), `LineGrid` props `activeId`, `compact`, `onActivate`, `onLineChange` (unchanged).
- Produces: `LineInspector` keeps its props; its `aside` is `w-[360px]`. `AllLinesPage` keeps `{ slug; initialRect? }` and renders the page column (title row, filters, a `Card as="section" aria-label="Lines"` around the grid) and, to its right, the inspector as a full-height pane.

- [ ] **Step 1: Write the failing tests** in `AllLinesPage.test.tsx`; keep every existing test. Change the Review Focus 2 caption assertion to `Fits in 1 of 3 lines, longest row 17 of 60`. Add:
  - `the inspector is 360px, flat, and its message window is the 11px pane size`: after activating `line(0, { translation: 'Draft translation', preview: { lines: ['Draft translation'], fits: true, chars_per_line: 60, lines_per_box: 3 } })`, the `Line inspector` has class `w-[360px]` and not `w-[340px]`, and `screen.getByTestId('message-text').parentElement` has `text-[11px]`.
  - `the grid sits in the Lines card, the inspector beside it`: `card = getByRole('region', { name: 'Lines' })` contains the `Speaker` column header and a row's English box; once the inspector is open it does not contain it, and the `All lines` heading is in neither.

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/pages/AllLinesPage.test.tsx`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement `LineInspector`**: `aside` classes `flex w-[360px] shrink-0 flex-col gap-4 overflow-y-auto border-l border-rule bg-surface px-3 py-4`; the content, order and behaviour are unchanged (close button, `MessageWindow` not for an orphaned line, History, card). Update its doc comment.

- [ ] **Step 4: Implement `AllLinesPage`.** Root `<div className="flex h-full min-h-0">`. Page column `<div className="flex min-h-0 min-w-0 flex-1 flex-col gap-3 p-4">`: the title row (the same `h2` and hint paragraph, no border), `FilterBar`, then `<Card as="section" aria-label="Lines" className="flex min-h-0 flex-1 flex-col overflow-hidden">` holding `LineGrid` with today's props. Then the inspector when open, as the root's second child, so it spans the full height beside the title and filters (spec 2.1: docked panes are flat and touch the window edge). State, `onActivate`, `onLineChange`, the frozen copy and the characters load are unchanged. In `FilterBar`, `control` becomes `h-8 rounded-control border border-rule bg-input px-2 text-body placeholder:text-muted` (the inputs use `input`, and placeholders use `muted`, spec 2.1).

- [ ] **Step 5: Run everything**

Run: `cd frontend && npm test && npm run lint && npm run build`
Expected: PASS. The grid scrolls sideways below a window of about 1372px (see the Task 5 comment); jsdom has no layout, so Task 7's e2e is the real-browser check.

- [ ] **Step 6: Commit**

```bash
git add frontend/src
git commit -m "feat: 360px line inspector and the All lines page in cards"
```

---

### Task 7: Real-browser checks, final run and docs

**Files:**
- Modify: `frontend/e2e/smoke.spec.ts`, `AGENTS.md`, `docs/superpowers/plans/2026-10-23-master-plan.md`

**Interfaces:**
- Consumes: the regions `Live log entries`, `File list`, `Line inspector` and the heading `Live log` (Tasks 2, 3 and 6).

- [ ] **Step 1: Extend the e2e smoke** (`smoke.spec.ts`; the three checks jsdom cannot make). After `Run pipeline` is clicked and before `Verbose`, add `await expect(page.getByRole('heading', { name: 'Live log' })).toBeVisible()` and `await expect(page.getByRole('region', { name: 'File list' })).toBeVisible()`. After `Accepted 5 lines` is visible, add: `expect(await page.locator('main').evaluate((el) => el.scrollHeight <= el.clientHeight)).toBe(true)` with the comment `the page does not scroll; the log and the file list do`. After the Needs you edit (`Nothing needs you`) and before the Patch link, open All lines: click `getByRole('link', { name: 'All lines' })`, click `getByRole('textbox', { name: /^English, line/ }).first()`, then `pane = page.getByRole('complementary', { name: 'Line inspector' })`, `await expect(pane).toBeVisible()` and `expect((await pane.boundingBox())?.width).toBeCloseTo(360, 0)`.

- [ ] **Step 2: Run every suite**

Run: `cd frontend && npm test && npm run lint && npm run build && npm run e2e`, and `cd backend && .venv/bin/python -m pytest -q`.
Expected: all PASS; note both test counts (the backend is untouched, so its count should equal AGENTS.md's).

- [ ] **Step 3: Commit the e2e change**

```bash
git add frontend/e2e/smoke.spec.ts
git commit -m "test: e2e checks the Live log, a page that does not scroll and the 360px inspector"
```

- [ ] **Step 4: Update the docs** (no owner field check in this part; the owner checks on D.C.5 after U1e2). Do not touch the spec: its Status line is changed only by U1e2, and section 2.4 already says about 1370px.
  - Master plan: in its `### U1 UI redesign (Paper Soft)` section mark the U1b bullet done with today's date and add a Built line: Live log, separate scrolls (log and Files each scroll, This run fixed), Files "x of y" and "n of N done", the State pill, the 360px inspector, the longest-row caption, `MessageWindow size`, the sideways-scroll threshold of about 1372px, and the e2e checks. Link this plan.
  - `AGENTS.md`: under Done add U1b (the UI redesign's U1a and U1b are done; the owner checks on D.C.5 after U1e2); set Next to **U1c** (Settings, plan `docs/superpowers/plans/2026-10-25-ui-redesign-u1c-settings.md`), then U1d1, U1d2, U1e1, U1e2, then M2c (the owner chose on 2026-10-25 to do the redesign before M2c); refresh the test counts with the numbers measured in Step 2 (do not invent numbers); under "Known limits" add that the Files list is placed on the running file once per run and does not follow it afterwards, and that the All lines grid scrolls sideways below a window of about 1372px. Leave "Owner's standing rules" alone.

- [ ] **Step 5: Commit the docs**

```bash
git add docs AGENTS.md
git commit -m "docs: U1b done"
```

---

## Calls made in this plan (the owner may overrule)

- Stage chips move into the Live log's single header bar (as in the mock), which wraps at narrow widths; log entries keep today's rows instead of the mock's per-entry cards.
- The Files list is placed on the running file once per run (the first unfinished file, 80px below the top) and never follows it afterwards; the header and the rows share one done rule, `processed >= total`.
- The inspector's side padding is 12px (the mock has 16px) so a 46-character row fits at 11px without sideways scroll; the inspector spans the full page height, and the title and filters move into the page column.
- The sideways-scroll threshold is about 1372px (208 rail + 360 pane + 32 page padding + 2 card border + 770 grid; the spec says about 1370px). `ROW_HEIGHT` stays 64 and the State column stays 170px.
- Run buttons use the shared `primaryButton` and `secondaryButton`; the Run strip groups numbers with `toLocaleString('en-US')`.
