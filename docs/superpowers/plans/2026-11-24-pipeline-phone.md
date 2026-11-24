# Pipeline Page on a Phone Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the Pipeline page usable at 720 px and below (one view at a time: Live log or This run), and drop the project-wide accepted and in-triage totals from the stage strip at every width.

**Architecture:** CSS-only switching at the shell's `max-[720px]:` breakpoint, as Scripts does: the desktop markup stays, phone-only pieces (`RunStatus`, `StageList`, `RunViewSwitch`) render with `hidden max-[720px]:…`, and the view switch adds `max-[720px]:hidden` to the card it hides. Stage text helpers move from `PipelineStrip.tsx` to `stages.ts` so the strip, the status card and the stage list share them.

**Tech Stack:** React, TypeScript, Tailwind v4, Lucide, Vitest with Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-24-pipeline-phone-design.md` (mockups in `docs/superpowers/specs/assets/2026-11-24-pipeline-phone-mockup.html` and `…-pipeline-desktop-mockup.html`).

## Global Constraints

- Breakpoint: exactly `max-[720px]:` (the shell's and Scripts'). Above 720 px nothing changes except the totals removal.
- Phone page padding 16 px (`max-[720px]:p-4`), gap 12 px (`max-[720px]:gap-3`); phone header buttons 40 px tall (`max-[720px]:h-10`).
- No server change.
- UI rules: no gradients, shadows, emoji or all-caps; sentence case; colours only from the tokens (`text-indigo`, `bg-indigo-solid`, `text-moss`, `bg-moss`, `text-crimson`, `bg-step`, `bg-paper`, `border-rule`, …); Lucide icons; `Card` from `components/common/Card`.
- Exact copy: "Live log", "This run", "Stages", "stage {n} of {m}", "All {n} stages done", "{n} lines", "{a} answered by fallback ({b} blocked, {f} failed)", the switch count's hidden suffix " failed". Numbers through `toLocaleString('en-US')`.
- Tests first (RED, GREEN). Commit messages `<type>: <description>`.
- Work in a worktree: `git worktree add .worktrees/pipeline-phone -b feat/pipeline-phone main`, then `cd .worktrees/pipeline-phone/frontend && npm ci`. Other sessions commit in the main checkout. Commands below run from `frontend/`.

## Review Focus

1. Going back to Live log after This run while Auto-scroll is on must show the newest rows (a `display:none` card can come back scrolled to the top). Task 5 pins it.
2. A 360 px phone with a long batch-wait text or a long file name must not scroll the page sideways. Task 6 runs the phone checks at 360 and 390 px.
3. The failed count: 0 shows no count, 1,234 is formatted. Task 5 pins it.
4. Turning a phone or widening the window past 720 px while on This run must show both columns again: every hide on the log or sidebar is `max-[720px]:hidden`, never a plain `hidden`. Task 5 pins it.
5. A paused or stopping run on a phone: Resume and Stop share the row; "Stopping after the current chunk" spans it. Task 4 pins it.

---

### Task 1: The strip drops its totals; stage text moves to `stages.ts`

**Files:**
- Modify: `src/components/run/stages.ts`, `src/components/run/PipelineStrip.tsx`, `src/pages/RunPage.tsx` (stop passing `progress` to the strip)
- Test: `src/components/run/stages.test.ts`, `src/components/run/PipelineStrip.test.tsx`, `src/pages/RunPage.test.tsx`

**Interfaces:**
- Produces, in `stages.ts`:
  - `stageCount(s: JobStage, wait?: BatchWait | null): string | null`: the draft stage while current with a wait gives `batchWaitText(wait)`; `qc` gives `"{done} checked"`; a null total gives `null`; `rereview` gives `"{total} lines"`; otherwise `"{done} of {total}"`.
  - `stageText(s: JobStage, wait?: BatchWait | null): string`, moved from `PipelineStrip.tsx` with unchanged output: `"{label} · {count}"` in the wait case, `"{label} {count}"` when there is a count, else the label.
  - `fallbackCounts(job: JobOut | null): { answered: number; blocked: number; failed: number } | null`, moved unchanged.
  - `PipelineStrip({ job, className }: { job: JobOut | null; className?: string })`: no `progress` prop; `className` is appended to the `Card`'s classes.

- [ ] **Step 1: Write the failing tests.** In `stages.test.ts`: `stageCount` returns `'4 of 10'` for `{ key: 'review', state: 'current', done: 4, total: 10 }`, `'3,152 checked'` for qc done 3152, `null` for total null, `'3,152 lines'` for rereview total 3152, and the batch-wait text for a current draft with a wait; `stageText` gives `'Review 4 of 10'`, `'QC 3,152 checked'`, `'Fluency'` (total null). In `PipelineStrip.test.tsx`: replace `progress shows formatted accepted and in-triage totals` with `the strip shows no accepted or in-triage totals` (`queryByText(/accepted$/)` and `queryByText(/in triage$/)` are null), and drop the `progress` prop from every render. In `RunPage.test.tsx`: read the triage figure from the This run card through a helper `const inTriage = () => screen.getByText('In triage').nextElementSibling?.textContent` and change every `getByText('N in triage')` to `expect(inTriage()).toBe('N')` (and the regex reads at lines ~273 and ~331 to `Number(inTriage())`); delete the `'10 accepted'` assertion.
- [ ] **Step 2: Run** `npx vitest run src/components/run src/pages/RunPage.test.tsx`. Expected: FAIL (`stageCount` not exported, totals still shown).
- [ ] **Step 3: Implement.** Move the helpers, add `stageCount`, rebuild `stageText` from it, remove `progressBlock` and the `progress` prop, add `className`, and stop passing `progress` in `RunPage`.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Commit.** Copy the spec, both mockups and this plan from the main checkout into the worktree and commit them first (`docs: spec and plan for the Pipeline phone layout`), then `git commit -m "feat: the stage strip drops the project totals; stage text helpers move to stages.ts"`.

### Task 2: `RunStatus`, the phone's status card

**Files:**
- Create: `src/components/run/RunStatus.tsx`
- Test: `src/components/run/RunStatus.test.tsx`

**Interfaces:**
- Consumes: `stageCount`, `fallbackCounts`, `batchWait`, `currentStage` (`stages.ts`); `pipelineJudgeCounts` (`components/common/judgeCounts`).
- Produces: `RunStatus({ job, className }: { job: JobOut | null; className?: string }): JSX.Element | null`, a `Card as="section" aria-label="Run status"` laid out as a column (`flex-col`), with its display left to `className` (the page passes `hidden max-[720px]:flex`).

Rules: no job gives `null`. With no stages: "Draft" and `"{processed} of {total}"` from `stats.lines_processed` and the files' summed totals. Every stage done: a moss `Check` (`aria-label="done"`), "All {n} stages done", `"{files total} lines"` on the right, and a full moss bar. Otherwise the `current` stage (the first stage when none is current): its label (`text-indigo font-medium` while running or queued, `text-ink` otherwise), a muted "stage {i} of {n}", `stageCount` on the right, and a `role="progressbar"` (`aria-label` = label, `aria-valuenow` = done, `aria-valuemax` = total when the total is known) filled `bg-indigo-solid` while live and `bg-step` otherwise. Under it come the fallback line and the judge line, in `text-indigo text-meta`, when present.

- [ ] **Step 1: Write the failing tests:** `shows the current stage, its place and its count while running` (stages draft done 10/10, qc done, review current 4/10, fluency waiting; status running: `'Review'`, `'stage 3 of 4'`, `'4 of 10'`, the progressbar's `aria-valuenow` 4 and `aria-valuemax` 10); `a finished run says every stage is done` (`'All 4 stages done'`, `getByLabelText('done')`); `a stopped run shows the stage it stopped in without a check` (status cancelled with `finished_at`, review current: `'Review'`, `'stage 3 of 4'`, `queryByLabelText('done')` null); `a job without stages shows Draft with its line counts`; `no job renders nothing`; `fallback and judge counts show under the bar` (`summary.fallback` `{ answered: 8, blocked: 0, failed: 1 }` gives `'8 answered by fallback (0 blocked, 1 failed)'`, and the judge text equals `pipelineJudgeCounts(summary)`).
- [ ] **Step 2: Run** `npx vitest run src/components/run/RunStatus.test.tsx`. Expected: FAIL (module not found).
- [ ] **Step 3: Implement** `RunStatus` per the rules above.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Commit:** `feat: a run status card for the phone`.

### Task 3: `StageList` and the This run column on a phone

**Files:**
- Create: `src/components/run/StageList.tsx`
- Modify: `src/components/run/RunSidebar.tsx`, `src/components/run/RunFiles.tsx`
- Test: `src/components/run/StageList.test.tsx`, `src/components/run/RunSidebar.test.tsx`

**Interfaces:**
- Consumes: `stageCount`, `fallbackCounts`, `batchWait` (`stages.ts`).
- Produces:
  - `StageList({ job, className }: { job: JobOut | null; className?: string }): JSX.Element | null`: a `Card as="section" aria-labelledby="run-stages"` with the heading "Stages" (styled like "This run") and an `<ol>` with one `<li>` per stage: a moss `Check` (`aria-label="done"`) when done; for the current stage while running or queued a filled `bg-indigo-solid` dot, `text-indigo font-medium` and `aria-current="step"`; otherwise a hollow `border-step` dot in muted text. The label goes left, `stageCount` right, and the fallback line sits under the list. No stages gives `null`.
  - `RunSidebar({ job, progress, className }: { job: JobOut | null; progress: Progress | null; className?: string })`: renders `<StageList job={job} className="hidden max-[720px]:block" />` first; the aside gets `max-[720px]:overflow-y-auto` plus `className`.
  - `RunFiles`: its card gets `max-[720px]:flex-none` and its `ScrollRegion` `max-[720px]:overflow-visible`, so on a phone the column scrolls as one.

- [ ] **Step 1: Write the failing tests:** `lists every stage with its count and marks done and current ones` (4 stages give 4 `listitem`s inside the Stages section, 2 `done` labels, review's item has `aria-current="step"` and contains `'4 of 10'`); `a paused run marks no stage current`; `no stages renders nothing`. In `RunSidebar.test.tsx`: `on a phone the column shows the stage list and scrolls as one` (the Stages section has classes `hidden` and `max-[720px]:block`; the aside has `max-[720px]:overflow-y-auto`; the Files section has `max-[720px]:flex-none`).
- [ ] **Step 2: Run** `npx vitest run src/components/run/StageList.test.tsx src/components/run/RunSidebar.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement** `StageList` and the `RunSidebar` and `RunFiles` classes.
- [ ] **Step 4: Run** the same command plus `npx vitest run src/components/run`. Expected: PASS.
- [ ] **Step 5: Commit:** `feat: a vertical stage list in the This run column on a phone`.

