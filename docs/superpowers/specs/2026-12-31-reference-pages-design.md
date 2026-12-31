# Reference as pages in the sidebar: design

Date: 2026-12-31. The owner shaped the look step by step on a mockup: `assets/2026-12-31-reference-pages-mock.html`
(open it in a browser; the dark bar switches the state, the sidebar and the theme). Reviewed by Opus and approved by the owner
the same day.
All names and figures here and in the mockup are made up.

## Why

Reference holds five tabs: Glossary, Characters, Style guide, Audit and Routes. They are five places to work, but the
sidebar shows one item with one count, so it takes two steps to reach any of them and the count does not say where the
work is. Nothing gives an overview either: Reference opens on Glossary.

## Goals

- Reach each of the five in one click, with its own count in the sidebar.
- Reference itself becomes a page that shows what waits, how the last runs went and what is in use.
- Every page shows when a run is working on it.

**Not included:** any change to how an entry is reviewed, edited or stored; new addresses; keeping the Why and Proof of
a link after Save (part 2, at the end); the proposal counts of Overview and the project list, which leave out unnamed
speakers and new forms, so they can be lower than the sidebar's, as today.

**Must never happen:** unsaved edits are lost by a click in the sidebar (ticked renderings on Audit still are, as on a
tab click today); an old link or bookmark opens the wrong page (except the bare Reference address, which changes on
purpose); the sidebar and a Reference page show different counts.

## The sidebar

```
Reference
   Glossary        4
   Characters      2
   Style guide
   Audit           7
   Routes
```

- The five items are always visible, indented under Reference, each with an icon and its own count. Routes never has
  one.
- **Reference shows no count**, because its items do.
- The tab row goes away at every size.
- **Icons only:** the five icons stand in a thin outlined box under the Reference icon, with their counts and tooltips.
- **Phone:** the same indented list in the drawer.
- Exactly one item is marked as current, for screen readers too. All six share one path, so the mark is worked out from
  the address (see Addresses).
- The five items make the list about 150 px longer, so on a laptop it will often scroll. The current item is brought
  into view. The run card, Usage, Settings and what is under them stay in place.

## The Reference page

The title with a status pill, the actions, and four cards. The waiting card is on the left and the other three are on
the right; on a narrow window and on a phone they stack, waiting first.

**Actions**, which leave the five pages: Audit terms, Accept waiting, Run Reference and the ⋯ menu. During a run Stop
stands in the place of Run Reference, and during an audit in the place of Audit terms, as today. Starting an audit now
stays on this page, which shows its progress; today it jumps to Audit.

**Accept all waiting** never took everything: it leaves names, flagged entries, new forms, audit terms and the style
guide alone. Next to a list of everything that waits, its name would be wrong, so it says how many it takes: "Accept 3
waiting". With nothing to take it is off, with today's name and tooltip.

**Cards**

| Card | Shows |
|---|---|
| Waiting for you | What waits, grouped by page, with the count of each group (rows below). Three rows of a group, then "4 more in Audit"; a group of four shows all four. "Nothing is waiting for you." when empty |
| Last Reference run | Runner, how many proposals it made, a link to Logs. While an audit has the pill at the top, also this run's own status and time. During a run: a bar, the batch or step, the runner, proposed so far |
| Last term audit | Status, start and duration, runner, terms checked (left out when it stopped or failed, which records none), a link to Logs. During an audit: a bar, the batch, the runner |
| In use now | Glossary entries, characters (and how many were named automatically), length of the style guide against its limit, routes and their scripts |

**Waiting rows.** A click opens that exact item; the pill is the one its own page shows.

| Waits | First text | Second text | Pill |
|---|---|---|---|
| Glossary proposal, new form, flagged form, person's name | the Japanese | the English | Proposed, New form or Flagged |
| Character proposal, family name | the name in the game | the English name | New character, Style proposed, Family name or Flagged |
| Same person | the names | number of lines | Same person or Flagged |
| Speaker without a character | the name in the game | number of lines | Unnamed |
| Audit term | the Japanese | the most used rendering and how many others | Flagged, or none |
| Style guide or Context proposal | "Style guide" or "Context" | its first line, cut to fit | Proposed or Flagged |

The last kind opens the Style guide page itself, which has no items to point at.

- **A run card before the first run** says "Not run yet" and has no other rows.
- **Failed** shows the error, and **finished with errors** how many batches failed, in crimson above the Logs link. That
  is where the line under the title goes, which disappears.
- **In use now** counts what the pages list: all characters, also those without lines, and no people's names among the
  glossary entries, because the Glossary page leaves them out.

## Status pills

The dot and word of the Pipeline page, then the time. A live one reads "1 min 32 s, started 14:05". An ended one starts
with the day, as on Overview: "28 Dec 10:20, 4 min 40 s".

| Page | Pill |
|---|---|
| Reference | Always. "Auditing" during an audit, else the state of the last Reference run: Not run yet, Running, Paused, Stopping, Stopped, Failed, Finished with errors, Finished. A finished audit shows its state only in its own card |
| Glossary | "Running" during a Reference run, "Auditing" during an audit, which adds entries by itself |
| Characters, Style guide | "Running", only during a Reference run |
| Audit | "Auditing", only during an audit |
| Routes | "Linking", only while Link routes works |

- A click on Running or Auditing opens Reference, where Stop is. Linking is not a link, because leaving Routes stops it.
- A job that waits to start reads Running, without a time. Stopping lasts until the server has written the end time.

## Routes

- **Group scripts and Link routes** move onto the bar of the flowchart card, beside "Not in a route". **Discard and
  Save** stand alone at the top right of the page and are greyed out until something changed.
