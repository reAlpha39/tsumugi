# Draft liberties pilot: results (2026-11-28)

Protocol: `docs/2026-11-28-draft-liberties-protocol.md`. Raw text, seals and records: `.superpowers/draft-liberties/` (git-ignored).

**Decision: stopped at the mechanism gate, before the owner's read.**
- The candidate's final English averaged 0.11 fewer words per line than the control (11.38 against 11.49 over 922 lines). The gate needed 0.5.
- The read and the meaning gate did not run. Both seals stay closed.
- No product change.

## Run

- **Arms:** both arms were redrafted from the same base (`1cd1728a…`).
  - Candidate: 11:35–11:47Z.
  - Control: 11:47–12:08Z.
- **Runners:** Draft, Review, Fluency, Escalate and Judge on `vertex-gemini-3.8-flash`; Auto-fix on `gemini-4-hydrogen-medium`.
- **Completion:** all 922 lines were redrafted and reviewed in both arms, and both jobs ended done. There was no restart.
- **Live dc5fl** was unchanged (`dbd84540…`).
- **Mechanical gates passed:**
  - no omissions;
  - Triage 0 against 0;
  - all 12 windows differ;
  - 757 of 922 lines differ in the final text.

## What the candidate guide changed

Figures are from `descriptive-draft.json`. Words were counted by whitespace split after the frozen normalization.

| | Control | Candidate |
|---|---|---|
| Words per line after Draft | 11.85 | 11.65 |
| after first Review | 11.85 | 11.65 |
| final | 11.49 | 11.38 |
| First Review changed lines | 17 | 8 |
| Japanese hedge-marked lines (75) still hedged in English, after Draft | 41 | 43 |
| …in the final text | 42 | 42 |
| Fluency rewrites (of 922) | 66 | 84 |
| Re-review restored | 11 of 114 | 16 of 124 |
| Auto-fix fixed | 54 of 54 | 49 of 49 |
| Escalate rewrote | 4 of 6 | 2 of 4 |
| Tokens in / out (pipeline job) | 0.57M / 0.28M | 0.60M / 0.23M |

- **Draft barely moved.**
  - The guide asked for the shorter wording and for dropping hedges, filler, repeated names and restated points.
  - Draft came out 0.2 words per line shorter.
  - It kept hedges as often as the control did (43 of 75 against 41). The hedge count uses a word list: maybe, might, probably, seems, I guess, I think, sounds like, looks like and similar.
- **First Review rewrote fewer lines** under the candidate rule (8 against 17). With no certainty rule, there was little for it to undo.
- **Redraft noise:** a full redraft changes most lines (757 of 922 differ). So a read of these arms would have compared two different drafts, not mainly the liberties.

## What this adds to the record

This is the fourth instruction-level attempt to change Gemini's English style through the guide or the Draft prompt. It is the first measured on dc5fl with Draft on vertex. Every attempt moved the measured style by little or nothing:

| Attempt | Measure | Result |
|---|---|---|
| Rhetorical-silence sentence (2026-11-25) | Claude judges | stiffer, not looser |
| Official example pairs in the guide (2026-11-26) | owner, paired | 2–2 |
| Register and length rule (2026-11-26) | words per line | 11.52 against 11.59 |
| Liberties guide and Review (here) | words per line, hedges | 11.38 against 11.49; hedges unchanged |

Gemini 3.8 Flash keeps its own register whatever the guide says.

## Limits

- One game and one run per arm. The candidate changed the guide and first Review together.
- The hedge measure is a word list, not a reading. It counts lines, not whether a hedge was needed.
- The gate measures length only. A candidate that reads better at the same length would also fail it. This was accepted when the gate was frozen: shorter lines were the owner's stated cue, and "use the shorter" was in the candidate's text.
