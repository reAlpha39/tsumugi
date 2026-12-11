# Projects list in pages

Short design, 2026-12-11.

## Intent

The Projects home page (`/`) lists all 40 projects in one table, which is too long to scroll. The owner wants it split into pages, in the browser. Load time is not the goal: `GET /api/projects` stays one read of every project.

## Goals

- The table shows one page of the searched, filtered and sorted list.
- A page-size choice of 10, 25, 50 or 100.
- Previous and Next.

## Non-goals

- Server-side paging. Search, the status tabs and their counts, the engine filter and the sort keep working over every project, in the browser, as today.
- Page-number buttons (40 projects is two pages at 25).

## Approaches

- **Pages with Previous / Next and a page-size choice (picked by the owner).** Shortest list on screen, keeps the place across Back and reload.
- "Show 20 more" at the bottom: rejected, each click makes the list long again.
- Server-side paging: rejected by the owner; it would not speed the page, because the status counts still need every project opened.

## Design

- The footer bar that now reads `40 projects` (or `Showing N of 40 projects` when filtered) becomes:

  ```
  1–25 of 40 projects        Rows [25 v]   [Previous] [Next]
  ```

  When filtered, the count is of the filtered list: `1–10 of 12 projects`. An empty result keeps today's "No project matches" line, with no range and no buttons.
- Page sizes 10, 25, 50, 100. Default 25.
- The page lives in the address as `?page=2`, next to `q`, `status`, `engine` and `sort` (left out when it is 1). Changing the search, a status tab, the engine, the sort or the page size goes back to page 1. A page past the end (a deleted project, a narrower filter, a hand-typed number) shows the last page; a page that is not a positive whole number shows page 1.
- Previous is disabled on page 1, Next on the last page. When everything fits on one page both stay, disabled.

## Calls I made (the owner can overrule)

- Default page size 25.
- The page size is remembered per browser (`localStorage` `tsumugi.projects.pageSize`), not put in the address: it is a preference, not a place in the list. An unknown stored value falls back to 25.
- The Waiting card above the table is not paged.
- No explainer text, per the owner's UI rule: labels, data and actions only.

## Left to the builder

- The control for the page size (a native `<select>` labelled "Rows" fits the toolbar's controls).
- Phone layout of the footer (it may wrap to two lines at 720 px and below; no sideways scroll).
- Add the paged footer to the e2e layout sweep for `/` if the sweep does not already cover it.
