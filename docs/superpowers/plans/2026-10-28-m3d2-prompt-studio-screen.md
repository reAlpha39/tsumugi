# M3d2 Prompt Studio screen Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Settings › Prompts screen: stage tabs, one System/User switch, the template editor beside the live prompt for one line (added text green, deleted text red), and a full-width Try it table comparing the saved template with the unsaved edit.

**Architecture:** A pure state module (`studioState.ts`) holds each stage's unsaved edit, line ids, selected row and try columns, and the Save/Discard transitions; a pure `promptMarks` diffs two rendered prompts line first and word second. Three components (`TemplateCard`, `PromptPane`, `TryCard`) render that state on `PromptsPage`, which talks to the M3d1 API.

**Tech Stack:** React 19, React Router data router, Vite, Tailwind with the Paper Soft tokens (`src/styles/tokens.css`), Lucide icons, Vitest and Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-10-28-prompt-studio-design.md` (M3d), sections 2, 3, 4.3, 4.5 to 4.7. **Needs:** M3d1 (`docs/superpowers/plans/2026-10-28-m3d1-prompt-studio-backend.md`) merged or on the same branch; its routes are the only API this plan calls.

## Global Constraints

- Tests first. Run `cd frontend && npm test`, `npm run lint` and `npm run build` before each commit.
- The owner's UI rules: IBM Plex Sans everywhere, including the template editor and the prompt pane; monospace only in the variable chips and the line ids; no gradients and no shadows (the selected row's bar is a left border, not a shadow); no emoji, robot or sparkle icons; sentence case, no all-caps labels; cards 10px radius with a 1px rule, controls 6px, status as pills; Light and Dark themes through the existing tokens only.
- Exact copy: section label `Prompts` (Translation group, after Style guide); stage tabs `Draft`, `Review`, `Fluency`, `Auto-fix`, `Escalate`; switch `System` / `User`; buttons `Save`, `Discard`, `Reset to default`, `Random lines`, `Run both` (with an unsaved edit) or `Run` (without), `Stop`; pill `Unsaved edit`; Try it columns `Line`, `Saved template`, `Unsaved edit` (`Unsaved edit, older text` when stale); prompt pane label `Prompt for line`; a cell with no entry `No usable answer`.
- No explanatory helper sentence beside the switch or under the prompt pane, and no summary line above the Try it table (the owner removed all three in the mockup).
- At most 20 line ids per try; Random lines asks the server for 5.
- Try results live in the page only; nothing is written to the server except Save.

## Review Focus

1. A long prompt (Escalate, up to 28,500 characters) typed into: the marks must not freeze the page. `promptMarks` on two 28,500-character prompts that differ in one line returns in under 200 ms in the test (Task 2).
2. Typing after a try: the Unsaved edit column must say `Unsaved edit, older text`, Save must not rename it to Saved template, and the Save warning must not read it (Task 3).
3. Leaving Settings › Prompts, or switching to another Settings section, with an unsaved edit on a tab that is not the one shown: the unsaved prompt must still appear (Task 4).
4. Line id input as people paste it: `#3346 #3384, 2931`, newlines, duplicates, a stray word; ids are parsed, de-duplicated in order, more than 20 is refused before sending, and a word that is not an id is reported (Task 3).
5. A try in progress when the owner switches tabs or presses Stop: polling continues for the tab that owns it, Stop calls the stop route once, and a finished try stops polling (Task 6).

---

### Task 1: API client, types and the Settings section

**Files:**
- Modify: `frontend/src/types.ts`, `frontend/src/services/api.ts`, `frontend/src/components/settings/sections.ts`, `frontend/src/pages/settings/settingsRoute.tsx`
- Create: `frontend/src/pages/settings/PromptsPage.tsx` (a first version that loads and shows the tabs)
- Test: `frontend/src/services/api.test.ts` (extend), `frontend/src/pages/settings/PromptsPage.test.tsx`

**Interfaces:**
- Produces (types):
  - `type PromptStage = 'draft' | 'review' | 'fluency' | 'autofix' | 'escalate'`; `PROMPT_STAGES: PromptStage[]` in that order; `STAGE_LABELS: Record<PromptStage, string>` (`Auto-fix` for `autofix`).
  - `interface TemplateText { system: string; user: string }`
  - `interface PromptStageOut { system: string; user: string; default_system: string; default_user: string; is_default: boolean; variables: string[] }`
  - `interface RenderOut { system: string; user: string; chars: number; limit: number | null }`
  - `interface TryCell { line_id: number; column: number; status: 'pending' | 'done' | 'no_answer' | 'failed' | 'cancelled'; action: string | null; text: string | null; note: string | null; detail: string | null; reason: string | null; tokens_in: number | null; tokens_out: number | null }`
  - `interface TryOut { id: string; stage: PromptStage; done: boolean; cells: TryCell[] }`
