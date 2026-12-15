# CLI custom agent switch Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An app-wide switch per CLI runner type (today only agy), "Custom agent | CLI default", that decides whether agy runner calls go through the bare `tsumugi-runner` agent. It starts on CLI default.

**Architecture:** A new `Settings.cli_custom_agent` map, read once in `runner_named` and passed into `AgyRunner`, which then adds or leaves out `--agent=` and the agent file. A new not-host-only route saves one CLI's value at once. The value comes back to the UI through `GET /settings`, and a new "CLI runners" card on Settings > Pipeline and runners shows it.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, pytest; React, TypeScript, Tailwind, vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-15-agy-agent-switch-design.md`

## Global Constraints

- Default is off ("CLI default") for every CLI. A missing key in `settings.json` reads as off.
- The route is not host-only. Any signed-in session may change it, a LAN session included.
- The assistant's agy chat (`app/assistant/agy_chat.py`) and `AGY_NO_TOOLS` do not change.
- UI copy, exact:
  - card heading: `CLI runners`
  - row name: `agy`
  - switch sides: `Custom agent` and `CLI default`
  - footnote: `A custom agent replaces the CLI's own system prompt with a short one, so the CLI works more like a plain model, which its provider's terms may not allow.`
- No gradients, shadows, emoji or all-caps. The switch copies the look of `components/assistant/ModeSwitch.tsx`.
- Work on branch `feat/cli-custom-agent` in its own worktree (other sessions commit in the main checkout). Commit messages are `<type>: <description>`. Commit only, never push or merge.

## Review Focus

- A `settings.json` from before this change has no `cli_custom_agent`. It must load as off, and agy calls must carry no `--agent=`. (Task 1 test)
- Another settings save (runners, host, LAN switch, assistant) goes through `save_changes`. It must keep the saved `cli_custom_agent`. (Task 2 test)
- A LAN session must be able to read the value and change it. It must not get a 403. (Task 2 test)
- When a save fails, the switch goes back to its old side and an error toast shows. Clicking twice while a save runs sends only one request. (Task 3 tests)
- With the switch off, an agy call's temp folder holds no `.agents` folder. A stale agent file must never be picked up. (Task 1 test)

---

### Task 1: The setting and the runner follow it

**Files:**
- Modify: `backend/app/core/config.py` (`Settings`)
- Modify: `backend/app/translation/agy_runner.py` (`AgyRunner.__init__`, `command`, `_run`)
- Modify: `backend/app/translation/pipeline.py` (`runner_named`)
- Test: `backend/tests/translation/test_agy_runner.py`, `backend/tests/test_runner_named.py` (new)

**Interfaces:**
- Produces: `Settings.cli_custom_agent: dict[str, bool]`, declared with `Field(default_factory=dict)`.
- Produces: `AgyRunner(config, agy_path, clock=time.monotonic, *, custom_agent: bool = False)`.
- Produces: `runner_named(settings, name)` passes `custom_agent=settings.cli_custom_agent.get("agy", False)`.

- [ ] **Step 1: Write the failing tests** in `test_agy_runner.py`. The local `runner(...)` helper passes `**kw` through.
  - `test_command_is_one_argument_per_value` and `test_the_agent_flag_is_one_element_naming_the_bare_agent` now build `runner(custom_agent=True)`. Their expected lists stay as they are.
  - `test_runs_in_a_temp_folder_holding_only_the_agent_file_and_removes_it` and `test_an_agent_file_that_cannot_be_written_fails_before_starting` now build their runner with `custom_agent=True`.
  - New `test_without_the_custom_agent_the_command_has_no_agent_flag`:
    ```python
    command = runner().command("hi")
    assert not any(a.startswith("--agent") for a in command)
    assert command == [AGY, "-p", "hi", "--model", MODEL, "--output-format", "json",
                       "--print-timeout", "600s", "--settings", AGY_NO_TOOLS]
    ```
  - New `test_without_the_custom_agent_the_temp_folder_stays_empty(agy)`. It uses the same capture as the temp-folder test, with `runner()` and no keyword, and asserts the captured file list is `[]`.

- [ ] **Step 2: Write the failing tests** in the new `backend/tests/test_runner_named.py`.
  - `test_runner_named_passes_the_agy_switch`: give `Settings(runners=[RunnerConfig(name="a", type="agy", model="m")], agy_path=sys.executable, cli_custom_agent={"agy": True})`. Assert that `runner_named(settings, "a").command("x")` contains `"--agent=tsumugi-runner"`.
  - `test_a_missing_key_means_cli_default`: the same settings with no `cli_custom_agent`. Assert there is no `--agent=` element. `sys.executable` resolves through `resolve_agy`, so no agy install is needed.
  - `test_old_settings_file_loads_with_cli_default`: in the style of `test_old_settings_file_loads_with_switch_off` in `tests/api/test_settings_api.py`, write a `settings.json` without the key and assert `load_settings().cli_custom_agent == {}`.

