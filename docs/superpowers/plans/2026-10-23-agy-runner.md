# The `agy` Runner Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A runner kind `agy` for the draft stage that translates a chunk by running the Antigravity CLI with a chosen model, configurable in Settings.

**Architecture:** `AgyRunner` implements the existing `Runner` protocol (`translate(req, on_retry) -> RunnerResult`), so the pipeline, the retranslate route and the job record need no change. Process handling (own process group, tree kill, kill at server exit) moves out of `extracting.py` into `app/core/proc.py` and is shared. `RunnerConfig` gains a kind, and the runner editor gains a Kind choice.

**Tech Stack:** Python 3.13, FastAPI, pydantic 2, pytest; React + Vite + vitest; the `agy` CLI (Antigravity).

**Spec:** `docs/superpowers/specs/2026-10-23-agy-runner-design.md` (extends `docs/superpowers/specs/2026-10-21-game-translator-design.md` 5.1 and 8). Read both.

## Global Constraints

- External programs run with argument lists, never through a shell.
- The agy command is exactly `[agy, "-p", system + "\n\n" + user, "--model", model, "--output-format", "json", "--print-timeout", f"{ceil(timeout_s)}s"]`: no `--add-dir`, no `--dangerously-skip-permissions`, no `--effort`. Working directory: a new empty temporary folder, removed afterwards.
- Success needs exit code 0, `status == "SUCCESS"` and a non-empty `response`. A chunk prompt over `MAX_PROMPT_CHARS = 30_000` characters fails before anything starts with "chunk too long for the command line; lower the chunk size".
- Error messages never contain the prompt (replace it with `<prompt>` before truncating text taken from agy).
- agy timeout default 600 s and parallel default 2 (new agy rows in the editor); API runners keep timeout 120 and everything else about them.
- Author is `f"agy:{model}"`. Token counts come from the envelope's `usage.input_tokens` / `output_tokens`.
- UI copy: plain sentences, no all-caps, no emoji, no cards or shadows.
- Existing `settings.json` files must keep loading: a runner without a `type` is an API runner.

## Review Focus

- **Server exit mid-chunk:** no `agy` process survives. Pinned in Task 1 (`test_kill_live_kills_tracked_processes`) and Task 3 (`test_process_is_tracked_while_running_and_released`).
- **`status: SUCCESS` with an empty `response`** (what a stalled agy returns): the chunk fails and nothing is saved. Pinned in Task 3 (`test_empty_response_is_an_error`).
- **Old `settings.json` runners with no `type` field** keep loading and keep their keys. Pinned in Task 2 (`test_runner_config_without_type_is_an_api_runner`).
- **Japanese, quotes, `%` and newlines in the prompt** reach agy as one argument. Pinned in Task 3 (`test_command_is_one_argument_per_value`); the real check is Task 5.
- **A prompt over the command-line limit** gives the chunk-size message, not an OS error. Pinned in Task 3 (`test_prompt_too_long_fails_before_starting`).

---

### Task 1: Shared process helpers and the agy executable resolver

**Files:**
- Create: `backend/app/core/proc.py`, `backend/app/core/agy.py`
- Modify: `backend/app/extracting.py` (use both; delete the moved code)
- Test: `backend/tests/core/test_proc.py`, `backend/tests/core/test_agy.py`, `backend/tests/test_extracting.py`

**Interfaces:**
- Produces, in `app.core.proc`: `NEW_GROUP: dict` (the `Popen` keyword arguments that start a process in its own group: `creationflags=CREATE_NEW_PROCESS_GROUP` on Windows, `start_new_session=True` elsewhere); `kill_tree(proc: subprocess.Popen) -> None` (unchanged behaviour, including raising `OSError` when `taskkill` fails while the process is still running); `tracked(proc: subprocess.Popen) -> ContextManager[None]` (adds to the module-level `_live` set, discards on exit); `kill_live() -> None` (kills every tracked process, never raises, registered once with `atexit` at import).
- Produces, in `app.core.agy`: `resolve_agy(path: str | None) -> str | None`: `shutil.which(path)` for a non-empty path, else `None`.
- `extracting.py` calls `proc.kill_tree`, `proc.tracked` and `proc.NEW_GROUP` through the module (`from app.core import proc`) so tests patch `app.core.proc.kill_tree` and `app.core.proc._live`.

