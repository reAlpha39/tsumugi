# agy per-call overhead: probe (2026-12-09)

Research only. No product code, template, runner or project changes. Probes ran on the Mac (agy 1.5.27, same version as the Windows box), 4 trivial calls on `gemini-4-hydrogen-medium`. Raw envelopes and prompt dumps in the session scratchpad (not kept).

## Why

The weekly Gemini quota in agy is nearly used up (4% left at the time of writing, reset 2026-12-12 22:40Z). The 2026-12-09 hydrogen-low screens showed a lower thinking budget saves little: a call's input is about 30k tokens, and most of it is agy's own system prompt, not ours (a one-line re-review request is 29.7k in).

`agy usage --json` says: "Quota is consumed proportionally to the cost of the tokens." So input tokens count, and `remaining_fraction` gives the remaining share to many decimals (usable for a before/after measure when nothing else runs).

## Measured (prompt "Reply with the single word OK.", same `--settings` as `AGY_NO_TOOLS`)

| Call | Input tokens |
|---|---|
| Default (as the runner calls agy today) | 18,463 |
| `--disable-slash-commands` | 18,461 |
| `--agent=tsumugi-bare` (`tools: []`, one-line body) | 11,037 |
| `--agent=tsumugi-bare2` (also `inheritCustomizations: false`, `inheritMcp: false`, `skills: []`, `plugins: []`, `mcpServers: []`) | **3,506** |

- The agent file sits in the call's working folder as `.agents/agents/<name>.md` with `mainAgent: true`, `subagent: false`. The runner already runs agy in an empty temp folder, so it could write the file there per call.
- The default prompt carries the owner's agy plugins: the MCP server and tool list, every skill's name and description, the subagent list, and the artifact guide. The bare agent drops them; about 3.5k of agy's core prompt remains.
- `--model` survives `--agent=` (the stored prompt names `gemini-4-hydrogen-medium`).
- The flag must be one argv element, `--agent=<name>`; `--agent <name>` was refused ("flags provided but not defined").
- Frontmatter keys found in the agy binary: `tools`, `enabledTools`, `disabledTools`, `inheritCustomizations`, `inheritMcp`, `inheritScopes`, `skills`, `preloadSkills`, `plugins`, `mcpServers`, `rules`, `mainAgent`, `subagent`, `model`, `agents`.

## Windows pair (2026-12-09, owner's box, hidden one-off scheduled task, same prompt and agent file)

