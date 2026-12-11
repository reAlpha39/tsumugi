# Projects table header sort Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sort the Projects table by clicking a column heading, ascending or descending, replace the Patch column with a Lines column, and keep the Sort select only on phones.

**Architecture:** The sort key and a new direction live in the URL through `useListFilters`. `sortProjects` takes the direction. `ProjectsTable` renders the sortable headings and reports clicks to `ProjectsPage`, which flips or switches the sort. Frontend only.

**Tech Stack:** React, TypeScript, Tailwind, Lucide, Vitest + Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-12-projects-header-sort-design.md`

## Global Constraints

- Sortable headings: Game (`title`), Progress (`progress`), Lines (`lines`), Triage (`triage`), Last run (`recent`). The actions column is not sortable.
- Natural direction: `title` is `asc`; `recent`, `progress`, `lines` and `triage` are `desc`.
- URL: `?sort=<key>&dir=<asc|desc>`. `sort` is left out when it is `recent`, and `dir` when it equals the key's natural direction. An invalid `dir` reads as the natural direction. Any sort or direction change drops `page`.
- Columns, in order: Game, Progress, Lines, Triage, Last run, actions. Patch is gone (heading, cell and the phone `Patch:` line).
- Lines cell: `progress.total.toLocaleString('en-GB')`, with the phone prefix `Lines: `.
- Sorted heading: Lucide `ArrowUp` (asc) or `ArrowDown` (desc), size 14, `aria-hidden`. `aria-sort="ascending"` or `"descending"` on the sorted `<th>` only. Unsorted headings show no icon.
- Sort select: hidden at 720 px and up (`min-[720px]:hidden`). Its options: Last activity, Title, Progress, Lines, Triage. It shows no direction.
- UI rules (AGENTS.md): no gradients, no shadows, no new colours, no all-caps labels.

## Review Focus

- `?sort=title&dir=bogus` should read as A to Z, and `?sort=title&dir=asc` should drop `dir` from the address on the next change. Task 2 tests both.
- Clicking a heading while on page 3 should go back to page 1. Task 2 tests that `set({ dir })` drops `page`.
- After a desktop `dir=asc`, picking another sort in the phone select should use that key's natural direction, not keep `asc`. Task 2 tests that `set({ sort })` drops `dir`.
- Projects that tie (same Triage count) should keep the server's order in both directions. Task 1 tests this.
- Old links `?sort=lines` should still sort largest first. The existing `ProjectsPage` test covers it; Task 3 keeps it.

---

### Task 1: Sort keys and direction in `projectList`

**Files:**
- Modify: `frontend/src/components/projects/projectList.ts` (`SortKey`, `SORTS`, `sortProjects`)
- Test: `frontend/src/components/projects/projectList.test.ts`

**Interfaces:**
- Produces:
  - `type SortKey = 'recent' | 'title' | 'progress' | 'lines' | 'triage'`
  - `type SortDir = 'asc' | 'desc'`
  - `naturalDir(key: SortKey): SortDir`
  - `sortProjects(list: ProjectOut[], key: SortKey, dir: SortDir = naturalDir(key)): ProjectOut[]`
  - `SORTS` in order `recent`, `title`, `progress`, `lines`, `triage`, with labels `Last activity`, `Title`, `Progress`, `Lines`, `Triage`.

- [ ] **Step 1: Write the failing tests**

In `projectList.test.ts`:
- Update the `tabs and sorts` test: keys `['recent', 'title', 'progress', 'lines', 'triage']`, labels `['Last activity', 'Title', 'Progress', 'Lines', 'Triage']`.
- Add these tests (`project(progress, extra)` from `test/factories`):

```ts
test('natural direction: title ascending, the rest descending', () => {
  expect(naturalDir('title')).toBe('asc')
  for (const key of ['recent', 'progress', 'lines', 'triage'] as const) expect(naturalDir(key)).toBe('desc')
})

test('triage sorts by needs_you, descending by default', () => {
  const list = [project({ needs_you: 1 }, { id: 'a' }), project({ needs_you: 9 }, { id: 'b' })]
  expect(sortProjects(list, 'triage').map((p) => p.id)).toEqual(['b', 'a'])
})

