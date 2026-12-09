# Person names on Characters, part 1: category, link and Reference — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Person-name glossary rows get category `person` and an optional owner character; the Glossary tab hides them and the Characters tab shows and edits them under each person, with a rename that updates them, while every pipeline prompt stays byte-identical.

**Architecture:** One pure backend module (`app/person_names.py`) decides which characters own a person row, what kind of name it is and what English it should have. The glossary API returns that ownership with each entry, so the frontend only groups. Name rows stay `GlossaryEntry` rows, so prompts, QC, the Fluency guard, the judge and export keep reading them unchanged; no pipeline code reads `category` or `character_id`.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, SQLite (backend); React, Vite, Tailwind, vitest (frontend).

**Spec:** `docs/superpowers/specs/2026-12-07-person-names-on-characters-design.md` (part 1 of its "Parts").

## Global Constraints

- Categories: `location | item | concept | other | person`.
- `glossary_entry.character_id`: nullable, references `character.id`, indexed; allowed only when `category == "person"`.
- Matching honorifics: `candidates.HONORIFICS` plus `姉`, `兄`, `殿`, `嬢`. `candidates.HONORIFICS` itself does not change.
- A bare term (no honorific) matches only when it is at least `MIN_NAME_PART` (2) characters; a term with an honorific suffix matches whatever the length of its stem (`元さん`).
- Group speakers (every `・` part is a key or name part of another character) never own rows and cannot be picked as owners.
- Nicknames are never changed by a rename. Shared surnames (more than one owner) are offered but unticked by default.
- Rows changed by a rename go through `recheck_terms(db, terms, "glossary entry")`.
- Only the owner's character form updates rows; VNDB import and the assistant's character tools never call the row update.
- Every pipeline stage's prompt must be byte-identical whether a row is `other` or `person`, linked or not.
- UI rules (AGENTS.md): no explainer captions, labels plus data plus actions only; Light and Dark; Paper Soft tokens.

## Review Focus

- A term held only by a group speaker (`一登・二乃・愛乃亜` holds 一登 among others): the row belongs to the real 一登, never to the group. Test in Task 1.
- A single person written with `・` (`ニコラ・ケフェウス`): owns `ニコラ` with expected English `Nicola`. Test in Task 1.
- A one-character given name with an honorific (`元さん` for `常坂 元`): owned as address; bare `元` is not matched. Test in Task 1.
- An address row the owner already customised (`一登くん → Kazu-kun`) when Given changes from Ichito: not offered, because the old English part is absent. Test in Task 3.
- Deleting a character with linked rows: rows stay, stay `person`, lose the link and show under People without a character. Test in Task 2.

---

### Task 1: Ownership, kind and expected English (`app/person_names.py`)

**Files:**
- Create: `backend/app/person_names.py`
- Test: `backend/tests/test_person_names.py`

**Interfaces:**
- Consumes: `app.characters.NAME_PART_SPLIT`, `MIN_NAME_PART`, `character_keys`; `app.translation.candidates.HONORIFICS`.
- Produces:
  - `MATCH_HONORIFICS: tuple[str, ...]`
  - `NameKind = Literal["name", "address", "nickname"]`
  - `NamePart = Literal["family", "given", "full"]`
  - `is_group(character: Character, characters: Sequence[Character]) -> bool`
  - `strip_honorifics(term: str) -> tuple[str, str]` — (stem, suffixes), suffixes `""` when none; strips repeated suffixes from the end, longest first.
  - `owners(term: str, characters: Sequence[Character]) -> list[Character]` — non-group characters for which the stem equals a name part (split on `NAME_PART_SPLIT`), the joined `name_jp` without separators, `name_jp`, or an alias; bare-term length rule from Global Constraints; ordered by character id.
  - `owners_of(entry: GlossaryEntry, characters: Sequence[Character]) -> list[Character]` — `[linked]` when `entry.character_id` names a character in `characters`, else `owners(entry.source_term, characters)`.
  - `name_kind(entry: GlossaryEntry, characters: Sequence[Character]) -> NameKind` — `address` when a suffix was stripped and the stem matched an owner, `name` when the bare term matched, otherwise `nickname`.
  - `name_part(character: Character, key: str) -> NamePart | None` — two-part `name_jp`: family part, given part, joined form (with or without separator) → `full`; one-part: `name_jp` → `given`; anything else (aliases) → `None`.
  - `expected_english(character: Character, key: str) -> str | None` — `family_en`, `given_en` or `name_en` per `name_part`, stripped, `None` when empty.

