# U3: Projects home and the New project page

Date: 2026-11-03. Changes the page the access link opens (`/`, `ProjectsPage`) and moves the new-project flow
(`NewProjectFlow`) to its own page. Only what changes is stated here.

Mockups the owner approved (2026-11-03), kept under `.superpowers/brainstorm/55169-1793671100/content/` (ignored by
git): `projects-home-v3.html` (home with search and filters) and `new-project-v5.html` (New project, with a switch for
the success and the failure ending). Read them before building; they are the reference for layout, copy and states.

## Why

The home page is one card with a table (title, a progress bar, Triage count, last run, a Delete button on every row)
and a large New project form that is always open below it. It does not say what needs the owner, it has no order, and
with the test projects (`probe1` … `probe9`) beside the real ones it is already hard to scan. The owner asked for an
overhaul, then for search and filters for when there are many projects.

## Goals

### Home (`/`)

- **App header**: a 48px bar on `surface` with the wordmark "Tsumugi" (the owner dropped 紡ぎ beside it, 2026-11-03),
  and the theme switch (the existing `ThemeSwitch`) on the right. The wordmark links to `/`. Type only, no icon.
- **Title row**: "Projects" (page title) and a primary **New project** link to `/new` on the right.
- **Waiting on you**: a card in the `need-bg` / `need-line` colours, shown only when it has rows. One row per project,
  in this order:
  1. a pipeline job is running (`last_run.status` is `running`, `queued` or `paused`): status "Running" (indigo,
     pulsing dot; "Paused" and "Queued" use their own word), detail "Pipeline started HH:MM", link **Open Pipeline**;
  2. `progress.needs_you > 0`: status "N in Triage" (ochre), detail "N lines need you", link **Open Triage**;
  3. `pending_proposals > 0`: status "N proposals" (ochre), detail "Glossary, characters or style guide to review",
     link **Open Reference**.
  A project with more than one of these gets one row per reason. Rows are a grid (status, project title, detail,
  link) so the columns line up; no middle dots or dashes join the parts.
- **Project list**: one card. A toolbar on top, then the table, then a footer with the count.
  - Columns: Game (title as the link to Overview, below it the engine and the developer when there is one, muted),
    Progress (bar and "N of M lines"), Triage (the number, ochre and semibold when above 0, muted 0 otherwise),
    Patch ("Installed" in moss when `installed_patch_name` is set, else muted "Not installed"), Last run ("Running"
    with the pulsing dot, else the existing `LAST_RUN` word and date, else muted "Never"), and a ⋯ menu button
    (Lucide `Ellipsis`).
  - The ⋯ menu holds **Settings** (`/p/<slug>/settings/game`), **Patch** (`/p/<slug>/patch`), a rule, then
    **Delete project…** in crimson, which opens the existing delete dialog. Delete stays disabled without host
    actions, with the existing `LAN_HINT` shown under the list as today. The menu is a popover (the one place a
    shadow is allowed), closes on Escape, outside click and choosing an item, and is reachable by keyboard.
- **Search, filter, sort** (all client-side over the `listProjects()` answer; no new route):
  - Search box (placeholder "Search title, developer or folder", a `/` key hint inside it that hides once there is
    text). Matches `title`, `developer` and `game_path`, case-insensitive substring. The matched part is highlighted
    with `<mark>` in `ochre-tint`. When only the folder matched, the folder is shown as a third line under the title.
    `/` anywhere on the page focuses the box (not while typing in another field); Escape in the box clears it.
  - Status filter as pill toggles with counts: All, Waiting on you, Running, In progress, Not started, Done. A
    project's status is one of: Running (pipeline running, queued or paused), Waiting on you (Triage or proposals
    above 0), Not started (no line translated), Done (every line accepted, reviewed or approved), In progress
    (otherwise); the first that applies wins. Counts follow the search and the engine filter. A status with a count of
    0 is hidden unless it is the one selected; All is always shown.
  - Engine select: All engines, then one option per engine (Kirikiri, BGI, Yu-ris), from the `engine` field.
  - Sort select: Last activity (default), Title, Progress, Most lines. Last activity is the newest of
    `last_run.finished_at`, `last_run.created_at` and `updated_at`. Title sorts with `localeCompare(…, 'ja')`.
  - Search text, status, engine and sort live in the URL query (`q`, `status`, `engine`, `sort`; defaults are left
    out), so Back, reload and bookmarks keep them.
  - When nothing matches: the table is hidden and the card says `No project matches "<q>".` (or
    `No project here.` when only filters are set) with a link-style button **Clear the search and filters** that
    resets all four and focuses the search box.
  - Footer: "N projects", or "Showing N of M projects" while anything is filtered.
- **No projects at all**: the list card, the toolbar and Waiting on you are not shown. The page shows a short line
  ("No projects yet.") and the New project link. (Today the form is shown inline; it now lives on `/new`.)
- **Narrow screens** (below 720px): the table stacks into one block per project (title and ⋯ on the first line, then
  progress, then "Triage: N", "Patch: …", "Last run: …"); Waiting on you rows stack as status and project, then the
  detail, then the link; the selects go full width under the search.

### New project (`/new`)

A new route beside `/`, outside the project shell, with the same app header. Max width about 880px.

- Breadcrumb "Projects / New project", then the page title "New project".
- **The thread**: the three steps are an ordered list with a 2px line down the left and a 28px knot per step. This is
  the page's one distinctive element. Knot states: future (rule border, muted number), active (indigo fill, white
  number), done (moss fill, check icon), failed (crimson border and a `!` on surface). The line below a done step
  turns moss; the change is a 0.5s height transition, off under `prefers-reduced-motion`. Future steps are a muted
  title and one muted line; the active step's content sits in a card; a done step folds to one plain line.
