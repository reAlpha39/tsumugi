# Pipeline and runners settings page (U4) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reorder the stage list to pipeline order, give every stage one fixed three-column row, surface the Review-without-Fluency trap as a warning, add a Reference card backed by the existing `prepare` runner slot, and collapse the runner list to one line per runner with the form opened on demand.

**Architecture:** Frontend only. `PipelineStages.tsx` becomes a grid of rows instead of a table and gains the Reference row; `RunnerEditor.tsx` gains a collapsed/open row state and moves its single `Save runners` button into the card header. No Python changes: `prepare` is already accepted by `updateProject` and already read by `prepare_runner_for`.

**Tech Stack:** React 18, TypeScript, Tailwind (Paper Soft tokens in `src/styles/tokens.css`), Vitest + Testing Library.

**Spec:** `docs/superpowers/specs/2026-11-04-pipeline-runners-settings-design.md`

## Global Constraints

- Every subagent runs on sonnet.
- No backend change. `stage_runners.prepare` already round-trips (`PipelineStages.test.tsx` "saving one stage keeps every other stage's runner, prepare included").
- Paper Soft rules: no gradients, no shadows, no emoji, no icon fonts, no all-caps labels. IBM Plex Sans everywhere; monospace only in tag chips, the message window and History revision ids.
- No numbered markers on stage rows. No monospace in this section outside `[[Tn]]` chips, which do not appear here.
- `On` / `Off` state labels are removed; state reads from the select value.
- Saving stays global. `PUT /api/settings/runners` replaces the whole list and deletes keyring entries for any runner missing from the payload (`backend/app/api/settings.py:144`), so a per-row save is not implementable.
- Tests first (RED, GREEN); each new branch gets a passing and a failing test.
- Commit messages: `<type>: <description>`.

## Review Focus

1. **A saved runner whose name is no longer in `settings.runners`.** Expected: still flagged `Missing runner` on every select that holds it, including the new Reference select. Pinned in Task 4.
2. **Fluency set while Review is empty, then Review set.** Expected: the banner appears at once on the first change and disappears on the second, with no reload. Pinned in Task 3.
3. **The honorifics checkbox while Fluency is empty.** Expected: disabled, as today. Pinned in Task 3.
4. **Switching a row's Kind from API to agy while its form is open.** Expected: the key field opens and the endpoint hides, as `withKind` already does; collapsing and reopening does not lose that. Pinned in Task 5.
5. **A new runner row with an invalid Lines per call, saving from the header.** Expected: the same `Runner N: lines per call must be 1 to 100.` message, with N the row's position among all rows. Pinned in Task 6.

---

### Task 1: Stage rows in pipeline order

**Files:**
- Modify: `frontend/src/components/settings/PipelineStages.tsx` (the `<table>` and `<tbody>` rows, lines ~104-233)
- Test: `frontend/src/components/settings/PipelineStages.test.tsx`

**Interfaces:**
- Consumes: nothing new.
- Produces: a `StageRow` local component (`{ name, sub?, description, children }`) used by Tasks 2 and 4.

- [ ] **Step 1: Write the failing test**

Add to `PipelineStages.test.tsx`:

```tsx
test('stage rows read in pipeline order', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local]} />)
  const names = screen.getAllByTestId('stage-name').map((el) => el.textContent)
  expect(names).toEqual(['Draft', 'Review', 'Fluency', 'QC', 'Auto-fix', 'Re-review', 'Escalate', 'Fallback'])
})

test('a stage row carries no number and no on or off label', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local]} />)
  expect(screen.queryByText(/^\d\d$/)).not.toBeInTheDocument()
  expect(screen.queryByText('On')).not.toBeInTheDocument()
  expect(screen.queryByText('Off')).not.toBeInTheDocument()
})

test('a stage row has no status rule down its left edge', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local]} />)
  const row = screen.getAllByTestId('stage-name')[0].parentElement as HTMLElement
  expect(row.className).not.toMatch(/border-l-/)
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/components/settings/PipelineStages.test.tsx -t "pipeline order"`
Expected: FAIL — `getAllByTestId('stage-name')` finds nothing.

