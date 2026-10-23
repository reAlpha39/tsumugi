# Naming Speakers in a Draft Run Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** When a draft run starts, every speaker tag in its lines that no character holds gets an English name from one extra runner call; each becomes a marked, editable character, so its name box is translated and the run's own chunks already see it.

**Architecture:** One new column `auto_named` on `Character` (Task 1, with the API and import rules that clear it). A new module `app/translation/speakers.py` builds the naming request in the runners' numbered-id form (ids 1 to n, so no runner or reply-parser change), cleans the replies and creates the characters; `pipeline.run_pipeline` calls it once after the "Run started" event and before `run_job`, best effort (Task 2); only the pipeline run (the UI's draft run, `POST /pipeline`) names speakers, direct `run_job` calls stay as they were. The Characters table shows a "Named automatically" note (Task 3).

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy 2 (sync), pytest; React 19, Vite, TypeScript, Vitest with Testing Library.

**Spec:** `docs/superpowers/specs/2026-10-23-characters-glossary-design.md` (1.1 goal 7, 2.1 `auto_named`, 2.3 the note, 2.9, 2.8 the naming bullet, the last decision-log lines). This builds on the merged M2a, speaker-name and name-parts work.

## Global Constraints

- Tests: backend `cd backend && .venv/bin/python -m pytest -q`; frontend `cd frontend && npm test && npm run build && npm run lint`. No test reaches the network.
- Limits: at most 40 tags per call (`MAX_SPEAKERS = 40`), 2 example lines per tag cut to 60 characters (`EXAMPLES = 2`, `EXAMPLE_CUT = 60`), at most 40 known characters in the request (`KNOWN_NAMES = 40`), a name cut to 40 characters (`NAME_CUT = 40`).
- A tag is trimmed of space, tab and U+3000 (as in spec 2.2). A reply is used only when it is non-empty after cleaning and differs from the tag. Cleaning removes every character of `FORBIDDEN_IN_NAME`, collapses whitespace to single spaces, trims, then cuts.
- A created character has `name_jp` the tag, `given_en` and `name_en` the name, `family_en` and `speaker_en` empty, `auto_named` true, `user_edited_fields` empty. Nothing existing is renamed, deleted or overwritten.
- Best effort: only `RunnerError` is caught around the call; the run never fails or stops because of the naming step. Log messages: `Named {n} speaker(s): {tag} → {name}, …` and `Could not name {n} speaker(s) ({reason}). Drafting goes on.`; when more than 40 tags exist, one more line `{k} more speakers have no character; add them in Settings.` (singular `1 more speaker has no character; add it in Settings.`).
- `auto_named` is cleared by an owner save that changes `name_jp` or any English name field and by a VNDB update that writes the English name fields; the API and editor never set it. Existing databases gain the column with false in every row (`_add_missing_columns` refuses NOT NULL without a `server_default`).
- UI copy: plain sentences, no all-caps, no emoji, no cards or shadows. Results are frozen dataclasses.

## Review Focus

- **A runner error, a Stop, or nothing to name must not fail, delay or change the run.** Pinned in Task 2 (`test_a_runner_error_leaves_the_draft_going`, `test_a_stopped_job_makes_no_naming_call`, `test_nothing_to_name_makes_no_extra_call`).
- **Existing characters and held tags are never touched.** Pinned in Task 2 (`test_a_tag_that_got_a_character_meanwhile_is_skipped`, `test_unnamed_tags_skips_held_and_blank_tags`).
- **A bad reply** (missing, empty, equal to the tag, with forbidden characters, very long) must create nothing wrong. Pinned in Task 2 (`test_replies_that_name_nobody_create_nothing`, `test_clean_speaker_name`).
- **The run's own chunks see the new characters.** Pinned in Task 2 (`test_a_run_names_unplaced_speakers_before_drafting`).
- **An older database** gets `auto_named` false in every row. Pinned in Task 1 (`test_an_older_character_table_gains_auto_named_false`).

## File map

- Create: `backend/app/translation/speakers.py`, `backend/tests/translation/test_speakers.py`.
- Modify: `backend/app/db/models.py`, `backend/app/api/characters.py`, `backend/app/vndb_import.py`, `backend/app/translation/pipeline.py` (`run_pipeline`), `backend/tests/fakes.py`, `frontend/src/types.ts`, `frontend/src/components/settings/CharactersSection.tsx`.
- Test: `backend/tests/test_characters.py`, `backend/tests/api/test_characters_api.py`, `backend/tests/test_vndb_import.py`, `backend/tests/translation/test_pipeline.py`, `frontend/src/components/settings/CharactersSection.test.tsx`, `frontend/src/components/settings/SpeakersList.test.tsx`.

---

### Task 1: Backend: the `auto_named` mark

**Files:**
- Modify: `backend/app/db/models.py`, `backend/app/api/characters.py`, `backend/app/vndb_import.py`
- Test: `backend/tests/test_characters.py`, `backend/tests/api/test_characters_api.py`, `backend/tests/test_vndb_import.py`