- **1 Point at the game**: Title, Game folder (help: "The folder with the game's .exe and its archives. Your game
  files are never changed."), and under a **More options** disclosure the Raw scripts folder (placeholder "Leave
  empty to get them in the next step", help as today) and Game exe. Buttons **Create project** (primary) and
  **Cancel** (back to `/`). The create call, its validation and its error text are the existing ones. Once created,
  the step folds to one line: title, engine, game folder.
- **2 Get the raw scripts**: the same components Settings → Game uses, mounted exactly as `NewProjectFlow` mounts
  them today (including the `EngineContext.Provider` wrap, since `/new` is outside the project shell):
  - BGI and Yu-ris: `GetScriptsPanel` with `autoStart`, as today.
  - Kirikiri: `ImportPanel` with `autoStart`, as today, including its own fallback: on an `encrypted` or
    `needs_extraction` answer it already shows the `GetScriptsPanel` ways inside itself (`ImportPanel.tsx`), with its
    retry button and its encrypted-archives question. That stays as it is. Today's "Open its settings" text in
    `NewProjectFlow` goes; step 3's failure state replaces it.
  - The panels' look and button styles do not change, here or in Settings.
  - **One additive change to the shared panels**: an optional `onFailed` callback on `GetScriptsPanel`, passed down
    to each way (`ExtractJob` for the bundled tools and the agent, and the dump), called when a way's job ends without
    an import (failed or stopped). `ImportPanel` already has `onFailed`. Settings does not pass it, so Settings
    behaves exactly as before.
- **3 Open the project**: "Ready once the raw scripts are imported." until then.
  - **The rule** (Claude's call during review, 2026-11-03; the owner can change it): step 3 shows success as soon as any `onImported` fires. It shows
    failure when an `onFailed` fired and nothing imported since. Starting another way does not clear it; a later
    import replaces it with success. Until either fires (including while the encrypted-archives question is open, or
    the dump waits for the player), it stays at "Ready once…". The step 2 knot follows the same state: active, then
    done on success or failed on failure.
  - Success: after `onImported`, refetch the project and its files. Show the line count large (`progress.total`,
    "29,382 lines") and "from N files" (`getFiles(slug).length`; the word "files" for every engine). When the
    summary lists unreadable scripts, add how many and keep the existing unreadable list. Then the muted line
    "Overview shows what to set up before the first run: the text box size, characters and a glossary.", and the
    buttons **Open project** (primary, to `/p/<slug>/overview`) and **Back to projects**. The mockup's "with
    Cxdec_Tools" and "Every scene was read" have no data behind them and are dropped. The page no longer navigates by
    itself, so the Live log stays readable.
  - Failure: "The project <slug> was created, but it has no lines yet." and "Try another way above. You can also
    leave now and get the raw scripts later in the project's Settings, under Game."; buttons **Open project anyway**
    and **Delete project…** (the delete dialog; on delete, go to `/`).
- Without host actions, the page shows the existing message ("Creating projects works only on the PC running Game
  Translator." plus `LAN_HINT`) in place of step 1, and steps 2 and 3 are not shown.

## Non-goals

- No backend change. No archive flag, no server-side folder browser, no engine detection before the project exists,
  no paged project API (the owner looked at these on 2026-11-03 and kept the part frontend-only).
- No change to how extraction, import or delete work, or to their copy beyond what is listed above.
- No cover art (the backend does not serve covers).
- No tidy-up for the `probe*` test projects.

## Anti-goals

- Anything that reads as generated UI: gradients, shadows other than the ⋯ popover, emoji or sparkle icons, all-caps
  labels, middle-dot meta strings, a numbered marker repeated in more than one place, chips on every value.
- The page must not leave on its own while the owner may still be reading the Live log.

## Constraints

- Paper Soft tokens from `frontend/src/styles/tokens.css` only; IBM Plex Sans; cards 10px, controls 6px, pills
  for status; Light and Dark both checked.
- Reuse `Card`, the button classes in `components/common/buttons`, `ThemeSwitch`, `GetScriptsPanel`, `ImportPanel`,
  `ActivityLog` (through the panels) and the delete dialog (move `DeleteDialog` out of `ProjectsPage.tsx` into
  `components/projects/` so both pages use it).
- `ProjectsPage.tsx` is 173 lines today; split the new home into small components (header, waiting card, toolbar,
  table, row menu) rather than one large file.
- Add `/new` to `PAGES` in `frontend/e2e/layout.spec.ts`. The e2e seeds that drive the old form on `/`
  (`layout.spec.ts`, `smoke.spec.ts`, `assistant.spec.ts`) go to `/new`, fill the form, click **Create project**,
  wait for **Open project** and click it. `NewProjectFlow.test.tsx` changes from "navigates by itself" to "shows
  Open project".
- The home list is fetched once, as today; no polling. A "Running" dot can go stale while the page is open.
- Where the mockups and this document differ in copy, this document wins (the mockups' "Draft, 1,240 of 11,189
  lines" has no data behind it in the list route).
- A project with no lines (total 0, for example after a failed import) has status Not started.
- Tests first: the status function (including total 0), the search match, the sort, the URL round-trip, the empty
  and no-match states, the menu's keyboard behaviour, the three step-3 states, `onFailed` from each way, and that
  Settings → Game is unchanged when `onFailed` is not passed.

## Left to the builder

- Component and file names, and how the filter state is read from and written to the URL (`useSearchParams`).
- The exact markup of the knot and the line, as long as the states above hold and the list stays an `<ol>`.
- Whether the theme switch is moved into the new header or a second header component wraps it.
