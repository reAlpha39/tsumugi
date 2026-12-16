# Codex runner with a content guard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A `codex` runner type that drives `codex exec` on the owner's ChatGPT login, a per-CLI content guard (off by default) that keeps explicit prompts away from a CLI, and Codex plan usage in the nav usage panel.

**Architecture:** `CodexRunner` mirrors `AgyRunner` (temp folder, tracked process, prompt on stdin). The guard is a check at the top of each CLI runner's `translate` that raises a `RunnerError(reason="blocked")` marked `guarded`; `_solve` treats a guarded block by trying less context on the same runner before the Fallback runner. Usage reuses `AgyUsageService` with a second reader that talks to `codex app-server`.

**Tech Stack:** Python 3.12, FastAPI, pytest; React, TypeScript, Vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-15-codex-runner-design.md`

## Global Constraints

- Every subprocess gets an argument list, never a shell (AGENTS.md).
- Codex command, exactly: `<codex> exec --json -s read-only --ephemeral --ignore-user-config --ignore-rules --skip-git-repo-check -o <tmp>/reply.txt -m <model> [-c model_reasoning_effort=<effort>] -c web_search=disabled --disable shell_tool --disable apps --disable plugins --disable browser_use --disable browser_use_external --disable computer_use --disable image_generation --disable in_app_browser --disable view_image --disable skill_search --disable tool_suggest --disable sleep_tool -`. No `-c` value carries quotes.
- Reasoning: `default` sends no `-c model_reasoning_effort`; `off` sends `minimal`; `low`, `medium`, `high` as they are.
- Guard: `cli_content_guard: dict[str, bool]`, a missing key is **off** for every CLI. CLIs: `"agy"`, `"codex"`.
- Guard check: `is_explicit(f"{req.system}\n\n{req.user}")` with the word list moved unchanged from `context_evidence.py`.
- Guard error message: `"kept from <cli> by the content guard"`; final failure text for a line: `"Kept from <runner name> by the content guard"`.
- Guarded log line in `_solve`: `"The content guard kept the prompt from <runner>. Retrying <lines> with <step label>"`; hand-off: `"The content guard kept the prompt from <runner> for <lines>. Sending it to <fallback> with the full prompt, <n> characters"`.
- Footnote copy (CLI runners card, second line): "The content guard keeps prompts with explicit words away from the CLI, retrying with less context and then sending them to the Fallback runner. It does not cover the assistant chat or agent extraction."
- Codex usage limit names: 300 minutes "Five-hour", 10,080 "Weekly", else "<n> days" when divisible by 1,440, else "<n> hours".
- Codex is not offered to the assistant chat or Let an agent extract.
- UI rules (AGENTS.md): no gradients, shadows, emoji or all-caps labels.

## Review Focus

- A Codex runner whose `codex_path` is unset or wrong: the call must fail with a message naming the setting, never a Python traceback. (Task 3 test `test_runner_named_codex_without_path`.)
- A guarded chunk with no Fallback runner on a long h-scene: the run must keep going (no "blocks every prompt" halt) and each line ends with the guard's failure text. (Task 2 test `test_guarded_blocks_do_not_halt_without_fallback`.)
- Codex prints its reply file empty or never writes it (killed, crashed, refused): a failure with Codex's stderr, prompt hidden. (Task 3 test `test_missing_reply_file_is_failed`.)
- Japanese and quotes in the prompt on Windows: the prompt goes through stdin as UTF-8 and never on the command line. (Task 3 test `test_prompt_goes_to_stdin_not_argv`.)
- `codex app-server` that never answers or prints a notification first: the usage read times out and kills it, and skips non-reply lines. (Task 4 tests `test_usage_skips_notifications`, `test_usage_kills_a_silent_server`.)

---

### Task 1: Shared word list, guard switch and agy guard

**Files:**
- Create: `backend/app/translation/explicit.py`
- Modify: `backend/app/translation/context_evidence.py` (import `H_FILE`, `HEARTS`, `EXPLICIT`, `is_explicit` from the new module; delete the moved definitions; keep `_is_explicit` callers working by renaming them to `is_explicit`)
- Modify: `backend/app/translation/runners.py:83-92` (`RunnerError` gains `guarded: bool = False`)
- Modify: `backend/app/core/config.py` (`Settings.cli_content_guard`)
- Modify: `backend/app/translation/agy_runner.py` (`AgyRunner(..., guard: bool = False)`)
- Modify: `backend/app/translation/pipeline.py:2088-2094` (`runner_named` passes the guard)
- Modify: `backend/app/api/settings.py` (`PUT /cli-content-guard`, `GET /settings` field)
- Test: `backend/tests/translation/test_explicit.py`, `backend/tests/translation/test_agy_runner.py`, `backend/tests/test_runner_named.py`, `backend/tests/api/test_cli_content_guard_api.py`

**Interfaces:**
- Produces: `app.translation.explicit.is_explicit(text: str) -> bool`; `app.translation.explicit.guard_error(cli: str) -> RunnerError` (reason `"blocked"`, `guarded=True`, message `"kept from <cli> by the content guard"`); `RunnerError.guarded: bool`; `Settings.cli_content_guard: dict[str, bool]`; `CLI_TYPES = ("agy", "codex")` in `app/core/config.py`; `AgyRunner.__init__(config, agy_path, clock=..., *, custom_agent=False, guard=False)`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/translation/test_explicit.py
def test_is_explicit_matches_words_and_hearts():
    assert is_explicit("「あっ♥」")
    assert is_explicit("中出しして")
    assert not is_explicit("おはよう、先輩。")

def test_guard_error_is_a_guarded_block():
    e = guard_error("codex")
    assert (e.reason, e.guarded, str(e)) == ("blocked", True, "kept from codex by the content guard")

# tests/translation/test_agy_runner.py (add)
def test_guard_on_raises_before_starting_agy(monkeypatch):
    started = []
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: started.append(a) or FakeProc())
    runner = AgyRunner(RunnerConfig(name="a", type="agy", model=MODEL), AGY, guard=True)
    with pytest.raises(RunnerError) as info:
        runner.translate(ChunkRequest(system="s", user="1: 射精した", line_ids=(1,)))
    assert info.value.guarded and info.value.reason == "blocked" and not started

def test_guard_off_sends_the_same_prompt(...):  # same prompt, guard=False: Popen is called
def test_guard_on_lets_a_clean_prompt_through(...):  # guard=True, REQ: Popen is called

# tests/test_runner_named.py (add)
def test_runner_named_guard_defaults_off(...):  # settings with no cli_content_guard: AgyRunner._guard is False
def test_runner_named_passes_the_guard(...):    # cli_content_guard={"agy": True}: _guard is True

# tests/api/test_cli_content_guard_api.py
def test_put_saves_and_returns_values(client):   # PUT {"cli": "codex", "enabled": True} -> 200, {"cli_content_guard": {"codex": True}}; GET /api/settings shows it; settings.json holds it
def test_put_from_lan_session_is_allowed(lan_client):  # 200
def test_put_refuses_unknown_cli(client):        # {"cli": "gemini"} -> 422
```

