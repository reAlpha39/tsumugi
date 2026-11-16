# Scripts page redesign

Date: 2026-11-16. Status: design, not planned yet. Mockup: `assets/2026-11-16-scripts-redesign-mockup.html` (open it in a browser; it has a theme switch, and works at desktop and phone widths).

## Why

Scripts (`AllLinesPage`, `/p/<slug>/lines`) is where the owner spot-checks what the agents accepted and fixes a line by hand, often after following a `#id` link from a log or Triage. Today it is one flat grid with a search box and three dropdowns (File, Status, QC). On `dc5fl` the File dropdown lists 283 scenes with no counts or progress, so it cannot answer "where am I, and what is left". Every row keeps its English textarea open with its own Approve button and status pill, which makes reading slow and noisy, and reading is most of what this page is for. Nothing on a row says what an agent did to it.

The redesign makes Scripts read like Triage: paper page padding, flat rounded cards, a list card beside a detail card. It browses by scene, reads by default and edits on request, shows counts before you filter, and says on each row what an agent did.

## Goals

- Browse by scene, with per-scene progress and Triage counts visible at a glance.
- Reading first: rows are plain text until the owner asks to edit one.
- Filter chips that show their counts before they are used.
- Each row says, in a few words, which agent last changed it.
- Search covers the whole project, as it does today.
- The same card language as Triage, in Light and Dark.
- A usable phone layout for this page.

## Non-goals

- Phone layouts for the other pages. The shell change below only adds what Scripts needs; other pages may still be cramped on a phone.
- Changing search semantics. It stays a case-insensitive substring match on speaker, Japanese and English, with `#id` as an id lookup (`app/api/lines.py` `window`).
- Changing Triage, the pipeline, or what any action does on the server.
- Sorting the scene list by anything but path.

## Anti-goals (a failure even if it works)

- Per-line approval coming back as the main path. Approve stays available in the line card and through Ctrl+Enter, never as a button on every row.
- Anything that looks AI-generated: no gradients, shadows, emoji, sparkle icons, all-caps labels, or middle-dot meta strings. IBM Plex Sans throughout; monospace only in the message window.
- Losing an unsaved edit when the owner changes scene, filter or search. Unsaved text is kept per line in memory, the way Triage keeps drafts (`drafts` in `NeedsYouPage`), and comes back when that line's editor opens again.
- A runner overwriting a human-reviewed line (unchanged server rule; the page must not add a path around it).

## Layout

Desktop (from the `xl` breakpoint, 1280 px):

```
| rail | Scripts                                   [ Search all scenes ... / ] |
|      | 29,382 lines in 283 scenes. 14,974 accepted, 15 in Triage.            |
|      | +-- Scenes --------+ +-- c_aika_03.ks ----------+ +-- Line 46, 愛佳 --+ |
|      | | Find a scene     | | 7 of 10 accepted, 3 ...  | | #9359, ...      x | |
|      | | c_aika_01.ks     | | [Drafted 1][Accepted 5]  | | problem bar       | |
|      | | ====== All acc.  | | [Warnings 1][Errors 1].. | | message window    | |
|      | | c_aika_03.ks   3 | | Line  Japanese  English  | | History           | |
|      | | ====--  104 ...  | | 41    ...       ...    □ | | character (fold)  | |
|      | | ...              | | ...                      | |                   | |
|      | | 15 of 283 scenes | | Showing 10 of 126 lines  | | [Auto-fix][Edit]..| |
|      | +------------------+ +--------------------------+ +-------------------+ |
```

- Page header on the paper background: the title "Scripts" and one muted line of project totals; the project-wide search box on the right, as wide as the line card (380 px, 360 px below `xl`) and right-aligned with it, so the two line up; full width on a phone.
- Three cards in a grid with Triage's gap: scenes (about 300 px), lines (the rest), line (about 380 px, only while a line is open). Each card has a header, a scrolling body and a footer.
- Below `xl`, the rail collapses as it does today, the scene card narrows to about 240 px, and while a line is open the scene card hides so lines and line share the width.

Phone (up to about 720 px):

- The rail becomes a 48 px top bar: project title and a menu button that opens the existing nav items in a drawer. This is a `ProjectShell`/`NavRail` change and applies on every page at that width.
- One card at a time: scenes, then lines, then line. Picking a scene shows its lines; tapping a row shows its line card. Each card has a back link at the top ("Scenes", or the scene name; "Search results" while searching). The line card's close button is hidden because the back link does the same job.
- The page header stays above the scenes and lines cards and hides on the line card. The search box takes the full width.
- Filter chips stay on one row that scrolls sideways. Rows stack: line number and speaker, then Japanese, then English, with the status icons on the right.
- The line card is the same as on desktop, editor included; its footer buttons fill the width.