| Call | Input tokens | Wall time |
|---|---|---|
| Default | 26,809 | 10.3 s |
| `--agent=tsumugi-bare` (the bare2 file above, written into the call's working folder) | **2,967** | 7.3 s |

- Both answered `OK`, exit 0. The workspace agent file is picked up on Windows.
- The bare agent removes about 23.8k input tokens per call (89% of a trivial call).
- `agy usage` on the box read 4.83% weekly before and 4.44% after the two calls. That drop cannot be put on these calls alone (other agy use may have run at the same time; the Mac had read 4.47% a few minutes earlier, so the two machines may not share an account or the share refills gradually). Quota effect stays unmeasured.
- The task and temp folder were removed afterwards.

## Expected effect (token counts from earlier runs, overhead from the Windows pair)

- Draft call (30.7k in, about 4.3k out): input falls to about 7k. Quota saving depends on hydrogen's output/input price ratio, which is not published here: roughly 35-65% per call for a ratio between 8 and 2.
- Re-review and other output-light calls (about 30k in, under 1k out): input falls to about 6k, roughly 60-75%.
- Also a robustness gain: the runner stops depending on the owner's personal agy plugins, skills and MCP servers.

## Open, before any product change

1. ~~Windows pair~~: done, see above.
2. **Quality screen, frozen before any call:** the bare agent changes the model's system prompt, so output may change.
   - Hard Draft lines: `.superpowers/gemini4-hard` set, 15 calls, baseline hydrogen-medium 10 of 18 (same rule as `2026-12-09-hydrogen-low-draft-protocol.md`).
   - Re-review safety set rr3: 60 calls. There is no hydrogen-medium baseline on rr3, so either an absolute bar (catch 9 or more of 10 `must_restore`, wrong restores on `should_keep` at most 22 of 88 scaled, that is 11 of 44) is frozen now, or both arms run.
   - The agent body text is frozen with the protocol; editing it later voids the screen.
3. **Prompt filter:** Google's filter judges the whole prompt. Without about 15k of neutral system text, the block rate on adult scenes may change. Watch blocks in the first real run.
4. Keep `AGY_NO_TOOLS` in `--settings`; `tools: []` is not proven to replace the deny rules.
5. Do not use `agy plugin disable` on the owner's box: it changes their personal agy setup. The per-call agent avoids that.

## Other levers (not tested)

- **Fewer Fluency calls.** Fluency sends 5 lines per call (`FLUENCY_LINES`), about 6 times Draft's call count. Once overhead is small this matters less. It is the owner's stacked default, so any change needs their read.
- **The other agy pool.** "Claude and GPT models" (Claude Sonnet 5.5, Claude Opus 5.5) has its own weekly limit, 98% left. Moving a stage there spends no Gemini quota, but it is an untested writer for this project, and adult scenes may be refused.

## Mini check on the owner's box (2026-12-10)

Eight calls on `gemini-4-hydrogen-medium` from a hidden one-off scheduled task, through the runner's own `translate()`. The bare arm used a harness patch: `command()` adds `--agent=tsumugi-runner`, and the call's temp folder gets the agent file. The agent body was changed before the run to "Follow the user's instructions exactly and reply with only what they ask for." (the earlier "plain text" wording conflicts with the JSON replies every stage asks for). Records are in `.superpowers/agy-bare/mini/` (git-ignored). The task and temp folder were removed afterwards.

| Call | Input | Output (thinking) | Cached input | Total | Replies |
|---|---|---|---|---|---|
| Draft chunk `new\|doinaka\|2\|1` (11 lines), today | 30,081 | 2,352 (1,921) | 0 | 32,433 | 11 of 11 |
| Same chunk, bare | 6,294 | 2,650 (2,215) | 0 | 8,944 | 11 of 11 |
| Re-review `S-fq-20`, today | 29,743 | 861 (799) | 0 | 30,604 | `restore` |
| Same item, bare | 5,962 | 951 (896) | 0 | 6,913 | `restore` |

- **Input per call:** about 23.8k lower on both calls (Draft −79%, re-review −80%).
- **Total tokens:** Draft −72%, re-review −77%.
- **No cached input in either arm.** agy does not bill its own prompt as cached input, so the token drop is a real cost drop.
- **Output:** slightly higher in the bare arm on both calls (one call each, so this may be noise). The screen measures it.
- **Replies parse:** the Draft reply has every line; 6 of 11 English lines are identical to today's call. Both re-review calls restored the dropped hedge, with the same reason.
- **Missing agent file:** agy fails the call with `error: unknown agent "tsumugi-runner"`. There is no silent fallback to the default prompt, so the runner sees an ordinary agy failure.
- **Tools-off canaries (shell, read, write):** none leaked. The model said the tools were not available.
  - The bare agent still lists three built-in tools: `list_resources`, `read_resource` and `manage_task`. So `tools: []` does not remove every tool, and `AGY_NO_TOOLS` must stay.
  - `disabledTools` might remove those three; not tested.
- **Quota read:** weekly `remaining_fraction` went from 6.75% to 3.74% across the run, and the 5-hour bucket from 100% to 96.9%. The run was split by a script crash about 10 minutes long (a temp-folder cleanup on Windows; fixed and resumed), and other agy use may have run during it. The probe's roughly 105k tokens cannot be tied to that drop; the quota effect stays unmeasured.