- Produces (client, in `api.ts`, all under `${base(slug)}/prompts`): `getPrompts(slug)`, `savePrompt(slug, stage, body: TemplateText)`, `renderPrompt(slug, stage, body: TemplateText & { line_id: number; runner: string | null })`, `randomLines(slug, stage)` → `{ line_ids: number[] }`, `startTry(slug, stage, body: { line_ids: number[]; runner: string; templates: TemplateText[] })` → `{ id: string }`, `getTry(slug, stage, id)`, `stopTry(slug, stage, id)`.
- Produces (section): `SectionId` gains `'prompts'`; `{ id: 'prompts', label: 'Prompts' }` after Style guide; route `prompts` → `<PromptsPage />`.

- [ ] **Step 1: Write the failing tests**: each client function calls the right method and path (as the existing `api.test.ts` cases do); `PromptsPage` renders `SectionPage` titled `Prompts`, the five tabs in order with `Review` selectable, and an ochre dot (`aria-label="Changed from default"`) on a tab whose `is_default` is false.
- [ ] **Step 2: Run them to see them fail** — `cd frontend && npx vitest run src/services/api.test.ts src/pages/settings/PromptsPage.test.tsx`.
- [ ] **Step 3: Implement the types, the client functions, the section entry, the route and the first `PromptsPage`** (loads `getPrompts` and `useSettingsData`, shows the tabs; help text for `SectionPage`: `Edit the prompt each stage sends, see it for one line, and try it before saving.`).
- [ ] **Step 4: Run them to see them pass**, then `npm run lint && npm run build`.
- [ ] **Step 5: Commit** — `git commit -m "feat: prompts API client and the Settings Prompts section"`

---

### Task 2: Marks between two rendered prompts

**Files:**
- Create: `frontend/src/components/prompts/promptMarks.ts`
- Test: `frontend/src/components/prompts/promptMarks.test.ts`

**Interfaces:**
- Consumes: `diffWords`, `DiffPart` (`components/lines/diffWords.ts`).
- Produces: `promptMarks(saved: string, edited: string): DiffPart[]`: one sequence a pane can render inline, `same` parts plain, `ins` parts green, `del` parts red. Lines are diffed first (LCS on `\n`-split lines); a run of changed lines is word-diffed with `diffWords` only when the run is under 2,000 characters on each side, else emitted as whole `del` then `ins` parts. `promptMarks(a, a)` is a single `same` part.

- [ ] **Step 1: Write the failing tests**

```ts
test('an added sentence is one ins part between same parts', () => {
  const parts = promptMarks('A\nB\nC', 'A\nB\nNew.\nC')
  expect(parts.filter((p) => p.kind === 'ins').map((p) => p.text).join('')).toContain('New.')
  expect(parts.some((p) => p.kind === 'del')).toBe(false)
})
test('a deleted phrase inside a line stays as a del part', () => {
  const parts = promptMarks('Upcoming lines (context only):', 'Upcoming lines:')
  expect(parts.filter((p) => p.kind === 'del').map((p) => p.text).join('')).toContain('(context only)')
})
test('two 28,500-character prompts that differ in one line are marked in under 200 ms', () => {
  const big = Array.from({ length: 500 }, (_, i) => `line ${i} ${'x'.repeat(50)}`).join('\n')
  const t = performance.now()
  promptMarks(big, big.replace('line 250', 'line 250 changed'))
  expect(performance.now() - t).toBeLessThan(200)
})
test('identical prompts are one same part', () => { expect(promptMarks('x\ny', 'x\ny')).toEqual([{ kind: 'same', text: 'x\ny' }]) })
```

- [ ] **Step 2: Run them to see them fail** — `cd frontend && npx vitest run src/components/prompts/promptMarks.test.ts`.
- [ ] **Step 3: Implement `promptMarks`.** Joining text: keep the `\n` between lines inside the part it belongs to, so concatenating every `same` and `ins` part gives `edited` exactly, and every `same` and `del` part gives `saved` (add that as a test too).
- [ ] **Step 4: Run them to see them pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: inline marks between two rendered prompts"`

---

### Task 3: Studio state

**Files:**
- Create: `frontend/src/components/prompts/studioState.ts`
- Test: `frontend/src/components/prompts/studioState.test.ts`

