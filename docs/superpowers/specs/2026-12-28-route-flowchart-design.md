# Routes as a flowchart in Reference

Date: 2026-12-28. Status: approved by the owner on a mockup. Changes the page of `2026-12-28-route-review-design.md`, and how "Read first" counts there. No plan file: one part, built in one go.

**Why.** The Routes page listed the routes one below the other. A story branches (Prologue, Common, then four routes), and a list does not show that. "Read first" also had to be ticked for every earlier route, not only for the one right before.

## Decided

- **Routes is the last tab of Reference,** after Audit, without a count: it is story knowledge the owner curates, like the glossary, not a setting. The switch stays in Settings, Pipeline, and its "Routes (n)" link opens the tab. The old address `settings/routes` goes there too.
- **A flowchart from top to bottom.** An arrow runs from each route to those that read it first. Selecting a route marks everything it reads before.
- **"Read first" chains.** A tick brings along what that route reads first itself; those show as ticked and cannot be changed there. Only the nearest ones are saved. A route that would close a circle is not offered.
- **Story order comes from the arrows:** down one branch to its end, then the next. So whole routes have no Up and Down any more; scripts inside a route keep them.
- **Adding a route:** the plus on the selected card adds one after it; the dashed "Add route" card in the first row adds one that depends on nothing.
- **Deleting a route** joins those after it to what it read first.
- **The panel of the selected route** (name, Read first, scripts, Delete) stands right of the chart. Where the tab is narrower than 1,000 px (a window under about 1,250 px with the menu open) it stands below. Under 640 px the chart is a tree with one route a row.

## Added the same day (owner)

The scripts of a route are numbered, are dragged to another place in it, and Up and Down are arrow icons. In the narrow panel the line count stands under the name.

## Not in it

Dragging routes, or a script onto another route, zoom, a library for charts, an own order for branches side by side.
