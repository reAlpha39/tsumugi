# X3: Let an agent extract on an API runner

Date: 2026-10-31. Extends spec 2.6 (Let an agent extract), X1 (`2026-10-29-static-cxdec-extract-design.md`) and X2 (`2026-10-29-cxdec-extract-button-design.md`). Only what changes is stated here.

## Why

Let an agent extract runs only on the agy CLI. The owner wants to pick the runner, including the API runners already set up in Settings, so a game agy cannot handle (or a session where agy is not signed in) can still be extracted by an agent.

The trigger was JK Trouble (project `jktm`, 2026-10-31). Cxdec_Tools crashed on it ("salt pointer pattern not found") because the game uses the older `CxEncryption` scheme, not Hxv4. GARbro knows that game by name and picks the scheme from the exe in the folder, so an agent that can download GARbro, unpack it and run its console on `data.xp3` should get the scripts out. That is the kind of run this part must allow.

## Goals

- A runner select for Let an agent extract, saved per project, listing every agy and every API runner in Settings.
- An API runner runs the same job as agy: same goal, instructions, 30-minute limit, Stop, game-folder check, download log, notes, after-run checks and import.
- On an API runner the agent can do only what the app's tools allow, and those rules are enforced in code, not only stated in the instructions.
- A program the agent downloaded runs only after the owner allows it (Approval), unless the project is set to Yolo.

## Non-goals

- No change to the Extract with Cxdec_Tools button. Its archive check and clearer error are a separate small change.
- GARbro is not bundled. The agent downloads it.
- No web search tool. The agent reads pages and the GitHub API through its fetch tool.
- No running the game, no writes to the game folder, no Dump by playing from the agent (unchanged from X1).

## Anti-goals

