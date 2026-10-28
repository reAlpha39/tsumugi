# R1: API key and reasoning level in the runner form, Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An API runner and its key are entered in one card and saved with one Save, a stored key shows only fixed dots, and an API runner can set a reasoning level.

**Architecture:** The page saves the runners with `PUT /api/settings/runners`, then sends each typed key with the existing `PUT /api/settings/runners/{name}/key`; the key never enters the runners request. `RunnerConfig` gains `reasoning`, which `ApiRunner._payload` turns into OpenRouter's `reasoning: {effort}` or the OpenAI-style `reasoning_effort` by endpoint host. The backend otherwise changes only to refuse dots-only runner names.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, httpx, pytest; React, TypeScript, Vitest, Testing Library.

**Spec:** `docs/superpowers/specs/2026-10-28-runner-key-in-form-design.md` (read it whole; section numbers below refer to it).

## Global Constraints

- The key is never in any response, log line, event, error message, `settings.json` or the runners request. A stored key shows only `••••••••`, never any part of it.
- Every typed key field is emptied on the Save runners click, before any request goes out.
- `reasoning` values: `default`, `off`, `low`, `medium`, `high`; default `default`; `default` sends no field.
- OpenRouter host: `openrouter.ai` or a subdomain of it (hostname equal to `openrouter.ai` or ending in `.openrouter.ai`). Off sends `effort`/`reasoning_effort` value `none`.
- Exact copy: "Key for `<name>` at `<endpoint>`, sent when you save." ("this runner" for an empty name, "the endpoint above" for an empty endpoint); "Key set"; "No key"; "Key will be removed on save"; "Key will be replaced on save"; "Key not saved: `<reason>`"; "Runners not saved; type the keys again."; "Higher levels answer slower; raise the timeout if calls time out."; 422 detail "runner name cannot be only dots".
- UI rules (AGENTS.md): no gradients, shadows, emoji or all-caps labels; reuse `fieldLabel`, `input`, button styles and `Pill`/status patterns already in `RunnerEditor.tsx`.
- Tests first; commit messages `<type>: <description>`. All subagents on sonnet.

## Review Focus

1. A look-alike host (`https://notopenrouter.ai/v1`, `https://openrouter.ai.evil.example/v1`) must get `reasoning_effort`, not the OpenRouter object. Test in Task 1.
2. Switching a card api to agy and back: the reasoning select returns as Default and the typed key is gone. Test in Task 3 and Task 4.
3. A rename plus a typed key on the same card in one Save: the key goes to the new name, never the old. Test in Task 4.
4. A key request rejected by the keyring (HTTP 500): the runner stays saved and the card reads "Key not saved: ...". Test in Task 4.
5. A double click on Save runners while the first save is in flight sends one runners request. Test in Task 4.

---

### Task 1: Reasoning level on the backend

**Files:**
- Modify: `backend/app/core/config.py` (`RunnerConfig`)
- Modify: `backend/app/translation/runners.py` (`ApiRunner._payload`)
- Test: `backend/tests/translation/test_runners.py`, `backend/tests/api/test_settings_api.py`

**Interfaces:**
- Produces: `RunnerConfig.reasoning: Literal["default", "off", "low", "medium", "high"] = "default"`; it appears in `GET /api/settings` runner views and is accepted by `PUT /api/settings/runners`.

- [ ] **Step 1: Write the failing tests** in `test_runners.py`, using the existing `_runner(handler, key=None, **kw)` helper and a handler that captures `json.loads(request.content)`:
  - `test_default_reasoning_sends_no_field`: for base URLs `https://openrouter.ai/api/v1` and `http://127.0.0.1:11434/v1`, the body has neither `reasoning` nor `reasoning_effort`.
  - `test_openrouter_reasoning_object` (parametrize `level, effort` over `("off","none"), ("low","low"), ("medium","medium"), ("high","high")`): base `https://openrouter.ai/api/v1` sends `body["reasoning"] == {"effort": effort}` and no `reasoning_effort`.
  - `test_openrouter_subdomain_counts` : base `https://eu.openrouter.ai/api/v1`, level `low` sends the object.
  - `test_other_host_reasoning_effort` (same parametrize, plus look-alike hosts `https://notopenrouter.ai/v1` and `https://openrouter.ai.evil.example/v1`): `body["reasoning_effort"] == effort` and no `reasoning`.
  In `test_settings_api.py`:
  - update `test_get_settings_shape` to expect `"reasoning": "default"` in the runner view;
  - `test_reasoning_round_trips`: PUT `{**RUNNER, "reasoning": "high"}`, GET shows `"high"`;
  - `test_unknown_reasoning_rejected`: PUT `{**RUNNER, "reasoning": "max"}` is 422 and `load_settings().runners == []`;
  - `test_settings_file_without_reasoning_loads_as_default`: write a `settings.json` runner with no `reasoning` key (as the existing load tests do), `load_settings().runners[0].reasoning == "default"`.

