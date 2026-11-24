# Structured Output on API Runners Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An optional per-runner Structured output setting that sends each pipeline request's reply shape as a JSON schema.

**Architecture:** Builders attach `response_schema` (JSON text) to `ChunkRequest` through one helper that keys the schema by the request's own `line_ids`; `ApiRunner` sends it as `response_format: json_schema` only when the runner's setting and JSON mode are on. Off, every body is byte-identical to today's.

**Tech Stack:** Python 3.12, FastAPI, pydantic, httpx, pytest; React, TypeScript, vitest.

**Spec:** `docs/superpowers/specs/2026-11-24-api-structured-output-design.md`

## Global Constraints

- Setting: `RunnerConfig.structured_output: bool = False`; 422 detail exactly `structured output needs an API runner with JSON mode on`.
- Wire: `{"type": "json_schema", "json_schema": {"name": "reply", "schema": <schema>}}`, no `strict` key; OpenRouter direct calls add `"provider": {"require_parameters": true}`; batch bodies never carry `provider`.
- 400 hint appended exactly: ` (structured output is on for this runner; turn it off if the provider refuses the schema)`.
- Schemas never use `additionalProperties`; an optional map with no keys is left out.
- No prompt text, template or budget changes. Setting off: request bodies byte-identical to today's.
- Checkbox label `Structured output`, hint `Sends each reply's shape as a schema. Turn it off if the provider refuses it.`
- Run backend tests from `backend/` with `.venv/bin/python -m pytest`; frontend from `frontend/`.

## Review Focus

- A request whose schema keys drift from its `line_ids` (split, fallback, Escalate trimming): must fail before any HTTP call, never send a schema forcing invented lines (Task 1 guard test; Task 3 Escalate trimmed-context test).
- A saved runner with the setting on whose owner later turns JSON mode off: save refuses rather than silently sending no schema (Task 1 settings test).
- A schema-carrying request on a runner with the setting off: body identical to the same request without a schema (Task 1 parity test).
- Draft chunk with no glossary match: schema has no `term_notes` key at all (Task 2 test).
- Fluency or Escalate with the Judge on: `ask` declared and `new_form` not; Judge off: the reverse (Task 3 test).

---

### Task 1: Setting, schema core and the API wire

**Files:**
- Modify: `backend/app/core/config.py` (`RunnerConfig`), `backend/app/api/settings.py` (put runners validation near line 163), `backend/app/translation/runners.py` (`ChunkRequest`, `ApiRunner._payload`, `translate`, `_post`)
- Create: `backend/app/translation/response_schemas.py`
- Test: `backend/tests/translation/test_response_schemas.py`, `backend/tests/translation/test_runners.py`, `backend/tests/translation/test_batch_draft.py`, `backend/tests/api/test_settings_api.py`

**Interfaces:**
- Produces: `ChunkRequest.response_schema: str | None = None` (last field). In `response_schemas.py`: `numbered_schema(ids: Iterable[int], item: dict) -> dict` (object, properties `str(id)` in order, all required); `map_schema(keys: Iterable[int], value: dict) -> dict` (object keyed `str(key)`, none required; `ValueError` on no keys); `schema_text(schema: dict) -> str` (`json.dumps(schema, ensure_ascii=False, separators=(",", ":"))`); `typed(req: ChunkRequest, item: dict) -> ChunkRequest` (returns `replace(req, response_schema=schema_text(numbered_schema(req.line_ids, item)))`).

- [ ] **Step 1: Write failing tests**
  - `test_response_schemas.py`: `test_numbered_schema_requires_every_id_in_order` (`numbered_schema([690, 702], {"type": "string"})` has properties keys `["690", "702"]`, `required == ["690", "702"]`, no `additionalProperties` anywhere in its text); `test_map_schema_refuses_no_keys` (`pytest.raises(ValueError)`); `test_typed_keys_follow_line_ids` (`typed(ChunkRequest("s", "u", (3, 1)), {"type": "string"})` schema properties `["3", "1"]`, system/user unchanged).
  - `test_runners.py`: `test_structured_output_sends_the_schema` (setting on, request from `typed`: `body["response_format"] == {"type": "json_schema", "json_schema": {"name": "reply", "schema": json.loads(req.response_schema)}}`, no `provider` on `http://l/v1`); `test_structured_output_on_openrouter_requires_parameters` (`body["provider"] == {"require_parameters": True}`); `test_setting_off_ignores_the_schema` (setting off, typed request: body equals the body for the same request without schema); `test_setting_on_without_schema_sends_json_object`; `test_schema_keys_must_match_line_ids` (`ChunkRequest("s", "u", (1, 2), response_schema=schema_text(numbered_schema([1], ...)))` raises `RunnerError`, handler never called); `test_400_with_schema_names_the_setting` (handler 400: error message ends with the exact hint; same 400 without schema has no hint).
  - `test_batch_draft.py`: `test_batch_body_carries_schema_without_provider` (OpenRouter batch runner with setting on: `runner._payload(typed request)` has the `json_schema` response format and no `provider`).
  - `test_settings_api.py`: `test_structured_output_needs_api_and_json_mode` (PUT with `structured_output: True` on an agy runner, and on an api runner with `json_mode: False`: 422 with the exact detail; api with JSON mode on saves and reads back `True`).
