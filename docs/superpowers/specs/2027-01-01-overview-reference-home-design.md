# Overview and Reference, filled: design

Date: 2027-01-01. The owner shaped both pages and the sidebar on a clickable mockup and approved the look the same day. The
mockup ran on copies of real projects, so it is not in the repo: its code and pictures are in the git-ignored
`.superpowers/overview-reference-mock/` on the owner's Mac. Where a picture and that code differ, the code is newer. Where
the mockup and this document differ, this document wins: the mockup took short cuts with the data.

Names and example figures below are made up. Figures given for "one project" or "two projects" were measured on copies.

## Why

Both pages look empty and do not look like the rest of the app. Overview is a column of cards of very different heights,
with a list of eight files under them. Reference shows what waits, and on most days nothing waits, so most of the page is
blank. Neither shows what the owner opens it for: how far each route is, and what the agents decided and why.

## Goals

- Overview shows how far the game is, by route where the project has routes, down to the script that needs work.
- Reference shows what the agents decided, with the reason for each decision, and what waits for the owner.
- Both fill the window in the frame of the Pipeline page: a main panel at the left, a 340 px column of cards at the right.
- The Reference group in the sidebar can be folded, and stays as the owner left it.

**Not included:** starting, editing or approving anything on Overview; any change to the five pages under Reference, to
Reference's title row and its buttons, or to how a proposal is made, judged or stored; Triage on Reference; the proposal
count of the project list.

**Must never happen:** a route map on a project that has no saved routes (a suggested route is never shown as a fact); a row
that opens another item than the one it names; two different numbers for the same thing on one screen; a page that goes blank
or jumps to another route while a run is live. One ruled exception stays: Triage under "Waiting for you" counts orphaned lines
that have a translation, as the Triage page and the sidebar do; the map and the table leave them out.

## Overview

```
Overview   8,120 of 9,400 lines done
+--------------------------------------------+ +-----------------------+
| Routes        3 scripts not in a route Edit | | Waiting for you       |
|             [ Start     13 ]               | |  Triage           131 |
|             [ ===========  ]               | |  Reference         12 |
|             [ 1,500 lines  ]               | |  Patch      Not built |
|        +----------+-----------+            | +-----------------------+
|   [ Akari  26 ] [ Mio   ] [ Chika 4 ]      | | Last run     Finished |
+--------------------------------------------+ |  Started, Took,       |
| Akari                 42 scripts, 4,400 l. | |  Lines, Tokens        |
| Script v    Progress       Drafted  Triage | +-----------------------+
| akari_01    ====== 85 of 85                | | Usage                 |
| akari_02    ====   74 of 78            4   | |  Total runs, time,    |
| akari_03    ==     12 of 90      70        | |  tokens, cost         |
| ...                                        | |  one row per runner   |
+--------------------------------------------+ +-----------------------+
```

**Title row.** "N of M lines done", added up from the scripts. Done is accepted, approved and edited, as on the Progress card
today.

**Route map**, only when the project has saved routes:

- The flowchart of Reference, Routes: same order, same arrows. Under 560 px of width it is the same list with one route a
  row. It takes at most 55% of the height and scrolls inside.
- A card shows the route's name, its number of lines in Triage when there are any, a thin bar, and its number of lines. Its
  tooltip says "85 of 90 lines done".
- A click picks the route; the routes read before it are outlined, as on Routes.
- The page opens on the route with the most untranslated lines, then the most in Triage, then the first in story order. This
  is worked out once, when the page opens. A later read keeps the picked route, found by its name; if that name is gone, it
  is worked out again.
- "3 scripts not in a route" is a button that shows those scripts in the table. It is not there when there are none.
- "Edit" opens Reference, Routes.

**Scripts table.** The scripts of the picked route, or of the whole game when there are no routes; then the table fills the
panel and is titled "Scripts". A script without lines is left out of the table, the map and every count.

- **Columns:** Script, Progress (a bar and "74 of 78"), Drafted, Triage. A zero is left blank.
- **A line counts once.** A line in Triage counts in Triage and not in Drafted, as on the Progress card today. Done, Drafted,
  Triage and untranslated add up to the script's lines. The mockup counted Triage lines in Drafted too.
- **The bar** has two parts: done, then Drafted and Triage together. The rest is untranslated. The cards of the map use the
  same rule.
- **Sorting** by each heading. In a route it opens in story order, which is what the Script heading sorts by. Without routes,
  and for "not in a route", it opens sorted by Progress, and Script sorts by path. Progress puts the most untranslated first,
  then the most Drafted, then goes by path, because a finished draft leaves nothing untranslated.