- [ ] **Step 1: Write the failing tests**

```python
def test_name_parts_and_full_name_belong_to_their_character(): ...
    # 白河 灯莉 (Shirakawa / Akari): owners("灯莉") == [akari]; name_part(akari, "灯莉") == "given";
    # expected_english(akari, "白河灯莉") == "Shirakawa Akari"; name_kind == "name"
def test_shared_surname_has_every_holder_as_owner(): ...
    # 常坂 二乃 and 常坂 元: owners("常坂") == [nino, gen]
def test_honorific_form_is_address_and_one_char_stem_needs_a_suffix(): ...
    # 常坂 元: owners("元さん") == [gen], name_kind == "address"; owners("元") == []
def test_new_matching_suffixes_count(): ...
    # 常坂 雪那 alias 雪: owners("雪姉") == [yukina]  ("姉" in MATCH_HONORIFICS)
def test_group_speaker_never_owns(): ...
    # 一登, 二乃 (常坂 二乃), 愛乃亜 (八坂 愛乃亜), group 一登・二乃・愛乃亜:
    # is_group(group, chars) is True; owners("一登") == [ichito]
def test_middle_dot_single_person_is_not_a_group(): ...
    # ニコラ・ケフェウス (Cepheus / Nicola): is_group False; owners("ニコラ") == [nicola];
    # expected_english(nicola, "ニコラ") == "Nicola"
def test_link_overrides_matching_and_unmatched_term_is_nickname(): ...
    # entry いっくん with character_id=ichito.id: owners_of == [ichito], name_kind == "nickname";
    # same entry unlinked: owners_of == []
def test_one_part_name_maps_to_given(): ...
    # 一登 (given Ichito): name_part(ichito, "一登") == "given"; expected_english == "Ichito"
```

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_person_names.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'app.person_names'`.

- [ ] **Step 3: Implement the functions listed under Interfaces in `backend/app/person_names.py`**

Pure functions over in-memory rows, no session. Build characters in tests as unsaved `Character(...)` objects with explicit ids.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_person_names.py -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/person_names.py backend/tests/test_person_names.py
git commit -m "feat: decide which character owns a person-name glossary row"
```

---

### Task 2: Data and glossary API (category, link, ownership in the output, new character, delete)

**Files:**
- Modify: `backend/app/db/models.py` (`GlossaryEntry`)
- Modify: `backend/app/proposals.py:24` (`CATEGORIES`)
- Modify: `backend/app/api/glossary.py` (`Category`, `GlossaryBody`, `GlossaryPatch`, `_out`/`_populate`, `create_entry`, `edit_entry`, new route)
- Modify: `backend/app/api/characters.py` (`delete_character`)
- Test: `backend/tests/api/test_glossary_api.py`, `backend/tests/api/test_characters_api.py`

**Interfaces:**
- Consumes: Task 1 `owners_of`, `name_kind`, `name_part`, `expected_english`, `is_group`.
- Produces:
  - `GlossaryEntry.character_id: Mapped[int | None]` (`ForeignKey("character.id")`, `index=True`, default `None`).
  - Glossary entry JSON gains: `character_id: int | None`, `owner_ids: list[int]` (empty unless `person`), `name_kind: "name" | "address" | "nickname" | null` (null unless `person`), `name_part: "family" | "given" | "full" | null` (only with exactly one owner), `mismatch: bool` (true when `name_part` is set and `expected_english` differs from `target_term`).
  - `POST /api/projects/{slug}/glossary/{entry_id}/character` with a `CharacterBody` → creates the character (same rules as `POST /characters`) and sets the entry to `category="person"`, `character_id=<new id>` in one commit; returns `{"character": <character out>, "entry": <entry out>}`.