### Task 4: Header, Reference note and log toolbar fit a phone

**Files:**
- Modify: `src/components/run/RunHeader.tsx`, `src/components/run/SetupNote.tsx`, `src/components/run/ActivityLog.tsx`
- Test: `src/components/run/RunHeader.test.tsx`, `src/components/run/SetupNote.test.tsx`, `src/components/run/ActivityLog.test.tsx`

**Interfaces:** CSS classes only; no new props.

Classes: in `RunHeader`, the elapsed span gets `max-[720px]:basis-full`; the buttons' container gets `max-[720px]:ml-0 max-[720px]:w-full`; each button from the `button()` helper gets `max-[720px]:h-10 max-[720px]:flex-1 justify-center`; the "Stopping after the current chunk" text gets `max-[720px]:w-full`; the checkbox row gets `max-[720px]:flex-col max-[720px]:items-start`. In `SetupNote`, the outer div gets `max-[720px]:flex-col max-[720px]:items-start gap-1`. In `ActivityLog`, the "Live log" `h2` gets `max-[720px]:sr-only` (it stays the section's label), and the stage chips' div gets `max-[720px]:order-last max-[720px]:w-full max-[720px]:flex-nowrap max-[720px]:overflow-x-auto`, with `shrink-0` on each chip.

- [ ] **Step 1: Write the failing tests:** `on a phone Pause and Stop share a full-width row of tall buttons` (both buttons have `max-[720px]:h-10` and `max-[720px]:flex-1`; their parent has `max-[720px]:w-full`); `on a phone a paused run's Resume and Stop share the row` (the same classes on Resume); `on a phone the stopping text spans the row`; `on a phone the elapsed time takes its own line`; `on a phone the accepted-lines boxes stack`; `on a phone the Reference note stacks its link under the text`; `on a phone the stage chips scroll sideways on their own row` and `the Live log title stays as the section's label but is visually hidden on a phone` (`getByRole('region', { name: 'Live log' })` still resolves).
- [ ] **Step 2: Run** `npx vitest run src/components/run`. Expected: FAIL on the new tests.
- [ ] **Step 3: Implement** the classes.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Commit:** `feat: the Pipeline header, Reference note and log toolbar fit a phone`.