Spacing: one inset per card edge, 20 px on desktop and 16 px on phone, used by card headers, rows, scene items, footers and the line card body. Rows have 16 px above and below; 24 px between the Japanese and English columns. The page has 24 px padding on desktop and 16 px on phone. The mockup holds the exact values.

## The scene card

- Header: a "Find a scene" box that filters the list by path, client side.
- One item per script file, sorted by path: the path (truncated), a 3 px progress bar (accepted in moss, drafted in the indigo line colour, the rest in the rule colour), a muted count line ("All accepted", "Not started", or "380 accepted, 8 drafted of 388"), and the file's Triage count in ochre at the right when it has any.
- The selected scene has the indigo tint and a 3 px left bar, like Triage's selected row.
- Footer: "15 of 283 scenes" (what the find box leaves) and "Sorted by name".
- While a search is active, the card changes: an "All matching scenes" row with the total match count at the top, then only the scenes with matches, each showing its match count instead of its Triage count, and "N of 283 scenes match" in the footer. Clicking a scene narrows the results to it; clicking it again, or "All matching scenes", widens back.

## The lines card

- Header: the scene name and "7 of 10 accepted, 3 in Triage"; while searching, `"当主" in all scenes` (or `in c_tokisaka_01.ks` when narrowed) and "7 lines in 5 scenes", with a Clear search button at the right.
- Filter chips under the title, two groups:
  - Status: Untranslated, Drafted, Accepted, Edited (code `reviewed`), Approved, each with its count. Orphaned appears only when the scope has orphaned lines. A chip with a count of 0 is disabled.
  - Problems: Warnings, Errors, Agent changes, with counts (warning count in ochre, error count in crimson).
  - Clicking an active chip clears it, so there is no "All" chip. One status and one problem can be active together; counts always reflect the current scene or search scope, before chip filtering.
- Column header (desktop): Line, Japanese, English, and an unlabeled status column.
- Rows, read-only:
  - Line number, with the line's `#id` under it in muted small text (the id logs, Triage links and `#id` search use; on a phone it joins the number on the meta line, "42  #9355  愛佳"); speaker in muted small text above the Japanese; the Japanese at the Japanese text size; the English; status icons in the right column (the existing status shape icon, then a QC warning or error icon, each with a tooltip and an accessible label). No status pill per row.
  - Under the English, a muted note naming the last change: "Fluency rewrote, Review kept", "Review restored the draft", "Auto-fix shortened it", "Escalate rewrote", "You edited". The exact wording is the builder's; it must come from data the server already holds (see Data below), never invented on the client.
  - The English column mirrors the Japanese one: the English speaker name in muted small text above the English. It is the name the game's name box shows after export (`speaker_en`, else `given_en`, else `name_en` of the line's character). A speaker with none shows "No English name" in ochre, because the export would show the original tag.
  - An untranslated row shows "Not translated yet" in muted text.
  - While searching, each row starts with its scene name in indigo, the speaker after it, and the matched text highlighted with the ochre tint.
  - The open line has the indigo tint and the left bar.
- Rows never edit in place. A click opens the line in the line card; a double-click, or Enter on a focused row, opens it with the cursor in the line card's English box. A row whose line has an unsaved draft shows "Unsaved edit" (ochre) in place of its agent note, and its English shows the draft text.
- Keyboard: keep today's Alt+Up/Down (move), Alt+R (re-translate), Alt+Q (auto-fix) and Ctrl+Enter. `/` focuses the project search; Esc in it clears the search (and does nothing else). Anywhere else, including the line card's English box, Esc closes the line card, the same as its close button: an unsaved edit stays as that line's draft, and focus returns to the line's row so the keyboard flow continues. On a phone, Esc goes back to the lines card. The close button's tooltip says "Close (Esc)".
- Footer: "Showing 10 of 126 lines" and "Click a line to edit it".
- Empty states: a scene with no lines matching the chips says to clear a filter; a search with no result says no line in any scene contains the text, and to try the Japanese, a speaker name or a `#id`.

## The line card

This card is where the English is edited, laid out like Triage's detail card. About 380 px wide on desktop.

