# Stacked pilot: results (2026-11-30)

Protocol: `docs/2026-11-29-stack-pilot-protocol.md`, with Amendments 1 to 3. Raw text, seals, answers and records: `.superpowers/stack-pilot/` (git-ignored).

**Decision: the frozen rule failed the candidate, but the owner accepted it after seeing the results.**
- **The owner's read** met its bar. Across two reads the owner preferred the stacked candidate in 13 of 17 windows.
- **The meaning gate failed under the frozen rule.** The candidate has 2 confirmed material errors that the control lacks.
- **Across all 164 lines:** the candidate has 3 errors (2 of its own and 1 shared), and the control has 4 (3 of its own and 1 shared), plus 1 unresolved item.
- **The owner accepted the candidate on meaning:** "accept it for now". This replaces the frozen rule after the data, and is recorded as such in the protocol.
- **Next, done:** the DOINAKA replication did not replicate (read 7 of 12, bar 9; meaning 4 against 2). See `docs/2026-11-30-stack-doinaka-results.md`. No product change.

## Run

- **Arms:**
  - **Control:** the Draft liberties control (`b4df1034…`).
  - **Candidate:** redrafted from the same base (`1cd1728a…`) with the stack:
    - the liberties guide, plus the direct address rule and 8 DRACU-RIOT! and 8 DOINAKA example pairs;
    - the liberties first Review;
    - the recompose Fluency brief;
    - Fluency at 5 lines per call, with 15 lines of context on each side.
  - **Runners:** every model stage on `vertex-gemini-3.8-flash`, and Auto-fix on `gemini-4-hydrogen-medium`.
- **Candidate run (2026-11-29):**
  - Draft and first Review ran 00:15–00:19Z (job 39), and the pipeline 00:19–00:36Z (job 40). There was no restart.
  - The OpenRouter key had $17.03 left before the run, above the $15 floor.
- **Gates passed:** no omissions; Triage 0 against 0; all 12 first-read windows differ.
- **Live dc5fl** was unchanged (`dbd84540…`, job 38).

## Read

Both reads used short packets: up to 3 differing lines from each window, all lines never shown before.

| | First read (12) | Second read (5) | Both (17) |
|---|---|---|---|
| Candidate wins | 9 | 4 | 13 |
| Control wins | 3 | 1 | 4 |
| Clear wins, candidate | 4 | 1 | 5 |
| Clear wins, control | 0 | 0 | 0 |

- **Below the original bar:** the first read alone missed it (10 wins with 6 clear).
- **Second read:** the owner asked for it ("just give me 5 more"). Amendment 1 set its bar before the packet: at least 13 of 17. That outcome happens by chance about 5% of the time (two-sided sign test).
- **The 13 of 17 meets that bar, but only 5 of the 13 wins were clear.**
- **No side lean:** the owner picked side A 3 times of 12, then 2 times of 5.

## Meaning gate

**Scope (Amendment 2):** every line of all 17 read windows (164 lines), in 2 files of 9 and 8 windows. The hedge rule moved to "Not errors" in all three briefs.

**How it ran (Amendment 3):**
- **Who launched:** the owner asked Claude to launch the sessions here ("do it here").
- **Isolation:** each session ran as `codex exec` in an empty folder outside the repo, holding only its brief and packet: read-only sandbox, user config ignored, ephemeral.
- **Integrity checks:**
  - no event log shows a command or file access;
  - every raw reply was hashed in `FROZEN.txt` before parsing.
- **Model:**
  - `gpt-6-astra` was refused by the account before any output, so every session ran on `gpt-6-luna` at reasoning effort high.
  - The model behind the earlier Codex pilots was not recorded.

**Procedure:**
- **A:** 2 assessors × 2 files.
- **B:** 2 single-version sessions on the 9 single-assessor allegations, plus 1 re-ask with more context.
- **C:** 1 adjudication session on 9 lines and 14 allegations.
- **Accounting:** every chunk and version in the A replies is accounted for, and nothing was skipped.

**Rulings Claude made while building files** (logged in `FROZEN.txt`):
- **A mistyped id:** one allegation gave id 11001, which is not in its chunk. Its quoted Japanese matches only 11101, so it was read as 11101.
- **B split in two:** no B session held two versions of the same line, so neither session could compare versions.

**Tally:**

| | Candidate | Control |
|---|---|---|
| Confirmed, this arm only | 2 | 3 |
| Confirmed in both, equal | 1 | 1 |
| Alleged, not confirmed | 2 | 2 |
| Unresolved | 0 | 1 |

- **The 2 candidate-only errors:**
  - one omission (「それしかないでしょ」 dropped);
  - one meaning change (別れたはずの彼女 rendered as a recent goodbye).
  - Both were flagged by both assessors, so they count as confirmed under the frozen rule.
- **The unresolved item is in the control (#18689).** The single-version check twice said the context cannot settle the cat's gender behind "him". This was not the alleged omission.
- **The control-only count is description only.** The pass rule asks only for no candidate-only error, so 3 against 2 does not offset the fail.

## What the stack did

Figures are from `descriptive.json`, over 922 lines.

| | Control | Candidate |
|---|---|---|
| Words per line after Draft | 11.85 | 11.54 |
| Lines first Review changed | 17 | 13 |
| Fluency rewrites | 66 | 344 |
| Re-review restored | 11 of 114 | 20 of 366 |
| Auto-fix fixed | 54 of 54 | 48 of 48 |
| Escalate rewrote | 4 of 6 | 2 of 8 |
| Final words per line | 11.49 | 11.25 |
| Lines with a hedge word, final | 101 | 89 |
| Final lines unchanged from Draft | 806 | 568 |

- **Most of the change came from Fluency.** It rewrote 37% of lines, against 7% in the control.
- **Cost:** 295 calls, 1.47M tokens in and 0.70M out. Wall time was about 21 minutes, the same as the control.

## Limits

- **Scale:** one game, one run per arm, and 3 lines per window in the read.
- **The read's bar was lowered after the first read.** The second read and its bar were set after the first read and before the packet. Only 5 of the 13 wins were clear.
- **Blinding:** the owner chose the stack, so the owner knew what the candidate aimed at. The arms stayed blind.
- **Assessors:** the Codex assessors are close to one judge. Errors both miss stay invisible.
- **The rule was changed after the data:** the owner accepted the candidate after seeing the gate results.
- **The owner's outside-agent run had not arrived when the adjudication was built.** Under Amendment 3 it is description only. It could only add allegations, so it cannot change the fail.
- **No attribution:** the read cannot say which part of the stack carried the preference.
