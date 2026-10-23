# English Name Parts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A character's English name is edited as two boxes, Family name and Given name; the full name the prompt uses is built from them, and the name box speaker defaults to the given name.

**Architecture:** Two new columns `family_en` and `given_en` on `Character`; `name_en` stays stored and is kept equal to the two joined (family first). The helpers and the API rule live in `app/characters.py` and `app/api/characters.py`, the existing database gets its parts filled once when it opens, export gets a longer fall-back chain, the VNDB import writes the three fields as one group (and stops writing `speaker_en`), and the Characters table in Settings swaps the English name box for two. Task 1 is data, API and export, Task 2 the VNDB import, Task 3 the frontend.

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy 2 (sync), pydantic 2, pytest; React 19, Vite, TypeScript, Vitest with Testing Library.

**Spec:** `docs/superpowers/specs/2026-10-23-characters-glossary-design.md` (sections 1.1 goal 5, 2.1, 2.3, 2.4 mapping rows for `name_en`, `family_en`, `given_en` and `speaker_en`, 2.6, 2.8, and the last decision-log lines). This builds on the merged M2a and `speaker_en` work (`docs/superpowers/plans/2026-10-23-characters-glossary.md`, `2026-10-23-speaker-name.md`).

## Global Constraints

- Tests: backend `cd backend && .venv/bin/python -m pytest -q`; frontend `cd frontend && npm test && npm run build && npm run lint`. No test reaches the network.
- The four English name fields (`name_en`, `family_en`, `given_en`, `speaker_en`) never hold `[`, `]`, `【`, `】`, `\r` or `\n` (`FORBIDDEN_IN_NAME` in `backend/app/characters.py`).
- `name_en` is always `family_en` and `given_en` joined by one space, an empty part left out. A write that carries a part rebuilds `name_en` (a `name_en` in the same write is ignored); a write that carries only `name_en` stores it and derives the parts; a `name_en` equal to the stored one changes nothing.
- Deriving parts from a name: exactly two space-separated parts in both the English name and the Japanese name (`str.split()`, so U+3000 counts) give family then given; anything else gives an empty family and the whole name as the given name.
- Export speaker: `speaker_en`, else `given_en`, else `name_en`, else the original speaker; the first non-blank one after stripping.
- `user_edited_fields` lists only the fields a request supplied and changed; fields the server derives are not listed. The import leaves `name_en`, `family_en` and `given_en` alone when any one of them is listed.
- Existing project databases (D.C.5) gain the columns when opened, with `''` in every row, and the parts are then filled once. `_add_missing_columns` refuses a NOT NULL column without a `server_default`.
- UI copy: plain sentences, no all-caps, no emoji, no cards or shadows. Results are frozen dataclasses.

## Review Focus

- **An older project database** whose `character` table has `name_en` but no parts must open with its rows kept and the parts filled once. Pinned in Task 1 (`test_an_older_character_table_gains_the_name_parts_and_they_are_filled_once`).
- **The three English name fields drifting apart** (`name_en` not equal to the joined parts after a write). Pinned in Task 1 (`test_patch_given_en_rebuilds_the_full_name`, `test_parts_in_the_request_win_over_name_en`, `test_create_with_name_en_only_derives_the_parts`).
- **A bracket or line break in a part** reaching a script or the prompt. Pinned in Task 1 (`test_family_en_and_given_en_refuse_brackets_and_line_breaks`) and Task 2 (`test_forbidden_characters_are_removed_from_the_parts`).
- **A VNDB update overwriting a part the owner edited**, and a name that does not line up with its `original` giving a wrong given name. Pinned in Task 2 (`test_an_edit_to_any_name_field_protects_all_three`, `test_names_that_do_not_line_up_go_whole_into_the_given_name`).
- **The export fall-back chain.** Pinned in Task 1 (`test_exported_speaker_prefers_speaker_en_then_given_en_then_name_en`).

## File map

- Modify: `backend/app/db/models.py`, `backend/app/db/session.py`, `backend/app/characters.py`, `backend/app/api/characters.py`, `backend/app/patching.py`, `backend/app/vndb_import.py`, `frontend/src/types.ts`, `frontend/src/components/settings/CharactersSection.tsx`.
- Test: `backend/tests/test_characters.py`, `backend/tests/api/test_characters_api.py`, `backend/tests/api/test_patch_api.py`, `backend/tests/test_vndb_import.py`, `frontend/src/components/settings/CharactersSection.test.tsx`, `frontend/src/components/settings/SpeakersList.test.tsx`.