- [ ] **Step 3: Run them and check that they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_agy_runner.py tests/test_runner_named.py -q`
Expected: FAIL, with `unexpected keyword argument 'custom_agent'` and a missing attribute `cli_custom_agent`.

- [ ] **Step 4: Implement it.**
  - Add the field to `Settings`, after `lan_host_actions`. Comment: one value per CLI runner type; a missing key is CLI default.
  - In `AgyRunner`, store `custom_agent`. In `command()`, add `f"--agent={AGY_AGENT_NAME}"` only when it is set. In `_run()`, call `_write_agent(Path(tmp))` only when it is set.
  - Update the docstrings on `_run` and in `app/core/agy.py` above `AGY_AGENT`: replace "Every agy runner call goes through this agent" with "An agy runner call goes through this agent when the agy switch is on".
  - Pass the setting from `runner_named`.

- [ ] **Step 5: Run the tests and check that they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/translation tests/test_runner_named.py -q -n auto`
Expected: PASS. `test_stop_kills.py` and `test_studio_try.py` build `AgyRunner` without the keyword and still pass.

- [ ] **Step 6: Commit**

```bash
git add backend/app/core/config.py backend/app/core/agy.py backend/app/translation/agy_runner.py backend/app/translation/pipeline.py backend/tests/translation/test_agy_runner.py backend/tests/test_runner_named.py
git commit -m "feat: agy runner uses the custom agent only when the switch is on"
```

### Task 2: The route and the settings read

**Files:**
- Modify: `backend/app/api/settings.py`
- Test: `backend/tests/api/test_settings_api.py`

**Interfaces:**
- Consumes: `Settings.cli_custom_agent` (Task 1).
- Produces: `PUT /api/settings/cli-custom-agent`, body `{"cli": "agy", "enabled": bool}`. `cli` is typed `Literal["agy"]`, so anything else gets a 422 from Pydantic. It answers `{"cli_custom_agent": {"agy": bool}}`.
- Produces: `GET /api/settings` answers `{"runners": [...], "host": {...}, "cli_custom_agent": {...}}`.

- [ ] **Step 1: Write the failing tests** in `test_settings_api.py`, using the file's `client`, `lan_client` and `app` fixtures.
  - `test_cli_custom_agent_saves_and_applies_at_once(app, client)`: a PUT with `{"cli": "agy", "enabled": True}` gives 200 and `{"cli_custom_agent": {"agy": True}}`. Then `load_settings().cli_custom_agent == {"agy": True}` and `app.state.settings.cli_custom_agent == {"agy": True}`. Then `client.get("/api/settings").json()["cli_custom_agent"] == {"agy": True}`. A second PUT with `False` reads back `{"agy": False}`.
  - `test_cli_custom_agent_is_not_host_only(lan_client)`: a PUT from `lan_client` gives 200, and `lan_client.get("/api/settings").json()["cli_custom_agent"] == {"agy": True}`.
  - `test_cli_custom_agent_refuses_an_unknown_cli(client)`: `{"cli": "codex", "enabled": True}` gives 422, and `load_settings().cli_custom_agent == {}`.
  - `test_other_saves_keep_the_cli_custom_agent(client)`: set it to True. Then make a runners PUT, a LAN-switch PUT and an assistant PUT. `load_settings().cli_custom_agent == {"agy": True}` still holds.
  - `test_settings_read_shows_cli_default_when_unset(client)`: `client.get("/api/settings").json()["cli_custom_agent"] == {}`.