- [ ] **Step 2: Run them, expect failures**
  Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_runners.py tests/api/test_settings_api.py -q`
  Expected: the new tests FAIL (no `reasoning` field / no body key).

- [ ] **Step 3: Implement.** Add the field to `RunnerConfig` (Literal type, default `"default"`). In `ApiRunner._payload`, when `reasoning != "default"`, map `off` to `"none"` and other levels to themselves, then add `{"reasoning": {"effort": v}}` if `urlsplit(base_url).hostname` is `openrouter.ai` or ends with `.openrouter.ai`, else `{"reasoning_effort": v}`. Keep the host test a small private function in `runners.py`.

- [ ] **Step 4: Run the full backend suite**
  Run: `cd backend && .venv/bin/python -m pytest -q`
  Expected: all pass (about 1,980 passed, 2 skipped).

- [ ] **Step 5: Commit** `feat: reasoning level for API runners`

### Task 2: Dots-only names refused, and the key route leaks nothing

**Files:**
- Modify: `backend/app/api/settings.py` (`put_runners`)
- Test: `backend/tests/api/test_settings_api.py`

**Interfaces:**
- Produces: `PUT /api/settings/runners` answers 422 `{"detail": "runner name cannot be only dots"}` for a name made only of `.` characters. `RunnerConfig` is unchanged, so a `settings.json` holding such a name still loads.

- [ ] **Step 1: Write the failing tests**
  - `test_dots_only_runner_name_rejected` (parametrize `"."`, `".."`, `"..."`): 422, detail as above, `load_settings().runners == []`.
  - `test_name_with_dots_and_letters_is_fine`: `"gpt.5"` saves (200).
  - `test_key_route_never_echoes_the_key(client, caplog)`: with `caplog.set_level(logging.DEBUG)` and a sentinel key `"sk-SENTINEL-123"`: save `RUNNER` and an agy runner; PUT the key to `local` (204, `response.content == b""`), to `missing` (404) and to the agy runner (422); assert the sentinel is in none of the three response bodies and in no `caplog` record's `getMessage()`.

- [ ] **Step 2: Run, expect the dots test to fail** (the leak test should already pass; it pins behaviour)
  Run: `cd backend && .venv/bin/python -m pytest tests/api/test_settings_api.py -q`

- [ ] **Step 3: Implement** the check at the top of `put_runners`, before the uniqueness check: any `r.name.strip(".") == ""` raises `HTTPException(422, "runner name cannot be only dots")`.

- [ ] **Step 4: Run the full backend suite**, expect all pass.

- [ ] **Step 5: Commit** `fix: refuse runner names made only of dots`

### Task 3: Reasoning select on the API card

**Files:**
- Modify: `frontend/src/types.ts` (`RunnerConfig`)
- Modify: `frontend/src/components/settings/RunnerEditor.tsx`
- Modify: any test fixture `tsc` reports as missing `reasoning` (at least `RunnerEditor.test.tsx`'s `local` and `agy`)
- Test: `frontend/src/components/settings/RunnerEditor.test.tsx`

**Interfaces:**
- Consumes: Task 1's `reasoning` field in runner views and updates.
- Produces: `export type Reasoning = 'default' | 'off' | 'low' | 'medium' | 'high'` in `types.ts`; `RunnerConfig.reasoning: Reasoning`; `Row.reasoning: Reasoning`, also in `RowSnapshot`.

- [ ] **Step 1: Write the failing tests**
  - `shows a Reasoning select on API cards only`: `getByLabelText('Runner 1 reasoning')` exists for an API card with options Default, Off, Low, Medium, High (values `default`…`high`); none for an agy card.
  - `sends the chosen reasoning on save`: pick High, Save runners, the `putRunners` mock receives `reasoning: 'high'` for that runner.
  - `sends default for an agy card`: an agy row sends `reasoning: 'default'`.
  - `shows the timeout hint only for low to high`: the hint copy (Global Constraints) is absent for Default and Off, present for Low, Medium and High.
  - `a changed level makes the section dirty`: `onDirtyChange` is last called with `true`; setting it back calls it with `false`.
  - `switching to agy and back resets reasoning to Default` (Review Focus 2).

- [ ] **Step 2: Run, expect failures**
  Run: `cd frontend && npx vitest run src/components/settings/RunnerEditor.test.tsx`

- [ ] **Step 3: Implement.** Add the type and field; `toRow` copies `runner.reasoning`; a new row starts at `default`; `toConfigs` sends the row's value for API rows and `'default'` for agy rows; `withKind` resets to `default` when switching to agy. Render a labelled `<select>` beside JSON mode, styled like the Kind select, with the hint as `text-meta text-muted` under it.

- [ ] **Step 4: Run the frontend checks**
  Run: `cd frontend && npm test && npm run build && npm run lint`
  Expected: all pass.

- [ ] **Step 5: Commit** `feat: reasoning select on API runner cards`

### Task 4: Key entry in the card with one Save

**Files:**
- Modify: `frontend/src/components/settings/RunnerEditor.tsx`
- Test: `frontend/src/components/settings/RunnerEditor.test.tsx`

**Interfaces:**
- Consumes: `putRunners`, `putRunnerKey(name, key)`, `deleteRunnerKey(name)` from `services/api.ts` (unchanged); Task 3's `Row` and `RowSnapshot`.
- Produces: per-row key state (where it lives is the builder's call, spec section 7); `RowSnapshot` gains `keyTyped: boolean` and never the key. A pure helper `keyState(row): 'locked' | 'open'`, where locked means `row.saved?.has_key && row.saved.type === row.type && row.saved.base_url === row.base_url && !replacing`.

Behaviour is spec section 2 to 5. Read them before writing the tests.

- [ ] **Step 1: Write the failing tests** (mock `services/api` as the file already does; let `putRunners` resolve with the views it was sent plus `has_key: false`)
  1. `new API runner saves with its key in one Save`: type a name, endpoint and key `k-1`, click Save runners once. `putRunners` was called with no object containing `k-1` (`JSON.stringify(arg)` lacks it), then `putRunnerKey('new-name', 'k-1')`, in that order. The card ends locked (`••••••••`, read-only, "Key set", Replace and Clear shown).
  2. `blank key saves the runner with no key request`: `putRunnerKey` not called; card shows "No key"; no alert.
  3. `locked card shows only the dots`: for a saved runner with `has_key: true`, the input value is `••••••••` and `readOnly`; no "Set key" button exists anywhere.
  4. `Replace then a typed key is sent on Save`; `Replace with nothing typed sends no key`.
  5. `Clear deletes at once and opens the card`: `deleteRunnerKey('local')` called on click without Save; card shows "No key".
  6. `changed endpoint on a locked card reads Key will be removed on save`, then typing a key reads "Key will be replaced on save"; open cards show neither Replace nor Clear.
  7. `a failed key request keeps the runner saved` (Review Focus 4): `putRunnerKey` rejects with a 500 error; the card shows "Key not saved: ..." with the error's text, the field is empty, and the page shows "Saved".
  8. `a failed runners request sends no key and asks to type it again`: `putRunners` rejects; `putRunnerKey` not called; fields empty; alert contains "Runners not saved; type the keys again."
  9. `the key field is emptied on the click`: while `putRunners` is pending, the field's value is `''`.
  10. `a typed key makes the section dirty`; clearing the field makes it clean.
  11. `switching to agy drops the typed key and hides the field`; back to API shows an empty field (Review Focus 2).
  12. `rename plus a typed key sends the key to the new name` (Review Focus 3).
  13. `controls are disabled while a save is in flight`: Save runners, Replace and Clear are disabled while `putRunners` is pending; a second click sends no second request (Review Focus 5). Same while a Clear is pending.
  14. `the line above the field names runner and endpoint`, with "this runner" and "the endpoint above" for empty values.

- [ ] **Step 2: Run, expect failures**
  Run: `cd frontend && npx vitest run src/components/settings/RunnerEditor.test.tsx`

- [ ] **Step 3: Implement.** Replace the `keyable` / "Save the runners first…" branch with a key field on every API card, driven by `keyState`. `save()` captures the typed keys by row, empties them, sends `putRunners`, then for each API row with a captured key in row order calls `putRunnerKey(views[i].name, key)` one at a time, recording a per-row error on failure and `has_key: true` on success. One editor-level busy flag covers Save, Clear and the key requests. Keep the help line "Changing a runner's endpoint or kind, or removing it, deletes its stored key." Remove the Set key button and `KeyStatus`'s old use if no longer needed. If `RunnerEditor.tsx` passes about 450 lines, move the key field into `RunnerKeyField.tsx` beside it.

- [ ] **Step 4: Run the frontend checks**
  Run: `cd frontend && npm test && npm run build && npm run lint && npm run e2e`
  Expected: all pass (rerun once if `NeedsYou.test.tsx`'s known flake or the `SettingsPage.test.tsx` navigation-count flake appears).

- [ ] **Step 5: Commit** `feat: enter the API key in the runner card and save it with the runners`

### Task 5: Field check and hand-off docs

Run after the final whole-branch review and merge to `main` (owner pulls and restarts on Windows). Not a subagent task: the main session drives the browser with the Chrome DevTools MCP.

- [ ] **Step 1: Field check on the owner's Windows box, both themes**, with a dummy runner and dummy key only (real credentials untouched):
  - add an API runner with a key in one Save; it shows the dots; GET `/api/settings` has `has_key: true` and no key text;
  - add one with no key: "No key", no error;
  - Replace with a new dummy key and Save; Clear;
  - change the dummy runner's endpoint: "Key will be removed on save", then after Save "No key";
  - type a key and try to leave Settings: the leave guard warns;
  - set the owner's OpenRouter runner to Low, run Try it in Prompt Studio on a few lines, confirm in OpenRouter's activity page that reasoning was requested, then set it back to what the owner wants;
  - remove the dummy runner.
- [ ] **Step 2: Docs.** In the master plan move R1 to Done with the field-check notes and set the next part; in AGENTS.md move R1 to Done, refresh the test counts and drop the known limit "A typed but unset runner API key does not count as unsaved."; set the spec's status to Done. Commit `docs: R1 done and field-checked`. Ask the owner before pushing.