---

### Task 1: Backend: the name parts, the API rule, the backfill and the export chain

**Files:**
- Modify: `backend/app/db/models.py`, `backend/app/db/session.py`, `backend/app/characters.py`, `backend/app/api/characters.py`, `backend/app/patching.py`
- Test: `backend/tests/test_characters.py`, `backend/tests/api/test_characters_api.py`, `backend/tests/api/test_patch_api.py`

**Interfaces:**
- Produces, in `app.db.models`: `Character.family_en` and `Character.given_en` (`String`, `default=""`, `server_default=""`, not null).
- Produces, in `app.characters`: `EDITABLE_FIELDS = ("name_jp", "name_en", "family_en", "given_en", "speaker_en", "aliases", "gender", "notes", "personality_prompt")`; `join_name(family: str, given: str) -> str`; `derive_parts(name_en: str, name_jp: str) -> tuple[str, str]` (the rule in Global Constraints, `(family, given)`); `apply_english_name(character: Character, *, name_en: str | None = None, family_en: str | None = None, given_en: str | None = None) -> None` (the write rule in Global Constraints; no commit; values arrive already trimmed); `fill_name_parts(db: Session) -> int` (for each character with a non-blank `name_en` and both parts empty, sets the parts with `derive_parts(name_en, name_jp)`; returns how many it filled; no commit; a second call returns 0); `export_speaker(speaker_en: str, given_en: str, name_en: str) -> str | None` (the first non-blank of the three after stripping, else `None`).
- Produces: `open_db` calls `fill_name_parts` once after `_add_missing_columns` and commits it; the character JSON of `/api/projects/{slug}/characters` gains `family_en` and `given_en`; `POST` and `PATCH` bodies accept `family_en` and `given_en` (trimmed, forbidden characters refused with 422 like `name_en`) and still accept `name_en`; `collect_exports` sets `ExportMessage.speaker` with `export_speaker`.
- Consumes: the M2a and speaker-name code as merged (`FORBIDDEN_IN_NAME`, the shared English-name validator in `api/characters.py`, `_add_missing_columns`, `collect_exports`).