- [ ] **Step 2: Run them and check that they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_settings_api.py -q -k cli_custom_agent`
Expected: FAIL with 404 or 405 and a KeyError on `cli_custom_agent`.

- [ ] **Step 3: Implement it.** Add `class CliAgentBody(BaseModel): cli: Literal["agy"]; enabled: bool`. Write `put_cli_custom_agent` the same way as `put_lan_host_actions`, but without `require_host`. Under `settings_lock`, build the new map as `{**current.cli_custom_agent, body.cli: body.enabled}` (a new dict, never mutated in place), call `save_changes(cli_custom_agent=...)`, and replace `app.state.settings` through `model_copy(update=...)`. Add `"cli_custom_agent": dict(request.app.state.settings.cli_custom_agent)` to `get_settings`.

- [ ] **Step 4: Run the tests and check that they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/api tests/assistant/test_rights.py tests/core/test_security.py -q -n auto`
Expected: PASS. If `test_rights.py` or `test_security.py` list every route, add the new route to the not-host-only side of that list.

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/settings.py backend/tests/api/test_settings_api.py
git commit -m "feat: route to switch a CLI's custom agent"
```

### Task 3: The CLI runners card, and the docs

**Files:**
- Modify: `frontend/src/types.ts` (`SettingsOut`)
- Modify: `frontend/src/services/api.ts`
- Create: `frontend/src/components/settings/CliRunners.tsx`, `frontend/src/components/settings/CliRunners.test.tsx`
- Modify: `frontend/src/pages/settings/PipelinePage.tsx` (`PipelineSection`)
- Modify: `docs/known-limits.md` ("agy bare agent"), `AGENTS.md` ("Where the plan stands")

**Interfaces:**
- Consumes: the route and the `GET /settings` field (Task 2).
- Produces: `SettingsOut.cli_custom_agent: Record<string, boolean>`.
- Produces: `putCliCustomAgent(cli: 'agy', enabled: boolean): Promise<{ cli_custom_agent: Record<string, boolean> }>`.
- Produces: `CliRunners({ initial }: { initial: Record<string, boolean> }): JSX.Element`.

- [ ] **Step 1: Write the failing tests** in `CliRunners.test.tsx`. Mock `putCliCustomAgent`. For the toast, use `mountToaster()` and `findToast()` from `src/test/toast.tsx`.
  - `shows CLI default when agy has no saved value`: render `initial={{}}`. The radiogroup labelled `agy` has `CLI default` with `aria-checked="true"`. The heading `CLI runners` and the footnote text (exact copy from Global Constraints) are shown.
  - `picking Custom agent saves it`: click `Custom agent`. The mock is called once with `('agy', true)`, and `Custom agent` is then checked.
  - `a failed save goes back and shows a toast`: the mock rejects. After the click, `CLI default` is checked again, and the toast reads `Could not change the agent setting.`.
  - `the switch is disabled while a save runs`: the mock returns a pending promise. Both radios are disabled, and a second click sends nothing.
  - `clicking the side already picked sends nothing`.

- [ ] **Step 2: Run them and check that they fail**

Run: `cd frontend && npx vitest run src/components/settings/CliRunners.test.tsx`
Expected: FAIL, with `Failed to resolve import "./CliRunners"`.

- [ ] **Step 3: Implement it.**
  - Add the type field and the service function, `request('PUT', '/api/settings/cli-custom-agent', { cli, enabled })`, next to `putLanHostActions`.
  - Write `CliRunners`:
    - a `PartCard` titled `CLI runners`;
    - a list where each row is divided by `border-t border-rule`, holding the name in `font-semibold` on the left and, on the right, a `role="radiogroup"` with `aria-label` set to the CLI name. Its two `role="radio"` buttons use ModeSwitch's classes, with the selected side `bg-surface text-ink font-medium`;
    - the footnote as `<p className="mt-2 text-meta text-muted">`.
  - Keep a local `const CLIS = ['agy'] as const`. One row per entry.
  - Show the new side optimistically. On failure, go back to the old side and call `showError(detailMessage(err, 'Could not change the agent setting.'))`.
  - Render `<CliRunners initial={data.settings.cli_custom_agent ?? {}} />` in `PipelineSection`, after `RunnerEditor`.

- [ ] **Step 4: Run the tests and check that they pass**

Run: `cd frontend && npx vitest run src/components/settings src/pages/settings && npm run build && npm run lint`
Expected: PASS. Build clean. Lint shows only the three existing warnings.

- [ ] **Step 5: Run the layout check.** The sweep already covers `settings/pipeline` through `SECTION_GROUPS`.

Run: `cd frontend && npx playwright test e2e/layout.spec.ts -g "pipeline"`
Expected: PASS, with the card inside the page in both themes at every sweep width.

- [ ] **Step 6: Write the docs.**
  - `docs/known-limits.md`, in "agy bare agent": the agent is now used only when Settings > Pipeline and runners > CLI runners has agy on Custom agent, and it starts on CLI default, which costs about 24k more input tokens per call. Add no note on the Antigravity terms.
  - `AGENTS.md`: a short status entry at the top of "Where the plan stands" naming the branch, the spec, this plan and the test counts. Its field check is the one in the spec.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/types.ts frontend/src/services/api.ts frontend/src/components/settings/CliRunners.tsx frontend/src/components/settings/CliRunners.test.tsx frontend/src/pages/settings/PipelinePage.tsx docs/known-limits.md AGENTS.md
git commit -m "feat: CLI runners card switches agy's custom agent"
```

### Task 4: Whole-suite check

- [ ] **Step 1:** Run `cd backend && .venv/bin/python -m pytest -n auto -q`. Expected: only the known failures: the four `...differently_spelled_record` Siglus cases, `test_xp3_brute_is_bundled_with_its_license_and_provenance`, and the flakes listed in AGENTS.md, which pass when run alone.
- [ ] **Step 2:** Run `cd frontend && npm test`. Expected: all pass. A known load flake passes when run alone.
- [ ] **Step 3:** Put the final counts in the AGENTS.md entry and commit them with `docs: test counts for the CLI custom agent switch`.
