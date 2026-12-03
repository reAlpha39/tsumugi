# Meaning audit of today's pipeline output: protocol (2026-12-03)

This is a measurement only. It makes no Gemini call and no product change, and it is frozen before any assessor call. Script and records are in `.superpowers/meaning-audit/` (git-ignored).

## Question

How often does today's live pipeline make a material meaning error, which stage makes it, and how many errors do our Codex assessors actually catch?
- **Why a new audit:**
  - Every meaning error we know of came from older pipelines, and later tests keep reusing the same 6 Draft lines.
  - In the length-budget gate, the assessors marked nothing material in 428 judgements, so they may be lenient.
- **Why not calibrate on the 13 known errors** (the research agent's suggestion): Codex itself found them, so finding them again would measure consistency, not recall. Errors planted for this audit measure recall instead.

## Material

- **Lines:** the final English of the length-budget pilot's control arm (pipeline job 7 on a DRACU-RIOT! copy, today's live runners and templates). It covers 28 windows of 30 lines, 840 lines in all, from `length-budget/records/control-job.json`.
- **Context:** each window shows the 10 lines before it, with Japanese and English, marked "not to judge".
- **Planted errors:** 12, sealed in `plants-do-not-share.json`.
  - **Which windows:** 12 of the 28, drawn with seed 20261210.
  - **Which line:** one per window, drawn among lines with 15 or more Japanese characters (counted as in `budget.py`) and 6 or more English words.
  - **Which error type:** a seeded shuffle of referent ×3, dropped clause ×3, negation ×2, dropped detail (verb or object) ×2 and wrong fact ×2.
  - **How written:** Claude writes each planted English as a minimal, grammatical edit of the original. If a type cannot apply to its line, it trades with the next line's type, and the seal records that.
  - **When:** the planted lines are written and hashed before the packets are built.

## Assessors

- **Who:** two Codex `gpt-6-luna` assessors (reasoning high). Each reads all 28 windows in two sessions of 14: assessor 1 in draw order, assessor 2 in reverse.
- **Brief** (`audit.py`, `ASSESS`): judge every line to check, and list only the lines with an error, as minor (nuance, hedge, tone, emphasis) or material (wrong fact, wrong referent or speaker, flipped negation, or a point dropped or added that matters). Wording, style and length are not errors.
- **Confirmed material:** both assessors say material. When only one does, a third session decides, shown both views. It does not know which lines are planted.
- **Sessions:** a fresh empty folder, `-s read-only`, `--ephemeral`, `--ignore-user-config`. A session that runs a command is void and runs again. An unparseable reply gets one retry.

## Measures

1. **Recall on the planted errors:**
   - per assessor (flagged at any level);
   - by either assessor;
   - confirmed material.
2. **Natural material error rate:** confirmed material errors among the 828 unplanted lines.
3. **Origin:** for each natural material error, the stage that made it, read from that line's revisions in `length-budget/db/control-final/project.db`.
4. **Minor count:** reported.

## Decision rule

- **At least 9 of 12 planted errors confirmed material:** the natural count stands as today's error rate, and this brief is fit for later meaning gates.
- **Fewer than 9:** the natural count is only a lower bound. The next step is to tighten the brief and rerun it on the same packets before any other meaning gate.

The audit makes no product change. The natural errors and their stages decide where the next meaning experiment aims.

## Amendment 1 (2026-12-03, after the first run, under the decision rule)

**First run:** 7 of 12 planted errors were confirmed material, so its natural count is only a lower bound.
- **What was caught:** every referent, negation and wrong-fact plant.
- **What was missed:** all 5 omission plants (dropped clause and dropped detail). Neither assessor flagged any of them.

**The rule's next step:** tighten the brief (`ASSESS_T` in `audit.py`) and rerun it on the same packets, with sessions prefixed `t`.
- **What changes:** the assessor first lists the Japanese line's points (who, to whom, object, reason, condition, time, place, quantity, quoted content), then checks that the English carries each one.
- **What becomes material:** a missing point that matters.
- **What does not:** what the English says in other words, or what a neighbouring line carries.
- **Unchanged:** the same adjudication and scoring, and the same 9-of-12 rule.
