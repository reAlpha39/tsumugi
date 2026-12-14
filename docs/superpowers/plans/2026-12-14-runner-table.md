# Runner table with a popup editor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the runner cards on Settings > Pipeline and runners with a paged, read-only table, and edit or add each runner in a popup that saves that runner on its own.

**Architecture:** Frontend only. The pure form logic now inside `RunnerEditor.tsx` moves to `components/settings/runners/runnerForm.ts`. Two new components are built on it: `RunnerTable` (rows and pager) and `RunnerDialog` (the popup). `RunnerEditor` shrinks to the header and the save calls, and it holds which popup is open. The Projects pager and its paging helpers move to `components/common/` so both lists share them. The server is unchanged: a popup save sends the whole saved list through `putRunners` with one runner replaced, appended or left out.

**Tech Stack:** React 19, TypeScript, Tailwind v4 (container queries), Lucide, Vitest + Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-14-runner-table-design.md`. Mockups (git-ignored): `.superpowers/runner-table/popup.html`, `mockup.html`.

Work on branch `feat/runner-table` in a worktree (other sessions commit in the main checkout). Fresh worktree setup: `cd frontend && npm ci`.

## Global Constraints

- No server change. Calls: `putRunners(RunnerUpdate[])`, `putRunnerKey(name, key)`, `deleteRunnerKey(name)` from `services/api.ts`.
- UI rules: no gradients or shadows; no emoji or sparkle icons; no all-caps; IBM Plex Sans; flat cards (`Card`), 6px controls, pills. Light and Dark both. No new explainer lines. The existing hint copy is carried over verbatim: the agy model hint, `REASONING_HINT`, the JSON mode and Structured output hints, `BATCH_LABEL`, and the Lines per call `title`.
- Stage slot keys and labels, in this order: `draft` Draft, `autofix` Auto-fix, `review` Review, `fluency` Fluency, `escalate` Escalate, `judge` Judge, `fallback` Fallback, `prepare` Reference, `extract` Extract. A pill shows only when the slot names the runner (an empty Auto-fix slot shows no pill).
- Defaults for a new runner: kind API, timeout `120` (`API_TIMEOUT`; agy `600`, `AGY_TIMEOUT`), parallel `2`, lines per call `30`, JSON mode on, reasoning Default.
- Pager: sizes `10, 25, 50, 100`, default `25`. The runner size is stored in `localStorage` under `tsumugi.runners.pageSize`; the Projects key stays `tsumugi.projects.pageSize`. The page is not in the address.
- Table breakpoints are container widths: `@max-[960px]` folds Reasoning and the three number columns into the model cell; `@max-[720px]` stacks rows. The popup is full screen at viewport `max-[720px]`.
- The page footer copy stays: "Changing a runner's endpoint or kind, or removing it, deletes its stored key."
- Tests first. Commit messages `<type>: <description>`. Never commit `tools/VNTextPatch/names.xml`.

## Review Focus

1. **Double-clicking Save, or pressing Enter twice,** sends one `putRunners`. Pinned in Task 5.
2. **A key that fails after the runner saved:** the runner stays saved. The popup stays open with "Key not saved: …" on the key field, and a second Save sends the key only once. Pinned in Task 5.
3. **Removing the only runner on the last page** moves to the page before it. A page past the end never shows an empty table. Pinned in Task 3 (`pageOf` clamps) and Task 5.
4. **Escape while a save is in flight** does nothing. Escape while the discard or remove question shows goes back to editing, without closing. Pinned in Task 4.
5. **A name that differs from another runner's only in case** is refused in the popup before any request. The server refuses it anyway ("runner names must be unique"). Pinned in Task 2.

---

### Task 1: Shared pager

**Files:**
- Create: `src/components/common/paging.ts` (move `PAGE_SIZES`, `DEFAULT_PAGE_SIZE`, `Page`, `pageOf`, `pageWindow` from `projectList.ts`)
- Create: `src/components/common/Pager.tsx` (move `ProjectsPager.tsx`, rename the component `Pager`)
- Create: `src/components/common/usePageSize.ts` (move from `components/projects/`, take the storage key)
- Move tests: the `pageOf` and `pageWindow` cases from `projectList.test.ts` go to `src/components/common/paging.test.ts`; `usePageSize.test.ts` moves beside the hook
- Modify: `src/components/projects/projectList.ts`, `src/pages/ProjectsPage.tsx`, and any other importer (`grep -rlE "pageOf|pageWindow|usePageSize|ProjectsPager|PAGE_SIZES" src e2e`)
- Delete: `src/components/projects/ProjectsPager.tsx`, `src/components/projects/usePageSize.ts`

**Interfaces:**
- Produces: `pageOf<T>(items: T[], page: number, size: number): Page<T>`, `pageWindow(page, pages)`, `PAGE_SIZES`, `DEFAULT_PAGE_SIZE`. `Pager` takes the same props as `ProjectsPager`. `usePageSize(storageKey: string): [number, (size: number) => void]`.

- [ ] **Step 1: Write the failing test.** In `usePageSize.test.ts`, add `test('keeps each list's size under its own key')`. It calls `usePageSize('a')` and sets 50, then reads `usePageSize('b')`. Expect `25` for b, and `localStorage.getItem('a') === '50'`. Point the existing cases at `'tsumugi.projects.pageSize'`.
- [ ] **Step 2: Run** `npx vitest run src/components/common/usePageSize.test.ts`. Expected: FAIL (module not found).
- [ ] **Step 3: Move the files.** Make the key a parameter and update the imports. `ProjectsPage` calls `usePageSize('tsumugi.projects.pageSize')` and renders `<Pager … />`. This is a move only; no markup changes.
- [ ] **Step 4: Run** `npx vitest run src/components/common src/components/projects src/pages/ProjectsPage` and then `npm run build`. Expected: PASS, and the build is clean.
- [ ] **Step 5: Commit** `refactor: move the Projects pager to common for reuse`

### Task 2: Runner form logic

**Files:**
- Create: `src/components/settings/runners/runnerForm.ts`
- Test: `src/components/settings/runners/runnerForm.test.ts`

**Interfaces:**
- Produces:
  - `interface RunnerDraft`: the fields of today's `Row` minus `id` and `saved`. That is `name`, `type`, `base_url`, `model`, `json_mode`, `structured_output`, `max_concurrency: string`, `chunk_size: string`, `timeout_s: string`, `reasoning`, `batch`, `key`, `replacing`, `keyError`. It must satisfy `KeyRow` from `RunnerKeyField.tsx` once `saved` is added.
  - `type DraftField = 'name' | 'max_concurrency' | 'chunk_size' | 'timeout_s'`
  - `newDraft(): RunnerDraft` (defaults from Global Constraints)
  - `draftOf(view: RunnerView): RunnerDraft`
  - `withKind(d: RunnerDraft, type: RunnerConfig['type']): RunnerDraft`: today's rules, moved as they are
  - `sameDraft(a: RunnerDraft, b: RunnerDraft): boolean`: compares every field except `keyError` and `replacing`. A typed key counts as a change.
  - `validateDraft(d: RunnerDraft, otherNames: string[]): Partial<Record<DraftField, string>>`
  - `toUpdate(d: RunnerDraft, saved: RunnerView | null): RunnerUpdate`: today's `toConfigs` body for one row, with `previous_name` when renamed
  - `viewToUpdate(v: RunnerView): RunnerUpdate`: a saved runner sent back unchanged
  - `isOpenRouter(url: string): boolean` (moved)
  - `STAGE_LABELS: readonly (readonly [string, string])[]` (Global Constraints order)
  - `usedBy(name: string, stageRunners: Record<string, string>): string[]`: labels in `STAGE_LABELS` order
  - `hostOf(url: string): string`: the URL's host, or the raw text if it does not parse

- [ ] **Step 1: Write the failing tests.** Move every `withKind` and `toConfigs` case from `RunnerEditor.test.tsx` into this file, rewritten for one draft. Add these:
  - `validateDraft` gives `{ name: 'Give the runner a name.' }` for an empty or spaces-only name.
  - A name equal to another runner's except for case (`'Fake'` against `['fake']`) gives `{ name: 'Another runner has this name.' }`.
  - Parallel `'9'` or `'1.5'` gives `{ max_concurrency: 'Parallel must be a whole number from 1 to 8.' }`.
  - Timeout `''` or `'0'` gives `{ timeout_s: 'Timeout must be more than 0 seconds.' }`.
  - Lines `'101'` gives `{ chunk_size: 'Lines per call must be 1 to 100.' }`.
  - A valid draft gives `{}`.
  - `usedBy('x', { draft: 'x', prepare: 'x', review: 'y', autofix: '' })` equals `['Draft', 'Reference']`.
  - `toUpdate` on a renamed saved runner carries `previous_name`. On an agy draft it sends `base_url: null, json_mode: true, structured_output: false, reasoning: 'default', batch: false`.
  - `viewToUpdate(view)` drops `has_key` and has no `previous_name`.
  - `sameDraft(draftOf(v), { ...draftOf(v), key: 'k' })` is false.
- [ ] **Step 2: Run** `npx vitest run src/components/settings/runners/runnerForm.test.ts`. Expected: FAIL (module not found).
- [ ] **Step 3: Implement `runnerForm.ts`.** Move the constants and helpers out of `RunnerEditor.tsx` (leave `RunnerEditor` compiling by importing them).
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Commit** `refactor: runner form logic in its own module`

### Task 3: Runner table

**Files:**
- Create: `src/components/settings/runners/RunnerTable.tsx`
- Test: `src/components/settings/runners/RunnerTable.test.tsx`

**Interfaces:**
- Consumes: `usedBy`, `hostOf` (Task 2); `pageOf`, `Pager` (Task 1).
- Produces: `RunnerTable(props: { runners: RunnerView[]; stageRunners: Record<string, string>; flash: string | null; page: number; size: number; onPage: (page: number) => void; onSize: (size: number) => void; onEdit: (name: string, opener: HTMLElement) => void }): JSX.Element`

The layout follows the spec's "Table" section and the mockup:
- The table sits in a `Card` with `@container` and `p-0`.
- Headings: Name, Model, Parallel, Lines, Timeout (right-aligned), Reasoning, Used by, and an `sr-only` Actions.
- Name cell: the name, then a meta line `API · <host>` or `AGY`.
- Model cell: the model, then a meta line of `JSON`, `Schema` (only with JSON on), `Batch`, and `Key saved` / `No key` (API only), joined by ` · `. There's no line when it would be empty. At `@max-[960px]` it also shows ` · <Reasoning> reasoning` and a second line `Parallel 1 · Lines 30 · Timeout 600s`.
- Reasoning shows `–` on an agy row.
- Used by: indigo `Pill`s, or `–`.
- Each Edit button has `aria-label={`Edit ${name}`}`.
- The `flash` row is tinted `bg-moss-tint`.
- Stacking at `@max-[720px]` reuses the `ProjectsTable` cell classes (`CELL`, `FULL`).
- With no runners, show `<p className="text-muted">No runners yet.</p>` and no table or pager.

- [ ] **Step 1: Write the failing tests.**
  - `'lists each runner with its settings'`: two runners (one agy, one OpenRouter API with JSON, Schema, a key and Medium reasoning). Expect the cells and texts `AGY`, `API · openrouter.ai`, `JSON · Schema · Key saved`, `Medium`, `–`.
  - `'Used by names every slot holding the runner'`: `stageRunners { draft: 'a', escalate: 'a', prepare: 'a' }` gives pills `Draft`, `Escalate`, `Reference` in that row.
  - `'pages at the chosen size'`: 11 runners, size 10, page 2. One row shows, and the range reads `11–11 of 11`.
  - `'a page past the end shows the last page'`: 11 runners, size 10, page 5. The range reads `11–11 of 11`.
  - `'Edit hands the runner name and button to onEdit'`.
  - `'no runners shows the empty note and no pager'`.
- [ ] **Step 2: Run** `npx vitest run src/components/settings/runners/RunnerTable.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement `RunnerTable.tsx`.**
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat: runner table with paging`

### Task 4: Runner popup

**Files:**
- Create: `src/components/settings/runners/RunnerDialog.tsx`
- Test: `src/components/settings/runners/RunnerDialog.test.tsx`

**Interfaces:**
- Consumes: Task 2 (`RunnerDraft`, `newDraft`, `draftOf`, `withKind`, `sameDraft`, `validateDraft`, `isOpenRouter`); `RunnerKeyField`.
- Produces: `type SaveOutcome = 'saved' | 'failed' | { keyError: string; saved: RunnerView }`, and

```ts
RunnerDialog(props: {
  saved: RunnerView | null         // null: Add runner
  otherNames: string[]
  usedBy: string[]
  onSave: (draft: RunnerDraft) => Promise<SaveOutcome>
  onRemove: () => Promise<boolean>
  onClearKey: () => Promise<void>
  onClose: () => void
  onDirtyChange?: (dirty: boolean) => void
}): JSX.Element
```

Behaviour, from the spec's "Popup" section:
- **Frame:** a fixed backdrop `bg-paper/70` holds a `Card` with `role="dialog"`, `aria-modal="true"` and `aria-labelledby` its heading. It is `max-w-160`, its body scrolls, and its header and footer stay put. At `max-[720px]` it fills the screen.
- **Header:** the saved name, or "Add runner", and a close button (Lucide `X`, `aria-label="Close"`).
- **Fields:** visible labels Name, Kind, Model, Parallel, Lines per call, Timeout (s), Endpoint and Reasoning (API only), JSON mode, Structured output (disabled with JSON off), the key field, and the Batch box (OpenRouter only). Then `Used by` pills.
- **Errors:** an invalid field gets `aria-invalid`, a `border-crimson` border, and its message under it through `aria-describedby`. Focus moves to the first invalid field.
- **Footer:** Remove runner (saved runners only, `dangerButton`); Cancel and Save, or Add runner for a new runner (`primaryButton`, `BusyButton`).
- **Close paths:** X, Cancel, Escape and a backdrop mousedown. Each one closes at once when `sameDraft(draft, start)`. Otherwise the footer shows the ochre question "Discard changes?" with Keep editing and Discard, and focus goes to Keep editing.
- **Remove:** shows the red question "Remove <name>?", followed by " Used by <labels joined by ', '>." when it is used, with Cancel and Remove.
- **Escape:** while a question shows, Escape goes back to editing. While busy, Escape and the close paths do nothing.
- **Focus:** Tab wraps inside the dialog. Focus starts in Name and goes back to the opener on unmount.
- **Key failure:** on a `{ keyError, saved }` outcome the dialog stays open. The new `saved` becomes its baseline, the key is cleared, `replacing` is true, and `keyError` is shown.

- [ ] **Step 1: Write the failing tests.**
  - `'Add runner opens empty with the defaults'`: Parallel 2, Lines 30, Timeout 120, JSON on, and the heading "Add runner".
  - `'Kind AGY hides the API fields and sets the agy timeout'`.
  - `'a bad value stops Save and marks the field'`: Parallel `9`. `onSave` is not called. The Parallel input has `aria-invalid="true"` and focus, and the message "Parallel must be a whole number from 1 to 8." shows.
  - `'Save hands the draft to onSave'`.
  - `'closing unchanged closes at once'`: `onClose` is called.
  - `'closing with edits asks first'`: Escape shows "Discard changes?". Keep editing keeps the edits. Discard calls `onClose`.
  - `'Escape on the question goes back to editing'`.
  - `'nothing closes while saving'`: `onSave` pending, Escape pressed, `onClose` not called.
  - `'Remove asks, naming the stages'`: `usedBy ['Fallback']` gives the text "Remove fake? Used by Fallback." Remove calls `onRemove`.
  - `'a failed key keeps the popup open with the error'`: the outcome `{ keyError: 'Key not saved: nope', saved }` keeps the dialog open and shows the error text.
  - `'reports dirty while edited'`: `onDirtyChange(true)` after typing, then `false` after Discard.
- [ ] **Step 2: Run** `npx vitest run src/components/settings/runners/RunnerDialog.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement `RunnerDialog.tsx`.**
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat: runner popup for editing and adding`

### Task 5: Editor wiring

**Files:**
- Modify: `src/components/settings/RunnerEditor.tsx` (rewrite: header, table, dialog, save calls; well under 200 lines)
- Modify: `src/pages/settings/PipelinePage.tsx`
- Test: rewrite `src/components/settings/RunnerEditor.test.tsx`. The cases already moved to Task 2 are deleted here; keep only the flow cases.

**Interfaces:**
- Consumes: Tasks 1–4.
- Produces: `RunnerEditor(props: { runners: RunnerView[]; onSaved: (runners: RunnerView[]) => void; stageRunners: Record<string, string>; onDirtyChange?: (dirty: boolean) => void })`. `PipelinePage` passes the whole `stageRunners` state. `onSaved` keeps feeding `PipelineStages`' `runners`, so its dropdowns follow every save and removal.

What `RunnerEditor` does:
- **Header:** `Runners`, the count, and Add runner. There's no Save runners button and no unsaved count. The footer note under the table stays (Global Constraints).
- **Page size and page:** `usePageSize('tsumugi.runners.pageSize')`; the page is held in `useState`.
- **Popup state:** `{ name: string | null; opener: HTMLElement } | null`.
- **Save:** `onSave(draft)`:
  1. A ref guard means a second call while one is in flight sends nothing.
  2. Send `putRunners(runners.map(viewToUpdate)` with the edited runner replaced by `toUpdate(draft, saved)`, or the new one appended.
  3. If a key was typed, send `putRunnerKey(view.name, key)`.
  4. Call `onSaved(views)` with `has_key` set when the key was stored.
  5. On success, close the popup, set `flash` to the saved name for 1200 ms, and for a new runner go to its page.
  6. If the key fails, return `{ keyError: 'Key not saved: <detail>', saved: view }`.
  7. If `putRunners` fails, `showError(detailMessage(err, 'Could not save the runner.'))` and return `'failed'`. When a key was typed, the message ends with " Runner not saved; type the key again."
- **Remove:** `putRunners` without the runner, then `onSaved` and close. If it fails, show a toast and return `false`.
- **Clear key:** `deleteRunnerKey(name)`, then `onSaved` with `has_key: false`. If it fails, show a toast.
- **Dirty:** the dialog's `onDirtyChange` goes to the page's `onDirtyChange`, so the leave-page guard covers an edited popup.

- [ ] **Step 1: Write the failing tests** (fake `putRunners`, `putRunnerKey`, `deleteRunnerKey`; `mountToaster()` and `findToast()` from `src/test/toast.tsx`):
  - `'Edit opens the popup for that runner and Save sends the list with it replaced'`: three runners, edit the second, change Parallel to 3. Expect one `putRunners` call whose second entry has `max_concurrency: 3`, while the others equal `viewToUpdate` of theirs. The popup closes, and the row shows 3.
  - `'a rename sends previous_name'`.
  - `'Add runner appends and shows the new runner on its page'`: 25 runners, add one. The table is on page 2 and shows it.
  - `'a typed key is sent after the runner, once'`.
  - `'a failed key keeps the popup open and a second Save sends only the key'` (Review Focus 2).
  - `'a double Save sends one request'` (Review Focus 1).
  - `'a failed save keeps the popup open with a toast'`.
  - `'Remove sends the list without it and closes'`.
  - `'removing the only runner on the last page shows the page before'` (Review Focus 3).
  - `'Clear key deletes the key at once'`.
  - `'the leave guard follows the popup'`: `onDirtyChange(true)` while edited, then `false` after Save.
- [ ] **Step 2: Run** `npx vitest run src/components/settings/RunnerEditor.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Rewrite `RunnerEditor.tsx` and update `PipelinePage.tsx`.**
- [ ] **Step 4: Run** `npx vitest run src/components/settings src/pages/settings`, then `npm run build` and `npm run lint`. Expected: PASS, a clean build, and only the three existing lint warnings.
- [ ] **Step 5: Commit** `feat: runners edit in a popup that saves each runner`

### Task 6: Layout check and records

**Files:**
- Modify: `e2e/layout.spec.ts` (`settings pipeline` is already swept)
- Modify: `e2e/seed.py`, only if needed to give the layout project at least two runners, one of them API with a key, so the rows show meta lines
- Modify: `AGENTS.md` ("Where the plan stands" entry), `docs/known-limits.md` (the Used by limit from the spec's "Limits")

- [ ] **Step 1: Write the failing e2e test** `test('runner table and popup fit')` for widths 390, 896 and 1440, in Light and Dark:
  - On `/p/layout/settings/pipeline`, the runner card has `scrollWidth <= clientWidth`, and every `Edit …` button is inside the card's box.
  - Click the first Edit. The dialog is inside the viewport, there is no sideways page scroll, and the Save button is visible (at 390 px, after scrolling the dialog body to the end).
  - Escape closes it.
- [ ] **Step 2: Run** `npm run build && npx playwright test e2e/layout.spec.ts -g "runner table"`. Expected: it fails before the seed or spec additions settle (or passes at once if Task 5 already fits; then check it does fail when the Edit column is forced wider, and revert that).
- [ ] **Step 3: Make it pass.** Seed any data needed and fix any overflow found in `RunnerTable` or `RunnerDialog`.
- [ ] **Step 4: Run** `npx playwright test e2e/layout.spec.ts` and `npm test`. Expected: all pass, apart from the known flakes named in `AGENTS.md`.
- [ ] **Step 5: Record.** Add an AGENTS.md entry (branch, what changed, test counts, field check: on the owner's link, edit, add and remove a scratch runner in Light and Dark at 896 and 1440 px and on a phone, and confirm the stage dropdowns follow a rename). Add the limit to `docs/known-limits.md`.
- [ ] **Step 6: Commit** `test: runner table and popup layout check` and `docs: runner table recorded`.
