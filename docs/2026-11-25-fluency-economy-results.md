# Fluency for economy, with a matching re-review exception: results

Date: 2026-11-25 to 26. Protocol: `docs/2026-11-25-fluency-economy-protocol.md` (frozen before any model call). **Result: stopped before Gates 2 and 3, by the owner's decision, because the manipulation failed.** Arm B barely made the economy edits, so arms A and B differ only by Fluency's run-to-run noise.

## Part 1: safety of the re-review exception, Gate 1 pass

240 calls on `vertex-gemini-3.8-flash`, run as a hidden scheduled task on the Windows box. The first run stopped at the provider's spend cap; the 99 calls that got no answer were rerun once the owner raised it. See the protocol's run log.

| | Current rule | With the exception |
|---|---|---|
| Real losses caught (of 20) | 18 | **18** |
| Faithful rewrites kept (of 88) | 75 | 72 |

The candidate's two misses were both niizumalc #501, a hedge Fluency added ("Maybe I could…") that the exception kept in both repeats.

## Part 2: economy on the 30 DRACU-RIOT! benchmark chunks, manipulation failed

**What ran:** about 120 calls, no errors. Both arms started from the pre-Fluency English and used the pipeline's own `apply_fluency`, `earlier_text` and `apply_review`. Six calls were in flight at once after a restart for speed; the restart reran both arms from fresh copies.

| In the 900 lines | Before Fluency | A (live) | B (economy) |
|---|---|---|---|
| Lines Fluency rewrote | — | 118 | 109 |
| Lines changed after re-review | — | 103 | 93 |
| Re-review: kept / restored / flagged | — | 101 / 15 / 2 | 92 / 16 / 1 |
| Narration lines starting "That…" | 30 | 24 | 25 |
| "first" | 17 | 17 | 17 |
| Honorifics (-kun, -san, …) | 49 | 49 | 49 |
| Mean words per line | 11.66 | 11.60 | 11.63 |
| Guard honorific checks waived (arm B only) | — | — | 1 |

**What happened:**
- **The instruction barely took effect.** B's Fluency made the economy edit on one line in 900. The three target patterns did not move. A and B's final English differs in 133 lines across 29 chunks, which is ordinary run-to-run variation.
- **The one edit B made was undone.** On #2479, the owner's example, it went like this:
  - B's Fluency wrote "Now then, could you let me check what you know first? …". Its note: "Removed the redundant 'already' and dropped the name used in place of 'you' per the style guide."
  - Re-review, with the exception, restored "…what you already know first, Mutsura-kun?". Its note: "Current English omits Mutsura-kun; the Japanese specifies 六連君."
  - The exception lost to the main rule, "restore whenever the current English lost … anything", because re-review checked the Japanese and saw the name written there.

## Reading

Removing Japanese-shaped wording after Draft means fighting three stages that each protect it:
- the project style guide that Draft follows ("Follow the source's form of address … you **may** use 'you' instead");
- the Fluency guard, which rejects a dropped honorific;
- re-review, which treats any dropped word as lost meaning and checks it against the Japanese.

On this runner one added paragraph and one added sentence do not shift that. If economy is pursued again, the change probably belongs where the wording is first chosen. A direct style-guide rule, such as "when a name only stands in for 'you', write 'you'", would let Draft write it in the first place, rather than having later stages remove it.

## Decision

- The live Fluency and Review templates stay unchanged.
- Gates 2 and 3 were not run, so no assessor, Codex or owner reading time was spent.
- Not scheduled: a style-guide test aimed at Draft, measured on the lines where a name stands in for "you". The owner did not choose it for now.

## Limits

- One game, trial portion only.
- One run per arm.
- Judge off in Part 2.
- The manipulation check was not pre-registered. The stop is a recorded deviation, decided by the owner after the counts above.

## Cost

- **Model calls:** 240 in Part 1 (plus 99 failed and retried), about 120 in Part 2 (plus one restarted chunk), all on `vertex-gemini-3.8-flash`.
- **Agents:** none.
- **No live changes:** no live data, settings, templates or code.
- **Windows side:** the temp folder and both scheduled tasks were removed.
- **Working files:** the session scratchpad `econ/` (harness, `results1.json`, `results2_*.json`, `summary2.json`), private, not committed.
