# Characters, Glossary and VNDB Import Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Characters and glossary entries stored per project, filled by hand or from VNDB, used in every draft prompt and as the exported speaker names.

**Architecture:** Two new tables in the project database, created by `open_db`. `app/characters.py` owns the key rules and the speaker resolve pass; thin API modules sit on it; `app/translation/names.py` builds the two prompt blocks per chunk from the database; export passes `name_en` through the existing `ExportMessage.speaker`; `app/vndb.py` (HTTP, cleaning) and `app/vndb_import.py` (database side) are separate, so the network never runs inside a database transaction. The Settings screen gets three sections. Phase A (Tasks 1 to 6) needs no network; phase B (Tasks 7 to 10) adds VNDB; Task 11 is the field check.

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy 2 (sync), pydantic 2, httpx, pytest; React 19, Vite, TypeScript, Vitest with Testing Library.

**Spec:** `docs/superpowers/specs/2026-10-23-characters-glossary-design.md` (extends `docs/superpowers/specs/2026-10-21-game-translator-design.md` sections 3, 4.2, 5.4, 5.5 and 7). Read both. Master plan: `docs/superpowers/plans/2026-10-23-master-plan.md`, part M2a.

## Global Constraints

- Tests: backend `cd backend && .venv/bin/python -m pytest -q`; frontend `cd frontend && npm test && npm run build && npm run lint`. No test reaches the network.
- The only outbound call is a read: HTTPS `POST https://api.vndb.org/kana/...`, 10 second timeout, a `User-Agent` naming the app, at most 10 pages of 100.
- Existing project databases gain the tables when opened. No migration step. `Line.character_id` stays a plain integer with no foreign key.
- A character's keys are `name_jp` plus its aliases. A key has one owner (409 naming the owner). `name_en` never holds `[`, `]`, `\r` or `\n`.
- Prompt: at most 25 characters per chunk, notes cut to 300 characters, a mention key needs 2 or more characters, an empty block is `(none)`. Names and terms are matched on the plain source: ruby hints `《…》` and `[[Tn]]` placeholders removed.
- VNDB: names cut to 200 characters and descriptions to 5,000; `[spoiler]` blocks and the second (spoiler) value of `sex` and `gender` are never stored; every response is schema-checked and kept as plain text.
- UI copy: plain sentences, no all-caps, no emoji, no cards or shadows. Editing is open to any session (not host-only).
- Results are frozen dataclasses, as elsewhere in `backend/app`.

## Review Focus

- **A name split by ruby** (`杉《すぎ》並《なみ》`) must still match `杉並`. Pinned in Task 3 (`test_plain_source_removes_ruby_hints_and_placeholders`, `test_a_character_named_in_ruby_split_text_is_included`).
- **A project database made before this part** (D.C.5) must open with all its data. Pinned in Task 1 (`test_an_older_database_gains_the_tables_and_keeps_its_data`).
- **Two characters wanting one speaker tag**, and **two VNDB characters sharing a family name.** Pinned in Task 2 (`test_a_key_held_by_another_character_is_409`) and Task 8 (`test_a_shared_family_name_goes_to_no_one`).
- **A VNDB failure or bad reply** must leave the database unchanged and manual editing working. Pinned in Task 7 (`test_failures_raise_vndb_error_with_a_plain_message`) and Task 9 (`test_a_vndb_failure_is_502_and_changes_nothing`).
- **A `name_en` with a double quote** must export safely through the tag-form speaker. Pinned in Task 4 (`test_a_quote_in_the_english_name_is_requoted_in_a_tag_form_speaker`).

## File map

- Create: `backend/app/characters.py`, `backend/app/api/characters.py`, `backend/app/api/glossary.py`, `backend/app/api/vndb.py`, `backend/app/translation/names.py`, `backend/app/vndb.py`, `backend/app/vndb_import.py`, `backend/tests/data/vndb_v36687_characters.json`, `frontend/src/components/settings/{CharactersSection,SpeakersList,GlossaryEditor,VndbPanel}.tsx` with their tests.
- Modify: `backend/app/db/models.py`, `backend/app/main_app.py`, `backend/app/api/projects.py` (`_apply`), `backend/app/translation/chunker.py`, `backend/app/translation/pipeline.py` (`_request`), `backend/app/patching.py` (`collect_exports`), `backend/app/engines/kirikiri/adapter.py` (`_scn_entries`), `frontend/src/{types.ts,services/api.ts,pages/SettingsPage.tsx}`.

---

