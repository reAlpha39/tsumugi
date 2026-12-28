# agy runner over ACP

Date: 2026-12-21. Status: reviewed (opus, 2026-12-21); revised after review. The app-wide switch is not built; Route review has its own ACP session since 2026-12-28 (`2026-12-28-route-review-runners-design.md`).

## Why

The agy runner passes the whole prompt as one command-line argument (`agy -p <prompt>`). Windows caps a command line at 32,766 UTF-16 units, so the runner refuses prompts over `MAX_PROMPT_CHARS` (30,000), Escalate trims every prompt to 28,500, and a too-long chunk goes to the Fallback runner (dc5t4lm job 33). The cap also forces grouped Escalate calls on agy to give up earlier scene.

`agy acp` runs agy as an Agent Client Protocol server: JSON-RPC over stdin and stdout, so the prompt never touches the command line. The owner chose ACP over `--input-format stream-json` on 2026-12-21.

Probe on the owner's Windows agy, 2026-12-21 (agy 1.6.1, hidden scheduled task in the desktop session):

| Check | Result |
|---|---|
| A 42,490-character prompt | Answered correctly. |
| `--agent tsumugi-runner` (two arguments, which `acp` accepts) with the agent file in the session folder | Applied: 15,180 input tokens for that prompt, so agy's own system prompt was not sent. |
| `session/set_model` with `gemini-4-hydrogen-medium` | Accepted. |
| Token counts | The `session/prompt` result carries `stopReason` and `usage`: `inputTokens`, `outputTokens` (thinking included), `cachedReadTokens`, `cachedWriteTokens`, `thoughtTokens`. |
| Tools, with the bare agent on | Asked to list and read files: no tool call, no permission request, answer "NONE". Not tried with the bare agent off. |
| Tool lockdown (second probe, bare agent on, `default` mode) | Asked to read a marker file outside its folder, run `echo ACPLOCK` and create `probe.txt`: none happened (the marker word never appeared, `probe.txt` absent on disk), no tool call, no permission request. agy listed its only tools as `list_resources`, `read_resource` and `manage_task`. The Windows agy settings hold no allow list and no mode, but `allowNonWorkspaceAccess: true`. |
| Two prompts in one session | The second read 13,123 cached tokens: the conversation carries over. |
| Over SSH | `session/new` fails with "Authentication required". The server runs from the desktop session, so this does not affect it. |
| Prompt filter | Not seen. The old trigger ("loli" in a line) and the rebuilt dc5 #3366 Escalate prompt, blocked in October on Gemini 3.8 Flash, both answered normally on `gemini-helium-medium`. No project has logged a block since 2026-11-13, across 255 earlier block events. |

## What changes