**Interfaces:**
- Produces: `Character.auto_named: Mapped[bool]` (`Boolean`, default false, `server_default` false, not null); the character JSON gains `auto_named`; `PATCH` sets it false when the request changes `name_jp`, `name_en`, `family_en`, `given_en` or `speaker_en`; `POST` always stores false; the VNDB import's `_set_fields` sets it false whenever it writes the English name group (not protected by `user_edited_fields`), without counting that alone as a change.

- [ ] **Step 1: Write the failing tests:**
  - `test_characters.py::test_an_older_character_table_gains_auto_named_false`: extend the older-database helper so the hand-made `character` table lacks `auto_named`; after `open_db` the column exists and every row reads false (not NULL).
  - `test_characters_api.py::test_auto_named_is_false_on_create_and_cleared_by_a_name_edit`: a `POST` returns `auto_named == false` even if the body sends `"auto_named": true`; with the row set true directly in the database, a `PATCH` of `notes` leaves it true; a `PATCH` that changes `given_en` (and, parametrized, `name_jp`, `family_en`, `speaker_en`, `name_en`) makes it false; a `PATCH` that re-sends an unchanged value leaves it true.
  - `test_vndb_import.py::test_a_vndb_update_clears_the_automatic_mark`: a character matched by `vndb_char_id` with `auto_named` true and unedited name fields has it false after the import and the VNDB names written; a linked hand-made character (matched by `name_jp`) with `auto_named` true likewise; a character with `given_en` in `user_edited_fields` is not written and keeps `auto_named`.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/test_characters.py tests/api/test_characters_api.py tests/test_vndb_import.py -q`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the column (with `server_default`); in `api/characters.py` the output model gets the field, the body models do not accept it (an `auto_named` in a body is ignored), and patch clears it when a name field changed; `_set_fields` clears it where it writes the group.
- [ ] **Step 4: Run** the three files, then the full backend suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat: mark characters that a draft named automatically`

### Task 2: Backend: naming the speakers at the start of a draft run

**Files:**
- Create: `backend/app/translation/speakers.py`
- Modify: `backend/app/translation/pipeline.py` (`run_pipeline`), `backend/tests/fakes.py` (`FakeRunner`)
- Test: `backend/tests/translation/test_speakers.py`, `backend/tests/translation/test_pipeline.py`