**Interfaces:**
- Consumes: `TemplateText`, `TryCell`, `PromptStage` (Task 1).
- Produces:
  - `interface StageState { saved: TemplateText; edit: TemplateText | null; idsText: string; selected: number | null; tryId: string | null; columns: TemplateText[]; cells: TryCell[] }` (`edit` null means no unsaved edit; `columns[i]` is the text column `i` ran with; column 0 is the saved template, column 1 the edit).
  - `initialStage(saved: TemplateText): StageState`
  - `isDirty(s: StageState): boolean` — `edit` is not null and differs from `saved`.
  - `current(s: StageState): TemplateText` — `edit ?? saved`.
  - `withEdit(s, part: 'system' | 'user', text: string): StageState`
  - `resetToDefault(s, def: TemplateText): StageState` — sets `edit` to the default (an unsaved edit; nothing saved).
  - `afterDiscard(s): StageState` — `edit` null; column 1 and its cells dropped.
  - `afterSave(s, saved: TemplateText): StageState` — `saved` updated, `edit` null; if column 1 exists and equals `saved`, its cells become column 0 and `columns = [saved]`; otherwise `columns = []` and `cells = []`. `idsText` and `selected` stay.
  - `columnLabel(s, column: number): string` — `Saved template` for 0; for 1, `Unsaved edit` when `columns[1]` equals `current(s)`, else `Unsaved edit, older text`.
  - `needsSaveWarning(s): boolean` — column 1 exists, equals `current(s)`, and one of its cells has status `no_answer`.
  - `parseLineIds(text: string): { ids: number[]; bad: string[]; tooMany: boolean }` — splits on whitespace and commas, strips one leading `#`, keeps 1-15 digit tokens as ids de-duplicated in order, lists other tokens in `bad`, `tooMany` when more than 20 ids.
  - `withTryStarted(s, tryId: string, columns: TemplateText[]): StageState`, `withCells(s, cells: TryCell[]): StageState`.
  - All functions return new objects; none mutates its input.

- [ ] **Step 1: Write the failing tests** for each function, including: `afterSave` keeps the edit column's cells as column 0 when its text was saved; `afterSave` empties the table when the editor changed after the try (column 1 differs from the saved text); `columnLabel` returns `Unsaved edit, older text` after `withEdit` changes the text following `withTryStarted`; `needsSaveWarning` is false when the only `no_answer` cell is in a stale column; `parseLineIds('#3346 #3384, 2931\n#3346 foo')` returns ids `[3346, 3384, 2931]`, bad `['foo']`; 21 ids sets `tooMany`; an input object is unchanged after every call (`Object.freeze` it).
- [ ] **Step 2: Run them to see them fail** — `cd frontend && npx vitest run src/components/prompts/studioState.test.ts`.
- [ ] **Step 3: Implement `studioState.ts`.**
- [ ] **Step 4: Run them to see them pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: prompt studio state and its save and discard rules"`

---

### Task 4: Template card

**Files:**
- Create: `frontend/src/components/prompts/TemplateCard.tsx`
- Modify: `frontend/src/pages/settings/PromptsPage.tsx` (holds `Record<PromptStage, StageState>`, the active stage and the `System`/`User` part; reports dirty when any stage `isDirty`)
- Test: `frontend/src/components/prompts/TemplateCard.test.tsx`, `frontend/src/pages/settings/PromptsPage.test.tsx` (extend)

**Interfaces:**
- Consumes: Task 1 client and types, Task 3 state functions, `useReportDirty` (`components/settings/useDirty.ts`), the Settings unsaved prompt that `useSettings().setDirty` already drives.
- Produces: `TemplateCard({ stage, state, part, onPart, onEdit, onSave, onDiscard, onReset, error, variables, children })`: stage tabs are rendered by the page above it; the card holds the one `System`/`User` switch (a two-button segmented control, `aria-pressed`), a two-pane row whose left pane is the editor textarea (`aria-label="System prompt"` or `"User template"`) with the variable chips under it (monospace, `{{name}}`), and whose right pane is `children` (the `PromptPane` of Task 5); then the save bar: `Save`, `Discard`, `Reset to default`, and the `Unsaved edit` pill to their right while `isDirty`. `error` (the 422 or 409 detail from Save) shows next to the save bar.
- Save flow in the page: if `needsSaveWarning(state)`, a confirm step (an inline confirmation in the save bar: `Some answers to this edit could not be read. Save anyway?` with `Save anyway` and `Cancel`; no browser dialog); then `savePrompt`; on success `afterSave` and refresh the tab dot from the response.