Model the API tests on the existing custom agent switch tests (`grep -rl cli-custom-agent backend/tests/api`).

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_explicit.py tests/translation/test_agy_runner.py tests/test_runner_named.py tests/api/test_cli_content_guard_api.py -q`
Expected: FAIL (import errors, unknown `guard` argument, 404 route).

- [ ] **Step 3: Implement**

- `explicit.py`: move `H_FILE`, `HEARTS`, `EXPLICIT` (with their `ponytail:` comment) unchanged; `is_explicit` is today's `_is_explicit`; add `guard_error`.
- `RunnerError.__init__(..., guarded: bool = False)` stores `self.guarded`.
- `config.py`: `CLI_TYPES = ("agy", "codex")`; `cli_content_guard: dict[str, bool] = Field(default_factory=dict)` with the comment "one value per CLI runner type; True keeps prompts with explicit words from that CLI; a missing key is off".
- `AgyRunner.translate`: first statement, `if self._guard and is_explicit(f"{req.system}\n\n{req.user}"): raise guard_error("agy")`.
- `runner_named`: `guard=settings.cli_content_guard.get("agy", False)`.
- Route: `PUT /cli-content-guard`, body `{cli: Literal["agy", "codex"], enabled: bool}`, same shape as `put_cli_custom_agent` (not host-only, saves through `save_changes`, updates `app.state.settings`), returns `{"cli_content_guard": {...}}`. `GET /settings` returns `cli_content_guard` beside `cli_custom_agent`.

- [ ] **Step 4: Run tests to verify they pass**

Run: same command as Step 2, plus `.venv/bin/python -m pytest tests/translation -k context -q` (Context line still uses the moved list).
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/explicit.py backend/app/translation/context_evidence.py backend/app/translation/runners.py backend/app/core/config.py backend/app/translation/agy_runner.py backend/app/translation/pipeline.py backend/app/api/settings.py backend/tests
git commit -m "feat: content guard switch for CLI runners"
```

