# Gemini 4 on the hard Draft lines: protocol (2026-12-01)

Experiment only. No product code, template, runner or project changes. Frozen before any model call.

## Question

Every project's Draft moved to `gemini-4-hydrogen-medium` (agy) on 2026-12-01, and no meaning check has been run on it. Does hydrogen, or `gemini-4-neon-medium`, draft the six Draft-error lines from the stacked pilots better than Gemini 3.8 Flash?

## Material

- The 5 new-guide Draft requests of the Draft attribution test (`docs/2026-11-30-draft-attrib-protocol.md`), unchanged: `.superpowers/draft-attrib/win/requests.json` filtered to the keys starting `new|`, saved as `.superpowers/gemini4-hard/win/requests.json`.
- Each request is one 30-line Draft chunk with the current (stack) guide. Its 10-line history carries the earlier live English, as in the baseline cells. The product now sends Japanese-only history; the old requests are kept so that the runner is the only change against the baseline.
- Targets, "right" and "wrong": the table in the Draft attribution protocol, unchanged (DOINAKA 91, 3103; dc5fl 3749, 3756, 16632, 18689). #84 and #87 are reported, not scored.

## Calls

- 5 requests × 3 runs × 2 runners = 30 calls, through each runner's own `translate()` with its saved settings, from the attribution harness (`da_harness.py`, unchanged) as a hidden one-off scheduled task on the owner's Windows box.
- hydrogen first, then neon; 2 calls at a time; the neutral request tag; a failed or empty call is retried once, then its lines count as missing (not right).

## Labelling

The outputs of both runners on the 6 target lines are pooled and shuffled (seed 20261201), with runner and run hidden. Claude labels each right or wrong by the table before reading the map. The owner may overrule any label.

## Rule

- **Per runner:** right answers out of 18 (6 lines × 3 runs).
- **Baseline:** Gemini 3.8 Flash with the new guide scored 10 of 18 on vertex and 11 of 18 on agy.
- **Screen pass:** a runner with 15 or more of 18. If neon passes, propose a neon Draft run with the Codex meaning gate and a no-worse owner read. If only hydrogen passes, report it; the live Draft already uses it.
- **Risk flag:** hydrogen with 7 or fewer of 18 (3 below vertex) is reported to the owner as a meaning risk of the 2026-12-01 runner switch.
- **Otherwise:** no difference shown; the hard lines stay hard on Gemini 4 too.
- **Limit:** 18 slots are 6 lines repeated, so this is a screen, not proof. Per-line counts are reported beside the totals.
