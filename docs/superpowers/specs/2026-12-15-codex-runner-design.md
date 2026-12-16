# Codex runner with a content guard

Date: 2026-12-15. Project; full design.

## Why

The Mac agy account was disabled on 2026-12-15 for a Terms violation. The owner wants a second subscription-backed CLI runner beside agy: OpenAI's Codex CLI (`codex exec`), signed in with the owner's ChatGPT plan on the Windows box. Before asking for it, the owner had the OpenAI terms checked (Terms of Use, effective 2026-01-01; Usage Policies, effective 2026-11-20; Codex docs). Two risks came out of that check:

- **Automation.** The Terms forbid "Automatically or programmatically extract data or Output". The Codex docs document `codex exec` with a ChatGPT login for "trusted scripts, schedulers, and private CI runners", but recommend an API key for automation. One owner on a private LAN fits the documented case. The owner accepts this grey area.
- **Content.** The Usage Policies ban "sexualizing children" and CSAM "whether or not any portion is AI generated", with no fiction exception. Many of Tsumugi's games are school-setting adult games with characters of unstated age. Sending their h-scenes to Codex is the risk most likely to cost the account, as happened with agy.

So the runner comes with a **content guard**, switchable per CLI and off by default (owner, 2026-12-15). With the guard on, a prompt holding explicit text never reaches the CLI; the pipeline retries it on the same CLI with less context, and what still holds explicit text goes to the project's Fallback runner.

## Goals

- A third runner type, `codex`, next to `api` and `agy`, usable in every stage slot, in Reference (and the term audit and Context line) and in Prompt Studio's Try it.
- A per-CLI "Content guard" switch in Settings, off by default for every CLI (owner, 2026-12-15), so nothing changes until the owner turns it on.
- Codex plan usage in the same nav panel that shows agy usage today.
- A guarded prompt costs no CLI call. The pipeline retries it on the same runner with less context first, then hands it to the Fallback runner, then splits it.

## Non-goals

