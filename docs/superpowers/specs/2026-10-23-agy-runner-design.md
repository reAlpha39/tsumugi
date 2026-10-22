# The `agy` Runner for the Draft Stage

**Design Specification**
**Date:** 2026-10-23
**Status:** Approved by the owner in chat ("lgtm", 2026-10-23)
**Extends:** `2026-10-21-game-translator-design.md` sections 5.1 and 8 (the "v1 spec"). Everything not mentioned here stays as the v1 spec says. This is the slice of milestone M4 that the draft stage needs; escalate with script search, review and fluency stay with M3.

---

## 1. Intent

Let the owner pick a runner that translates a chunk by running the Antigravity CLI (`agy`) instead of calling an HTTP API, so the draft stage can use `gemini-3.8-flash-medium` (and any other model `agy models` lists) with the owner's agy login and no API key.

**Why:** the owner has agy signed in on the Windows machine and wants to translate the D.C.5 dump with it. Today `RunnerConfig.type` is `Literal["api"]` and no runners exist.

### 1.1 Goals

1. A runner kind `agy` next to `api`, configurable in Settings: name, model, parallel, timeout.
2. The draft stage runs a chunk through `agy` and gets the same result as the API runner: per-line translations with optional notes, token counts, latency, model and author.
3. A hung or failed `agy` call fails the chunk cleanly and never leaves a process running.

### 1.2 Non-goals

- Escalate with script search, review and fluency stages (M3). No per-line agent runs.
- An `--effort` setting. The effort is part of the model id (`gemini-3.8-flash-low|medium|high`).
- A model picker that calls `agy models`. The model is a text field; the owner copies the id.
- Chunks longer than the Windows command line allows (see 2.4).
- Giving the agent tools, folders or write access.

### 1.3 Anti-goals (failure even if it technically works)

- An `agy` process left running after a timeout, an error or a server exit.
- The agent able to read or write the game folder, the workspace or the repo.
- A chunk reported as translated when `agy` returned nothing (an empty `response` with `status: SUCCESS` happens on a stall).
- Any change to how API runners, their keys or the Kirikiri import and export behave.

---

## 2. Decided

### 2.1 What `agy` does (measured on the owner's machine, 2026-10-23)

- `agy -p <prompt> --model <id> --output-format json --print-timeout <n>s` prints one JSON envelope on stdout: `{"conversation_id", "status", "response", "duration_seconds", "num_turns", "usage": {"input_tokens", "output_tokens", "thinking_tokens", "cache_read_tokens", "total_tokens"}}`. `response` is the model's text; it may be wrapped in a code fence.
- A real draft prompt for 3 lines, started from Python with the prompt as one argument, took 14 s (8.4 s in the model), answered with valid JSON and kept the `[[T0]]` token.
- Each call carries about 24K input tokens of agy's own overhead, so larger chunks are cheaper per line.
- Asking the agent to read the request from a file in its working folder made it think for the full 119 s and return an empty `response` with `status: SUCCESS`. The prompt therefore goes inline, and an empty `response` is a failure.
- `agy models` lists the models. The effort tiers are separate ids, for example `gemini-3.8-flash-medium` ("Gemini 3.8 Flash (Medium)").
- Over ssh a PowerShell-built prompt with double quotes is mangled (exit 2). The app starts `agy` with an argument list from Python, which quotes correctly.

### 2.2 Configuration

- `RunnerConfig` gets `type: Literal["api", "agy"]`. For `agy`, `base_url` and `json_mode` do not apply: `base_url` becomes optional and is required only for `api` (a validator says so); an `agy` runner stores no key and the key routes treat it as having none.
- `model` is the agy model id. `max_concurrency` (default 2) and `timeout_s` (default 600, the v1 spec's 10 minutes for an agy chunk) keep their meaning. An `agy` runner's default timeout in the editor is 600; an `api` runner keeps 120.
- The executable is the existing host setting `agy_path`. The check that it points at a file (also used by Let an agent extract) resolves it the way Windows does, so `...\agy` finds `agy.exe`; one shared helper does this for both.

### 2.3 Running a chunk

- Command: `[agy, "-p", system + "\n\n" + user, "--model", model, "--output-format", "json", "--print-timeout", f"{timeout_s}s"]`, no other flags. Working directory: a new empty temporary folder, removed afterwards. No `--add-dir`, no `--dangerously-skip-permissions`.
- Start the process in its own process group (as `extracting.py` does) and read it with a hard timeout slightly above `timeout_s`; on timeout, kill the whole tree with the existing `kill_tree`, and register the process so the exit handler can kill it too (reuse the live-process set from `extracting.py`).
- Parse stdout as the envelope. Success needs: exit code 0, `status == "SUCCESS"` and a non-empty `response`. Anything else raises `RunnerError` with a short message (never the prompt). A reply that parses to no usable lines is handled by the pipeline as for the API runner (every id missing, one retry).
- `response` goes through the existing `parse_reply`. `RunnerResult`: `tokens_in = usage.input_tokens`, `tokens_out = usage.output_tokens`, `latency_ms` from the measured clock, `model` the configured id. `author = f"agy:{model}"`, `name` the runner's name.
- If `system + "\n\n" + user` is longer than 30,000 characters, raise `RunnerError("chunk too long for the command line; lower the chunk size")` before starting anything.

### 2.4 Settings screen

- The runner row gets a Kind choice (API or agy). For agy the base URL, key and JSON-mode controls are hidden and the model field says to copy the id from `agy models`. Saving an agy runner sends `type: "agy"` and no `base_url`.
- Copy follows the product rules: plain sentences, no all-caps, no emoji, no cards or shadows.

---

## 3. Left to the Builder

- Where the shared "resolve the agy executable" helper lives.
- How `RunnerConfig` validation reports a missing `base_url` for `api`, and how the `/api/settings` view and the stage-runner pickers show an agy runner.
- Whether the live-process set moves out of `extracting.py` into a small shared module.
- The exact `RunnerError` wording and how an agy failure is shown in the Run activity log.

---

## 4. Decision Log

**Owner's decisions (2026-10-23):** build the pipeline runner (not the extraction settings); model `gemini3.8`, medium effort; finish this slice before M2/M3; "lgtm" on the description.

**Assistant's calls (check these):**

- The effort is the model id; no `--effort` flag and no effort field.
- Model is a text field, not a picker.
- Prompt inline, empty cwd, no tools, no skip-permissions flag.
- 30,000-character prompt cap with a clear error, instead of a stdin or file path.
- Default agy timeout 600 s; `max_concurrency` default 2.
- Shared executable-resolution helper also fixes the extraction route's `.exe` check.