- [ ] **Step 1: Write the failing tests**: the switch changes the editor between the system and user text and the textarea label with it; typing shows the `Unsaved edit` pill after the `Reset to default` button; Discard removes it; Reset to default fills the default text and shows the pill without calling `savePrompt`; Save calls `savePrompt` with the edited texts and clears the pill; a 422 from `savePrompt` shows `unknown variable for review: box` beside the save bar; a 409 shows `a run is in progress; wait for it to finish`; the Save warning appears when `needsSaveWarning` and Save is only sent after `Save anyway`; an edit on the Review tab survives a switch to Draft and back; the page reports dirty while any tab has an edit (Review Focus 3).
- [ ] **Step 2: Run them to see them fail** — `cd frontend && npx vitest run src/components/prompts/TemplateCard.test.tsx src/pages/settings/PromptsPage.test.tsx`.
- [ ] **Step 3: Implement `TemplateCard` and wire it into `PromptsPage`.**
- [ ] **Step 4: Run them to see them pass**, then `npm run lint && npm run build`.
- [ ] **Step 5: Commit** — `git commit -m "feat: prompt template card with one switch, save, discard and reset"`

---

### Task 5: Prompt pane

**Files:**
- Create: `frontend/src/components/prompts/PromptPane.tsx`
- Modify: `frontend/src/pages/settings/PromptsPage.tsx`
- Test: `frontend/src/components/prompts/PromptPane.test.tsx`

**Interfaces:**
- Consumes: `renderPrompt` (Task 1), `promptMarks` (Task 2), `current`, `isDirty` (Task 3).
- Produces: `PromptPane({ slug, stage, part, lineId, onLineId, saved, edit, runner })`: a `Prompt for line` label, a line id input (`aria-label="Line for the prompt"`; the line id text is monospace), and the character count right-aligned (`12,502 of 30,000 characters`, or `12,502 characters` when `limit` is null; the count in crimson over the limit). The body is the rendered `part`: when there is an unsaved edit, the page renders both `saved` and `edit` and shows `promptMarks(savedRender, editRender)` inline (`ins` on `--add-strong`, `del` on `--del-strong`, no strikethrough); without one, the plain render. `chars` and `limit` come from the edit's render (or the saved one when clean). Renders are debounced 300 ms after the last change of the line id, the text, the stage or the runner; a stale response is dropped. A 404, 409 or 422 from `renderPrompt` shows its detail in place of the prompt.
- The pane's line id defaults to the selected Try it row, else the first id in the Try it box, else empty (a short `Pick a line` placeholder).

- [ ] **Step 1: Write the failing tests** (fake timers for the debounce): one `renderPrompt` call per settled change, not per keystroke; with an edit, the deleted phrase renders inside a `mark` with the del class and the added sentence with the add class; with no edit, no `mark` renders; `limit` null shows the count alone; over the limit the count has the crimson class; a 409 `line has no translation` shows that text; a response for an older line id arriving after a newer one is ignored.
- [ ] **Step 2: Run them to see them fail** — `cd frontend && npx vitest run src/components/prompts/PromptPane.test.tsx`.
- [ ] **Step 3: Implement `PromptPane` and place it as the template card's right pane.**
- [ ] **Step 4: Run them to see them pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: live prompt for one line with marks against the saved template"`

---

### Task 6: Try it card

**Files:**
- Create: `frontend/src/components/prompts/TryCard.tsx`, `frontend/src/components/prompts/TryTable.tsx`
- Modify: `frontend/src/pages/settings/PromptsPage.tsx`
- Test: `frontend/src/components/prompts/TryCard.test.tsx`, `frontend/src/components/prompts/TryTable.test.tsx`

