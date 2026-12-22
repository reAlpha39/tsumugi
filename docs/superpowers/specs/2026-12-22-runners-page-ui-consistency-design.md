# Runners page and UI consistency

Status: written 2026-12-22. The owner approved the mock; the spec was reviewed (sonnet) and corrected, and the owner approved the corrected spec for building.

## Why

Runners belong to the app, not to a project, but they sit under a project's "Pipeline and runners" section. The owner asked for their own Settings page named Runners, and for the UI to be consistent across Settings and the rest of the app.

## Goals

- Settings has a Runners section holding everything that is app-wide about runners.
- Settings sections and app pages use the same spacing, control height, card structure and text sizes.

Not goals: a redesign, new colours, layout changes on a page, new help text, backend changes, heading-level changes (h1 against h2), and a new shared component for segmented switches.

## Approaches

1. **A Settings section under App (chosen).** The owner asked for a page in Settings, and the App group already holds the other app-wide sections.
2. A top-level page beside All projects. It suits an app-wide setting better, but it is outside Settings and needs its own navigation.
3. Keep one page and split it with tabs. The runners would still look like part of the project.

## Part 1: Runners page

- `sections.ts`: `runners` ("Runners") is the first item of the App group; `pipeline` is relabelled "Pipeline". The URL `/settings/pipeline` stays.
- New `/p/<slug>/settings/runners` (`RunnersPage`): the runner table and its popup, then the CLI runners card. The unsaved-changes guard moves with the popup.
- `RunnerEditor`'s own "Runners" heading and count go: the section title already says Runners and the pager shows the count. Add runner sits at the right of a row at the top of the table card, which also holds the Sort select when the table folds. With no runners, the card shows that row without the Sort select, and "No runners yet." Focus still returns to Add runner when the popup closes.
- The line "Changing a runner's endpoint or kind, or removing it, deletes its stored key." under the table goes. The behaviour stays.
- `PipelinePage` keeps the stage card and the Reference card. The state it shared with the runner table goes, and so does `PipelineStages`' `onChanged`, which has no other caller. Each page reads the settings when it opens, so a runner added on Runners is in the stage dropdowns.
- "Used by" and the Remove warning still read only the open project's stage slots (as today).

## Part 2: consistency

Settings:

- Fields are 32 px tall, the same as buttons and selects (`fieldStyles.control`, 34 px today). This also reaches the Reference forms and Prompt Studio's Try card, which share it. Exceptions that keep their size: the "Escalate lines per call" select, the Settings section select, the Logs kind select, and the small buttons in Characters > Names.
- A crimson or ochre border replaces `border-rule` on a field and is never added beside it: `border-rule` comes later in the built CSS and would win.
- Pipeline: stage rows line up with the card title (the row's own side padding goes), cards sit 14 px apart like other sections, and unmarked stage selects use the shared field background (`bg-input`). A stage select marked for a missing runner keeps its marking.
- CLI runners: no rule above the first row.
- Assistant: two titled cards, "Runner and rights" (one Save, as today) and "Chats". They replace the single outer card.
- Host and access: three titled cards, "Host" (one Save, as today), "LAN access" and "Access token". They replace the single outer card. Away from the host, the page keeps its one untitled card with today's sentence.
- Parser (`settings/parser/`):
  - `rounded-md` becomes `rounded-control`, and `rounded-[10px]` becomes `rounded-card`.
  - `text-sm` becomes `text-body`; `text-xs` and `text-[11px]` become `text-meta`.
  - Inputs and selects are 32 px tall with the shared field style, and keep their widths and monospace.
  - "+ Add setting" and Detect speakers use `secondaryButton`. Underlined text links stay links.
- "Saved" is muted everywhere, including when a note follows it ("Saved. Import again below…").
- Prompts: the System/User switch looks like the Live log and Logs switches.

App:

- Every project page has 20 px page padding (16 px up to 720 px wide) and a 14 px gap under the title. Scripts and the empty Triage and Spot-check pages change at every width, Overview and Patch change their gap, and Reference, Overview, Patch and Settings gain the phone padding. Projects and New project have their own frame and stay as they are.
- The empty Triage and Spot-check pages drop the margins the gap replaces, and "Start a sample" keeps its own width.
- Reference: no rule under the title, and no padding below it; Retry, Add term and Add character use the shared button.
- The Unsaved changes and Delete project dialogs use the card title size. They name `text-section`, which does not exist, so the heading falls back to body size.

## Mock

`.superpowers/runners-page/*.html` (git-ignored; open `runners.html`). Made from the real pages' HTML and CSS with this spec's changes applied, with sample runners. The spec wins where they differ: the mock keeps some old parser classes, 20 px phone padding, and the old region label and `aria-current` on Runners.

## Checks

- Tests first: the section list, the new route, the runners' unsaved-changes guard on Runners, and Pipeline without a runner table.
- e2e: the sweep picks up Runners from `SECTION_GROUPS`; "runner table and popup fit" moves to `/settings/runners`; in `smoke.spec.ts`, line 22 looks for "Pipeline" in the Settings sections nav and line 38 in the project nav, because both have that link.
- Tests that change with the design: "Pipeline and runners" in the `SettingsPage`, `SettingsNav` and `PipelinePage` tests; `h-[34px]` in `TryCard.test.tsx`; the heading, count and removed sentence in `RunnerEditor.test.tsx`; and the `SettingsPage` test that a "Used by" pill follows a stage select, which becomes a test that Runners shows pills from the loaded project.
- Frontend tests, lint, build and the full e2e suite.
- Before and after screenshots of every page at 1440 px, and of Runners, Pipeline, Assistant and Host and access at 896 and 390 px, in Light and Dark.
- `docs/known-limits.md` and `AGENTS.md` name the new section, including the Settings routes listed in `AGENTS.md`.
