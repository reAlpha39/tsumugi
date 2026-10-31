# X3a: Let an agent extract on an API runner (backend) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let an agent extract runs on any runner chosen per project: agy as today (optionally with a model), or an API runner driving a fixed, code-enforced tool set with Approval/Yolo for downloaded programs.

**Architecture:**
- A new package `backend/app/extract_agent/` holds the API agent: path rules, the network fetch, the file tools, the program runner, the approval gate and the chat loop.
- `extracting.py` keeps the job's shell (start, status, game-folder snapshot, report, after-run checks, import) and picks agy or the API loop from `stage_runners["extract"]`.
- Approval state lives in `Job.summary["approval"]`; the worker polls it, as it polls a Stop.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy/SQLite, httpx, pytest.

**Spec:** `docs/superpowers/specs/2026-10-31-api-agent-extract-design.md`

## Global Constraints

- Every subprocess gets an argument list, never a shell (AGENTS.md).
- Never store or log the access token or an API key; scrub both from every event and every tool result sent back (`app.assistant.scrub.scrub`).
- Agy stays the default: with `stage_runners["extract"]` unset, the job and its command line are exactly today's.
- Limits from the spec: 30-minute run (`EXTRACT_TIMEOUT_S`); 300 tool calls; newest 20 tool results whole, older ones cut to 500 characters plus a trimmed mark; `list_dir` first 500 entries; `read_file` text 20,000 characters, binary 4,096 bytes; `write_file` 200,000 characters; `fetch_url` text 20,000 characters; `download` 500 MB; redirects at most 5 hops; `run` default timeout 10 minutes; `run` output to the model the last 20,000 characters.
- Write tools write only under `agent-extract\` and `dump\`. Read tools read only the game folder, `settings.tool_dir`, `settings.user_tools_dir` (when set), `agent-extract\` and `dump\`. A path through a link or junction is refused (reuse `app.extract_checks._is_link`).
- A program runs only from the tools folder, the user tools folder or `agent-extract\downloads\`.
- Approval is keyed by SHA-256. Allow covers that hash, whatever the arguments, for the rest of the run. Bundled tools never ask. Changing `extract_mode` needs `require_host_action`; answering a card needs `require_host_action`.
- Tests first; each new rule gets a passing and a failing test. Commit messages `<type>: <description>`.

## Review Focus

1. **A path that escapes through a junction, `..`, a drive-relative path (`E:foo`) or a UNC path (`\\host\share`).** Expected: refused before any file is touched. Pinned in Task 1.
2. **A redirect from a public URL to `http://127.0.0.1:8765/api/...` or `http://192.168.1.1/`.** Expected: refused on that hop, with nothing fetched from it. Pinned in Task 2.
3. **A Stop pressed while an approval card waits.** Expected: the run ends `cancelled` at once, the card is marked `cancelled`, and the program never runs. Pinned in Task 5.
4. **A model that keeps calling tools past 300, or a provider error mid-run.** Expected: the run ends `failed` with a clear log line, `dump\` is not imported, and the after-run report and checks still run. Pinned in Task 6.
5. **A `stage_runners["extract"]` naming a runner since removed from Settings, or a batch runner.** Expected: 409 at start, no job made. Pinned in Task 7.

---

### Task 1: Path rules

**Files:**
- Create: `backend/app/extract_agent/__init__.py` (empty), `backend/app/extract_agent/paths.py`
- Test: `backend/tests/extract_agent/__init__.py` (empty), `backend/tests/extract_agent/test_paths.py`

**Interfaces:**
- Produces:
  - `class PathRefused(ValueError)`.
  - `@dataclass(frozen=True) class Roots`: `work: Path` (`agent-extract\`), `dump: Path`, `game: Path`, `tools: Path`, `user_tools: Path | None`.
    - `.readable -> tuple[Path, ...]`
    - `.writable -> tuple[Path, ...]` (work, dump)
    - `.downloads -> Path` (work / "downloads")
  - `resolve(roots: Roots, raw: str, *, write: bool = False) -> Path`. A relative path is taken against `roots.work`. Raises `PathRefused` for anything outside the allowed roots, or with a link or junction at any level below the root it falls under.
  - `runnable(roots: Roots, raw: str) -> tuple[Path, bool]`. Returns the program path and `asks`: True for a file under downloads, False for one under the tools folders. Raises `PathRefused` otherwise, or when it is not an existing file.
  - `check_args(roots: Roots, args: list[str]) -> None`. The spec's best-effort check: an argument that is absolute, contains `..`, or carries one after a `=` or `:` switch prefix must resolve inside the readable roots, and under a writable root unless it names an existing file or folder. Raises `PathRefused` naming the argument.

- [ ] **Step 1: Write the failing tests** in `test_paths.py`, with `Roots` built over `tmp_path` folders:
  - `test_relative_path_resolves_under_work`
  - `test_write_outside_work_and_dump_is_refused`: `resolve(roots, str(game / "x"), write=True)` raises.
  - `test_read_in_game_folder_is_allowed`
  - `test_dotdot_escape_is_refused`
  - `test_drive_relative_and_unc_paths_are_refused`: `"E:foo"` and `r"\\host\share\x"` raise.
  - `test_link_below_a_root_is_refused`: make a symlink in `work` pointing to `tmp_path / "outside"`. Skip if `os.symlink` is not permitted.
  - `test_runnable_downloads_asks_and_tools_do_not`
  - `test_runnable_outside_allowed_roots_is_refused`
  - `test_check_args_allows_flags_and_inputs`: `["-x", str(game / "data.xp3")]` passes.
  - `test_check_args_refuses_an_output_in_the_game_folder`: `["-o=" + str(game / "out")]` and `["/out:" + str(game / "out")]` raise.
  - `test_check_args_refuses_dotdot`: `["..\\..\\x"]` raises.

- [ ] **Step 2: Run them, expect FAIL**

Run: `cd backend && .venv/bin/python -m pytest tests/extract_agent/test_paths.py -q`
Expected: import error for `app.extract_agent.paths`.

- [ ] **Step 3: Implement `paths.py`**

Use `Path.resolve(strict=False)` and `is_relative_to`. Walk each component below the matched root through `_is_link`. On non-Windows, treat both `\` and `/` as separators in a raw argument, so the Mac test run sees Windows-style input.

- [ ] **Step 4: Run them, expect PASS** (same command)

- [ ] **Step 5: Commit**

```bash
git add backend/app/extract_agent backend/tests/extract_agent
git commit -m "feat: path rules for the API extract agent"
```

### Task 2: Safe fetch

**Files:**
- Create: `backend/app/extract_agent/net.py`
- Test: `backend/tests/extract_agent/test_net.py`

**Interfaces:**
- Produces:
  - `class FetchRefused(ValueError)`.
  - `USER_AGENT` reuses `app.translation.runners.USER_AGENT`.
  - `fetch(url: str, *, max_bytes: int, transport: httpx.BaseTransport | None = None, resolve=socket.getaddrinfo) -> tuple[str, bytes, str]`. Returns the final URL, the body and the content type.
    - Refuses a non-http(s) scheme.
    - Refuses a host when any address it resolves to is loopback, private, link-local, multicast, reserved or unspecified (`ipaddress`).
    - Follows redirects by hand (`follow_redirects=False`), at most 5 hops, and checks every hop.
    - Stops reading past `max_bytes` and raises `FetchRefused("larger than ...")`.
  - `page_text(body: bytes, content_type: str) -> str`: HTML stripped to text with `html.parser.HTMLParser` (script and style dropped), other text decoded as UTF-8 with `replace`.

- [ ] **Step 1: Write the failing tests** with `httpx.MockTransport` and a fake `resolve`:
  - `test_public_url_is_fetched`
  - `test_loopback_private_and_link_local_hosts_are_refused`: one parametrized test over `127.0.0.1`, `192.168.1.2`, `10.0.0.1`, `169.254.169.254`, `::1`.
  - `test_a_redirect_to_a_private_host_is_refused`: public → `http://127.0.0.1:8765/api/settings`. The transport must never see the second request.
  - `test_more_than_five_redirects_is_refused`
  - `test_body_over_the_cap_is_refused`
  - `test_file_and_ftp_schemes_are_refused`
  - `test_page_text_drops_script_and_tags`

