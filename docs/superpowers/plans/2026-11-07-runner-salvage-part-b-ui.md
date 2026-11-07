# Runner salvage, part B (UI) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the owner pick what a quota hit does in Settings > Pipeline and runners, and answer a run's open quota question from a card on any page of the project.

**Architecture:** Part A's `Project.quota_action` / `quota_max_wait_min` get a control beside the Fallback runner in `PipelineStages.tsx`. The run status the nav rail already polls every 3 s (`useRunStatus`, `GET /jobs/latest`) carries the job id and `quota`; a new `QuotaDialog` rendered by `NavRail` shows the question as a floating card and posts the answer.

**Tech Stack:** React, Vite, Tailwind, vitest + Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-07-runner-salvage-design.md` (section 3). Part A plan: `docs/superpowers/plans/2026-11-07-runner-salvage-part-a-backend.md`; part B starts after part A's Task 6.

## Global Constraints

- Branch `feat/runner-salvage` in `/Users/spica/code/oss/game-translator-judge`; do not push or merge. Tests first.
- All HTTP through `request()` in `frontend/src/services/api.ts`.
- UI must not look AI-generated: no gradients; no shadow except the quota card (a popover); no emoji, robot, sparkle, gavel or scale icons; no all-caps labels; sentence case; IBM Plex Sans; flat cards (10px radius, 1px rule); 6px controls; pills for status; Light and Dark through the tokens in `frontend/src/styles/tokens.css`.
- Copy, exactly:
  - setting label `When agy's quota runs out`, choices `Ask me`, `Wait`, `Use the fallback`; field `Wait at most` with the unit `minutes`; disabled note `Set a Fallback runner to use it`; help line `A quota that resets later than this, or names no time, goes to the fallback.`
  - card: `<runner> has reached its quota. It resets at <HH:MM> (in <n> min). The run is waiting.` — with the decided-fallback variant `<runner> has reached its quota. Lines go to <fallback> until <HH:MM>.`; buttons `Keep waiting` and `Use <fallback> until then`.
- Values: `quota_action` is `"ask" | "wait" | "fallback"`, `quota_max_wait_min` 5 to 240; the screen refuses only a number outside 5 to 240 and lets the server decide everything else.
- e2e layout spec passes except the known `log prose stays whole while paths wrap inside a narrow pane`. Lint: only the three existing `set-state-in-effect` warnings in `GetScriptsPanel.tsx`. vitest: `NeedsYou.test.tsx` "a group that empties falls back to All" is a known flake.

## Review Focus