- A row opens the script in Scripts.
- **Under 1000 px of width**, where the columns stack, the table is at most 620 px high and scrolls inside.
- **On a phone** Drafted goes away, and the bar stands under the script's name.

**Right column**

| Card | Shows |
|---|---|
| Waiting for you | Triage, Reference, Spot-check and Patch, each only when something waits, with its number ("Not built" or "Out of date" for Patch) and a link. "Nothing is waiting for you." when empty |
| Last run | State, Started, Took, Lines, Tokens. "No runs yet." when empty |
| Usage | Total runs, Total time, Total tokens, Total cost (left out when no runner reported one), then one row per runner: name, cost, stages, tokens. The cost texts stay as today: "$2.19 reported" while some runner reports none, and "subscription" or "not reported" on a row. A cost that would read "$0.00" is left out, on a row and as the total, and so is a total of 0. Fills the rest of the column and scrolls |

**What goes away:** the Progress card with its split into accepted, approved and edited; the Files list; the number of calls
in Usage; the run number and the links to Pipeline and Logs on Last run, which are both in the sidebar.

**Before the data, and when it fails.** The title and the cards' frames stand at once, with the grey bars after half a second.
The main panel is one frame until it is known whether there are routes. A first read that fails shows today's error; a later
one leaves the page as it is. A project without scripts shows "No script files yet." in the table.

## Reference

```
Reference  * Finished  28 Dec 10:20, 4 min      [Audit terms] [Accept 3 waiting] [Run Reference] [...]
+--------------------------------------------+ +-----------------------+
| Decisions  All Glossary Characters ...     | | In use now            |
| Japanese   English     Why                 | |  Glossary, Characters,|
| Waiting for you 12                         | |  Style guide, Routes  |
|  灯守り     lamp keeper  Two renderings... Flagged | +-------------------+
|  星見台     Hoshimidai   All samples...   Proposed | | Last Reference run  Logs |
| Added 28 Dec 2026 10:20                    | |  Runner, Proposed ... |
|  放課後の会  After-school Club  A fixed...   | +-----------------------+
| Added 21 Dec 2026 13:40                    | | Last term audit  Logs |
|  ...                                       | +-----------------------+
|                                            | | Missing details     8 |
+--------------------------------------------+ +-----------------------+
```

The title row stays as it is.

### Decisions

What waits stands on top, then what each run added, the newest run first. A row is one link with the Japanese, the English,
the reason in at most two lines (the whole text in the tooltip), and a pill when it waits.

- **Filter pills:** All, Glossary, Characters, Style guide, Audit. They filter both kinds of group. The first three go by the page
  a row opens; Audit shows everything that came from a term audit.
- **Waiting for you** has today's rows of every kind and today's pills, in today's order, not only three per page. Its number
  is the server's, the same as in the sidebar; with a filter on, that page's own number.
- **Long groups:** a group shows its first 50 rows, then "Show all 312". An audit can leave 1,000 terms waiting.
- **Added** has one group per run: "Added 28 Dec 2026 10:20" for a Reference run, "Added by the term audit 21 Dec 2026 13:40" for
  an audit, with the time the run started. It holds what was accepted, by an agent or by the owner, and is still in use (below).
  Declined and rejected ones stay on their own pages.
- **The English is the one in use now**, not the one first proposed, so a later edit shows.
- Nothing at all reads "No decisions yet.". With a filter on that finds nothing, the same.

**What each row says and opens**

| Kind | Japanese | English | Why | Opens |
|---|---|---|---|---|
| Term, person's name | the term | its English | see below | waiting: Glossary, for a name Characters, that proposal; added: that entry |
| New form, flagged form (waiting only) | the entry's term | the form | the reason stored with it | Glossary, that form |
| Character or speaking style | the name in the game | the English name | flagged: the objection; waiting: the proposed style; added: the style in use now; a character without one: see below | Characters, that proposal or character |
| Family name | the full name | the family name | see below | Characters, that proposal or character |
| Same person | both names | blank | see below | Characters, that proposal or the first of the two |
| Speaker without a character (waiting only) | the name in the game | blank | "18 lines" | Characters, that speaker |
| Audit term | the term | waiting: the renderings found; added: its English | flagged: the objection; waiting: the reason its own page gives (`waitingReason`); added: see below | waiting: Audit, that term; added: that entry |
| Style guide, Context | blank | "Style guide" or "Context" | see below, else the first line of the text | Style guide |

