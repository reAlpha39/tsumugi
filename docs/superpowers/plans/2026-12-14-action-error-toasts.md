# Action Error Toasts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show every action error as a toast in the bottom-right corner. Today it is red text in the page, sometimes far from the button that failed.

**Architecture:** A module-level store in `components/common/toast.ts` holds a list of toasts and offers `showError`, read through `useSyncExternalStore`. One `<Toaster />` is mounted in `App.tsx`. Each action-error site calls `showError(...)` in place of its inline red `<p role="alert">`. Load, lasting-state and field messages stay inline.

**Tech Stack:** React 19, Tailwind 4 tokens (`tokens.css`), Lucide, Vitest + Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-14-action-error-toasts-design.md`

**Branch:** work in worktree `.worktrees/action-error-toasts`, on branch `feat/action-error-toasts` from `main`. Commit locally; do not push.

## Global Constraints

- Error toasts never time out. They close only by their `X` (aria-label `Dismiss`).
- At most 3 toasts show (`MAX_TOASTS = 3`); a fourth drops the oldest. Newest is at the bottom.
- A message equal to one already shown replaces it, moving to the bottom with a new id. It never stacks.
- Position: `fixed` bottom-right, 16 px in from the edges. At `max-[720px]:` it spans the width with 8 px margins.
- Look: `bg-surface`, 10 px radius, 1 px `border-crimson`, `text-body text-ink`. No shadow, no gradient, and no icon but Lucide `X`. The message wraps, long paths included (`[overflow-wrap:anywhere]`).
- Each toast has `role="alert"`. The container is `<section aria-label="Notifications">`, z-index `z-[60]` (the app's highest today is `z-50`).
- No new dependency.
- Stay inline (do not convert): load failures with or without Retry, lasting state, and field-level messages. The exact list is under Task 2.
- When a site's `error` state also drives other behaviour (disabling, the held-row logic, `shownError` rules), keep that behaviour and convert only the display.
- A retry no longer clears an earlier toast. Remove `setError(null)` calls that existed only to hide the inline text. Tests that asserted the alert vanished after a retry now assert the toast stays until dismissed.

## Review Focus

1. **A long message with no spaces** (a Windows path in an import or install error) must wrap inside the toast at 390 px, with no sideways scroll. Task 6's e2e check uses such a message.
2. **A toast covering the button the owner wants to retry** (bottom-right Save buttons, the assistant composer). The toast is at most 360 px wide and can be dismissed. Task 6 asserts the button is still clickable after the toast closes.
3. **A double-click retry giving the same error twice** must not stack. Task 1 tests this.
4. **An error raised as its view closes** (a Reference detail unmounts after a failed write) must still show. `showError` works with no Toaster mounted yet. Task 1 tests this.
5. **Dark theme contrast and placement on a phone.** Task 6 checks both themes at 390, 896 and 1440 px.

---

### Task 1: Toast store and Toaster

**Files:**
- Create: `frontend/src/components/common/toast.ts`, `frontend/src/components/common/Toaster.tsx`, `frontend/src/test/toast.tsx`
- Modify: `frontend/src/App.tsx` (render `<Toaster />` once, beside `<Routes>` inside the `session.ok` branch), `frontend/src/test/setup.ts` (call `clearToasts()` in the existing `afterEach`)
- Test: `frontend/src/components/common/Toaster.test.tsx`

**Interfaces:**
- Produces:
  - `interface Toast { readonly id: number; readonly message: string }`
  - `MAX_TOASTS = 3`
  - `showError(message: string): void`
  - `dismissToast(id: number): void`
  - `clearToasts(): void`
  - `useToasts(): readonly Toast[]`
  - `Toaster(): JSX.Element | null`, which renders nothing when the list is empty
  - test helper `src/test/toast.tsx`: `withToaster(ui: ReactNode): ReactNode` (returns `<>{ui}<Toaster /></>`) and `toast(): HTMLElement`, which returns `within(screen.getByRole('region', { name: 'Notifications' }))`'s single `alert`, and `findToast(): Promise<HTMLElement>`.

- [ ] **Step 1: Write the failing tests** in `Toaster.test.tsx`:
  - `shows an error as an alert in the Notifications region`: render `<Toaster />`, call `act(() => showError('Could not save.'))`, and expect `toast()` to have the text `Could not save.`.
  - `Dismiss closes it`: click `getByRole('button', { name: 'Dismiss' })`, and expect `queryByRole('region', { name: 'Notifications' })` to be null.
  - `keeps three, dropping the oldest`: show `a`, `b`, `c`, `d`, and expect the alerts' texts to equal `['b', 'c', 'd']`.
  - `the same message replaces, not stacks`: show `a`, `b`, `a`, and expect the texts to equal `['b', 'a']`.
  - `never times out`: with `vi.useFakeTimers()`, show `a`, advance 10 minutes, and expect `a` still shown.
  - `an error shown before the Toaster mounts still appears`: call `showError('x')`, then render `<Toaster />`, and expect `x` shown.
  - `clearToasts empties the list`.
- [ ] **Step 2: Run them to verify they fail.** Run `cd frontend && npx vitest run src/components/common/Toaster.test.tsx`. Expected: FAIL, the modules are not found.
- [ ] **Step 3: Implement `toast.ts`.** Use an immutable array, a listener `Set`, ids from a counter, and `useSyncExternalStore(subscribe, getSnapshot)`. Then implement `Toaster.tsx` to the Global Constraints. Then add the `src/test/toast.tsx` helpers, the `setup.ts` reset and the `App.tsx` mount.
- [ ] **Step 4: Run them to verify they pass.** Same command, expected PASS. Then run `npx vitest run src/App.test.tsx`, expected PASS.
- [ ] **Step 5: Commit** with `git commit -m "feat: toast store and Toaster for action errors"`.

---

### Task 2: Reference action errors

One pattern applies to every site in Tasks 2 to 5:
- **RED:** in the site's test, wrap the render with `withToaster(...)` and change the assertion to `await findToast()` with the same text. Also assert that no inline alert stays outside the region: `screen.getAllByRole('alert')` has length 1.
- **GREEN:** at the setter, call `showError(<same message>)` in place of `setError(...)`, and delete the inline `<p role="alert">` and any `error` prop that now carries nothing.

Message text never changes.

**Files (sites from the audit; line numbers are approximate):**
- `src/components/reference/useTabData.ts` (~:101, `writeError`) is the source for every Reference tab: call `showError` there and stop exposing `writeError` for display. Keep anything else `writeError` drives, such as the held row.
- The display goes from: `CharactersTab.tsx` ~:380, `GlossaryTab.tsx` ~:212, `StyleGuideTab.tsx` ~:79, `FamilyNameDetail.tsx`, `NewCharacterView.tsx`, `EntryEdit.tsx`, `EntryDetail.tsx`, `IdentityDetail.tsx`, `ProposalView.tsx`, `CharacterDetail.tsx`, `SpeakerTagView.tsx`, `AuditDetail.tsx`, `GuideAddition.tsx` (`StyleGuideTab` ~:84-92 `errorAt`) and `GuideEditor.tsx` (`StyleGuideTab` ~:112).
- `CharacterForm.tsx` ~:71: both the parent save error and `previewError` become toasts.
- `CharacterNames.tsx` ~:33 and `CharactersEmpty.tsx` ~:29 (search) and ~:42 (import) become toasts.
- `pages/ReferencePage.tsx` ~:112, `actionError` from the `run()` wrapper, becomes a toast.
- Stay inline: the load failures `CharactersTab` ~:204, `GlossaryTab` ~:133, `StyleGuideTab` ~:71, `AuditTab` ~:56, `ReferencePage` `loadFailed`, `SampleLines`, `Renderings`. The lasting states stay too: "This character was deleted" (`CharactersTab` ~:251) and "This entry was deleted" (`GlossaryTab` ~:165).
- Tests: each file's `*.test.tsx` beside it, plus `pages/ReferencePage.test.tsx`.

- [ ] **Step 1: Write the failing tests.** Apply RED to every Reference test that asserts one of the action errors above.
- [ ] **Step 2: Run them to verify they fail.** Run `npx vitest run src/components/reference src/pages/ReferencePage.test.tsx`. Expected: the changed assertions FAIL, because the alert is still inline.
- [ ] **Step 3: Apply GREEN** to the sites listed above.
- [ ] **Step 4: Run them to verify they pass.** Same command, expected PASS. Then run `npx tsc -b`, expected clean.
- [ ] **Step 5: Commit** with `git commit -m "feat: Reference action errors show as toasts"`.

---

### Task 3: Settings and Prompts action errors

**Files:**
- Convert:
  - `settings/projectSave.tsx` ~:22
  - `settings/RunnerEditor.tsx` ~:244 (the runners save only)
  - `settings/AssistantSettingsForm.tsx` ~:47 (clear chats) and ~:122 (save)
  - `settings/HostAccess.tsx` ~:86, ~:100 and ~:113
  - `settings/PipelineStages.tsx` (every setter feeding ~:433)
  - `pages/settings/BaseStyleGuidePage.tsx` ~:38
  - `projects/ExtractAgentControls.tsx` ~:32 and ~:38
  - `pages/settings/PromptsPage.tsx`: the template save ~:142 (shown in `TemplateCard`) and the Try start ~:285 and stop ~:182 (shown in `TryCard`)
- Stay inline:
  - `SectionPage` (load)
  - `AssistantSettingsForm` ~:159, "The runner … cannot be used" (state)
  - `RunnerKeyField` and `GlossaryForms` (field-level, per the spec)
  - `TryCard`'s `parsed.bad` and `parsed.tooMany` (field)
  - `TryCard`'s results poll failure ~:262 (load half of a MIXED site: keep `tryErrors` for the poll only)
  - `PromptPane` (load)
- Tests: each converted file's test, plus `pages/SettingsPage.test.tsx`, `settings/parser/ParserSection.test.tsx`, `pages/settings/TextBoxPage.test.tsx` and `pages/settings/LoaderSection.test.tsx` where they assert a `projectSave` error.

- [ ] **Step 1:** Write the failing tests (RED per the Task 2 pattern).
- [ ] **Step 2:** Run `npx vitest run src/components/settings src/pages/settings src/pages/SettingsPage.test.tsx src/components/prompts src/components/projects/ExtractAgentControls.test.tsx`. Expected: the changed assertions FAIL.
- [ ] **Step 3:** Apply GREEN.
- [ ] **Step 4:** Run the same command, expected PASS. Then run `npx tsc -b`.
- [ ] **Step 5: Commit** with `git commit -m "feat: Settings and Prompts action errors show as toasts"`.

---

### Task 4: Projects, Pipeline, Patch and assistant action errors

**Files:**
- Convert:
  - `projects/NewProjectForm.tsx` ~:76
  - `projects/DeleteDialog.tsx` ~:36
  - `projects/ApprovalCard.tsx` ~:22
  - `projects/GetScriptsPanel.tsx` ~:96 and ~:112 (dump start and finish), and ~:290 and ~:310 (start and stop; the stream `onError` at ~:241 stays inline)
  - `run/RunHeader.tsx` ~:99
  - `pages/PatchPage.tsx` ~:142 (the `outcome.kind === 'error'` display; keep the success outcome inline)
  - `assistant/AssistantProvider.tsx` ~:154 (`actionError` becomes a toast; `loadError` ~:84 stays inline in `AssistantPanel`)
- Stay inline:
  - `ImportPanel`'s import failure, with its `file:line reason` (lasting state, per the spec)
  - `GetScriptsPanel`'s finished-job failure (~:169) and its load failures (~:394, ~:441)
  - `RunDetail` and `LogsPage` (load)
  - `AgyUsage` (state)
- Tests: `GetScriptsPanel.test.tsx`, `NewProjectFlow.test.tsx` only if it asserts a create failure (its one current alert is a field message, so leave that), `DeleteDialog`, `ApprovalCard`, `RunHeader`, `PatchPage.test.tsx` and `AssistantPanel.test.tsx`.

- [ ] **Step 1:** Write the failing tests (RED per the Task 2 pattern).
- [ ] **Step 2:** Run `npx vitest run src/components/projects src/components/run src/components/assistant src/pages/PatchPage.test.tsx`. Expected: the changed assertions FAIL.
- [ ] **Step 3:** Apply GREEN.
- [ ] **Step 4:** Run the same command, expected PASS. Then run `npx tsc -b`.
- [ ] **Step 5: Commit** with `git commit -m "feat: Projects, Pipeline, Patch and assistant action errors show as toasts"`.

---

### Task 5: Scripts, Triage and Spot check action errors

**Files:**
- Convert:
  - `lines/LineCard.tsx` ~:117 (save and approve `error`; keep the `shownError` rules that decide when an error applies, and send its text to `showError`)
  - `lines/LineGrid.tsx` ~:156 (run catch)
  - `lines/QcIssueActions.tsx` ~:60
  - `needs/NeedsDetail.tsx` ~:100 (catch)
  - `needs/QcRecheck.tsx` ~:47 and ~:67
  - `spot/SpotCheckDetail.tsx` (from `SpotCheckPage.tsx` ~:212)
  - `pages/SpotCheckPage.tsx` ~:149 (`startError`, both displays ~:265 and ~:315)
  - `pages/AllLinesPage.tsx`: the `lookupFailure` part of `notice` (~:142) becomes a toast, shown once per failed lookup. The `?line=` "not found" part stays inline (see Unclear).
- Stay inline:
  - `LineCard`'s Auto-fix failed note (~:233, and the `LineGrid` setters ~:174 and ~:185), a lasting note on the line, per the spec
  - `NeedsDetail` ~:129, "saved but QC errors" (a state of the saved line)
- Tests: `LineCard`, `LineGrid`, `QcIssueActions`, `NeedsDetail`, `NeedsYou.test.tsx`, `QcRecheck`, `SpotCheckDetail`, `SpotCheckPage.test.tsx` and `AllLinesPage.test.tsx`.

- [ ] **Step 1:** Write the failing tests (RED per the Task 2 pattern).
- [ ] **Step 2:** Run `npx vitest run src/components/lines src/components/needs src/components/spot src/pages/SpotCheckPage.test.tsx src/pages/AllLinesPage.test.tsx`. Expected: the changed assertions FAIL.
- [ ] **Step 3:** Apply GREEN.
- [ ] **Step 4:** Run the same command, expected PASS. Then run the full `npm test`, `npm run build` and `npm run lint`. Expected: all pass, with lint showing only the three existing warnings. The known `NeedsYou.test.tsx` "falls back to All" flake may need a rerun.
- [ ] **Step 5: Commit** with `git commit -m "feat: Scripts, Triage and Spot check action errors show as toasts"`.

---

### Task 6: Toast layout check

**Files:**
- Modify: `frontend/e2e/layout.spec.ts`, adding one test in the `layout sweep` describe block.

- [ ] **Step 1: Write the test.** Name it `an action error toast fits and can be dismissed at 390, 896 and 1440 in both themes`.
  - For each theme and width, open `/p/layout/settings/base-style-guide`. Use `page.route` on `**/api/settings**` (the PATCH the Save button sends) to answer 500 with `{ detail: 'Could not save. E:\\very\\long\\path\\without\\spaces\\' + 'x'.repeat(120) }`. Edit the text and click Save.
  - Assert the `Notifications` region is visible, with one `alert` holding `Could not save.`.
  - Assert the toast's box sits inside the viewport, and that `document.documentElement.scrollWidth <= innerWidth`.
  - Click `Dismiss`, then assert the region is gone and that Save is still visible and enabled.
- [ ] **Step 2: Run it.** Run `cd frontend && npm run build && npx playwright test e2e/layout.spec.ts -g "action error toast"`. Expected: PASS. If the route pattern misses the request, check the network call in `BaseStyleGuidePage` and fix the pattern, not the assertion.
- [ ] **Step 3: Run the whole layout spec.** Run `npx playwright test e2e/layout.spec.ts`. Expected: PASS, except the known `log prose stays whole while paths wrap inside a narrow pane` failure.
- [ ] **Step 4: Commit** with `git commit -m "test: e2e layout check for action error toasts"`.

---

## Unclear sites (for the owner, before Task 2)

The defaults below follow the spec; say if any should change:
- **`GlossaryForms`** add, edit and remove failures: kept inline, as field-level, per the spec. The audit reads them as action errors.
- **`RunnerKeyField`** key save and clear failures: kept inline beside the key field, per the spec.
- **`ImportPanel`** import failure: kept inline, because it carries `file:line reason`.
- **`AllLinesPage` `?line=` not found**, from a link and not a click: kept inline.
- **`NeedsDetail`'s "saved but QC errors"**: kept inline as line state.
