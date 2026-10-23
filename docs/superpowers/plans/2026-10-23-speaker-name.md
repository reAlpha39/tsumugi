# Speaker Name Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A character gets a separate short `speaker_en` that export writes into the game's name box, while the prompt keeps the full `name_en`.

**Architecture:** One new column on `Character`, added to existing project databases by `open_db`'s existing add-missing-columns step. Export prefers `speaker_en`, then `name_en`, then the original speaker. The VNDB import fills `speaker_en` with the given name when VNDB's `name` and `original` line up part for part. The Characters table in Settings gets a Speaker name column. Task 1 is the backend, Task 2 the frontend.

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy 2 (sync), pydantic 2, pytest; React 19, Vite, TypeScript, Vitest with Testing Library.

**Spec:** `docs/superpowers/specs/2026-10-23-characters-glossary-design.md` (sections 2.1, 2.3, 2.4 mapping row `speaker_en`, 2.6, 2.8, and the last two decision-log lines). This extends the merged M2a work (plan `docs/superpowers/plans/2026-10-23-characters-glossary.md`).

## Global Constraints

- Tests: backend `cd backend && .venv/bin/python -m pytest -q`; frontend `cd frontend && npm test && npm run build && npm run lint`. No test reaches the network.
- `speaker_en` and `name_en` never hold `[`, `]`, `【`, `】`, `\r` or `\n` (`FORBIDDEN_IN_NAME` in `backend/app/characters.py`).
- Export speaker: `speaker_en` if non-blank, else `name_en` if non-blank (stripped both times), else the original speaker.
- Existing project databases (D.C.5) gain the column when opened, with `''` in every row. `_add_missing_columns` in `backend/app/db/session.py` refuses a NOT NULL column without a `server_default`, so the column needs one.
- UI copy: plain sentences, no all-caps, no emoji, no cards or shadows. Results are frozen dataclasses.

## Review Focus

- **An older project database whose `character` table has no `speaker_en`** must open with its rows kept. Pinned in Task 1 (`test_an_older_character_table_gains_speaker_en_and_keeps_its_rows`).
- **A `speaker_en` with a bracket or line break** must be refused, since it is written into a script. Pinned in Task 1 (`test_speaker_en_refuses_brackets_and_line_breaks`).
- **A VNDB update must not overwrite an owner's `speaker_en`**, and a name that does not line up with its `original` must not produce a wrong one. Pinned in Task 1 (`test_an_update_keeps_an_edited_speaker_name`, `test_names_that_do_not_line_up_leave_the_speaker_name_empty`).
- **The export fall-back chain** (speaker, then English name, then original). Pinned in Task 1 (`test_exported_speaker_prefers_speaker_en_then_name_en`).

## File map

- Modify: `backend/app/db/models.py`, `backend/app/characters.py` (`EDITABLE_FIELDS`), `backend/app/api/characters.py` (bodies, output, validator), `backend/app/patching.py` (`collect_exports`), `backend/app/vndb_import.py`, `frontend/src/types.ts`, `frontend/src/components/settings/CharactersSection.tsx`.
- Test: `backend/tests/test_characters.py`, `backend/tests/api/test_characters_api.py`, `backend/tests/api/test_patch_api.py`, `backend/tests/test_vndb_import.py`, `frontend/src/components/settings/CharactersSection.test.tsx`.

---

### Task 1: Backend: the `speaker_en` field, export and VNDB prefill

**Files:**
- Modify: `backend/app/db/models.py`, `backend/app/characters.py`, `backend/app/api/characters.py`, `backend/app/patching.py`, `backend/app/vndb_import.py`
- Test: `backend/tests/test_characters.py`, `backend/tests/api/test_characters_api.py`, `backend/tests/api/test_patch_api.py`, `backend/tests/test_vndb_import.py`

**Interfaces:**
- Produces: `Character.speaker_en: Mapped[str]` (`String`, default `""`, `server_default=""`, not null); `EDITABLE_FIELDS = ("name_jp", "name_en", "speaker_en", "aliases", "gender", "notes", "personality_prompt")`; the character JSON in `/api/projects/{slug}/characters` gains `speaker_en`, and `POST` and `PATCH` bodies accept it (trimmed, forbidden characters refused with 422, like `name_en`); `collect_exports` sets `ExportMessage.speaker` from `speaker_en`, else `name_en`, else `None`; `app.vndb_import` fills `speaker_en` (below). `ImportCounts` does not change.
- Consumes: the Task 1 to 9 code of the M2a plan as merged (`FORBIDDEN_IN_NAME`, `_set_fields`, `_add_missing_columns`).