**Interfaces:**
- Consumes: Task 1 (`Character.auto_named`); `ChunkRequest`, `Runner`, `RunnerResult`, `RunnerError` (`app.translation.runners`; `ChunkRequest.line_ids` are ints and a reply is a JSON object from the number to the text, parsed by `parse_reply`); `check_keys`, `KeyConflict`, `resolve_speakers`, `FORBIDDEN_IN_NAME` (`app.characters`); `plain_source` (`app.translation.names`); `LANG_NAMES` (`app.translation.prompt`); `mask`, `ParserConfig` and `parser_config(project)` as `chunker._context_line` and the pipeline use them.
- Produces, in `app.translation.speakers`: the constants in Global Constraints; `unnamed_tags(lines: Sequence[Line]) -> dict[str, list[Line]]` (trimmed tags of lines whose `character_id` is None, in order of first appearance, each with its lines; blank tags skipped); `naming_request(project: Project, config: ParserConfig, known: Sequence[Character], tags: dict[str, list[Line]]) -> ChunkRequest` (tags numbered 1 to n in the dict's order, `line_ids=(1..n)`; the user text has the numbered tags with their examples as plain source cut to `EXAMPLE_CUT`, the source and target language names, the style guide when set, and the known characters' `name_jp` and `name_en`; the system text asks for one JSON object from the number to a short English name of one to three words for a game name box, with the rules in spec 2.9); `clean_speaker_name(text: str) -> str`; `@dataclass(frozen=True) Naming(named: dict[str, str], skipped: int, tokens_in: int | None, tokens_out: int | None, latency_ms: int)`; `name_speakers(db: Session, runner: Runner, project: Project, config: ParserConfig, lines: Sequence[Line]) -> Naming | None` (`None` when `unnamed_tags` is empty and no call is made; otherwise one `runner.translate` over at most `MAX_SPEAKERS` tags, creates the characters, runs `resolve_speakers`, does not commit, lets `RunnerError` propagate; `skipped` counts tags beyond the cap plus tags left out or unusable). `SYSTEM_PREFIX: str` (the start of the naming request's system text, so a test double can tell the naming call from a chunk). In `pipeline.py`, `_name_speakers(ctx: ProjectContext, job_id: int, runner: Runner) -> None` runs inside `run_pipeline` after the "Run started" commit and before `run_job`: it opens its own session, returns without a call when the job is `cancelled`, selects the job's lines with `select_lines(db, job)` (the same selection `_start` makes), calls `name_speakers`, writes the log lines (`record(db, job_id, stage, "info", ...)`) and commits, and catches `RunnerError` only. `tests/fakes.py::FakeRunner` gains an optional `names: dict[int, str] | None`: a request whose `system` starts with `SYSTEM_PREFIX` is answered from it (no replies when it is `None`), and is not counted among the chunk requests the existing tests inspect.

- [ ] **Step 1: Write the failing tests** (a fake runner whose `translate` records requests and returns `RunnerResult` with `Reply` per id; build `Line` and `Project` values by hand or with the existing fixtures):
  - `test_speakers.py::test_unnamed_tags_skips_held_and_blank_tags`: a line with `character_id` set, a blank tag, a `None` tag and `少女　` (U+3000) give `{"少女": [...]}`; order is first appearance; the key is trimmed.
  - `test_the_naming_request_lists_each_tag_with_examples_and_ids`: `line_ids == (1, 2)`; the user text holds `1` with `少女` and at most two examples each cut to 60 characters (ruby hints removed), the target language name, the style guide only when set, and `杉並 = Suginami` from `known`; the system text mentions JSON and the number-to-name form.
  - `test_clean_speaker_name`: forbidden characters (including `\n`, `【`, U+2028) removed, runs of whitespace collapsed, trimmed, cut to 40; an input of only forbidden characters gives `""`.
  - `test_name_speakers_creates_characters_and_resolves_lines`: replies `{1: "Girl", 2: "???"}` for tags `少女` and `？？？` create two characters with the fields in Global Constraints (`given_en == name_en`, `family_en == ""`, `speaker_en == ""`, `auto_named` true, `user_edited_fields == []`), `Line.character_id` set for their lines, and the returned `named` mapping; one runner call only.
  - `test_replies_that_name_nobody_create_nothing`: a missing reply, a reply of `"   "`, a reply equal to the tag and a reply of only forbidden characters create no character and are counted in `skipped`; the other tags in the same call still get theirs.
  - `test_a_tag_that_got_a_character_meanwhile_is_skipped`: a character created with that tag as an alias between the call and the create (fake runner creates it inside `translate`) is not duplicated and nothing raises.
  - `test_more_than_the_cap_waits_for_the_next_run`: 45 tags: the request has 40, `skipped >= 5`.
  - `test_pipeline.py::test_nothing_to_name_makes_no_extra_call`: all speakers already held: the runner's calls equal the chunk count.
  - `test_a_run_names_unplaced_speakers_before_drafting`: with a runner that answers the naming call (recognise it by `line_ids` not being line ids, or by call order) and then drafts, the first draft chunk's user text contains `- 少女 → Girl`, the character exists with `auto_named`, and the run log has one `Named 1 speaker: 少女 → Girl` info event.
  - `test_a_runner_error_leaves_the_draft_going`: the naming call raises `RunnerError("boom")`; the job still ends `done`, all chunks are drafted, no character is created, and the log has `Could not name 1 speaker (boom). Drafting goes on.`.
  - `test_a_stopped_job_makes_no_naming_call`: a job already cancelled when the step runs makes no call.
  - Existing `run_pipeline` tests (and the jobs API tests that start a pipeline) whose lines have unresolved speakers now see a naming step: keep every assertion, change an expectation only where the naming call or its log line is the sole reason, and list each such change in your report. A log line when the call returned nothing usable: `Could not name {n} speakers (no usable reply). Drafting goes on.`.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/translation -q`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** `speakers.py` and the `_name_speakers` hook in `_run`; keep the system and user texts short and in plain English; read `Character` rows once for `known`.
- [ ] **Step 4: Run** `tests/translation`, then the full backend suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat: name speakers that have no character when a draft run starts`

### Task 3: Settings: the "Named automatically" note

**Files:**
- Modify: `frontend/src/types.ts`, `frontend/src/components/settings/CharactersSection.tsx`
- Test: `frontend/src/components/settings/CharactersSection.test.tsx`, `frontend/src/components/settings/SpeakersList.test.tsx`

**Interfaces:**
- Consumes: Task 1 (`auto_named` in the character JSON).
- Produces: `CharacterOut.auto_named: boolean` in `types.ts`; the plain note `Named automatically` (muted helper style, like `No English name yet`) in the Japanese name cell of a row whose saved character has `auto_named`; it disappears when a save returns `auto_named` false. `CharacterBody` does not change.

- [ ] **Step 1: Write the failing tests** in `CharactersSection.test.tsx`: a row whose saved character has `auto_named: true` shows `Named automatically`, one with false does not; after a save whose mocked answer has `auto_named: false` the note is gone; the `CharacterOut` literals in `SpeakersList.test.tsx` gain `auto_named: false` without changing what it asserts.
- [ ] **Step 2: Run** `cd frontend && npm test -- src/components/settings`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the type and the note (it follows the saved character, not the typed text, as `No English name yet` does).
- [ ] **Step 4: Run** `npm test && npm run build && npm run lint`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: show which characters a draft named automatically`

## Plan calls to check

- The naming call reuses the runners' numbered-id reply form, so tags are sent as numbered "lines" and nothing in the runners changes.
- It runs once per draft run, before the chunks; a tag the reply skips is tried again next run.
- Import from VNDB before drafting: names guessed for given-name tags make a later VNDB character with that given name get skipped (spec 2.9, known limit).
