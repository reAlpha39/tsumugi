# Import from VNDB in a popup

Date: 2026-12-24. The owner approved the layout on a mockup the same day. Frontend only: the search and import routes and what an import writes are unchanged.

Owner's request: "update the ui on import vndb", with the result line it printed: "Added 11, updated 0, linked 0, skipped 0, 0 names left out as ambiguous, 13664 lines now have a character."

## What was wrong

- The result was one sentence of six counts, most of them 0. A repeat import said "0 lines now have a character", because the server counts the lines whose character changed.
- Search showed only on a project with no characters. A project whose speakers were named first could not be linked, and a wrong game could not be changed.
- The button on a linked project, "Import names again", printed its result in the list footer.

## Approaches

| | Layout | Trade-off |
|---|---|---|
| A | Search in the page, result as a line in the list footer | Smallest change; owner: "it still looks bad" |
| B | Popup with cover art | Owner: no images, they are unused |
| C | Cover wall in the page | Same |
| **D** | **Popup, text only, with the result in the same popup** | **Picked.** One flow for a first import, a repeat and a change of game |

## The design

**Characters tab.** The list footer holds the linked game (`VNDB v18867`, a link) or "VNDB not linked", and one button, **Import from VNDB**, with or without characters. When the project read fails, the footer says nothing about the link and keeps the button. The button is disabled while a form is open or an edit is unsaved, as Add character is: a save could write the old values over the import, and the re-read could open another character. With no characters, the detail reads "No characters yet" with **Import from VNDB** and **Add character**.

**Step 1, pick.** One field, "Title or v id"; Enter or its search icon searches. Each result shows a radio button, title, Japanese title when there is one, release date and a link to VNDB; a click anywhere on the row but the link picks it. A single result is picked at once. A linked project opens with its own game found and picked. No result reads "No novel found."

**Step 2, result.** The game, then one figure per count above zero: characters added, characters updated (with the linked ones), lines matched, characters skipped, speakers unnamed. When nothing was added, updated, linked or matched it reads "No changes", whatever was skipped or is unnamed. The only button is **Done**.

Speakers unnamed is read after the import and counted as the list's Unnamed filter counts them; if that read fails, the figure is left out. A failed search or import is a toast, and a failed import keeps the pick.

The popup is `components/reference/VndbImportDialog.tsx` on the shared `FormDialog` (new `noCancel`). The tab holds it, because the re-read after an import unmounts the empty state.