- [ ] **Step 3: Replace the table with the row grid**

In `PipelineStages.tsx`, delete the `<table>`/`<thead>`/`<tbody>` structure and render a `<div className="flex flex-col">` of rows. Add above the component:

```tsx
function StageRow({ name, sub, description, children }: {
  name: string; sub?: string; description: ReactNode; children: ReactNode
}) {
  return (
    <div className="grid grid-cols-[150px_minmax(0,1fr)_216px] items-start gap-5 border-t border-rule px-5 py-3.5 first:border-t-0 @max-[720px]:grid-cols-1 @max-[720px]:gap-2">
      <div className="pt-1 font-medium" data-testid="stage-name">
        {name}
        {sub && <span className="mt-0.5 block text-meta font-normal text-muted">{sub}</span>}
      </div>
      <div className="pt-0.5 text-muted">{description}</div>
      <div className="flex flex-col gap-1">{children}</div>
    </div>
  )
}
```

Rows in this order, each `<StageRow>` holding its existing select or status text:

| name | sub | control |
|---|---|---|
| Draft | — | `Draft runner` select (unchanged) |
| Review | — | `Review runner` select, default option `Off, skip review` |
| Fluency | — | `Fluency runner` select, default option `Off, skip fluency` |
| QC | `Always on` | `<span className="text-meta text-muted">Automatic, no runner</span>` |
| Auto-fix | — | `Auto-fix runner` select, default option `Same as Draft` |
| Re-review | `Runs with Review` | `<span className="text-meta text-muted">Uses the Review runner</span>` |
| Escalate | — | `Escalate runner` select, default option `Off, skip escalation` |
| Fallback | — | `Fallback runner` select, default option `Off, no fallback` |

Keep every existing `aria-label` on the selects exactly as it is; the tests address them by label.

- [ ] **Step 4: Update the tests the reorder breaks**

The existing tests `"Draft, Auto-fix, and Review rows render"` and the `Off (skip review)` option-name assertions must change to the new option text `Off, skip review`. Update each assertion's string, not its structure.

- [ ] **Step 5: Run the file**

