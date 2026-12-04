# Reference merge: design (2026-12-04)

This spec is for the owner to approve before any code. The mockup to build from is `assets/2026-12-04-reference-merge-mockup-v2.html`; `assets/2026-12-04-reference-merge-mockup.html` is the first pass (options A and B). The v2 mockup's top bar switches tab, run state and theme, and its buttons work. Where this text and the mockup disagree, the mockup wins, except where "Mockup limits" or "Calls made without the owner" say otherwise.

## Why

The agents' proposals live on Reference. The live glossary, characters, speaker names and style guide live in Settings > Assistance and Settings > Translation. The split has already cost work:

- The 2026-11-07 live-entry spec exists because Reference kept showing old proposals after an entry was edited in Settings. Reference now shows a "Proposed" panel beside an "In the glossary now" panel, with an "Open in Glossary" link.
- Roll back is disabled with "Change it there."
- Scripts links to "Name this speaker in Characters", and a glossary entry's forms show on two pages.

These are content that Reference, the judge and the term audit keep changing, not configuration. After the merge, Reference holds one list per kind, with what waits for the owner at the top of each list, and Settings holds only configuration.

## Goals

- One place per kind (glossary, characters, style guide) where the owner reads the live data, edits it, and settles what the agents proposed.
- Proposals and live entries in one list, so a term never has two views.
- The style guide keeps a History of its versions, and any version can be restored.
- Settings keeps only configuration.
- Each screen carries labels, data and actions only (the owner's rule: no captions, provenance headers or "applies from now on" hints).

## Non-goals

- No change to what Reference, the judge, the term audit or Fluency propose, except where Reference puts a style guide addition (under "Project rules", below).
- No change to how proposals are accepted into the live tables, except a style guide addition (it is placed when accepted; see "Data" item 2). The backend accept, reject, restore, edit and roll-back routes stay.
- No edit timestamps or revision log for glossary entries or characters.
- No change to the app-wide Base style guide (it stays in Settings > App).

## Anti-goals

- Two views of one entry anywhere on the page.
- Per-line approval coming back.
- A screen that reads as AI-generated: no gradients or shadows, no sparkle icons, no all-caps labels, no decorative pills, no explanatory captions.

## Approaches

- **A. Move the editors in.** Reference keeps its six tabs (Glossary, Characters, Style guide, Audit, Forms, Flagged). Each kind tab gets a switch between the proposals queue and the moved Settings editor. It is cheap, but a term still has a proposed view and a live view; A only moves the two onto one page.
- **B. One list per kind.** Four tabs (Glossary, Characters, Style guide, Audit). Each kind's list has a "Waiting for you" group on top (new proposals, flagged proposals, new forms, unnamed speakers, a style addition) above the live entries. Forms and Flagged stop being tabs. Picking a row opens one detail that reads first and edits on Edit.

**Chosen: B** (owner, 2026-12-04). It is the only approach that removes the split, which is why the owner wanted the merge. Its cost is one list that merges two sources, a few new queries, and a store for style guide versions (below).

## What the owner decided

Everything in this section is in the v2 mockup.

### Page

- **Header:** the title **Reference**. On the same row, vertically centred on it: **Audit terms**, **Accept all waiting**, **Run Reference** (primary; renamed from Rescan/Scan) and a **⋯** button (`aria-label` "More"). No subtitle, no last-run date.
- **The ⋯ menu** holds two items:
  - **Ask declined terms again**, with the count of declined terms. It starts a Reference run that asks about them again (today's declined-terms run). Disabled while a run or an audit is going.
  - **Reject all waiting**, in crimson, with its count. It rejects what today's Reject remaining rejects. Disabled while a run is going or when nothing waits.
  - The menu closes on Escape (focus goes back to ⋯) and on a click outside; opening it focuses the first enabled item.
- **Tabs:** **Glossary, Characters, Style guide, Audit**, each with its waiting count, ochre when above 0. The nav badge on Reference is the sum of all waiting items.
- **Run status** shows on a line under the title, only when there is something to say:
  - **Running:** the step and the runner doing it, for example `Batch 3 of 12 · gemini-4-neon-high`. Steps: `Naming speakers`, `Batch N of M`, `Judging N terms`, `Judging N speaking styles` (the judge steps name the Judge runner). No progress bar.
  - While running, a red-outlined **Stop** replaces Run Reference, and Audit terms and Accept all waiting are disabled. Accept, Edit and Reject on single items stay enabled, as today.
  - New proposals appear in "Waiting for you" as batches finish (today's 2-second poll), with a short highlight, and the counts go up.
  - **Stopped:** `Stopped at batch N of M` (or `Stopped` outside the batches), until the next run starts.
  - **Failed batches:** `N batches failed` in crimson, then `· Logs` linking to the run's log, until the next run starts.
  - **Auditing:** `Auditing terms · Batch N of M · <runner>`. A red-outlined **Stop** replaces Audit terms, and Run Reference is disabled.
- Japanese names may break only where the text allows (after `・`), never mid-name.
- **Accepting animates:** the row leaves Waiting, the counts drop, and the entry lands in the live list with a short green highlight. All motion is off under `prefers-reduced-motion`.
- **Show more** (on every Lines section and every audit rendering) loads the next 10 in place and disappears when there are no more. It shows only when there are more than 5. It never leaves the page.

### Glossary tab

- **List:** search ("Search Japanese or English"); filter chips All, Waiting, Flexible, Edited since accepted, Rejected. The footer shows `j` `k` move and `/` search.
  - **Waiting for you N:** proposed terms, flagged proposals and new forms. Each row: the Japanese, a status pill (Proposed, Flagged, New form), and a subline `<English> · Reference` (or `· Fluency` for a new form). The rows are plain, styled like the live rows; only the group heading is ochre.
  - **In the glossary N:** live entries. A row shows the Japanese and, on the subline, the English and its other forms joined by ` · `. Its pill is "Edited since accepted" or "Flexible" (the first wins when both apply), or none.
- **Entry detail (read view):**
  - **Heading:** a labelled pair, `Japanese` over the term and `English` over the main form, with Edit and Delete at the right.
  - **Facts strip** between two thin rules: Category, Kind (no pills).
  - **Note** for a fixed entry (`none`, muted, when empty).
  - **Forms** for a flexible entry, numbered:
    - Each form shows its when-note.
    - `· main` and `· added by you` are plain muted text after the form, not pills.
    - Forms other than main have Remove.
  - **A waiting new form** sits in the Forms list in an ochre box. It reads "Fluency used it on #line. Draft's note: "…"", has Keep and Roll back, and quotes the line (the Japanese, then the English with the form marked). Picking its "New form" row opens the entry with this box highlighted and scrolled into view.
  - **Lines:** up to 5 lines holding the term, Japanese above English, the term in bold in both, each with its `#id` link; then **Show more**.
  - **History**, newest first:
    - a waiting Fluency form: "Fluency · date", "Used the form **X** on #line; waiting for you.";
    - then, if the entry was edited: "After it was accepted", "Edited: now **X**, fixed." (or "now flexible with N forms") ". Roll back is off while the entry differs from what was accepted." There is no date, since entries record none;
    - or, if not edited: "Now", "As accepted." and a **Roll back** button;
    - last, "Reference · date", "Proposed **X**, kind; accepted." and a "Why Reference proposed it" link.
- **Proposal detail:**
  - An ochre band holding the pair, the facts strip (ochre rules), and Accept, Edit then accept, Reject.
  - Below the band, "**Why Reference proposed it.**" with Reference's reason, then the Lines section.
- **Flagged proposal:**
  - The band reads "Flagged by the judge" and shows the judge's reason.
  - Below it, side by side: "Already in the glossary" (the clashing entry's Japanese and English, with **Open entry**) and "The judge suggests" (the English and its note).
  - Buttons: **Accept suggestion** (primary), **Accept as proposed**, Edit then accept, Reject.
- **Edit:** the read view turns into fields: Japanese, English, Category (location, item, concept, other), Kind (fixed, flexible), Note, and Excluded phrases (placeholder "Longer phrases this term must not match, comma-separated"). The buttons are Cancel and **Save entry**. There is no "Editing" pill and no hint line.

### Characters tab

- **List:** search ("Search names and speaker tags"); chips All, Waiting, Unnamed, No lines, Rejected (owner, 2026-12-04). The Rejected filter lists rejected character proposals; their detail is the proposal with **Restore** in place of the accept buttons.
  - **Waiting for you N:** a character with a proposed speaking style ("Style proposed"), a proposed new character ("New character"), flagged character proposals ("Flagged"), and speaker tags no character holds ("Unnamed"; today's Settings > Speaker names). The subline reads `<English> · N lines`, or `No character holds this tag · N lines` for an unnamed tag.
  - **In this game N:** characters with lines. The row shows the line count and a thin bar scaled to the character with the most lines; the subline is the English name.
  - **No lines in this game N:** characters that speak no line here (for example imported from VNDB).
  - **Footer:** `VNDB v24519` with **Import names again**, or `VNDB not linked`.
- **Character detail (read view):**
  - **Heading:** the Japanese / English pair, with Edit and Delete.
  - **Facts strip:** Family name, Given name, Name box, Gender, Speaker tags (chips), Lines (count), VNDB (link). An empty field reads `none`, muted.
  - **Speaking style.** A waiting change shows below the current text in an ochre block: the added text marked green, sample lines that back it, and Accept, Edit then accept, Reject.
  - **Notes** (left out when empty).
  - **Lines:** up to 5 of the character's lines, then **Show more**. The section is left out when the character has no lines.
  - Sections run the full width of the card, like the glossary detail.
- **Proposed new character:** the heading carries Accept, Edit then accept, Reject in place of Edit and Delete. The detail shows the proposed fields, speaking style and lines like a character.
- **Unnamed speaker tag:**
  - The tag is the heading, labelled "Speaker tag", with an **Edit** button. Below it are a Lines count and its sample lines.
  - Edit opens the character form with Japanese name and Speaker tags set to the tag and the button reading **Add character**. The form also offers "Or add [tag] as a speaker tag of [Choose a character] [Add tag]".
  - Saving moves the tag out of Waiting, adds the character at the top of "In this game", and opens it.
- **Character form** (one form for Edit, Edit then accept, and a new character from a tag):
  - The heading pair updates as the owner types. English is Family name and Given name joined by one space, as the backend builds `name_en`.
  - **Fields,** three per row (two below 1180 px):
    - Japanese name, Family name, Given name;
    - Name box (placeholder: the given name, which the export falls back to), Gender (Not set, male, female, non-binary, ambiguous, both, none), Speaker tags (chips with ×; "Add a tag" input, Enter adds);
    - then Speaking style and Notes at full width.
  - The save button reads **Save**, **Accept** or **Add character**, beside Cancel. VNDB id is not editable (only the import sets it).
- **Empty state** (no characters yet):
  - The detail reads "No characters yet", with a VNDB search (one field, "Title or v id", and **Search VNDB**).
  - Each result shows its title, Japanese title and date, with **Import characters** (primary on the first). It links the project and imports, as `VndbPanel` does today.
  - Under the results: **Add a character by hand**.
  - The list shows every speaker tag as Unnamed under Waiting for you, with `N lines` as the subline. The footer reads `VNDB not linked`.

### Style guide tab

- **Layout:**
  - One card. At 1280 px and wider it has two columns: the guide (up to 76 characters wide) and **History**, which stretches over the remaining width (at least 300 px; 64 px gap) and stays in view while the guide scrolls.
  - Below 1280 px, History moves under the guide, after a thin rule.
- **Top row:** the meter (`8,926 of 10,500 characters`, against `STYLE_GUIDE_CUT`) and **Edit** at the right. No title and no "Base guide" tag.
- **A waiting addition** comes first, in an ochre box:
  - the rule as plain text (`- Ria's にゃ stays "nya" only when she is excited; drop it elsewhere.`);
  - then "Will be added to Project rules. Reference's note: …" with its line links;
  - then **Add to guide**, **Edit, then add**, **Reject**.
  - Add to guide closes the box and puts the rule at the end of the **Project rules** block, creating that block (a "Project rules" title line) at the end of the guide the first time. The new line gets a short green highlight and scrolls into view. The meter, the tab count and History update.
- **The guide is shown as its stored plain text:**
  - The text comes as it is saved: title lines, `- ` lines and the opening "Context: …" line, with line breaks kept.
  - There is no bold, no parsed headings, no bullets, no outline and no per-section buttons.
  - Blank lines separate the blocks.
- **Edit** turns the whole guide into one text box (it grows with the text up to 640 px, then scrolls), with **Save** and **Cancel**. The Edit button hides while editing.
  - Save writes the text and adds a History entry.
  - A save that changes nothing but trailing spaces adds no entry.
- **History**, newest first, drawn as a timeline like the Scripts line History:
  - Each entry has a dot: moss for "you", indigo otherwise. The newest version's dot is filled indigo with an indigo-tint ring.
  - **Title row:** the label (cut with an ellipsis; the full label on hover), then `+N` in moss and `−N` in crimson (lines added and removed), then a chevron.
  - **Date row:** "Dec 2 · you", with **Current** at the right on the newest version and **Restore** on every other entry.
  - Clicking the title row opens the entry's changes:
    - removed lines first, on a crimson tint, with no strikethrough;
    - then added lines, on a moss tint;
    - blank lines are left out.
    - An entry with nothing to compare (the first one) does not open.
  - **A rejected addition** shows as an entry `Rejected "<the rule>"`, by you, at the date it was rejected, among the versions by date (owner, 2026-12-04). It has no `+N −N` and does not open. Its **Restore** brings the addition back to waiting above the guide, and the entry leaves History. It is not a version, so it never reads Current.
  - **Restore** puts back that version's whole text and adds a new entry, "Restored the <date> version", by you, which becomes Current. Nothing is deleted. Restore does not touch translated lines or the waiting addition.
- **Labels** are computed from each version and the one before it:
  - Both texts split into blocks at blank lines.
  - A block's name is its first line, cut at the first `:`. A block has no name when that first line starts with `- ` or is longer than 40 characters.
  - The label for a change:
    - Only blocks removed: "Removed X" when it is one named block, else "Edited the guide".
    - Same blocks, new order: "Reordered sections".
    - More than two blocks changed or added: "Edited N sections".
    - One or two, all named: "Edited X" or "Edited X and Y". Otherwise: "Edited the guide".
  - Exceptions:
    - An addition Reference made reads `Added "<the rule>"`, by Reference.
    - A restore reads "Restored the <date> version".
    - The guide Reference writes for an empty project from the base guide reads "Written from the base guide", by Reference.
  - **Who:** "you" for Edit and Restore; "Reference" for Add to guide (the words are Reference's) and for the guide written from the base; "Assistant" for the assistant's `edit_style_guide` tool.

### Audit tab

- **List:** search ("Search Japanese or English"); chips All, Waiting, Accepted, Declined, Rejected; footer `j` `k` move, `/` search.
  - Groups: **Waiting for you** (terms the audit could not settle, and the ones the judge flagged), **Accepted**, **Declined**, **Rejected**. Empty groups are left out.
  - A row shows the Japanese and, on the subline, the renderings found, joined by ` · `. An accepted row's subline is instead `<English> · automatically` or `· by the judge`.
  - Pills: "Flagged", or "Edited since accepted" on an accepted term whose entry changed since.
- **Waiting term:**
  - The heading is the Japanese. The facts strip shows Lines, Renderings, and Not found (`N lines`, only when some lines hold no rendering).
  - Then the reason it waits ("No rendering has a clear majority.").
  - A flagged term instead shows an ochre band, "Flagged by the judge", with the heading, the strip and the judge's reason.
  - **Renderings:** one row each, with a checkbox, the rendering, `N lines`, and one example line (Japanese above English, the rendering in bold, `#id`). **Show more** opens the rest of the examples in place. A muted "Not found" row (no checkbox) comes last when some lines hold no rendering.
  - **One button that follows the ticks:**
    - One ticked reads **Use as fixed**; two or more read **Keep as flexible**.
    - It is disabled at 0 ticks and at more than 4, and "At most 4." shows past 4.
    - Beside it: **Not a term**.
- **Accepted term:**
  - Heading pair, then a strip with Kind, Accepted (automatically or by the judge) and Lines, then Renderings without checkboxes, then an **Open in Glossary** link.
  - **Roll back** sits at the right of the heading. When the entry was edited since, Roll back is disabled, with "Edited since accepted" beside it.
- **Declined term:** the heading, the strip, the reason ("A common word, not a term."), and Renderings.
- **Rejected term:** the same, with **Restore** at the right of the heading.

### Settings after the merge

- **Project:** Game and raw scripts, Text box and parser. **Translation:** Pipeline and runners, Prompts. **App:** Assistant, Base style guide, Host and access.
- The Assistance group and Translation > Style guide are gone, with their nav counts.
- Old links land on the matching Reference tab:
  - `/settings/glossary` on Glossary;
  - `/settings/characters` on Characters;
  - `/settings/speakers` on Characters with the Unnamed filter;
  - `/settings/style-guide` on Style guide.

### "Scan" becomes "Reference" everywhere the owner reads it

Code ids (`prepare`, `/prepare`, `stage_runners["prepare"]`) stay. Known places:

- `SetupHeader.tsx` (Rescan / Scan) and the empty-state Scan button in `SetupPage.tsx`.
- `PipelineStages.tsx`: the Judge description "… and on Scan proposals".
- `backend/app/overview_usage.py` `SPECIAL`: the usage row label "Scan".
- `backend/app/assistant/tools/run_control.py`: the `start_prepare` tool title "Scan".
- `backend/app/translation/prepare.py`: the log message "The Scan goes on."
- List sublines and History read `· Reference` and `Reference · date`; the style addition reads "Reference's note".
- Any other user-facing "Scan" the builder finds (job names in Logs, tests that assert the text).

## Data the design needs that does not exist yet

1. **Style guide versions.**
   - `Project.style_guide` is one text field with no history, and `Revision` covers lines only.
   - A new table holds every saved version: the text, when it was saved, who saved it (you, Reference or Assistant), and, for a restore, which version it restored.
   - Every write to the guide adds a version when the text changed beyond trailing spaces. Today's writers are:
     - Accept on a style guide proposal (`proposals.py` `_accept_style_guide`);
     - Roll back on one (`_rollback_style_guide`);
     - the project PATCH, which Settings and the assistant's `edit_style_guide` both use (`api/projects.py` `update`, `assistant/tools/setup_names.py`).
   - The list route returns versions newest first, with the label, who, date, and the added and removed lines. The label and the lines are computed from consecutive versions when the list is read (Python `difflib` or the plain line comparison the mockup uses), not stored.
   - Restore is a route that writes the chosen version's text as a new version.
   - The same list carries rejected style additions (from the proposal rows), placed by the date they were rejected, so History can show them with Restore (today's proposal restore route). This needs the reject date on the proposal row when it does not have one.
2. **Project rules placement.**
   - Today a style proposal stores the whole new guide (the current guide plus the new `- ` lines at the end, `prepare_style.py` around line 160) and `based_on`. Accept refuses when the guide changed since. So an accepted rule reads as part of the last block, and any later save strands a waiting addition.
   - The proposal stores only the rule lines. Accept places them at the end of the "Project rules" block of the guide as it is then, adding that block (title line "Project rules") at the end of the guide when it is missing. The `based_on` check goes. "Edit, then add" sends the edited lines.
   - Existing pending style proposals are converted when the database opens: when the text starts with `based_on`, the rest is the rule lines. Any other one is left as it is and accepts as today.
   - Accept refuses when the result would pass `STYLE_GUIDE_CUT`; the page shows the refusal and the addition stays waiting.
3. **Line count per character:** lines whose `character_id` is the character, leaving out orphaned lines. Today only unassigned speaker tags are counted (`backend/app/api/characters.py` `speakers`). It feeds the facts strip, the list bars and the "No lines in this game" group.
4. **Sample lines per character:** lines of that character, 5 at a time. `line_scope.scope_query` filters by `speaker_raw` only, and a character can hold several tags, so this needs a filter by character.
5. **Sample lines per glossary term:** lines whose Japanese holds the term, 5 at a time. Today's `q` search also matches the speaker and the English, so this needs a match on the source only. The English line marks any of the entry's listed forms.
6. **Run step name:** one value in `job.summary` (a JSON column, so no schema change), set when each step starts. It holds the step, the runner and, for judge steps, the count. Today the page shows only `Batch N of M`, which stays frozen through the judge phase. The audit job reports its batch and runner the same way.
7. **Reference tab, filter and selected item in the URL**, so the redirects, the Scripts link and line links can open the right place. Today the tab is component state.

## Behaviour carried over

- **Unsaved edits are guarded.** Settings and Scripts ask before leaving with unsaved changes (`useBlocker` + `UnsavedPrompt`). An open edit on Reference (glossary entry, character form, style guide) gets the same prompt on leaving the page, and on switching tab or selected item.
- A runner never overwrites what the owner edited. Accepting, editing and rolling back keep today's backend rules (owner-edited fields, roll-back protection, `live.state`).
- Audit terms and Run Reference must not overlap, as today.
- The assistant's tools keep working: the backend routes do not move (`tests/assistant/test_rights.py`).

## In-app links to update

- `components/lines/LineCard.tsx`: "Name this speaker in Characters" opens Reference > Characters with that tag selected.
- `components/setup/LiveEntryPanels.tsx` ("Open in Glossary") and `components/setup/ProposalDetail.tsx` ("Open Style guide"): replaced by the merged detail.
- `e2e/smoke.spec.ts` and `e2e/layout.spec.ts` go to `/settings/glossary`. `layout.spec.ts` builds its page list from `SECTION_GROUPS`, so the removed sections drop out, and the Reference tabs (and the Characters empty state) need adding to `PAGES`.

## Mockup limits (do not copy)

- Restore in the mockup adds the History entry but does not change the text. The product puts the old text back.
- The mockup's Settings page has an explanation paragraph and a list of moved links, to show the redirects. The product's Settings has neither.
- The mockup's character detail for an existing character omits Gender when the sample data has none; the product always shows the full facts strip.

## Calls made without the owner (check these)

- **Rescan becomes "Run Reference".**
- **Accept all waiting** accepts what today's Accept all accepts: pending glossary and character proposals. Flagged items, new forms, unnamed tags, the style addition and audit terms stay for the owner.
- **Reject all waiting** rejects what today's Reject remaining rejects: every pending or flagged glossary, character and style guide proposal. Its count is that number; new forms, unnamed tags and audit terms are not touched. (The mockup's count also adds unnamed tags and forms.)
- **The Glossary Rejected filter** lists rejected proposals; their detail is the proposal view with **Restore** in place of the accept buttons, as on Characters and a rejected audit term. The mockup has no rejected glossary or character item.
- **Today's Flagged tab also lists glossary entries the judge flagged.** They become Waiting rows on the entry ("Flagged"), with the judge's reason and Dismiss.
- **Forms the judge added** show in the entry's Forms list as "· added by the judge", with Remove standing in for today's Roll back.
- **Roll back on an accepted style guide proposal goes away.** History's Restore covers it.
- **Edit, then add** opens the waiting rule in a small text box inside the ochre box; adding it writes the edited rule, by you.
- **Two rules in one addition** (Reference may propose up to two lines): the History label reads `Added 2 rules to Project rules`.
- **A Restore entry opens like any other** and shows what it changed. The mockup's Restore entry does not open, because the mock text does not change.
- **Glossary History without a proposal.** A hand-added entry has no History block (the mockup leaves it out when there is no origin). An entry the term audit made ends with "Term audit · date", "Accepted **X**, automatically" (or "by the judge"), with Roll back as on the Audit tab. "Edited since accepted", as pill and filter, applies only to entries with an accepted proposal. Characters have no History, as in the mockup.
- **The 10,500 limit.** The meter turns crimson at or above it. Save is still allowed, as today; Reference already stops proposing additions at the limit.
- **List size.** Each tab loads its whole list once and filters and searches it in the browser (glossaries run to a few hundred rows). Sample lines load 5, then 10 at a time.
- **Who saved a version.** The project PATCH takes an optional source; the assistant's `edit_style_guide` sets it to Assistant, and everything else through that route records you. The route set the assistant uses does not change.
- **The first version of an existing project's guide** is the guide as it stands when the new table is created, dated that day, with no "who", labelled "Saved before History". It does not open.
- **The last-run summary is dropped from the page** (date, proposed and declined counts, terms checked); it stays in Logs.
- **Phones (720 px and below)** follow the Scripts pattern: the list, then the detail with a back link. The mockup has no phone layout.
- **The VNDB import summary keeps today's wording.**

## Left to the builder

- Component split, and how much of the Settings editors (`GlossaryEditor`, `GlossaryForms`, `CharacterEditor`, `SpeakersList`, `VndbPanel`) and Reference parts (`ProposalList`, `ProposalDetail`, `PendingForms`, `FlaggedItems`, `AuditPanel`, `AuditCard`) to reuse.
- The shape of the new queries, the versions table and the URL parameters.
- Splitting the work into parts (the master plan's rule: a part over about 8 tasks is split). A natural split: the server data (versions, counts, samples, run step), then the page frame with Glossary, then Characters, then Style guide and Audit, then Settings and the redirects.
- Layout checks: every new state in Light and Dark at 896 and 1440 px, and at phone width.