test('asc and desc reverse every key', () => {
  const list = [
    project({ total: 5, needs_you: 2, accepted: 5 }, { id: 'a', title: 'Alpha', updated_at: '2026-10-01T00:00:00Z' }),
    project({ total: 50, needs_you: 7, accepted: 5 }, { id: 'b', title: 'Beta', updated_at: '2026-11-01T00:00:00Z' }),
  ]
  for (const key of ['recent', 'title', 'progress', 'lines', 'triage'] as const) {
    const asc = sortProjects(list, key, 'asc').map((p) => p.id)
    expect(sortProjects(list, key, 'desc').map((p) => p.id)).toEqual([...asc].reverse())
  }
  expect(sortProjects(list, 'title', 'desc').map((p) => p.id)).toEqual(['b', 'a'])
})

test('ties keep the input order in both directions', () => {
  const list = [project({ needs_you: 3 }, { id: 'x' }), project({ needs_you: 3 }, { id: 'y' })]
  expect(sortProjects(list, 'triage', 'asc').map((p) => p.id)).toEqual(['x', 'y'])
  expect(sortProjects(list, 'triage', 'desc').map((p) => p.id)).toEqual(['x', 'y'])
})
```

Existing `sortProjects` tests without a direction stay unchanged; they now cover the default.

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/projects/projectList.test.ts`
Expected: FAIL (`naturalDir` is not exported, and there is no `triage` sort).

- [ ] **Step 3: Implement in `projectList.ts`**

Add an ascending comparator for each key:
- `recent`: `lastActivity`
- `title`: `localeCompare(…, 'ja')`
- `progress`: `doneRatio`
- `lines`: `progress.total`
- `triage`: `progress.needs_you`

Multiply the result by `dir === 'asc' ? 1 : -1`. Keep `[...list].sort` (`Array.prototype.sort` is stable). Export `naturalDir` and `SortDir`.

- [ ] **Step 4: Run to verify they pass**

Run: `cd frontend && npx vitest run src/components/projects/projectList.test.ts`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/projects/projectList.ts frontend/src/components/projects/projectList.test.ts
git commit -m "feat: projects sort takes a direction and a Triage key"
```

---

### Task 2: `dir` in the address (`useListFilters`)

**Files:**
- Modify: `frontend/src/components/projects/useListFilters.ts`
- Test: `frontend/src/components/projects/useListFilters.test.tsx`

**Interfaces:**
- Consumes: `SortDir`, `naturalDir` from Task 1.
- Produces: `ListFilters` gains `dir: SortDir`. `set(next: Partial<ListFilters>)` keeps its signature. A `next` that holds `sort` but no `dir` resets `dir` to `naturalDir(next.sort)`. `clear()` resets `dir` too.

- [ ] **Step 1: Write the failing tests**

In `useListFilters.test.tsx`:

```ts
test('dir reads from the address, and an invalid or missing dir is the natural one', () => {
  expect(at('/?sort=title&dir=desc').result.current.filters.dir).toBe('desc')
  expect(at('/?sort=title&dir=bogus').result.current.filters.dir).toBe('asc')
  expect(at('/?sort=lines').result.current.filters.dir).toBe('desc')
  expect(at('/').result.current.filters.dir).toBe('desc')
})

test('dir is left out of the address when it is the natural one', () => {
  const { result } = at('/?sort=title&dir=desc')
  act(() => result.current.filters.set({ dir: 'asc' }))
  expect(result.current.search).toBe('?sort=title')
})

test('flipping dir goes back to page 1', () => {
  const { result } = at('/?sort=title&page=3')
  act(() => result.current.filters.set({ dir: 'desc' }))
  expect(result.current.search).toBe('?sort=title&dir=desc')
})