- [ ] **Step 1: Write the failing tests:**
  - `test_characters.py::test_an_older_character_table_gains_speaker_en_and_keeps_its_rows`: build a SQLite file with the `character` table made by hand without the `speaker_en` column (raw `CREATE TABLE` of the old columns, plus one inserted row), create the other tables with `Base.metadata.create_all(engine, tables=[...])`, call `open_db(path)`, assert the column exists and the row's `speaker_en == ""` and its other fields are intact.
  - `test_characters_api.py::test_speaker_en_is_saved_trimmed_and_recorded`: `POST` `{"name_jp": "凛", "name_en": "Rin Tohsaka", "speaker_en": " Rin "}` returns 201 with `speaker_en == "Rin"` and `user_edited_fields == ["name_jp", "name_en", "speaker_en"]`; a `PATCH` of `speaker_en` alone adds nothing when the value is unchanged.
  - `test_characters_api.py::test_speaker_en_refuses_brackets_and_line_breaks`: parametrized over `[`, `]`, `【`, `】`, `\n` and `\r`, on `POST` and on `PATCH`, each 422; `D'Arc` is accepted.
  - `test_patch_api.py::test_exported_speaker_prefers_speaker_en_then_name_en`: a character with `name_en = "Kujou Souma"` and `speaker_en = "Souma"` exports the speaker `Souma`; with `speaker_en` blank it exports `Kujou Souma`; with both blank it keeps the original; follow `test_exported_ks_speaker_is_the_english_name` for the fixture and the re-parse.
  - `test_vndb_import.py::test_the_speaker_name_is_the_given_name`: `VndbCharacter` with `name="Kujou Souma"`, `original="玖星 創眞"` gives `speaker_en == "Souma"`; `name_en` stays `Kujou Souma`; a U+3000 between the original's parts counts as a space.
  - `test_vndb_import.py::test_names_that_do_not_line_up_leave_the_speaker_name_empty`: `Suginami` with `杉並` and `Charles Maroth` with `シャルル・マロース` both give `speaker_en == ""`; `speaker_en` has no `【`, `】`, `[`, `]` or line break when `name` had them.
  - `test_vndb_import.py::test_an_update_keeps_an_edited_speaker_name`: a character imported once, then given `speaker_en = "Sou"` with `speaker_en` in `user_edited_fields`, keeps `Sou` after a second import; an unedited one is set from VNDB (a character created before this field, with an empty `speaker_en`, gets `Souma` on the next import, and is counted in `updated`).
  - In the real-fixture test of `test_vndb_import.py` (`test_the_real_d_c_5_response_imports`): add that `Kujou Souma` has `speaker_en == "Souma"`, `Shirakawa Akari` has `Akari`, exactly 14 of the 17 imported characters have a non-empty `speaker_en`, and `Suginami`, `Aisia` and `Charles Maroth` have an empty one.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/test_characters.py tests/api/test_characters_api.py tests/api/test_patch_api.py tests/test_vndb_import.py -q`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the column on `Character` (with `server_default=""`) and `EDITABLE_FIELDS`; the body, patch and output models and the shared forbidden-character validator in `api/characters.py` (one validator for both fields); `collect_exports` reads both columns in its one query and picks the speaker; in `vndb_import.py` a small helper `_speaker_en(name: str, original: str | None) -> str` (split both on whitespace; exactly two parts each gives the last part of `name`, without the forbidden characters; else `""`), used where `name_en` is set for a new character and in `_set_fields` for an update (only when `speaker_en` is not in `user_edited_fields`, counted as a change like the other fields).
- [ ] **Step 4: Run** the four files, then the full backend suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat: a separate speaker name for the game's name box`

### Task 2: Settings: the Speaker name column

**Files:**
- Modify: `frontend/src/types.ts`, `frontend/src/components/settings/CharactersSection.tsx`
- Test: `frontend/src/components/settings/CharactersSection.test.tsx`, and any fixture or test that builds a `CharacterOut` (`frontend/src/test/factories.ts` or the test files, as the build requires)

**Interfaces:**
- Consumes: Task 1 (`speaker_en` in `CharacterOut`, accepted in the bodies).
- Produces: `CharacterOut.speaker_en: string` and `CharacterBody.speaker_en: string` in `types.ts`; a row input with the accessible name `Character N speaker name` between English name and Gender; the plain sentence `Speaker name is the name shown in the game's name box. When it is empty, the English name is used.` under the table. A row's save sends `speaker_en` with the other fields.

- [ ] **Step 1: Write the failing tests** in `CharactersSection.test.tsx`: a row renders its `speaker_en` in `Character 1 speaker name`; editing it and clicking `Save character 1` calls `updateCharacter(slug, id, {…})` with `speaker_en` in the body along with the six other fields; a new `Add character` row saves `speaker_en` through `createCharacter`; a 422 detail about the field appears in the row's alert; the explanatory sentence is on screen.
- [ ] **Step 2: Run** `cd frontend && npm test -- src/components/settings`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the types, the row field (state, `fieldsOf`, the empty row) and the table header `Speaker name`, plus the sentence; keep the existing input and button classes.
- [ ] **Step 4: Run** `npm test && npm run build && npm run lint`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: the Speaker name column in Settings`

## Plan calls to check

- `speaker_en` falls back to `name_en`, so a game with full names in its name box needs nothing extra.
- The VNDB prefill is deliberately narrow (two parts on both sides); everything else is left for the owner to type.
- After this lands, "Update from VNDB" fills the 14 two-part characters of D.C.5 without touching anything the owner edited, so no manual data fix is needed.