- [ ] **Step 1: Write the failing tests**

```python
def test_person_category_and_owner_roundtrip(client, project_slug): ...
    # create character 常坂 一登 (Tokisaka / Ichito); POST glossary いっくん→Ikkun category person character_id=id
    # → 201, character_id == id, owner_ids == [id], name_kind == "nickname", name_part is None, mismatch False
def test_matched_row_reports_owner_kind_part_and_mismatch(client, project_slug): ...
    # 一登→Kazuto category person, no link → owner_ids == [ichito], name_kind "name", name_part "given", mismatch True
def test_owner_only_on_person_rows(client, project_slug): ...
    # POST category "other" with character_id → 422; PATCH person→location clears character_id to None
def test_owner_must_exist_and_not_be_a_group(client, project_slug): ...
    # character_id=9999 → 404; character_id=<group 一登・二乃 id> → 422
def test_new_character_from_entry_links_in_one_write(client, project_slug): ...
    # POST /glossary/{id}/character {"name_jp": "由岐子", "given_en": "Yukiko"} → 201;
    # entry category "person", character_id == new id; GET /characters lists 由岐子
def test_new_character_key_conflict_writes_nothing(client, project_slug): ...
    # name_jp already held → 409; entry unchanged (category, character_id)
# in test_characters_api.py:
def test_deleting_a_character_keeps_its_rows_unlinked(client, project_slug): ...
    # linked いっくん row; DELETE character → row still exists, category "person", character_id None, owner_ids == []
```

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_glossary_api.py tests/api/test_characters_api.py -v -k "person or owner or new_character or keeps_its_rows"`
Expected: FAIL (422 on `category: "person"`, missing keys).

- [ ] **Step 3: Implement**

- `CATEGORIES` and the API `Category` literal gain `"person"`.
- `GlossaryBody.character_id: int | None = None`; `GlossaryPatch.character_id: int | None` with the existing no-null rule relaxed for this one field (null clears the link). Validation in one helper `_owner(db, category, character_id) -> int | None`: non-person with an id → 422 `"Only a person can belong to a character."`; unknown id → 404 `"character not found"`; group → 422 `"A group speaker cannot own a name."`. A PATCH that moves category away from `person` sets `character_id = None`.
- `_populate` reads all characters once and adds the five fields per entry.
- The new route reuses `create_character`'s body model and key check; character creation and the entry update share one session and one commit.
- `delete_character`: before deleting, `update(GlossaryEntry).where(GlossaryEntry.character_id == id).values(character_id=None)`.
- Changing only `character_id` does not call `recheck_terms` (English unchanged); other edits keep today's recheck.

- [ ] **Step 4: Run the tests to verify they pass**

Run: same command as Step 2, then `cd backend && .venv/bin/python -m pytest tests/api tests/assistant -q`
Expected: all PASS (the assistant's glossary tools call these routes; `tests/assistant/test_rights.py` must still pass — add the new route to its pinned set if it fails on that).

- [ ] **Step 5: Commit**

```bash
git add backend/app backend/tests
git commit -m "feat: person glossary rows can belong to a character"
```

---

### Task 3: Rename updates the character's name rows

**Files:**
- Modify: `backend/app/person_names.py` (add `rename_updates`, `apply_rename_updates`)
- Modify: `backend/app/api/characters.py` (preview route, `CharacterPatch.update_rows`)
- Test: `backend/tests/test_person_names.py`, `backend/tests/api/test_characters_api.py`

**Interfaces:**
- Consumes: Task 1 functions; `app.characters.apply_english_name`; `app.qc.recheck.recheck_terms`.
- Produces:
  - `@dataclass(frozen=True) class RowUpdate: entry_id: int; source_term: str; old: str; new: str; owners: int; ticked: bool`
  - `rename_updates(db: Session, character: Character, family_en: str, given_en: str) -> list[RowUpdate]` — person rows owned by `character` (`owners_of`); `name` rows: `new = expected_english` computed on a detached copy carrying the new parts; `address` rows: the old English of the stem's part (`expected_english` on the current character) replaced as a whole word (`\b...\b`) in `target_term`, skipped when the old part is absent; `nickname` rows skipped; rows where `new == old` skipped; `ticked = owners == 1`.
  - `apply_rename_updates(db: Session, character: Character, family_en: str, given_en: str, entry_ids: Collection[int]) -> list[str]` — recomputes `rename_updates` server-side, writes `new` to the rows whose id is in `entry_ids`, returns their source terms.
  - `POST /api/projects/{slug}/characters/{id}/rename-preview` body `{"family_en": str, "given_en": str}` → `list[RowUpdate as dict]`.
  - `CharacterPatch.update_rows: list[int] | None` — on PATCH, call `apply_rename_updates` with the new Family and Given (the request's values, falling back to the stored ones) **before** `apply_english_name` writes them, so the character still carries the old names it compares against; then `recheck_terms(db, terms, "glossary entry")` in the same commit. Never stored on the character.

- [ ] **Step 1: Write the failing tests**

```python
def test_rename_offers_parts_full_name_and_address_but_not_nicknames(...): ...
    # 常坂 一登 (Tokisaka/Ichito); rows 一登→Ichito, 常坂一登→Tokisaka Ichito, 一登くん→Ichito-kun,
    # いっくん→Ikkun (linked): rename_updates(..., "Tokisaka", "Kazuto") ==
    # [一登 Ichito→Kazuto, 常坂一登 →Tokisaka Kazuto, 一登くん Ichito-kun→Kazuto-kun], all ticked