- [ ] **Step 2: Run them; confirm RED** — `.venv/bin/python -m pytest tests/translation/test_response_schemas.py tests/translation/test_runners.py tests/translation/test_batch_draft.py tests/api/test_settings_api.py -q`.
- [ ] **Step 3: Implement.** `_payload` keeps building today's body and swaps in the `json_schema` format only when `json_mode and structured_output and req.response_schema`, after the key guard; `translate` adds `provider` as a new dict (`{**body, "provider": ...}`) when a schema was sent and `is_openrouter`; `_post` appends the hint when status is 400 and the body's format is `json_schema`.
- [ ] **Step 4: Run Step 2's command; all pass.** Also `tests/translation/test_agy_runner.py tests/translation/test_runner_named.py -q` unchanged.
- [ ] **Step 5: Commit** `feat: add optional structured output to API runners`.

### Task 2: Draft, Auto-fix and speaker-naming schemas

**Files:**
- Modify: `backend/app/translation/names.py` (extract `glossary_entries`), `backend/app/translation/pipeline.py` (`_request`), `backend/app/translation/autofix.py` (`build_autofix_request`), `backend/app/translation/speakers.py` (`naming_request`), `backend/app/translation/response_schemas.py`
- Test: `backend/tests/translation/test_request_schemas.py` (new)

**Interfaces:**
- Consumes: Task 1 `typed`, `map_schema`.
- Produces: `names.glossary_entries(db: Session, context: ChunkContext) -> list[GlossaryEntry]` (the exact entries and order `glossary_block` lists; `glossary_block` calls it). `response_schemas.translation_item(term_entry_ids: Sequence[int] = ()) -> dict` (`text`, `note` strings, both required; `term_notes` = `map_schema(ids, {"type": "string"})` only when ids exist). `response_schemas.speaker_item() -> dict` (`{"type": "string"}`).

- [ ] **Step 1: Write failing tests** in `test_request_schemas.py` using the `ctx_with_lines` fixture and `SAMPLE_CONFIG`:
  - `test_draft_schema_keys_and_term_notes`: a chunk whose source holds one glossary entry: `request.line_ids` order equals schema property order; item `required == ["text", "note"]`; `term_notes.properties` keys equal that entry's id as a string; a sample reply `{"<id>": {"text": "Hi", "note": "", "term_notes": {"<entry>": "n"}}}` parsed by `parse_reply` gives `extra["term_notes"]`.
  - `test_draft_schema_without_glossary_match_has_no_term_notes`.
  - `test_schema_leaves_prompt_bytes_unchanged`: for Draft, Auto-fix and naming, `(system, user, line_ids)` equal the values from building with `typed` patched to identity (monkeypatch `response_schemas.typed` in each module).
  - `test_autofix_schema_and_overflow_retry`: plain and `feedback=` requests both carry `translation_item()` keyed by their own ids.
  - `test_naming_schema_is_a_string_per_label`: `naming_request(...)` with two tags: properties `["1", "2"]`, each `{"type": "string"}`.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/translation/test_request_schemas.py -q`; confirm RED.
- [ ] **Step 3: Implement** each builder's return as `typed(request, item)`; Draft takes ids from `glossary_entries(db, context)`.
- [ ] **Step 4: Run Step 2's command plus** `tests/translation/test_names.py tests/translation/test_autofix.py tests/translation/test_autofix_overflow_retry.py tests/translation/test_batch_draft.py tests/translation/test_speakers.py -q` (whichever exist); all pass.
- [ ] **Step 5: Commit** `feat: add reply schemas to draft, auto-fix and naming requests`.

### Task 3: Review, Fluency, Escalate and pipeline Judge schemas

**Files:**
- Modify: `backend/app/translation/review.py`, `fluency.py`, `escalate.py` (wrap the final `render_request` result), `judge.py` (wrap the final `render_request` result), `response_schemas.py`
- Test: `backend/tests/translation/test_request_schemas.py`

**Interfaces:**
- Consumes: Task 1 `typed`.
- Produces: `ask_item() -> dict` (`entry` integer, `options` array of objects with `text`, `form`, `reason` strings required and optional `make_flexible` boolean; `entry`, `options` required); `new_form_item() -> dict` (`entry` integer, `form`, `reason` strings, all required); `review_item(*, restore: bool, judge_on: bool, new_form: bool = False) -> dict` (`action` string enum `keep`, `rewrite`, `flag` plus `restore` when restore; optional `text`; `note` required; `ask` when judge_on; `new_form` when new_form); `judge_item() -> dict` (`text` required; `verdict` required with `pick` integer and `action` enum `add`, `make_flexible`, `suggest`, `none` required, optional `entry` integer, `when_note`, `suggestion` strings).

- [ ] **Step 1: Write failing tests**:
  - `test_review_schema_allows_restore_and_ask_only_with_judge`: judge off: action enum includes `restore`, no `ask`; judge on: `ask` present; `new_form` never.
  - `test_fluency_and_escalate_schema_follow_the_judge`: judge off: `new_form` present, `ask` absent, enum without `restore`; judge on: reverse.
  - `test_escalate_schema_keeps_its_one_id_after_trimming`: a context over `ESCALATE_PROMPT_BUDGET` still yields properties `[str(target.id)]`.
  - `test_judge_schema_keys_are_the_asked_lines`: properties equal `request.line_ids`; sample reply with `verdict` parsed by `parse_reply` then `parse_verdict` gives the action.
  - Each stage: a valid sample reply in the schema's shape parses through `parse_reply` with the request's own `review`, `note_optional`, `restore` flags into a non-empty reply; prompt bytes unchanged as in Task 2.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/translation/test_request_schemas.py -q`; confirm RED for the new cases.
