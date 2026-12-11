# Waiting on you as a header menu (design)

Date: 2026-12-11. Owner approved in chat ("lgtm").

## Why

On the Projects page the "Waiting on you" card listed 21 rows on the owner's 40 projects (one row per reason), so the projects table started below the fold at 1440 px. The table already carries a Triage column and an "All → Waiting on you" filter; the card mostly repeats them.

## What changes

- The card (`components/projects/WaitingCard.tsx`) is removed from the Projects page.
- The page header (`AppHeader`) shows a button left of Theme, on the Projects page only: Lucide `Inbox`, the number of projects waiting, and a small pulsing indigo dot while any project has a run going (running, paused or queued). Accessible name: `Waiting on you, 14 projects` (`1 project`). With nothing waiting the button shows no number and the panel reads "Nothing waiting."
- Clicking opens a panel headed "Waiting on you": one row per project, the title then its links: the run label and start time (`Running 14:02`, `Paused …`, `Queued …`) to Pipeline, `N in Triage` to Triage, `N proposal(s)` to Reference. Order: projects with a run first, then those with Triage lines, then proposals only, each in list order (as before).
- No detail sentences ("lines need you", "Glossary, characters or style guide to review"): labels, data and links only.
- The panel is about 440 px wide under the button and scrolls past 70% of the viewport height; at 720 px and below it spans the screen width under the header.
- Escape, a click outside, or following a link closes it; Escape returns focus to the button. It is a disclosure (button with `aria-expanded` and `aria-controls`, a labelled region), not a `role="menu"`, because a row holds several links.

## Approaches

1. Header button with a panel on the Projects page (picked: smallest change, the page's own data).
2. The same button on every page, in the project rail (not now: project pages do not read the projects list, so it needs its own read).
3. Keep the card but collapse it to a few rows with "Show all" (not picked: still pushes the table down).

## Left to the builder

Exact spacing and colours, following `RowMenu` and the Paper Soft tokens.
