# Scripts redesign, part C: phone layout — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Scripts usable on a phone: a top bar with a nav drawer instead of the rail, and one card at a time (scenes, then lines, then line) with back links.

**Architecture:** One breakpoint, `max-[720px]` in Tailwind. The shell change lives in `NavRail` and `ProjectShell` and applies on every page at that width; the drawer is a native `<dialog>` (`showModal`, Esc and backdrop close for free). Scripts adds a `view` state (`scenes` | `lines` | `line`) that only the phone layout reads; wider layouts keep part B's side-by-side cards. Part B must be merged first.

**Tech Stack:** React, TypeScript, Tailwind, vitest + Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-16-scripts-redesign-design.md` (section "Layout", phone). Mockup: `docs/superpowers/specs/assets/2026-11-16-scripts-redesign-mockup.html` at 390 px.

## Global Constraints

- Phone means a viewport up to 720 px (`max-[720px]:`); nothing changes above it.
- Card inset 16 px on a phone (`px-4`); page padding 16 px; no horizontal page scroll at 390 px.
- No gradients, shadows, emoji, all-caps labels or middle-dot strings; Light and Dark both.
- Other pages get the top bar but no phone layout of their own (spec non-goal); do not restyle them.

## Review Focus

- Rotating or resizing from phone width to desktop with a line open: the desktop cards show the same line; nothing stays hidden by a stale `view`.
- Opening a `?line=<id>` link on a phone: it lands on the line card, and back goes to that line's scene.
- Esc on the phone line card goes back to the lines card (not to scenes) and keeps the draft.
- The nav drawer opened on Scripts and a nav item tapped: the drawer closes and the route changes.
- The filter chips row on a phone scrolls sideways without making the page scroll sideways.

---

### Task 1: Phone top bar and nav drawer

**Files:**
- Modify: `frontend/src/components/layout/NavRail.tsx`, `frontend/src/components/layout/ProjectShell.tsx`
- Test: `frontend/src/components/layout/NavRail.test.tsx`

**Interfaces:**
- Produces: on phone widths `ProjectShell`'s frame is `flex-col`; `NavRail` renders a 48 px top bar (project title, and a menu button `aria-label="Open navigation"` with Lucide `Menu`) and hides the rail. The button opens a `<dialog aria-label="Project navigation">` holding the same nav items, Assistant and Settings links as the rail; choosing an item or pressing Esc closes it. The rail markup and tests above 720 px are unchanged.

- [ ] **Step 1: Write the failing tests**

```tsx
test('the menu button opens the navigation dialog with every nav item', ...)
test('choosing an item closes the dialog', ...)
test('the Triage count shows in the dialog', ...)
```

jsdom lacks `HTMLDialogElement.showModal`; stub it in the test (`HTMLDialogElement.prototype.showModal = vi.fn(function () { this.open = true })`).
- [ ] **Step 2: Run** `cd frontend && npx vitest run src/components/layout/NavRail.test.tsx` — Expected: FAIL.
- [ ] **Step 3: Implement.** The bar and rail are both rendered; Tailwind classes pick one (`max-[720px]:hidden` on the rail, `hidden max-[720px]:flex` on the bar), so no JS media query.
- [ ] **Step 4: Run** — Expected: PASS (existing NavRail tests too).
- [ ] **Step 5: Commit** `git commit -m "feat: phone top bar and navigation drawer"`

### Task 2: Scripts one card at a time

**Files:**
- Modify: `frontend/src/pages/AllLinesPage.tsx`, `frontend/src/components/lines/SceneList.tsx`, `LinesCard.tsx`, `LineCard.tsx`, `LineGrid.tsx`
- Test: `frontend/src/pages/AllLinesPage.test.tsx`

**Interfaces:**
- Produces: `type ScriptsView = 'scenes' | 'lines' | 'line'` in page state, written as `data-view` on the page's root. Picking a scene sets `lines`; opening a line sets `line`; closing a line (close, Esc, back) sets `lines`; the lines card's back link (`aria-label="Back to scenes"`, text "Scenes", or "Matching scenes" while searching) sets `scenes`. The line card's back link shows the scene path, or "Search results" while searching. On a phone only the card matching `data-view` shows; the page header hides on `line`; the line card's close button hides (the back link does its job).
- Phone styling (all `max-[720px]:`): search box full width; chip row one line with `overflow-x-auto` inside the card (negative margin to the card edge, no page overflow); the grid's column head hides and each row becomes `minmax(0,1fr) 20px` with, stacked: "{ordinal}  #{id}  {speaker}" meta line, Japanese, English speaker and English; line card footer buttons `flex-1` at 36 px height; the lines card footer drops "Click a line to edit it".

- [ ] **Step 1: Write the failing tests**

```tsx
test('picking a scene shows the lines view', ...)          // root data-view="lines"
test('opening a line shows the line view and back returns to lines', ...)
test('Esc on the line view returns to lines and keeps the draft', ...)
test('the lines back link reads Matching scenes while searching', ...)
test('a ?line= link starts on the line view', ...)
```

- [ ] **Step 2-4:** run (FAIL), implement, run (PASS).
- [ ] **Step 5: Commit** `git commit -m "feat: Scripts phone layout, one card at a time"`

### Task 3: Phone layout sweep

**Files:**
- Modify: `frontend/e2e/layout.spec.ts`

- [ ] **Step 1:** Add a 390 x 844 pass for Scripts in each view (scenes, lines, line, lines while searching), Light and Dark: no horizontal page overflow; only one card visible; the line card's footer buttons fit the width; the chips row may scroll inside itself. Add a 390 px pass for every other page asserting only that the top bar shows and the rail does not.
- [ ] **Step 2:** Run `cd frontend && npm run build && npx playwright test e2e/layout.spec.ts`. Expected: PASS except the known `log prose stays whole while paths wrap inside a narrow pane`.
- [ ] **Step 3: Commit** `git commit -m "test: phone layout sweep for Scripts and the top bar"`
- [ ] **Step 4:** Add to `AGENTS.md`'s field-check list: on the owner's phone over the LAN, open Scripts on `dc5fl`, pick a scene, open a line, edit and go back, search and narrow, open the nav drawer and switch page; Light and Dark.
