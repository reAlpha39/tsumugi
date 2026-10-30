# U2: Compact layout for a half-screen window

Date: 2026-10-29. Status: approved by the owner (layout A for All lines).

## Why

The UI was built for one wide desktop window. The owner keeps it in half a screen beside the game: on their MacBook
(1800 px wide display) that window is **896 px** wide. At that width, and partly up to 1366 px, the screens break.
A DevTools sweep on 2026-10-29 (every page of `dc5`, at 896, 1024, 1280, 1366 and 1440 px; a script measured clipped
buttons, wrapped button labels and sideways scrolling, plus screenshots) found:

| Where | 896 | 1024 | 1280 | 1366 | 1440 |
|---|---|---|---|---|---|
| All lines, inspector open: grid needs 770 px, scrolls sideways, English column cut to a few characters | 294 px left | 422 | 678 | 764 | ok |
| All lines, inspector closed: grid needs 890 px | 654 px left | 782 | ok | ok | ok |
| Settings › Characters: editor pane squeezed by the nav (208), Settings menu (232) and list (340) | 40 px | ok | ok | ok | ok |
| Needs you: Approve bar labels wrap inside 32 px buttons and spill ("Approve and next" on 3 rows) | yes | yes | yes | ok | ok |
| Spot-check: "Looks good", "Send back" spill the same way | yes | yes | ok | ok | ok |
| Needs you and Spot-check: list column stays 380 px, detail drops to about 250 px; context grid wraps Japanese at 4 to 7 characters; message window scrolls sideways; History row headers clip | yes | yes | box only | box only | ok |
| All lines page title wraps ("All / lines") | yes | yes | ? | ? | ok |
| Logs: list column stays 380 px, detail about 250 px; the figures grid breaks words ("agy- / gemini- / low"); event rows keep time, stage and message side by side so the message and its diff wrap every 3 to 5 characters, mid-word | yes | not checked | not checked | not checked | ok |

Run, Patch, Projects, Setup (glossary rows wrap to two rows, readable) and the other Settings sections passed the
script at every width. The script does not see text squeezed into a narrow column (Logs was found by a screenshot
after it passed), so the field check takes a screenshot of every page, not only the script.

Two root causes: every two-pane page gives its side column a fixed width and lets the main column take what is left,
and the shared button style (`components/common/buttons.ts`) is a fixed 32 px high and lets its label wrap.

## Goals

1. Every screen works at **896 px and wider** with no sideways page or grid scrolling, no clipped or spilled button
   text and no pane squeezed below a usable width.