- [ ] **Step 1: Move the tests.** Move the existing kill-related tests out of `tests/test_extracting.py` (`kill_tree` success / failed-but-exited / failed-but-running, `_kill_live`, the live-set assertions that only concern the helper) into `tests/core/test_proc.py`, renamed `test_kill_tree_*` and `test_kill_live_kills_tracked_processes` (plus: empty set is a no-op; one failing kill does not stop the others). Add `test_tracked_adds_and_discards` (the set holds the process inside the block and not after, also when the block raises). Remaining `test_extracting.py` tests patch `app.core.proc.kill_tree` and `app.core.proc._live` instead of the `app.extracting` names.
- [ ] **Step 2: Write `tests/core/test_agy.py`:** `test_resolve_agy_finds_an_executable` (a tmp `agy` file with mode 755 resolves to its path), `test_resolve_agy_none_for_missing_or_empty` (`None`, `""`, a missing path), and, only on `sys.platform == "win32"` (`skipif`), `test_resolve_agy_adds_exe` (`.../agy` finds `.../agy.exe`).
- [ ] **Step 3: Run** `cd backend && .venv/bin/python -m pytest tests/core/test_proc.py tests/core/test_agy.py tests/test_extracting.py -q`. Expected: FAIL (modules missing).
- [ ] **Step 4: Implement** both modules by moving `_NEW_GROUP`, `_live`, `kill_tree`, `_kill_live` and the `atexit.register` call from `extracting.py` into `proc.py` (same code, public names above), and in `extracting.py` replace the uses, and replace the `Path(settings.agy_path).is_file()` check in `start_extract` and the `settings.agy_path` in `agy_command` with `resolve_agy(settings.agy_path)`.
- [ ] **Step 5: Run** the same files, then the full backend suite (`.venv/bin/python -m pytest -q`). Expected: all pass, no change in the count of extraction tests' behaviour.
- [ ] **Step 6: Commit** `refactor: share the process helpers and resolve agy.exe without its extension`

### Task 2: Runner kinds in the config and the settings API

**Files:**
- Modify: `backend/app/core/config.py` (`RunnerConfig`), `backend/app/api/settings.py`
- Test: `backend/tests/core/test_config.py`, `backend/tests/api/test_settings_api.py`

**Interfaces:**
- Produces: `RunnerConfig.type: Literal["api", "agy"] = "api"`; `RunnerConfig.base_url: str | None = None`; a model validator that raises `ValueError("base_url is required for an api runner")` when `type == "api"` and `base_url` is empty; the existing http(s) check applies only when a `base_url` is given. `/api/settings` and `PUT /api/runners` carry `type`; `has_key` is `false` for an agy runner.
- Key routes: `PUT /api/runners/{name}/key` on an agy runner answers 422 `{"detail": "an agy runner has no key"}`; `DELETE` on one is a no-op 204. `PUT /api/runners` deletes the stored key of a runner that is new, whose `base_url` changed, or whose `type` changed.