### Task 5: The Live log / This run switch and the page wiring

**Files:**
- Create: `src/components/run/RunViewSwitch.tsx`
- Modify: `src/components/run/ActivityLog.tsx`, `src/pages/RunPage.tsx`
- Test: `src/components/run/RunViewSwitch.test.tsx`, `src/components/run/ActivityLog.test.tsx`, `src/pages/RunPage.test.tsx`

**Interfaces:**
- Consumes: `RunStatus` (Task 2), `RunSidebar` `className` (Task 3), `PipelineStrip` `className` (Task 1).
- Produces:
  - `type RunView = 'log' | 'run'` and `RunViewSwitch({ view, onChange, failed, className }: { view: RunView; onChange: (view: RunView) => void; failed: number; className?: string }): JSX.Element`: a `div role="group" aria-label="Show"` styled as two equal segments (`grid grid-cols-2`, the `Decisions/Errors/Verbose` segment style at `h-8`), with buttons "Live log" and "This run" carrying `aria-pressed`. When `failed > 0`, "Live log" is followed by `{' '}<span className="… text-crimson font-semibold">{failed.toLocaleString('en-US')}<span className="sr-only"> failed</span></span>`. The `className` sets its display (the page passes `hidden max-[720px]:grid`).
  - `ActivityLog` gains `shown?: boolean` (default `true`): when it turns true while Auto-scroll is on, the log region scrolls to its bottom.
  - `RunPage`: `useState<RunView>('log')`, not remembered. `failed = run.events.filter((e) => e.kind === 'failed').length`. The root gets `max-[720px]:p-4 max-[720px]:gap-3`. The strip gets `max-[720px]:hidden`; `<RunStatus job className="hidden max-[720px]:flex" />` and the switch sit after it. The two-column grid gets `max-[720px]:flex max-[720px]:flex-col`. The log gets `max-[720px]:hidden` when the view is `run`, plus `shown={view === 'log'}`. The sidebar gets `max-[720px]:flex-1`, plus `max-[720px]:hidden` when the view is `log`.