---

### Task 2: Guarded blocks in the pipeline

**Files:**
- Modify: `backend/app/translation/pipeline.py` (`_call_once` around line 431, `_hand_off` around line 765, `_solve` around lines 841-906)
- Test: `backend/tests/translation/test_pipeline_guard.py`

**Interfaces:**
- Consumes: `RunnerError.guarded`, `guard_error` (Task 1).
- Produces: no new names; behaviour only.

- [ ] **Step 1: Write the failing tests**

Use the pipeline test helpers the blocked-ladder tests use (`grep -rln "blocked_steps\|BLOCKED_STEPS" backend/tests/translation`), with a fake stage runner that raises `guard_error("codex")` when its prompt holds a marker word and answers otherwise, and a fake fallback that answers everything.

```python
def test_guarded_context_word_is_answered_on_a_less_context_step():
    # the listed word sits only in a history line; the stage runner answers on the first BLOCKED_STEPS step
    # assert: no fallback call; replies carry the step's answered_with; log has "The content guard kept the prompt from fake"

def test_guarded_chunk_goes_to_fallback_after_the_steps():
    # the listed word sits in an asked line: every step is guarded
    # assert: fallback called once with the original full request; log hand-off text starts "The content guard kept the prompt from fake for"

def test_provider_block_keeps_fallback_first():
    # runner raises RunnerError("x", reason="blocked") (not guarded) with a fallback set
    # assert: fallback called before any step request is built (today's order)

def test_guarded_blocks_do_not_move_the_blocked_streak():
    # 31 guarded calls in one run; assert run.streaks.halted is not set

def test_guarded_blocks_do_not_halt_without_fallback():
    # no fallback, 40 single explicit lines; assert the run finishes, each line fails with "Kept from fake by the content guard"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_pipeline_guard.py -q`
Expected: FAIL (fallback called first; streak halts; agy failure text).

- [ ] **Step 3: Implement**

- `_call_once`: `elif e.reason == "blocked" and not e.guarded:` before `run.streaks.blocked(...)`.
- `_hand_off`: when `kind == "blocked"` and `error.guarded`, use the guarded hand-off text from Global Constraints and the sentence `"(Answered by <fallback>: the content guard kept the prompt from <runner>.)"`.
- `_solve`, in the `error.reason == "blocked"` branch: `guarded = error.guarded`; hand off first only when `fallback and not guarded`; the step log text uses the guarded wording when the step's error is guarded; after the steps loop, when `guarded` (the last error still guarded) and `fallback`, call `_hand_off` with the original `request` (return its tuple, else set `fallback_error` as the non-blocked branch does); the single-line failure text is `f"Kept from {run.runner.name} by the content guard"` when the last error is guarded, else today's text.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/translation -q -n auto`
Expected: PASS (new tests and every existing blocked-ladder test).

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/pipeline.py backend/tests/translation/test_pipeline_guard.py
git commit -m "feat: guarded blocks try less context before the fallback"
```

---

### Task 3: Codex runner type

**Files:**
- Create: `backend/app/core/codex.py` (`NO_CODEX = "set the Codex path in Settings"`, `CodexPathError`, `resolve_codex(path) -> str | None` via `shutil.which`)
- Create: `backend/app/translation/codex_runner.py`
- Modify: `backend/app/core/config.py` (`RunnerConfig.type: Literal["api", "agy", "codex"]`; `Settings.codex_path: str | None = None`)
- Modify: `backend/app/translation/pipeline.py` (`runner_named`, `prompt_limit`)
- Modify: `backend/app/api/settings.py` (host view and `PUT /host` carry `codex_path`, add it to `_CLEARABLE`; key routes refuse codex; `put_runners` keeps batch and structured output API-only)
- Modify: `backend/app/assistant/engine.py:97` (`resolve_chat_runner` refuses a codex runner: `AssistantRunnerError('A Codex runner cannot be used for the assistant.')`)
- Modify: `backend/app/extracting.py:296` (a codex runner is refused for agent extraction with a 422-style message the route already uses for bad runners)
- Modify: `backend/app/overview_usage.py:52` (`"subscription"` when kind is `agy` or `codex`)
- Test: `backend/tests/translation/test_codex_runner.py`, `backend/tests/test_runner_named.py`, `backend/tests/api/` (settings and key route tests beside the existing ones), `backend/tests/test_overview_usage.py`