**An added term or audit term opens the page its entry is on now.** An audit can add a person's name, and accepting a family name
turns a term into one later. Glossary does not list those: a link there would open another entry without a word. So the entry's
category of today decides, `person` for Characters and any other for Glossary. Without this rule 12 of the 66 added terms of one
project would open the wrong entry.

**Still in use** means:

- Term, name, audit term: an entry with that exact Japanese text exists.
- Character: one holds the name, as its name or as an alias (an accepted family name moves the old name to the aliases). A
  row that only added a speaking style also needs the character to have one.
- Family name: the character exists and still holds the name. Same person: the same for both. An id can be used again after a
  delete, so the id alone is not enough.
- Style guide, Context: always shown. Their page has the history.

**Why**, in this order:

1. Flagged and still waiting: the objection, which is `judged.gate`, else `judged.reason`, else the text inside "(Flagged by ...:
   ...)" at the end of the note, for the kinds that store no `judged`. When the app's own check overrules the Judge, the reason
   still holds the Judge's sentence, which may be praise.
2. Added by the Judge: `judged.reason`. That is when the note ends in "(Accepted by the judge: ...)". The stored verdict cannot
   tell, because it stays after the owner rolls the term back and accepts it again.
3. Otherwise the agent's own note, cut at the first sentence the app added. Those stand at the end and start with "(Accepted
   automatically:", "(Accepted by", "(Flagged by", "(Answered by", "(Answered with", "(English from character", "(Merged into",
   "(Now the speaking style for", or is "(... answers N of M calls)". Any other bracket is the agent's and stays. With nothing
   left, the text inside the first of the app's brackets shows; a style guide or Context row shows its first rule before that.

A row the Judge flagged and the owner accepted later shows the agent's note, not the objection the owner overruled,
unless the note holds nothing else.

### Right column

In a window too low for the right column, that column scrolls itself and the page does not.

**In use now** is today's card, each label a link to its page.

**Last Reference run** and **Last term audit** keep today's rules and change their look:

- Rows: Started, Runner, Proposed, Judged, Accepted by the Judge, Flagged by the Judge for a Reference run; Started, Runner,
  Terms checked for an audit. A row without a figure, or with 0, is left out. Accepted counts the ones the Judge corrected too.
- **Judged** (how many terms the Judge was asked about) shows only when it differs from Proposed. The Judge also takes terms that
  earlier runs left waiting, so Accepted can be higher than Proposed, and without this row the card would look wrong.
- Only the Judge's tally for terms is shown. Speaking styles have their own tally, which would double the rows.
- Started is left out while the pill beside the title says it. In the same case so is the state. Otherwise a run that did
  not simply finish has a Status row: Running, Paused, Stopping, Stopped, Failed or Finished with errors.
- While a run is live the title loses "Last", Proposed becomes "Proposed so far", and the batch or step has its row. A
  stopped run keeps its batch row. The progress bar goes away, because the row says the same.
- A failure shows its error, or how many batches failed, in crimson. "Not run yet" before the first run.
- Logs stands beside the card's title once the run has ended.

**Missing details** fills the rest of the column: speakers without a gender or a speaking style, the one with the most lines
first. Both go into the prompts.

- **Who counts** is the app's own rule for who gets a speaking style (`wants_style`): at least 20 lines, not a group, and not a
  name made only of marks such as "???". Agents give nobody else a style, so the card could never empty. A name that holds
  ナレーション (narration) is left out too. In two projects the card lists 6 and 22 speakers this way; the mockup, without the
  rule, listed 29 and 138.
- A row shows the English name, else the Japanese, and what is missing: "Gender", "Speaking style" or "Gender, speaking
  style". It opens the character. The number beside the title counts them.
- "Nothing is missing" when there is none, "No characters yet" when the project has no characters.

### Reading

Today's rules stay for what waits (`WaitingForYou.tsx`): read when the page opens, after an action or an assistant change, and
when a count, the status, batch, step or Judge tally of a run changes; not on every poll; nothing for a page with a count of 0;
an older answer that lands last changes nothing.

What was added and Missing details come in one read of their own, at the same moments except a new batch or step, and also when a
figure of "In use now" changes: an audit accepts terms by itself, and a run can name new characters, without a change in any count
of what waits.

Each part shows as soon as it is there, and the old rows stay while it is read again. A part that fails says "Could not load."
in its own place and the others show.

## The sidebar

**Wide.** Reference has an arrow at its right end that folds its five pages away. Folded, the row shows the sum of the five
numbers. Unfolded it shows none, as today, because the pages do.

**Icons only.** There is one Reference icon with the sum, and no boxed icons under it. Its pages open in a small menu beside it:

- **Mouse:** on hover. It closes 200 ms after the pointer leaves both, on Esc and on a click. A click on the icon opens
  Reference.
- **Touch:** the first tap opens the menu and does not leave the page; a tap outside closes it.
- **Keyboard:** the right arrow key opens it and moves into it; Esc closes it and goes back to the icon. Tab past its end
  closes it.
- The menu lists Reference and its five pages with their numbers. It is a flat card with a 1 px rule and no shadow.

**Phone.** The drawer has the same arrow. A tap on it folds or unfolds and leaves the drawer open.

**Folding** is kept per browser, for all projects, and is open at first. Opening one of the five pages does not unfold it. The
state is one key in `localStorage` beside the one for the collapsed sidebar; a browser that refuses storage still folds.

**The current page.** Exactly one visible item of the sidebar's list is marked, for screen readers too. The open menu is a list of
its own and marks the page it shows:

| | On Reference | On one of its pages |
|---|---|---|
| Wide or drawer, unfolded | Reference, `page` | that page, `page` |
| Wide or drawer, folded | Reference, `page` | Reference, `true` |
| Icons only | the icon, `page` | the icon, `true` |
| The open menu | Reference, `page` | that page, `page` |

Two places look for `[aria-current="page"]` today and must find `true` as well: the one that scrolls the list to the current item
(`NavRail.tsx`) and the first focus of the drawer (`NavDrawer.tsx`). The browser tab keeps the name of the page itself, also when
its row is folded away. Pages that are not shown are not in the page at all, so nothing hidden can take the focus or the mark. The
arrow and the icon both say whether their pages are open (`aria-expanded`).

## How it works

**Overview needs one read**, `GET /overview`, so that the map, the table and the title follow a live run together and cannot
differ:

- `files` gets `drafted`, from the counts per segment the route already has. That query asks the Triage rule once per line and
  must stay that way (the server's SQLite, see known limits). The files come sorted by path; the page does the rest.
- `progress` goes. The title adds up `files`: two queries one after the other can give two totals while a run writes, and the
  Triage rule is asked once less per read.
- `routes` are the project's saved routes. A script that no longer exists is skipped, as on Routes.
- **Total runs** counts the jobs Total time is about: every job that has started, except an extraction and the standing Assistant
  job. A live run counts at once and adds its time when it ends, as today. Today's number is Pipeline runs only, beside a time,
  tokens and a cost of everything. Tokens and cost keep the Assistant's own row, which has no runs.
- **Reference under Waiting for you** becomes the sum of the sidebar's numbers (`reference_waiting`). Today it leaves out new
  forms and unnamed speakers, and the folded sidebar would show another number on the same screen.
- **The sidebar follows:** Overview polls every 5 s while a Pipeline run is live, and the sidebar does not. When a number under
  "Waiting for you" changes, Overview asks the shell to read the project again, as Reference does. During a Reference run or an
  audit Overview does not poll, as today; then neither of the two moves.

**Reference gets one new read**, `GET /reference/home`: the accepted rows, grouped by run and ready to show (kind of run, start, and
for each row its page, item, Japanese, English and why), and the rows of Missing details. The server builds them because only it
knows the run of a proposal (`Proposal.job_id`, not sent today), what the glossary and the characters hold now, and who should
have a speaking style. Today's `/proposals` would need one request per kind, sends sample lines nobody shows here, and the list
of runs is cut at a limit, so an old run would lose its rows.

**Waiting rows** stay in `waitingRows.ts`, which gets the `why` of each kind.

**Reused, not copied:** the layout of the flowchart gets its card size as a parameter and can leave out the place for the "Add
route" card (the mockup's copy differs only in three numbers); `SortHeading` in a real table; the run figures of `RunCards`;
`PageHead` for both titles. One card component serves the right columns of both pages.

**Removed with what they drew:** Overview's five cards, and on Reference `HomeCard`, `InUseCard` and `WaitingForYou` as far as
nothing else uses them. The first of the two pages to be merged brings the shared card.

**Small windows.** Under 1000 px of window width the two columns stack and the page scrolls: on Overview the map, the table and
the right column; on Reference Decisions in a box of 620 px, then the right column.

## Approaches

**The look.** *Picked:* the Pipeline page's frame, built only from parts the app has. *Rejected by the owner:* two rounds of
pages with a look of their own, which did not fit the rest.

**Overview's main panel.** *Picked:* the route map with the scripts of one route, and only the scripts when there are no
routes. *Instead of:* only a longer list of files, which hides the order of the story; or a map of suggested routes, which
shows a guess as a fact.

**Reference's main panel.** *Picked:* every decision with its reason. *Instead of:* only what waits, which is empty on most
days and is why the page looks bare.

**The last card on Reference.** *Picked:* Missing details. *Rejected by the owner:* terms in Triage, which cannot be worked on
from Reference, and the style guide, which repeats its own page.

**The icons-only sidebar.** *Picked:* a menu beside the icon, as large navigation libraries do. *Rejected by the owner:* an
arrow and boxed icons in the narrow bar.

**The data of the decisions.** *Picked:* one new read that the server builds. *Instead of:* the existing reads joined in the
browser, as the mockup did: five requests, and runs matched by time.

## My calls, to check

1. Missing details lists only speakers with at least 20 lines who are not a group, 6 and 22 instead of 29 and 138.
2. A "Judged" row explains why the Judge can accept more than the run proposed.
3. A flagged speaking style shows the objection, not the style.
4. A line in Triage no longer counts in Drafted as well. In the mockup the same lines stood in both columns.
5. Total runs also counts old single-stage runs, which Logs does not list, because their time and tokens are in the totals. On
   one project that is 58 where the mockup said 57.
6. Overview's Reference number becomes the sidebar's.
7. A fifth filter pill, Audit, and a group for each term audit: audits wait and decide too.
8. A term accepted after the Judge flagged it shows the agent's note.
9. A term that was deleted or got another Japanese text leaves "Added".
10. The run cards get a Status row when a run did not simply finish. In the mockup a stopped audit looked like a finished one.
11. A group shows 50 rows before "Show all".

Reviewed by Opus on 2027-01-01, before the owner's approval: 23 findings, all worked in.

## Order, tests and docs

Three parts, each merged on its own: **the sidebar**, **Overview**, **Reference**. They can go in any order.

**Tests, new**

- Sidebar: folding and its memory, also when storage throws; the sum; the mark in each cell of the table above; the menu by
  mouse, touch and keyboard; the drawer stays open.
- Overview, server: the four figures of a script add up; `routes`; runs with an extraction, the Assistant, a single-stage run and
  a live run; the Reference number.
- Overview, page: with and without routes; the route it opens on; a live read keeps the picked route, also when routes were
  renamed; not in a route; every sort, with nothing untranslated too; a script without lines; no scripts; a changed number makes the
  sidebar read again; loading and failing.
- Reference, server: each kind of row with its item; an added term and an added audit term that are a person's name now; the three
  cases of Why, with a gate beside an approving reason, a term accepted again after a roll back, and each sentence the app adds;
  English and style edited since; each case of "still in use", with a name that became an alias; declined and rejected left out;
  Missing details at 19 and 20 lines, for a group, for marks and for narration.
- Reference, page: the filters and the numbers; each kind of waiting row, and a flagged one without `judged`; an audit that adds a
  term while no waiting count changes; a group of 50 and of 51; the run cards in each state;
  Missing details with some, with none and without characters; what is read again when; one part failing; an older answer that
  lands last.

**Tests, changed:** the sidebar's order and counts (`NavRail.test.tsx`), `test_run_time_and_runs`,
`test_overview_has_the_documented_shape`, `test_file_rows_put_triage_files_first_then_path_order`, the segment tests of
`test_overview.py`, `OverviewPage.test.tsx`, `firstRead.test.tsx`, the tests of the removed cards, and in `e2e/layout.spec.ts`
the page's title while it waits (`[aria-busy="true"] > .text-page`), the counts beside the icons at 896 px, "4 more in Audit",
the Japanese column of 160 px and the sidebar at 1280 x 600. The sweep of every page already opens both; it gets Overview with routes.

**Looked at** in Light and Dark at 1440 x 900, 1366 x 768 and 896 px and on a phone, with real projects: one with routes, one
without, one fresh. Loading time of both pages on the Windows server, during a run too.

**Docs:** in `docs/architecture.md` "Frontend" (Overview) and "Reference pages". In `docs/known-limits.md` the O1 entry (it names the
Progress card, the Files list and the orphaned lines), the one about the Files card that moves, and the ones about "N more in ..."
and a group that could not load; and a new one: a narrator is known by the name ナレーション only, so one with another name is listed
in Missing details. This document replaces the sections Progress, Usage, Waiting for you, Last run and Files of
`2026-10-31-project-overview-design.md`, and in
`2026-12-31-reference-pages-design.md` the cards of the Reference page, "always visible", "Reference shows no count" (now only
unfolded) and the boxed icons.

## Left to the builder

File names and the split into components; how the wide and the narrow sidebar are told apart, as long as it follows the same
rule as the `wide` variant; how the table stacks on a phone; the exact heights in which the cards start to scroll.
