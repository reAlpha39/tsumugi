# U2b: Compact layout, content components — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The components inside panes adapt to their own width: the message window scales its font, context rows, All lines rows and log rows stack when narrow, History headers wrap, and the Logs and Run headers stop crowding.

**Architecture:** Container queries on the pane each component sits in (`@container` on the nearest pane, `@max-[Npx]:` / `@min-[Npx]:` on the component), so the same rule serves Wide and Compact. The All lines grid keeps its virtualiser; rows are already measured (`ref={virtualizer.measureElement}`), so stacked rows only change classes.

**Tech Stack:** React 19, Tailwind 4, @tanstack/react-virtual, vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-10-29-compact-layout-design.md`. Depends on U2a (the sweep `frontend/e2e/layout.spec.ts`, `PAGES`, `sweep`).

## Global Constraints

- Same as U2a: base classes = Compact, `xl:` = Wide (1280 px); container queries where a component depends on its own width; no second copy of a component; nothing hidden; owner UI rules; no new dependencies; every subagent on sonnet.
- Message window font: from 11 px (`pane`) / 12 px (`wide`) down to a floor of 9 px; below the floor it scrolls sideways as now. Rows and the fit caption never change.
- Context grid stacks below about 520 px of its container; All lines rows stack when the grid is narrower than its column layout needs (today 770 px with the inspector open, 890 px closed).
- Text never breaks mid-word except a path or id with no spaces.

## Review Focus

- A 60-character box (dc5fl's default) in the 360 px inspector: font at the 9 px floor, the box scrolls, the caption still reads "Fits in ... of 60" (Task 1 test).
- Alt+Up / Down and `?line=` in stacked All lines rows: the next row's English textarea gets focus and the target row is scrolled into view with rows of different heights (Task 4 test).
- A selected (current) context row narrow: it stacks like the others with its own padding (Task 2 test).
- A log event with a note or a diff under a stacked row: the note lines up under the message, not at a fixed 144 px indent (Task 5 test).
- A run with no stats in Logs: the Average reply cell shows one value, the token and cost lines move to their own cells (Task 6 test).

---

## File map

- `components/lines/MessageWindow.tsx`; `components/needs/ContextGrid.tsx`, `NeedsDetail.tsx:194-200`, `components/spot/SpotCheckDetail.tsx:101-107`; `components/lines/HistoryEntryItem.tsx:40-72`; `components/lines/LineGrid.tsx`, `FilterBar.tsx`, `pages/AllLinesPage.tsx:146`; `components/run/EventRow.tsx`, `ActivityLog.tsx:53-111`, `RunHeader.tsx:118-189`; `components/logs/RunDetail.tsx:136-168`, `components/common/FilterChips.tsx`.

### Task 1: Message window scales its font

**Files:** Modify `components/lines/MessageWindow.tsx`; Test `MessageWindow.test.tsx`; e2e `layout.spec.ts` (remove the `skip` U2a put on message windows).

- [ ] **Step 1: Failing test.** The box wrapper carries `@container` and the box's font size is a CSS expression capped at the size's maximum and floored at 9 px: assert the inline style `fontSize` equals `max(9px, min(12px, calc(100cqi / (46 * 0.6))))` for `size="wide"`, `chars_per_line` 46 (and `11px` cap for `pane`); the rows and caption text are unchanged.
- [ ] **Step 2:** `npm test -- MessageWindow` FAILS.
- [ ] **Step 3: Implement** the font as `max(9px, min(<cap>, calc(100cqi / (<chars_per_line> * 0.6))))` (IBM Plex Mono's advance is 0.6 em; the builder may tune the factor and the padding allowance after measuring) on the box, with `@container` on the `w-fit max-w-full` wrapper changed to `w-full` so `cqi` measures the column. The inner `width: <n>ch` stays. `layout.spec.ts`'s `sweep` exempts a box only when its computed font size is 9 px.
- [ ] **Step 4:** Unit PASS; `npm run e2e -- layout.spec.ts`: no message window scrolls on Needs you, Spot-check or the inspector at 896 for the 46-character fixture box.
- [ ] **Step 5: Commit** `feat: message window scales to its column`.

### Task 2: Context rows stack; detail titles wrap

**Files:** Modify `components/needs/ContextGrid.tsx:21-34`, `NeedsDetail.tsx:194-200`, `components/spot/SpotCheckDetail.tsx:101-107`; Test `ContextGrid.test.tsx`, `NeedsDetail.test.tsx`, `SpotCheckDetail.test.tsx`.

- [ ] **Step 1: Failing tests.** ContextGrid rows (current row included) have `@max-[520px]:grid-cols-1` alongside `grid-cols-[64px_1fr_1fr]`; the detail `h3` no longer has `truncate` and wraps (`wrap-anywhere`, since a file name has no spaces); the header row has `flex-wrap`, so the pill drops to its own line when narrow.
- [ ] **Step 2:** FAIL. **Step 3: Implement**; the ScrollRegion parents already carry `@container`.
- [ ] **Step 4:** Unit PASS; sweep and a screenshot of the Orphaned group at 896 in the task report.
- [ ] **Step 5: Commit** `feat: context rows stack in a narrow pane`.

### Task 3: History row headers wrap

**Files:** Modify `components/lines/HistoryEntryItem.tsx:40-72`; Test `HistoryEntryItem.test.tsx`.

- [ ] **Step 1: Failing test:** the header button has `flex-wrap` and no fixed height (`min-h-[22px]` stays), `#id` keeps `ml-auto`.
- [ ] **Step 2–4:** FAIL, implement, PASS; sweep reports no clipped History button at 896.
- [ ] **Step 5: Commit** `fix: history row headers wrap`.