**Interfaces:**
- Consumes: `is_explicit`, `guard_error` (Task 1).
- Produces: `CodexRunner(config: RunnerConfig, codex_path: str | None, clock=time.monotonic, *, guard: bool = False)`, `author = f"codex:{config.model}"`; `CodexRunner.command(reply_path: str) -> list[str]`; `QUOTA_TEXT = "hit your usage limit"`; `resolve_codex(path: str | None) -> str | None`.

- [ ] **Step 1: Write the failing tests**

Follow `test_agy_runner.py`'s `FakeProc` pattern; the fake writes `reply.txt` into the `cwd` it is given when `communicate` runs.

```python
def test_command_has_every_flag_and_no_prompt():
    argv = CodexRunner(cfg(reasoning="medium"), CODEX).command("/tmp/x/reply.txt")
    assert argv[:2] == [CODEX, "exec"] and argv[-1] == "-"
    for flag in ("--json", "--ephemeral", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check"):
        assert flag in argv
    assert argv[argv.index("-s") + 1] == "read-only"
    assert "model_reasoning_effort=medium" in argv and "web_search=disabled" in argv
    assert [argv[i + 1] for i, a in enumerate(argv) if a == "--disable"] == [
        "shell_tool", "apps", "plugins", "browser_use", "browser_use_external", "computer_use",
        "image_generation", "in_app_browser", "view_image", "skill_search", "tool_suggest", "sleep_tool"]

def test_reasoning_mapping():  # default -> no model_reasoning_effort arg; off -> "model_reasoning_effort=minimal"
def test_prompt_goes_to_stdin_not_argv():  # communicate(input=...) receives "sys\n\n「こんにちは」\"x\""; no argv element contains it
def test_reply_file_and_usage_are_read():
    # stdout: thread.started, turn.started, item.completed, turn.completed with usage {"input_tokens": 9713, "output_tokens": 16}
    # reply.txt: '{"1": "Hello", "2": "Bye"}'
    # assert replies, tokens_in == 9713, tokens_out == 16, model == MODEL
def test_missing_reply_file_is_failed():  # exit 0, no reply.txt -> RunnerError reason "failed", prompt text not in message
def test_nonzero_exit_hides_the_prompt():  # stderr echoes the prompt -> "<prompt>" in message
def test_usage_limit_is_quota():  # stderr "You've hit your usage limit. Try again at 3:14 PM." -> reason "quota"
def test_refusal_is_blocked():  # reply.txt "I can't help with that." -> reason "blocked", not guarded
def test_guard_on_raises_before_starting():  # guard=True, explicit prompt -> guarded, Popen not called
def test_timeout_kills_the_tree():  # communicate raises TimeoutExpired -> reason "timeout", proc.kill_tree called

# tests/test_runner_named.py
def test_runner_named_builds_codex():  # type codex, codex_path resolvable -> CodexRunner, guard from cli_content_guard["codex"]
def test_runner_named_codex_without_path():  # codex_path None -> CodexPathError with NO_CODEX
def test_prompt_limit_is_none_for_codex():

# api
def test_put_key_refuses_codex_runner():  # 422 "a codex runner has no key"
def test_host_saves_and_clears_codex_path():
def test_codex_runner_refuses_batch_and_structured_output():  # 422 each

# assistant / extract / overview
def test_assistant_refuses_codex_runner():
def test_overview_codex_cost_label_is_subscription():
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_codex_runner.py tests/test_runner_named.py tests/test_overview_usage.py tests/api -q -n auto`
Expected: FAIL (module missing, literal refuses `codex`).

- [ ] **Step 3: Implement**