- [ ] **Step 1: Write the failing tests:**
  - `test_characters.py::test_join_and_derive_name_parts`: `join_name("Kujou", "Souma") == "Kujou Souma"`, `join_name("", "Souma") == "Souma"`, `join_name("Kujou", "") == "Kujou"`; `derive_parts("Kujou Souma", "玖星 創眞") == ("Kujou", "Souma")`; a U+3000 between the Japanese parts counts; `derive_parts("Charles Maroth", "シャルル・マロース") == ("", "Charles Maroth")`; `derive_parts("Rin Tohsaka", "凛") == ("", "Rin Tohsaka")`; three English parts or a single part give `("", whole)`; an empty name gives `("", "")`.
  - `test_characters.py::test_export_speaker_picks_the_first_non_blank`: `export_speaker("Sou", "Souma", "Kujou Souma") == "Sou"`; `("", "Souma", "Kujou Souma") == "Souma"`; `("", " ", "Rin") == "Rin"`; all blank gives `None`.
  - `test_characters.py::test_an_older_character_table_gains_the_name_parts_and_they_are_filled_once`: build a SQLite file whose `character` table is made by hand without `family_en` and `given_en` (raw `CREATE TABLE` of the old columns), insert three rows (`玖星 創眞` with `name_en "Kujou Souma"`, `凛` with `name_en "Rin Tohsaka"`, and one with an empty `name_en`), create the other tables with `Base.metadata.create_all(engine, tables=[...])`, call `open_db(path)`, and assert the columns exist and the rows read `("Kujou","Souma")`, `("","Rin Tohsaka")`, `("","")` with every other field intact; then `fill_name_parts` on a session returns `0`.
  - `test_characters_api.py::test_create_with_family_and_given_builds_the_full_name`: `POST` `{"name_jp": "玖星 創眞", "family_en": " Kujou ", "given_en": "Souma"}` returns 201 with `family_en == "Kujou"`, `given_en == "Souma"`, `name_en == "Kujou Souma"`, and `user_edited_fields == ["name_jp", "family_en", "given_en"]`.
  - `test_create_with_name_en_only_derives_the_parts`: `{"name_jp": "玖星 創眞", "name_en": "Kujou Souma"}` gives the parts `Kujou` and `Souma`; `{"name_jp": "凛", "name_en": "Rin Tohsaka"}` gives `""` and `Rin Tohsaka`; `user_edited_fields` lists `name_en` only.
  - `test_parts_in_the_request_win_over_name_en`: `POST` with `name_en: "Wrong Name"`, `family_en: "Kujou"`, `given_en: "Souma"` stores `name_en == "Kujou Souma"`.
  - `test_patch_given_en_rebuilds_the_full_name`: after creating `Kujou`/`Souma`, `PATCH` `{"given_en": "Sou"}` gives `name_en == "Kujou Sou"`, `family_en` unchanged, and `user_edited_fields` gains `given_en` only; a `PATCH` of `family_en: ""` gives `name_en == "Sou"`.
  - `test_patch_name_en_equal_to_the_stored_one_changes_nothing` (the parts stay as the owner set them even when they would derive differently, for example family `Tohsaka`, given `Rin`, then `PATCH` `{"name_en": "Tohsaka Rin"}`), and `test_patch_name_en_alone_derives_new_parts`.
  - `test_family_en_and_given_en_refuse_brackets_and_line_breaks`: parametrized over `[`, `]`, `【`, `】`, `\n` and `\r` in the middle of a value, for each of the two fields, on `POST` and `PATCH`, each 422; `D'Arc` is accepted.
  - Update the existing speaker-name export test in `test_patch_api.py` to `test_exported_speaker_prefers_speaker_en_then_given_en_then_name_en`: `speaker_en "Sou"` exports `Sou`; with `speaker_en` blank and `given_en "Souma"` it exports `Souma`; with both blank and only `name_en "Rin Tohsaka"` set (parts empty) it exports `Rin Tohsaka`; all blank keeps the original. Follow the fixture of the existing test.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/test_characters.py tests/api/test_characters_api.py tests/api/test_patch_api.py -q`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the columns (with `server_default=""`); the helpers in `characters.py` (`derive_parts` uses `str.split()` on both names; `apply_english_name` implements the write rule from Global Constraints, including "a `name_en` equal to the stored one changes nothing"); `open_db` runs `fill_name_parts` in its own session after `_add_missing_columns` and commits; in `api/characters.py` the two part fields use the same validator type as `name_en`, create and patch call `apply_english_name`, and `user_edited_fields` keeps recording only the fields the request supplied (and, on patch, changed); the output model adds the two parts; `collect_exports` fetches `speaker_en`, `given_en` and `name_en` in its one query and calls `export_speaker`. The prompt (`app/translation/names.py`) does not change.
- [ ] **Step 4: Run** the three files, then the full backend suite. Expected: all pass. Existing tests that pin the character field set or JSON may need the two new fields added; change them minimally.
- [ ] **Step 5: Commit** `feat: the English name as family and given parts, and the speaker name defaults to the given name`

### Task 2: The VNDB import writes the name parts

**Files:**
- Modify: `backend/app/vndb_import.py`
- Test: `backend/tests/test_vndb_import.py`

**Interfaces:**
- Consumes: Task 1 (`derive_parts`, `join_name`, `Character.family_en`, `Character.given_en`).
- Produces: `_set_fields` writes `name_en`, `family_en` and `given_en` as one group and no longer writes `speaker_en`; the old `_speaker_en` helper is removed. Rule: clean the VNDB `name` first (strip `[`, `]`, `【`, `】`, `\r`, `\n`, trim), derive the parts with `derive_parts(cleaned_name, vndb.original or "")`, set `name_en = join_name(family, given)`; a new character gets all three; an update sets all three only when none of `name_en`, `family_en`, `given_en` is in `user_edited_fields`, and counts a changed value as a change (so `updated` counts it); `ImportCounts` and the route reply do not change.

- [ ] **Step 1: Write the failing tests** (replace the earlier `speaker_en` import tests that this rule makes wrong):
  - `test_the_english_name_is_split_into_family_and_given`: `name="Kujou Souma"`, `original="玖星 創眞"` gives `family_en == "Kujou"`, `given_en == "Souma"`, `name_en == "Kujou Souma"`, and `speaker_en == ""` (the import does not fill it); a U+3000 between the original's parts counts.
  - `test_names_that_do_not_line_up_go_whole_into_the_given_name`: `Suginami` with `杉並` and `Charles Maroth` with `シャルル・マロース` give an empty family and the whole name as given; a three-part name does the same; `original=None` does the same.
  - `test_forbidden_characters_are_removed_from_the_parts`: a `name` of `Rin [Tohsaka]` with a two-part original gives `Rin` and `Tohsaka`, and none of the three fields holds `[`, `]`, `【`, `】` or a line break.
  - `test_an_edit_to_any_name_field_protects_all_three`: parametrized over which of `name_en`, `family_en`, `given_en` is in `user_edited_fields`; after an import with a different VNDB name, all three stored values are unchanged, and `updated` does not count them.
  - `test_an_unedited_character_gets_its_parts_on_update_and_a_repeat_changes_nothing`: a character matched by `vndb_char_id` with `name_en` set and both parts empty and `user_edited_fields == []` gets the parts and counts in `updated`; importing again reports `updated == 0`.
  - A linked hand-made character with an edited `name_en` (`"Mine"`) keeps `name_en`, `family_en` and `given_en` and is still counted in `linked`.
  - In `test_the_real_d_c_5_response_imports`: `Kujou Souma` has `("Kujou", "Souma")`, `Shirakawa Akari` has `("Shirakawa", "Akari")`, exactly 14 of the 17 imported characters have a non-empty `family_en`, and `Suginami`, `Aisia` and `Charles Maroth` have an empty one with the whole name as `given_en`.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/test_vndb_import.py -q`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** in `_set_fields` and the new-character path (one code path for the group); delete `_speaker_en` and the tests that only covered it.