2. Two layouts with one switch point at **1280 px** (Tailwind's `xl` breakpoint, so no new config):
   - **Wide** (1280 and up): today's layout, nearly unchanged.
   - **Compact** (below 1280): the changes below.
3. The bugs that also show in Wide (1280 to 1366) are fixed for both layouts.

## Non-goals

- Phones. Below 896 px nothing is promised (nothing should be made worse either).
- Drag-resizable panes, a nav rail the owner can collapse by hand, a remembered layout choice.
- Any change to the message window's wrapping (rows stay exactly as the game wraps them).
- Restyling: tokens, fonts, radii, the "Paper Soft" look and the owner's UI rules stay as they are.

## Anti-goals

- A second copy of any page or component for Compact. One component tree; the layout changes through CSS at the
  breakpoint (and container queries where a component depends on its own width), with code only where an element
  really behaves differently. Two copies would drift.
- Hiding information in Compact that Wide shows, except labels that move into a tooltip.

## Decisions

### Shared fixes (both layouts)

1. **Buttons never wrap their label.** The shared button style gets `whitespace-nowrap`. A bar of buttons wraps whole
   buttons onto a new row when it runs out of room (`flex-wrap`). The keyboard hint beside the Needs you and Spot-check
   action bars ("Ctrl+Enter approves...", "G looks good, S sends back") moves to its own row under the buttons.
2. **The message window scales its font to fit its column** instead of scrolling sideways: from the current size (11 px
   in a pane, 12 px wide) down to a floor of 9 px (my call), and only below the floor does it scroll sideways as now.
   The rows and the fit caption do not change. A container query on the box's wrapper is the expected way (the
   project already uses `@container`). A wide box (dc5fl's default 60 characters needs about 350 px at 9 px) may still
   scroll at the floor inside the 360 px inspector; that is accepted (my call).
3. **The context grid stacks** (Needs you, Spot-check): when its own container is narrower than about 520 px (builder
   may tune), each row shows the speaker, then the Japanese, then the English under it, instead of three columns. A
   container query, not the viewport, so it follows the pane.
4. **History row headers** (the stage, `Current` pill, `+n −n` and `#id`) wrap inside the row instead of clipping.
5. **Page headers:** the page title never wraps; the hint text next to it wraps or moves under it.
6. **All lines grid rows stack when the grid is narrow** (owner's choice, from a mockup, over a floating inspector that
   would have covered the English column and Approve). A container query on the grid: when it is narrower than its
   column layout needs (today about 770 or 890 px), each row becomes speaker and state on one line, then the Japanese,
   then the English editor under it, full width. The header row of column names is left out in that form. Nothing is
   hidden: the row's Approve, Discard and other controls stay in the row. This holds with the inspector open or closed
   and in both layouts, so it also fixes the docked inspector at 1280 to 1366. Keyboard moves, `scrollToIndex` and the
   `?line=` scroll keep working with the taller rows (the grid is virtualised; row heights must be measured, not
   assumed).
7. **Log rows stack when their column is narrow** (Logs detail, and the Run live log, which uses the same rows): a
   container query puts the time and stage on one line above the message, so the message and its diff get the
   column's full width. The Logs figures grid (Started, Runner, Lines, Failed chunks, Average reply) wraps its cells
   instead of breaking words. Text never breaks mid-word except a path or id with no spaces (the Windows-path rule
   from the agent-extract log stays).

### Compact only (below 1280 px)

1. **Nav rail shows icons only**, about 56 px wide. Each item keeps an accessible name and shows its label as a
   tooltip. The Needs you count stays as a small pill on its icon. The project title is left out (my call; the page
   still shows the project in its content). All projects stays as an icon. The theme switch becomes one icon button
   that toggles Light and Dark (my call). The run card becomes a small status mark on the Run icon while a run is
   active (my call), linking to Run as the card does.
2. **List columns narrow:** Needs you, Spot-check, Setup and Logs use about 280 px for the list (380 in Wide), so the
   detail pane keeps about 500 px at 896. Settings › Characters' list also drops to about 280 px.
3. **Settings menu becomes a dropdown** at the top of Settings (a native `select` grouped as the menu is, with the
   pending counts in the option text), replacing the 232 px left menu. Choosing a section navigates as the menu does,
   and the unsaved-edit prompt (`useBlocker`) still guards it.
4. **All lines inspector stays docked** beside the grid as in Wide (360 px); the grid's stacked rows (shared fix 6) make
   room for it.
5. Run keeps its 340 px side column; its header and log fixes are below.

### Per-page fixes from the UX review

A screenshot review of every page and Settings section at 896 px (both themes on six pages, 1024 and 1280 on the
two-pane pages; 44 shots, 2026-10-30) found these beyond the items above. All are container-width rules, so they apply
in both layouts wherever the pane is narrow. Nothing is moved into a menu or hidden (anti-goal); where the review
suggested an overflow menu, the fix below wraps instead (my call).

- **Needs you and Spot-check.** The keyboard hint beside the action bar is dropped, not moved under it: the Needs you
  page header already says the same shortcuts, and Spot-check's header gains them ("G looks good, S sends back, J / K
  next, previous"), so the bar stays one row and the context grid keeps its height (my call; replaces shared fix 1's
  "own row" for these two bars). The detail title (file name) wraps instead of truncating at about 15
  characters, and its state pill drops to its own line when narrow. The context-grid stacking also covers the selected
  row (it has its own padding; at 896 the Orphaned detail showed a 1-character Japanese column). Spot-check's reason
  field stays above the buttons (minor; left).