**Interfaces:**
- Consumes: `startTry`, `getTry`, `stopTry`, `randomLines`, `getLines` or `getLineDetail` for the Line column's source and current translation (Task 1 and the existing client); `parseLineIds`, `withTryStarted`, `withCells`, `columnLabel` (Task 3); `HistoryDiff`, `diffRows` (`components/lines`).
- Produces:
  - `TryCard`: the line id input (`aria-label="Lines to try"`), `Random lines` (replaces the input with the returned ids, or shows `No lines this stage can take` when empty), the runner select (every configured runner; default the stage's runner from `project.stage_runners`, auto-fix falling back to draft, else the first runner), `Run both` / `Run`, and `Stop` while a try is not done. Errors from `parseLineIds` (`bad` words, `tooMany`: `At most 20 lines`) show under the input and block Run. Run sends `templates: [saved]` or `[saved, edit]`, then polls `getTry` every 1,000 ms until `done`. A try keeps polling while another tab is shown and stops polling when done or when the page unmounts.
  - `TryTable({ rows, cells, columns, labels, selected, onSelect })`: grid with `Line`, then one column per entry in `columns` headed by `labels[i]`. The Line cell has the `#id` (monospace), the Japanese source, then the current translation, each on its own row. An answer cell: a pill for `action` when present (`Keep` moss, `Rewrite` indigo, `Restore` ochre, `Flag` crimson), the text as `<HistoryDiff diff={diffRows(current, text)} />` when there is text, and the note on the `--why` background. `pending` shows `Waiting`; `no_answer` shows `No usable answer` with `detail` folded under a `Show reply` toggle; `failed` with reason `blocked` shows `Blocked by prompt filter`, other failures their `detail`; `cancelled` shows `Stopped`. A whole row is a button-like row (`aria-selected`); clicking it calls `onSelect(lineId)`, which sets the selected row and the pane's line. The selected row has the indigo tint and a 3px indigo left border. Token totals (`tokens in` / `tokens out`, summed over done cells) show small under the table when any are reported.

- [ ] **Step 1: Write the failing tests**: Run with an edit sends two templates and shows two answer columns headed `Saved template` and `Unsaved edit`; Run without an edit sends one and shows one; polling stops once `done` (fake timers); Stop calls `stopTry` once and the button goes away when done; `Random lines` fills the input; `#1 foo` shows `foo` as not a line id and disables Run; 21 ids shows `At most 20 lines`; a restore cell renders `HistoryDiff` (− and + rows) against the current translation; `no_answer` shows `No usable answer` and the raw detail after `Show reply`; clicking a row marks it `aria-selected` and moves the pane's line; after Save, the edit's answers sit under `Saved template` (through `afterSave`) with no re-run; switching tabs during a try and back shows its finished cells (Review Focus 5).
- [ ] **Step 2: Run them to see them fail** — `cd frontend && npx vitest run src/components/prompts/TryCard.test.tsx src/components/prompts/TryTable.test.tsx`.
- [ ] **Step 3: Implement `TryCard` and `TryTable` and place the card below the template card, full width.**
- [ ] **Step 4: Run the whole frontend suite, lint and build** — `cd frontend && npm test && npm run lint && npm run build`.
- [ ] **Step 5: Commit** — `git commit -m "feat: try a prompt edit against the saved template on chosen lines"`

---

### Task 7: Smoke test and both themes

**Files:**
- Modify: `frontend/e2e/smoke.spec.ts` (or a new `frontend/e2e/prompts.spec.ts`), `frontend/e2e/theme.spec.ts` if it lists sections
- Test: the Playwright specs themselves

**Interfaces:**
- Consumes: the e2e seed (`frontend/e2e/seed.py`) and the fake OpenAI server (`frontend/e2e/fake_openai.py`) the smoke test already uses.

- [ ] **Step 1: Write the failing e2e**: open `/p/<slug>/settings/prompts`, pick Review, type a sentence into the user template, enter a seeded line id, see the sentence marked in the prompt pane, Run both against the fake API runner, see two answer columns, Save, see one `Saved template` column and no `Unsaved edit` pill; in the theme spec, the Prompts page in Dark has no element with a `box-shadow` other than none.
- [ ] **Step 2: Run it to see it fail** — `cd frontend && npm run e2e`.
- [ ] **Step 3: Fix whatever the e2e finds** (the seed may need a translated line; extend `seed.py` rather than the test).
- [ ] **Step 4: Run it to see it pass** — `cd frontend && npm run e2e`, plus `cd backend && .venv/bin/python -m pytest -q`.
- [ ] **Step 5: Commit** — `git commit -m "test: prompt studio smoke and theme checks"`

---

## After the last task

- Final whole-branch review over M3d1 and M3d2 (sonnet), briefed with both plans' Review Focus lists and an offline probe: type into an Escalate template on a 28,500-character prompt and check the page stays responsive; start a try, switch tabs, stop it.
- D.C.5 field check, spec section 6 item 5, through the Chrome DevTools MCP with the owner's URL and token (ask for them; never store the token): on Review, add a sentence about style-only changes, try it on lines whose newest text is a Fluency rewrite and check `earlier` and `changed_by` in the prompt pane, check a Save is refused while a run is active, save, check the next review run's prompt carries the sentence, then Reset to default and save, unless the owner keeps the edit. Both themes.
- Merge to `main` (local), set M3d's status in the master plan, update AGENTS.md (Done list, Next, test counts, known limits found), and ask before pushing.
