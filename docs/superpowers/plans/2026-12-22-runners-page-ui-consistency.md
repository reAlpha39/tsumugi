# Runners page and UI consistency Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the app-wide runners their own Settings page, and make Settings and the project pages use the same spacing, control height, cards and text sizes.

**Architecture:** Frontend only. `RunnersPage` takes `RunnerEditor` and `CliRunners` out of `PipelinePage`; each page loads its own data through `useSettingsData`. The rest is class changes and two card splits.

**Tech Stack:** React 19, TypeScript, Tailwind v4, Vitest + Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-22-runners-page-ui-consistency-design.md`. Mock (git-ignored): `.superpowers/runners-page/runners.html`.

The owner asked for the plan and the build together, so it is executed natively on `feat/runners-page` without a stop. No merge, no push.

## Global Constraints

- No backend change, no new help text, no new colours, no heading-level change.
- `/settings/pipeline` keeps its URL. Labels: "Runners", "Pipeline".
- "Used by" and the Remove warning read the open project's stage slots only.
- A crimson or ochre border replaces `border-rule`; the two never sit on one element.
- Commit messages `<type>: <description>`.

## Review Focus

1. **A project with no runners:** Runners still shows Add runner, no Sort select, and "No runners yet." (Task 1)
2. **Leaving Runners with an edited popup** asks first, as it did on Pipeline. (Task 1)
3. **Closing the popup after its row is gone** gives focus to Add runner in its new place. (Task 1, existing tests)
4. **A LAN session on Host and access** sees one card with today's sentence and no empty titled cards. (Task 2)
5. **An invalid parser value** shows a crimson border, not a grey one. (Task 3)

---

### Task 1: Runners page

**Files:** create `frontend/src/pages/settings/RunnersPage.tsx`, `RunnersPage.test.tsx`; modify `components/settings/sections.ts`, `RunnerEditor.tsx`, `runners/RunnerTable.tsx`, `CliRunners.tsx`, `PipelineStages.tsx`, `pages/settings/settingsRoute.tsx`, `PipelinePage.tsx`, their tests, `e2e/smoke.spec.ts`, `e2e/layout.spec.ts`, `docs/known-limits.md`.

**Interfaces:** `RunnersPage(): JSX.Element`; `RunnerTable` gains `actions: ReactNode`, drawn at the right of the card's top row; `PipelineStages` loses `onChanged`.

- [x] Failing tests: section order `… 'Pipeline', 'Prompts', 'Runners', 'Assistant', …`; `/settings/runners` shows the h2 "Runners", the table, "CLI runners", and "Draft" in the row of the runner the project's Draft slot names; an edited popup makes a sub-navigation link raise "Discard unsaved changes?"; Pipeline has no table and no "CLI runners"; an empty list shows Add runner and "No runners yet." and no Sort select; the stored-key sentence is absent.
- [x] Run them, see them fail; implement; run `npx vitest run src/pages src/components/settings`.
- [x] e2e: line 22 of `smoke.spec.ts` scoped to `Settings sections`, line 38 to `Project`; "runner table and popup fit" opens `/settings/runners`.
- [x] Commit `feat: Runners is its own Settings page`.

### Task 2: Settings cards and fields

**Files:** `fieldStyles.ts`, `PipelineStages.tsx`, `CliRunners.tsx`, `AssistantSettingsForm.tsx`, `AssistantPage.tsx`, `HostAccess.tsx`, `AccessPage.tsx`, `projectSave.tsx`, `BaseStyleGuidePage.tsx`, `prompts/TemplateCard.tsx`, and tests.

- [x] Failing tests: `h-8` on the Try card's fields; Assistant has regions "Runner and rights" and "Chats"; Host and access has regions "Host", "LAN access", "Access token" for the host and none of them for a LAN session; "Saved" (with and without a note) has `text-muted`; the System button has `bg-surface` when pressed.
- [x] Implement per spec: `control` `h-8`; stage rows without `px-5`, unmarked selects `bg-input`; first CLI row without a rule; `PartCard` per card, the pages dropping their outer `Card`.
- [x] Run `npx vitest run src/pages src/components/settings src/components/prompts`; commit `style: one card, field and Saved style across Settings`.

### Task 3: Parser controls

**Files:** `settings/parser/{blockControls,ParserBlocks,AddSettingMenu,ParserSection}.tsx`, `ParserBlocks.test.tsx`.

- [x] Failing test: an invalid number field has `border-crimson` and not `border-rule`, and `h-8`.
- [x] Implement with one helper in `fieldStyles.ts`, `invalidControl = control.replace('border-rule', 'border-crimson')`, which `RunnerFormFields`' `BAD_INPUT` also uses. Class mapping as listed in the spec.
- [x] Run `npx vitest run src/components/settings`; commit `style: parser settings use the shared controls`.

### Task 4: Project pages

**Files:** `AllLinesPage`, `NeedsYouPage`, `SpotCheckPage`, `OverviewPage`, `PatchPage`, `ReferencePage`, `SettingsPage`, `reference/ReferenceHeader`, the four Reference tabs, `GlossaryList`, `CharactersList`, `UnsavedPrompt`, `DeleteDialog`, `e2e/layout.spec.ts`.

- [x] Failing e2e check: at 1440 px every project page's title sits at the same x and y, and at 390 px at the same x.
- [x] Implement: page frame `gap-3.5 p-5 max-[720px]:p-4`; no rule or `pb-4` in `ReferenceHeader`; `secondaryButton` on Retry, Add term and Add character; `text-pane` for `text-section`.
- [x] Commit `style: one page frame and button style across project pages`.

### Task 5: Verify

- [x] `npm test`, `npm run lint`, `npm run build`, `npm run e2e`.
- [x] After screenshots: every page at 1440 px; Runners, Pipeline, Assistant, Host and access at 896 and 390 px; Light and Dark. Read them against the mock.
- [x] `AGENTS.md`: a status entry and the Settings routes. Commit `docs: Runners page`.
- [x] One fresh whole-branch review; fix findings.
