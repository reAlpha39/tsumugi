# Add and edit a name in a popup on the Characters tab

Date: 2026-12-22. Reviewed by opus the same day; its findings are folded in.

Owner's request after the kinship work. A character's person rows (names, address forms, nicknames) are edited and deleted on the Characters tab, but a new one can only be added on the Glossary tab (Add term, Category `person`). It then leaves the Glossary list and lands under a character only if its Japanese matches that character by name or shortened name; otherwise it waits under People without a character until Belongs to links it. That is two tabs and up to three steps, and nothing on the character says a row can be added there.

## What happens today

- `CharacterNames` shows a character's rows in Names, Address and Nicknames groups, each with Edit (inline, `EntryEdit`), Delete and Belongs to. It renders nothing when the character has no rows.
- `POST /glossary` takes `category: "person"` with an optional `character_id`, refuses a duplicate term (409) and a group speaker (422), and re-checks QC on lines holding the term. `PATCH` without `character_id` keeps the link; `null` removes it.
- A row with no link is owned by every character its Japanese matches, so 常坂 is shared by the whole family. A link makes the linked character the only owner.

## Change (frontend only)

1. **Shared popup shell.** The popup mechanics of `RunnerDialog` move to `components/common/FormDialog.tsx`: backdrop, `Card` with `role="dialog"` and `aria-modal`, heading (id from `useId`), Close, footer with Cancel and the save button, the "Discard changes?" question, focus on open and back to the opener, the Tab trap, Escape (left alone during IME composition and under the leave prompt), and dirty reporting. `RunnerDialog` moves onto it with its Remove question unchanged, and its tests pass unedited.
2. **One popup for add and edit.** `PersonNameDialog` uses the shell. Escape, Close, Cancel or the backdrop closes it, asking "Discard changes?" when it is dirty. At 720 px and below it fills the screen.
3. **Fields.** The Glossary form's fields (Japanese, English, Category, Kind, Note, Excluded phrases) move from `EntryEdit` into a shared `EntryFields`. Add leaves Category out: the row is a `person`. Edit keeps it, because it is the only in-place way to stop a wrongly tagged row being a person. Kind defaults to `fixed` and can be changed. The save button is disabled until Japanese and English are non-blank.
4. **Add.** An **Add name** button sits under the character's groups, also when there are none. It is not shown for a group speaker. Heading "New name for <name_jp>", save button **Add name**.
5. **Edit.** A row's **Edit** opens the popup filled from the row. Heading "Edit <source_term>", save button **Save**. The inline editor in `CharacterNames` goes away. Belongs to and Delete stay on the row.
6. **Linking only when needed.** Add creates the row without `character_id`, so a surname stays shared with the family. If the reply is a `person` row whose `owner_ids` lacks this character, a second call links it (`{ character_id }`). Edit does the same, so 一登 changed to いっくん stays with 一登. If the second call fails, the row is already saved: the popup closes and a toast says "Saved, but the name could not be linked to <name_jp>."; the row waits under People without a character.
7. **Saving.** Buttons are disabled while a save runs. A refused save shows the error toast and the popup stays open with what was typed. On success it closes and the tab re-reads; the row shows in the group its `name_kind` says.
8. **Forms of a flexible row.** Edit shows `GlossaryForms` when the saved row is flexible. Its buttons save at once, as on the Glossary tab, and Discard does not undo them. Unsaved text in it counts as dirty, and Save is disabled until it is saved or cleared. After a change from fixed to flexible, the forms show once the row is saved and opened again.
9. **Re-reads.** While the popup is open the tab keeps the row it shows, so a new waiting row or a settled proposal during a run does not swap the character and close the popup. A re-read never resets the draft, and a row deleted meanwhile leaves the popup open (Save then shows the server's message).
10. **Leave guard.** The popup reports dirty through `onDirtyChange`, as the inline editor did.

A person with no character (`PersonDetail`) keeps its inline `EntryEdit`. No server change, no new API.

## Accepted

- The group is decided by the server's `name_kind` over every character: a name part plus an honorific shows under Address, whatever the owner meant.
- A term already in the glossary is refused with the server's message; the existing row is edited instead.
- Adding a name that belongs to another character (二乃 on 一登) moves it: the row is linked to the character it was added on.
- An edit to a shared row changes it for every owner. The row carries the Shared pill; the popup does not repeat it.
- Adding a name does not change the character's own English. Mismatch shows only when the character has English for that part, and "Update the character too" only for a family or given part.
- Close stays enabled while a glossary form saves.
- When a save moves the row to another group, keyboard focus is lost after the re-read.

## Tests

- `FormDialog.test.tsx`: focus on open and back, the Tab trap, Escape clean, dirty and during IME composition, backdrop, busy. `RunnerDialog.test.tsx` passes unedited.
- `PersonNameDialog.test.tsx`: exact create and update bodies (no `character_id`), the link call only when needed, its failure, a refused save, blank fields, Category in edit only, unsaved form text.
- `CharacterNames`, `CharacterDetail` and `CharactersTab` tests: the button, the popup from both openers, dirty reaching the tab, and the popup surviving a re-read that brings a new waiting row.
- e2e layout: add, and edit of a flexible row, at 390, 896 and 1440 px in both themes.

## Field check

After deploy, on `toriko`, on 雪奈: Add name ゆきねえ → Yuki-nee saves and shows under Nicknames (under Address if some character has the key ゆき); its Edit opens filled; Delete removes it. Add name for the existing 雪ねえ is refused with the popup still open. On `dc5`, add a surname two characters hold and see it Shared on both, then delete it. Light and Dark at 896 and 1440 px and on a phone.