test('picking another sort drops an earlier dir', () => {
  const { result } = at('/?sort=title&dir=desc')
  act(() => result.current.filters.set({ sort: 'lines' }))
  expect(result.current.search).toBe('?sort=lines')
  expect(result.current.filters.dir).toBe('desc')
})
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/projects/useListFilters.test.tsx`
Expected: FAIL (`dir` is undefined).

- [ ] **Step 3: Implement in `useListFilters.ts`**

- Read `dir` after `sort`: use the param when it is `'asc'` or `'desc'`, else `naturalDir(sort)`.
- In `set`, when `'sort' in next && !('dir' in next)`, merge `dir: naturalDir(merged.sort)`.
- When writing the URL, write `dir` only if it differs from `naturalDir(merged.sort)`.
- The other keys keep their `DEFAULTS` comparison.
- Keep the key order `q`, `status`, `engine`, `sort`, `dir`, so `dir` follows `sort` in the address.

- [ ] **Step 4: Run to verify they pass**

Run: `cd frontend && npx vitest run src/components/projects/useListFilters.test.tsx`
Expected: PASS, including the existing tests.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/projects/useListFilters.ts frontend/src/components/projects/useListFilters.test.tsx
git commit -m "feat: projects list keeps the sort direction in the address"
```

---

### Task 3: Sortable headings, the Lines column and the phone-only select

**Files:**
- Modify: `frontend/src/components/projects/ProjectsTable.tsx` (headings, Patch cell out, Lines cell in)
- Modify: `frontend/src/components/projects/ProjectsToolbar.tsx` (Sort select hidden at 720 px and up)
- Modify: `frontend/src/pages/ProjectsPage.tsx` (pass `dir` to `sortProjects`; wire `onSort`)
- Modify: `frontend/e2e/layout.spec.ts` (Projects toolbar test)
- Test: `frontend/src/pages/ProjectsPage.test.tsx`

**Interfaces:**
- Consumes: `SortKey`, `SortDir`, `sortProjects(list, key, dir)` (Task 1); `filters.dir` and `filters.set` (Task 2).
- Produces: `ProjectsTable` props gain `sort: SortKey`, `dir: SortDir` and `onSort: (key: SortKey) => void`.

- [ ] **Step 1: Write the failing tests**

In `ProjectsPage.test.tsx`:
- Rename the test `lists projects with progress, triage, patch and last run…` to `…progress, lines, triage and last run…`.
  - Replace `expect(screen.getByText('Installed'))…` with `expect(screen.queryByText('Installed')).toBeNull()` and `expect(screen.queryByRole('columnheader', { name: 'Patch' })).toBeNull()`.
  - Add `expect(screen.getByRole('cell', { name: 'Lines: 200' })).toBeInTheDocument()`.
- Add:

```ts
test('clicking a heading sorts by it, and a second click flips the direction', async () => {
  const user = userEvent.setup()
  const list = [named('a', 'Beta', {}, { needs_you: 1 }), named('b', 'Alpha', {}, { needs_you: 9 })]
  mount(list)
  await screen.findByRole('link', { name: 'Alpha' })
  const game = () => screen.getByRole('columnheader', { name: 'Game' })
  expect(game()).not.toHaveAttribute('aria-sort')
  expect(screen.getByRole('columnheader', { name: 'Last run' })).toHaveAttribute('aria-sort', 'descending')

  await user.click(screen.getByRole('button', { name: 'Game' }))
  expect(rowTitles()).toEqual(['Alpha', 'Beta'])
  expect(game()).toHaveAttribute('aria-sort', 'ascending')

  await user.click(screen.getByRole('button', { name: 'Game' }))
  expect(rowTitles()).toEqual(['Beta', 'Alpha'])
  expect(game()).toHaveAttribute('aria-sort', 'descending')

  await user.click(screen.getByRole('button', { name: 'Triage' }))
  expect(rowTitles()).toEqual(['Alpha', 'Beta'])
  expect(screen.getByRole('columnheader', { name: 'Triage' })).toHaveAttribute('aria-sort', 'descending')
  expect(game()).not.toHaveAttribute('aria-sort')
})

test('the Sort select lists Lines and Triage', async () => {
  mount([named('a', 'Alpha')])
  await screen.findByRole('link', { name: 'Alpha' })
  const options = within(screen.getByRole('combobox', { name: 'Sort' })).getAllByRole('option').map((o) => o.textContent)
  expect(options).toEqual(['Last activity', 'Title', 'Progress', 'Lines', 'Triage'])
})
```

