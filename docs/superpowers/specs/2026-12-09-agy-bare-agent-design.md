# agy calls through a bare agent (design)

Date: 2026-12-09, revised 2026-12-10 after review and a mini check. Status: draft, awaiting the owner's approval. The screen in `docs/2026-12-09-agy-bare-agent-screen-protocol.md` runs after the quota reset (2026-12-12 22:40Z). Nothing is built before it passes.

## Why

agy's weekly Gemini quota is nearly used up, and `agy usage --json` says quota "is consumed proportionally to the cost of the tokens". Most of each call's input is agy's own system prompt, not ours. That prompt lists the plugins, skills, MCP servers and subagents installed on the machine, plus the artifact guide, so its size depends on the machine (18.5k tokens on the Mac, 26.8k on the owner's box).

An agent file passed with `--agent=`, with no tools and nothing inherited, removes it. All numbers below were measured on the owner's box (`docs/2026-12-09-agy-overhead-probe.md`):

| Call | Today (input / total) | Bare (input / total) |
|---|---|---|
| "Reply OK" | 26,809 / 26,835 | 2,967 / 2,991 |
| Draft chunk (11 lines) | 30,081 / 32,433 | 6,294 / 8,944 |
| Re-review (1 line) | 29,743 / 30,604 | 5,962 / 6,913 |

agy reported no cached input in either arm, so the token drop is a cost drop. Output was slightly higher in the bare arm on both real calls (one call each); the screen measures it. The effect on the weekly quota share has not been measured: other agy use runs at the same time.

## Change

- **The agent file:** before each call, `AgyRunner._run` writes `.agents/agents/tsumugi-runner.md` into the empty temp folder it already runs agy in. The text is a constant, `AGY_AGENT` in `app/core/agy.py`, frozen with the screen protocol:

  ```
  ---
  name: tsumugi-runner
  description: Bare text-in text-out translator with no tools.
  mainAgent: true
  subagent: false
  tools: []
  inheritCustomizations: false
  inheritMcp: false
  skills: []
  plugins: []
  mcpServers: []
  ---
  Follow the user's instructions exactly and reply with only what they ask for.
  ```

- **The flag:** `AgyRunner.command()` adds `--agent=tsumugi-runner` as one argv element, so `_command_units` counts it. As two elements, `--agent tsumugi-runner` is refused.
- **What stays the same:**
  - The prompt is sent as today: system, a blank line, user, as one `-p` argument.
  - `--settings AGY_NO_TOOLS` stays. The bare agent still lists three built-in tools (`list_resources`, `read_resource`, `manage_task`), so `tools: []` does not replace the deny rules.
- **When something is missing:**
  - A file that cannot be written fails the call with `RunnerError`, and no process starts.
  - A missing or unknown agent fails the call in agy itself (`error: unknown agent "tsumugi-runner"`, measured), so there is no silent fallback to the default prompt.
- **No setting:** every agy runner uses the agent; there is no runner option. Undoing it means a code revert and a deploy.
- **The owner's agy setup is left alone:** this is not `agy plugin disable`.

## Not changed

- The assistant's agy chat (`agy_chat.py`): a follow-up candidate once this is field-checked.
- The usage read (`agy_usage.py`).
- Prompts, chunk sizes, Fluency's 5 lines per call, and `MAX_PROMPT_CHARS`.
- Prompt-filter and quota handling.

## Order

1. **Screen** (protocol beside this spec). The harness patches the live runner the same way: `command()` adds the flag, and the agent file is written into the temp folder `_run` makes. No product code is touched.
2. **Build, only if the screen passes.** Tests first:
   - argv holds `--agent=tsumugi-runner` as one element, and `AGY_NO_TOOLS` still follows `--settings`;
   - the agent file exists in the call's working folder, with the frozen text, when agy starts;
   - a failed write raises `RunnerError` and starts no process;
   - the agy error `unknown agent` surfaces as a runner failure.
3. **Merge and deploy**, with the owner's OK.

## Risks

- **Prompt filter:** Google's filter judges the whole prompt. Without about 24k of neutral system text, the share of blocked calls on adult scenes may change. The screen has no adult material, so this is checked in the field.
- **Undocumented keys:** the frontmatter keys were found in the agy 1.5.27 binary, not in its docs. A later agy may ignore them without an error, and the overhead would come back. The field check reads `tokens_in`, and this goes into `docs/known-limits.md`.
- **The model's own system prompt changes,** so its output may change. The screen tests this on the hard Draft lines and the re-review safety set; first Review, Fluency, Auto-fix, Escalate, Judge and Reference are not screened.

## Field check after deploy

On the first pipeline run with agy stages:

- **Input tokens:** for each agy runner and stage, the median `tokens_in` per call is at least 20k below the previous run's (`AiResponse`). Neon runners (Escalate, Judge, Reference) are included.
- **Prompt filter:** calls blocked by agy's prompt filter per 1,000 agy calls, against the project's previous run, judged only after at least 500 agy calls. If the rate doubles, stop and ask the owner; undoing it needs a revert and a deploy.
- **Quota:** the agy weekly `remaining_fraction` before and after the run, per 1,000 lines (noisy when other agy use runs at the same time).
