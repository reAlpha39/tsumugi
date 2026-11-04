# Control Refresh Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Refresh Tsumugi's controls and provide a unified Scripts search and keyboard search shortcuts.

**Architecture:** Keep the existing React pages and native form controls, consolidating reusable presentation where useful. Extend the existing lines API query to include speaker tags, and share a keyboard shortcut hook between pages with a primary search.

**Tech Stack:** React, TypeScript, Tailwind, Lucide, FastAPI, SQLAlchemy, pytest, Vitest and Playwright.

**Spec:** `docs/superpowers/specs/2026-11-04-control-refresh-design.md`

## Global Constraints

- IBM Plex Sans, existing theme tokens and bundled Lucide icons; no gradients or shadows.
- Support light and dark themes, keyboard operation and accessible labels.
- Preserve existing workflows and API compatibility except for the specified Scripts search interface.
- Follow project test-first conventions and read the relevant sections of `docs/known-limits.md`.

## Review Focus

- A `#id` query must remain an exact ID lookup, even when text or a speaker contains that string (Task 1).
- Search text containing SQL wildcard characters must be treated literally (Task 1).
- `/` typed in an input, textarea, select or contenteditable element must remain normal input (Task 2).
- Modifier shortcuts and repeated mounting must not cause unwanted focus or duplicate handlers (Task 2).
- Narrow layouts, disabled controls and focus indicators must remain usable in both themes (Task 3).

### Task 1: Unified Scripts search

**Files:**
- Modify: `backend/app/api/lines.py`, `frontend/src/components/lines/FilterBar.tsx`, `frontend/src/components/lines/useLinePages.ts` as needed.
- Test: `backend/tests/api/test_lines_api.py`, `frontend/src/pages/AllLinesPage.test.tsx`.

**Interfaces:** Existing `GET /lines?q=...` searches `Line.speaker_raw`, `Line.source_raw` and `Line.translation`; `speaker` remains supported for API callers. Exact `#id` retains precedence.

- [x] Add backend tests for matching each of speaker, source and translation, a non-match, exact `#id` precedence, and literal `%` and `_`; add a UI test for one search field and the remaining filters.
- [x] Run the focused tests and confirm the new expectations fail.
- [x] Extend the query using escaped case-insensitive substring matching; remove the separate Speaker input from the Scripts filter bar and update the search placeholder and label to describe its coverage.
- [x] Run `cd backend && .venv/bin/python -m pytest tests/api/test_lines_api.py` and `cd frontend && npx vitest run src/pages/AllLinesPage.test.tsx`; confirm both pass.

### Task 2: Search keyboard shortcut

**Files:**
- Create: `frontend/src/hooks/useSearchShortcut.ts` and its test.
- Modify: `frontend/src/components/projects/ProjectsToolbar.tsx`, `frontend/src/components/lines/FilterBar.tsx`, and any other screen with a primary search found during implementation.
- Test: corresponding component tests and `frontend/src/hooks/useSearchShortcut.test.tsx`.

**Interfaces:** `useSearchShortcut(ref: RefObject<HTMLInputElement | null>): void` focuses the referenced search on an unmodified `/` outside editable controls; it registers and cleans up its listener with the component lifecycle.

- [ ] Write tests for focus, default prevention when handled, input/textarea/select/contenteditable exclusion, modifier keys, missing refs and cleanup on unmount; test the visible `/` hint and integration on Projects and Scripts.
- [ ] Run focused Vitest tests and confirm the new expectations fail.
- [ ] Implement the hook, attach it to each page's primary search and show the hint without replacing an accessible label.
- [ ] Run the focused tests and confirm they pass.

### Task 3: Control visual refresh

**Files:**
- Modify: `frontend/src/styles/tokens.css`, `frontend/src/components/settings/fieldStyles.ts`, and existing control-bearing components under `frontend/src/components/` and `frontend/src/pages/` as needed.
- Test: existing relevant frontend tests and `frontend/e2e/layout.spec.ts`.

**Interfaces:** Preserve native input and select semantics and existing labels and callbacks; shared styles or components must accept existing control-specific sizing and disabled states.

- [ ] Inventory control styles and search/filter layouts; identify shared patterns and any page-specific exceptions before changing them.
- [ ] Add focused tests only where behavior or accessibility changes: keyboard selection, visible focus, disabled behavior and accessible names; confirm new behavioral tests fail first.
- [ ] Apply consistent flat borders, spacing, hover/focus/disabled states and Lucide icons to fields, selects and filter groups. Preserve the current theme tokens and use native dropdowns unless a custom one materially improves the design and retains full keyboard accessibility.
- [ ] Run relevant Vitest tests, `cd frontend && npm run build`, `npm run lint`, and `npm run e2e`; inspect controls at 896 and 1440 px in both themes, including narrow layouts and disabled/focused states.
- [ ] Record any field-check-only visual limitations and update the project handoff and master plan when the part's status changes.