Run: `cd frontend && npx vitest run src/components/settings/PipelineStages.test.tsx`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/settings/PipelineStages.tsx frontend/src/components/settings/PipelineStages.test.tsx
git commit -m "refactor: stage rows in pipeline order"
```

---

### Task 2: Stage descriptions and the honorifics row

**Files:**
- Modify: `frontend/src/components/settings/PipelineStages.tsx` (descriptions inside the `StageRow`s from Task 1)
- Test: `frontend/src/components/settings/PipelineStages.test.tsx`

**Interfaces:**
- Consumes: `StageRow` from Task 1.
- Produces: nothing new.

- [ ] **Step 1: Write the failing test**

```tsx
test('descriptions state what each stage does, and the honorifics box sits on its own line', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local' }} runners={[local]} />)
  expect(screen.getByText('Translates every line from the Japanese.')).toBeInTheDocument()
  expect(screen.queryByText(/default for Auto-fix and Reference/)).not.toBeInTheDocument()
  expect(screen.getByText(/Takes over a line in two cases/)).toBeInTheDocument()
  const box = screen.getByRole('checkbox', { name: /Protect standalone honorifics/ })
  expect(box.closest('label')?.parentElement).toHaveClass('text-muted')
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/components/settings/PipelineStages.test.tsx -t "descriptions state"`
Expected: FAIL on the first assertion.

- [ ] **Step 3: Set the description text**

Exact copy, one per row:

- **Draft:** `Translates every line from the Japanese.`
- **Review:** `Checks each draft against the Japanese and keeps, rewrites or flags it.`
- **Fluency:** `Polishes the English alone, without the Japanese.` followed by the checkbox `<label className="mt-2 flex w-fit items-center gap-1.5 text-meta">` — same input, same `onChange`, same disabled rule (`busy || fluency === ''`).
- **QC:** `Checks each line against the text box and the glossary. Runs after every chunk, free and without a runner.`
- **Auto-fix:** `Repairs the lines that QC flags. Runs once per pass.`
- **Re-review:** `Reviews again the lines Auto-fix repaired or Fluency rewrote, so neither can slip a change of meaning past Review. Only runs when there are such lines.`
- **Escalate:** `Re-reads each line that still holds a flag or a QC issue, with up to 150 lines of scene before it and 50 after.` with a `<span className="mt-1 block">Nothing re-checks its rewrite afterwards.</span>`
- **Fallback:** `Takes over a line in two cases: the runner was blocked by a prompt filter, or it failed after its retries. Put it on another provider, so the same block does not stop it too.`

The Auto-fix row also carries `<span className="text-meta text-muted">Uses the Draft runner</span>` under its select.

- [ ] **Step 4: Run the file**

Run: `cd frontend && npx vitest run src/components/settings/PipelineStages.test.tsx`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/settings/PipelineStages.tsx frontend/src/components/settings/PipelineStages.test.tsx
git commit -m "feat: stage descriptions in plain rows"
```

---

### Task 3: The Review-without-Fluency warning

**Files:**
- Modify: `frontend/src/components/settings/PipelineStages.tsx`
- Test: `frontend/src/components/settings/PipelineStages.test.tsx`

**Interfaces:**
- Consumes: the `current` state object (`stage_runners` as saved) already in `PipelineStages`.
- Produces: nothing new.

- [ ] **Step 1: Write the failing test**

```tsx
test('the banner appears only while Fluency is set and Review is not', () => {
  const { rerender } = render(
    <PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local' }} runners={[local]} />
  )
  expect(screen.getByRole('status')).toHaveTextContent(/Review is off while Fluency is on/)
  rerender(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local', review: 'local' }} runners={[local]} />)
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
  rerender(<PipelineStages slug="s" standaloneHonorifics stageRunners={{}} runners={[local]} />)
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
})

test('the banner link focuses the Review select', async () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local' }} runners={[local]} />)
  const link = within(screen.getByRole('status')).getByRole('button', { name: 'Choose a Review runner' })
  await userEvent.click(link)
  expect(screen.getByLabelText('Review runner')).toHaveFocus()
})

test('the Review select is marked while the banner is up and not after', () => {
  const { rerender } = render(
    <PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local' }} runners={[local]} />
  )
  expect(screen.getByLabelText('Review runner')).toHaveClass('border-ochre')
  rerender(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local', review: 'local' }} runners={[local]} />)
  expect(screen.getByLabelText('Review runner')).toHaveClass('border-rule')
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/components/settings/PipelineStages.test.tsx -t "banner"`
Expected: FAIL — no `role="status"`.

- [ ] **Step 3: Implement the banner**

In `PipelineStages`, derive the condition from `current` (the state the component already keeps, so it is the saved value plus any pending change):

```tsx
const review = current.review ?? ''
const fluency = current.fluency ?? ''
const needsReview = fluency !== '' && review === ''
```

Render above the rows, only when `needsReview`:

```tsx
<div role="status" className="mb-3 flex items-start gap-2.5 rounded-card border border-need-line bg-need-bg px-4 py-2.5">
  <TriangleAlert size={16} className="mt-0.5 shrink-0 text-ochre-ink" aria-hidden="true" />
  <p>
    <strong className="font-semibold">Review is off while Fluency is on.</strong>{' '}
    Fluency polishes the English without the Japanese, so nothing checks a rewrite against the source.{' '}
    <button type="button" className="text-indigo underline underline-offset-2" onClick={() => reviewRef.current?.focus()}>
      Choose a Review runner
    </button>
    , or turn Fluency off.
  </p>
</div>
```

Add `const reviewRef = useRef<HTMLSelectElement>(null)` and pass `ref={reviewRef}` to the Review select. Give the Review select `className` that switches `border-rule` / `border-ochre bg-ochre-tint` on `needsReview`.

`TriangleAlert` comes from `lucide-react`, already a dependency.

- [ ] **Step 4: Run the file**

Run: `cd frontend && npx vitest run src/components/settings/PipelineStages.test.tsx`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/settings/PipelineStages.tsx frontend/src/components/settings/PipelineStages.test.tsx
git commit -m "feat: warn when Fluency runs without Review"
```

---

### Task 4: The Reference card

**Files:**
- Modify: `frontend/src/components/settings/PipelineStages.tsx` (add the row), `frontend/src/pages/settings/PipelinePage.tsx` (the wrapping `PartCard`)
- Test: `frontend/src/components/settings/PipelineStages.test.tsx`

**Interfaces:**
- Consumes: `StageRow` from Task 1; the existing `choose(stage, name)` which already writes any key into `stage_runners`.
- Produces: a `Reference runner` select with `aria-label="Reference runner"`.

- [ ] **Step 1: Write the failing test**

```tsx
test('the Reference select defaults to Same as Draft when prepare is unset', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local]} />)
  expect(screen.getByLabelText('Reference runner')).toHaveValue('')
  expect(within(screen.getByLabelText('Reference runner')).getByRole('option', { name: 'Same as Draft' })).toBeInTheDocument()
})

