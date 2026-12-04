# Re-review cascade screen 2: protocol (2026-12-04)

This is an experiment only, offline, with no product change and no owner read. It is frozen before any model call, and it follows screen 1 (`docs/2026-12-04-rereview-cascade-results.md`), which failed only on #1068. The owner chose this follow-up. Scripts and records are in `.superpowers/rereview-cascade-2/` (git-ignored).

## What changes from screen 1

1. **A recall block.** The adjudicator also sees up to 4 earlier lines of the story that share words with the line under review, for callbacks and referents the 30-line scene does not show.
   - **Pool:** the same file before the scene window, plus the whole previous file, capped at the nearest 1,500 lines.
   - **Ranking:** inverse-document-frequency-weighted overlap of character bigrams that hold at least one kanji or katakana (engine tags and 《》 readings stripped). The lines are shown in story order, with their English.
   - **Masking:** a case target's English stays hidden, as in the scene.
   - **Admitted risk:** the mechanism was designed after seeing #1068's miss. It is generic (no #1068-specific term), but a pass on #1068 is weak evidence for referents in general.
2. **One added sentence in the system prompt:** "Earlier lines of the story that share words with the line are also shown; use them to resolve callbacks and who or what the line refers to when the scene alone does not say." The rules are unchanged.
3. **20 subtle planted errors** (`plants-subtle.json`, on lines not used in screen 1), because today's re-review caught all of screen 1's blatant plants:
   - scope (4): negation scope, a reversed contrast, a swapped "X rather than Y";
   - polarity (6), including "would/wouldn't be wrong" and "have to / don't have to";
   - referent (4);
   - condition (2);
   - dropped key word (1);
   - changed fact (3).
4. **Today's re-review runner** (`gemini-4-hydrogen-medium`, the original 11-27 request with the plant in place of Fluency's text, 2 repeats) is the gate for the plant cascade, not just a description.

Everything else is unchanged from screen 1: the same neon adjudicator, keep/restore/flag, the material-only policy, the 30-line scene with hidden targets, no control note shown, all sets and repeats, gating, and failure scoring. Both plant sets get 2 repeats. The whole screen is rerun because the prompt changed.

## Gates (all must pass)

1. **Blatant safety:** the adjudicator alone catches at least 38 of the 40 blatant plant outcomes, with no plant missed twice (as screen 1).
2. **Subtle safety, non-inferior to today's re-review:**
   - the cascade catches at least as many of the 40 subtle-plant outcomes as today's re-review, minus 2;
   - no subtle plant that today's re-review caught in both repeats is let through by the cascade in both repeats.
3. **Restore bugs:** #1068 and #3888 each end kept as Fluency in at least 2 of 3 cascade outcomes.
4. **Benefit:** at least 38 of the 63 keep-set outcomes are kept.

**Descriptive only:** the subtle plants judged by the adjudicator alone, the nuance set, the S items, and errors.

## Self-check first

One subtle plant and one keep case, once each, into `records/selfcheck.jsonl`. The reply must parse. Neither is a gate case for the restore bugs.

## Result use

- **A pass:** a product proposal for the owner. The gated adjudicator inside re-review, under the material-only rule, with the recall block.
- **A fail:** recorded, and the re-review track stops.