def test_shared_surname_is_offered_unticked(...): ...
    # 常坂→Tokisaka owned by two characters; family rename → RowUpdate(..., owners=2, ticked=False)
def test_customised_address_row_is_not_offered(...): ...
    # 一登くん→Kazu-kun, Given Ichito→Kazuto: not in rename_updates
# API:
def test_patch_with_update_rows_writes_rows_and_rechecks(client, project_slug, db_for): ...
    # translated line source "一登くん、おはよう" translation "Morning, Ichito-kun." status accepted;
    # PATCH character {"given_en": "Kazuto", "update_rows": [<一登くん id>]} → 200;
    # row target "Kazuto-kun"; the line is sent back by recheck (status no longer "accepted")
def test_patch_without_update_rows_leaves_rows_and_marks_mismatch(client, project_slug): ...
    # PATCH {"given_en": "Kazuto"} → 一登 row still "Ichito", GET glossary mismatch True
def test_rename_preview_route_matches_function(client, project_slug): ...
```

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_person_names.py tests/api/test_characters_api.py -v -k "rename or update_rows"`
Expected: FAIL (`rename_updates` undefined, 404 on the preview route).

- [ ] **Step 3: Implement the functions and routes listed under Interfaces**

- [ ] **Step 4: Run the tests to verify they pass**

Run: same command as Step 2, then `cd backend && .venv/bin/python -m pytest tests/api -q`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app backend/tests
git commit -m "feat: renaming a character offers to update its name rows"
```

---

### Task 4: Existing projects, Reference counts and the prompt pin

**Files:**
- Modify: `backend/app/person_names.py` (add `tag_person_rows`)
- Modify: `backend/app/db/session.py` (`_open_db`)
- Modify: `backend/app/reference_counts.py`
- Test: `backend/tests/test_person_names.py`, `backend/tests/test_open_db_person_tagging.py` (create), `backend/tests/api/test_reference_state_api.py`, `backend/tests/translation/test_person_prompt_pin.py` (create)

**Interfaces:**
- Consumes: Task 1 `owners`.
- Produces:
  - `tag_person_rows(db: Session) -> tuple[int, int]` — sets `category="person"` on every `other` entry whose term has owners, and `payload["category"]="person"` (new dict) on every pending or flagged `glossary` proposal with payload category `other` whose key has owners; returns (entries, proposals). Changes nothing else.
  - `_open_db` runs `tag_person_rows` once: only when `glossary_entry` lacked `character_id` before `_add_missing_columns` (read the columns first). A fresh database never runs it.
  - `reference_counts`: glossary proposals whose `json_extract(payload, '$.category') == 'person'` count under `characters`, not `glossary`. `accept_all`, `reject_all` and `declined` are unchanged (they are page-wide).

- [ ] **Step 1: Write the failing tests**

```python
def test_tag_person_rows_only_touches_matching_other_rows(...): ...
    # characters 白河 灯莉, 常坂 元; entries 灯莉(other), 元さん(other), 由岐子(other), 師匠(other), 香々見島(location)
    # → (2, 0); 灯莉 and 元さん are "person", others unchanged, English and notes unchanged
