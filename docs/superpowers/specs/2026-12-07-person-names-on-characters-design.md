# Person names on Characters

Date: 2026-12-07. Status: design, approved in conversation; builder check pending.

## Why

On `dc5t4lm` the Reference Glossary tab holds 49 person names among its 83 entries (灯莉, 瑞花, 可子, 常坂, 一登くん, いっくん, 常坂一登, ...), mixed with places, items and concepts, and the same person's name is also on their character. The owner wants the Glossary for non-name terms and Characters for people: a person's names, address forms and nicknames are seen and edited on that person, in one place.

The owner also asked that translation quality be no worse. Two independent reviews (2026-12-07) found that moving names out of the glossary data, or generating name lines into prompts with a softer QC rule, would weaken or disturb the checks names get today (QC glossary rule, Fluency guard, judge questions, term notes, flexible forms, speaker naming's glossary lookup). So this design changes where names are shown and edited, not how the pipeline reads them.

## Goals

- The Glossary tab lists only non-person terms; each person's name rows show and are edited under that person on the Characters tab.
- One edit fixes a wrong reading everywhere: changing a character's Family or Given English updates its name rows in the same save.
- A nickname can be moved to the right character, or to a new one.
- New projects: the Reference run puts names under people from the start, keeps shared surnames, and learns a family name from a full name in the text.
- No change to what any pipeline stage sees or checks.

## Non-goals

- No change to prompts, QC, the Fluency guard, Auto-fix, the judge or export.
- No new soft QC rule for names, no generated name rows.
- No family-name-only characters (a later VNDB import would duplicate them).
- No automatic move of existing rows into characters' own fields.
- The speaker-naming wrong-guess problem (a tag guessed "Kazuto" with nothing to check against in a new project, and `is_description` hiding auto-named given names) is a separate later fix.

## Anti-goals

- Any measurable change in pipeline output from part 1. Part 1 must leave every stage's prompt byte-identical.
- A character and its name rows disagreeing with no visible sign.

## Approaches considered

1. **Names only on characters, name lines generated into the glossary block, soft QC for names.** Rejected after review: QC has no non-blocking warning (any issue makes `qc_status` not clean, which drives Auto-fix, Escalate, Triage, acceptance and Re-check QC); Fluency reads glossary rows itself and matches on English, so generated lines would not reach it; generated lines have no entry id, so judge questions, term notes and flexible forms would be lost for names; `is_description` cannot tell real names from descriptions.
2. **Names in the `{{characters}}` block with a nickname list on the character** (outside reviewer's alternative). Rejected: names lose today's QC and judge checks, and the prompts change.
3. **Link only (`glossary_entry.character_id` on every name row).** Workable, but every row needs a character picked, shared surnames need a workaround, and the link must be kept in sync.
4. **Chosen: a `person` category, with an optional link.** Name rows stay glossary rows (so every check keeps running on them) and get category `person`; the Characters tab groups them by matching their term against each character's name parts, and an optional `character_id` overrides the match where matching cannot decide (nicknames, corrections). The category and the link are read by no pipeline stage, so the pipeline cannot change.

## Design

### Data

- `CATEGORIES` (`app/proposals.py`) gains `person`: `location | item | concept | other | person`.
- `glossary_entry.character_id`: nullable, references `character.id`, indexed. Allowed only on `person` rows. `open_db` adds the column (server default NULL); no migration tool.
- Deleting a character clears `character_id` on its rows (they return to "People without a character"); the rows stay.

### Which character a person row belongs to

1. `character_id` set: that character.
2. Otherwise, matching: the characters for which the row's term is a name part, the joined full name, an alias, or one of those plus an honorific suffix. Name parts split on `NAME_PART_SPLIT` (space, U+3000 and `・`), as `name_part_holder` (`app/characters.py`) does. The suffix list is a new matching-only list: `candidates.HONORIFICS` plus 姉, 兄, 殿, 嬢 (the base guide uses -nee, -nii, -dono, -jou). `candidates.HONORIFICS` itself is unchanged, so the scan's address regex does not change in part 1. *(Builder-check call.)*
3. Group speaker characters are left out of matching and cannot be picked as an owner. A character is a group speaker when its `name_jp` splits on `・` into two or more parts and every part is a name part or key of some other character (`一登・二乃・愛乃亜`). A single person written with `・` (`ニコラ・ケフェウス`) is not a group speaker. *(Builder-check call.)*
4. A term held by several characters (a shared surname such as 常坂) shows under each of them, marked "shared".
5. No match and no link: the row shows in a "People without a character" group.

### Reference: Glossary tab

- Lists every row except `person` rows. Waiting counts, Accept all and Reject remaining leave `person` proposals alone.

### Reference: Characters tab

- Each character's detail gains a name section, grouped by kind as derived from the match: Names (name parts, full name, shared surname), Address (name plus honorific), Nicknames (linked rows that are none of these).
  ```
  常坂 一登 (Tokisaka Ichito)
    Names      一登 → Ichito · 常坂 → Tokisaka (shared)
    Address    一登くん → Ichito-kun · 一登君 → Ichito-kun
    Nicknames  いっくん → Ikkun · いっちゃん → Icchan
  ```
- Rows are edited there with today's glossary editor (`GlossaryForms`, Edit, Delete) and the same server routes.
- Each row has `Belongs to: [character ▾]` with `New character…`: picking a character sets `character_id`; `New character…` asks for the Japanese name and English, creates the character and links the row in one write. Changing the owner alone sends no line back (the English did not change).
- "People without a character" group, with the same controls.
- `person` proposals from a Reference run wait on the Characters tab, under the character they name, with Accept/Reject as glossary proposals have today; the Characters tab count includes them.

### Renaming a character updates its rows

- The expected English of a name-part row comes from a new helper beside `name_part_english` that splits `name_jp` on `NAME_PART_SPLIT` (so `ニコラ・ケフェウス` works) and maps a two-part name to family and given. `name_part_english` itself is unchanged, because the name checks use it. *(Builder-check call.)*
- When the owner changes a character's Family or Given English, the save shows the rows that will change and applies the ticked ones in the same write:
  - a name part, the full name: the expected English for the new names;
  - an address form: the old English part replaced as a whole word (Ichito-kun becomes Kazuto-kun);
  - a shared surname: unticked by default, labelled with the number of characters using it;
  - a nickname: never changed.
- Changed rows go through `recheck_terms` (`app/qc/recheck.py`) as a glossary edit does today, so translated lines lacking the new English go back to QC and Auto-fix.
- The update logic is one server function. Only the owner's character form calls it with the preview. Other writers of Family or Given English (VNDB import, the assistant's character tools) do not update rows; a row that no longer matches its character shows the mismatch mark, from which the owner applies the update. *(Builder-check call: no silent row rewrites from paths the owner did not drive.)*
- Editing a row directly is still allowed. When a name-part row's English no longer equals what `name_part_english` gives for its character, the row is marked, with "Update the character too" (never applied silently).

### Roles and titles

- 師匠, 兄さん, 当主様, 彼氏殿 and the like are ordinary terms, not `person`: a role's English is a translation choice, not built from a name, and who it points to varies by scene. Who uses a role belongs in the speaking style. `character_id` is not allowed on them.

### Reference run (new projects)

- The scan and judge prompts list `person` as a category choice, with one line saying what it is (a person's name, name part, name with honorific, or nickname; not a role or title). A `person` proposal also names the character it belongs to, from the known characters (stored in the payload; becomes `character_id` on accept when it is not a group character).
- The name filter in `find_candidates` (`candidates.py`) changes from "contains any name part" to "is covered by exactly one character": the term equals a name part, key or full name that only one character holds, or one of those plus an honorific suffix. Those are dropped as today. A term equal to a part held by several characters (a shared surname such as 常坂) is no longer dropped and is proposed as `person`. A compound that merely contains a name (`常坂家`, `常坂家の当主`) is no longer dropped either and is proposed as an ordinary term. Address forms stay dropped, so they do not compete for `CAP`. *(Builder-check call.)* Today 常坂 is dropped once VNDB has imported the Tokisakas, and lines naming only 常坂 get no "Tokisaka" in any prompt (115 of 181 such lines on `dc5t4lm`).
- **Family name from a full name:** found from the raw term counts, before the name filter. A term equal to a known family name (a `person` row or another character's family part, with English) followed by a given-name-only character's key, found in at least `MIN_LINES` lines, becomes a character proposal for that character. Accepting it sets Family English, rewrites `name_jp` to the two-part form (`一登` becomes `常坂 一登`) and keeps the old `name_jp` as an alias, so speaker tags still resolve, `name_part_english` gives Ichito for 一登 and Tokisaka for 常坂, and a later VNDB import matches the character by its exact `name_jp`. It is never applied over an owner's name edit. In this design the owner settles it on the Characters tab: there are only a few per game, and neither the glossary judge nor the style judge covers this kind. Example: 常坂一登 (22 lines) gives 一登 the Family name Tokisaka. *(Builder-check calls.)*
- **The term audit** gets the same `person` category choice in its prompt. The Audit tab keeps listing every audited term, `person` ones included, because the audit decides spelling consistency, not ownership. *(Builder-check call.)*

**Amended 2026-12-10 (owner rulings after the part 2b design review), replacing the scan and filter bullets above where they differ:**
- No model-named owner. Code sets a Reference proposal's category to `person` when its term has an owner by name (`owners`); rows match owners by name, and a nickname gets its owner from Belongs to. Accept writes no `character_id`.
- The filter keeps a bare term held by 2 or more characters (常坂) and a kanji-only term that starts with a character's family part or full name (常坂家). It drops an address form of any known name (常坂さん included), a bare term held by one character, and any other term containing a name, as before. 常坂家の当主 is never a candidate (の ends the kanji run). The term audit shares the filter. A dry run on a copy comes before the filter ships.
- The Reference judge may settle `person` proposals. Accept all and Reject remaining leave them alone (Characters tab only).
- The four Reference prompts that list categories (scan, judge, judge suggestion, audit) get `person`.
- A family-name proposal for a surname the scan finds appears one run after that surname is accepted.

### Existing projects

- On open (once), a row whose term matches a character by rule 2 above (name part, full name, alias, or one of those plus an honorific) and whose category is `other` is set to `person`. Pending and flagged glossary proposals that match the same way have their payload category set to `person` too, so they wait on the Characters tab. Category only: no English, note or translation changes. Everything else (由岐子, nicknames such as いっくん, roles) stays on the Glossary tab for the owner, who can set `person` from the row's category control. *(Builder-check call.)*

### Assistant

- The assistant's glossary tools accept `person` and the owner field, and its rights pin (`tests/assistant/test_rights.py`) is updated if a route changes.

## Parts

1. **Category, link and Reference.** `person`, `character_id`, ownership matching, Glossary tab filter, Characters name section with Belongs to and New character, People without a character, rename with update list, mismatch mark, existing-project tagging, assistant tools. Pipeline prompts stay byte-identical (pinned by a test that renders each stage's prompt on a fixture project before and after).
2. **Reference run.** `person` in the scan and judge prompts with the owner character, the narrower name filter (shared surnames kept), the family-name-from-full-name proposal.

## Field check

On a copy of `dc5t4lm`, Light and Dark at 896 and 1440 px and on a phone:
- after open, the Glossary tab shows no row that matches a character (由岐子, いっくん and roles stay). Characters shows 一登's names and address forms, and 常坂 under each Tokisaka as shared. Set 由岐子 to `person` and see it move to People without a character. Set いっくん to `person` and link it to 一登;
- rename 一登's Given English and see the update list, apply it, see Re-check QC send back nothing (no translated lines) and the rows changed;
- move いっくん to another character and back; create a character from 由岐子;
- part 2: a fresh Reference run on a copy proposes 常坂 as a shared `person` row, a nickname with its owner, and Family = Tokisaka for 一登 from 常坂一登. Accepting that last one makes it `常坂 一登` with alias 一登, and its 2,279 lines still resolve to it. Then rerun speaker naming on the copy and compare refusals, because a family name makes `is_description` false for 一登 and changes which guesses the name check refuses.

## Left to the builder

- Exact UI layout of the name section and the update list within the existing Characters detail and form components.
- How the scan reply carries the owner character (key or number in the known-characters list).
- Whether the existing-project tagging runs in `open_db` or as a one-off on first Reference load.