- [ ] **Step 2: Run, expect FAIL**: `.venv/bin/python -m pytest tests/extract_agent/test_net.py -q`
- [ ] **Step 3: Implement `net.py`**
- [ ] **Step 4: Run, expect PASS**
- [ ] **Step 5: Commit** `feat: safe fetch for the API extract agent`

### Task 3: File and web tools

**Files:**
- Create: `backend/app/extract_agent/tools.py`
- Test: `backend/tests/extract_agent/test_tools.py`

**Interfaces:**
- Consumes:
  - from Task 1: `Roots`, `resolve`, `PathRefused`;
  - from Task 2: `fetch`, `page_text`, `FetchRefused`.
- Produces:
  - `@dataclass class ToolContext`:
    - `roots: Roots`
    - `downloads: dict[str, dict]`: path relative to downloads → `{"url", "sha256"}`, filled by `download`
    - `log: Callable[[str, str, dict | None], None]` (kind, message, data)
    - `fetch_transport: httpx.BaseTransport | None = None`
  - `FILE_TOOLS: dict[str, Callable[[ToolContext, dict], dict]]`, keyed `list_dir`, `read_file`, `file_info`, `copy_file`, `copy_files`, `write_file`, `fetch_url`, `download`, `unzip`. Each returns a JSON-able dict, or raises `ToolError(message)`.
  - `class ToolError(Exception)`.
  - `TOOL_SCHEMAS: list[dict]`: OpenAI `{"type": "function", "function": {name, description, parameters}}` for those nine plus `run` (Task 4 implements it). Arguments as named in the spec table. `run` has `program`, `args`, `reason` (required), `cwd`, `timeout_s`.
  - `sha256_file(path: Path) -> str`