### Task 0: Count D.C.5's real speaker tags (controller, not code)

Needs the owner's session link; skip if it is not available (Task 11 repeats the check). Record the result here.

- [ ] **Step 1:** With the owner's link, read (GET only) `/api/projects/dc5/files`, then `/api/projects/dc5/lines?file_id=N&limit=500` for each file. Count distinct `speaker_raw`. Record the total, the top 15 with line counts, tags that are only punctuation (`？？？`), tags that join two names, and which tags equal a part of a `v36687` `original` (for example `杉並`, `玖星`, `創眞`).
- [ ] **Step 2:** If the tags contradict spec 2.2 or 2.4 (English tags, full names with spaces, many composite tags), change the spec before Task 1 and tell the owner. Do not store the token.

### Task 1: Tables and the speaker resolve pass

**Files:**
- Modify: `backend/app/db/models.py`, `backend/app/api/projects.py` (`_apply`)
- Create: `backend/app/characters.py`
- Test: `backend/tests/test_characters.py`, `backend/tests/api/test_projects_api.py`

**Interfaces:**
- Produces, in `app.db.models`: `Character(id, name_jp: str unique, name_en: str = "", aliases: JsonList, gender: str = "", notes: str = "", personality_prompt: str = "", vndb_char_id: str | None unique, user_edited_fields: JsonList)` and `GlossaryEntry(id, source_term: str unique, target_term: str, category: str = "other", notes: str = "")`.
- Produces, in `app.characters`: `EDITABLE_FIELDS = ("name_jp", "name_en", "aliases", "gender", "notes", "personality_prompt")`; `FORBIDDEN_IN_NAME = "[]\r\n"`; `class KeyConflict(Exception)` with `.key: str` and `.owner: str` (the holder's `name_jp`); `character_keys(character: Character) -> list[str]` (`name_jp` then aliases); `check_keys(db: Session, keys: list[str], exclude_id: int | None = None) -> None` (raises `KeyConflict`); `resolve_speakers(db: Session) -> int` (sets `Line.character_id` for every line from the keys, null where none; returns how many lines changed); `unassigned_speakers(db: Session) -> list[tuple[str, int]]` (each `speaker_raw` no character holds with its line count, most lines first, then by name). None of these commit.

- [ ] **Step 1: Write the failing tests** in `test_characters.py`, using the `db` and `imported_lines` fixtures (the speaker `リン` has one line):
  - `test_an_older_database_gains_the_tables_and_keeps_its_data`: build a SQLite file with every table except `character` and `glossary_entry` (`Base.metadata.create_all(engine, tables=[...])`), insert a `Project`, call `open_db(path)`, assert both tables exist and the project row is intact.
  - `test_resolve_matches_name_and_alias_exactly`: a character `name_jp="凛", aliases=["リン"]` gives the `リン` line its id; a line with no speaker and a line with an unmatched speaker stay `None`; the return value counts changed lines; a second call returns `0`.
  - `test_resolve_follows_an_alias_change_and_a_delete`: removing the alias, then re-adding it, then deleting the character, each followed by `resolve_speakers`, moves `character_id` to `None`, the id, `None`.
  - `test_check_keys_names_the_holder`: with a character holding `リン`, `check_keys(db, ["リン"])` raises `KeyConflict` with `.key == "リン"` and `.owner` that character's `name_jp`; passing its own id as `exclude_id` does not raise; `name_jp` counts as a key.
  - `test_unassigned_speakers_counts_and_orders`: only unheld tags, most lines first.
  In `test_projects_api.py`: `test_import_resolves_speakers`: a character holding `リン` created before `POST /api/projects/{slug}/import` leaves the imported `リン` line with that `character_id` (follow the existing import tests for the fixture).
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/test_characters.py tests/api/test_projects_api.py -q`. Expected: FAIL (names missing).
- [ ] **Step 3: Implement** the two models and `app/characters.py`. `_apply` in `app/api/projects.py` calls `resolve_speakers(db)` right after `apply_import`, in the same transaction. Write the resolve pass with one `UPDATE` per distinct speaker tag plus one to null the lines no key matches.
- [ ] **Step 4: Run** the two files, then the full backend suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat: characters and glossary tables, and the speaker resolve pass`

### Task 2: Characters, speakers and glossary API

**Files:**
- Create: `backend/app/api/characters.py`, `backend/app/api/glossary.py`
- Modify: `backend/app/main_app.py` (include both routers with `require_session`)
- Test: `backend/tests/api/test_characters_api.py`, `backend/tests/api/test_glossary_api.py`

**Interfaces:**
- Consumes: Task 1 (`Character`, `GlossaryEntry`, `EDITABLE_FIELDS`, `FORBIDDEN_IN_NAME`, `KeyConflict`, `check_keys`, `resolve_speakers`, `unassigned_speakers`); `project_ctx` from `app.api.projects`.
- Produces, under `/api/projects/{slug}`:
  - `GET /characters` and `POST /characters` (201), `PATCH /characters/{id}`, `DELETE /characters/{id}` (204). A character is `{id, name_jp, name_en, aliases, gender, notes, personality_prompt, vndb_char_id, user_edited_fields, lines}` (`lines` = lines resolved to it). `POST` body: `name_jp` required, the rest optional with empty defaults. `PATCH` body: any of the six editable fields.
  - `GET /speakers` gives `[{"speaker": str, "lines": int}]` from `unassigned_speakers`.
  - `GET /glossary`, `POST /glossary` (201), `PATCH /glossary/{id}`, `DELETE /glossary/{id}` (204). An entry is `{id, source_term, target_term, category, notes}`; `category` is `location | item | concept | other`.
  - Errors: 404 unknown id; 409 for a key held by another character (detail names the holder, for example `"リン" is already held by 凛`) or a `source_term` already used; 422 for an empty `name_jp`, `source_term` or `target_term`, a bad category, or a `name_en` with a forbidden character.
  - Writes trim text, drop empty and repeated aliases, and run `resolve_speakers` in the same transaction. `user_edited_fields` gains each field a `PATCH` actually changed, and on `POST` each supplied non-empty field, always listed in `EDITABLE_FIELDS` order; it never loses a name.

- [ ] **Step 1: Write the failing tests** (`client` and `lan_client` fixtures, `project_slug`):
  - `test_create_trims_dedupes_and_records_edited_fields`: `POST` `{"name_jp": " 凛 ", "aliases": ["リン", "リン", " ", "りん"], "name_en": "Rin"}` returns 201 with `name_jp == "凛"`, `aliases == ["リン", "りん"]`, `user_edited_fields == ["name_jp", "name_en", "aliases"]`.
  - `test_a_key_held_by_another_character_is_409`: a second character with alias `リン` (or `name_jp="リン"`) gives 409 and the detail contains `凛`; a `PATCH` adding the key does the same and changes nothing.
  - `test_name_en_refuses_brackets_and_line_breaks`: `[`, `]` and `\n` each give 422; `D'Arc` and `"Rin"` are accepted.
  - `test_patch_records_only_changed_fields_and_re_resolves`: patching `aliases` to add `リン` makes the output's `lines == 1` and the line's `character_id` set; re-sending an unchanged `name_en` does not add it to `user_edited_fields`.
  - `test_delete_clears_the_lines`, `test_speakers_lists_unheld_tags_with_counts`, `test_unknown_id_is_404`.
  - `test_any_session_can_edit`: `lan_client` can `POST` a character and a glossary entry.
  - Glossary: `test_glossary_crud`, `test_duplicate_source_term_is_409`, `test_bad_category_is_422`.
- [ ] **Step 2: Run** the two files. Expected: FAIL.
- [ ] **Step 3: Implement** the two routers with pydantic bodies. Reject forbidden characters in a pydantic validator; map `KeyConflict` to 409.
- [ ] **Step 4: Run** the two files, then the full suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat: characters, speakers and glossary routes`

### Task 3: Names and terms in the prompt

**Files:**
- Create: `backend/app/translation/names.py`
- Modify: `backend/app/translation/chunker.py` (`ContextLine` gains `character_id: int | None = None`, filled by `_context_line`), `backend/app/translation/pipeline.py` (`_request`)
- Test: `backend/tests/translation/test_names.py`, `backend/tests/translation/test_pipeline.py`

**Interfaces:**
- Consumes: Task 1 models; `ChunkContext` and `ContextLine` from `app.translation.chunker`.
- Produces, in `app.translation.names`: `MAX_CHARACTERS = 25`, `NOTES_CUT = 300`, `MIN_MENTION_KEY = 2`, `EMPTY = "(none)"`; `plain_source(view: str) -> str` (removes `[[Tn]]` placeholders and `《…》` ruby hints); `characters_block(db: Session, context: ChunkContext) -> str`; `glossary_block(db: Session, context: ChunkContext) -> str`. `_request` fills `{{characters}}` and `{{glossary}}` with them (the two `# M2` placeholders go).
- Format. A character line is `- <name_jp> → <name_en>`, or `- <name_jp> (no English name yet)` when `name_en` is empty; then ` (<gender>)` when set; then, when there is anything to add, `: ` and the notes (cut to 300 characters) and `Speaks like: <personality_prompt>`, each piece ending in a full stop. Selection: characters resolved on any line of the chunk (most lines first), then on the history lines, then those with a key of 2 or more characters in the chunk's plain source (by id), at most 25. A glossary line is `source → target (notes)` with `(notes)` omitted when empty, for each entry whose `source_term` is in the chunk's plain source (history and preview excluded), in order of first appearance.

- [ ] **Step 1: Write the failing tests** in `test_names.py` (build `ChunkContext` and `ContextLine` by hand, characters in `db`):
  - `test_plain_source_removes_ruby_hints_and_placeholders`: `plain_source("[[T0]]杉《すぎ》並《なみ》と向《　むこう　》島《　じま》") == "杉並と向島"`.
  - `test_speakers_come_first_then_history_then_mentions_and_the_cap_holds`: with 30 characters the block has exactly 25 lines in that order.
  - `test_a_character_named_in_ruby_split_text_is_included`: a chunk line `杉《すぎ》並が笑った` includes the character with key `杉並`, who speaks nowhere.
  - `test_a_one_character_key_is_not_a_mention`.
  - `test_character_line_format`: exactly `- 杉並 → Suginami (male): Class president. Speaks like: blunt.`; `- 凛 (no English name yet)` for a bare character; notes of 400 characters appear as 300.
  - `test_blocks_say_none_when_empty`.
  - `test_glossary_matches_the_chunk_only_in_first_appearance_order`: `聖杯 → Holy Grail (the prize)`, a term only in history or preview is absent, empty notes drop the parentheses.
  In `test_pipeline.py`: `test_a_draft_request_carries_the_characters_and_glossary`: with a character (`name_jp="凛"`, alias `リン`, `name_en="Rin"`) and a glossary entry `聖杯 → Holy Grail`, the `ChunkRequest.user` for the sample chunk contains `- 凛 → Rin` and `聖杯 → Holy Grail`; with neither, it contains `(none)` twice.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/translation -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `names.py`, the `ContextLine` field and `_request`. Read both tables once per chunk.
- [ ] **Step 4: Run** `tests/translation`, then the full suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat: the draft prompt carries the characters and the glossary`

### Task 4: Export the English speaker

**Files:**
- Modify: `backend/app/patching.py` (`collect_exports`), `backend/app/engines/kirikiri/adapter.py` (`_scn_entries`)
- Test: the test modules that already cover `collect_exports` and `.scn` export (`backend/tests/api/test_patch_api.py`, `backend/tests/engines/`)

**Interfaces:**
- Consumes: `Character.name_en`, `Line.character_id`; `ExportMessage(ordinal, source_hash, speaker, body)`.
- Produces: `collect_exports` sets `ExportMessage.speaker` to the character's `name_en` (stripped) for a line whose `character_id` is set and whose `name_en` is non-blank, else `None`. `.ks` already applies `Edit.speaker`. `_scn_entries` writes `name` for a message whose `speaker` is not `None`; the hash check still compares the original sidecar entry.

- [ ] **Step 1: Write the failing tests:**
  - `test_exported_ks_speaker_is_the_english_name`: the sample `[name text="リン"]` line exports `[name text="Rin"]`.
  - `test_a_blank_english_name_and_a_line_without_a_character_keep_the_original`.
  - `test_a_quote_in_the_english_name_is_requoted_in_a_tag_form_speaker`: `name_en = 'Rin "Q"'` exports a well-formed attribute that re-parses to that name.
  - `test_scn_export_replaces_the_name_and_still_checks_the_original_hash`: an entry `{"name": "杉並", "message": ...}` for a character named `Suginami` leaves with `name == "Suginami"`; a changed sidecar message still raises `StaleExport`.
- [ ] **Step 2: Run** the touched test modules. Expected: FAIL.
- [ ] **Step 3: Implement** in `collect_exports` (one query for the `{id: name_en}` map) and `_scn_entries` (`{**entry, "name": m.speaker, "message": ...}` when `m.speaker`).
- [ ] **Step 4: Run** the touched modules, then the full suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat: export a character's English name as the speaker`

### Task 5: Settings: characters and speakers

**Files:**
- Modify: `frontend/src/types.ts`, `frontend/src/services/api.ts`, `frontend/src/pages/SettingsPage.tsx` (a `Characters` section under Runners, then the closing sentence below)
- Create: `frontend/src/components/settings/CharactersSection.tsx`, `SpeakersList.tsx`
- Test: `frontend/src/components/settings/CharactersSection.test.tsx`, `SpeakersList.test.tsx`, `frontend/src/pages/SettingsPage.test.tsx` (mock the new calls so the existing tests keep passing)

**Interfaces:**
- Produces, in `types.ts`: `CharacterOut` (the Task 2 fields), `CharacterBody` (the six editable fields), `SpeakerOut {speaker: string; lines: number}`. In `api.ts` (all take `slug` first): `getCharacters`, `createCharacter(slug, body)`, `updateCharacter(slug, id, body)`, `deleteCharacter(slug, id)`, `getSpeakers`.
- `CharactersSection({slug})` loads characters and speakers and holds a `version` that refetches both; later tasks add the VNDB row to it. Row controls (labels are the accessible names the tests use): `Character N Japanese name`, `Character N English name`, `Character N gender`, `Character N aliases` (comma-separated), `Character N notes`, `Character N speaking style`; buttons `Save character N`, `Delete character N`, `Add character`. A row with an empty English name shows `No English name yet`; each row shows its line count. A failed save shows the server's detail in a `role="alert"` under the row. `SpeakersList` lists each speaker with its count, a button `Add <tag> as character`, a select `Add <tag> as alias of` and a button `Add as alias`. `SettingsPage` renders `Characters and terms apply to chunks sent from now on. Lines already drafted keep their text until you draft them again.` as its own paragraph after the Characters section (Task 6 puts the Glossary section before it, so it reads as under both).

- [ ] **Step 1: Write the failing tests** (spy on `api` as `RunnerEditor.test.tsx` does):
  - rows render with their fields and line counts; `No English name yet` shows only for an empty `name_en`.
  - editing the English name and clicking `Save character 1` calls `updateCharacter(slug, id, {…six fields})` and shows the saved row; a 409 detail appears in the row's alert.
  - `Add character` appends an empty row whose save calls `createCharacter`; `Delete character 1` calls `deleteCharacter` and removes the row.
  - `Add 杉並 as character` calls `createCharacter(slug, {name_jp: '杉並'})` and the speaker leaves the list; choosing a character and `Add as alias` calls `updateCharacter` with the character's aliases plus the tag.
  - in `SettingsPage.test.tsx`, the closing sentence is on screen.
- [ ] **Step 2: Run** `cd frontend && npm test -- src/components/settings src/pages/SettingsPage`. Expected: new tests FAIL.
- [ ] **Step 3: Implement** the types, the five api functions, both components (plain tables, `input` and button classes from the runner editor, no cards) and the `Section title="Characters"` in `SettingsPage`.
- [ ] **Step 4: Run** `npm test && npm run build && npm run lint`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: characters and speakers in Settings`

### Task 6: Settings: glossary

**Files:**
- Modify: `frontend/src/types.ts`, `frontend/src/services/api.ts`, `frontend/src/pages/SettingsPage.tsx`
- Create: `frontend/src/components/settings/GlossaryEditor.tsx`
- Test: `frontend/src/components/settings/GlossaryEditor.test.tsx`, `frontend/src/pages/SettingsPage.test.tsx` (mock `getGlossary`)

**Interfaces:**
- Produces: `GlossaryOut {id, source_term, target_term, category, notes}`, `GlossaryBody`; `getGlossary`, `createGlossaryEntry`, `updateGlossaryEntry`, `deleteGlossaryEntry` (slug first). `GlossaryEditor({slug})` rows: `Term N Japanese`, `Term N English`, `Term N category` (select: location, item, concept, other), `Term N notes`, buttons `Save term N`, `Delete term N`, `Add term`; a failed save shows the detail in a `role="alert"`.

- [ ] **Step 1: Write the failing tests:** rows render; saving a row calls `updateGlossaryEntry`; `Add term` then save calls `createGlossaryEntry` with category `other` by default; delete removes the row; a 409 detail shows.
- [ ] **Step 2: Run** `npm test -- src/components/settings`. Expected: FAIL.
- [ ] **Step 3: Implement** the editor and a `Section title="Glossary"` between the Characters section and the closing sentence.
- [ ] **Step 4: Run** `npm test && npm run build && npm run lint`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: the glossary in Settings`

**Checkpoint A.** Phase A is complete: characters and glossary work by hand, reach the prompt, and export. Run the full suites, then stop for the owner to add a few characters on D.C.5 before phase B if they want to.

### Task 7: The VNDB client

**Files:**
- Create: `backend/app/vndb.py`, `backend/tests/data/vndb_v36687_characters.json`
- Test: `backend/tests/test_vndb.py`

**Interfaces:**
- Produces, in `app.vndb`: `BASE_URL = "https://api.vndb.org/kana"`, `MAX_PAGES = 10`, `TIMEOUT_S = 10`; `class VndbError(Exception)` whose message is the user-facing text; `@dataclass(frozen=True) VnHit(id: str, title: str, alttitle: str | None, released: str | None)`; `@dataclass(frozen=True) VndbCharacter(id: str, name: str, original: str | None, aliases: tuple[str, ...], description: str, gender: str)` (description already cleaned and capped, gender already a word, name capped at 200); `search_vn(query: str, transport: httpx.BaseTransport | None = None) -> list[VnHit]` (a `v<digits>` query looks that novel up by id, anything else is a title search, 10 results); `fetch_characters(vndb_id: str, transport: httpx.BaseTransport | None = None) -> list[VndbCharacter]`; `clean_description(text: str) -> str`; `gender_word(sex: list | None, gender: list | None) -> str`.
- Rules: requests are `POST` with `["search", "=", q]` or `["id", "=", id]` on `/vn` (fields `title, alttitle, released`) and `["vn", "=", ["id", "=", id]]` on `/character` (fields `name, original, aliases, description, sex, gender`, 100 per page, follow `more`, at most `MAX_PAGES`). 429 gives `VndbError("VNDB is busy, try again in a minute")`; any other status, a timeout, a transport error, a body that is not the expected shape, or more than `MAX_PAGES` pages gives `VndbError("Could not reach VNDB")`. `clean_description` removes `[spoiler]…[/spoiler]` with its content, turns `[url=…]text[/url]` into `text`, removes any other `[…]` code keeping its content, collapses whitespace, caps at 5,000. `gender_word` reads only the first element of `gender`, else of `sex`: `m` male, `f` female, `o` non-binary, `a` ambiguous, `b` both, `n` none, else `""`.

- [ ] **Step 1: Save the fixture:** `curl -s -A "game-translator" -H 'content-type: application/json' -d '{"filters":["vn","=",["id","=","v36687"]],"fields":"name, original, aliases, description, sex, gender","results":100}' https://api.vndb.org/kana/character -o backend/tests/data/vndb_v36687_characters.json` (D.C.5's real response: 18 characters).
- [ ] **Step 2: Write the failing tests** with `httpx.MockTransport` (as `test_runners.py` does):
  - `test_fetch_characters_maps_the_real_d_c_5_response`: 18 characters; `Kujou Souma` has `original == "玖星 創眞"` and `gender == "male"`; the Latin alias `Icchan` is still in `aliases` (filtering is Task 8's); the second `sex`/`gender` value is never used (a fixture character with `["f", "m"]` gives `female`).
  - `test_clean_description_drops_spoilers_and_keeps_link_text`: `"A [spoiler]dies[/spoiler] [url=https://x]friend[/url]."` becomes `"A friend."`; unknown codes keep their content; 6,000 characters become 5,000.
  - `test_paging_follows_more_and_stops_at_ten_pages`.
  - `test_search_by_title_and_by_id`: the request body filter is `["search", "=", "D.C.5"]` or `["id", "=", "v36687"]`; hits carry the four fields.
  - `test_failures_raise_vndb_error_with_a_plain_message` (parametrized): 429, 500, a timeout, invalid JSON, a missing `results`, 11 pages; the 429 message is `VNDB is busy, try again in a minute`, the rest `Could not reach VNDB`.
  - `test_requests_name_the_app_and_use_https`: the `User-Agent` header is set and the URL starts with `https://api.vndb.org/kana/`.
- [ ] **Step 3: Run** `cd backend && .venv/bin/python -m pytest tests/test_vndb.py -q`. Expected: FAIL.
- [ ] **Step 4: Implement** `app/vndb.py` with `httpx.Client(timeout=TIMEOUT_S, transport=transport)`; validate bodies with small pydantic models that ignore unknown fields.
- [ ] **Step 5: Run** the file, then the full suite. Expected: all pass.
- [ ] **Step 6: Commit** `feat: a VNDB client for characters`

### Task 8: The VNDB import into characters

**Files:**
- Create: `backend/app/vndb_import.py`
- Test: `backend/tests/test_vndb_import.py`

**Interfaces:**
- Consumes: Task 1 (`Character`, `character_keys`, `resolve_speakers`, `FORBIDDEN_IN_NAME`); Task 7 `VndbCharacter`. It keeps its own key-owner map instead of calling `check_keys`, which raises.
- Produces: `@dataclass(frozen=True) ImportCounts(added: int, updated: int, linked: int, skipped: int, ambiguous_keys: int, lines_resolved: int)`; `import_characters(db: Session, characters: Sequence[VndbCharacter]) -> ImportCounts` (does not commit).
- Rules (spec 2.4): skip a character with no `original`, or whose `original` an earlier character in the list already has (`skipped`). Match an existing character by `vndb_char_id`; else link an unlinked one whose `name_jp` equals `original` (`linked`, then treated as an update); else add. New: `name_jp = original`, `name_en = name` with `[`, `]`, `\r`, `\n` removed, `gender`, `notes = description`, `vndb_char_id`, `user_edited_fields = []`. Update: set `name_en`, `gender`, `notes` only when the field is not in `user_edited_fields`; never change `name_jp`; never remove an alias; never delete a character. Keys for a new or updated character: its aliases that contain a hiragana, katakana or kanji character; the parts of `original` split on whitespace (including U+3000); `original` with whitespace removed. A name part that two or more of the kept characters share goes to none of them; a key held by another character (existing or earlier in this call) is skipped; both count in `ambiguous_keys`. Finish with `resolve_speakers(db)`; `lines_resolved` is its return value.

- [ ] **Step 1: Write the failing tests** (characters built by hand as `VndbCharacter`, plus one test from the Task 7 fixture):
  - `test_new_characters_are_mapped_and_resolved`: fields as above; a line whose speaker is the given name now has the `character_id`.
  - `test_a_shared_family_name_goes_to_no_one`: `八坂 可子` and `八坂 愛乃亜` get `可子` and `愛乃亜` as keys, never `八坂`; `ambiguous_keys == 1`.
  - `test_a_duplicate_original_is_skipped_before_names_are_compared`: two `白河 灯莉` entries add one character, `skipped == 1`, and `白河` and `灯莉` are keys of that character.
  - `test_the_real_d_c_5_response_imports`: 17 characters added, 1 skipped, the keys `杉並`, `創眞`, `雪姉` exist, `八坂` and `常坂` are held by nobody, and `Icchan` is not an alias but `いっちゃん` is.
  - `test_a_hand_made_character_is_linked_and_keeps_its_edits`: a character with `name_jp` equal to a VNDB `original`, `name_en = "Mine"` and `user_edited_fields = ["name_en"]` is linked (`linked == 1`), keeps `Mine`, and gains the VNDB `gender` and `notes`.
  - `test_an_update_never_removes_aliases_or_characters_or_edits`: a second import with changed `name`, `description`, an alias dropped from VNDB and a character absent from the list changes only unedited fields and deletes nothing.
  - `test_an_existing_key_is_not_taken`: a manual alias equal to a generated key stays with its owner, counted in `ambiguous_keys`.
  - `test_name_en_loses_brackets_and_line_breaks`.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/test_vndb_import.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `import_characters`; compute the shared-part set over the kept characters before assigning keys.
- [ ] **Step 4: Run** the file, then the full suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat: import VNDB characters without touching the owner's edits`

### Task 9: The VNDB routes

**Files:**
- Create: `backend/app/api/vndb.py`
- Modify: `backend/app/main_app.py`
- Test: `backend/tests/api/test_vndb_api.py`

**Interfaces:**
- Consumes: Tasks 7 and 8; `from app import vndb` so tests replace `vndb.search_vn` and `vndb.fetch_characters` with `monkeypatch.setattr("app.vndb.search_vn", …)`.
- Produces: `GET /api/projects/{slug}/vndb/search?q=` (1 to 100 characters) gives `[{"id", "title", "alttitle", "released"}]`. `POST /api/projects/{slug}/vndb/import` takes an optional body `{"vndb_id": "v123"}` (must match `^v\d+$`, else 422), fetches outside any transaction, then in one transaction stores the id on the project and applies `import_characters`, and returns `{"vndb_id": str, "added": int, "updated": int, "linked": int, "skipped": int, "ambiguous_keys": int, "lines_resolved": int}`. With no body it uses the project's `vndb_id`; with none stored it is 409 `no novel is linked`. `VndbError` becomes 502 with its message.

- [ ] **Step 1: Write the failing tests:** `test_search_returns_hits_and_validates_the_query` (empty and 101-character queries are 422); `test_import_stores_the_id_and_returns_the_counts`; `test_import_without_a_body_reuses_the_stored_id` and `test_import_with_no_novel_linked_is_409`; `test_a_malformed_id_is_422`; `test_a_vndb_failure_is_502_and_changes_nothing` (a `VndbError("VNDB is busy, try again in a minute")` gives 502 with that detail, no character rows, and `project.vndb_id` unchanged); `test_any_session_can_import` (`lan_client`).
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/api/test_vndb_api.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** the router and include it in `main_app.py` with `require_session`.
- [ ] **Step 4: Run** the file, then the full suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat: VNDB search and import routes`

### Task 10: Settings: the VNDB row

**Files:**
- Modify: `frontend/src/types.ts`, `frontend/src/services/api.ts`, `frontend/src/components/settings/CharactersSection.tsx`
- Create: `frontend/src/components/settings/VndbPanel.tsx`
- Test: `frontend/src/components/settings/VndbPanel.test.tsx`

**Interfaces:**
- Produces: `VndbHit {id, title, alttitle, released}`, `VndbImportOut` (the route's reply); `searchVndb(slug, q)`, `importVndb(slug, vndbId?)`. `VndbPanel({slug, vndbId, hasImported, onImported})` shows a text field labelled `Title or v<id>`, a `Search` button, hits as a plain list each with a button `Use this for <title>`; once linked, the id as a link to `https://vndb.org/<id>` (`rel="noopener noreferrer"`) and a button `Import characters` (`Update from VNDB` when `hasImported`, which `CharactersSection` sets when any character has a `vndb_char_id`). After an import it shows `Added 12, updated 3, linked 1, skipped 1, 2 name parts left out as ambiguous, 40 lines now have a character.` and calls `onImported`, which makes `CharactersSection` refetch. A failure shows the server's detail in a `role="alert"`. `CharactersSection` passes `project.vndb_id` and renders the panel above the table.

- [ ] **Step 1: Write the failing tests:** searching shows hits and `Use this for D.C.5 ~Da Capo 5~` calls `importVndb(slug, 'v36687')`; the result sentence appears with the returned counts and `onImported` is called; a linked project shows the `vndb.org/v36687` link and `Import characters` calls `importVndb(slug)` without an id; a 502 detail shows in the alert and nothing else changes.
- [ ] **Step 2: Run** `cd frontend && npm test -- src/components/settings`. Expected: FAIL.
- [ ] **Step 3: Implement** the panel, the two api functions and the section wiring.
- [ ] **Step 4: Run** `npm test && npm run build && npm run lint`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: import characters from VNDB in Settings`

### Task 11: Field check on D.C.5 (owner and implementer together)

Not code. Record each result under its step. The owner pulls and restarts the server from the desktop; the implementer drives the app with the owner's link (never stored).

- [ ] **Step 1: Import from VNDB.** In Settings, search `D.C.5`, use `v36687`, import. Expected: 17 characters added, 1 skipped, `八坂` and `常坂` ambiguous. Record the counts sentence and how many of D.C.5's real speaker tags now resolve (the Task 0 count, or measure now).
- [ ] **Step 2: Place the rest by hand.** Use Speakers without a character to add the tags that did not resolve; give the main cast their English names in the order the style guide wants. Record how many tags were left over and why.
- [ ] **Step 3: Draft one scene and read it.** Discard the 121 test lines first (PATCH an empty translation on every line of `dc5_com19601024d.ks.scn` and `dc5_pro19601020a6.ks.scn`), then run the draft on one scene. Expected: the English names in the output are the ones set in Settings, used the same way in every chunk; the Run log shows no extra errors. Record the names that came out and any that did not.
- [ ] **Step 4: Build and play.** Build and install the patch, launch the game, look at the name box in a scene with a renamed speaker. Expected: the English name shows and voices and the backlog still work. If not, add the one-line `.scn` guard (spec 2.6), update the spec and say so.

## Plan calls to check

- `Character.name_en`, `gender`, `notes` and `personality_prompt` are plain strings (empty, not null).
- `user_edited_fields` is set on the server by comparing values, so the editor can send the whole row.
- A VNDB update never changes `name_jp` (it is the identity of the row); the spec allows any unedited field.
- Mentioned characters are ordered by id; a glossary line's notes are in parentheses only when non-empty.
- The VNDB fetch runs outside any transaction; the import applies in one.