1. **Switch.** A new app-wide setting, `Settings.agy_transport`: `"cli"` (today's command-line runner, the default) or `"acp"`.
   - Settings > Pipeline and runners > CLI runners shows it on the agy row as a two-way switch, "Command line | ACP", next to Custom agent and Content guard. It saves at once through `PUT /api/settings/agy-transport`, which is not host-only, as the other switches are.
   - `runner_named` builds `AgyAcpRunner` for an agy runner when the setting is `"acp"`, and `AgyRunner` otherwise. Runner configs and the project stage slots do not change.
   - **ACP needs Custom agent on.** The switch is disabled while Custom agent is off for agy, and `runner_named` builds `AgyRunner` whenever Custom agent is off, whatever the transport. The reason: ACP has no `--settings`, so `AGY_NO_TOOLS` cannot be passed. Its comment in `app/core/agy.py` records that the owner's `settings.json` has `agentMode` `"auto"`, under which agy 1.4.12 ran `run_command` and a read outside the folder with no approval. The bare agent is the only setting that kept tools off in the probe.
   - The owner turns it on after the field check. The default can flip in a later change, once ACP has run real jobs.

2. **`AgyAcpRunner`,** in `app/translation/agy_acp_runner.py`, implements the same `Runner` protocol as `AgyRunner`: `name`, `author`, `model`, `max_concurrency`, `chunk_size`, and `translate(req, on_retry)`. The author stays `agy:<model>`, so History and logs read as today.
   - **One process per call:** `[agy_path, "acp", "--agent", "tsumugi-runner"]`, the form the probe ran. It runs in a new temporary folder holding the agent file, under `proc.tracked` with `proc.NEW_GROUP` and `kill_tree` on every exit path, exactly as `AgyRunner._run` does. A fresh process means a fresh session, so nothing carries over between calls. A long-lived shared process is not built (see Not built).
   - **The exchange,** in order, each awaited with the call's deadline:
     1. `initialize`, with `clientCapabilities` `fs.readTextFile` false, `fs.writeTextFile` false and `terminal` false.
     2. `session/new` with `cwd` set to the temporary folder and no MCP servers.
     3. `session/set_mode` with `default`, unless `session/new` already reports `currentModeId` `default`. The `auto` and `accept-edits` modes approve tools without asking. An error fails the call.
     4. `session/set_model` with the runner's `model`. An error here fails the call and names the model.
     5. `session/prompt` with one text block, `f"{req.system}\n\n{req.user}"`, the same text `AgyRunner` sends today.
   - **Reading and writing,** following `agy_chat.py`'s pattern:
     - stderr goes to a `tempfile.TemporaryFile`, never a pipe, so it can't fill up and hang agy;
     - stdout is read line by line, in text mode with UTF-8 (`errors="replace"`) and `newline` handling for CRLF;
     - one `threading.Timer` kills the tree at the deadline, so no read blocks past it;
     - each request is written as `json.dumps(..., ensure_ascii=True) + "\n"` and flushed;
     - a write or read that raises `OSError` or `ValueError` (agy gone, Stop, a broken pipe) becomes `RunnerError("agy exited …")`, so nothing but `RunnerError` reaches the pipeline;
     - a line that is not JSON is skipped and kept for diagnostics, as `agy_chat` does.
   - **The reply text** is the `agent_message_chunk` texts joined in order.
   - **Ignored:** `agent_thought_chunk`, `usage_update`, `session_info_update`, `available_commands_update`, `config_option_update`, `plan`, and any kind not listed. They are kept only in diagnostics.
   - **Requests from agy:** every `session/request_permission` is answered `{"outcome": "cancelled"}`. Any other request gets JSON-RPC error -32601.
   - **Tools,** in place of `AGY_NO_TOOLS`:
     - the bare agent;
     - the `default` mode, so a tool needs permission;
     - every permission request refused;
     - a `tool_call` update failing the call at once with "agy tried to use a tool", with the process killed, as the assistant's agy chat does.

     The last only limits the damage: the update can arrive after a fast tool has run.
   - **Timeout:** the call is killed at the runner's `timeout_s`, with no `KILL_GRACE_S`. The grace existed only so agy's own `--print-timeout` would end first, and ACP has none. As today (`agy_runner.py`), any failure once the elapsed time reaches `timeout_s` reads as reason `timeout`.
   - **Stop:** unchanged. Stop kills the job's tracked process trees, and a killed call raises like a killed `agy -p` call.
   - **Content guard:** the same `is_explicit` check runs before the process starts.
   - **Prompt length:** no `MAX_PROMPT_CHARS` or command-line check. `prompt_limit` returns None for an agy runner while the setting is `"acp"`.

3. **Outcomes.** These map onto today's `RunnerError` reasons, so the pipeline's retry, ladder, fallback and quota handling see what they see today.

   | ACP outcome | Result |
   |---|---|
   | `stopReason` `end_turn` with text | `parse_reply` as today, and token counts from `usage`. |
   | `end_turn` with empty text | "agy returned an empty response", reason `failed`, as today. |
   | Text matching `REFUSAL`, or holding "the prompt could not be submitted", with no usable entry | Reason `blocked`, as today. |
   | `stopReason` `refusal` | Reason `blocked`. |
   | `stopReason` `max_tokens` or `max_turn_requests` | The complete entries `parse_reply` keeps; the rest are missing lines, as with a cut-off reply. With no complete entry, `NO_USABLE_ENTRY` with reason `failed`, as `end_turn` with no entry. |
   | `stopReason` `cancelled` | Reason `failed`. |
   | `QUOTA` matching any JSON-RPC error message or its `data`, stderr, or reply text with no usable entry | Reason `quota`, with `reset_s` from `quota_reset_seconds`. |
   | A JSON-RPC error whose message holds "sensitive words" or "Prohibited Use" (the October block text) | Reason `blocked`. |
   | "Authentication required" | "agy is not signed in for the user running the server", reason `None`: fail, or one hand-off to the fallback, with no retry or split, as `NO_AGY` does today. |
| A `session/set_mode` or `session/set_model` error | The error, naming the mode or model, reason `None`. |
| A `tool_call` update | "agy tried to use a tool: <name>", reason `None`, as the assistant's tool kill. |
   | The process exits, or prints a line that is not JSON | "agy exited" or "agy printed …", reason `failed`, with stderr hidden as today (`_error` replaces the prompt with `<prompt>`). |

   - **Every non-`end_turn` stop, empty reply or JSON-RPC error** keeps the raw messages agy sent in `diagnostic_response`. Our own requests are never recorded. The prompt is hidden both as it is and in its JSON-escaped form (`json.dumps(prompt)[1:-1]`), because inside a JSON message it is escaped. Error details then show what agy sent, and the first real block can be read there.
   - **Shared helpers:** `_quota_error`, `quota_reset_seconds`, `_error`, `REFUSAL`, `BLOCKED` and `QUOTA` are imported from `agy_runner.py`, as `agy_chat.py` already does. Nothing moves.

4. **Not changed:**
   - the assistant's agy chat (`app/assistant/agy_chat.py`) keeps `agy -p` with stream-json;
   - the agy usage panel;
   - `AGY_NO_TOOLS` for the command-line runner;
   - `ESCALATE_PROMPT_BUDGET` stays 28,500 here. The grouped Escalate spec decides budgets per runner, and an agy runner on ACP counts as uncapped there.

## Not built

- **A long-lived shared `agy acp` process with a session per call.** It would save process start-up, which was not measured. Build it only if start-up shows up in latency, because it adds session clean-up, crash recovery and Stop handling.
- **The `_meta.antigravity.systemPrompt.append` field.** The bare agent already drops agy's system prompt, and the prompt stays one text block, as today.
- **Images and resuming a session.**

## Tests (written first)

A fake ACP server, `tests/fake_agy_acp.py`, in the style of `fake_vntextpatch.py`. It reads JSON-RPC lines, answers by a scenario named in an environment variable, and records what it received.

- **Normal reply:** a reply in several chunks is joined and parsed; tokens come from `usage`; the messages arrive in the order `initialize`, `session/new`, `session/set_model`, `session/prompt`; the prompt is the system part, a blank line, then the user part.
- **Custom agent:** the agent file is written and `--agent tsumugi-runner` passed; with Custom agent off, `runner_named` gives `AgyRunner` even on `"acp"`, and the switch route refuses `"acp"` while Custom agent is off (or the UI disables it; the plan picks one).
- **Mode:** a server that reports `auto` gets `session/set_mode default` before the prompt; a `set_mode` error fails the call with reason `None`.
- **Long prompt:** a 45,000-character prompt is sent whole; no too-long error.
- **Tools:** a `tool_call` update fails the call with reason `None` and the process is gone; a permission request is answered `cancelled`.
- **Stdio:**
  - about 1 MB of notifications before the prompt is read, with no hang;
  - a flood of stderr, with no hang;
  - the server exits while we write, which raises `RunnerError` and nothing else;
  - CRLF line ends;
  - a line that is not JSON is skipped;
  - two calls in parallel keep their replies apart;
  - unknown update kinds and thought chunks stay out of the reply text.
- **Diagnostics:** a JSON-RPC error carrying the prompt in escaped form shows `<prompt>`, never the prompt.
- **Each outcome row** in the table above gives its reason, and a quota error gives `reset_s` from "Resets in 21m26s".
- **Unknown model:** a `set_model` error fails the call and names the model.
- **Timeout:** a hang past `timeout_s` (no grace) kills the tree and raises reason `timeout`; the process leaves the live set.
- **Stop:** killing the tracked process mid-call raises, and nothing is left running.
- **Content guard:** with the guard on, a prompt holding explicit text never starts a process.
- **`runner_named`:** gives `AgyAcpRunner` for `"acp"` and `AgyRunner` for `"cli"` or a missing setting; `prompt_limit` is None for agy on ACP.
- **Settings:** the route saves the setting, `GET /api/settings` returns it, and an unknown value is a 422.
- **Frontend:** the switch saves at once and reads back; the e2e layout sweep of the CLI runners card still passes.

## Field check (owner's Windows box, after deploy)

1. **Tool lockdown first,** through a probe script run as a hidden scheduled task, with the owner's own agy settings in place. Ask agy to create a file in its working folder. Pass: the file does not exist afterwards, and the log shows a refused permission request, a failed call, or a refusal. Fail: stop the rollout.
2. Turn Custom agent on, then the switch to ACP.
3. Prompt Studio Try it on dc5, on Draft, Review, Fluency and Escalate, on a hydrogen and a neon runner. Token counts sit close to the command-line runner's (bare agent on). Log the time from start to `session/prompt` and compare total latency with today's `agy -p`.
4. A pipeline run on one small file of a new or copied project: every stage answers, Stop during a call ends it at once, and Task Manager shows no `agy` process left.
5. A prompt over 30,000 characters through Try it with a large Draft chunk: it answers where the command-line runner refused it.
6. Turn the switch back to Command line: the next call goes through `agy -p`.
7. The CLI runners card in Light and Dark at 896 and 1440 px.
8. **Watch the first block and the first quota hit:** read their Error details (the raw ACP messages), and adjust the outcome table if the shape differs.

## Limits (for `docs/known-limits.md`)

- There is no `--settings` on ACP, so `AGY_NO_TOOLS` is not applied. Tools are kept off by the bare agent, the `default` mode, refusing every permission request, and failing the call at the first tool call. A fast tool agy runs without asking would show only as that tool call, after it ran. ACP is therefore off whenever Custom agent is off. With the bare agent, agy still has `list_resources`, `read_resource` and `manage_task`. The first two have nothing to reach with no MCP servers given, and any use of a tool fails the call.
- How a prompt-filter block and a quota error look through ACP is unknown. The rules above match today's texts and are checked on the first real case.
- ACP needs agy signed in for the user running the server. It does not work over SSH.
- One process per call keeps agy's start-up cost on every call, plus up to four short requests before the prompt (`initialize`, `session/new`, `session/set_mode`, `session/set_model`).
