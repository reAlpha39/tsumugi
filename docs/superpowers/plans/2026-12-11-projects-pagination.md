# Projects List in Pages Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Projects home page shows one page of the searched, filtered and sorted list, with a page-size choice and Previous / Next.

**Architecture:** Frontend only. A pure `pageOf` in `projectList.ts` slices the already-sorted list; `useListFilters` gains the page (in the URL); a small `usePageSize` hook keeps the size in `localStorage`; `ProjectsPage` renders the footer.

**Tech Stack:** React 19, react-router search params, Vitest + Testing Library, Tailwind.

**Spec:** `docs/superpowers/specs/2026-12-11-projects-pagination-design.md`

## Global Constraints

- Page sizes exactly `[10, 25, 50, 100]`; default `25`.
- Page in the address as `page`, left out when it is 1. Page size in `localStorage` key `tsumugi.projects.pageSize`, unknown value falls back to 25.
- Changing `q`, `status`, `engine`, `sort` or the page size returns to page 1.
- Footer copy: `<first>–<last> of <total> projects` (en dash, `project` when total is 1), a `Rows` select, `Previous` and `Next` buttons. No explainer text.
- No sideways scroll at 390 px; Light and Dark.

## Review Focus

- A page past the end (last project on page 2 deleted, or a narrower filter while on page 2): shows the last page, never an empty table.
- `?page=0`, `?page=-1`, `?page=abc`, `?page=2.5`: page 1.
- A stored size of `"7"` or garbage in `localStorage`, or `localStorage` throwing: 25, no crash.
- Deleting a project from the table keeps the current page when it still has rows.
- Search typing still replaces history (no history entry per keystroke) and drops `page`.

---

### Task 1: Paging state and slicing

**Files:**
- Modify: `frontend/src/components/projects/projectList.ts`, `frontend/src/components/projects/useListFilters.ts`
- Create: `frontend/src/components/projects/usePageSize.ts`
- Test: `frontend/src/components/projects/projectList.test.ts`, `frontend/src/components/projects/usePageSize.test.ts`

**Interfaces:**
- Produces: `PAGE_SIZES: readonly [10, 25, 50, 100]`; `pageOf<T>(items: T[], page: number, size: number): { rows: T[]; page: number; pages: number; first: number; last: number }` (page clamped to 1..pages, pages at least 1, `first`/`last` 1-based, both 0 when empty); `UseListFilters` gains `page: number` and `setPage(page: number): void` (`set` and `clear` drop the page); `usePageSize(): [number, (size: number) => void]`.

- [ ] **Step 1: Write failing tests.** In `projectList.test.ts`: `pageOf` of 40 items, page 2, size 25 gives rows 26..40, `pages: 2, first: 26, last: 40`; page 5 of the same gives page 2; page 0 gives page 1; `[]` gives `{ rows: [], page: 1, pages: 1, first: 0, last: 0 }`. In `usePageSize.test.ts` (renderHook): default 25; set 50 persists `localStorage['tsumugi.projects.pageSize'] === '50'` and a fresh hook reads 50; stored `'7'` and `'abc'` read 25; a throwing `localStorage.getItem` reads 25. Add a `useListFilters` case (renderHook in a `MemoryRouter` at `/?page=3&q=a`): `page` is 3; `?page=abc`, `0`, `-1`, `2.5` read 1; `set({ sort: 'name' })` leaves no `page` in the URL; `setPage(1)` leaves no `page`.
- [ ] **Step 2: Run** `npx vitest run src/components/projects` — Expected: the new cases FAIL (not defined).
- [ ] **Step 3: Implement** `PAGE_SIZES` and `pageOf` in `projectList.ts`; `usePageSize` in `usePageSize.ts` (`useState` initialised from `localStorage`, guarded with try/catch); `page`/`setPage` in `useListFilters.ts` (`setPage` keeps the other params and does not replace history).
- [ ] **Step 4: Run** `npx vitest run src/components/projects` — Expected: PASS.
- [ ] **Step 5: Commit** `feat: page and page size for the projects list`.

### Task 2: The paged footer on the Projects page

**Files:**
- Modify: `frontend/src/pages/ProjectsPage.tsx`
- Test: `frontend/src/pages/ProjectsPage.test.tsx`

**Interfaces:**
- Consumes: `pageOf`, `PAGE_SIZES`, `usePageSize`, `UseListFilters.page` / `setPage` from Task 1.

- [ ] **Step 1: Write failing tests** in `ProjectsPage.test.tsx` with 30 projects from `listProjects`: the table has 25 rows and the footer reads `1–25 of 30 projects`; `Previous` is disabled; clicking `Next` shows 5 rows, `26–30 of 30 projects`, `Next` disabled; choosing `10` in the select labelled `Rows` shows 10 rows and `1–10 of 30 projects`; on page 2, typing in the search returns to page 1; at `/?page=9` the footer reads `26–30 of 30 projects`; with 1 project the footer reads `1–1 of 1 project` and both buttons are disabled; a search with no match shows the existing "No project matches" line and no `Previous` / `Next`.
- [ ] **Step 2: Run** `npx vitest run src/pages/ProjectsPage.test.tsx` — Expected: the new cases FAIL.
- [ ] **Step 3: Implement** in `ProjectsPage.tsx`: pass `pageOf(shown, page, size).rows` to `ProjectsTable`; replace the footer `<p>` with a footer holding the range text, the `Rows` native `<select>` (options from `PAGE_SIZES`; changing it calls the size setter and `setPage(1)`) and `Previous` / `Next` buttons using the existing button styles; hide the select and buttons when `shown` is empty. The footer wraps at 720 px and below.
- [ ] **Step 4: Run** `npx vitest run src/pages/ProjectsPage.test.tsx src/components/projects` — Expected: PASS. Then `npx vitest run`, `npm run build`, `npm run lint` — Expected: all pass, lint only the three existing warnings. Then `npm run build && npx playwright test e2e/layout.spec.ts -g projects` — Expected: PASS (the sweep already covers `/`).
- [ ] **Step 5: Commit** `feat: the projects list in pages`.