1. The question closes (reset passed, or answered from another device): the card goes away on the next poll without a click and without an error. The server may keep `quota` set past `resets_at` after a fallback was chosen (until the run's next call to that runner or its end), so the card treats a question whose `resets_at` is in the past as closed and renders nothing.
2. A button clicked after someone else answered (409): the card shows the server's message in place and closes on the next poll.
3. Countdown near the reset: minutes round up, so 30 s before it reads `(in 1 min)`; at or past the reset the card is gone (item 1), never a negative or zero count.
4. A project whose Fallback runner is removed while `quota_action` is `"fallback"`: the setting shows the choice disabled and selected, with the note, and does not save anything by itself.
5. Keyboard: the card's buttons are reachable by Tab, and it does not steal focus from the page when it appears.

---

### Task 1: Types, API and the setting

**Files:**
- Modify: `frontend/src/types.ts` (`ProjectOut`, the project patch type, `JobOut`), `frontend/src/services/api.ts`, `frontend/src/components/settings/PipelineStages.tsx`
- Test: `frontend/src/components/settings/PipelineStages.test.tsx` (create if absent, or the file that tests the Fallback select)

**Interfaces:**
- Produces:
  - `ProjectOut.quota_action: 'ask' | 'wait' | 'fallback'`, `ProjectOut.quota_max_wait_min: number`, the same two optional on the patch type;
  - `JobQuota = { runner: string; resets_at: string; fallback: string | null; decided: 'wait' | 'fallback' | null }`, `JobOut.quota: JobQuota | null`;
  - `answerQuota(slug: string, jobId: number, choice: 'wait' | 'fallback') => Promise<JobOut>`, `POST ${base(slug)}/jobs/${jobId}/quota`.

- [ ] **Step 1: Write the failing tests**

```tsx
test('shows the quota choice beside the Fallback runner and saves a change', async () => {
  // render PipelineStages with fallback 'deepseek' and quota_action 'ask', quota_max_wait_min 60
  expect(screen.getByRole('radio', { name: 'Ask me' })).toBeChecked()
  await userEvent.click(screen.getByRole('radio', { name: 'Wait' }))
  expect(update).toHaveBeenCalledWith('s', { quota_action: 'wait' })
})

test('saves Wait at most on blur and refuses a number outside 5 to 240', async () => {
  // type 90, blur: updateProject('s', { quota_max_wait_min: 90 }); type 4, blur: no call, message under the field
})

test('without a Fallback runner only Wait applies', () => {
  // fallback '' and quota_action 'fallback'
  expect(screen.getByRole('radio', { name: 'Use the fallback' })).toBeDisabled()
  expect(screen.getByRole('radio', { name: 'Ask me' })).toBeDisabled()
  expect(screen.getByText('Set a Fallback runner to use it')).toBeInTheDocument()
  expect(update).not.toHaveBeenCalled()
})
```

- [ ] **Step 2:** `cd frontend && npx vitest run src/components/settings/PipelineStages.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement.** A radio group under the Fallback block in `PipelineStages.tsx`, saving each change at once with `updateProject` the way the honorifics checkbox does; a number field `Wait at most` saving on blur. Use the existing `accent-indigo-solid` controls and field styles.
- [ ] **Step 4:** Run the file, then `npm run build`. Expected: PASS, build passes.
- [ ] **Step 5:** Commit: `git commit -am "feat: choose what a quota hit does in Settings > Pipeline and runners"`

---

### Task 2: The quota card on every project page

**Files:**
- Create: `frontend/src/components/layout/QuotaDialog.tsx`, `frontend/src/components/layout/QuotaDialog.test.tsx`
- Modify: `frontend/src/components/layout/useRunStatus.ts` (`RunStatus` gains `jobId?: number` and `quota?: JobQuota | null`), `frontend/src/components/layout/NavRail.tsx` (renders `<QuotaDialog slug={slug} status={status} />`)
- Test: `frontend/src/components/layout/useRunStatus.test.ts`, `NavRail.test.tsx`

**Interfaces:**
- Consumes: Task 1's `JobQuota`, `answerQuota`.
- Produces: `QuotaDialog({ slug, status, now? }: { slug: string; status: RunStatus; now?: () => Date })` — `now` for tests.

- [ ] **Step 1: Write the failing tests**

```tsx
const quota = { runner: 'agy-gemini-medium', resets_at: '2026-11-07T07:32:00Z', fallback: 'deepseek-4-1-1017', decided: null }

test('shows the open question with its countdown on a non-Pipeline page', () => {
  renderAt('/p/s/triage', { state: 'running', jobId: 12, quota }, () => new Date('2026-11-07T07:11:00Z'))
  expect(screen.getByText(/agy-gemini-medium has reached its quota\. It resets at \d\d:\d\d \(in 21 min\)\. The run is waiting\./)).toBeInTheDocument()
})

test('each button sends its choice', async () => {
  // Keep waiting -> answerQuota('s', 12, 'wait'); Use deepseek-4-1-1017 until then -> answerQuota('s', 12, 'fallback')
})

test('no fallback, no fallback button', () => { /* quota.fallback null */ })
test('a decided fallback shows where the lines go and no buttons', () => { /* decided 'fallback' */ })
test('the card goes away when the question closes', () => { /* rerender with quota null */ })
test('a 409 shows the server message in the card', async () => { /* answerQuota rejects ApiError 409 'no open quota question' */ })
test('a question whose reset time has passed renders nothing', () => { /* now after resets_at, decided 'fallback' */ })
test('30 seconds before the reset it reads (in 1 min)', () => { /* minutes round up */ })
test('appearing does not move focus', () => { /* document.activeElement unchanged after it renders */ })
test('runStatusOf carries the job id and quota', () => { /* in useRunStatus.test.ts */ })
```

- [ ] **Step 2:** `npx vitest run src/components/layout`. Expected: new tests FAIL.
- [ ] **Step 3: Implement.** `runStatusOf` copies `job.id` and `job.quota`. `QuotaDialog` renders nothing unless `status.quota` is set and `status.state` is `running` or `paused`; it is a `role="status"` card fixed to the bottom right (`fixed bottom-4 right-4 z-30 w-[22rem] max-w-[calc(100vw-2rem)]`), `rounded-card border border-rule bg-surface p-4 shadow-lg`, with the copy from Global Constraints, the time as the browser's local `HH:MM`, minutes rounded up, refreshed every 15 s, and nothing rendered once `resets_at` has passed. Buttons call `answerQuota`; while a request is out both are disabled; an error shows under them in `text-crimson`.
- [ ] **Step 4:** Run the folder, `npm test`, `npm run build`, `npm run lint`. Expected: PASS; lint only the three known warnings.
- [ ] **Step 5:** Commit: `git commit -am "feat: answer a run's quota question from any project page"`

---

### Task 3: Layout check, docs, full suites

**Files:**
- Modify: `frontend/e2e/layout.spec.ts`, `AGENTS.md`, `docs/superpowers/plans/2026-10-23-master-plan.md`

- [ ] **Step 1: Write the e2e test** in `layout.spec.ts`: for Light and Dark at 896 and 1440 px, open `/p/layout/triage` with `page.route('**/api/projects/layout/jobs/latest', …)` answering the seeded latest job plus `status: 'running'` and the `quota` object above; expect the card visible, fully inside the viewport, and no horizontal scroll; then open `/p/layout/settings/pipeline` and expect `When agy's quota runs out` visible with no horizontal scroll. Restore nothing (the route is per page).
- [ ] **Step 2:** `npm run build && npx playwright test e2e/layout.spec.ts`. Expected: the new test passes; only the known log-prose failure.
- [ ] **Step 3:** Docs: AGENTS.md field-check bullet for the whole part (parts A and B) with the spec's field-check steps; master plan "Runner salvage" section gets part B and the test counts.
- [ ] **Step 4:** Full suites: `cd backend && .venv/bin/python -m pytest -n auto -q`; `cd frontend && npm test && npm run build && npm run lint && npm run e2e`. Record the counts in the master plan.
- [ ] **Step 5:** Commit: `git commit -am "test: layout check for the quota card and setting; record the part"`