- [ ] **Step 1: Write the failing tests.** `RunViewSwitch.test.tsx`: `the pressed button follows the view and a click asks for the other`; `no failed events shows no count` (the button's name is exactly `'Live log'`); `failed events show a formatted count` (1234 gives the name `'Live log 1,234 failed'`). `ActivityLog.test.tsx`: `showing the log again scrolls it to the newest row while Auto-scroll is on` (give the region a `scrollHeight` of 500 with `Object.defineProperty`, rerender with `shown={false}`, set `scrollTop = 0`, rerender with `shown`, and expect `scrollTop` to be 500). `RunPage.test.tsx`: `on a phone the switch shows one view at a time` (a running job with one `failed` event: the `'Live log 1 failed'` button is pressed; the Live log region has no `max-[720px]:hidden` and the This run section's aside has it; after clicking "This run" the classes swap); `the phone hides are phone-only` (neither the Live log region nor the aside ever carries a plain `hidden` class); `the strip is hidden on a phone and the status card shown` (the Run status section has `hidden` and `max-[720px]:flex`).
- [ ] **Step 2: Run** `npx vitest run src/components/run src/pages/RunPage.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement** `RunViewSwitch`, the `shown` effect and the `RunPage` wiring.
- [ ] **Step 4: Run** the same command, then `npm test`. Expected: PASS (the known `NeedsYou.test.tsx` "falls back to All" flake may fail; rerun it alone).
- [ ] **Step 5: Commit:** `feat: a Live log / This run switch shows one Pipeline view at a time on a phone`.

### Task 6: Phone layout checks, then docs

**Files:**
- Modify: `e2e/layout.spec.ts` (inside `test.describe('on a phone')`, beside the Scripts checks), `AGENTS.md`, `docs/superpowers/plans/2026-10-23-master-plan.md`, and the spec's status line
- Test: `e2e/layout.spec.ts`

- [ ] **Step 1: Write the checks:** for each width in `[360, 390]`, theme in `['light', 'dark']` and view in `['log', 'run']`, `Pipeline ${view} view fits at ${width}px in ${theme}`. Open the session with the existing `session(page)` helper (set the viewport to the width after it), go to `/p/layout/pipeline`, set `data-theme`, and click `This run` for the run view. Then expect: page overflow `scrollWidth - clientWidth <= 2`; the Run status section visible; the shown card (`getByRole('region', { name: 'Live log' })`, or the Stages section) at least `width - 2 * 16 - 1` wide; for the log view, the Live log card's top below the switch's bottom and its bottom at most the viewport height; for the run view, the file list region's `scrollHeight - clientHeight <= 1` (no inner scroll); `expect(await sweep(page)).toEqual([])`.
- [ ] **Step 2: Run** `npm run build && npx playwright test e2e/layout.spec.ts -g "Pipeline"`. Expected: the new checks pass. Fix any layout they catch in the owning component, not in the test.
- [ ] **Step 3: Run** the whole set: `npm test`, `npm run build`, `npm run lint` (only the three existing warnings), and `npx playwright test e2e/layout.spec.ts` (the known `log prose stays whole while paths wrap inside a narrow pane` failure aside). Record the counts.
- [ ] **Step 4: Update the docs.** Spec status line: built. `AGENTS.md` "Where the plan stands": a dated entry with the branch, the commits, the test counts, and the field check: on the owner's phone during a real run, Pause, Resume and Stop work, the log follows new rows and comes back at the newest row after This run, This run scrolls as one, Light and Dark; on desktop the strip shows no totals. Master plan: the same status, one line.
- [ ] **Step 5: Commit:** `test: Pipeline phone layout checks` for the e2e file, then `docs: status of the Pipeline phone layout`.