- [ ] **Step 4: Run** the file, then the full backend suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat: import the English name as family and given parts`

### Task 3: Settings: Family name and Given name

**Files:**
- Modify: `frontend/src/types.ts`, `frontend/src/components/settings/CharactersSection.tsx`
- Test: `frontend/src/components/settings/CharactersSection.test.tsx`, `frontend/src/components/settings/SpeakersList.test.tsx`

**Interfaces:**
- Consumes: Task 1 (`family_en`, `given_en` in the character JSON and accepted in the bodies).
- Produces: `CharacterOut.family_en`, `CharacterOut.given_en` (and `name_en`, `speaker_en` still present) in `types.ts`; `CharacterBody` carries `family_en`, `given_en`, `speaker_en` and no longer `name_en`; the row inputs `Character N family name` and `Character N given name` replace `Character N English name` (header cells `Family name` and `Given name`, between Japanese name and Speaker name); a row save sends the eight editable fields without `name_en`; the `No English name yet` note stays, in the Family name cell, and follows the saved `name_en`; the sentence under the table reads `Family name and Given name make the full English name, family first, that the prompt uses. Speaker name is the name shown in the game's name box. When it is empty, the Given name is used.`; the table now has eight columns, so the full-width rows (notes, alert) span eight.

- [ ] **Step 1: Write the failing tests** in `CharactersSection.test.tsx`: a row renders its two parts in `Character 1 family name` and `Character 1 given name` and no `Character 1 English name` input exists; editing the given name and clicking `Save character 1` calls `updateCharacter(slug, id, {…})` with `family_en`, `given_en` and `speaker_en` in the body and without `name_en`; after the save the row shows the server's trimmed parts (type `' Sou '`, the mock returns `'Sou'`); an `Add character` row saves both parts through `createCharacter`; a 422 detail appears in the row's alert; `No English name yet` shows only when the saved `name_en` is empty; the new sentence is on screen; the header cells appear in the order Japanese name, Family name, Given name, Speaker name.
- [ ] **Step 2: Run** `cd frontend && npm test -- src/components/settings`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the types, the row state (`fieldsOf`, `toBody`, the empty row), the two inputs, the headers, the `colSpan`s and the sentence; update the `CharacterOut` literals in `SpeakersList.test.tsx` without changing what it asserts.
- [ ] **Step 4: Run** `npm test && npm run build && npm run lint`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: Family name and Given name in Settings`

## Plan calls to check

- A name that does not split cleanly puts the whole name in the Given box and leaves Family empty; you can move words between the boxes by hand.
- The speaker name is no longer filled from VNDB; it defaults to the Given name, so a character with a prefilled `speaker_en` from the earlier build keeps it until you clear it.
- Existing characters get their parts once when the project opens (D.C.5's 14 two-part characters split, the other 3 go whole into Given); after that the editor and the import keep the three fields in step.