- [ ] **Step 1: Write the failing tests**, one per rule in the spec table:
  - `test_list_dir_caps_at_500_and_counts_the_rest`
  - `test_read_file_text_is_capped_at_20000`
  - `test_read_file_binary_returns_hex_of_at_most_4096_bytes`
  - `test_file_info_gives_size_and_sha256`
  - `test_copy_file_into_the_game_folder_is_refused`
  - `test_copy_files_flat_copies_a_glob_in_one_call_and_later_name_wins`: two `.scn` with the same name in sorted subfolders; the result holds `count` and at most 50 `names`.
  - `test_write_file_over_200000_characters_is_refused`
  - `test_download_saves_logs_url_and_sha256_and_records_it`
  - `test_download_over_500_mb_is_refused`: patch the cap down in the test.
  - `test_unzip_refuses_an_entry_that_escapes_and_a_destination_outside_downloads`
  - `test_fetch_url_returns_page_text_capped`

- [ ] **Step 2: Run, expect FAIL**: `.venv/bin/python -m pytest tests/extract_agent/test_tools.py -q`
- [ ] **Step 3: Implement `tools.py`.** `PathRefused` and `FetchRefused` become `ToolError` with their message. `unzip` uses `zipfile` and checks each member's resolved target.
- [ ] **Step 4: Run, expect PASS**
- [ ] **Step 5: Commit** `feat: file and web tools for the API extract agent`

### Task 4: The `run` tool

**Files:**
- Modify: `backend/app/cxdec_process.py`. `start(command, cwd=None)` and `launched(command, cwd=None)` pass `cwd` to `Popen`. X2's calls are unchanged.
- Create: `backend/app/extract_agent/run_tool.py`
- Test: `backend/tests/extract_agent/test_run_tool.py`

**Interfaces:**
- Consumes:
  - from Task 1: `runnable`, `check_args`, `resolve`;
  - from Task 3: `ToolContext`, `ToolError`, `sha256_file`.