test('choosing a Reference runner writes stage_runners.prepare', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local, { ...local, name: 'careful' }]} />)
  await userEvent.selectOptions(screen.getByLabelText('Reference runner'), 'careful')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local', prepare: 'careful' } })
})

test('a prepare runner missing from the runners list is flagged like any other', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ prepare: 'gone' }} runners={[local]} />)
  expect(screen.getByLabelText('Reference runner')).toHaveValue('gone')
  expect(screen.getAllByText('Missing runner').length).toBeGreaterThan(0)
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/components/settings/PipelineStages.test.tsx -t "Reference"`
Expected: FAIL — no element labelled `Reference runner`.

- [ ] **Step 3: Implement**

`PipelineStages` renders a second card after the stages card. Since `PartCard` lives in the page, `PipelineStages` renders the row inside its own `<section>` wrapper:

```tsx
<section aria-labelledby="reference-heading" className="rounded-card border border-rule bg-surface">
  <h3 id="reference-heading" className="px-5 pt-4 text-pane font-semibold">Reference</h3>
  <div className="mt-3">
    <StageRow
      name="Reference"
      sub="Also names speakers"
      description="Reads the scripts and proposes glossary terms, characters and a style guide for you to check on the Reference page, and names the speaker tags no character matched. One careful pass, not the throughput of a whole run."
    >
      <StageRunnerSelect
        label="Reference runner"
        value={current.prepare ?? ''}
        disabled={busy}
        runners={runners}
        onChange={(name) => void choose('prepare', name)}
        defaultOption={{ value: '', label: 'Same as Draft' }}
      />
    </StageRow>
  </div>
</section>
```

In `PipelinePage.tsx`, the `PartCard title="Pipeline"` wraps only the stages card; render `<PipelineStages>` and let it own both sections. Change the `PartCard` title to `Stages` so it does not repeat the page title.

- [ ] **Step 4: Run the file**

Run: `cd frontend && npx vitest run src/components/settings/PipelineStages.test.tsx`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/settings/PipelineStages.tsx frontend/src/pages/settings/PipelinePage.tsx frontend/src/components/settings/PipelineStages.test.tsx
git commit -m "feat: Reference runner choice"
```

---

### Task 5: Runner rows collapse to name and kind

**Files:**
- Modify: `frontend/src/components/settings/RunnerEditor.tsx` (the card render, lines ~266-436)
- Test: `frontend/src/components/settings/RunnerEditor.test.tsx`

**Interfaces:**
- Consumes: the existing `rows` state and `edit` / `setKind` / `remove` helpers.
- Produces: `const [openId, setOpenId] = useState<number | null>(null)` and a `toggle(id)` helper. Task 6 uses `openId` to decide whether the header Save is reachable.

- [ ] **Step 1: Write the failing test**

