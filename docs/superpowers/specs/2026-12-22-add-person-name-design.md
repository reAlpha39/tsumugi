# Add a name from the Characters tab

Date: 2026-12-22. Owner's request after the kinship work: person rows (names, address forms, nicknames) are edited and deleted on the Characters tab, but a new one can only be added on the Glossary tab (Add term, Category `person`), after which it leaves the Glossary list and lands under its character only if its Japanese matches the character's keys; otherwise it waits under people without a character until Belongs to links it. That is two tabs and up to three steps, and nothing on the character says a row can be added there.

## What happens today

- `CharacterNames` (`components/reference/CharacterNames.tsx`) shows a character's rows in Names, Address and Nicknames groups, each with Edit, Delete and Belongs to. It renders nothing when the character has no rows.
- `POST /glossary` already takes `category: "person"` with `character_id` (`api/glossary.py` `_owner`: the character must exist and must not be a group speaker; only a person row may have one), checks the term is unique (409) and re-checks QC on lines holding the term.
- `EntryEdit` is the Glossary tab's term form (Japanese, English, Category, Kind, Note, Excluded phrases) and takes `entry: null` for a new term.

## Change (frontend only)

1. **Add name button.** The character detail's names section shows an **Add name** button (the section's existing small button style) under its groups, also when the character has no rows yet, so the section then holds only the button. It is not shown for a group speaker (`isGroup`), which the server refuses as an owner.
2. **The form.** Add name opens `EntryEdit` with `entry: null` in place of the button, without the Category field: `EntryEdit` gets an optional `category` prop that fixes the draft's category and hides the select. The form is otherwise the Glossary form (Japanese, English, Kind, Note, Excluded phrases; Save and Cancel).
3. **Save.** `createGlossaryEntry(slug, { ...body, category: "person", character_id: character.id })` through the section's `run`, so a failure shows the existing error toast (a duplicate term reads the server's 409 detail) and the form stays open with what was typed. On success the form closes and the tab re-reads; the new row shows in Names, Address or Nicknames by its `name_kind`, as rows do today (月ねえ under Nicknames, 月子さん under Address, 月子 under Names).
4. **One draft at a time.** While a row is being edited, Add name is disabled; while the add form is open, the rows' Edit buttons are disabled (the same `editLocked` rule rows use for each other). The open form counts as unsaved for the tab's leave guard (`onDirtyChange`), as an open row edit does.

No server change, no new API.

## Accepted

- The row's group is decided by the server's `name_kind`, not chosen in the form. A term the owner means as a nickname but that reads as an address (a name part plus an honorific) shows under Address.
- A Japanese term that is already in the glossary is refused with the server's message; the owner edits the existing row instead (Glossary tab or the character that holds it).
- Adding a family or given name here does not change the character's own `family_en` or `given_en`; a mismatch shows the existing Mismatch pill and "Update the character too".

## Tests

- `CharacterNames.test.tsx`:
  - a character with no rows shows Add name and no groups;
  - Add name opens the form with no Category field; Save calls `createGlossaryEntry` with `category: "person"` and the character's id, then closes the form and calls `onChanged`;
  - a refused save leaves the form open with the typed text;
  - Add name is disabled while a row is in Edit, and row Edit buttons are disabled while the add form is open;
  - a group speaker shows no Add name.
- `EntryEdit.test.tsx`: with `category` set, the Category select is not rendered and the saved body carries that category.
- e2e layout: the Characters detail with the add form open fits at 390, 896 and 1440 px in both themes (add the state to the existing Characters case).

## Field check

After deploy, on `toriko`: open 雪奈 on the Characters tab; Add name 雪ねえ is refused (the entry exists; Belongs to links it instead); Add name ゆきねえ → Yuki-nee saves and shows under Nicknames; Delete removes it. Light and Dark at 896 and 1440 px and on a phone.
