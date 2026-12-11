# Fluency at 10 lines per call: results (2026-12-10/11)

Protocol: `docs/2026-12-10-fluency-unit10-protocol.md` (with Amendment 1). Records, seals, answers and hashes: `.superpowers/fluency-unit10/` (git-ignored), `FROZEN.txt` there.

**Outcome: passes its frozen bar. `FLUENCY_LINES` is now 10** (`app/translation/chunker.py`).

## Setup

- Same dc5fl Draft and Review checkpoint (job 39) and the same 12 windows (919 Fluency-eligible lines) as the 2026-11-28 unit pilot; today's code and defaults (recompose Fluency brief, 15 + 15 context).
- Fluency on `vertex-gemini-3.8-flash` in both arms. Control `unit5-fb`: at most 5 lines per call. Candidate `unit10`: at most 10.
- Amendment 1: the agy quota ran out during the first control run (`unit5-now`, not read). The control was run again as `unit5-fb`. In both read arms Auto-fix, re-review and Escalate ran on the fallback `vertex-deepseek-4.1-flash`, and the re-review check failed over to re-review's reply on most calls, so neither arm is exactly today's pipeline. Fluency, the variable under test, is the same runner in both.
- Live dc5fl unchanged (hash `73c2545b` before and after).

## Gates

No candidate-only export omissions; Triage control 2, candidate 0; no identical windows. Pass.

## Owner's blind read (differing lines only, 149 lines)

- Candidate (10 lines) 8, control (5 lines) 4, same 0. All 12 picks slight.
- Bar: control wins fewer than 8 of 12. Pass.
- Side A was picked 8 times, so part of the lean may be side preference; 8–4 is the same split as the 2026-11-28 pilot (5 against 30 lines).

## Meaning gate (Codex `gpt-6-luna` high, two assessors plus an adjudicator)

- Whole 30-line windows with 10 Japanese lines before and 3 after, X/Y by `SEAL-xy`, briefs from `.superpowers/fluency-recompose/prompts/`. Every session ran isolated, read-only, ephemeral; none ran a command.
- 22 allegations on 15 lines; the adjudicator confirmed errors on 9 lines.
- Confirmed, one arm only: **candidate 3** (#27770 "today" for 明日, #3767 "what happened to" for どうした, #3784 "trope" for イベント), **control 5** (#16614, #18656, #18677, #27785, #27790). Both arms: 1 (#12766, identical text).
- Bar: candidate-only no more than control-only. Pass.

## Descriptive

| | 5 lines (`unit5-fb`) | 10 lines (`unit10`) |
|---|---|---|
| Fluency calls (largest) | 188 (5) | 102 (10) |
| Fluency rewrites of 919 | 312 (34%) | 261 (28%) |
| Fluency tokens in / out | 573k / 313k | 327k / 252k |
| Re-review restores / selected | 9 / 341 | 8 / 288 |
| Auto-fix fixed / selected | 51 / 61 | 48 / 60 |
| Escalate rewrote / selected | 10 / 14 | 14 / 18 |
| Whole job wall time | 30 min | 35 min |

Wall time includes the post-Fluency stages on the fallback runner and is not a Fluency-only figure. 10-line calls cut Fluency input tokens by 43% and calls by 46%; on an agy Fluency runner (concurrency 1, start-up cost per call) the saving in time should be larger.

## Limits

One run per arm on one game; Codex meaning recall is about 7–9 of 12 on planted errors (2026-12-03), so the meaning counts are coarse.