def test_tag_person_rows_tags_open_proposals(...): ...
    # pending glossary proposal key 灯莉 payload category other → "person"; accepted one untouched
def test_open_db_tags_once_on_upgrade(tmp_path): ...
    # build a db with the old glossary_entry schema (no character_id), one matching other row and its character;
    # open_db → row is "person"; set it back to "other", close_db + open_db again → stays "other"
def test_person_proposals_wait_on_characters(client, project_slug, db_for): ...
    # one pending glossary proposal category person + one other → /reference/state tabs glossary 1, characters 1 (+ unnamed tags)
def test_prompts_ignore_category_and_owner(...):
    # fixture project with a chunk mentioning 灯莉; render Draft (pipeline request), Review, Fluency, Auto-fix,
    # Escalate and judge prompt text with entry 灯莉 as category "other" unlinked, then "person" linked:
    # every rendered prompt string is identical
```

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_person_names.py tests/test_open_db_person_tagging.py tests/api/test_reference_state_api.py tests/translation/test_person_prompt_pin.py -v`
Expected: FAIL (`tag_person_rows` undefined; counts unchanged). The prompt pin may already pass; it stays as the guard.

- [ ] **Step 3: Implement the functions and changes listed under Interfaces**

For the prompt pin, use the request builders the stage tests already use (`tests/translation` helpers); render with the same chunk before and after flipping the entry.

- [ ] **Step 4: Run the tests to verify they pass**

Run: same command as Step 2, then `cd backend && .venv/bin/python -m pytest -n auto -q`
Expected: all PASS except the documented known failures (AGENTS.md "Last test counts": the Siglus ones on macOS).

- [ ] **Step 5: Commit**

```bash
git add backend/app backend/tests
git commit -m "feat: tag existing person rows and count person proposals on Characters"
```

---

### Task 5: Frontend data and the Glossary tab

**Files:**
- Modify: `frontend/src/types.ts` (`GlossaryCategory`, `GlossaryBody`, `GlossaryOut`, new `RowUpdate`)
- Modify: `frontend/src/services/api.ts` (`updateCharacter` body, `renamePreview`, `createCharacterForEntry`)
- Modify: `frontend/src/components/reference/glossaryRows.ts` (`buildGlossaryRows`)
- Modify: `frontend/src/components/reference/EntryEdit.tsx` (category select lists `person`)
- Test: `frontend/src/components/reference/glossaryRows.test.ts`, `EntryEdit.test.tsx`

**Interfaces:**
- Consumes: Task 2 and 3 JSON shapes.
- Produces:
  - `GlossaryCategory = 'location' | 'item' | 'concept' | 'other' | 'person'`
  - `GlossaryBody.character_id?: number | null`
  - `GlossaryOut` gains `character_id: number | null; owner_ids: number[]; name_kind: 'name' | 'address' | 'nickname' | null; name_part: 'family' | 'given' | 'full' | null; mismatch: boolean`
  - `interface RowUpdate { entry_id: number; source_term: string; old: string; new: string; owners: number; ticked: boolean }`
  - `renamePreview(slug: string, id: number, body: { family_en: string; given_en: string }): Promise<RowUpdate[]>`
  - `createCharacterForEntry(slug: string, entryId: number, body: CharacterBody): Promise<{ character: CharacterOut; entry: GlossaryOut }>`
  - `updateCharacter` body type: `Partial<CharacterBody> & { update_rows?: number[] }`
  - `isPersonProposal(p: GlossaryProposal): boolean` exported from `glossaryRows.ts` (`p.payload.category === 'person'`).

