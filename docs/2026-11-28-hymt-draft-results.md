# hy-mt3-7b Draft pilot: results (2026-11-29)

Protocol: `docs/2026-11-28-hymt-draft-protocol.md` (Amendments 1 to 3). Raw text, seals, answers and records: `.superpowers/hymt-draft/` (git-ignored).

**Decision: does not advance.**
- The owner's blind read preferred the control (Gemini Draft) 7 to 5. The bar was 10 wins with 6 clear.
- The meaning gate did not run.
- No product change.

## Run

- **Arms:** both were redrafted from the same base (`1cd1728a…`).
  - Control: the Draft liberties control, with every model stage on `vertex-gemini-3.8-flash`.
  - Candidate: Draft on `hy-mt3-7b` (LM Studio, Q8_0, 8,192-token context), with four in-memory overrides: model name, concurrency 1, Structured output on, 5 lines per call. Later stages were the same as the control.
- **Candidate run:** Draft 12:32–12:47Z (213 calls, 24 retries, largest prompt 3,090 tokens; 0.56M tokens in, 0.06M out).
  - First Review (job 39) stopped at the OpenRouter weekly key limit with 103 lines unreviewed.
  - After the owner raised the limit, the one allowed restart reviewed them (job 40). Pipeline job 41 ended done at 13:05Z.
- **Gates passed:**
  - no omissions; Triage 0 against 0; all 12 windows differ;
  - all 922 Draft revisions by `hy-mt3-7b` at full context;
  - every Draft call under 6,000 prompt tokens.
- **Live dc5fl** was unchanged (`dbd84540…`).

## Read

The owner read the short packet (Amendment 3). Sides were shuffled per window.

| | Candidate (hy-mt3 Draft) | Control (Gemini Draft) |
|---|---|---|
| Owner: wins | 5 | 7 |
| Owner: clear wins | 2 | 2 |
| Claude subagent (full packet, does not count) | 2 (1 clear) | 10 (5 clear) |

- **Side preference:** the owner picked side A in 9 of 12 windows, as in the unit-size pilot (8 of 12).
- **Agreement:** the owner and the subagent agreed on 5 windows, all for the control.

## What hy-mt3's Draft did to the pipeline

Figures are from `descriptive-hymt.json`, over 922 lines.

| | Control | Candidate |
|---|---|---|
| Words per line after Draft | 11.85 | 11.89 |
| Lines first Review changed | 17 | 274 |
| Fluency rewrites | 66 | 497 |
| Re-review restored | 11 of 114 | 14 of 515 |
| Auto-fix fixed | 54 of 54 | 50 of 50 |
| Escalate rewrote | 4 of 6 | 8 of 10 |
| Final words per line | 11.49 | 11.46 |
| Final lines unchanged from Draft | 806 | 243 |

- **Gemini rewrote most of hy-mt3's Draft.** First Review changed 274 lines and Fluency 497. Only 243 of 922 final lines (26%) are hy-mt3's text, against 87% for the Gemini Draft.
- So the read compared Gemini-edited hy-mt3 against Gemini, not hy-mt3 against Gemini.
- Length did not change.

## Runner settings found

The owner's saved `hy-mt3-7b` runner does not work for Draft as configured:
- its model field names `hy-mt3-30b-a3b`;
- with JSON mode on and Structured output off it sends `json_object`, which LM Studio refuses (HTTP 400);
- at 10 lines per call, one preflight reply left out 2 of 10 lines.

## Limits

- One game, one run per arm, and 3 lines per window in the owner's read.
- The control ran about an hour earlier, with 30-line Draft calls against hy-mt3's 5.
- The owner has seen these windows before (unit-size pilot).