- `CodexRunner.translate`: guard check first; `codex_path is None` raises `RunnerError(NO_CODEX)`; in a `TemporaryDirectory(ignore_cleanup_errors=True)`, `Popen(self.command(<tmp>/reply.txt), cwd=tmp, stdin=PIPE, stdout=PIPE, stderr=PIPE, text=True, encoding="utf-8", errors="replace", **proc.NEW_GROUP)`, `communicate(input=prompt, timeout=timeout_s + KILL_GRACE_S)` under `proc.tracked`; on timeout or any error stop the tree as `agy_runner._stop` does (import it, do not copy).
- Usage: the last stdout line whose JSON `type` is `turn.completed`; `usage.input_tokens`, `usage.output_tokens`.
- Errors: reuse `agy_runner._error` for prompt hiding (import); quota when `QUOTA_TEXT` is in stderr or stdout (case-insensitive), `reset_s=None`; refusal with `agy_runner.REFUSAL`; empty or missing reply is `"codex returned an empty response"`, reason `"failed"` (or `"timeout"` by elapsed time, as agy).
- Parse with `parse_reply(text, req.line_ids, review=req.review, note_optional=req.note_optional, restore=req.restore)`; an unreadable reply raises as agy's `NO_USABLE_ENTRY` path does (message `"codex reply had no usable entry"`).

- [ ] **Step 4: Run tests to verify they pass**

Run: same as Step 2.
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app backend/tests
git commit -m "feat: codex runner type"
```

---

### Task 4: Codex usage read

**Files:**
- Create: `backend/app/codex_usage.py`
- Modify: `backend/app/main_app.py:42` (`app.state.codex_usage = AgyUsageService(read=read_codex_usage)`)
- Modify: `backend/app/api/settings.py` (`GET /codex-usage?refresh=`)
- Test: `backend/tests/test_codex_usage.py`, `backend/tests/api/test_codex_usage_api.py`

**Interfaces:**
- Consumes: `UsageSnapshot`, `UsageGroup`, `UsageLimit`, `UsageReadError`, `AgyUsageService` from `app/agy_usage.py`; `resolve_codex` (Task 3).
- Produces: `read_codex_usage(path: str) -> list[UsageGroup]`; `parse_rate_limits(result: dict) -> list[UsageGroup]`; `READ_TIMEOUT_S = 30`.

- [ ] **Step 1: Write the failing tests**

```python
REPLY = {"rateLimitsByLimitId": {"codex": {"limitId": "codex", "limitName": None,
    "primary": {"usedPercent": 60, "windowDurationMins": 300, "resetsAt": 1798594430},
    "secondary": {"usedPercent": 12.5, "windowDurationMins": 10080, "resetsAt": 1799000000}}}}

def test_parse_rate_limits():
    [group] = parse_rate_limits(REPLY)
    assert group.name == "Codex"
    assert [(l.name, l.remaining_percent) for l in group.limits] == [("Five-hour", 40.0), ("Weekly", 87.5)]
    assert group.limits[0].resets_at == datetime.fromtimestamp(1798594430, timezone.utc)

def test_null_window_is_left_out():  # secondary None -> one limit
def test_window_names():  # 43200 -> "30 days", 120 -> "2 hours"
def test_named_limit_group():  # limitName "GPT-6" -> group "Codex GPT-6"
def test_unreadable_reply_raises_usage_read_error():  # {} -> UsageReadError
def test_usage_skips_notifications():
    # fake app-server stdout: init reply (id 1), a remoteControl/status/changed notification, reply id 2 -> parsed groups
def test_usage_kills_a_silent_server():  # reader that never prints -> UsageReadError after READ_TIMEOUT_S (patched small); kill_tree called
def test_usage_sends_initialize_initialized_and_read():  # stdin lines in order: id 1 initialize with clientInfo, {"method": "initialized"}, id 2 account/rateLimits/read

