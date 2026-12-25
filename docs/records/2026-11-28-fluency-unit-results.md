# Fluency unit-size pilot: results (2026-11-28)

Protocol: `docs/2026-11-28-fluency-unit-protocol.md` (with Amendment 1). Raw text, seals and records: `.superpowers/fluency-recompose/` (git-ignored).

**Decision: did not meet the advancement threshold.** The owner's own blind read preferred the 5-line Fluency in 8 of 12 windows, all 8 slight; the bar was 10 wins with at least 6 clear. The meaning gate was not run, and its X/Y seal stays closed. No product change.

## What was compared

- **Control (`control-vx`):** the default Fluency at 30 lines per call, with 10 lines of history and 3 of preview.
- **Candidate (`unit5-vx`):** the same template at 5 lines per call, with 15 lines before and 15 after.
- **Shared:** both on `vertex-gemini-3.8-flash` (Amendment 1), both from the same checkpoint (job 39, `ef8d1f1c…`), every other stage and runner unchanged, one pipeline job each.
- **Live dc5fl** was unchanged throughout (`dbd84540…`).

## Gates (all passed)

- No candidate-only export omissions.
- Triage 0 against 0.
- All 12 windows differ.

## The owner's read

The owner read the pairs blind, with the sides shuffled, and judged every window "slight". Answers: `answers/unit5-vx-owner-read.txt`, sha256 `f496cf4e…`. Score: `read-score-unit5-vx.json`.

| | Candidate | Control | Same |
|---|---|---|---|
| Wins | 8 | 4 | 0 |
| Clear | 0 | 0 | |

- **Side preference:** the owner picked A in 8 of 12 windows. The candidate won 5 of the 6 windows where it was A, and 3 of the 6 where it was B. With one read of 12 windows, this cannot be separated from a real preference.
- **Read aid:** the owner asked what differs between A and B, so a list of only the differing lines was added. It was built from the read CSV alone, without the key (sha256 `0305bd54…`).
- **Lines that differ per window:** 2 to 13 of 30, with a median of about 6.5.

## Descriptive figures

Both arms ran on vertex Fluency from the same checkpoint (`descriptive-unit5-vx.json`). Words were counted by whitespace split, so the counts are not comparable with `descriptive.json` from the recompose pilot.

| | Control | Candidate |
|---|---|---|
| Fluency calls | 35 | 188 |
| Fluency rewrites (of 919) | 101 (11%) | 211 (23%) |
| Re-review restored | 17 of 154 (11%) | 26 of 249 (10%) |
| Auto-fix fixed | 66 of 66 | 61 of 61 |
| Escalate: rewrote / kept / flagged | 2 / 4 / 1 of 7 | 6 / 4 / 2 of 12 |
| Lines changed from checkpoint (all 922 / window 360) | 139 / 55 | 229 / 97 |
| Words per line (all / windows; checkpoint 12.06 / 12.91) | 11.62 / 12.36 | 11.65 / 12.35 |
| Tokens in / out (whole job) | 0.91M / 0.40M | 1.40M / 0.62M |
| Wall time | 19 min | 27 min |

- **Mechanism:** 5-line calls about doubled Fluency's rewrites, the same effect as the recompose brief (22% against 11%). The model still kept about 77% of lines, and length did not move.
- **Re-review** restored a similar share in both arms.
- **The extra edits gave a small, consistent lean in the owner's read, not a clear one.**

## agy against vertex on the control

Same checkpoint, same 30-line Fluency, on two runners: `control` (agy, 2026-11-27) and `control-vx`.

| | agy | vertex |
|---|---|---|
| Fluency rewrites | 96 | 101 |
| Lines changed from checkpoint (all / windows) | 140 / 62 | 139 / 55 |
| Words per line (all) | 11.63 | 11.62 |

- **Volume:** the two runners edit about the same amount.
- **Which lines:** they edit different lines. The two final texts differ on 159 of 922 lines (67 in the windows).
- **What that means:** the run-to-run spread of a single Fluency arm is as large as the difference between the arms here, so a 12-window read of one run per arm is coarse.

## Limits

- One game, 12 windows, one run per arm.
- Codex had already read these windows in the recompose pilot; the owner had not.
- Every answer was "slight". The read cannot tell a weak real preference from noise and side preference.

## What this leaves

- Neither Fluency lever tested (a stronger brief, smaller units) clears the bar. Each one doubles the edits and gives at most a slight preference.
- Codex's recurring problems sit in the shared Draft and Review stages (`docs/2026-11-27-fluency-recompose-results.md`), so further Fluency variants are unlikely to clear it.
- 5-line Fluency on vertex costs about 1.5× the tokens and about 8 more minutes per 900 lines. Adopting it as a setting, without the threshold, is the owner's call.
