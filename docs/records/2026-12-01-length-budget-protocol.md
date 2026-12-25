# Length budget pilot: protocol (2026-12-01)

This is an experiment only, on copies, with no product change. It is frozen before any model call. Scripts and records are in `.superpowers/length-budget/` (git-ignored).

## Question

Does an enforced per-line length budget make Tsumugi's English read better to the owner, without material meaning errors?
- **Why:** "shorter English wins" predicts 70.7% of the owner's past blind picks and 14 of 15 clear ones (`docs/2026-12-01-owner-pick-predictor-results.md`). On DRACU-RIOT!, Tsumugi runs about 11.6 words per line against the official 10.4.
- **What failed before:** five instruction-only attempts at shorter lines did not change line length. This pilot gives each long line a numeric target instead.

## Material

**Game:** DRACU-RIOT! (`dracuriot`). The live database was snapshotted with the sqlite backup API (sha256 `6376da7e…`). The official English is aligned to each line by Japanese text from the game's `.scn` files: 4,134 of 4,148 lines (`align.py`).

**Windows:** 28 windows, each 30 lines on its file's grid (`draw.py`, seed 20261202, `windows.json` sha256 `68add7e3…`).
- They are drawn from pieces where every line has aligned official English and at least 60% of lines are speech.
- No window is one of the 2026-11-25 benchmark chunks (reproduced, `sets.json` sha256 `ed8badec…`).
- There are at most 6 per file, with no two adjacent.
- The draw order is the read order.

**H-scene screen:**
- A keyword screen found 6 windows with nudity or "indirect kiss" gags (5, 14, 16, 22, 27, 28).
- Read by Claude, these are comedy scenes, not H scenes, so no window is excluded.

## Budget (`budget.py`, frozen)

**Length counts:**
- **Japanese:** characters with tags, line breaks, whitespace and punctuation removed.
- **English:** characters with whitespace, double quotes, tags and line breaks removed.

**The fit:**
- A linear quantile fit at the 60th percentile of the official English length, fitted separately for dialogue and narration.
- It uses DRACU-RIOT! only, leaving out the 28 windows' lines and lines of 8 or fewer Japanese characters.
- **Dialogue:** budget = ceil(2.08 × JP + 4.0). **Narration:** budget = ceil(1.74 × JP + 12.5).

**Exempt lines:** 8 or fewer Japanese characters, or 5 or fewer English words.

**Why the 60th percentile, decided before any call:**
- **Ceiling check** on the existing live translations outside the windows:
  - At the 80th percentile, 25% of lines would trigger. Cutting every one exactly to its budget would lower words per line by only 0.47, below any useful gate.
  - At the 60th percentile, 46% trigger and the most cutting could lower words per line by 1.13, from 11.57 to 10.44 (official 10.41).

## Arms

- **Control:** the live pipeline on a copy.
  - The 28 windows' 840 lines are reset to untranslated.
  - One pipeline job then runs with the project's live runners and templates (Draft, Review, Fluency, QC, Auto-fix, re-review, Escalate).
  - Lines outside the windows keep their live English and serve only as context.
- **Candidate:** a copy of control's result plus a tighten pass.
  - **Which lines:** in each window, the accepted lines whose English exceeds their budget and that are not exempt.
  - **The call:** one per window to the project's Fluency runner. It is built by the product's own `build_fluency_request` over the window's 30 lines (Japanese, current English, 15 lines of context on each side, glossary, characters, style guide), with the tighten brief (`win/tighten-system.txt`) in place of the Fluency system prompt and the over-budget lines listed with their character budgets.
  - **Editing:** only those lines may be edited; the brief allows "keep".
  - **Saving:** each reply goes through the product's `apply_fluency` (cultural guard, glossary guard, QC strict-subset check). The rewritten line becomes `drafted`.
  - **Checks after that:** one pipeline job runs with the live runners: re-review compares each tightened line with control's final English and the Japanese, restoring on any change in meaning, then QC, Auto-fix and Escalate.
- **Self-check before the full candidate pass:**
  - It runs on window 1 only, on a separate copy.
  - It checks that the reply parses, that the re-review request shows control's final English as the earlier English, and that no line outside the tightened set changes.
  - If any check fails, the pilot stops.

## Gates, in order

1. **Mechanism:**
   - Across the 840 window lines, candidate words per line must be at least 0.5 below control.
   - Otherwise stop, with no meaning gate and no read.
2. **Meaning, using the owner's rule "material only" (owner's choice, 2026-12-01):**
   - **Items:** every window line where candidate and control differ. Each item shows the Japanese line with 3 lines of Japanese and English context on each side, and the two versions as X and Y in a seeded order.
   - **Assessors:** two Codex `gpt-6-luna` assessors (reasoning high), in separate sessions with the items in different orders. Each marks each version ok, minor (nuance, hedge, tone, emphasis) or material (wrong fact, wrong referent or speaker, a dropped or added point that matters), with a reason for anything not ok.
   - **Confirmed:** a version both assessors mark material is a confirmed material error. When only one assessor marks it material, a third Codex session decides. It is arm-blind and sees both reasons.
   - **Sessions:** each runs in a fresh, empty folder outside the repo (`-s read-only`, `--ephemeral`, `--ignore-user-config`). A session that runs a command is void and runs again.
   - **Pass:** no confirmed material error on the candidate version of a line whose control version has none. Minor counts are reported for both arms and do not decide.
   - **A failed meaning gate stops the pilot before the read.**
3. **Owner's read (sequential):**
   - **Packet 1:** the first 12 windows in draw order with at least one differing line. Each shows its first 3 differing lines in line order, as A and B. The candidate is on side A in 6 windows (seeded, sealed).
     - Answer per window: `A, B or same | slight or clear | optional line`.
     - A "same" is not a candidate win.
   - **Rule:** 10 or more candidate wins of 12 holds, 6 or fewer stops, and 7–9 goes to packet 2 (the next 12 windows with a difference, sealed 6/6). Packets 1 and 2 together need 17 of 24 to hold.
   - **Odds, as estimates:** at a true win rate near 0.7, packet 1 alone holds about 25% of the time and stops about 12%, so expect two packets.

## Runs and cost

- **Runners:** dracuriot's live slots. Draft, Review, Fluency, Auto-fix and the tighten call use `gemini-4-hydrogen-medium`, and Escalate and Judge use `gemini-4-neon-medium` (all agy). The Fallback runner is `vertex-deepseek-4.1-flash` (OpenRouter). The OpenRouter budget is checked before the run.
- **Where:** a hidden one-off scheduled task on the owner's Windows box. Copies live under `%TEMP%\tsumugi-lenb` and are deleted afterwards. The live dracuriot hash is checked before and after.

## Result use

A hold means: propose a product length stage (budget in QC, tighten in Auto-fix style, then re-review) for the owner to decide. It is not a product change by itself.
