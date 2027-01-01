# The Reference group folds: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the five pages under Reference fold away in the sidebar and the phone drawer, and with icons only they open in a menu beside one icon.

**In short**

- Three tasks. Part 1 of 3 of the design; it needs nothing from the other two parts and they need nothing from it.
- Only the frontend changes. Nothing is pushed or deployed without the owner's word.

**Architecture:** the sidebar learns in code, not only in CSS, whether it is wide, with the same rule as the `wide` variant. So what is not shown is not in the page at all. `NavRail` keeps the list and the fold state; the menu beside the icon is a component of its own.

**Tech stack:** React, react-router, Tailwind, Lucide; vitest, Playwright. No new dependency.

**Spec:** `docs/superpowers/specs/2027-01-01-overview-reference-home-design.md`, section "The sidebar". **Mockup:** `.superpowers/overview-reference-mock/src/NavRail.tsx` and `NavDrawer.tsx` in the main checkout (git-ignored), the source for sizes and classes, not for behaviour.

## Global constraints

- Tests first: write it, see it fail, implement, see it pass. Commits `<type>: <description>`, no game names in them, nothing pushed.
- UI: no gradients, shadows, emoji or all-caps labels; no explaining captions; IBM Plex Sans; Light and Dark.
- Made-up names in tests and docs. The repo is public.
- Exactly one visible item of the sidebar's list carries `aria-current`. The open menu is a list of its own.
- Exact texts: the arrow's name "Reference pages", its tooltip "Hide Reference pages" / "Show Reference pages".
- The state is the key `tsumugi.nav.reference-folded` in `localStorage`: `"true"` when folded, absent when not.
- Functions that are not components live in `.ts` files (`react/only-export-components`); lint keeps its three known warnings.
- Run commands from `frontend/` (`npx vitest run <path>`, `npm run lint`, `npm run build`, `npx playwright test e2e/layout.spec.ts`).

## Review focus

Cases the design implies but does not spell out. Each has a test in the task named.

1. An audit leaves 1,000 terms: the icon's badge says "99+" and its name the whole sum (task 2).
2. The list scrolls, or the window becomes wide, while the menu is open: the menu closes and does not float beside another icon (task 2).
3. A second tap on the icon while the menu is open goes to Reference; it does not only open the menu again (task 2).
4. In a window 500 px high the whole menu is inside the window (task 3).
5. Folding while one of the five pages is open keeps the page and its name in the browser tab (task 1).

## Before task 1

Make the worktree `.claude/worktrees/nav-fold` on `feat/reference-fold` from `main` (superpowers:using-git-worktrees), set up as AGENTS.md says. The design and its three plans are uncommitted in the main checkout: unless another part has brought them to `main`, copy the four files over and commit them first, `docs: plan the filled Overview and Reference pages`. The main checkout holds uncommitted work of other sessions: leave it alone.

---

### Task 1: Folding, in the wide sidebar and the drawer

**Files:**
- Create: `frontend/src/components/layout/navItems.ts`, `frontend/src/components/layout/navItems.test.ts`
- Modify: `frontend/src/components/layout/NavRail.tsx`, `frontend/src/components/layout/NavDrawer.tsx`
- Test: `frontend/src/components/layout/NavRail.test.tsx`

**Interfaces, produced:**

```ts
// navItems.ts; NavItem moves here from NavDrawer.tsx and keeps its fields
export function readFlag(key: string): boolean                 // "true" and nothing else; false when storage throws
export function writeFlag(key: string, isOn: boolean): void    // removes the key for false; never throws
export const sumOf = (pages: NavItem[]): number                // of their counts
/** What `aria-current` says on an item: 'page' when it is open itself, 'true' when one of its pages is open and not shown. */
export function currentMark(item: NavItem, arePagesShown: boolean): 'page' | 'true' | undefined
// NavRail.tsx
export const NAV_REFERENCE_KEY = 'tsumugi.nav.reference-folded'
// NavDrawer gets two props: isFolded: boolean; onFold: () => void
```

- [ ] **Step 1: Write the failing tests.** In `navItems.test.ts`, `currentMark` for the four cases of its comment and for an item without pages. In `NavRail.test.tsx`, a new `describe('the Reference group')`; `beforeEach` clears `localStorage`:

```tsx
const WAITS = { glossary: 4, characters: 2, style_guide: 0, audit: 7 }
const show = (path: string) => renderRail(<MemoryRouter initialEntries={[path]}><NavRail slug="s" project={{ ...project(), reference_waiting: WAITS }} /></MemoryRouter>)
const arrow = () => screen.getByRole('button', { name: 'Reference pages' })
const marks = () => screen.getAllByRole('link').filter((a) => a.hasAttribute('aria-current')).map((a) => [a.textContent, a.getAttribute('aria-current')])

test('the arrow folds the pages away, shows their sum, and remembers it', async () => {
  const { unmount } = await show('/p/s/lines')
  expect(arrow()).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByRole('link', { name: 'Reference' })).toBeInTheDocument() // no number while its pages show theirs
  await userEvent.click(arrow())
  expect(arrow()).toHaveAttribute('aria-expanded', 'false')
  expect(screen.queryByRole('link', { name: /^Glossary/ })).toBeNull()
  expect(screen.getByRole('link', { name: /^Reference\s*13$/ })).toBeInTheDocument()
  expect(localStorage.getItem(NAV_REFERENCE_KEY)).toBe('true')
  unmount()
  await show('/p/s/reference?tab=glossary') // opening a page does not unfold it
  expect(screen.queryByRole('group', { name: 'Reference pages' })).toBeNull()
})

test.each([
  ['/p/s/reference', false, [['Reference', 'page']]],
  ['/p/s/reference?tab=routes', false, [['Routes', 'page']]],
  ['/p/s/reference', true, [['Reference13', 'page']]],
  ['/p/s/reference?tab=routes', true, [['Reference13', 'true']]],
])('at %s, folded %s, one item is marked', async (path, folded, expected) => {
  if (folded) localStorage.setItem(NAV_REFERENCE_KEY, 'true')
  await show(path)
  expect(marks()).toEqual(expected)
})

test('folding on a page keeps the page and the name in the browser tab', async () => {
  await show('/p/s/reference?tab=routes')
  await userEvent.click(arrow())
  expect(document.title).toBe('Routes · Sample')
  expect(marks()).toEqual([['Reference13', 'true']])
})
```

  More cases: with the three `Storage.prototype` mocks that throw (as in the collapse test) the arrow still folds; folded on `?tab=routes` the item brought into view is Reference (as in "the current item is brought into view once"). Under "on a phone": the drawer's arrow folds and the dialog stays open; folded on `?tab=routes` the drawer opens with the focus on Reference.

- [ ] **Step 2: See them fail:** `npx vitest run src/components/layout`
- [ ] **Step 3: Implement.** The row and the arrow are two controls side by side, never a button inside a link. Both lookups of `[aria-current="page"]` (the list in `NavRail.tsx`, the first focus in `NavDrawer.tsx`) become `[aria-current]`. `readCollapsed` and `writeCollapsed` become `readFlag` and `writeFlag`. Until task 2 the narrow rail keeps its boxed icons.
- [ ] **Step 4: See them pass:** `npx vitest run src/components/layout`, `npm run build`, `npm run lint`
- [ ] **Step 5: Commit** `feat: the Reference pages fold away in the sidebar`

---

### Task 2: One icon with a menu

**Files:**
- Create: `frontend/src/components/layout/useMedia.ts`, `frontend/src/components/layout/IconMenu.tsx`, `frontend/src/components/layout/IconMenu.test.tsx`
- Modify: `frontend/src/components/layout/NavRail.tsx`
- Test: `frontend/src/components/layout/NavRail.test.tsx`

**Interfaces:**
- Consumes: `NavItem`, `sumOf`, `currentMark` from task 1.
- Produces:

```ts
/** Whether the window matches, followed live; `fallback` where there is no matchMedia (jsdom). */
export function useMedia(query: string, fallback: boolean): boolean
```
```tsx
/** An item whose pages open in a menu beside its icon. `icon` is the item's content, as the other rows draw it. */
export function IconMenu({ item, pages, icon }: { item: NavItem; pages: NavItem[]; icon: ReactNode }): JSX.Element
```

- [ ] **Step 1: Write the failing tests.** `NavRail.test.tsx` sets `NAV_COLLAPSED_KEY` to get the narrow rail; one test stubs `matchMedia` to not match instead and expects the same.

```tsx
test('with icons only there is one Reference icon with the sum and no arrow', async () => {
  localStorage.setItem(NAV_COLLAPSED_KEY, 'true')
  await show('/p/s/reference?tab=audit')
  expect(screen.queryByRole('button', { name: 'Reference pages' })).toBeNull()
  expect(screen.queryByRole('link', { name: /^Audit/ })).toBeNull()
  expect(marks()).toEqual([['Reference13', 'true']])
  expect(screen.getByRole('link', { name: /^Reference/ })).toHaveAttribute('aria-expanded', 'false')
})
```

  `IconMenu.test.tsx`, with `menu = () => screen.queryByRole('group', { name: 'Reference' })`:

```tsx
test('a mouse opens it by hovering and it closes 200 ms after the pointer has left', () => {
  vi.useFakeTimers()
  show()
  fireEvent.pointerEnter(box(), { pointerType: 'mouse' })
  expect(within(menu()!).getAllByRole('link').map((a) => a.textContent)).toEqual(['Reference', 'Glossary4', 'Characters2', 'Style guide', 'Audit7', 'Routes'])
  fireEvent.pointerLeave(box(), { pointerType: 'mouse' })
  act(() => vi.advanceTimersByTime(199))
  expect(menu()).not.toBeNull()
  act(() => vi.advanceTimersByTime(1))
  expect(menu()).toBeNull()
})

test('the first tap opens it and stays on the page, the second goes to Reference', () => {
  vi.useFakeTimers()
  show('/p/s/lines')
  tap(icon())                                             // as a finger does: see below
  act(() => vi.advanceTimersByTime(1000))
  expect(menu()).not.toBeNull()                           // the finger has left, and that closes nothing
  expect(address()).toBe('/p/s/lines')
  tap(icon())
  expect(address()).toBe('/p/s/reference')
  expect(menu()).toBeNull()
})
```

  `tap` fires `pointerenter`, `pointerdown`, `pointerup`, `pointerleave`, all with `pointerType: 'touch'`, and then `click`: a real tap also enters and leaves. Real timers come back after each test.

  More cases, one test each: opened by hovering while the focus is elsewhere on the page, Esc closes it and the focus stays where it was; the pointer coming back within 200 ms keeps it open; a mouse click on the icon goes to Reference and closes; a click on a page goes there and closes; a tap outside closes; the right arrow key opens it with the focus on its first link; Esc closes it with the focus back on the icon, and the event does not reach `window`; the focus moving past its end closes it; a `scroll` of the list and a `resize` close it; `aria-expanded` follows it; in the menu only the open page is marked, `page`; a sum of 1,026 shows "99+" and the name holds 1026.

- [ ] **Step 2: See them fail:** `npx vitest run src/components/layout`
- [ ] **Step 3: Implement.** Wide is `useMedia('(width >= 80rem)', true) && !collapsed`, the rule of the `wide` variant in `tokens.css`; say so beside both. The menu is `fixed`, because the list around it scrolls: left at the group's right edge, top so that it ends inside the window. Its classes are the mockup's: `w-48 rounded-card border border-rule bg-surface p-1` inside a wrapper with `pl-3`, so the pointer crosses no gap. Opening and closing by hovering is for the mouse only and ignores `touch`. Take the pointer's kind from `pointerdown`: a `click` carries none in older Safari. The Reference icon has no `title`, because its tooltip would lie over the menu. The boxed icons and their classes go.
- [ ] **Step 4: See them pass:** the same command, then `npm run build`, `npm run lint`. "compact rail keeps named and titled navigation items" no longer expects a `title` on Reference in the narrow rail.
- [ ] **Step 5: Commit** `feat: with icons only the Reference pages open in a menu`

---

### Task 3: In the browser, and the docs

**Files:**
- Modify: `frontend/e2e/layout.spec.ts`
- Modify: `docs/architecture.md` ("Reference pages"), `docs/status-log.md`, `AGENTS.md` (an open field check, the test counts)

- [ ] **Step 1: Change and add the browser tests**
  - In "Reference with ... and work waiting fits": at 896 px the one Reference badge says 13 and is whole inside its list. The checks of the three boxed badges go.
  - The test at 1280 x 600 also runs folded: on `?tab=routes` Reference is the item in view, marked `true`.
  - The phone test also folds in the drawer: the five pages go, the drawer stays, and after a reload it is still folded.
  - New, at 896 x 500: hovering the Reference icon shows all six links inside the window (`toBeInViewport({ ratio: 1 })`); moving the mouse onto "Routes" in steps keeps the menu open, and a click opens Routes. With `hasTouch`, the first tap opens the menu and keeps the address.
- [ ] **Step 2: Run them:** `npx playwright test e2e/layout.spec.ts`, then `npm run e2e` once.
- [ ] **Step 3: Look** at Light and Dark: 1440 x 900 folded and unfolded, 896 px with the menu open, a phone's drawer folded. The arrow lines up with the numbers; no row jumps when it folds.
- [ ] **Step 4: Docs.** Architecture: the fold, its key, and that the sidebar's width is also known in code. Status log: one entry. AGENTS.md: a field check on Windows and a real phone (the arrow, the first tap on the icon), and the test counts.
- [ ] **Step 5: All tests:** `npm test`, `npm run lint`, `npm run build`, and from `backend/` `.venv/bin/python -m pytest tests/test_agents_md.py` (the size of AGENTS.md). Commit `docs: the Reference group folds`.