The existing `engine and sort read from the URL…` test (`?sort=lines`, Big first) stays as it is.

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/pages/ProjectsPage.test.tsx`
Expected: FAIL (there is no `Game` button and no Lines cell).

- [ ] **Step 3: Implement**

`ProjectsTable.tsx`:
- Add a small `SortHeading({ label, sortKey, sort, dir, onSort })` in the same file.
  - The `<th>` keeps the current `head` classes and carries `aria-sort` only when `sortKey === sort`.
  - Inside it, a `<button type="button">` with `inline-flex items-center gap-1 hover:text-ink`. Its text is `label`, followed by `ArrowUp`/`ArrowDown` (size 14, `aria-hidden`) when sorted.
  - The heading text stays at its current x position, because the `<th>` keeps its padding and the button adds none.
- Headings: Game (`title`, keep `pl-5`), Progress (`progress`), Lines (`lines`), Triage (`triage`), Last run (`recent`), then the plain actions heading.
- Delete the Patch `<td>`. After the Progress cell, add the Lines cell: `<td className={`${CELL} ${FULL}`}><Prefix>Lines</Prefix>{total}</td>`, with the total formatted `en-GB`.

`ProjectsPage.tsx`:
- Pass `dir` to `sortProjects` and to the `useMemo` deps.
- Render `<ProjectsTable … sort={sort} dir={dir} onSort={(key) => filters.set(key === sort ? { dir: dir === 'asc' ? 'desc' : 'asc' } : { sort: key })} />`.

`ProjectsToolbar.tsx`:
- Give the Sort select `min-[720px]:hidden`.
- Make the filter grid hold two columns at 720 px and up: `grid-cols-3 min-[720px]:grid-cols-2`, width `min-[720px]:w-[min(100%,23rem)]`. Keep the phone layout (`max-[720px]:w-full`, three columns).

`e2e/layout.spec.ts`, test `Projects toolbar keeps search and equal filters on one row at 896 and 1440`:
- Measure only visible selects: `selects.filter(s => s.checkVisibility())`.
- Change `filters[2]` to `filters[filters.length - 1]`.
- Add `expect(measured.filters).toHaveLength(2)` at 896 and 1440.
- After the 680 px check, add a 390 px check: the `Sort` select is visible and `thead` is hidden (`page.locator('thead').first()` `toBeHidden()`).

- [ ] **Step 4: Run the unit tests**

Run: `cd frontend && npx vitest run src/pages/ProjectsPage.test.tsx src/components/projects`
Expected: PASS.

- [ ] **Step 5: Run the full checks**

Run: `cd frontend && npm test && npm run build && npm run lint && npx playwright test e2e/layout.spec.ts -g "Projects"`
Expected:
- all vitest pass (`NeedsYou.test.tsx` "falls back to All" is a known flake; rerun once);
- build clean;
- lint shows only the three existing `GetScriptsPanel.tsx` warnings;
- the Projects e2e tests pass.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/projects/ProjectsTable.tsx frontend/src/components/projects/ProjectsToolbar.tsx frontend/src/pages/ProjectsPage.tsx frontend/src/pages/ProjectsPage.test.tsx frontend/e2e/layout.spec.ts
git commit -m "feat: sort the projects table by its headings; Lines replaces Patch"
```

---

### Task 4: Hand-off notes

**Files:**
- Modify: `AGENTS.md` ("Where the plan stands": one short entry)

- [ ] **Step 1: Add the entry**

Add one paragraph under "Where the plan stands": Projects header sort, the branch, merged or not, the test counts from Task 3 Step 5, and the field check. The field check: on the owner's link, in Light and Dark at 896 and 1440 px, click each heading twice and watch the arrow and the order; on a 390 px phone, the Sort select works and no heading row shows.

- [ ] **Step 2: Commit**

```bash
git add AGENTS.md docs/superpowers/specs/2026-12-12-projects-header-sort-design.md docs/superpowers/plans/2026-12-12-projects-header-sort.md
git commit -m "docs: projects header sort spec, plan and hand-off"
```
