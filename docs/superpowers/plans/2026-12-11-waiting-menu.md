# Waiting on you header menu Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the Projects page's "Waiting on you" card with a header button that opens a one-row-per-project panel.

**Architecture:** `waitingRows` in `projectList.ts` becomes `waitingProjects` (one entry per project). A new `WaitingMenu` component renders the button and panel; `AppHeader` gains an optional `actions` slot; `ProjectsPage` passes the menu there and drops `WaitingCard`.

**Tech Stack:** React 19, react-router, Tailwind, lucide-react, Vitest + Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-11-waiting-menu-design.md`

## Global Constraints

- No gradients, emoji, sparkle icons or all-caps labels; no explainer lines (labels, data and links only).
- Copy: heading `Waiting on you`; empty `Nothing waiting.`; button name `Waiting on you, N projects` / `1 project`; links `Running HH:MM` / `Paused HH:MM` / `Queued HH:MM`, `N in Triage`, `1 proposal` / `N proposals`.
- Panel about 440 px wide, max height 70vh with scroll; at 720 px and below it spans the screen under the header.

## Review Focus

- A 390 px phone: the panel must not cause sideways scroll (the button sits away from the right edge).
- Escape returns focus to the button; a click outside closes; following a link closes.
- A project with a run and Triage lines and proposals shows all three links in one row.
- The list refreshes while the panel is open (projects poll): the panel stays open.
- No projects at all: no button (the page shows "No projects yet.").

---

### Task 1: `waitingProjects`

**Files:** Modify `frontend/src/components/projects/projectList.ts`, `frontend/src/components/projects/projectList.test.ts`

**Interfaces — Produces:**
```ts
export interface WaitingProject {
  project: ProjectOut
  run: { label: string; started: string } | null // label Running | Paused | Queued, started HH:MM local
  triage: number
  proposals: number
}
export function waitingProjects(list: ProjectOut[]): WaitingProject[]
```
`WaitingRow` and `waitingRows` are removed.

- [ ] Replace the `waitingRows` describe block with `waitingProjects` tests: order (run first, then triage, then proposals only, each in list order; a project appears once); a project with run, triage and proposals gives `{run: {label: 'Running', started: '09:05'}, triage: 5, proposals: 1}`; paused and queued labels; a project with nothing waiting is left out.
- [ ] Run `npx vitest run src/components/projects/projectList.test.ts`; expect FAIL (`waitingProjects` not exported).
- [ ] Implement; run again, expect PASS. Commit with Task 2.

### Task 2: `WaitingMenu`, header slot, page wiring

**Files:** Create `frontend/src/components/projects/WaitingMenu.tsx`, `WaitingMenu.test.tsx`; modify `components/layout/AppHeader.tsx` (`AppHeader({ actions }: { actions?: ReactNode })`, rendered in a flex group left of `ThemeSwitch`), `pages/ProjectsPage.tsx`, `pages/ProjectsPage.test.tsx`; delete `components/projects/WaitingCard.tsx`.

**Interfaces — Consumes:** `WaitingProject`, `waitingProjects` (Task 1). **Produces:** `WaitingMenu({ projects }: { projects: WaitingProject[] }): JSX.Element`.

- [ ] Tests in `WaitingMenu.test.tsx` (inside a `MemoryRouter`):
  - button name `Waiting on you, 2 projects`, `aria-expanded` false, panel absent;
  - click opens region `Waiting on you`; a row shows links `Running 09:05` → `/p/a/pipeline`, `3 in Triage` → `/p/a/triage`, `1 proposal` → `/p/a/reference`;
  - Escape closes and focuses the button; mousedown outside closes; clicking a link closes;
  - with `[]`: name `Waiting on you` (no count shown), panel reads `Nothing waiting.`;
  - a run shows the dot (`data-running` on the button), none without.
- [ ] `ProjectsPage.test.tsx`: replace the two card tests with: the header button opens the panel with the running and triage links; no region `Waiting on you` before opening; no button when the list is empty.
- [ ] Run the two test files; expect FAIL.
- [ ] Implement. Mirror `RowMenu` for outside-click and Escape. Panel classes: `absolute right-0 top-full mt-1 z-20 w-[440px] max-h-[70vh] overflow-y-auto rounded-card border border-rule bg-surface` and at `max-[720px]:` `fixed inset-x-2 top-12 w-auto`.
- [ ] Run the two files, then the full `npx vitest run`, `npm run lint`, `npm run build`; expect pass (lint: only the three existing warnings).
- [ ] Commit: `feat: Waiting on you moves into a header menu on Projects`.

### Task 3: e2e layout

**Files:** Modify `frontend/e2e/layout.spec.ts`.

- [ ] Add a test: on `/` at 390 px and 1440 px, both themes, click the `Waiting on you` button (the seeded `layout` project has Triage lines or proposals; if not, the empty panel is enough), the panel is visible, inside the viewport, and the page has no sideways scroll.
- [ ] Run `npm run build && npx playwright test e2e/layout.spec.ts -g projects`; expect pass.
- [ ] Commit: `test: layout check for the Waiting on you panel`.