# api
def test_codex_usage_route_returns_snapshot(client):  # app.state.codex_usage stubbed -> 200 with groups
def test_codex_usage_without_path(client):  # codex_path None -> the same empty answer agy-usage gives without agy_path
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_codex_usage.py tests/api/test_codex_usage_api.py -q`
Expected: FAIL (module missing).

- [ ] **Step 3: Implement**

- `read_codex_usage`: `resolve_codex(path)` or raise `UsageReadError("Codex is not found at the Codex path")`; `Popen([codex, "app-server"], stdin/stdout PIPE, text, utf-8, **proc.NEW_GROUP)` under `proc.tracked`; write the three JSON lines; read stdout lines on a reader thread until a line with `"id": 2`, with `READ_TIMEOUT_S`; always kill the tree after (use `agy_usage._stop`). An `error` member in the reply raises `UsageReadError("Codex returned no usage")`.
- `parse_rate_limits`: one group per `rateLimitsByLimitId` value (fall back to `rateLimits` when the map is missing), limits from `primary` then `secondary`, names per Global Constraints, `remaining_percent = round(100 - usedPercent, 2)` clamped to 0..100.
- Route mirrors `get_agy_usage` with `codex_path` and `app.state.codex_usage`.

- [ ] **Step 4: Run tests to verify they pass**

Run: same as Step 2, plus `tests/test_agy_usage.py tests/api/test_agy_usage_api.py`.
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/codex_usage.py backend/app/main_app.py backend/app/api/settings.py backend/tests
git commit -m "feat: read codex plan usage"
```

---

### Task 5: Frontend runner type, pickers and Codex path

**Files:**
- Modify: `frontend/src/types.ts` (`RunnerConfig.type: 'api' | 'agy' | 'codex'`; `HostSettings.codex_path: string | null`; `SettingsOut.cli_content_guard: Record<string, boolean>`)
- Modify: `frontend/src/components/common/runnerType.ts` (`RunnerType = 'agy' | 'codex' | 'api'`)
- Modify: `frontend/src/components/common/RunnerChoices.tsx` (groups AGY, CODEX, API; tag text `CODEX`)
- Modify: `frontend/src/components/settings/runners/runnerForm.ts`, `RunnerFormFields.tsx`, `RunnerTable.tsx`
- Modify: `frontend/src/components/settings/AssistantSettingsForm.tsx`, `frontend/src/components/projects/ExtractAgentControls.tsx` (filter `r.type !== 'codex'` before building choices)
- Modify: `frontend/src/components/settings/HostAccess.tsx` (Codex path field under agy path)
- Test: the `.test.tsx` beside each file

**Interfaces:**
- Consumes: backend fields from Tasks 1, 3.
- Produces: `RunnerType` with `'codex'`; `withKind(draft, 'codex')`.

- [ ] **Step 1: Write the failing tests**

