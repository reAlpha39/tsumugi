# Owner-pick predictor: results (2026-12-01)

Protocol: `docs/2026-12-01-owner-pick-predictor-protocol.md`, frozen before any length statistic or model call. Records are in `.superpowers/pick-predictor/` (git-ignored). No product change, no owner read.

## Result: shorter wins predicts the owner; Codex does not pass

The data is 8 pilots and 147 decisive picks, 15 of them marked "clear". The owner picked side A 87 times out of 147 (59%).

| Predictor | All decisive | Clear |
|---|---|---|
| (a) shorter wins (no model) | 104 of 147 (70.7%) | 14 of 15 (93.3%) |
| (b) Codex `gpt-6-luna`, leave one pilot out | 87 of 147 (59.2%) | 12 of 15 (80.0%) |

**Per pilot:**

| Pilot | (a) shorter | (b) Codex |
|---|---|---|
| hymt-draft | 70.8% | 41.7% |
| stack-pilot | 64.7% | 35.3% |
| stack-doinaka | 91.7% | 66.7% |
| source-history | 70.8% | 50.0% |
| fluency-runner | 56.8% | 59.1% |
| fluency-unit | 54.2% | 58.3% |
| restore-blind | 76.6% | 78.1% |
| restore-blind-2 | 76.8% | 60.7% |

- **(b) fails its frozen bar:** it needed at least 70% on all decisive picks, at least 75% on the clear ones, and at least 10 points above (a) on the clear ones. Given the owner's past choices as guidance, Codex predicts them worse than line length alone does.
- **Plan 2 (an enforced length budget) goes ahead,** because (a) scored above 55%.
- **Session checks:**
  - All 8 Codex sessions answered on the first attempt, so no unit fell back to half credit.
  - No event log shows a command, so no session was void.
  - Codex picked side A 77 times out of 147, after mapping back.

## What this says, and its limits

- **The owner's taste, as seen in these reads, is mostly length:** the shorter version won 71% of decisive picks and 14 of 15 clear ones. This matches the owner's stated cues (tight lines) and the DRACU-RIOT! benchmark, where the official English was shorter and preferred.
- **Length is confounded with the arm.** In these pilots, length came from the arms' natural differences; no arm was made shorter on purpose. A forced cut can still read worse or lose meaning, so plan 2 keeps the Codex meaning gate and the owner's read.
- **(a) as a pre-screen was not part of the frozen rule.** Using it would need its own decision, and it is useless for screening any arm built to be shorter.
- **AI style judges:** Codex, the only AI judge that had partly matched the owner, adds nothing over length here. This fits the earlier finding that AI style judges don't track the owner.
