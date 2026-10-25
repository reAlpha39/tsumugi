# UI redesign (Paper Soft)

**Design Specification**
**Date:** 2026-10-25
**Status:** Built
**Extends:** the v1 spec (`2026-10-21-game-translator-design.md`, section 7, the screens) and the M2b spec (`2026-10-25-history-and-diff-design.md`, the inspector and History). Everything not mentioned here stays as those say. The approved mock is `2026-10-25-ui-redesign-mock.html` in this folder: open it in a browser, it has a Light/Dark switch and six screens. Where this document and the mock disagree, this document wins. The part's place in the plan is in section 5.

---

## 1. Intent

The app works, but it looks flat and sharp, and two places are crowded: Settings is one long page of 11 sections, and its Characters table is 8 columns wide with a two-row editor for every character. The owner wants it softer and calmer, the crowded places split up, panels that scroll on their own so the controls stay in reach, a dark theme, and a history that reads like a git log. This is done before M2c (Spot-check), which reuses the inspector, the History and the Needs you list built here.

The owner's references were three screens from a Stitch project (a run control room, a terminal console, a Needs You triage station). They were inspiration, not a spec. Taken from them: the grouped sub-navigation, a Logs page, a run indicator that follows you around, reason filter chips, and a row-length figure under the message window. Left out: Laboratory, Toolbox, Terminal, Scene context, Text preserve, Text replacements, the engine-status footer, the stats row, Emergency halt, version badges, and every future pipeline stage.

### 1.1 Goals

1. A softer look: the same palette and flat feel, with rounded controls and cards, and a dark theme.
2. Crowded places split: Settings becomes grouped sub-pages, Characters a list with one editor, runners cards.
3. Panels that scroll separately, with the actions that matter (Approve, Pause, Stop) always in reach.
4. Needs you faster to work through: filter by reason, with counts.
5. History that reads like a git log.
6. The run visible from every page, and the past runs readable on a new Logs page.

### 1.2 Non-goals

- Any change to what a run does to lines. The only backend work is listed in 2.5, 2.6 and 2.8; the one change to what a run records is in the retention rule of 2.8 (which events are kept, `chunk_index` on chunk events, the figures saved to the job summary).
- New pipeline stages. The stage strip shows the stages that exist (Draft, QC); later stages join it when they are built.
- Tablet or phone layouts. It is a desktop tool; the smallest supported window is about 1100px wide.
- The reference's Laboratory, Toolbox, Terminal, Scene context, Text preserve and Text replacements pages.
- Changing hotkeys or focus rules. Ctrl+Enter, Alt+R, Alt+Up and Alt+Down work as they do today; Needs you gains Ctrl+Enter and Alt+R, which it did not have, because its bar advertises them (2.5).
- Spot-check (M2c).

### 1.3 Anti-goals