```tsx
test('a collapsed runner shows only its name and kind', () => {
  render(<RunnerEditor runners={[saved('my-runner', 'api')]} onSaved={vi.fn()} />)
  expect(screen.getByText('my-runner')).toBeInTheDocument()
  expect(screen.getByText('API')).toBeInTheDocument()
  expect(screen.queryByLabelText('Runner 1 model')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Edit' })).toBeInTheDocument()
})

test('Edit opens the row and Close collapses it', async () => {
  render(<RunnerEditor runners={[saved('my-runner', 'api')]} onSaved={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByLabelText('Runner 1 model')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Close' }))
  expect(screen.queryByLabelText('Runner 1 model')).not.toBeInTheDocument()
})

test('Add runner appends an open row with Name focused and the stock defaults', async () => {
  render(<RunnerEditor runners={[saved('my-runner', 'api')]} onSaved={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  expect(screen.getByText('Untitled runner')).toBeInTheDocument()
  expect(screen.getByLabelText('Runner 2 name')).toHaveFocus()
  expect(screen.getByLabelText('Runner 2 parallel')).toHaveValue(2)
  expect(screen.getByLabelText('Runner 2 lines per call')).toHaveValue(30)
  expect(screen.getByLabelText('Runner 2 timeout')).toHaveValue(120)
})

test('an open row has no divider between its header and its form', async () => {
  render(<RunnerEditor runners={[saved('my-runner', 'api')]} onSaved={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const form = screen.getByLabelText('Runner 1 model').closest('.redit')
  expect(form).not.toHaveClass('border-t')
})
```

`saved` is a small helper to add at the top of the test file:

```tsx
const saved = (name: string, type: 'api' | 'agy'): RunnerView => ({
  name, type, base_url: type === 'api' ? 'http://x/v1' : null, model: 'm', json_mode: true,
  max_concurrency: 2, chunk_size: 30, timeout_s: 120, reasoning: 'default', batch: false, has_key: false,
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/components/settings/RunnerEditor.test.tsx -t "collapsed runner"`
Expected: FAIL — `Runner 1 model` is present without any click.

- [ ] **Step 3: Implement the collapse**

Add `const [openId, setOpenId] = useState<number | null>(null)` to `RunnerEditor`. Render each row as:

```tsx
<Card as="section" key={row.id} aria-label={`Runner ${n}`} className="@container flex flex-col p-0">
  <div className="flex items-center justify-between gap-3 px-4 py-3">
    <div className="flex min-w-0 items-baseline gap-2">
      <span className="truncate font-medium">{row.name || 'Untitled runner'}</span>
      <span className="shrink-0 text-meta text-muted">{isApi ? 'API' : 'agy'}</span>
    </div>
    <button type="button" className={secondaryButton} onClick={() => setOpenId(openId === row.id ? null : row.id)}>
      {openId === row.id ? 'Close' : 'Edit'}
    </button>
  </div>
  {openId === row.id && (
    <div className="redit flex flex-col gap-3 px-4 pb-4">
      {/* every existing field, unchanged: name, kind, model, parallel, lines, timeout, endpoint, reasoning,
          JSON mode, key field, batch, Used by Draft pill */}
      <div className="flex items-center gap-3">
        <button type="button" className={dangerButton} onClick={() => remove(row.id)}>Remove runner</button>
      </div>
    </div>
  )}
</Card>
```

- Remove the `Trash2` icon header button; `Remove runner` is the danger text button in the form footer.
- Keep `aria-label={\`Runner ${n} name\`}` and every other per-field label as-is; the existing tests address them.
- `add()` also sets `setOpenId(newId)` so a new row opens immediately.

- [ ] **Step 4: Run the file**