- [ ] **Step 1: Write the failing tests:** `test_runner_config_without_type_is_an_api_runner` (a dict with no `type` loads as `api` and keeps its `base_url`); `test_api_runner_requires_base_url`; `test_agy_runner_needs_no_base_url` (`RunnerConfig(name="a", type="agy", model="m")` is valid with `base_url is None`); in the API tests `test_put_agy_runner_round_trips` (PUT then GET shows `type: "agy"`, `base_url: null`, `has_key: false`), `test_set_key_on_an_agy_runner_is_422`, `test_changing_a_runner_to_agy_deletes_its_stored_key` (monkeypatch `delete_key` and record the name).
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/core/test_config.py tests/api/test_settings_api.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** `get_key`/`set_key` stay as they are and are only called with a non-null `base_url` (guard the agy case in `_runners_view`, the key routes and the removal/rebind loop in `put_runners`).
- [ ] **Step 4: Run** the two files, then the full suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat: runner kinds in the config, with agy runners needing no endpoint or key`

### Task 3: AgyRunner and `runner_for`

**Files:**
- Create: `backend/app/translation/agy_runner.py`
- Modify: `backend/app/translation/pipeline.py` (`runner_for`)
- Test: `backend/tests/translation/test_agy_runner.py`, `backend/tests/translation/test_pipeline.py`

**Interfaces:**
- Consumes: Task 1 (`proc.NEW_GROUP`, `proc.kill_tree`, `proc.tracked`, `resolve_agy`); Task 2 (`RunnerConfig.type`); existing `ChunkRequest`, `RunnerResult`, `RunnerError`, `parse_reply` in `app.translation.runners`.
- Produces: `MAX_PROMPT_CHARS = 30_000`; `class AgyRunner` with `__init__(self, config: RunnerConfig, agy_path: str | None, clock: Callable[[], float] = time.monotonic)`, attributes `author`, `name`, `model`, `max_concurrency`, `command(self, prompt: str) -> list[str]`, and `translate(self, req: ChunkRequest, on_retry: RetryHook | None = None) -> RunnerResult`. `runner_for(settings, project, stage) -> Runner`: `AgyRunner(config, resolve_agy(settings.agy_path))` for an agy config, `ApiRunner` as before otherwise.

- [ ] **Step 1: Write the failing tests** in `test_agy_runner.py`, with `subprocess.Popen` and `proc.kill_tree` monkeypatched (a scripted process object with `communicate(timeout)`, `returncode`, `pid`, `poll()`); no real program starts:
  - `test_command_is_one_argument_per_value`: for a prompt containing `「…」`, `"quotes"`, `%f;`, a newline and a space, `command(prompt)` equals `["C:/agy/agy.exe", "-p", prompt, "--model", "gemini-3.8-flash-medium", "--output-format", "json", "--print-timeout", "600s"]` (timeout 600).
  - `test_no_dangerous_flags`: none of `--dangerously-skip-permissions`, `--add-dir`, `--effort` appears.
  - `test_translate_parses_a_fenced_reply_and_usage`: envelope with `response` holding the JSON in a code fence and `usage {input_tokens: 24426, output_tokens: 762}` gives `replies` with the texts and notes, `tokens_in == 24426`, `tokens_out == 762`, `model` and `latency_ms` from the injected clock.
  - `test_empty_response_is_an_error`, and parametrized `test_failures_are_runner_errors` (non-zero exit with stderr, `status: "ERROR"`, stdout that is not JSON, stdout that is a JSON list): each raises `RunnerError`, and the message never contains the prompt.
  - `test_timeout_kills_the_tree_and_raises`: `communicate` raises `subprocess.TimeoutExpired`; `kill_tree` called once with the process; `RunnerError` says "timed out after 600 seconds".
  - `test_prompt_too_long_fails_before_starting`: a prompt of 30,001 characters raises `RunnerError("chunk too long for the command line; lower the chunk size")` and `Popen` is never called.
  - `test_runs_in_an_empty_temp_folder_that_is_removed`: the `cwd` passed to `Popen` is an existing empty directory during the call and gone afterwards.
  - `test_process_is_tracked_while_running_and_released`: during `communicate` the process is in `proc._live`; after `translate` returns or raises it is not.
  - `test_missing_agy_path_is_an_error`: `agy_path=None` raises `RunnerError("set the agy path in Settings")`.
  In `test_pipeline.py`: `test_runner_for_returns_an_agy_runner_for_an_agy_config` (and the existing API-runner test stays green).
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/translation/test_agy_runner.py tests/translation/test_pipeline.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement `agy_runner.py`.** `translate`: build the prompt as `req.system + "\n\n" + req.user`, check the length and the path, then in a `tempfile.TemporaryDirectory()` start `Popen(self.command(prompt), cwd=tmp, stdout=PIPE, stderr=PIPE, text=True, encoding="utf-8", errors="replace", **proc.NEW_GROUP)` inside `with proc.tracked(p)`, call `p.communicate(timeout=timeout_s + 15)`; on `TimeoutExpired` or any other exception call `proc.kill_tree(p)` (never letting a failing kill hide the original error) and re-raise as `RunnerError` where it is a timeout. Parse with `json.loads`, check as in Global Constraints, then `parse_reply(response, req.line_ids)`; an `InvalidReply` becomes `replies = {}` exactly as `ApiRunner` does. Update `runner_for`'s return type to `Runner`.
- [ ] **Step 4: Run** the two files, then the full suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat: an agy runner for the draft stage`

### Task 4: Runner kind in the Settings screen

**Files:**
- Modify: `frontend/src/types.ts` (`RunnerConfig`), `frontend/src/components/settings/RunnerEditor.tsx`
- Test: `frontend/src/components/settings/RunnerEditor.test.tsx`

**Interfaces:**
- Produces: `RunnerConfig.type: 'api' | 'agy'`, `RunnerConfig.base_url: string | null`. `RunnerEditor` rows get a "Kind" select with the options "API" and "agy".