- **Stop** takes the exact place of Link routes while it works. That bar must stay usable then: today the whole card is
  locked during a check, and Stop would be locked with it. The two are one button that changes its label, so the
  keyboard focus stays on it at the start, at Stop and when the check ends by itself. For the same reason Group scripts
  and Save must not lock the bar either; its buttons are only marked as off.
- **The time** in the pill replaces "Answers: 3".
- **The result** stands beside the title when the check ends, in the place of the pill: "1 link added: Epilogue. Not
  proven: Chikage after Mio", or "Nothing missing". The word "link" is new, because beside the title "1 added" does not
  say what. A long text wraps. It stays until Save, Discard, Group scripts or the next check. This also mends a fault of
  today: after a Save, a check that finds nothing says nothing.
- **After Save** the result, Why and Proof go away, as today. The link stays.
- **While the routes load** the title is already there; the rest of the row fills in.

## Addresses

Nothing that works today may break, so the addresses stay:

| Address | Opens |
|---|---|
| `/reference` | the new Reference page (was Glossary) |
| `/reference?tab=glossary`, and the other four | that page |
| `/reference?item=...` or `?filter=...` without `tab` | Glossary, as today |
| an unknown `tab` | the new Reference page (was Glossary) |

One function reads the address for the sidebar, the phone drawer, the browser tab and the page.

Links that mean Glossary get `tab=glossary`: "Open in Glossary" in Triage and on Audit, and the old Settings address.
Links that mean "there are proposals" keep `/reference` and now land on the page that lists them. The browser tab shows
the page's own name.

Glossary itself now always writes `tab=glossary`. Today it leaves it out, so closing an entry or clearing a filter would
land on the new Reference page.

## How it works

- **One page component** keeps the state, the 2-second poll during a run and the question about unsaved edits, as today.
  That question already covers a change of only `?tab=`, so it covers the sidebar. A test must pin this.
- **Fresh counts:** a move between the six pages and a Save on Routes re-read the Reference state and the project.
  Without this the sidebar would keep old counts, because the path does not change.
- **The poll goes on after Stop** until the job has its end time. Today it ends at once.
- **The pill and its time** are now private to the Pipeline header and become shared. The run-by-route design changes
  the same file, so the part built second starts from the first.
- **Counts:** the project answer gives one count per page instead of one sum (`reference_waiting`), from the function
  the pages already use, so the two cannot differ.
- **Waiting rows** use the row builders of the pages and today's routes, not the pages' whole loaders: only waiting
  audit terms are read, no style guide history, nothing twice, and nothing for a group with a count of 0. The full audit
  list once kept this page blank for 4 to 13 seconds. Each group shows as soon as it arrives.
- **They load** when the page opens, after an action or an assistant change, and when a count, the batch, the step or
  the status of a run changes. Not on every poll. Counts alone are not enough: the Judge can flag a waiting row without
  changing one.
- **In use now** comes with the Reference state. Overview's **Last run** card drops its Reference figures, which say the
  same; its waiting card keeps its link.
- **Link routes' start time** is noted in the browser at the click.

## Approaches

**Where the pages live**

- **A. Sidebar items over today's `?tab=` addresses (picked).** Old links, bookmarks and most tests keep working, and
  one component keeps the poll and the unsaved-edits question.
- **B. A path for each page (`/p/<slug>/glossary`).** Cleaner addresses, but every link and almost 150 lines of tests
  change, the old ones need redirects, and the shared state must move up. Nothing the owner sees gets better.

**When the items show**

- **A. Always (picked).** One click from anywhere, and the list never moves.
- **B. Only inside Reference.** A shorter list, but Scripts, Patch and Logs jump 150 px down when Reference opens, and
  the counts are hidden everywhere else.

**What Reference opens**

- **A. Its own page (picked by the owner).** Without one, the item had nothing to show.
- **B. A heading that is not a link.** Leaves the run buttons without a home.

## My calls, approved with the design

1. "Accept all waiting" becomes "Accept 3 waiting".
2. Starting an audit stays on Reference instead of jumping to Audit.
3. Overview loses its Reference figures.
4. The Running and Auditing pills open Reference.
5. Glossary shows "Auditing" too, because an audit adds entries to it.

## Tests and docs

- **New:** the current item for each address; an old `?item=` link stays on Glossary when the entry is closed or the
  filter cleared; a sidebar click with unsaved edits asks first; leaving Routes stops the check; Stop can be pressed
  during a check and the focus stays; a check that finds nothing after a Save says so; a move between two pages re-reads
  the counts; Stopping becomes Stopped; each card in each state; each kind of waiting row; a group of three, four and
  seven rows; counts per page in the project answer.
- **Changed:** the tab-row, sidebar and Overview tests, and the four tests of `reference_waiting`. `PAGES` in
  `e2e/layout.spec.ts` gets `?tab=glossary`, and `/reference` now checks the new page. `e2e/smoke.spec.ts` expects the
  old Settings address to end on a Glossary tab.
- **Looked at** in Light and Dark at 896 and 1440 px, icons only, and as a phone.
- **Docs:** the screen names in AGENTS.md, the frontend part of `docs/architecture.md`, and the limit about a toast
  covering a Reference tab (it stays true for the Settings menu). "Tab" becomes "page" in the Link routes text of
  Settings and in the assistant's texts.

## Part 2, next

Why and Proof stay with a saved link until the link or its route is removed, so a wrong link can be judged weeks later.
It changes what the server stores and gets its own short design. Links saved before it will show no Why.