- A UI that looks generated: uniform cards everywhere, shadows, gradients, glows, emoji, robot or sparkle icons, all-caps labels.
- Text that fails contrast in either theme.
- A flash of the wrong theme on load.
- A panel that scrolls and loses the user's place: the selected row, the scroll position of a list when a filter or a save redraws it, unsaved edits.
- Any existing function disappearing in the move to new layouts (every control of today's Settings stays).

---

## 2. Decided

### 2.1 Look and theme

- **Same family as today:** IBM Plex Sans everywhere, sentence case everywhere, no all-caps, no shadows, no gradients, 1px rules. Icons are Lucide, 1.75 stroke.
- **Monospace** only in tag chips, the in-game message window, and the revision ids in History (2.6).
- **Radii:** buttons, inputs, selects, segmented controls 6px; cards, panes and the nav selection 10px (the nav selection 6px); the message window 8px; status chips are full pills. Nothing above 12px.
- **Surfaces:** the page is `paper`; regions are white `surface` cards with a 1px `rule` border and 12px gaps; panes docked to a window edge (the inspector, the nav rail) are flat with a 1px rule and no radius.
- **Colour tokens**, light / dark. The mock's `:root` and `[data-theme="dark"]` blocks list every value, including the flag and failure backgrounds; these are the core ones.

  | Token | Light | Dark |
  |---|---|---|
  | paper | `#eef1f4` | `#11151c` |
  | surface | `#ffffff` | `#181e29` |
  | input | `#ffffff` | `#121821` |
  | ink | `#1d2433` | `#e7eaf0` |
  | muted | `#5e6878` | `#98a3b6` |
  | rule | `#d6dce4` | `#2a3344` |
  | indigo (text, links, bars) | `#2f4a86` | `#9db4ec` |
  | indigo-solid (button fill, tab, progress) | `#2f4a86` | `#3f5ea6` |
  | indigo-tint / indigo-line | `#e6ebf5` / `#aab8d6` | `#202b47` / `#3b4d79` |
  | moss (fills, text on white) | `#4f7a43` | `#8cc27a` |
  | moss-ink (text on moss-tint) | `#47703c` | `#8cc27a` |
  | moss-tint | `#e8f0e4` | `#1e2d1d` |
  | ochre (bars) / ochre-ink (text) | `#b7862b` / `#85600f` | `#d9a840` / `#e2b65c` |
  | ochre-tint | `#f7efdc` | `#322910` |
  | crimson / crimson-tint | `#b23a3a` / `#f8e9e9` | `#e57f7f` / `#3b2123` |
  | textbox / textbox-ink | `#1f2638` / `#f2f4f8` | `#0a0d14` / `#e9edf5` (plus a 1px `#2a3344` border) |
  | diff word highlight, removed / added | `#f0c3c3` / `#c6dfbd` | `#6a2f33` / `#35552f` |

- **Contrast:** every text and background pair is at least 4.5:1 in both themes. Measured on the table above: all pairs pass except two, which are fixed in the table: placeholders use `muted` (not a lighter grey), and the light-theme text on `moss-tint` uses `moss-ink`. The builder measures any new pair it adds.
- **Theme switch:** a Light | Dark control at the bottom of the nav rail. The theme is the `data-theme` attribute on `<html>`, set before the first paint. The first visit follows the system setting (`prefers-color-scheme`); the choice is kept in `localStorage` (reads and writes wrapped in try/catch, and the app works when storage is blocked). There is no third "System" option.
- **Narrow windows:** the smallest supported window is about 1100px. Below its natural width a two-column area inside a card stacks to one column: a container query at 560px for the Needs you row of message window and editor, and for the Characters editor's fields. The Settings sub-navigation stays. Nothing scrolls sideways except the All lines grid (2.4).
- The tokens become CSS variables; Tailwind's colour names (`paper`, `surface`, `ink`, `muted`, `rule`, `indigo`, `indigo-tint`, `moss`, `ochre`, `crimson`, `textbox`) read them, so existing classes keep working.

### 2.2 Navigation rail

- 208px, white `surface`. At the top the project name only: the line "Kirikiri, 3,580 lines" under it is removed.
- Items, in order: Run, Needs you, All lines, Patch, Logs, Settings. Active item: rounded tint (`indigo-tint`, indigo text, 500 weight), no left bar. Needs you shows its count in an ochre pill and shows nothing at 0.
- **Run card**, above the footer on every page except Run, and only while a run is running or paused: a dot and "Running" (or "Paused"), the stage on the right, a 6px progress bar, and "x of y lines". The whole card is a link to Run. It reads the latest run's status, the one the Run page shows, and reads it again every 3 seconds while a run is going, so it can lag the Run page by up to 3 seconds. When the status is unavailable the card is hidden.
- Footer: "All projects", then the Light | Dark switch.

### 2.3 Run

- Header: "Run" (title), a status pill (dot, "Running, draft stage"), the elapsed and start time, and Pause and Stop on the right (Stop has a crimson outline). Under it the hint line as today.
- A stage strip card: the stages that exist (Draft with "x of y" in the active tint, then QC with "n checked"), and on the right "n accepted" in moss and "n need you" in ochre.
- Two columns: the Live log card, and a 340px right column holding This run and Files.
- **The section heading "What the agents are doing" becomes "Live log".** Decisions | Verbose, the stage chips and Follow live stay.
- **Separate scrolls.** The page does not scroll. The Live log card fills the height: its header stays fixed and the entries scroll, opening at the bottom and following live as today (scrolling up 40px turns Follow live off, as today). The Files card fills the rest of the right column: its header stays fixed and the file list scrolls, opening with the running file near the top. This run stays fixed.
- **Files:** the header shows "n of N done" (files finished of files in the run). Each file shows its name, "x of y" (`processed` of `total` from the job's `files`) on the right, and a 6px bar: moss when done, indigo while running, empty when waiting. A finished file's "x of y" is moss, the running one's is indigo.

### 2.4 All lines

- The table sits in a card. Columns Speaker, Japanese, English, State; the Line column is hidden while the inspector is open (as in M2b).
- State column: a status pill and, under it, a small Approve button (secondary style) on the rows that can be approved today: not orphaned, not approved, with a translation, and without a QC error (today's rule in `StateCell`; the grid's refusal to approve a QC-error line stays). The pills keep today's status icons, which are the cue besides colour: Circle untranslated, Triangle drafted, Square accepted, Diamond reviewed, CircleCheck approved, Hexagon orphaned. Colours: Untranslated and Orphaned are a paper pill with muted text; Drafted, Accepted and Reviewed are an indigo-tint pill; Approved is moss-tint with `moss-ink` text. The QC, flag and note icons stay beside the pill. The selected row has the `indigo-tint` background and a 3px indigo left bar. The row height stays the virtualiser's `ROW_HEIGHT` (64px) or the builder updates it everywhere it is used.
- **Inspector pane** (M2b), now 360px (it was 340) and flat. The in-game message window shows its text at 11px mono so the game's 46-character row fits without scrolling sideways; the box keeps `overflow-x: auto` for projects with a wider text box. The window's width is `chars_per_line` characters.
- **Caption under every message window** (the inspector and Needs you): "Fits in n of m lines, longest row a of b" in muted; when it overflows, "Overflows: n of m lines, longest row a of b" in crimson (as today's caption, plus the longest-row figure). `b` is `chars_per_line`, `a` the longest wrapped row.
- The window width below which the grid scrolls sideways becomes about 1370px (208 for the rail, 360 for the pane, 770 for the grid, plus the page padding and the card borders). The pane's side padding is 12px (not 16px) so the 46-character row, 303.6px at 11px mono, plus the box's own padding and border, fits the pane's content width.
- The character card and the History in the pane are as in M2b, except for 2.6.

### 2.5 Needs you

- Header: "Needs you" and a muted line "n lines the agents could not settle. Ctrl+Enter approves and moves on, Alt+R re-translates." Below, a 380px queue card and the detail card.
- **Queue card:** a row of filter chips at the top, the rows in the middle, "n waiting" at the bottom.
  - Chips: "All n", then one chip per reason group present, in order of count. Groups: Flag, Invalid reply, Runner error, Tag problem (Missing tag, Extra tag, Unknown placeholder, Malformed tag), Empty translation, Orphaned, Re-import needed. A line with several reasons counts under each. Counts cover the whole queue, not the loaded window. One chip is active at a time; All is the default. A chip is hidden at 0 (All is never hidden).
  - Row: a pill with the line's first reason, "file, line n" on the right, the Japanese on one line (ellipsis), and the draft on one line (ellipsis; "Not translated yet" when there is none). The selected row has the tint and the 3px bar.
  - Changing the chip keeps the selected line if it is still in the list, else selects the first. Approve moves to the next line of the filtered list.
- **Detail card:** a fixed header (the line's file and number, type and speaker, the reason pill). A scrolling body: Why it's here (the reasons with their messages), Context (the lines around it, the selected one highlighted, Japanese and English side by side), then the message window and the Translation editor side by side, then History. A fixed bar at the bottom: Approve and next (primary), Re-translate, and a muted hint "Ctrl+Enter approves, Alt+R re-translates".
- The queue and the detail scroll separately, and each keeps its scroll position when the other changes.
- **The editor and Approve:** the Translation editor is always visible, replacing today's Edit, Save, Cancel and Approve as is buttons. Approve and next saves an edited text and approves it in one step (a line the owner edited here ends `approved`); an edit that still has QC errors is saved but not approved and stays in the queue with the alert. An orphaned line has no editor and only a Discard translation button. Ctrl+Enter and Alt+R work in Needs you (new there).
- **Unsaved text:** what is typed in the editor is kept per line by the page until that line is approved, discarded or re-translated, or the page is left; picking another row or changing the chip does not drop it.
- **Backend:** `GET /api/projects/{slug}/needs-you/counts` (`total`, `groups` of `key`, `label`, `count`), `reason` on `GET /lines` (keys `flag`, `invalid-reply`, `runner-error`, `tag-problem`, `empty-translation`, `orphaned`, `reimport-needed`, grouped from the labels in `backend/app/needs_reasons.py`). Ctrl+Enter and Alt+R were added to Needs you in U1d1 (section 1.2 says they work "as they do today"; in Needs you they did not exist).

### 2.6 History, git style

This replaces the look of M2b's History everywhere it appears (the inspector, Needs you). The data, the order (newest first) and the rule for what makes an entry are M2b's.

- **An entry is a commit.** A graph runs down the left: one dot per entry joined by a 2px line. Dot: indigo ring for an agent entry, moss ring for a human one, crimson ring for a clear; the newest entry that has text is a filled indigo dot and carries a `Current` tag (like HEAD). If the line's text is empty now, no entry is Current.
- **Header line:** the title, the `Current` tag, the stat (`+1` in moss, `−1` in crimson), then on the right the id and a chevron. Titles by action: translated "Translated", edited "Edited", cleared "Cleared", wrote "Wrote", kept "Kept as is", flagged "Flagged"; any other action is shown capitalised.
- **Second line:** the stage in bold, the author, the relative time (the exact time on hover), separated by a middle dot. A human entry has no author part.
- **Body:** the note, when there is one, below the second line.
- **Diff:** a bordered block under the header: a unified diff over the text's rows (the text split on line breaks). A removed row has a `−` gutter, an added row a `+`, an unchanged row is shown muted with an empty gutter. Within a changed row pair the changed words are highlighted with a background (placeholders stay whole, as in M2b's tokenizer); the `−` and `+` are the cue besides colour. There is no strike-through or underline any more. The stat counts removed and added rows: a one-row text that changed is `+1 −1`, a first text `+n`, a clear `−n`.
- **What it is compared with:** the nearest older entry that has non-empty text, skipping clears. So a draft after a discard is compared with the draft before the discard. A first text has only a `+` line. A clear shows no diff body; a clear after a clear, or with nothing before it, shows no stat. "Equal" is decided by rows (CR LF and LF are the same), and a text equal to the last non-empty one is "No change" even across a clear (shows no diff).
- **Open and closed:** the newest entry is open; the others are collapsed to the header and second line. The user's choices are kept per line by entry id and survive a refetch. A collapsed entry hides its note (the mock shows it; this section wins). `Current` comes from the history (the newest entry with text), not from the line's translation. The header is a button (`aria-expanded`); Enter and Space toggle it.
- **Id:** each entry shows `#` and a string that is unique and stable for the entry: the revision id as a decimal string, or `a` plus the AiResponse id for an entry with no revision; a second response on the same revision gets the `a` form. The history route adds this `id` to each entry. Ids are the only monospace in History, 11px, muted.

### 2.7 Settings

- **Sub-navigation**, 232px, on the paper background beside the page. Groups with a muted semibold group name, items under them. The selected item is a white rounded item with a 1px rule and indigo text (a different look from the main rail's tint so the two levels read apart). Characters and Glossary show their counts.

  | Group | Item | Today's section(s) |
  |---|---|---|
  | Project | Game and scripts | Game, Re-import, Get the scripts |
  | Project | Text box and parser | Text box, Parser |
  | Translation | Pipeline and runners | Pipeline, Runners |
  | Translation | Style guide | Style guide |
  | Assistance | Characters | Characters |
  | Assistance | Glossary | Glossary |
  | Assistance | Speaker names | the speakers-without-a-character list |
  | Access | Host and access | Host and access |

- **Routes:** `/p/:slug/settings/:section`, with the sections `game`, `text-box`, `pipeline`, `style-guide`, `characters`, `glossary`, `speakers`, `access`. `/settings` redirects to `game`. Today's hash links (`settings#reimport`, `settings#get-scripts`, `settings#game`) keep working: they open `game` and scroll to that part. Other code that links to Settings (the Characters card's "Edit in Settings", the Patch page) is updated to the right section.
- **One section per page**, with the page title (16px semibold) and its help text. Saving, validation and the messages of each section are unchanged.
- **Unsaved edits:** each section keeps its own draft and Save, as today. While a section has unsaved edits, leaving it (another sub-nav item, a main-nav item, the browser's back) asks first with an in-app prompt, "Discard unsaved changes?", with Stay and Discard; the browser's own warning is set on closing the tab while any section is unsaved. The Characters editor's own bar (below) covers switching between characters inside the page.
- **Characters page:** a card with "VNDB id", the id as a link, the Update from VNDB button, and the novel search on the right. Under it a split: a 340px list card and the editor card.
  - List card: a "Find a character" search, "n characters" and "Most lines first", then the groups "In this game" and "No lines in this game". Each row shows the English name and the Japanese name under it, and the line count on the right. A "New character" button sits at the top of the list.
  - Editor card: a header with the Japanese name, a muted line "English name, n lines, VNDB id", then Delete (danger outline) and Save. Fields in two columns: Japanese name, Speaker name (hint: "Shown in the game's name box. Empty uses the given name."), Family name, Given name, Gender (select), Aliases (chips: type and press Enter or comma to add, the cross removes), then Notes and Speaking style full width.
  - Every function of today's Characters section stays: add, save, delete, the VNDB search, import and update, the auto-named marker, the fields that VNDB will not overwrite after an edit.
- **Pipeline and runners page:** a Pipeline card (stage, what it does, the runner select) and a "Runners" heading with Add runner. Each runner is a card with labelled fields: Name, Kind, Model, Parallel, Timeout (s), and the fields other kinds have today (endpoint, JSON mode); a Remove button (danger outline); a "Used by Draft" pill on a runner that a stage uses. Save runners and the warning "Changing a runner's endpoint or kind, or removing it, deletes its stored key." stay below.

### 2.8 Logs

- A new nav item and page, `/p/:slug/logs`: the past pipeline runs of the project (the same set `/jobs/latest` and the pruning use; extract jobs and direct draft jobs are not listed).
- **Run list**, a 380px card built like the Needs you queue: filter chips at the top, rows, "n runs" at the bottom, the list scrolling on its own.
  - Chips with counts: All, Finished, Had failures, Stopped, Failed. They map from the job status: `done` is Finished, `done_with_errors` is Had failures, `cancelled` is Stopped, `failed` is Failed. A queued, running or paused job shows a Running or Paused pill and is in All only.
  - Row: a status pill (for Had failures, "n chunks failed", n from the job's log), the start date and time on the right, a title and a summary line (stage, scope, lines, accepted, duration). The title is "Draft, 1 file" style from the scope; the builder may name a run from its options. The selected row has the tint and the bar. The default selection is the newest run.
- **Run detail**, a card: a fixed summary strip (Started, Runner, Lines, Failed chunks in crimson when above 0, Average reply), a fixed bar with the view switch Decisions | Failures | Verbose, the count "n of m chunks" and Copy log, then the entries, which scroll. The default view is Failures when the run had failures, else Decisions.
  - **A snapshot, not live.** The detail is loaded when a run is selected and has a Refresh button in the bar. A running or paused run shows a Running or Paused pill in the list; the Run page is the live view of it.
  - Decisions and Verbose show the run's events as the Run page's Live log does.
  - **Failures** lists failed chunks and recovered chunks. A *failed* chunk is an entry of the job's saved log (`Job.log`, what "n chunks failed" counts). A *recovered* chunk is one the failure ladder rescued: it has retry or split events, and it is not in the saved log; it gets an ochre "Recovered" pill and is not counted as failed. A chunk's events are shown with it as one entry, so the failure and what happened next read together: they are tied by `chunk_index` when an event has one, else by overlapping `line_ids`.
  - **When a run's events are gone** (they are pruned, see the retention rule below), Failures lists only the saved-log entries (the error text and the line ids), Decisions and Verbose show "Details of this run are no longer kept", and figures that come from events (Average reply, tokens) show "n/a".
- **Retention (decided by the owner, option A):** today `prune_old_runs` (`backend/app/translation/events.py`, called when a pipeline run starts) deletes every `JobEvent` of every pipeline run but the 5 newest, so an older run, probably including the 24 Oct first full draft, has already lost its events. From now on:
  - Pruning a run older than the 5 newest deletes only its bulky per-chunk events, kinds `chunk_sent`, `context` and `reply`. Every other event of every run is kept for good: decisions, `failed`, `retry`, `info`, `qc`.
  - Every event written for a chunk gets `chunk_index` in its `data` (today only `chunk_sent` has it), so a failure can be tied to its retries and splits. Older events without it fall back to matching `line_ids`.
  - The figures that come from `reply` events (tokens in and out, average reply time) and the retry count are written to `Job.summary` when a run finishes, and `job_out` reads them from there when the events are gone. A run whose events were already pruned before this change shows "n/a" for the tokens and the average reply time; the retry count, which the Logs page does not show, stays a number (0) so the Run page's statistics type does not change.
  - Runs already pruned keep the fallback above (saved-log failures and the "no longer kept" note).
- **Backend:** one new read-only route, `GET /api/projects/{slug}/jobs`, newest first, `limit` (default 50) and `offset`. Each item has the fields of the job the list needs: id, stage, status, created, started and finished times, the runner, the scope (files and lines), the number of failed chunks, the accepted count, and the totals the summary strip shows. The detail uses the existing `GET /jobs/{id}` and `GET /jobs/{id}/log`. The route does not compute the heavy per-job statistics for every row when a cheaper figure exists.

**Built (2026-10-25):** The run list loads every run (pages of 500) so the chips count all runs; Refresh reloads the detail and the list; the count in the bar reads `n of m chunks failed` (and `, n recovered`); tokens sit under Average reply; a failed chunk shows its file and time only when its events are kept; the `Run stopped:` run-level entry is matched to its event by the event's message, not its note. Field-checked on D.C.5 in both themes.

---

## 3. Calls I made

These were not decided by the owner; the owner may overrule them.

- The inspector is 360px and its preview 11px mono, so the full 46-character row fits. The owner saw this in the mock and did not object.
- The theme follows the system on the first visit, and there is no "System" option.
- Revision ids are shown in monospace and need an `id` on the history entries.
- A draft after a discard is compared with the last non-empty text. M2b's spec compares with the nearest older entry that has text, and its build shows a draft after a discard as plain text.
- The diff drops strike-through and underline for the `−` and `+` gutter symbols and a background on changed words.
- The Needs you reason groups are mine: the owner's mock showed Flag, Invalid reply, Tag problem and Empty translation; Runner error, Orphaned and Re-import needed are added because the app already produces those reasons.
- The Settings sub-nav selection looks different from the main rail's.
- The Logs chips and their mapping from job status.
- Logs sits between Patch and Settings in the nav.
- The Characters editor is one card, so switching to another character with unsaved edits must not drop them: a muted bar "Unsaved changes. Save or discard." appears in the editor and the switch waits.
- A "New character" button, and the "Most lines first" sort; the mock shows the sort, not the button.
- The seven plans and their order (section 5).
- Today's Approve rules and status icons are kept; the mock's pills without icons and Approve on every row are dropped.
- Leaving a Settings section with unsaved edits asks first (2.7).
- The diff is a unified diff over rows (2.6).
- Logs is a snapshot with Refresh; a failed chunk is a saved-log entry and a recovered chunk is one the ladder rescued (2.8).
- Narrow windows stack two-column areas at a 560px container width (2.1).

## 4. Left to the builder

File and component names; how the tokens are wired (CSS variables behind Tailwind's theme); where the theme is applied before first paint (an inline script in `index.html` is the usual way); exact paddings, row heights and widths after trying them in a browser; the scroll implementation (CSS only, with the scroll regions focusable and labelled); how the reason counts and the filter reach the queue (a query parameter plus a counts route, or one response); the display id of an entry that has no revision; how a run is titled in Logs; how the run card and the Run page share one job-status source; which Lucide icons; how the Settings sub-routes keep today's section components; the exact copy of empty states (no runs yet, no characters, nothing needs you).

## 5. Parts

The owner chose on 2026-10-25 to do this before M2c. It is split because it is too big for one plan; each part ships on its own. When the plans were written U1d and U1e were each split in two, so there are seven plans.

| Part | What | Needs |
|---|---|---|
| U1a Look and shell | Tokens, the dark set, the theme switch and its persistence, the nav rail (no subtitle, Logs item hidden until U1e, run card), cards and radii applied to every existing screen, contrast measured | |
| U1b Run and All lines | "Live log", the separate scrolls, Files with "x of y", the State column with pill and Approve, the 360px inspector, the longest-row caption | U1a |
| U1c Settings | The sub-navigation and routes, Characters as list and editor, runner cards, the section mapping and redirects (built, 2026-10-25) | U1a |
| U1d1 Needs you | The reason chips and counts (with the backend), the queue card, the detail card with the pinned bar and separate scrolls, Ctrl+Enter and Alt+R in Needs you (built, field-checked on D.C.5 2026-10-25) | U1a, U1b |
| U1d2 History | Git-style History (with the `id` on history entries), used in the inspector and in Needs you | U1a, U1d1 |
| U1e1 Logs backend | The retention rule, `chunk_index` on chunk events, the run figures saved to the job summary, `runner` on the job, `GET /jobs` | |
| U1e2 Logs page | The Logs page, its route and the nav item | U1a, U1d1, U1e1 |

Order: U1a first (everything uses the tokens), then U1b, U1c, U1d1, U1d2, U1e1, U1e2. The owner checks on D.C.5 after U1a (both themes) and after U1e2 (everything). Only the last plan, U1e2, sets this document's status to Built.

## 6. Tests

Written first, each with a passing and a failing case.

- **Theme:** the attribute is set before first paint from the saved choice, else from the system; the switch changes and saves it; blocked storage does not break it; both themes define every token (a test reads the CSS and fails on a missing one); no hard-coded hex colour in a component.
- **Rail:** no subtitle; the run card shows while running or paused, not on Run, not when idle, not when the status failed to load, and links to Run; the Needs you count pill hides at 0.
- **Run:** the heading is "Live log"; the log region and the Files list are separate scroll containers with a label and `tabindex`; Follow live as before; each file shows "x of y" from `processed` and `total`; "n of N done" counts finished files.
- **All lines:** each status has its pill and icon; Approve shows only on a row that can be approved today (hidden for orphaned, approved, untranslated and QC-error rows); the message-window caption shows the longest row, and the crimson overflow form.
- **Needs you:** the chips and their counts for a queue with mixed reasons, a line with two reasons counting twice, a chip hidden at 0; picking a chip filters and keeps or resets the selection; Approve moves within the filtered list; the pinned bar stays outside the scroll body.
- **History:** order, `Current`, stats, the word highlight with placeholders whole, a multi-row text with an unchanged row shown as context, a draft after a clear compared with the draft before it, a first text, a clear, a text equal to its predecessor ("No change"), open and closed with `aria-expanded`, the id shown, an empty line having no `Current`.
- **Settings:** a section with unsaved edits asks before leaving and Stay keeps the draft, Discard drops it; each section route renders its section; `/settings` redirects to `game`; the old hash links land on the right part; Characters list grouping and sort, the editor saving and deleting, the unsaved-changes bar on a switch, New character; runner cards save as the table did.
- **Logs:** the chips and counts from statuses; the default selection and view; the failures view grouping a failure with its follow-up events by `chunk_index` and, without one, by line ids; a recovered chunk is marked and not counted as failed; a run whose events are gone shows its saved-log failures and the "no longer kept" note; Refresh reloads the detail; an empty project shows the empty state; a failed list load shows an error and the rest of the app works.
- **Backend:** `GET /jobs` ordering, paging, the status values, a job with failures, an empty project; pruning an old run deletes only `chunk_sent`, `context` and `reply` events and keeps the rest, and the 5 newest runs keep everything; every chunk event carries `chunk_index`; the figures saved to `Job.summary` at the end of a run are what `job_out` returns after the events are pruned; a run pruned before the change returns `n/a` figures and no error; the history entry `id`; the Needs you reason filter and counts (a line with two reasons, a reason with zero lines).
- Contrast: a test computes the ratio of the documented text and background pairs in both themes and fails under 4.5.
- The existing unit and e2e tests still pass, updated for the new markup.

## 7. Done when

On D.C.5, in both themes: the Run screen shows the Live log and the Files with "x of y", each scrolling on its own while Pause and Stop stay in place; the run card follows you to All lines, Needs you, Logs and Settings during a run; All lines shows the 360px inspector with its History as a git log; Needs you filters by reason and keeps Approve in reach; every Settings section is one page, Characters edits 24 characters from one list; Logs shows the first full draft with its 7 failed chunks (from its saved log, with the rest of its detail if its events are still kept). No text is hard to read in dark mode.