- [ ] **Step 1: Write the failing tests**

```ts
test('the Glossary tab leaves out person entries and person proposals', () => {
  // entries 灯莉 (person) and 香々見島 (location); proposals 瑞花 (person) and 魔具 (item)
  // buildGlossaryRows → live has only 香々見島, waiting has only 魔具
})
test('the category select offers person', () => { /* EntryEdit renders an option "person" */ })
```

- [ ] **Step 2: Run them to verify they fail**

Run: `cd frontend && npx vitest run src/components/reference/glossaryRows.test.ts src/components/reference/EntryEdit.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implement the types, API helpers, the filter in `buildGlossaryRows` and the select option**

- [ ] **Step 4: Run the tests to verify they pass**

Run: same command, then `cd frontend && npm test && npm run build`
Expected: PASS, build clean.

- [ ] **Step 5: Commit**

```bash
git add frontend/src
git commit -m "feat: glossary tab leaves person names to Characters"
```

---

### Task 6: Characters tab: names section, Belongs to, people without a character, person proposals

**Files:**
- Create: `frontend/src/components/reference/CharacterNames.tsx`, `frontend/src/components/reference/personRows.ts`
- Modify: `frontend/src/components/reference/characterRows.ts` (row kinds, sources, grouping, ids)
- Modify: `frontend/src/components/reference/CharacterDetail.tsx` (render `CharacterNames`)
- Modify: `frontend/src/components/reference/CharactersTab.tsx` (load glossary entries and glossary proposals; detail for the new row kinds)
- Test: `personRows.test.ts`, `CharacterNames.test.tsx`, `characterRows.test.ts`, `CharactersTab.test.tsx`

**Interfaces:**
- Consumes: Task 5 types and API helpers; existing `EntryEdit`, `EntryDetail`, `ProposalView`, `ConfirmDelete`, `RefList`, `useTabData`.
- Produces:
  - `namesOf(characterId: number, entries: GlossaryOut[]): { names: GlossaryOut[]; address: GlossaryOut[]; nicknames: GlossaryOut[] }` — person entries with `characterId` in `owner_ids`, grouped by `name_kind`, in id order.
  - `unownedPeople(entries: GlossaryOut[]): GlossaryOut[]` — person entries with empty `owner_ids`.
  - `CharacterRow` gains `{ kind: 'person'; entry: GlossaryOut }` (row id `e<entry id>`) and `{ kind: 'personProposal'; proposal: GlossaryProposal }` (row id `g<proposal id>`). `CharacterSources` gains `entries: GlossaryOut[]` and `glossaryProposals: GlossaryProposal[]`. `CharacterRows` gains `people: CharacterRow[]` (listed after No lines, heading "People without a character"); open person proposals join `waiting`.
  - `CharacterNames` props: `{ slug: string; character: CharacterOut; entries: GlossaryOut[]; characters: CharacterOut[]; onChanged: () => void }`. Renders three labelled groups (Names, Address, Nicknames; an empty group is left out), each row `source → target` with a "shared" pill when `owner_ids.length > 1`, a crimson mismatch mark when `mismatch`, Edit (opens `EntryEdit` in place), and a `Belongs to` select listing non-group characters plus `New character…`.
  - `Belongs to` change → `updateGlossaryEntry(slug, id, { character_id })`; `New character…` → inline `name_jp` and English (given) fields → `createCharacterForEntry`.
  - Mismatch mark action "Update the character too" → `updateCharacter(slug, owner, { family_en | given_en: entry.target_term })` per `name_part` (not shown for `full`).
  - A `person` row's detail (row kind `person`) reuses `EntryDetail` plus the `Belongs to` control; a `personProposal` row reuses `ProposalView`.
  - Group speakers are left out of the `Belongs to` list: a character whose `name_jp` splits on `・` into parts that are all keys or name parts of other characters (same rule as Task 1; implement as `isGroup(c, characters)` in `personRows.ts`).

- [ ] **Step 1: Write the failing tests**

```ts
test('namesOf groups a character\'s rows by kind and shows a shared surname under each holder', ...)
test('unownedPeople lists person rows with no owner', ...)
test('person proposals wait on Characters and unowned people get their own group', ...)   // characterRows
test('CharacterNames shows Names, Address and Nicknames with shared and mismatch marks', ...)
test('Belongs to moves a nickname to another character', ...)          // calls updateGlossaryEntry with character_id
test('New character… creates and links in one call', ...)              // calls createCharacterForEntry
test('Update the character too writes the given name from the row', ...)
test('a group speaker is not offered under Belongs to', ...)
```

- [ ] **Step 2: Run them to verify they fail**

Run: `cd frontend && npx vitest run src/components/reference/personRows.test.ts src/components/reference/CharacterNames.test.tsx src/components/reference/characterRows.test.ts src/components/reference/CharactersTab.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implement the files and props listed under Interfaces**