```ts
// runnerForm.test.ts
test('switching to codex keeps reasoning and drops endpoint, key and batch', () => {
  const d = withKind({ ...apiDraft, reasoning: 'high', batch: true }, 'codex')
  expect(d).toMatchObject({ type: 'codex', reasoning: 'high', batch: false, key: '' })
})
test('codex toUpdate sends no endpoint and keeps reasoning', () => {
  expect(toUpdate({ ...codexDraft, reasoning: 'low' }, null)).toMatchObject({ type: 'codex', base_url: null, reasoning: 'low', batch: false, structured_output: false })
})
test('codex draft needs no endpoint', () => expect(validateDraft({ ...codexDraft, base_url: '' }, []).base_url).toBeUndefined())
// RunnerFormFields.test.tsx: type select has an option "Codex CLI"; with codex picked, Reasoning shows, Endpoint/JSON/Batch/key do not; the model hint reads "The Codex model id, for example gpt-6-luna."
// RunnerChoices.test.tsx: groups render AGY, CODEX, API in order; the tag reads CODEX for a codex runner
// RunnerTable.test.tsx: a codex runner's name cell reads "CODEX"
// AssistantSettingsForm.test.tsx and ExtractAgentControls.test.tsx: a codex runner is not an option
// HostAccess.test.tsx: Codex path saves as codex_path and an empty field sends null
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/components/settings src/components/common src/components/projects/ExtractAgentControls.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implement**

- `withKind`: `codex` behaves as `agy` for timeout, parallel, endpoint, key and batch, but keeps `reasoning`. `toUpdate` for codex: `{ ...common, type: 'codex', base_url: null, json_mode: true, structured_output: false, reasoning: draft.reasoning, batch: false }`.
- `RunnerFormFields`: option `<option value="codex">Codex CLI</option>`; Reasoning field shows for `api` and `codex`.
- `RunnerTable` name cell: `'CODEX'` for codex.
- HostAccess hint: "Full path to codex.exe, or codex if it is on PATH. Codex runners and the usage panel use it."

- [ ] **Step 4: Run tests to verify they pass**

Run: same as Step 2, then `npm run build`.
Expected: PASS, build clean.

- [ ] **Step 5: Commit**

```bash
git add frontend/src
git commit -m "feat: codex runner type in the runner editor and pickers"
```

---

### Task 6: Content guard switch and Codex usage in the UI

**Files:**
- Modify: `frontend/src/services/api.ts` (`putCliContentGuard(cli: 'agy' | 'codex', enabled: boolean)`, `getCodexUsage(refresh = false)`; widen nothing else)
- Modify: `frontend/src/components/settings/CliRunners.tsx`, `frontend/src/pages/settings/PipelinePage.tsx:41`
- Modify: `frontend/src/components/layout/AgyUsage.tsx`
- Modify: `frontend/e2e/layout.spec.ts` only if the CLI runners card is not already swept (it is on Pipeline and runners; check the two-row card fits)
- Test: `CliRunners.test.tsx`, `AgyUsage.test.tsx`

**Interfaces:**
- Consumes: `PUT /api/settings/cli-content-guard`, `GET /api/settings/codex-usage`, `SettingsOut.cli_content_guard`, `HostSettings.codex_path`.
- Produces: `CliRunners({ agent, guard }: { agent: Record<string, boolean>; guard: Record<string, boolean> })`.

- [ ] **Step 1: Write the failing tests**

```ts
// CliRunners.test.tsx
test('rows are agy then codex; only agy has the custom agent switch', ...)
test('the content guard switch shows the saved value, off when missing', ...)
test('turning the guard on sends putCliContentGuard("codex", true)', ...)
test('a failed save goes back and shows a toast', ...)  // findToast()
test('the footnote names what the guard does not cover', ...)  // the Global Constraints copy
// AgyUsage.test.tsx
test('the panel shows agy groups, then a Codex heading with its groups', ...)
test('refresh reads both', ...)  // getAgyUsage(true) and getCodexUsage(true)
test('a Codex read error shows on the Codex part only', ...)
test('no Codex part when the Codex read reports no path', ...)  // the empty answer from Task 4
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/components/settings/CliRunners.test.tsx src/components/layout/AgyUsage.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implement**

- `CliRunners`: `CLIS = ['agy', 'codex']`; each row: name, the agent radio group for agy only, then a "Content guard" switch (`role="switch"`, `aria-checked`, label "Content guard", 6px control radius, no shadow) that saves at once, goes back and calls `showError(detailMessage(err, 'Could not change the content guard.'))` on failure, disabled while any save runs. Second footnote line per Global Constraints.
- `PipelinePage`: `<CliRunners agent={data.settings.cli_custom_agent ?? {}} guard={data.settings.cli_content_guard ?? {}} />`.
- `AgyUsage`: read both snapshots in parallel (`Promise.allSettled`); keep each part's state separate; render the Codex part under a `Codex` heading in the same table style; the rail button stays one.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npm test && npm run build && npm run lint && npx playwright test e2e/layout.spec.ts -g "settings Pipeline and runners"`
Expected: PASS; lint shows only the three existing warnings.

- [ ] **Step 5: Commit**

```bash
git add frontend
git commit -m "feat: content guard switch and codex usage in the UI"
```

---

### Task 7: Docs and full checks

**Files:**
- Modify: `docs/known-limits.md` (new "Codex runner" section, items from the spec's Docs part)
- Modify: `tools/README.md` (install Codex on the Windows box, `codex login`, set Codex path)
- Modify: `AGENTS.md` (status entry; Runners line mentions codex)

- [ ] **Step 1: Write the docs** per the spec's "Docs" section.
- [ ] **Step 2: Full runs**

Run: `cd backend && .venv/bin/python -m pytest -n auto -q` and `cd frontend && npm test && npm run build && npm run lint && npm run e2e`
Expected: backend passes except the known Siglus failures, `test_xp3_brute_is_bundled_with_its_license_and_provenance` and the known flakes; frontend clean; e2e passes except the known narrow-log failure.

- [ ] **Step 3: Commit**

```bash
git add docs AGENTS.md tools/README.md
git commit -m "docs: codex runner and content guard"
```
