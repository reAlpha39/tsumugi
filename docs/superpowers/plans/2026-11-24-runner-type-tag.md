# Runner type tag Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every runner dropdown shows whether each runner is AGY or API: grouped in the open list, a tag on the closed field.

**Architecture:** One shared file `frontend/src/components/common/RunnerChoices.tsx` renders the grouped `<optgroup>` options and the tag; the four dropdowns use it and stay native `<select>`s. No backend change: `RunnerView.type` is already `'api' | 'agy'`.

**Tech Stack:** React, TypeScript, Tailwind, Vitest + Testing Library, Playwright (layout sweep).

**Spec:** `docs/superpowers/specs/2026-11-24-runner-type-tag-design.md`

## Global Constraints

- Labels are exactly `AGY` and `API` (group labels and tag text), matching the runner editor's Type field.
- Group order: `AGY` first, then `API`; names A to Z inside each (`localeCompare`); a group with no runner is not rendered.
- Non-runner choices (Off, Same as Draft, Choose a runner, `agy (default)`, a missing runner's option) stay outside the groups, in today's position.
- Tag only when the field's value is a runner in the list; none for `''`, Off/default, or a missing runner.
- Tag look: `bg-paper text-muted`, `rounded-full`, `h-[18px] px-1.5 text-meta font-medium`, `pointer-events-none`, absolutely placed at `right-6`, vertically centred. A tagged select gets `pr-16` so the name stops before the tag.
- The tag has an id; the select's `aria-describedby` includes it (Pipeline joins it with the missing-runner id, space-separated).
- Paper Soft rules: no shadow, no gradient, no colour per type, sentence case.
- Branch work in a worktree (other sessions share this checkout). The spec and this plan are untracked in the main checkout; copy both into the worktree and commit them with Task 1.

## Review Focus

- A list holding only one type renders one group, no empty heading (Task 1 test `leaves out a group with no runner`).
- Choosing a runner of the other type swaps the tag at once (Task 2 test `the tag follows the chosen runner`).
- A saved runner that no longer exists shows no tag and keeps `Missing runner` (Task 2 test `no tag for a missing runner`).
- A long name (`index-translate-35b-a3b`) stops before the tag at the Pipeline's 216 px column (Task 3 Step 5, visual check at 896 and 1440 px, both themes).
- While the select is disabled (a save in flight) the tag dims with it: `RunnerTypeTag` takes `disabled` and adds `opacity-50` (Task 1 test `dims with a disabled select`).

---

### Task 1: Shared runner choices

**Files:**
- Create: `frontend/src/components/common/RunnerChoices.tsx`
- Test: `frontend/src/components/common/RunnerChoices.test.tsx`
- Add: `docs/superpowers/specs/2026-11-24-runner-type-tag-design.md`, `docs/superpowers/plans/2026-11-24-runner-type-tag.md`

**Interfaces:**
- Produces:
  - `export type RunnerChoice = { name: string; type: 'agy' | 'api'; disabled?: boolean; label?: string }` (`label` defaults to `name`)
  - `export function RunnerOptions({ runners }: { runners: RunnerChoice[] }): JSX.Element` — a fragment of up to two `<optgroup>`s
  - `export function runnerTypeOf(runners: Pick<RunnerChoice, 'name' | 'type'>[], name: string | null | undefined): 'agy' | 'api' | null`
  - `export function RunnerTypeTag({ id, type, disabled }: { id: string; type: 'agy' | 'api'; disabled?: boolean }): JSX.Element`
  - `export const TAGGED_SELECT = 'pr-16'`

- [ ] **Step 1: Write the failing tests** (render `RunnerOptions` inside `<select aria-label="R">`; read groups with `[...select.querySelectorAll('optgroup')].map(g => [g.label, [...g.querySelectorAll('option')].map(o => o.textContent)])`)

```tsx
test('groups agy runners first, then API runners, each by name', () => {
  // runners: z-api(api), b-agy(agy), a-api(api), a-agy(agy)
  expect(groups(select)).toEqual([['AGY', ['a-agy', 'b-agy']], ['API', ['a-api', 'z-api']]])
})
test('leaves out a group with no runner', () => {
  // runners: only a-api, z-api
  expect(groups(select)).toEqual([['API', ['a-api', 'z-api']]])
})
test('keeps a disabled runner and its label inside its group', () => {
  // { name: 'b', type: 'api', disabled: true, label: 'b (batch)' }
  expect(within(select).getByRole('option', { name: 'b (batch)' })).toBeDisabled()
  expect(within(select).getByRole('option', { name: 'b (batch)' })).toHaveValue('b')
})
test('runnerTypeOf finds the type, or null', () => {
  expect(runnerTypeOf(list, 'a-agy')).toBe('agy')
  expect(runnerTypeOf(list, 'gone')).toBeNull()
  expect(runnerTypeOf(list, '')).toBeNull()
  expect(runnerTypeOf(list, null)).toBeNull()
})
test('the tag shows the type with its id', () => {
  render(<RunnerTypeTag id="t" type="api" />)
  expect(screen.getByText('API')).toHaveAttribute('id', 't')
})
test('dims with a disabled select', () => {
  render(<RunnerTypeTag id="t" type="agy" disabled />)
  expect(screen.getByText('AGY')).toHaveClass('opacity-50')
})
```

- [ ] **Step 2: Run and see them fail**

Run: `cd frontend && npx vitest run src/components/common/RunnerChoices.test.tsx`
Expected: FAIL, module `./RunnerChoices` not found.

- [ ] **Step 3: Implement `RunnerChoices.tsx`** with the interfaces above and the Global Constraints' classes. A runner whose `type` is not `'agy'` goes in `API`.

- [ ] **Step 4: Run and see them pass**

Run: `cd frontend && npx vitest run src/components/common/RunnerChoices.test.tsx`
Expected: 6 passed.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/common/RunnerChoices.tsx frontend/src/components/common/RunnerChoices.test.tsx docs/superpowers/specs/2026-11-24-runner-type-tag-design.md docs/superpowers/plans/2026-11-24-runner-type-tag.md
git commit -m "feat: shared grouped runner options and type tag"
```

### Task 2: Settings > Pipeline stage dropdowns

**Files:**
- Modify: `frontend/src/components/settings/PipelineStages.tsx` (`StageRunnerSelect`)
- Test: `frontend/src/components/settings/PipelineStages.test.tsx`

**Interfaces:**
- Consumes: `RunnerOptions`, `runnerTypeOf`, `RunnerTypeTag`, `TAGGED_SELECT` from Task 1.

- [ ] **Step 1: Write the failing tests** (fixtures: the file's `local` (api) and an agy runner `gemini`)

```tsx
test('stage runner choices are grouped by type', () => {
  // runners [local, gemini]; groups(Draft runner select) === [['AGY', ['gemini']], ['API', ['local']]]
  // 'Choose a runner' stays the first option, outside any optgroup
})
test('the tag follows the chosen runner', async () => {
  // stageRunners { review: 'local' } -> Review runner select has accessible description 'API'
  // updateProject resolves stage_runners { review: 'gemini' }; selectOptions(review, 'gemini')
  expect(await screen.findByText('AGY')).toBeInTheDocument()
  expect(screen.getByLabelText('Review runner')).toHaveAccessibleDescription('AGY')
})
test('no tag for an off stage', () => {
  // stageRunners {} -> within the Review row neither 'AGY' nor 'API' text
})
test('no tag for a missing runner', () => {
  // stageRunners { draft: 'gone' } -> 'Missing runner' shown; Draft select accessible description 'Missing runner', no 'API'/'AGY' text
})
```

- [ ] **Step 2: Run and see them fail**

Run: `cd frontend && npx vitest run src/components/settings/PipelineStages.test.tsx`
Expected: the four new tests FAIL; existing tests pass.

- [ ] **Step 3: Use the shared parts in `StageRunnerSelect`**: wrap the `<select>` in `<div className="relative w-full">`, replace the `sorted.map` options with `<RunnerOptions runners={runners} />` (keep `defaultOption` and the missing option before it), render `<RunnerTypeTag id={tagId} type={type} disabled={disabled} />` when `runnerTypeOf(runners, value)` is not null, add `TAGGED_SELECT` to the select's classes then, and set `aria-describedby` to the present ids joined by a space (or `undefined`).

- [ ] **Step 4: Run and see them pass**

Run: `cd frontend && npx vitest run src/components/settings/PipelineStages.test.tsx`
Expected: all pass (the existing `sorted by name` and agy-listed tests still pass unchanged).

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/settings/PipelineStages.tsx frontend/src/components/settings/PipelineStages.test.tsx
git commit -m "feat: runner type on the Pipeline stage dropdowns"
```

### Task 3: Assistant, agent extract and Try it dropdowns

**Files:**
- Modify: `frontend/src/components/settings/AssistantSettingsForm.tsx` (drop `runnerOption`; batch runners become `{ ...r, disabled: true, label: `${r.name} (batch)` }`; the unknown-runner option stays after the groups)
- Modify: `frontend/src/components/projects/ExtractAgentControls.tsx` (drop its own AGY-first sort; `agy (default)` and the missing option stay first)
- Modify: `frontend/src/components/prompts/TryCard.tsx` (`runners: RunnerChoice[]` instead of `string[]`)
- Modify: `frontend/src/pages/settings/PromptsPage.tsx:374` (pass `data.settings.runners`, no map or sort)
- Test: `AssistantSettingsForm.test.tsx`, `ExtractAgentControls.test.tsx`, `TryCard.test.tsx` beside each; `pages/settings/PromptsPage.test.tsx` mock runners gain `type: 'api'`

**Interfaces:**
- Consumes: Task 1's exports; Task 2's wrapper pattern (`relative` div, tag, `TAGGED_SELECT`, `aria-describedby`).

- [ ] **Step 1: Write the failing tests**, one pair per dropdown:

```tsx
// AssistantSettingsForm: 'groups runners by type and keeps batch runners disabled'
//   groups(select) === [['AGY', ['gemini']], ['API', [<batch fixture name> + ' (batch)', 'local']]]; batch option disabled
// AssistantSettingsForm: 'tags the chosen runner' -> value runner 'gemini' -> select accessible description 'AGY'; Off -> no tag
// ExtractAgentControls: 'groups runners by type' -> groups === [['AGY', ['a-agy','b-agy']], ['API', ['a-api','z-api']]], 'agy (default)' outside
// ExtractAgentControls: 'tags the chosen runner' -> runner 'a-api' -> description 'API'; runner null -> no tag
// TryCard: 'groups runners by type' -> runners [{name:'b',type:'api'},{name:'a',type:'agy'}] -> [['AGY',['a']],['API',['b']]]
// TryCard: 'tags the chosen runner' -> runner 'b' -> description 'API'
```

Update `TryCard.test.tsx`'s shared `props.runners` to `[{ name: 'runner', type: 'api' }]`.

- [ ] **Step 2: Run and see them fail**

Run: `cd frontend && npx vitest run src/components/settings/AssistantSettingsForm.test.tsx src/components/projects/ExtractAgentControls.test.tsx src/components/prompts/TryCard.test.tsx src/pages/settings/PromptsPage.test.tsx`
Expected: the six new tests FAIL.

- [ ] **Step 3: Apply the shared parts to the three dropdowns** as listed under Files.

- [ ] **Step 4: Run and see them pass** (same command)
Expected: all pass.

- [ ] **Step 5: Full checks and a look**

Run: `cd frontend && npm test && npm run build && npm run lint && npx playwright test e2e/layout.spec.ts`
Expected: tests pass (rerun once if only the known `NeedsYou.test.tsx` flake fails); build clean; lint shows only the three existing warnings; layout passes except the known `log prose stays whole while paths wrap inside a narrow pane`.
Then look at Settings > Pipeline (with `index-translate-35b-a3b` chosen), Settings > Assistant, Get scripts' agent runner and Prompt Studio's Try it at 896 and 1440 px in Light and Dark and at 390 px: the name stops before the tag, no overlap with the chevron, tag dims while a save is in flight.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/settings/AssistantSettingsForm.tsx frontend/src/components/settings/AssistantSettingsForm.test.tsx frontend/src/components/projects/ExtractAgentControls.tsx frontend/src/components/projects/ExtractAgentControls.test.tsx frontend/src/components/prompts/TryCard.tsx frontend/src/components/prompts/TryCard.test.tsx frontend/src/pages/settings/PromptsPage.tsx frontend/src/pages/settings/PromptsPage.test.tsx
git commit -m "feat: runner type on the Assistant, extract and Try it dropdowns"
```