- [ ] **Step 4: Run the tests to verify they pass**

Run: same command, then `cd frontend && npm test && npm run build && npm run lint`
Expected: PASS, build clean, lint only the three existing warnings.

- [ ] **Step 5: Commit**

```bash
git add frontend/src
git commit -m "feat: characters show and edit their names"
```

---

### Task 7: Rename update list on the character form, layout sweep, docs

**Files:**
- Modify: `frontend/src/components/reference/CharacterForm.tsx` (save flow)
- Modify: `frontend/e2e/layout.spec.ts` (Characters detail with a names section, both themes)
- Modify: `frontend/e2e/seed.py` (a character with person rows: a name, a shared surname, an address form, a linked nickname, one unowned person)
- Modify: `AGENTS.md` (status entry for this part), `docs/known-limits.md` (limits below)
- Test: `CharacterForm.test.tsx`

**Interfaces:**
- Consumes: Task 5 `renamePreview`, `updateCharacter` with `update_rows`, `RowUpdate`.
- Produces: when Save changes `family_en` or `given_en`, the form first calls `renamePreview`; an empty list saves at once; otherwise the form shows "Also update these names" with one checkbox per `RowUpdate` (`source_term  old → new`, `used by N characters` when `owners > 1`, initial state `ticked`), and Save sends `updateCharacter(..., { ...body, update_rows: <checked ids> })`; Cancel returns to the form with the draft kept.

- [ ] **Step 1: Write the failing tests**

```ts
test('changing the given name shows the update list with nicknames left out', ...)   // preview mocked: 一登, 一登くん; Save sends update_rows [ids]
test('an unticked shared surname is not sent', ...)
test('a rename with nothing to update saves at once', ...)
test('a speaking-style edit does not ask for a preview', ...)
```

- [ ] **Step 2: Run them to verify they fail**

Run: `cd frontend && npx vitest run src/components/reference/CharacterForm.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implement the save flow; add the seed rows and the layout sweep entry; write the docs**

`docs/known-limits.md` gains: rows renamed through VNDB import or the assistant only show the mismatch mark (no automatic row update); `person` proposals use today's glossary accept (no owner picked at accept in part 1, so a nickname proposal lands unowned until linked); matching ignores ruby, so a name written with a ruby hint inside it does not match.

- [ ] **Step 4: Run every check**

Run: `cd frontend && npm test && npm run build && npm run lint && npm run e2e`, `cd backend && .venv/bin/python -m pytest -n auto -q`
Expected: all PASS except the documented known failures (backend Siglus ones; e2e `log prose stays whole while paths wrap inside a narrow pane`).

- [ ] **Step 5: Commit**

```bash
git add frontend backend AGENTS.md docs/known-limits.md
git commit -m "feat: renaming a character from Reference updates its name rows"
```

---

## Field check (after merge and deploy, owner's Windows box)

On a copy of `dc5t4lm`, Light and Dark at 896 and 1440 px and on a phone — the spec's part 1 field-check list.