- **All lines.** The filter bar becomes one wrapping row of equal-width controls instead of an uneven three-row block;
  the shortcut hint goes under the title (shared fix 5). In stacked rows the state pill sits on the speaker line and
  Approve on the English line.
- **Setup.** The header actions (Run prepare again, Ask declined terms again, Reject remaining, Accept all) wrap as a
  group, Accept all first in reading order on its own line when needed. In the Characters tab the Speaking style label
  sits above its hint, not beside it. An empty tab (Style guide with no proposal) uses the page's full width.
- **Logs.** Filter chips wrap to as many rows as they need with the list column's width (zero counts stay, as now). The
  figures block shows one value per cell (Average reply showed "n/a / n/a / –" stacked) and its cells wrap as whole
  cells (shared fix 7).
- **Run.** The two "Also ... already accepted" checkboxes go under the Run pipeline button row instead of beside it.
  The live-log filter chips (one per stage, plus Assistant) wrap to a second row instead of crowding "Follow live".
- **Settings › Pipeline and runners.** The stage table's "What it does" column was about 160 px (13 lines of text for
  Fluency). By container width, each stage becomes a block: stage name and description on top, runner select and
  options (the honorific checkbox) under it.
- **Settings › Prompts.** The editor and the "Prompt for line" preview stack (editor above) when the section is
  narrower than about 900 px; the variable chips wrap across the row; "Pick a line" never truncates.
- **Settings › Glossary.** The editable table becomes a two-line row per entry when narrow: Japanese and English on the
  first line, category and notes on the second, Save and Delete at the end. Cells must show at least about 12
  characters.
- **Settings › Game and scripts.** A long path in the extracted-folder field shows its end (the folder name), not its
  start (minor).
- **Settings › Style guide.** The textarea grows with the window height instead of 5 rows (minor).
- **Assistant** (A1b, on `main` since 2026-10-30). Its nav item, Run log chip and Settings › Assistant section are
  covered by the compact rail, the Settings dropdown and the log chip rules like any other item; the rail item uses the
  normal inactive style (it looked selected at 896). The panel already floats (`AssistantPanel`, 380 x 520 px, capped
  to the window) and is not changed; the field check looks at it open at 896.
- **Kept as is:** the in-game message window stays dark in the light theme. It imitates the game's text box (my call;
  the review read it as a leftover).

### Testing

- A Playwright spec (`e2e/`, against the seeded backend the smoke tests use) loads each project page and every
  Settings section at 896, 1024, 1280 and 1440 px, with and without the All lines inspector open, and fails on: the
  document or a grid scrolling sideways, a button whose content is wider or taller than the button, a button label on
  more than one row. The sweep script used for this spec is the model (text-node line count, `scrollWidth` against
  `clientWidth`). The message window is allowed to scroll only when its font is at the floor. The seed is a 6-line
  game, so the spec builds what it needs through the API where that is cheap (run the fake pipeline, draw a
  Spot-check sample, send a line back so Needs you has one, add a character) in its own project; long text and
  many-entry History are left to the field check (my call).
- Existing e2e assertions that depend on the old layout (`smoke.spec.ts` clicks Settings menu links at 1100 px and
  pins the Character editor layout at 1100 and 1700) may be rewritten, for example by running those steps at 1440 px,
  as long as what they check is still checked (my call).
- Vitest for anything with logic (the Settings dropdown's navigation and blocker, the run mark on the Run icon).
- Field check on D.C.5 through the DevTools MCP at 896, 1024, 1280 and 1440 px in both themes: the same sweep plus
  a screenshot of every page and Settings section at 896 px (Needs you, Spot-check, Logs and All lines with the inspector open also at 1024 and 1280).

## Left to the builder

- Exact class changes, which pages share a two-pane helper (if any), and whether a small `useMediaQuery` hook is needed
  at all (CSS first).
- Tuning numbers marked "about".
- Tooltip mechanism (native `title` is acceptable).