- Produces:
  - `RUN_TIMEOUT_S = 600`
  - `OUTPUT_TAIL = 20_000`
  - `@dataclass(frozen=True) class Prepared`: `command: list[str]`, `cwd: Path`, `timeout_s: float`, `program: Path`, `sha256: str | None` (None for a bundled tool), `asks: bool`, `source_url: str | None`, `reason: str`.
  - `prepare_run(ctx: ToolContext, args: dict) -> Prepared`. Validates the program, the argument list (strings only), `cwd` (under `agent-extract\`) and `timeout_s` (1 to 600), and needs a non-empty `reason`. `source_url` comes from `ctx.downloads`, else None ("made in downloads").
  - `execute_run(prepared: Prepared, should_stop: Callable[[], bool], deadline: float) -> dict`. Launches with `cxdec_process.launched(command, cwd)` under `procs.tracked`. Polls every `POLL_S`. Kills the tree on `should_stop()`, on its own timeout or on `deadline` (monotonic). Returns `{"exit_code", "output", "timed_out", "stopped"}`, where `output` is the last `OUTPUT_TAIL` characters.

- [ ] **Step 1: Write the failing tests.** Use `sys.executable` copied into `downloads/` (or a tiny `.py` run through `sys.executable` placed in `tools`) as the program:
  - `test_prepare_refuses_a_program_outside_tools_and_downloads`
  - `test_prepare_marks_downloads_as_asking_with_sha_and_url`
  - `test_prepare_refuses_non_string_args_and_missing_reason`
  - `test_prepare_refuses_cwd_outside_work`
  - `test_execute_returns_exit_code_and_tail_of_output`
  - `test_execute_kills_on_its_timeout`
  - `test_execute_kills_when_should_stop_turns_true`
  - `test_cxdec_launched_passes_cwd`: add to `tests/test_cxdec_extract.py` beside its existing launch tests.

- [ ] **Step 2: Run, expect FAIL**: `.venv/bin/python -m pytest tests/extract_agent/test_run_tool.py tests/test_cxdec_extract.py -q`
- [ ] **Step 3: Implement**
- [ ] **Step 4: Run, expect PASS.** All X2 tests still pass.
- [ ] **Step 5: Commit** `feat: run tool for the API extract agent`

### Task 5: Approval gate, mode and routes

**Files:**
- Modify: `backend/app/db/models.py`. `Project.extract_mode: Mapped[str | None] = mapped_column(String, default=None)`; None reads as `approval`. Add it to `_HIDDEN_COLUMNS` in `backend/app/api/projects.py`.
- Create: `backend/app/extract_agent/approval.py`
- Modify: `backend/app/api/extract.py`, `backend/app/queries.py` (if `active_extract` needs the job row)
- Test: `backend/tests/extract_agent/test_approval.py`, `backend/tests/api/test_extract_api.py`

**Interfaces:**
- Consumes: from Task 4, `Prepared`.
- Produces:
  - `wait_for_answer(ctx: ProjectContext, job_id: int, prepared: Prepared, *, poll_s: float = 1.0) -> tuple[str, float]`.
    - Writes `Job.summary["approval"] = {"id": n, "program", "sha256", "url", "args", "reason", "state": "pending"}`, where `n` counts up per run.
    - Logs an `approval` event (decision) with the same data.
    - Polls the job until the state is `allowed` or `denied`, or the job is `cancelled`. On cancel it sets the state to `cancelled`.
    - Returns the answer (`allow`, `deny`, `cancelled`) and the seconds waited.
    - Logs `Allowed: <program>` or `Denied: <program>`.
  - `answer(ctx: ProjectContext, job_id: int, approval_id: int, allow: bool) -> None`. Raises `HTTPException(409)` when no pending approval has that id.
  - Routes in `api/extract.py`:
    - `POST /api/projects/{slug}/extract/approval` with body `{"job_id": int, "approval_id": int, "allow": bool}`, guarded by `require_host_action`; returns `{"state": ...}`.
    - `PUT /api/projects/{slug}/extract/mode` with body `{"mode": "approval" | "yolo"}`, guarded by `require_host_action`; 422 on any other value.
    - `PUT /api/projects/{slug}/extract/runner` with body `{"runner": str | null}`, no host guard (an ordinary setting). Sets or clears `stage_runners["extract"]` only, keeping the other stages. 409 while an extract is live; 422 for a name not in Settings.
    - `GET /extract` adds `"mode"` (`approval` when None), `"runner"` (`stage_runners["extract"]` or null) and `"approval"`: the running job's `summary.approval` while its state is `pending`, else null.

- [ ] **Step 1: Write the failing tests**
  - `test_wait_returns_allow_and_the_seconds_waited`: a thread calls `answer` after 0.2 s.
  - `test_wait_returns_deny`
  - `test_stop_while_waiting_returns_cancelled_and_marks_the_card`
  - `test_answer_with_a_stale_id_is_409`
  - API tests:
    - `test_get_extract_reports_mode_and_pending_approval`
    - `test_put_mode_refused_from_lan_without_host_actions`: reuse the LAN client fixture from `tests/core/test_security.py`.
    - `test_post_approval_refused_from_lan_without_host_actions`
    - `test_put_mode_rejects_other_values`
  - `test_put_runner_sets_only_the_extract_stage_and_clears_with_null`
  - `test_put_runner_unknown_is_422_and_while_live_is_409`
  - Add both new routes to the route-table test in `tests/core/test_security.py` under `require_host_action`.

- [ ] **Step 2: Run, expect FAIL**: `.venv/bin/python -m pytest tests/extract_agent/test_approval.py tests/api/test_extract_api.py tests/core/test_security.py -q`
- [ ] **Step 3: Implement**
- [ ] **Step 4: Run, expect PASS**
- [ ] **Step 5: Commit** `feat: approval gate and mode for the API extract agent`

### Task 6: The chat loop

**Files:**
- Create: `backend/app/extract_agent/loop.py`
- Test: `backend/tests/extract_agent/test_loop.py` (use `tests.assistant.fakes.ScriptedChat`, `calls`, `text`)

**Interfaces:**
- Consumes:
  - Task 3: `ToolContext`, `FILE_TOOLS`, `TOOL_SCHEMAS`, `ToolError`;
  - Task 4: `prepare_run`, `execute_run`;
  - Task 5: `wait_for_answer`;
  - `app.translation.chat.ChatRequest`, `ChatRunner`;
  - `app.assistant.scrub.scrub`.
- Produces:
  - `MAX_CALLS = 300`, `KEEP_WHOLE = 20`, `TRIMMED_CHARS = 500`.
  - `run_api_agent(ctx: ProjectContext, job_id: int, runner: ChatRunner, system: str, tool_ctx: ToolContext, *, mode: str, secrets: tuple[str | None, ...], timeout_s: float) -> str | None`. Returns None when the model ended on its own, `"cancelled"` on Stop, `"failed"` on the deadline, the call limit or a `RunnerError`, with a `failed` log line saying which.
  - Behaviour:
    - The first user message is `PROMPT` from `extracting.py`.
    - Each model step's text is logged as a decision `extracted`-kind note, its tokens in `data`.
    - Each tool call is logged as a `tool` event `"<name> <short args>"`, and its result as an `output` event with `data.detail` holding the full result.
    - Unknown tool names or bad arguments go back as `{"error": ...}` and count as calls.
    - `run` with `asks` in `approval` mode and a SHA-256 not yet allowed calls `wait_for_answer`. The deadline moves out by the seconds waited. `deny` returns `{"error": "The owner declined this program."}`. `cancelled` ends the loop.
    - Messages sent back keep the newest `KEEP_WHOLE` tool results whole, and older ones are cut to `TRIMMED_CHARS` plus `" [trimmed]"`.
    - Everything logged and sent back passes through `scrub(…, secrets)`.

- [ ] **Step 1: Write the failing tests**
  - `test_model_ending_without_a_tool_call_returns_none`
  - `test_tool_calls_are_logged_and_results_sent_back`: `ScriptedChat([calls(("list_dir", {"path": "."})), text("done")])`. The second request's messages end with an assistant `tool_calls` message and a `tool` message carrying `tool_call_id` `call-1`.
  - `test_unknown_tool_returns_an_error_and_counts`
  - `test_call_limit_ends_failed`: `MAX_CALLS` patched to 3.
  - `test_runner_error_ends_failed_with_its_message`
  - `test_old_tool_results_are_trimmed`: `KEEP_WHOLE` patched to 1.
  - `test_approval_mode_asks_once_per_sha_and_yolo_never_asks`: patch `wait_for_answer` and `execute_run`.
  - `test_deny_sends_the_declined_error`
  - `test_waiting_moves_the_deadline_out`
  - `test_secrets_are_scrubbed_from_events_and_messages`

- [ ] **Step 2: Run, expect FAIL**: `.venv/bin/python -m pytest tests/extract_agent/test_loop.py -q`
- [ ] **Step 3: Implement**
- [ ] **Step 4: Run, expect PASS**
- [ ] **Step 5: Commit** `feat: chat loop for the API extract agent`

### Task 7: Runner choice in the extract job

**Files:**
- Modify: `backend/app/extracting.py`
- Test: `backend/tests/test_extracting.py`

**Interfaces:**
- Consumes:
  - Task 1: `Roots`;
  - Task 3: `ToolContext`;
  - Task 6: `run_api_agent`;
  - `app.core.secrets.get_key`, `app.translation.runners.ApiRunner`.
- Produces:
  - `agy_command(settings, ctx, game_path, model: str | None = None)` adds `"--model", model` when given.
  - `resolve_extract_runner(settings: Settings, project: Project) -> RunnerConfig | None`. Returns None when `stage_runners["extract"]` is unset. Raises `HTTPException(409, "the extract runner is not in Settings")` when it is missing, and `409 "a batch runner cannot extract"` for a batch runner.
  - `start_extract` resolves the runner under the project lock before making the job. The job's `runner` is `{"name": <name or "agy">, "type": "agy" | "api"}`. It still refuses with `NO_AGY` only when the run needs agy.
  - `write_instructions(ctx, settings, project, api: bool = False)`. With `api`, it appends `API_TOOLS`: a short section mapping the shell steps to the tools (`run(program=<path of cxdec-tools.exe>, args=[...])`, `copy_files`, `write_file` for the notes). The rest of the text is unchanged.
  - `_run` branches on the runner's type. agy keeps today's path, plus `--model`. api calls `run_api_agent` with:
    - `mode` read once from `project.extract_mode or "approval"`;
    - `secrets = (settings.access_token, key)`;
    - `timeout_s = EXTRACT_TIMEOUT_S`.
  - Everything from `_report` on stays shared.

- [ ] **Step 1: Write the failing tests**
  - `test_agy_command_adds_the_runner_model`
  - `test_unset_extract_runner_runs_agy_as_before`: the command equals today's.
  - `test_missing_extract_runner_is_409_and_makes_no_job`
  - `test_batch_runner_is_409`
  - `test_api_runner_does_not_need_agy`: no agy on the path, start succeeds.
  - `test_api_run_reports_imports_and_keeps_the_guard`: patch `ApiRunner` with a `ScriptedChat` that calls `copy_files` from a fixture folder into `dump` and then ends. Expect the import, the `The agent's notes` or "left no notes" event, and no game-folder change event.
  - `test_api_run_stopped_is_not_imported`
  - `test_instructions_for_api_name_the_tools`

- [ ] **Step 2: Run, expect FAIL**: `.venv/bin/python -m pytest tests/test_extracting.py -q`
- [ ] **Step 3: Implement**
- [ ] **Step 4: Run the whole backend suite, expect PASS**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all pass (2 skipped as before).

- [ ] **Step 5: Commit** `feat: pick the runner for Let an agent extract`
