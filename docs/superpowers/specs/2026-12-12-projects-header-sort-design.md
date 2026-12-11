# Projects table: sort by column header

Date: 2026-12-12. Small change, frontend only.

## Intent

The owner wants to sort the Projects table by clicking a column heading, and to click again to switch between ascending and descending. Today the only way to sort is the Sort select in the toolbar, which has four fixed orders and no direction.

## Approaches

- **A. Headers on desktop, select on phone (picked).** Column headings sort the table at 720 px and up; the Sort select is hidden there and kept below 720 px, where the table stacks into cards and its heading row is hidden.
- B. Headers and the select at every width, kept in step: two controls for one thing, and the select cannot show direction.
- C. Headers only, select removed: phones lose sorting.

The owner picked A.

## Design

- **Columns (owner, 2026-12-12):** the Patch column is removed (heading, cell and its phone `Patch:` line). A new Lines column after Progress shows `progress.total` (`toLocaleString('en-GB')`, as the Progress cell does); on a phone it reads `Lines: 5,678`. The table is then Game, Progress, Lines, Triage, Last run and the actions menu. The Progress cell keeps its `X of Y lines` text.
- **Sortable headings:** Game (title), Progress (share of lines done), Lines (`progress.total`, key `lines`), Triage (`progress.needs_you`, new key `triage`) and Last run (last activity, key `recent`). The actions column stays plain.
- **Direction:** a new `dir` of `asc` or `desc`. A heading's first click uses its natural direction: Game ascending (A to Z), the rest descending (largest or newest first). Clicking the sorted heading again flips the direction. Clicking another heading switches to that key with its natural direction.
- **Heading look:** the heading text is a `<button>` that fills the cell. The sorted heading shows a Lucide `ArrowUp` or `ArrowDown` (14 px) after its label. The `<th>` carries `aria-sort` (`ascending` or `descending`) on the sorted column only. No icon on unsorted headings. Hover and focus follow the existing text-button styles; no new colour.
- **URL:** `?sort=<key>&dir=<asc|desc>`, each left out when it equals the default. The default sort is `recent`, and the default `dir` is the current key's natural direction, so `?sort=title` still means A to Z and old links keep working. A `dir` that is not `asc` or `desc` reads as the natural direction. Any sort or direction change goes back to page 1, as other filter changes already do (`useListFilters.set`).
- **Sort function:** `sortProjects(list, key, dir)` compares in ascending order for every key and reverses the sign for `desc`. The sort is stable, so projects that tie keep the order the server sent them in.
- **Phone select:** shown only below 720 px. It lists Last activity, Title, Progress, Lines and Triage. Picking one sets that key and clears `dir`, which then reads as that key's natural direction. It shows no direction.
- The select's "Most lines" option becomes "Lines"; `?sort=lines` keeps working.

## Non-goals

- Showing whether a patch is installed on the Projects page (it is gone with the Patch column).
- Multi-column sort.
- Saving the sort per browser. It stays in the URL only, as it does today.

## Tests

- `projectList.test.ts`: each key in both directions; ties keep the input order.
- `useListFilters.test.tsx`: `dir` is read, validated and left out at its default; a sort change clears the page.
- `ProjectsPage.test.tsx`: clicking a heading sorts the table and sets `aria-sort`; a second click flips the direction; another heading takes its natural direction; the Patch column is gone and Lines shows each project's total.
- e2e `layout.spec.ts` `projects`: headings fit at 896 and 1440 px; at 390 px the select shows and no heading row appears.

## Left to the builder

- Exact padding of the heading button, so heading text lines up with the cell text below it as it does now.
