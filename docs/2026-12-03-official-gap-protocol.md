# Official-gap read: protocol (2026-12-03)

This is a read only: no model call and no product change. It is frozen before the packet is built. The script and seal are in `.superpowers/length-budget/` (`gap.py`, `gap/`, git-ignored).

## Question

Does today's live pipeline still read worse to the owner than the official English? The owner preferred the official text in 8 of 10 DRACU-RIOT! chunks, but that read used the pre-stack pipeline on vertex Gemini 3.8 Flash.

## Material (reused, no new translation)

- **Tsumugi:** the length-budget pilot's control output (`records/control-job.json`), today's live runner map and templates (2026-12-01).
- **Official:** the English aligned to each line from the game's `.scn` files (`align.json`).
- **Windows:** 12 windows.
  - Length-budget windows 25–28, which the owner has not read.
  - 8 windows drawn from 1–24 (seed 20261205).
  - They appear in a seeded order (seed 20261206).
- **Lines:** in each window, the first 3 lines in line order that pass all three checks:
  1. never shown in a length-budget packet;
  2. have official English and more than 8 Japanese characters;
  3. differ from the official English after the normalisation below.
- **Normalisation, for both versions:**
  - tags and line breaks are removed and whitespace collapsed;
  - one pair of wrapping double quotes is stripped, and speech lines are wrapped in straight double quotes;
  - "…" becomes "...", and "—" becomes "―".
- **Seal:** the official text is on side A in 6 windows (seed 20261207).
- **Known tell:** some names differ (the official text's "The Alexandrite" and "Ofusa" against Tsumugi's glossary forms "Alexand" and "Oofusa"). They are not normalised.

## Rule

- Answer per window: `A, B or same | slight or clear | optional line`.
- A "same" counts for neither version.
- **Official wins in 9 or more windows:** the gap remains. Readability stays the target, and the cause is not line length (see the length-budget pilot).
- **Official wins in 6 or fewer:** there is no clear gap. The next effort goes to meaning.
- **Official wins 7 or 8:** unclear, and the owner decides. Any further read is a new freeze.