- Header: "Line 46" with the status pill beside it (the existing `Pill` tones), and a muted line with the scene and `#id`. While searching, that line ends with an "Open in scene" link, which clears the search and opens the line in its scene. A close button at the right.
- Body, four blocks with 22 px between them. Each block starts with a small label row: the block name at the left in ink, a detail at the right in muted text.
  1. **Game window** (right: the box size, "46 characters, 3 rows"). The message window (`MessageWindow`) first, because it is closest to what a player sees and is the part of a spot-check the row cannot show. It follows the English text box as the owner types, with its fit line under it ("Fits the game window: 2 of 3 rows" or, in crimson, "Too long for the game window: 4 rows, it holds 3"). Its name tab shows the English speaker name (the original tag when there is none), so the preview matches the game; today it shows `speaker_raw`. With no English yet it says "Shows the line as the game will draw it once there is English." The preview is never editable itself.
  2. **Japanese** (right: the Japanese speaker, or "Narration"). The Japanese at the Japanese text size.
  3. **English** (right: "Name box: Aika", or "No English name" in ochre, or "Narration"), directly under the Japanese so source and edit sit together. In order:
     - one problem bar per QC issue and per flag, styled like Triage's reason bars (crimson for errors, ochre for warnings and flags), with its text and its own small buttons: Auto-fix (Alt+Q) for a QC issue, plus the issue's `QcIssueActions` (Fix, Dismiss, as today);
     - for a speaker without an English name, an ochre hint: "The game will show 主人公 in the name box." and a "Name this speaker in Characters" link to Settings > Characters. The name is not edited here, because it belongs to the character and changes every line they speak;
     - the English text box, holding the translation or the line's draft, editable unless the line is orphaned;
     - "Unsaved edit, kept if you open another line" in ochre, only while the text differs from the saved translation (no empty space when it does not), ending with a "Discard edit" link.
  4. **History** (`LineHistory`), a fold with the change count and a chevron at the right: Lucide `ChevronRight` when folded, `ChevronDown` when open, 14 px, stroke 1.75, muted, matching `HistoryEntryItem`; open by default when the line has an agent note. Inside, the existing timeline (`LineHistory` / `HistoryEntryItem`), newest first:
     - a 2 px rule-coloured rail joining 12 px dots, the dot's ring coloured by who made the change (indigo for an agent, moss for the owner, crimson for a clear); the current version's dot is filled with a 3 px tint halo;
     - each entry's head: its title ("Fluency rewrote", "Review kept the rewrite", "Edited", "Drafted"), a "Current" pill on the newest, the word counts added (moss) and removed (crimson) when the text changed, the `#id` in monospace at the right, and its own chevron (the same Lucide pair);
     - under the head, a muted meta line: stage, runner (agents only) and relative time, joined with commas. Today's `HistoryEntryItem` joins them with " · "; change it to commas, since middle-dot strings are on the owner's UI-slop list;
     - opening an entry shows the agent's note and the word diff (removed words struck through on the `del-strong` tint, added words on `add-strong`, with a small gap between a removal and the addition after it), or "No change to the text" for an entry that kept the text. The newest entry opens by default, as today.
  The speaker's character card (`CharacterCard`) is dropped from this card: the English block's label row and hint carry what Scripts needs, and Settings > Characters holds the rest.
- Footer, one row: Approve (primary; Ctrl+Enter in the text box does the same and then opens the next visible line with the cursor in its English box) and Save at the left, Re-translate (Alt+R) at the right. Save and Approve go through the existing edit and approve calls, so the server's rules on reviewed lines are unchanged.
- Button states, so no action does nothing or throws work away (each disabled button says why in its tooltip):
  - Save is enabled only with an unsaved edit that is not empty.
  - Approve needs English in the box. On an approved line with no unsaved edit it reads "Approved" and is disabled; editing the text enables it again.
  - Re-translate reads "Translate" on an untranslated line.
  - Auto-fix and Re-translate replace the text, so they are disabled while there is an unsaved edit ("Save or discard your edit first").
  - The "Unsaved edit" line ends with a "Discard edit" link that drops the draft and restores the saved text.
- An orphaned line shows its text read-only, without Approve, Save, Auto-fix or Re-translate.
- Auto-fix keeps today's behaviour: one call path shared with Alt+Q, the pending guard, and the kept/failed note, shown under its problem bar.
- When narrowing a search or changing scene hides the open line, the line card closes.

## Search

- The box in the page header searches every scene; there is no per-scene search box. To search one scene, search everything and click that scene.
- Typing is debounced (about 300 ms, as today). `#9359` opens that line directly in the line card, with the lines card showing it as the only result.
- Results are ordered by scene path then line order, as the server already orders them.

## URLs and links

- Keep `?line=<id>`: it opens the line's scene, scrolls to the row and opens the line card, as today.
- Add the selected scene and the search text to the URL (for example `?file=<id>&q=<text>`) so a reload or a shared link restores them. Chips do not need to be in the URL.
- Keep the assistant focus (`useAssistantFocus`) on the open line and the selected scene.

