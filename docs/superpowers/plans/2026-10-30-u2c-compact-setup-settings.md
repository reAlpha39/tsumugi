# U2c: Compact layout, Setup and Settings sections — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Setup and every Settings section read well in a narrow pane: the Pipeline table, the Prompts editor and the Glossary table stack by container width, and the smaller Setup and Settings faults are fixed.

**Architecture:** Container queries on each section's card (`@container`), so a rule depends on the section's own width in both layouts. Tables that must stack (Pipeline, Glossary) keep their DOM and switch display by container class.

**Tech Stack:** React 19, Tailwind 4, vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-10-29-compact-layout-design.md`, section "Per-page fixes from the UX review". Depends on U2a (the sweep and the Settings dropdown).

## Global Constraints

- Same as U2a and U2b: base classes = Compact, `xl:` = Wide (1280 px); container queries for a component's own width; no second copy; nothing hidden or moved into a menu; owner UI rules; no new dependencies; every subagent on sonnet.
- Glossary cells show at least about 12 characters; Prompts stack when the section is narrower than about 900 px.

## Review Focus

- A Glossary row with a save error while stacked: the error row still spans the entry and sits under it (Task 4 test).
- Tab order in a stacked Glossary row stays Japanese, English, Category, Notes, Save, Delete (Task 4 test).
- The Fluency honorific checkbox stays with the Fluency stage when the Pipeline table stacks (Task 2 test).
- An unsaved Prompts edit while the editor and preview stack: the diff marks and the 300 ms re-render still follow the edit (Task 3 test).
- A long extracted-folder path: the field shows its end while not focused and the whole value is still editable (Task 5 test).

---

### Task 1: Setup header, Characters tab hint, empty tab, Style guide fields

**Files:** Modify `components/setup/SetupHeader.tsx:62-115`, `components/setup/fields/CharacterFields.tsx:55-63`, `pages/SetupPage.tsx:452-475`, `components/setup/fields/StyleGuideFields.tsx:17`; Test `SetupHeader.test.tsx`, `CharacterFields.test.tsx`, `SetupPage.test.tsx`.

- [ ] **Step 1: Failing tests.** SetupHeader: the actions group renders "Accept all" first in DOM order and the group keeps `flex-wrap` (the visual order on wide screens stays right-aligned with `ml-auto`; use `order-*` classes so Wide still reads Run prepare again, Ask declined terms again, Reject remaining, Accept all left to right). CharacterFields: the Speaking style label and hint are stacked (`flex-col`). SetupPage: with no proposals in the tab, the tabpanel grid is `grid-cols-1` (the list's "No proposals" uses the full width). StyleGuideFields: `md:grid-cols-2` becomes `@min-[720px]:grid-cols-2` with `@container` on its parent.
- [ ] **Step 2:** FAIL. **Step 3: Implement.** **Step 4:** Unit PASS; sweep and screenshots of the three Setup tabs at 896.
- [ ] **Step 5: Commit** `feat: Setup reads well in a narrow window`.

### Task 2: Pipeline and runners as stage blocks when narrow

**Files:** Modify `components/settings/PipelineStages.tsx:109-200`; Test `PipelineStages.test.tsx`.

- [ ] **Step 1: Failing tests.** The table's container has `@container`; below `@max-[720px]` the `thead` is hidden and each `tr` is `grid` with the name and description on top (`col-span-full`) and the runner select under them; the Fluency honorific checkbox stays inside the Fluency row; selecting a runner still saves as before (existing tests pass unchanged).
- [ ] **Step 2:** FAIL. **Step 3: Implement** with container classes on `table`, `thead`, `tr` and `td` (`@max-[720px]:block` / `grid`), keeping the semantic table. **Step 4:** Unit PASS; screenshot at 896.
- [ ] **Step 5: Commit** `feat: pipeline stages stack in a narrow section`.

### Task 3: Prompts editor and preview stack

**Files:** Modify `components/prompts/TemplateCard.tsx:56-82`, `components/prompts/PromptPane.tsx:75-95`; Test `PromptsPage.test.tsx`, `TemplateCard` / `PromptPane` tests if present.

- [ ] **Step 1: Failing tests.** TemplateCard's grid is `grid-cols-1 @min-[900px]:grid-cols-2` inside an `@container` card; the variable chips stay `flex flex-wrap`; PromptPane's line input is wide enough for its placeholder (`w-28` or `min-w-[12ch]`, assert the class) and the row wraps (`flex-wrap`). Existing edit, diff and re-render tests pass unchanged.
- [ ] **Step 2:** FAIL. **Step 3: Implement.** **Step 4:** Unit PASS; screenshot of Prompts at 896 and 1280.
- [ ] **Step 5: Commit** `feat: prompt editor and preview stack when narrow`.

### Task 4: Glossary rows stack

**Files:** Modify `components/settings/GlossaryEditor.tsx:125-182`; Test `GlossaryEditor.test.tsx`.

- [ ] **Step 1: Failing tests.** The table's card has `@container`; below `@max-[760px]` the header row is hidden and each entry's `tr` becomes a two-line grid: Japanese and English on line 1, Category and Notes on line 2, Save and Delete at the end of line 2; the error row stays directly under its entry; tab order is Japanese, English, Category, Notes, Save, Delete. Existing save, delete and validation tests pass unchanged.
- [ ] **Step 2:** FAIL. **Step 3: Implement** with container classes, one DOM. **Step 4:** Unit PASS; sweep and screenshot at 896 show cells of at least about 12 characters.
- [ ] **Step 5: Commit** `feat: glossary rows stack when narrow`.

### Task 5: Game path shows its end; Style guide textarea grows

**Files:** Modify `pages/settings/GamePage.tsx:24-37,75-80`, `pages/settings/StyleGuidePage.tsx:33-37`; Test `GamePage` and `StyleGuidePage` tests (create if missing).

- [ ] **Step 1: Failing tests.** GamePage: after load and on blur, the extracted-folder input's `scrollLeft` is set to its `scrollWidth` (spy on the element; jsdom: assert the effect sets `scrollLeft = scrollWidth`); typing still edits the full value. StyleGuidePage: the textarea has `min-h-[12rem]` and `h-[calc(100vh-16rem)]` (or `field-sizing-content` with a max), not `rows={6}` alone.
- [ ] **Step 2:** FAIL. **Step 3: Implement** (a scroll-to-end effect, not `direction: rtl`, which would reorder a path's punctuation). **Step 4:** Unit PASS; the full suite: `npm test`, `npm run build`, `npm run lint`, `npm run e2e` PASS with no `skip` left in `layout.spec.ts`.
- [ ] **Step 5: Commit** `fix: long game paths show their end; taller style guide`.

### Field check (after merge, closes U2)

On D.C.5 through the DevTools MCP at 896, 1024, 1280 and 1440 px in both themes: the U2a sweep script plus a screenshot of every page and Settings section at 896 (Needs you, Spot-check, Logs and All lines with the inspector open also at 1024 and 1280), the Assistant panel open at 896, a Glossary edit refused by validation while stacked, and the Prompts editor with an unsaved edit. Then update AGENTS.md and the master plan (U2 done).
