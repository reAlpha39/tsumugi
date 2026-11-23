# Collapsible Nav Rail Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the owner collapse the wide (208 px) project nav rail to the existing 56 px icon rail at 1280 px and up, remembered per browser, so the Scripts Lines card gets the room.

**Architecture:** A Tailwind v4 custom variant `wide:` means "at `xl` (80rem) and not inside `[data-rail-collapsed]`". Every `xl:` class in the rail and its children becomes `wide:`, so the compact styles stay the default and collapsing is one attribute on the `<nav>`. `NavRail` owns a `collapsed` boolean read from and written to `localStorage`, and a toggle button shown at `xl` only.

**Tech Stack:** React 19, Tailwind CSS 4.3.3, lucide-react, Vitest + Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-23-nav-rail-collapse-design.md`

## Global Constraints

- Collapsed rail is the existing compact rail: 56 px (`w-14`), icons only, labels as `title`/`sr-only`, Triage count capped at `99+`, run mark and assistant dot kept, RunCard and project title hidden.
- Toggle only at 1280 px and up (`xl`). Phone layout (`max-[720px]`, `NavDrawer`) unchanged.
- Storage key `tsumugi.nav.collapsed`, value `'true'` when collapsed; absent or any other value means expanded. Every read and write in `try/catch`; a failure leaves the rail expanded and the toggle still works for the session.
- Toggle copy: accessible name and `title` "Collapse navigation" when expanded, "Expand navigation" when collapsed. Icons `PanelLeftClose` (expanded) and `PanelLeftOpen` (collapsed).
- Owner UI rules: no gradients, shadows, emoji or animation on the width change; sentence case.
- `ThemeSwitch` is also rendered in `AppHeader` and `NavDrawer`; outside the rail `wide:` must behave exactly like `xl:`.

## Review Focus

- Toggle while the AGY usage popover is open: the popover's `left` follows the rail (68 px collapsed, 220 px expanded) because it is a DOM child of the nav. Covered by the Task 2 e2e at 1440 px.
- Collapsed choice saved, then the window shrinks below 1280 px: rail stays compact and the toggle is hidden; growing back restores the saved choice. Covered by the Task 2 e2e resize step.
- `localStorage` throwing (private mode, blocked storage): rail renders expanded, toggle still collapses it. Covered by a Task 2 unit test.
- `ThemeSwitch` in `AppHeader` (Projects page) at 1440 px still shows the segmented group, not the icon button. Covered by the Task 1 e2e check.
- Collapsed rail on Scripts at 1440 px with a line open: no horizontal page overflow. Covered by the Task 2 e2e.

---

### Task 1: `wide:` variant replaces `xl:` in the rail (no behaviour change)

**Files:**
- Modify: `frontend/src/styles/tokens.css` (after `@import "tailwindcss";`)
- Modify: `frontend/src/components/layout/NavRail.tsx`, `RunCard.tsx` (`RunMark`, line ~61), `ThemeSwitch.tsx` (lines ~31, ~37), `AgyUsage.tsx` (lines ~109–115)
- Test: `frontend/src/components/layout/NavRail.test.tsx`, `ThemeSwitch.test.tsx`, `frontend/e2e/layout.spec.ts`

**Interfaces:**
- Produces: Tailwind variant `wide:`, and the attribute contract `data-rail-collapsed` (present = collapsed) that Task 2 sets on the `<nav>`.

- [ ] **Step 1: Update the unit tests to expect `wide:`**

In `NavRail.test.tsx` (lines 39, 40, 49, 51, 207, 247) and `ThemeSwitch.test.tsx` (lines 48, 50), replace each expected `xl:` class with its `wide:` form, e.g. `toHaveClass('sr-only', 'wide:not-sr-only')`, `toHaveClass('hidden', 'wide:block')`, `toHaveClass('wide:hidden')`, `toHaveClass('hidden', 'wide:flex')`.

- [ ] **Step 2: Run them to see them fail**

Run: `cd frontend && npx vitest run src/components/layout/NavRail.test.tsx src/components/layout/ThemeSwitch.test.tsx`
Expected: FAIL, the elements still carry `xl:` classes.

- [ ] **Step 3: Add the variant to `tokens.css`**

```css
/* At xl, unless inside a collapsed nav rail (the nav itself carries the attribute). */
@custom-variant wide {
  @media (width >= 80rem) {
    &:not([data-rail-collapsed], [data-rail-collapsed] *) {
      @slot;
    }
  }
}
```

- [ ] **Step 4: Swap every `xl:` for `wide:` in the four component files**

Every `xl:` prefix in `NavRail.tsx`, `RunCard.tsx` (`RunMark`), `ThemeSwitch.tsx` and `AgyUsage.tsx` (including `xl:left-[220px]` and `xl:max-w-[calc(100vw-232px)]` on the popover) becomes `wide:`. Leave `max-[720px]:` untouched. After this, `grep -n "xl:" ` on those four files returns nothing.

- [ ] **Step 5: Run unit tests, build and a CSS sanity check**

Run: `cd frontend && npx vitest run src/components/layout && npm run build && grep -c "data-rail-collapsed" dist/assets/*.css`
Expected: tests PASS, build passes, grep count ≥ 1 (the variant compiled).

- [ ] **Step 6: Add an e2e check that the wide rail is unchanged**

In `e2e/layout.spec.ts`, inside `layout sweep`, add `test('the rail is 208 px at 1440 and 56 px at 896; the Projects theme switch stays segmented at 1440')`: at each width go to `/p/layout/lines`, assert `page.getByRole('navigation', { name: 'Project' })` bounding box width is `208` at 1440 and `56` at 896; then at 1440 go to `/` and assert `page.getByRole('group', { name: 'Theme' })` is visible.

- [ ] **Step 7: Run it**

Run: `cd frontend && npm run build && npx playwright test e2e/layout.spec.ts -g "the rail is 208 px"`
Expected: PASS. Also rerun the existing `AGY usage compact table` tests (they pin `left` 220/68): `npx playwright test e2e/layout.spec.ts -g "AGY usage compact"` PASS.

- [ ] **Step 8: Commit**

```bash
git add frontend/src/styles/tokens.css frontend/src/components/layout frontend/e2e/layout.spec.ts
git commit -m "refactor: drive the wide nav rail through a wide: variant"
```

---

### Task 2: Collapse toggle, remembered per browser

**Files:**
- Modify: `frontend/src/components/layout/NavRail.tsx`
- Test: `frontend/src/components/layout/NavRail.test.tsx`, `frontend/e2e/layout.spec.ts`

**Interfaces:**
- Consumes: `wide:` variant and `data-rail-collapsed` from Task 1.
- Produces: `export const NAV_COLLAPSED_KEY = 'tsumugi.nav.collapsed'` from `NavRail.tsx` (tests import it).

- [ ] **Step 1: Write the failing unit tests** (in `NavRail.test.tsx`; clear `localStorage` in `beforeEach`)

```tsx
test('the toggle collapses the rail and remembers it', async () => {
  const { unmount } = await renderRail(<MemoryRouter><NavRail slug="s" project={project()} /></MemoryRouter>)
  const nav = screen.getByRole('navigation', { name: 'Project' })
  expect(nav).not.toHaveAttribute('data-rail-collapsed')
  await userEvent.click(screen.getByRole('button', { name: 'Collapse navigation' }))
  expect(nav).toHaveAttribute('data-rail-collapsed')
  expect(localStorage.getItem(NAV_COLLAPSED_KEY)).toBe('true')
  unmount()
  await renderRail(<MemoryRouter><NavRail slug="s" project={project()} /></MemoryRouter>)
  expect(screen.getByRole('navigation', { name: 'Project' })).toHaveAttribute('data-rail-collapsed')
  await userEvent.click(screen.getByRole('button', { name: 'Expand navigation' }))
  expect(screen.getByRole('navigation', { name: 'Project' })).not.toHaveAttribute('data-rail-collapsed')
  expect(localStorage.getItem(NAV_COLLAPSED_KEY)).not.toBe('true')
})

test('the toggle shows only at xl and carries its name as a tooltip', async () => {
  await renderRail(<MemoryRouter><NavRail slug="s" project={project()} /></MemoryRouter>)
  const toggle = screen.getByRole('button', { name: 'Collapse navigation' })
  expect(toggle).toHaveClass('hidden', 'xl:flex')
  expect(toggle).toHaveAttribute('title', 'Collapse navigation')
})

test('a storage that throws leaves the rail expanded and the toggle working', async () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('blocked') })
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('blocked') })
  await renderRail(<MemoryRouter><NavRail slug="s" project={project()} /></MemoryRouter>)
  const nav = screen.getByRole('navigation', { name: 'Project' })
  expect(nav).not.toHaveAttribute('data-rail-collapsed')
  await userEvent.click(screen.getByRole('button', { name: 'Collapse navigation' }))
  expect(nav).toHaveAttribute('data-rail-collapsed')
})
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd frontend && npx vitest run src/components/layout/NavRail.test.tsx`
Expected: FAIL, no button named "Collapse navigation".

- [ ] **Step 3: Implement in `NavRail.tsx`**

- `readCollapsed(): boolean` and `writeCollapsed(collapsed: boolean): void`, following `readOpen`/`writeOpen` in `AssistantProvider.tsx` (write `'true'`, or `removeItem` when expanded).
- `const [collapsed, setCollapsed] = useState(readCollapsed)`; toggling sets state and writes.
- `<nav ... data-rail-collapsed={collapsed ? '' : undefined}>`.
- Toggle button in the bottom group, after All projects and before `ThemeSwitch`, using `itemClass({ isActive: false })` plus `hidden xl:flex w-full` (plain `xl:`, not `wide:`, so it stays visible when collapsed). Name and `title` per Global Constraints, icon 16 px `aria-hidden`, label text in `<span className="sr-only wide:not-sr-only">`.

- [ ] **Step 4: Run the unit tests**

Run: `cd frontend && npx vitest run src/components/layout`
Expected: PASS.

- [ ] **Step 5: Write the e2e test** (in `layout sweep`)

`test('the collapsed rail gives Scripts its width in both themes')`: for `light` and `dark` at 1440×900, `addInitScript` clearing `tsumugi.nav.collapsed`, go to `/p/layout/lines`, set `html.dataset.theme`; click "Collapse navigation"; assert the nav width is `56`; open the first line (click the first row of the line grid) and assert `document.documentElement.scrollWidth - clientWidth <= 2`; open AGY usage and assert the dialog's `left` is `68`, close it; reload and assert the nav is still `56` and the button reads "Expand navigation"; resize to 1024 and assert the toggle is hidden and the nav is `56`; resize back to 1440, click "Expand navigation", assert `208`. Screenshot to `/tmp/nav-collapsed-${theme}.png`.

- [ ] **Step 6: Run it**

Run: `cd frontend && npm run build && npx playwright test e2e/layout.spec.ts -g "collapsed rail"`
Expected: PASS (two tests).

- [ ] **Step 7: Full frontend checks**

Run: `cd frontend && npm test && npm run lint && npx playwright test e2e/layout.spec.ts`
Expected: vitest all pass (the known `NeedsYou.test.tsx` flake reruns clean); lint shows only the three existing warnings; e2e passes except the known `log prose stays whole while paths wrap inside a narrow pane`.

- [ ] **Step 8: Commit**

```bash
git add frontend/src/components/layout/NavRail.tsx frontend/src/components/layout/NavRail.test.tsx frontend/e2e/layout.spec.ts
git commit -m "feat: collapse the nav rail to icons on wide screens"
```