- [ ] **Step 3: Implement** with `typed(request, review_item(...))` / `typed(request, judge_item())`; Review passes `restore=request.restore`.
- [ ] **Step 4: Run Step 2's command plus** `tests/translation/test_review_*.py tests/translation/test_fluency_*.py tests/translation/test_escalate_*.py tests/translation/test_judge*.py tests/translation/test_pipeline_*.py -q`; all pass.
- [ ] **Step 5: Commit** `feat: add reply schemas to review, fluency, escalate and judge requests`.

### Task 4: Runner editor checkbox

**Files:**
- Modify: `frontend/src/types.ts` (runner config type near line 372), `frontend/src/components/settings/RunnerEditor.tsx` (row type, load, save payload near line 121, checkbox after JSON mode near line 424)
- Test: `frontend/src/components/settings/RunnerEditor.test.tsx`

- [ ] **Step 1: Write failing tests**: `structured output is saved for an API runner` (check `Runner 1 Structured output`, save, PUT body has `structured_output: true`); `structured output is disabled while JSON mode is off` (unchecking JSON mode disables it and saves `structured_output: false`); an agy runner shows no such checkbox and saves `structured_output: false`.
- [ ] **Step 2: Run** `npx vitest run src/components/settings/RunnerEditor.test.tsx`; confirm RED.
- [ ] **Step 3: Implement**: checkbox `aria-label={\`Runner ${n} Structured output\`}`, same markup as JSON mode, `disabled={!row.json_mode}`, saved as `row.json_mode && row.structured_output` for API, `false` for agy; new rows default `false`.
- [ ] **Step 4: Run** Step 2's command, then `npm test`, `npm run build`, `npm run lint`; pass (lint: only the three existing warnings).
- [ ] **Step 5: Commit** `feat: add structured output checkbox to the runner editor`.

### Task 5: Docs and full verification

**Files:**
- Modify: `docs/superpowers/specs/2026-11-24-ai-studio-web-runner-design.md` (section 8.1 sentence), `docs/superpowers/plans/2026-11-24-ai-studio-web-runner-b-consumers.md` (B1, B2a, B2b note), `docs/known-limits.md` (part 2 scope and the unverified batch `provider` key), `AGENTS.md` (status entry)

- [ ] **Step 1:** Amend the two AI Studio docs as the spec's Design item 5 says.
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest -n auto -q`; record counts and any failure not in the known list (nine Siglus, known flakes).
- [ ] **Step 3:** Add the AGENTS.md status entry (branch, test counts, field check from the spec) and the known-limits lines.
- [ ] **Step 4: Commit** `docs: structured output on API runners`.