Run: `cd frontend && npx vitest run src/components/settings/RunnerEditor.test.tsx`
Expected: PASS. Existing tests that address fields directly must click `Edit` first; add that click where a test fails.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/settings/RunnerEditor.tsx frontend/src/components/settings/RunnerEditor.test.tsx
git commit -m "feat: collapse runners to one line each"
```

---

### Task 6: Save runners in the header

**Files:**
- Modify: `frontend/src/components/settings/RunnerEditor.tsx` (the header, the footer, and the new-row path)
- Test: `frontend/src/components/settings/RunnerEditor.test.tsx`

**Interfaces:**
- Consumes: `dirty` and `markSaved` from the existing `useBaseline` call; `openId` from Task 5.
- Produces: nothing new.

- [ ] **Step 1: Write the failing test**

```tsx
test('Save runners sits in the header, is disabled with no changes and states the count', async () => {
  render(<RunnerEditor runners={[saved('my-runner', 'api')]} onSaved={vi.fn()} />)
  const save = screen.getByRole('button', { name: 'Save runners' })
  expect(save).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  expect(screen.getByText('1 unsaved change')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Save runners' })).toBeEnabled()
})
```

```tsx
test('an invalid row still reports its position among all rows', async () => {
  render(<RunnerEditor runners={[saved('my-runner', 'api')]} onSaved={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Add runner' }))
  await userEvent.type(screen.getByLabelText('Runner 2 name'), 'second')
  await userEvent.clear(screen.getByLabelText('Runner 2 lines per call'))
  await userEvent.type(screen.getByLabelText('Runner 2 lines per call'), '0')
  await userEvent.click(screen.getByRole('button', { name: 'Save runners' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Runner 2: lines per call must be 1 to 100.')
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/components/settings/RunnerEditor.test.tsx -t "header"`
Expected: FAIL — the Save button is at the bottom and always enabled.

- [ ] **Step 3: Implement**

Header:

```tsx
<div className="flex flex-wrap items-center gap-3">
  <h3 className="text-pane font-semibold">Runners</h3>
  <span className="text-meta text-muted">{rows.length}</span>
  <div className="ml-auto flex items-center gap-3">
    {dirty && (
      <span className="text-meta text-ochre-ink">
        {changedCount === 1 ? '1 unsaved change' : `${changedCount} unsaved changes`}
      </span>
    )}
    <BusyButton className={primaryButton} disabled={busy || !dirty} onClick={() => save()}>
      Save runners
    </BusyButton>
    <button type="button" className={secondaryButton} onClick={add}>Add runner</button>
  </div>
</div>
```

`changedCount` is the number of rows whose snapshot differs from their saved one plus the number of new rows:

```tsx
const changedCount = rows.filter((row) => !row.saved || JSON.stringify(toSnapshots([row])) !== JSON.stringify(toSnapshots([toRow(0, row.saved)]))).length
```

Delete the bottom `<BusyButton>` block. Keep the `saved` status span and the error paragraph where they are.

- [ ] **Step 4: Run the file**

Run: `cd frontend && npx vitest run src/components/settings/RunnerEditor.test.tsx`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/settings/RunnerEditor.tsx frontend/src/components/settings/RunnerEditor.test.tsx
git commit -m "feat: save runners from the card header"
```

---

### Task 7: Page help, the stages card title, and the sweep

**Files:**
- Modify: `frontend/src/pages/settings/PipelinePage.tsx` (the `help` prop), `frontend/e2e/layout.spec.ts` only if the section list needs it
- Test: `frontend/src/pages/settings/PipelinePage.test.tsx` (create)

**Interfaces:**
- Consumes: nothing.
- Produces: nothing.

- [ ] **Step 1: Write the failing test**

```tsx
test('the page help names one runner per stage and no longer explains the review gate', () => {
  render(<PipelinePage />, { wrapper: ... }) // reuse the harness PipelinePage.test.tsx sets up
  expect(screen.getByText(/Each stage uses one runner\./)).toBeInTheDocument()
  expect(screen.queryByText(/only after review/)).not.toBeInTheDocument()
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/pages/settings/PipelinePage.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Change the copy**

`help`: `Each stage uses one runner. A line that comes through clean is accepted automatically.`

- [ ] **Step 4: Run the suites**

Run: `cd frontend && npm test`
Expected: PASS. Then `cd frontend && npm run build && npm run lint && npm run e2e`.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/settings/PipelinePage.tsx frontend/src/pages/settings/PipelinePage.test.tsx
git commit -m "docs: page help for pipeline and runners"
```

---

## Field check

Run the built app on the owner's machine against `dc5` and check, in both themes at 896 and 1440 px:

1. Stage rows read Draft → Fallback in that order, with no numbers.
2. Setting Fluency and clearing Review raises the banner; the link focuses the Review select.
3. The Reference card shows `Same as Draft`; choosing a runner survives a reload.
4. A runner row collapses to name and kind; Edit opens it; Close collapses it; an open row has no divider above its form.
5. `Save runners` is disabled until something changes, states the count, and saves every row.
6. `Remove runner` is red and, on `dc5`'s runners, is not clicked.
