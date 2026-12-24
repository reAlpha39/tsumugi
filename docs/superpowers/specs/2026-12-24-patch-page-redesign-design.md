# Patch page redesign: two cards

Date: 2026-12-24. Layout approved by the owner on a mockup the same day: `assets/2026-12-24-patch-page-mock.html` (open it in a browser; "State", "Error lines" and "Theme" switch what it shows; its data is made up). Reviewed by sonnet the same day; its findings are folded in.

Owner's request: "redesign patch page, it doesn't look good right now".

## What is wrong today

- The page never says whether the patch is built, out of date or installed. The server knows all three.
- Build, Install, Uninstall and Launch sit under a list of up to 20 error lines.
- What ships is a stack of sentences with an unlabelled bar at the end.
- An error is one red paragraph under four equal buttons.

## Approaches

| | Layout | Trade-off |
|---|---|---|
| A | Build, Install and Launch as three columns over What ships | State beside its button, but little content |
| B | What ships, with a side panel of stacked buttons | Looked empty without errors |
| C | One card of four rows | Read as a settings form; owner: "not good" |
| D | Figures and a table of every script | Fills the page, but needs counts per script |
| **E** | **Two equal cards: the patch and the game** | **Picked.** Simple; the space below stays empty without errors, which the owner accepted |

## The page

Title "Patch", then two cards of equal height, side by side from a content width of 760 px and stacked below it, patch first. A third card, QC errors, shows only when there are errors.

### Left card: the patch

1. Heading "36,365 lines in English" and a pill: `Not built`, `Out of date` (ochre), `Up to date` (moss) or `Build failed` (crimson).
2. A bar and a legend: Accepted, Approved, Edited, In Triage (a link to Triage), Drafted, QC errors, Untranslated. A zero count is left out. The counts do not overlap and add up to every line; the first five add up to the heading.
3. Rows: **Built** ("23 Dec 21:40, 41 lines changed since", the date as Logs writes it; the second part only when the patch is out of date and the count is not 0) and **File** (the full path). Both read `–` when nothing is built.
4. Notes in grey, from the last build's record while its patch exists: "3 lines have QC errors and ship as the original Japanese." and "N messages are drawn at a smaller font so the text fits the box."
5. **Build**.

### Right card: the game

1. Heading "Game" and a pill: `Not installed`, `Installed` (moss), `Older build` (ochre) or `Install failed` (crimson).
2. Rows: **Folder**, **Executable** (the file name; "Not set", linking to Game settings, when there is none), **Engine**, **Installed as**.
3. **Install**, **Launch**, and a quiet **Uninstall** that shows only when there is something to remove.
4. No text after an action: the pill and the "Installed as" row say what happened (owner, 2026-12-24, after seeing it live). One notice stays, in a neutral box with an info icon, on a LAN device while host actions are off, because it says how to turn them on.

The project title is not used: the owner typed it, and the nav rail already shows it.

### Which button is filled

One button, the next step: Build when there is no current patch, then Install when it is not installed or an older build is, then Launch. After a failed build it is the fix, when there is one.

Launch shows only on the machine that runs the server, and is off when no executable is set. When the next step's button is off (that case, or a LAN device), no other button is filled. The `host only` tooltip stays. Install is on only when the server says the patch can be installed (`installable` below).

The pills sit in `role="status"` regions, so a finished build or install is still announced; the lines "Installed as …" and the built path under the buttons go, because the rows show them.

### Errors

An error is a box with a crimson icon and a tinted background, in normal weight, details in grey. It stands above the buttons of the card whose action failed, and goes away with the next action.

| Failure | Text | Detail | Filled button |
|---|---|---|---|
| `stale` | Settings changed since import | Changed file: … | Import again or Extract again (as today, by engine) |
| `nothing_to_export` | Nothing is translated yet | | Open Pipeline |
| Text Shift-JIS cannot store | 2 lines hold text Shift-JIS cannot store | up to 20 `file:number` as plain text (the number is the place in the script, not a line id), then "and N more" | Build again |
| Anything else | the server's message up to "failed" when it reads "… failed: …" ("Xp3Pack.exe failed"), else its first line | the rest, folded under "Show output" | Build again |
| Install, Uninstall, Launch | as above | as above | unchanged |

When a failed build leaves no patch (`not_built` below), the box takes the place of the Built and File rows. When the previous patch is still there (the project was busy), the rows stay above the box. The page re-reads the state after every action, failed or not. When the assistant builds the patch meanwhile, a failed build's box goes. "Build failed" is not saved: after a reload the pill says what the server knows.

### QC errors

One row per line: `#id` (links to the line), file, problem; "and N more" past 20, counted from today's `errors`. On a narrow card the problem goes under the file.

## Server

`GET /patch/readiness` keeps its fields and gains `ships`, `build` and `install`; the Build reply's `readiness` is the same object. `patching.readiness(db)` stays as it is and a new function adds the three.

### `ships`

`english`, `accepted`, `approved`, `edited`, `triage`, `drafted`, `errors`, `untranslated`. Each live line (not an orphan) counts once, by the first rule that fits:

1. a QC error: `errors` (the same number as today's `errors`);
2. no translation, or a status the export skips: `untranslated`;
3. in Triage: `triage`;
4. its status.

`english` is the sum of the five that ship.

### `build`

`state`, `installable`, `built_at`, `changed_lines`, `file`, `errors_left_out`, `font_lowered`.

- `not_built`: no patch file, or the build record says `building`. The second covers a build that failed or was killed on BGI, Artemis and AdvHD, where the export makes the patch folder before the tool runs.
- `stale`: the macro settings differ from the record, or what the export takes has changed since the build.
- `current`: the rest.
- `installable`: a patch exists and its record matches, the test Install itself makes. A macro change gives `stale` and not installable.

**What the export takes.** Overview's rule today is "a Revision newer than the build". It misses a renamed character, a new box width or font size, a QC re-check and a re-import, so a green "Up to date" could be false. Build therefore saves a sha256 of its inputs in the build record: the exported lines (file and its hash, place, kind, source hash, translation, drawn font size, the speaker's English name), the box, and the parser settings. An engine whose export reads the speaker name map, glossary included, adds that map; today only Artemis does (the parameter is unused in the other six), so a new glossary term does not mark their patches out of date. A small adapter method beside `wraps_text` says so. One function makes the digest: Build calls it before it reads the export, so an edit made during the build shows as stale, and the state check calls it again. With its joins it took about 0.16 s for 36,000 lines on the owner's Mac. Patch reads the state on load, after an action and when the assistant changes the project; Overview also reads it every 5 s while a run is live, which is acceptable at that cost. Measure it on the Windows box in the field check. The digest is a fact about the build, so `build_policy_matches` ignores it, as it does the two counts. A build from before this change has no digest and keeps the Revision rule.

One shared function returns the state from the file and the record. Overview uses it too and keeps its own "nothing is translated" check, so its "patch" item gets the same corrections.

`changed_lines` counts live lines with a Revision newer than the build, and is read only when the patch is stale.

### `install`

`state`, `name`, `removable`, `folder`, `exe`.

- New nullable column `Project.installed_built_at`: the `patch_built_at` of the build that is installed. Install writes it, Uninstall clears it, `open_db` adds it, and project replies leave it out (`_HIDDEN_COLUMNS`).
- `none`: no `installed_patch_name`. `older`: `installed_built_at` is set and differs from `patch_built_at`. `installed`: the rest.
- An install from before this change has no value. The next successful Build then writes the previous `patch_built_at` (the epoch when there is none), so the pill turns to "Older build".
- `name` is the installed file; for loose scripts the file count ("12 files"), for AdvHD the archive names, for KrkrPatch "patch.xp3 (KrkrPatch)".
- `removable` is true when a patch name or a DLL is recorded, the test `_check_install_method` uses.

### Errors

- The build route turns every `ValueError` into `nothing_to_export` today, "build the patch again: macro policy changed" included. Only "nothing to export" keeps that code; any other sends its own text with 409.
- The Shift-JIS refusal also returns `lines` (the first 20) and `total`; its `detail` text stays, because the assistant reads it.

### Assistant

`patch_readiness` and `build_patch` call the route functions directly, so their calls change with them. Both leave out `file`, `folder` and `exe`, because their answers go to an outside model. The `patch` path `build_patch` already sends is unchanged.

## Not in this change

Counts per script, a build history, the size of the patch, and any change to what is exported or installed.

## Accepted

- English counts a line the export later skips for a macro problem or unreadable tags without a QC error. Today's page does the same.
- "In Triage" counts only Triage lines that ship in English, so it can be lower than the nav rail's number, which also counts errors, failed lines and orphans.
- `install` follows the record. Files a game update removed still read "Installed".
- The space under the cards is empty when there are no errors.

## Tests

- Backend: every `build.state` and `install.state`; a failed and a killed build on a loose-script engine; stale after a renamed character, a new box width, a re-import that changes a line and an edit, and still current after a Review keep and, outside Artemis, a new glossary term; a record without a digest; an install from before the column, then a build; `ships` adding up with an accepted line in error, a drafted line in error and a failed line without a translation; `english` equal to the lines `collect_exports` takes; `removable` with only a DLL; the column's absence on an older database; each build error's code; the assistant's answers without paths. Overview's tests pass, apart from the new cases.
- Frontend: pills and the filled button per state, each error in its card with its button, a failed build with the old patch gone and still there, no executable, Uninstall hidden, LAN rules, no text after an action, the QC errors card.
- e2e smoke: its two sentences and the path on this page are replaced by the new text.
- e2e layout: the page at 390, 896 and 1440 px in both themes, normal, with a long error, and with 20 error lines (replies faked; the seed has none).

## Field check

After deploy, on `dc5fl-test`: edit a line and see `Out of date` with "1 line changed since"; Build, then `Older build` with Install filled; Install, then Launch filled; rename a character and see `Out of date` again, then name it back and see `Up to date`; Uninstall. On a BGI project, the notes and the QC errors card. Light and Dark at 896 and 1440 px and on a phone.