## Data the page needs from the server

1. **Per-scene progress.** `GET /files` returns `{id, relative_path, lines}`. It needs, per file, the counts by status and the Triage count, so the scene card can draw its bar, count line and ochre number. Add them to `/files` or add a sibling route; one request for the whole list.
2. **Chip counts.** The lines card needs counts by status, by QC status and for Agent changes over the current scope (one file, or a search, optionally narrowed to one file), in one request.
3. **Search match counts per scene.** While searching, the scene card needs the number of matches per file.
4. **Agent changes and the row note.** A line counts as an agent change when its latest `Revision.stage` is `review`, `fluency`, `escalate` or `autofix`. The row note is built from the latest revision (and the one before it where it adds meaning, such as "Fluency rewrote, Review kept") plus `Line.note`. `LineOut` needs whatever the client must have to show this; the Agent changes chip needs a matching server filter on `/lines`.

5. **English speaker name.** `LineOut` has `character_id` and `speaker_raw` but no English name. Either add the resolved export name to `LineOut`, or resolve it on the client from the characters the page already loads (`getCharacters`), using the export's order. One rule, shared with the export, so the page never shows a name the patch would not. (Plan A takes the first way: `speaker_en` from `app.patching.speaker_names`, which also applies glossary overrides.)
6. **Preview for typed text.** The game window follows the text box, so the page needs the wrapped rows for unsaved text. Plan A adds `POST /lines/{id}/preview`, which unmasks and wraps with the server's `wrap_lines` (tags count as zero width) and writes nothing, so the browser never carries a second wrap rule.

Items 2 and 3 can be one counts route; the shape is the builder's. The page header's project totals can come from the scene data (item 1) summed on the client, or from the existing `GET /api/projects/{slug}/overview`.

## What is removed

- The File, Status and QC dropdowns (replaced by the scene card and the chips).
- The textarea and Approve button that were always present on every row.
- The status pill on every row.
- The Speaker column (the speaker now sits above the Japanese).
- The shortcut sentence under the page title (now button tooltips and the lines footer).
- Bordered boxes nested inside the line pane.

## Kept components

`Card`, `ScrollRegion`, `Pill` (status pill, and chips if it fits), the button styles in `components/common/buttons`, `MessageWindow`, `LineHistory`, `QcIssueActions`, `MaskedText`, and the auto-fix and edit calls in `services/api.ts`.

## Constraints

- Rows now vary in height (wrapped text, the note line). The grid is virtualized today with a fixed `ROW_HEIGHT` of 64; the new grid needs measured row heights.
- `e2e/layout.spec.ts` already sweeps `lines`; extend it with the phone width and the line-open state at 896 and 1440 px, in both themes.
- Tests first for each new rule (chip counts, agent-change rule, scene progress, search narrowing, unsaved-edit guard), per the repo's conventions.
- The part is larger than 8 tasks, so plan it in pieces. Suggested split: A, server data (items 1 to 4 above); B, the desktop cards; C, the phone layout and the shell top bar.

## Left to the builder

- The exact wording of row notes and the counts route shape.
- Whether chips reuse `Pill` or a small chip component.
- How the phone nav drawer opens and closes, within the existing shell.
- Whether the scene card needs virtualization (283 scenes did not in the mockup).

## Calls I made (for the owner to check)

- Orphaned appears as a status chip only when there are orphaned lines in scope.
- Unsaved edits are kept per line as drafts (as Triage does) instead of asking before navigation.
- Editing lives only in the line card (owner's choice); rows never become text boxes.
- The English speaker name is shown (owner's request) in rows, the line card header, the label row and the message window tab, but edited only in Settings > Characters.
- Ctrl+Enter approves and opens the next visible line with the cursor in its English box.
- QC actions, Auto-fix included, sit on each problem bar; the footer holds only Approve, Save and Re-translate.
- The character card leaves the line card (Scripts' use of it reduces to the English name, which the English block shows).
- Open in scene is a link in the header while searching, not a footer button.
- The game window leads the line card (owner's choice), above the Japanese and the English box.
- Esc closes the line card (owner's request) even from the English box, keeping any edit as a draft; only the search box keeps Esc for clearing itself.
- Auto-fix and Re-translate are disabled while an edit is unsaved, instead of asking or overwriting it; drafts get a Discard edit link.
- Scene and search go in the URL; chips do not.
- The line card closes when narrowing or a scene change hides its line.
- The phone top bar replaces the rail on every page at that width, not only on Scripts.
- The mockup is kept in the repo beside this spec, as earlier specs did.