- A free shell for the API agent. Every action goes through a named tool with checked arguments.
- Any write by the app's own tools outside the agent's work folder and `dump\`, whatever path the model sends (`..`, absolute paths, links and junctions included). A program started by `run` is held only by the argument check and the owner's Allow (see `run`).
- A downloaded program running in Approval mode before the owner allows that exact file.
- A change in behaviour for projects that never touch the new select: agy stays the default.

## Runner choice

- The select sits beside Let an agent extract on the Get the raw scripts panel (`GetScriptsPanel`). It lists the agy runners and the API runners from Settings, by name.
- Stored as `stage_runners["extract"]`. Unset means today's behaviour: agy from `settings.agy_path` with no `--model`.
- An agy runner chosen in the select runs today's agy job with `--model <runner.model>` added.
- An API runner runs the new tool loop below.
- A runner that no longer exists in Settings is refused at start (409, "the extract runner is not in Settings").
- The select is disabled while an extract is running.
- The runner select is an ordinary project setting. Changing `extract_mode` needs `require_host_action` (*my call*: Yolo lets a downloaded program run, so only a session that could start an extract may turn it on). The runner and the mode are read once when a run starts and stay fixed for that run.

## The API agent

### Loop

- One chat per run through `ApiRunner.chat` (the assistant's tool-calling path, non-streaming is fine). The system prompt is the same `INSTRUCTIONS.md` text the agy run gets, with the tool names in place of shell commands. `write_instructions` still writes the file so the run is auditable.
- The run ends when the model answers without a tool call, on Stop, at the 30-minute limit, or after 300 tool calls. Hitting the call limit ends the run like the timeout (`failed`, dump not imported).
- After the loop ends, everything after agy's `_watch` runs unchanged: `_report`, `after_run_events`, and `_import_dump` when the run ended on its own.
- Log rows match the agy run (X1's stream parsing): each tool call is a `tool` event (a decision kind), its result an `output` event with the full result in `data.detail`, and the model's own text a decision row. Tokens per step go in the event data.
- The runner's API key and the access token are scrubbed from everything logged or sent back (reuse `assistant/scrub.py`).
- A model reply with an unknown tool, bad arguments or a refused path gets an error result back, and the loop goes on. The error counts as a call.
- Context stays bounded (*my call*): the newest 20 tool results go back to the model in full, and older ones are cut to their first 500 characters plus a "trimmed" mark. If the provider still refuses the chat as too long, the run ends `failed` with that reason in the log.

### Tools

Paths are relative to the agent's work folder (`agent-extract\`) unless a tool says otherwise. Read tools may also read the game folder, the bundled tools folder, the user tools folder and `dump\`. Write tools write only under `agent-extract\` and `dump\`. Every path is resolved, and anything that lands outside the allowed roots, or passes through a link or junction, is refused.

| Tool | Does | Limits |
| :--- | :--- | :--- |
| `list_dir(path)` | Names, sizes, file or folder | Readable roots; first 500 entries plus a count |
| `read_file(path, offset?, length?)` | Text as text; binary as hex of the bytes asked for | Readable roots; text capped at 20,000 characters; binary capped at 4,096 bytes |
| `file_info(path)` | Size, mtime, SHA-256 | Readable roots |
| `copy_file(src, dest)` | Copies a file | Source in readable roots; destination under `agent-extract\` or `dump\` |
| `copy_files(src_dir, pattern, dest_dir, flat?)` | Copies every file under `src_dir` matching a glob in one call (*my call*: 283 scenes must not cost 283 calls); `flat` drops the subfolders | Same roots as `copy_file`; returns the count and the first 50 names; the later of two same-named files wins when flat |
| `write_file(path, text)` | Writes text (notes, a config) | Under `agent-extract\` or `dump\`; 200,000 characters |
| `fetch_url(url)` | GET a page, returned as text | http(s) only; text capped at 20,000 characters; HTML stripped to text |
| `download(url, name)` | Saves a URL into `downloads\` | http(s) only; 500 MB cap; logs URL, name and SHA-256 at once |
| `unzip(path, dest)` | Unpacks a `.zip` with the standard library | Source and destination under `downloads\`; entries that escape the destination are refused |
| `run(program, args, reason, cwd?, timeout_s?)` | Runs one program, argument list, no shell | See below |

`fetch_url` and `download` (*my call*): the host of the URL is resolved and refused when any address is loopback, private, link-local, multicast or unspecified, so the agent cannot reach this server, the router or the LAN. Redirects are followed by hand, at most 5 hops, each hop checked the same way.

`run`:
- `program` is a bundled tool (by its path under the tools folder or the user tools folder) or any file under `agent-extract\downloads\`, whatever put it there (`download`, `unzip`, or a program such as `7zr.exe` unpacking into it).
- Arguments are a list of strings, never a shell line. `cwd` must be under `agent-extract\`; the default is `agent-extract\`.
- Best-effort argument check (owner's decision, 2026-10-31): an argument that is an absolute path, or contains `..`, or holds one after a `=` or `:` switch prefix (`-o=E:\x`, `/out:E:\x`), must resolve inside the readable roots, and it must sit under `agent-extract\` or `dump\` unless it points at an existing file or folder in the readable roots (an input). Otherwise the call is refused. This cannot stop a native program from writing wherever its own logic chooses; the owner's Allow is the boundary, and the game-folder comparison after the run is the backstop. Bundled tools get the same check.
- Each call has its own timeout (default 10 minutes, the model may ask for less) and counts against the 30-minute run.
- Output is captured and capped (last 20,000 characters to the model, full text in the event's `detail` up to the same cap as X1's output).
- The process is tracked like X2's tool (`cxdec_process` Job Object on Windows), so Stop, the run deadline and a server exit also kill its children.

### Approval and Yolo

- A per-project mode, `extract_mode`, `approval` (default) or `yolo`, set next to the runner select. It applies to API runs only.
- In Approval, the first `run` of a file under `downloads\` (keyed by its SHA-256) stops the loop and puts a card in the extract log: program path, the URL it came from (or "made in downloads" for a file no `download` call fetched directly), SHA-256, the arguments, and the agent's reason (`run`'s required `reason`). Allow and Deny.
- Allow approves the program, not one argument list: later runs of the same SHA-256 in that run do not ask, whatever their arguments (owner's decision, 2026-10-31). Every new SHA-256 asks, so a program written by another downloaded program still asks.
- While a card waits, the run is paused and its 30-minute clock stops. Stop still ends the run.
- Allow runs the program and remembers its SHA-256 for the rest of the run. A changed file asks again. Deny sends "The owner declined this program." back as the tool result, and the agent carries on.
- Answering a card is a host action (`require_host_action`): the program runs on the Windows box.
- In Yolo, no card. The run and its hash are still logged.
- Bundled tools never ask.

## What stays the same

- The agy path, its instructions file, its stream parsing and its flags.
- One extract at a time per project, and no extract while a pipeline run or a dump is live.
- The game-folder snapshot before and after, the downloads list with SHA-256, the notes as the job's decision, `after_run_events`, and the import of `dump\`.
- Starting an extract stays a host action.

## Left to the builder

- Where the card lives in the log component, and its look, within the UI rules in AGENTS.md (no shadows, no gradients, Paper Soft cards).
- How the paused clock is stored, the exact tool schemas, the HTML-to-text method, and how the system prompt rewords the shell steps as tool calls.
- How much of the assistant's card code to reuse, against a small extract-only card.

## Field check

On JK Trouble (`jktm`), with an API runner and Approval:
- The agent finds GARbro and downloads it, gets a `.rar` unpacked (through a downloaded `7zr.exe`, which asks first), and asks again before running `GARbro.Console`.
- Allow both; `scn\*.scn` lands in `dump\` with real names and imports.
- Then a Deny, a Stop while a card waits, and one Yolo run.
- The game folder does not change.
