# Length budget pilot: results (2026-12-01 to 2026-12-03)

Protocol: `docs/2026-12-01-length-budget-protocol.md`, frozen before any model call. Records, seals and hashes are in `.superpowers/length-budget/` (git-ignored). No product change.

## Runs

- **Control:** pipeline job 7 on a copy of dracuriot, with the live runners (hydrogen on agy, Escalate and Judge on neon). It ran 12:09–13:01 UTC; all 840 window lines were accepted.
- **Self-check (window 1):** passed. All 11 budgeted lines were answered and rewritten. Re-review showed control's final English as the earlier text, and no line outside the window changed.
- **Candidate:** 28 tighten calls (13:03–13:21 UTC).
  - 288 lines over budget. By the harness counts, 285 were rewritten and 3 kept. The candidate database holds tighten revisions on 279 lines.
  - Then check job 8 (13:21–13:26 UTC). Every window line ended accepted in both arms.
- **Integrity and cleanup:**
  - Live dracuriot was unchanged.
  - The Windows task and temp folders were removed.
  - The OpenRouter budget before the run was $17.79 left of the workspace's daily $50, and $32.13 left of the weekly key limit.

## Gate 1, mechanism: passed

| | Words per line (840 lines) |
|---|---|
| Control | 11.36 |
| Candidate | 10.60 |
| Official English, same game (outside the windows) | about 10.4 |

The drop is 0.76, against a bar of 0.5. 214 lines differ between the arms, in all 28 windows.
- **Where the other 65 went:** in check job 8, re-review restored 65 of the 279 tightened lines to control's text (23%).
- **Flags:** re-review flagged 2 lines, and Escalate settled both.
- **The count:** 279 − 65 = 214.

## Gate 2, meaning (material only): passed

| | Confirmed material errors | Minor (either assessor) |
|---|---|---|
| Candidate | 0 | 40 |
| Control | 0 | 20 |

- **Calls:** two Codex `gpt-6-luna` assessors over all 214 differing lines. Neither assessor marked any version material, so no line went to adjudication.
- **Minor losses:** these are nuance, hedge or emphasis, and they don't decide under the owner's rule. The tighten pass doubles them (40 against 20 of 214).
- **Deviation 1:**
  - Both assessors' first sessions gave unparseable JSON and ran again under the retry rule.
  - The second assessor answered item 100 with one "ok" for the item instead of one per version. It counts for both versions.
  - This cannot change the result, because the first assessor marked neither version material.
- **Caveat:** these assessors marked nothing material in 428 judgements, so the gate may be lenient on cut-down lines.

## Gate 3, owner's read

**Packet 1, windows 1–12:** the candidate won 9 of 12, all slight. Under the rule, 7–9 goes to packet 2.
- The owner picked side A 7 times out of 12.
- In window 12 the owner picked the candidate overall but named a line they liked from control. In window 7 the second line the owner named reads the same in both versions.
- The read packets and the seal are in `.superpowers/length-budget/read/`.

**Packet 2, windows 13–24:** the candidate won 5 of 12, with 1 tie; every pick was slight.

**Result: stopped by the frozen rule.** The candidate won 14 of 24, and holding needed 17. No product change.

**Notes, not scored:**
- **Every one of the 24 picks was "slight".**
- **Lines the owner quoted, across both packets:** 14 from the candidate, 10 from control, 3 present in both.
- **Picks that disagree with the quoted line:**
  - In packet 2, window 7, the owner picked control overall but named a candidate line they preferred.
  - In packet 2, window 2, and packet 1, window 12, it went the other way: the owner picked the candidate and named a control line.
  - The owner likes some cuts and not others.
- **A possible slip in packet 2, window 4:** the answer quotes a line from window 3. If that pick was a slip, the total is 13 of 24; the verdict is the same either way.

## What this says

- **"Shorter wins" does not carry over to forced cuts.** Length predicted 71% of the owner's past picks, where length came from the arms' natural differences. Cutting every long line to a numeric budget reached the official text's length (10.60 against about 10.4 words per line) with no material meaning error, but the owner preferred it only about as often as chance allows (14 of 24, all slight).
- **The cost of the cuts:** they doubled the minor nuance losses (40 against 20 of 214).
- **The predictor out of sample:** "shorter wins", by the frozen `size()` rule, predicts 14 of this pilot's 23 decisive picks (60.9%, against 70.7% on the past pilots). Where length was forced, it predicts little beyond chance.
- **All slight:** every pick here was "slight", as in the fluency-runner (24 of 24) and fluency-unit (12 of 12) reads.