- [ ] **Step 1: Write the failing tests** (API calls mocked as in the existing tests): `a new row defaults to API with timeout 120`; `choosing agy hides the endpoint, JSON mode and key controls and sets timeout 600 and parallel 2` (only if the timeout still holds the API default); `the model field of an agy row says to copy the id from agy models`; `saving an agy row sends type agy, base_url null and the typed model` (`putRunners` receives `{name, type: 'agy', base_url: null, model: 'gemini-3.8-flash-medium', json_mode: true, max_concurrency: 2, timeout_s: 600}`); `a saved API runner renders and saves unchanged`; `an agy runner is listed by name in the stage runner choices` (assert in `PipelineStages.test.tsx` if that component builds its list from the runners prop).
- [ ] **Step 2: Run** `cd frontend && npm test`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** in `RunnerEditor.tsx`: add `type` to `Row` and `toRow`/`toConfigs` (for agy send `base_url: null`), the Kind select, and render the endpoint, JSON mode and `KeyField` only for API rows.
- [ ] **Step 4: Run** `npm test && npm run build && npm run lint`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: choose an agy runner in Settings`

### Task 5: Field check on the real agy (owner and implementer together)

Not code. Record each result in this plan under the step. The owner pulls and restarts the server from the desktop; the implementer drives the API with the owner's token (host-only buttons are the owner's).

- [x] **Step 1: Add the runner.** In Settings add a runner: name `agy-gemini`, kind agy, model `gemini-3.8-flash-medium`, parallel 2, timeout 600. Set the project's draft stage runner to it. Also fix the host `agy_path` if it still lacks `.exe` handling (it should now resolve).
  - Result (2026-10-23, Windows server at `ff3b267`): done through the Settings screen. Choosing agy hid the endpoint, JSON mode and key controls, set timeout 600 and parallel 2, and showed the model hint. The runner saved, appeared in the Draft runner list, and the server shows `stage_runners.draft = agy-gemini`. The saved `agy_path` without `.exe` resolved: both runs below started.
- [x] **Step 2: Run draft on one short untranslated scene** (for example `dc5_pro19601020b.ks.scn`). Expected: lines reach `drafted`, placeholders and ruby handling intact. Record the time per chunk, the tokens, the notes, the length of each chunk's prompt (`len(system + "\n\n" + user)`, a real data point for the 30,000-character cap), and any chunk that failed and why.
  - Result: two scenes, no chunk failed, 0 retries. Clean lines are accepted by the run, so they ended `accepted` rather than `drafted`.
    - `dc5_com19601024d.ks.scn`, 51 lines, 2 chunks: 41.5 s (30 lines, 25,763 tokens in, 4,731 out) and 29.7 s (21 lines, 2,062 in, 2,699 out). All QC-clean, 2 notes (a nickname and an idiom choice).
    - `dc5_pro19601020a6.ks.scn`, 70 lines, 3 chunks, about 40 s per chunk on average, 21,735 tokens in and 13,113 out in total. All QC-clean. The 4 ruby lines came out right: readings stripped, names correct, and 2 notes say what was done with the ruby.
    - The first chunk of a run reports about 25.8K input tokens and later ones about 2K, so agy's roughly 24K overhead looks cached after the first call.
    - Prompt length was not recorded: the app does not log it. Add it to the Run log if the 30,000-character cap needs a real data point.
- [x] **Step 3: Stop during a chunk.** Start a larger scene, press Stop while agy runs. Expected: the in-flight chunk finishes (typically well under a minute), its lines are saved, the job ends `cancelled`, and no agy remains once it has.
  - Result: `dc5_pro19601020a5.ks.scn` (206 lines, 7 chunks). Stop sent 8.6 s after chunk 1 went out; the job showed `cancelled` at once. Chunk 1 returned at about 42 s (30 lines, 25,799 tokens in, 4,836 out) and its lines were saved as `drafted`. Chunks 2 to 7 never started. The owner watched Task Manager: agy was gone after about 40 s, with nothing left over.
- [x] **Step 4: A prompt with quotes and `%` codes.** Run a scene whose lines contain `%`-codes or quotes. Expected: no argument-parsing error from agy.
  - Result: partly covered. No source line in DC5 holds a `%` code or an ASCII quote, so the `%` case was not run on real data. Every prompt still carried JSON double quotes, Japanese quotes and newlines, and all 6 chunks of the runs above ran with no argument-parsing error. The `%` case stays covered by `test_command_is_one_argument_per_value`.
  - Cleanup: the 30 `drafted` lines from Step 3 were discarded (PATCH with an empty translation) at the owner's request. The 121 lines accepted in Steps 2 stay.
