# Whole-scene read against the official English: protocol (2026-12-03)

This is a read only: no model call and no product change. It is frozen before the packet is built. Script and seal are in `.superpowers/length-budget/` (`scene.py`, `scene/`, git-ignored).

## Question

Does today's live pipeline still read worse than the official English when whole scenes are read?
- **Why:** the official text's 8-of-10 lead (2026-11-25/26) came from whole 30-line chunks of the older pipeline. Today's 8–4 for Tsumugi (`docs/2026-12-03-official-gap-results.md`) came from 3-line snippets, which may hide scene flow.

## Material (reused, no new translation)

- **Tsumugi:** the length-budget control's final English (today's live runners and templates).
- **Official:** the aligned official English (`align.json`).
- **Windows:** 5 whole windows (30 lines each).
  - **Pool:** windows 1–24 not shown in the official-gap packet. The owner has seen no official text from them, but saw up to 3 Tsumugi lines from each in the length-budget reads.
  - **Draw:** seed 20261212, packet order seed 20261213.
  - **Sides:** the official text is on side A in 2 or 3 scenes (seed 20261214, sealed).
- **Format:** the 2026-11-25 blind read's format and normaliser (`benchmark-tools/build.py` `plain`): tags removed, one pair of wrapping quotes stripped, dashes as —, "…" as "...".
  - **Speaker labels:** the same label on both sides, the official name box (or the Japanese tag where there is none), and "(narration)" for narration.
- **Known tells, not normalised:** name forms (the official "The Alexandrite" and "Ofusa" against Tsumugi's "Alexand" and "Oofusa") and honorific use.

## Rule

- **Answer per scene:** `A, B or same | slight or clear | optional reason`. A "same" counts for neither version.
- **Official wins 2 or fewer:** the readability gap is closed. The next step is field use: translate a full game and play-test it.
- **Official wins 4 or more:** the gap lives in scene flow, a new direction for a research-agent round.
- **Official wins 3:** unclear, and the owner decides.
