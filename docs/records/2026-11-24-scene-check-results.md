# Scene check experiment: results

Date: 2026-11-24. Protocol: `docs/2026-11-24-scene-check-protocol.md` (frozen before any call). Result: **fail**; recorded and stopped, no tuning, as the protocol requires.

## What ran

- Candidate: one whole-scene, flag-only request per scene (system prompt sha256 `c3486602…`), `gemini-4-argon-medium` through the local `agy` CLI with the app's no-tools settings, serially, 3 repeats on each of niizumalc file 3 (299 lines, in-sample), niizumalc file 184 (202 lines, held-out) and dc5fl file 1 `5fd_aft99999999.ks.scn` (164 lines, held-out).
- All 9 calls returned `SUCCESS` in 8 to 13 s with the reply `[]`: no flag on any line, in any scene or repeat. Usage per call about 36k input tokens (file 3), 5 output tokens, **0 thinking tokens**.

## Gates

| Gate | Rule | Result |
|---|---|---|
| 1. Recall, in-sample | #304 flagged in at least 2 of 3 runs | 0 of 3: **fail** |
| 2. Recall, held-out | #21890, if confirmed | not applicable (both assessors rated its English acceptable) |
| 3. False flags | at most 1 per 100 lines per run in each held-out scene | 0: pass (trivially) |
| 4. Usefulness | at least one confirmed or new find in the held-out scenes | 0: **fail** |

No flags, so the blind adjudication step had nothing to judge and was not run.

## Positive set (frozen before the calls)

Two fresh blind Claude Opus assessors agreed on the Japanese reading of all six candidate cases but on the English error only for #304 ("head to the office" for two men going to different workplaces). #388 (map), #456 (on/by the date) and #511 (scope) split; #451 and #21890 were rated acceptable by both. Two blind reviewers of the whole scene earlier that day disagreed in the same way (Gemini 4 called #388, #451 and #304 material; Claude Opus called none material).

## Reading

- The model answered every scene at once with an empty list and no reasoning tokens. Under this prompt ("When unsure, do not flag", a list of what not to flag) and this runner, it did not do the cross-line reading the whole-scene reviewers did; they reasoned at length before answering.
- The positive set is one case, so even a pass on gate 1 would have been weak evidence. The cases themselves are borderline: careful assessors agree on what the Japanese says but not on whether the English misleads.
- What this does not show: whether a check with forced reasoning (a thinking budget, or a reply that must walk through each referent before flagging), a different runner, or a larger confirmed positive set would work. Any such variant is a new experiment with its own frozen protocol and fresh held-out scenes; it must not be tuned on these three.

## Cost

9 calls, about 100 s in total, about 300k input tokens. Two assessor agents for the positive set. No live data, settings or code changed.

## Working notes

Scratchpad `sc/` of the session (snapshots, frozen prompt, labels, replies, hashes); private, not committed.
