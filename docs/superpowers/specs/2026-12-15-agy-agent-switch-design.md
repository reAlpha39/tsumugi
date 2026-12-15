# Per-CLI switch for the custom agent

Date: 2026-12-15. Small change; short design.

## Why

Every agy runner call goes through the bare agent `tsumugi-runner` (`AGY_AGENT` in `app/core/agy.py`, merged 2026-12-13), which replaces agy's own system prompt. On 2026-12-15 the Mac agy account was disabled for a Terms violation. The owner wants a way to send agy calls with agy's stock system prompt again, in case the bare agent counts against the account, without removing the agent code. Other CLI runners (Codex and others) will come later, and each will get its own switch.

## Goals

- One app-wide switch per CLI, "Use custom agent". Today the only CLI is agy.
- Off by default (owner, 2026-12-15): once this is deployed, agy calls go back to agy's own system prompt until the owner turns the switch on.
- Any signed-in session may change it, a LAN session included (owner, 2026-12-15).

## Non-goals

- No per-runner setting, and nothing for API runners: they never used the agent.
- The assistant's agy chat (`app/assistant/agy_chat.py`) never used the agent and does not change.
- `AGY_NO_TOOLS` (`--settings`) stays on whatever the switch says.
- No Codex runner. The design only leaves room for one.

## Approaches

1. **One app-wide switch per CLI** (picked by the owner). It matches the reason for the change, which is about the account behind a CLI, not any one runner.
2. A per-runner checkbox on the runner card. Rejected: the worry is about the account, so a mixed setup leaves it open.
3. One switch for every CLI. Rejected by the owner: each CLI will want its own.
4. Remove the bare agent outright. Rejected: it loses the measured token saving (about 31k down to 4k input tokens per call), and the switch keeps that option open.

Where the switch sits was settled with mockups: not in Host and access (a LAN session sees no host form there, so the switch looked out of place), not inside the Runners card heading or under its table, but in a new section of its own under Runners.

## Design

- **Setting.** `Settings.cli_custom_agent: dict[str, bool] = {}` in `app/core/config.py`, keyed by runner type. Today the only key is `"agy"`. A missing key means off, so a `settings.json` from before this change reads as off for every CLI.
- **Runner.** `runner_named` (`app/translation/pipeline.py`) passes `settings.cli_custom_agent.get("agy", False)` into `AgyRunner`. With the switch off, `command()` leaves out `--agent=tsumugi-runner` and `_run()` writes no `.agents/agents/` file; the temp working folder stays as it is. With it on, behaviour is unchanged. Every place that builds a runner goes through `runner_named` (pipeline stages through `runner_for`, Reference through `prepare_runner_for`, Prompt Studio's Try it), so each one follows the switch.
- **Timing.** A runner is built when a job or a try starts, from the settings at that moment. A run already going keeps the value it started with; the next run follows the switch.
- **API.** `PUT /api/settings/cli-custom-agent` with `{cli: "agy", enabled: bool}`; `cli` must be a CLI runner type (today only `"agy"`), else 422. It is not host-only: any signed-in session may call it, as with `PUT /assistant`. It saves through `save_changes`, updates `app.state.settings` straight away, and returns `{cli_custom_agent: {...}}`. `GET /settings`, which every session can read, gains `cli_custom_agent`.
- **UI.** Settings > Pipeline and runners, a new section under Runners headed "CLI runners": one row per CLI, rows divided by a 1px rule: the CLI's name ("agy") in semibold on the left, and on the right a two-way switch, "Custom agent | CLI default" (a radio group styled like the assistant's `ModeSwitch`; picked from three mockups by the owner, 2026-12-15). Picking a side saves at once and goes back to the old side with an error toast if the save fails; the switch is disabled while the save runs. It is not part of any form's unsaved-changes baseline. Under the rows, one muted footnote, as the Runners card has for stored keys (asked for by the owner, 2026-12-15): "A custom agent replaces the CLI's own system prompt with a short one, so the CLI works more like a plain model, which its provider's terms may not allow." The page lives under a project, but the switch is app-wide, as the runners are.
- **Tests.**
  - Backend: `AgyRunner` with the switch off has no `--agent=` argument and writes no agent file; with it on, it keeps today's argument and file. `runner_named` passes the setting through, and a missing key reads as off. The route saves the value, a LAN session can change it, and an unknown `cli` is refused.
  - Frontend: the switch shows the saved side, sends the request when the other side is picked, and goes back when the save fails.
  - e2e: the layout sweep checks that the new section fits on Pipeline and runners.
- **Docs.** `docs/known-limits.md` ("agy bare agent") notes that the agent is off by default and is turned on in Settings > Pipeline and runners; it carries no note on the Antigravity terms (owner, 2026-12-15). `AGENTS.md` gets a status entry.

## Left to the builder

- The names of the frontend component and service function.
- Whether `AgyRunner` takes the switch as a constructor argument or reads it another way. Either is fine as long as `runner_named` is the only place that decides.

## Field check

After deploy on the Windows box:

- With the switch off (the default), run one agy call (Prompt Studio's Try it on a harmless line) and confirm the input token count is back to about 24k or more.
- Turn the switch on, run the same call, and confirm the count drops to about 4k.
- Check the CLI runners section in Light and Dark at 896 and 1440 px and on a phone, from the host and from a LAN session.