- No Codex in the assistant chat (`resolve_chat_runner`) or in Let an agent extract. Those keep agy and API runners only, and their pickers do not list Codex runners.
- No Codex custom agent (an analogue of agy's bare agent). The CLI runners card shows the Custom agent switch for agy only.
- No Structured output for Codex (`--output-schema` exists; it can come later).
- No API-key login for Codex. The runner uses whatever login the Codex CLI on that machine holds.
- No guard on API runners.

## Anti-goals

- The guard must never let a prompt holding a listed explicit word or heart reach a guarded CLI through a runner call: a stage call, a ladder step, a split half, a judge call, a Reference call or Try it. The assistant's agy chat and Let an agent extract call agy without a runner and are not guarded (owner, 2026-12-15); the footnote and known-limits say so.
- A guarded line must not be lost: with no Fallback runner it fails visibly, as a blocked line does today, and is retried on the next run.

## Approaches

1. **Guard inside the runner** (picked by the owner, 2026-12-15). The CLI runner checks the whole prompt before calling the CLI and raises `RunnerError(reason="blocked")` when it holds explicit text. Every runner caller goes through `runner_named`, so every runner caller is covered, and the pipeline's blocked handling (`_solve` in `pipeline.py`) does the rest, with one small change for guarded blocks (below).
2. **Pipeline routes lines first.** Each stage sorts lines into Codex and fallback before building chunks. Finer (it could also use h-scene file names, which the runner never sees), but every stage's request builder and save path changes, and Reference, the audit and Try it stay unguarded. Rejected.

## Design

### Shared word list

`H_FILE`, `HEARTS`, `EXPLICIT` and `_is_explicit` move out of `app/translation/context_evidence.py` into a small shared module (for example `app/translation/explicit.py`), unchanged; `context_evidence.py` imports them. The guard uses `is_explicit(text)` on the prompt (hearts or a listed word). `H_FILE` stays with the Context line (the runner never sees file names).

### Setting

- `Settings.cli_content_guard: dict[str, bool] = {}` in `app/core/config.py`, keyed by CLI runner type (`"agy"`, `"codex"`).
- A missing key reads as off, for every CLI (owner, 2026-12-15).
- `Settings.codex_path: str | None = None`, the Codex executable, set beside `agy_path` in Settings > Host and access (host-only, like `agy_path`; cleared with an empty value, `_CLEARABLE`). Resolved with `shutil.which`, like `resolve_agy`.

### Runner config

- `RunnerConfig.type: Literal["api", "agy", "codex"]`. A Codex runner has no endpoint and no key (as agy).
- `put_runners` refuses `batch` and `structured_output` on a Codex runner (the existing rules already refuse them on anything but an API runner; keep them true for `codex`). The key routes treat `codex` as agy: `PUT /runners/{name}/key` is a 422 ("a codex runner has no key"), `DELETE` does nothing.
- Fields used: `model`, `reasoning`, `max_concurrency`, `chunk_size`, `timeout_s`. `json_mode` is ignored.

### The Codex runner

`app/translation/codex_runner.py`, `CodexRunner`, the same `Runner` protocol as `AgyRunner`. `author` is `codex:<model>`.

One call per chunk:

- Prompt: `f"{req.system}\n\n{req.user}"`, written to the process's **stdin** as UTF-8 (no command-line length limit, so `prompt_limit` returns `None` for a Codex runner).
- Working folder: a new empty temp folder per call, as agy.
- Command (an argument list, no shell):

  ```
  <codex> exec --json -s read-only --ephemeral --ignore-user-config --ignore-rules --skip-git-repo-check
    -o <tmp>/reply.txt -m <model> [-c model_reasoning_effort=<low|medium|high|minimal>]
    -c web_search=disabled
    --disable shell_tool --disable apps --disable plugins --disable browser_use --disable browser_use_external
    --disable computer_use --disable image_generation --disable in_app_browser --disable view_image
    --disable skill_search --disable tool_suggest --disable sleep_tool
    -
  ```

  Reasoning `default` sends no `-c model_reasoning_effort`; `off` sends `minimal`; `low`, `medium`, `high` are sent as they are.
- Measured on this Mac (codex-cli 0.172.0, 2026-12-15) with a one-line prompt: without the `--disable` flags the call costs 16,883 input tokens; with them, 9,713, and the reply is the same. `--ignore-user-config` keeps the machine's MCP servers and profile out; auth still comes from `CODEX_HOME`.
- No `-c` value carries quotes: Codex reads a value that is not valid TOML as a plain string, so `web_search=disabled` needs none, and nothing has to survive Windows quoting through an npm `codex.cmd` shim. `resolve` finds either `codex.exe` or `codex.cmd` (builder's call, 2026-12-15); the tree kill covers the shim's cmd and node children. The `--disable` names were measured on codex-cli 0.172.0; if the Windows version refuses one, the field check finds it.
- Reply: the text of `reply.txt` (the last agent message), parsed with `parse_reply` as agy does. Token counts: the `usage` of the last `turn.completed` event on stdout (`input_tokens`, `output_tokens`). An empty or missing reply file is a failure, as agy's empty response.
- Process handling as `AgyRunner._run`: `proc.NEW_GROUP`, `proc.tracked`, kill the tree on timeout (`timeout_s` plus a grace) or any error, so Stop and server exit kill Codex.
- Errors: a non-zero exit raises `RunnerError` with Codex's stderr, prompt text hidden (as agy's `_error`). Quota: stderr or stdout containing `hit your usage limit` raises `reason="quota"`; when the text has `Try again at <time>`, the builder may turn it into `reset_s`, else `reset_s` is `None` (the quota gate's default). A reply that starts with a refusal (agy's `REFUSAL` pattern) raises `reason="blocked"`.

### The guard

- `CodexRunner` and `AgyRunner` each take `guard: bool`. When it is true, `translate` checks the whole prompt (`system` and `user`) with `is_explicit` **before** any other work, and on a match raises a `RunnerError` with `reason="blocked"`, message "kept from <cli> by the content guard", and a marker that tells the pipeline it was the guard (for example `guarded=True` on `RunnerError`).
- `runner_named` is the only place that decides: it passes `settings.cli_content_guard.get(type, False)`.
- **Less context before the fallback (owner, 2026-12-15).** Today `_solve` hands a blocked piece to the Fallback runner first and runs `run.blocked_steps` (less context) only when there is no Fallback or it failed. For a guarded block the order flips: the piece's `blocked_steps` run first on the stage's own runner (each step's prompt is checked by the guard again), and only when every step is still guarded does the piece go to the Fallback runner with its full prompt, then on to splitting as today. Why: one listed word in the history or context lines would otherwise send the whole chunk away; a read-only count over local copies found 8% of 30-line chunks on dc5fl and 31% of chunks in daunyasan's non-h files hold a listed word, mostly in context. A block from the provider's own filter keeps today's order.
- The blocked path then differs for guarded blocks in two more ways, both reading the marker:
  - A guarded block does not count toward the run's blocked streak (`Streaks.blocked`), so a long h-scene with no Fallback runner does not stop the run with "agy blocks every prompt".
  - The failure text for a line the guard kept on every step reads "Kept from <runner> by the content guard" instead of "blocked by agy's prompt filter". The line is still marked blocked (Escalate's `Blocked by prompt filter` handling may keep its own wording).
- Log lines that today say "<runner> blocked the prompt" say "the content guard kept the prompt from <runner>" for a guarded block, so the owner can tell the guard from the provider's own filter.
- Callers outside the pipeline (Reference, term audit, Context line, Try it) see the `RunnerError` as they see an agy block today; Reference's existing Fallback runner handling applies.
- The check covers the whole prompt. If a project's style guide or a glossary entry holds a listed word, every guarded call goes to the Fallback runner; the log line says why on each.

### Codex usage

The nav rail's usage panel (`AgyUsage.tsx`, `GET /api/settings/agy-usage`, `app/agy_usage.py`) shows agy's limits today. It gains Codex's.

- **Reading it.** `codex app-server` over stdio, no model call and no quota spent: send `initialize` (with a `clientInfo`), the `initialized` notification, then `account/rateLimits/read`, and read the reply with `id` 2; then kill the process. Probed on this Mac 2026-12-15 (codex-cli 0.172.0): it answered in under a second with `rateLimitsByLimitId`, each holding `primary` and `secondary` windows (`usedPercent`, `windowDurationMins`, `resetsAt` in Unix seconds), plus `planType` and `credits`. Lines from the server that are not the reply (for example `remoteControl/status/changed`) are skipped. Run with the same process handling as the runner (tracked, tree killed on a timeout of about 30 s).
- **Shape.** The reply becomes the existing `UsageSnapshot`: one `UsageGroup` per limit id, named "Codex" (or "Codex <limitName>" when a limit has a name), with one `UsageLimit` per window: `remaining_percent` = 100 minus `usedPercent`, `resets_at` from `resetsAt`, `name` from the window length (300 minutes "Five-hour", 10,080 "Weekly", other lengths "<n> days" or "<n> hours"). A null window is left out. Unreadable output is a `UsageReadError` with an app-owned message, as agy's.
- **Service and route.** `AgyUsageService` already takes its reader as an argument; a second instance with the Codex reader becomes `app.state.codex_usage`, and `GET /api/settings/codex-usage?refresh=` returns its snapshot for `codex_path` (same caching, staleness and errors as agy's; no path gives the same empty answer agy's gives).
- **Panel.** One usage button in the rail, as today; its panel shows the agy groups, then the Codex groups under a "Codex" heading, each part only when its path is set and each with its own error line. Refresh reads both. (My call, 2026-12-15: one button, not a second one in the rail.)
- **Terms note.** OpenAI's app-server docs say its authentication is not for commercial or hosted services. This is one owner's own server reading its own account, the case the runner already relies on.

### API

- `PUT /api/settings/cli-content-guard` with `{cli: "agy" | "codex", enabled: bool}`; any other `cli` is a 422. Not host-only, like `PUT /cli-custom-agent`. Saves through `save_changes`, updates `app.state.settings` at once, returns `{cli_content_guard: {...}}`.
- `GET /api/settings` gains `cli_content_guard` and the host view gains `codex_path`.
- `_assistant_view`'s `runner_ok` stays `api` or `agy` only.

### UI

- **Runner popup** (`RunnerDialog`, `RunnerFormFields`, `runnerForm.ts`): the type choice gains "Codex CLI". A Codex runner shows the agy fields (model, Parallel, Lines, Timeout, Reasoning) and no endpoint, key, JSON, Structured output or Batch.
- **Runner pickers** (`RunnerChoices`): a third group `CODEX` after `AGY` and `API`, and a CODEX tag on the closed field. The runner table's name cell reads `CODEX` as it reads `AGY`.
- **Assistant runner and extract runner pickers** leave Codex runners out.
- **CLI runners card** (Settings > Pipeline and runners): one row per CLI, agy then codex. agy keeps its "Custom agent | CLI default" switch; each row gains a "Content guard" on/off switch that saves at once and goes back with an error toast on failure (as the custom agent switch does). Sketch:

  ```
  CLI runners
  agy      Custom agent | CLI default      Content guard  ( off )
  codex                                   Content guard  ( off )
  ```

  One footnote line under the rows, beside the existing one: "The content guard keeps prompts with explicit words away from the CLI, retrying with less context and then sending them to the Fallback runner. It does not cover the assistant chat or agent extraction."
- **Host and access**: a "Codex path" field under "agy path", host-only, same behaviour.
- **Overview usage**: a Codex runner's cost reads "subscription", as agy's.

### Tests

- Backend:
  - `CodexRunner.command()` has every flag above, the reasoning mapping, and no prompt on the command line; the prompt reaches stdin; the reply file and the last `turn.completed` usage are read; an empty reply, a non-zero exit, a quota message and a refusal each raise the right `reason`. Use a fake codex script, as the agy tests do.
  - Guard: with `guard=True`, a prompt with a listed word or a heart raises a guarded blocked error and starts no process; a clean prompt runs; with `guard=False` the same prompt runs. Same for `AgyRunner`.
  - `runner_named` builds a `CodexRunner` for a `codex` config, refuses a missing `codex_path` with a message naming the setting, and passes the guard as off when the key is missing.
  - Pipeline: a guarded chunk whose listed word sits only in its context is answered by the stage's own runner on a less-context step, with no Fallback call; a chunk still guarded on every step goes to the Fallback runner; a provider block keeps today's order (Fallback first); a guarded block does not move the blocked streak; without a Fallback a guarded line ends in the guard's failure text.
  - Routes: the new switch route saves, accepts a LAN session, refuses an unknown `cli`; the key routes refuse a Codex runner; `codex_path` saves and clears through the host route.
- Usage: the Codex usage reader turns a recorded `account/rateLimits/read` reply into the expected groups and limits (five-hour, weekly, a null secondary left out), skips notification lines, and kills a server that never answers; the route returns the snapshot; the panel shows both parts and hides the part whose path is unset.
- Frontend: the runner popup for type Codex shows the right fields; `RunnerChoices` groups and tags Codex; the guard switch shows the saved value, sends the request, goes back on failure; the assistant and extract pickers leave Codex out.
- e2e: the layout sweep covers the CLI runners card with two rows.

### Docs

- `docs/known-limits.md`: a "Codex runner" section (the guard is a fixed word list with false positives such as `イク` inside other words; an h-scene line with no listed word is not caught; a style guide or glossary holding a listed word sends every guarded call to the fallback; no Codex in the assistant or extract, and agy's guard does not cover the assistant chat or Let an agent extract; Codex's own system prompt and token floor of about 9.7k per call).
- `tools/README.md` or `AGENTS.md`: Codex must be installed and signed in on the Windows box (`codex login`), and its path set in Settings > Host and access.
- `AGENTS.md` status entry.

## Left to the builder

- Module, component and function names; how the guarded marker is carried on `RunnerError`.
- Whether the agy and Codex runners share a base for process handling, or `CodexRunner` copies what it needs from `AgyRunner` (small shared helpers preferred over a class hierarchy).
- Whether `Try again at <time>` is parsed into `reset_s`.
- The exact log wording, within the meaning above.

## Field check

On the Windows box, after installing Codex and `codex login` with the owner's ChatGPT account:

- Set Codex path; add a Codex runner; Try it on a harmless line answers, and Logs shows about 10k input tokens.
- On a scratch copy of a project with a Fallback runner set, run Draft on one file that holds an h-scene: the log shows the guard keeping prompts from Codex and the Fallback answering them, and no explicit line reaches Codex (check the AiResponse authors).
- Turn the Codex guard on and off again from a LAN session.
- The usage panel shows the Codex limits and matches `/status` in an interactive Codex session.
- The CLI runners card, the runner popup and the pickers in Light and Dark at 896 and 1440 px and on a phone.

## Amended 2026-12-16

- Codex now has the Custom agent | CLI default switch (CLI default by default). Custom agent passes `-c model_instructions_file=instructions.md`, written into the call's temp folder: about 7.9k to 4.4k input tokens per call on codex-cli 0.178.0. Unscreened beyond a one-line check.
- The nav panel is "Usage", one part per CLI with a path set; with neither set it reads "No CLI path set."
