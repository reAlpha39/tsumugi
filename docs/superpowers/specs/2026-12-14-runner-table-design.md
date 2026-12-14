# Runner table with a popup editor

Date: 2026-12-14. Settings > Pipeline and runners, `RunnerEditor`.

## Why

The owner wants to compare runners at a glance without opening each card. Today every runner is a card showing only its name and kind; the settings and the "Used by" pills (Draft, Review and Fluency only) appear only when a card is opened.

## Goals

- One table lists every runner with the settings that differ between them, readable without a click.
- "Used by" names every stage slot of this project that holds the runner.
- Editing and adding a runner happen in a popup; the table never changes shape while editing.
- Paging as on the Projects table.

Non-goals: no server change, no change to what a runner config holds, no sorting or search.

Anti-goals: a table so wide it clips its own columns or buttons at the Settings width; two different Save buttons whose meaning differs.

## Approaches

- **A. Read-only table, the form opening under its row.** Smallest change, keeps the single Save. Rows jump when a form opens, and with paging an open form or unsaved edits can sit on a page out of view.
- **B. Every cell an input.** Compare and edit in one place, but 10+ inputs per row, the key field and checkboxes do not fit, and it breaks on a phone.
- **C. Table with a side panel.** The Settings column is too narrow for both; the table would lose columns.
- **D. Read-only table, edit and add in a popup, each popup saving its own runner. Chosen** (owner, after mockups `.superpowers/runner-table/mockup.html` and `popup.html`). The table stays still, paging has no hidden edits, Add runner has a natural home, and the form gets its own width. Cost: the popup covers the table while editing, and three runners take three saves.

## Design

### Table

- **Header:** "Runners" with the count, and Add runner. The Save runners button, the unsaved-changes count and the runner leave-page guard go away (nothing on the page is ever unsaved).
- **Columns:** Name, Model, Parallel, Lines, Timeout, Reasoning, Used by, and an Edit button.
  - Under the name: `API · <endpoint host>` or `AGY`.
  - Under the model: the options and key as text, `JSON · Schema · Batch · Key saved` (`No key` when an API runner has none); nothing for an agy runner.
  - Reasoning shows `–` for agy runners.
  - Used by: one indigo pill per stage slot of this project holding the runner (Draft, Auto-fix, Review, Fluency, Escalate, Judge, Fallback, Reference, and Extract where the project has it), `–` when none.
- **Container width 960 px and below:** the Reasoning and three number columns fold into the model cell (`… · Medium reasoning`, then `Parallel 1 · Lines 30 · Timeout 600s`); the table keeps Name, Model, Used by and Edit.
- **720 px and below:** rows stack like the Projects table (name and Edit on the first line, then model, options, numbers, pills).
- The table must fit its card at 390, 896 and 1440 px with no clipped column or button.
- After a save, the saved row is briefly tinted moss.

### Pager

As `ProjectsPager`: Rows (10, 25, 50, 100; default 25) left, page numbers centred, `1–10 of 11` right; on a phone Rows and the range share the first row. The size is kept per browser under its own `localStorage` key, separate from Projects'. The page is not put in the address. Reuse `pageOf`, `pageWindow` and `PAGE_SIZES` from `projectList.ts` and the pager markup rather than copying them (move them to a shared place if needed).

### Popup

- A modal dialog like `DeleteDialog`: dimmed `bg-paper/70` backdrop, flat card 640 px wide, `aria-modal`, focus kept inside and returned to the opener on close. On a phone (720 px and below) it fills the screen with the footer pinned to the bottom.
- **Header:** the runner's saved name (or "Add runner") and a close X.
- **Body:** today's fields regrouped: Name and Kind; Model; Parallel, Lines per call, Timeout; Endpoint and Reasoning (API only); JSON mode, Structured output, the API key (`RunnerKeyField`), Batch (OpenRouter only); the Used by pills. The `Runner N <field>` aria labels may become plain field labels inside the dialog.
- **Footer:** Remove runner (saved runners only) left; Cancel and Save (or Add runner) right.
- **Save:** validates first (the messages `toConfigs` already writes, shown under their field with a red border; focus goes to the first bad field). Then `putRunners` with the saved list where this runner is replaced (or appended), then `putRunnerKey` if a key was typed. Success closes the popup and refreshes the table. A failed request keeps the popup open and shows a toast (`showError`), as other actions do.
- **Add runner:** the same popup, empty, with today's defaults (`API_TIMEOUT`, `PARALLEL`, `LINES_PER_CALL`); switching Kind swaps the timeout default as today. The new runner lands on the last page.
- **Closing with unsaved edits** (X, Cancel, Escape, a click on the backdrop) asks in the footer: ochre "Discard changes?" with Keep editing and Discard. Escape on that question goes back to editing.
- **Remove runner** asks in the footer: red "Remove <name>? Used by <stages>." with Cancel and Remove; it only warns, it does not refuse (owner, 2026-12-14). Remove saves at once and deletes the stored key as today.
- The note "Changing a runner's endpoint or kind, or removing it, deletes its stored key." stays under the table.

### Wiring

- `PipelinePage` passes the whole `stageRunners` to `RunnerEditor` (today only draft, review and fluency).
- After any popup save or remove, the stage dropdowns in `PipelineStages` must see the new runner list (a rename or removal shows at once).

## Limits

- Runners are app-wide but stage slots belong to a project, so Used by shows only this project's slots; a runner another project uses shows no pill there.
- Removing a runner a stage uses leaves that slot naming a missing runner, as today.

## Left to the builder

- Splitting `RunnerEditor.tsx` (508 lines) into the table, the popup and the pager use.
- Rewriting `RunnerEditor.test.tsx` around the popup flow; adding the runner table and an open popup to `e2e/layout.spec.ts` at 390, 896 and 1440 px in both themes.
