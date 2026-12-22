# Add a name from the Characters tab

Date: 2026-12-22. Owner's request after the kinship work: person rows (names, address forms, nicknames) are edited and deleted on the Characters tab, but a new one can only be added on the Glossary tab (Add term, Category `person`), after which it leaves the Glossary list and lands under its character only if its Japanese matches the character's keys; otherwise it waits under people without a character until Belongs to links it. That is two tabs and up to three steps, and nothing on the character says a row can be added there.

## What happens today

- `CharacterNames` (`components/reference/CharacterNames.tsx`) shows a character's rows in Names, Address and Nicknames groups, each with Edit, Delete and Belongs to. It renders nothing when the character has no rows.
- `POST /glossary` already takes `category: "person"` with `character_id` (`api/glossary.py` `_owner`: the character must exist and must not be a group speaker; only a person row may have one), checks the term is unique (409) and re-checks QC on lines holding the term.
- `EntryEdit` is the Glossary tab's term form (Japanese, English, Category, Kind, Note, Excluded phrases) and takes `entry: null` for a new term.

## Change (frontend only)

1. **One popup for add and edit.** A new `PersonNameDialog` (`components/reference/PersonNameDialog.tsx`) is built like the runner popup (`components/settings/runners/RunnerDialog.tsx`): a dimmed backdrop, a `Card` with `role="dialog"`, `aria-modal` and a labelled heading, a header with a Close (Lucide `X`) button, the fields, and a footer with Cancel and the primary button. Focus stays inside while it is open and returns to the button that opened it; Escape, Close, Cancel or a click on the backdrop closes it, asking "Discard changes?" (Keep editing | Discard) when a field differs from what it opened with. At 720 px and below it fills the screen.
2. **Fields.** Japanese, English, Kind, Note and Excluded phrases, the Glossary form's fields without Category (the row is always `person`). The fields grid moves out of `EntryEdit` into a shared `EntryFields` (with `draftOf` and `exclusionsOf`), which `EntryEdit` keeps using with its Category select and the popup uses without it. Editing a flexible entry also shows its forms (`GlossaryForms`), as `EntryEdit` does.
3. **Add.** The character detail's names section shows an **Add name** button (the row buttons' style) under its groups, also when the character has no rows yet, so the section then holds only the button. It is not shown for a group speaker (`isGroup`), which the server refuses as an owner. It opens the popup headed "New name for <character name_jp>" with empty fields and Kind fixed; the primary button reads **Add name** and calls `createGlossaryEntry(slug, { ...fields, category: "person", character_id: character.id })`.
4. **Edit.** A row's **Edit** opens the same popup headed "Edit <source_term>", filled from the row; the primary button reads **Save** and calls `updateGlossaryEntry(slug, entry.id, { ...fields, category: "person" })`. The inline row editor in `CharacterNames` is removed. Belongs to and Delete stay on the row.
5. **Saving.** While a save runs, the buttons are disabled. A failure shows the existing error toast (a duplicate term reads the server's 409 detail) and the popup stays open with what was typed. On success the popup closes and the tab re-reads; a new row shows in Names, Address or Nicknames by its `name_kind`, as rows do today (月ねえ under Nicknames, 月子さん under Address, 月子 under Names).
6. **Leave guard.** While the popup holds changes it reports dirty through `onDirtyChange`, as the inline editor did, so the tab's leave guard still asks.

The person row of a character-less person (`PersonDetail`, the full detail pane) keeps its inline `EntryEdit`. No server change, no new API.

## Accepted

- The row's group is decided by the server's `name_kind`, not chosen in the form. A term the owner means as a nickname but that reads as an address (a name part plus an honorific) shows under Address.
- A Japanese term that is already in the glossary is refused with the server's message; the owner edits the existing row instead (Glossary tab or the character that holds it).
- Adding a family or given name here does not change the character's own `family_en` or `given_en`; a mismatch shows the existing Mismatch pill and "Update the character too".

## Tests

- `PersonNameDialog.test.tsx`:
  - add mode: heading names the character, no Category field, Add name calls `createGlossaryEntry` with `category: "person"` and the character's id, then closes and calls `onChanged`;
  - edit mode: fields filled from the entry, Save calls `updateGlossaryEntry` with `category: "person"`;
  - a refused save keeps the popup open with the typed text;
  - Escape, Close and the backdrop close at once with no changes, and ask "Discard changes?" with changes (Keep editing keeps the text, Discard closes);
  - a flexible entry in edit mode shows its forms.
- `CharacterNames.test.tsx`: a character with no rows shows Add name and no groups; a group speaker shows no Add name; Add name and a row's Edit open the popup; no inline editor is rendered.
- `EntryEdit.test.tsx`: the Glossary form is unchanged after the `EntryFields` move (Category still listed and saved).
- e2e layout: the popup in add mode on the Characters tab fits at 390, 896 and 1440 px in both themes, full screen at 390 (add to the existing Characters case).

## Field check

After deploy, on `toriko`: open 雪奈 on the Characters tab; Add name 雪ねえ is refused (the entry exists; Belongs to links it instead); Add name ゆきねえ → Yuki-nee saves and shows under Nicknames; its Edit opens the popup filled; Delete removes it. Light and Dark at 896 and 1440 px and on a phone.