### Task 4: All lines rows stack; filter bar wraps evenly

**Files:** Modify `components/lines/LineGrid.tsx` (columns, header row 354-360, min width 353, `RowCells` 68-135, `StateCell` 35-57), `FilterBar.tsx:73-105`, `pages/AllLinesPage.tsx:146` (add `@container` to the grid Card); Test `LineGrid.test.tsx`, `AllLinesPage.test.tsx`.

**Interfaces:** none new; `compact` prop keeps its meaning (inspector open, Line column dropped).

- [ ] **Step 1: Failing tests.** `LineGrid.test.tsx`: the grid has no `min-w-[770px]` / `min-w-[890px]`; each row carries both the column classes and the stacked classes (`@max-[890px]:` for full, `@max-[770px]:` for compact, giving `grid-cols-1`); the column-name header row is `@max-[...]:hidden`; in stacked form the state pill sits in the speaker line and Approve in the English line (assert DOM order: speaker line contains the Pill, the English cell contains the Approve button). Alt+Down from row 0 focuses row 1's textarea with mocked rows of 64 px and 140 px (`mockViewport` from `src/test/viewport.ts`). `AllLinesPage.test.tsx`: `?line=` still selects and scrolls to the line.
- [ ] **Step 2:** FAIL. **Step 3: Implement.** Restructure `RowCells` so speaker and state share a first line in stacked form and `StateCell`'s Approve renders inside the English cell there, using container classes only (one DOM for both forms; on the column form the state cell stays the fifth column). `FilterBar`: controls `flex-1 basis-40` in a wrapping row so they line up evenly.
- [ ] **Step 4:** Unit PASS; sweep at 896 and 1024 (inspector open and closed) and at 1280 with the inspector open shows no grid scrolling; remove the `skip: ['grid']` U2a set.
- [ ] **Step 5: Commit** `feat: All lines rows stack when the grid is narrow`.

### Task 5: Log rows stack; Run header and log chips wrap

**Files:** Modify `components/run/EventRow.tsx:31,60,85-90`, `ActivityLog.tsx:53-111` (add `@container` to the log region), `components/logs/RunDetail.tsx` (log list region `@container`), `components/run/RunHeader.tsx:118-189`; Test `EventRow.test.tsx`, `ActivityLog.test.tsx`, `RunHeader.test.tsx`.

- [ ] **Step 1: Failing tests.** EventRow: the first line has `@max-[480px]:flex-wrap` and the message `@max-[480px]:basis-full`; the note/detail block's indent is `ml-36 @max-[480px]:ml-0` (no other fixed indent). ActivityLog: the chip group and Follow live are separate wrapping items (`flex-wrap`, Follow live keeps `ml-auto`). RunHeader: the two "Also ... already accepted" labels render in a row below the button row (a sibling element after the `h1` row), not inside the `ml-auto` button group.
- [ ] **Step 2:** FAIL. **Step 3: Implement.** **Step 4:** Unit PASS; screenshots of Logs Decisions and Verbose and the Run live log at 896 in the task report.
- [ ] **Step 5: Commit** `feat: log rows stack in a narrow pane`.

### Task 6: Logs figures and filter chips

**Files:** Modify `components/logs/RunDetail.tsx:136-168`, `components/common/FilterChips.tsx:52-61`; Test `RunDetail.test.tsx`, `FilterChips.test.tsx`.

- [ ] **Step 1: Failing tests.** RunDetail: figures are a `grid grid-cols-[repeat(auto-fit,minmax(9rem,1fr))]` (cells wrap whole, never words: values have `break-normal`); Average reply's cell holds only `replyText`, and two new cells "Tokens" (`tokensText`) and "Cost" (`costText`) follow it. FilterChips: chips have `min-h-[26px]` instead of `h-[26px]` and `whitespace-nowrap`.
- [ ] **Step 2:** FAIL. **Step 3: Implement.** **Step 4:** Unit PASS; sweep green on Logs at all widths; screenshot at 896 in the task report.
- [ ] **Step 5: Commit** `fix: Logs figures wrap whole cells`.

### Field check (after merge)

On D.C.5 at 896, 1024, 1280 and 1440 px in both themes: Needs you (every group), Spot-check, All lines with and without the inspector (Alt+Up / Down, `?line=`), Logs (all three views, a run with no stats), Run during a run, and the inspector's message window on dc5fl (60 x 3).
