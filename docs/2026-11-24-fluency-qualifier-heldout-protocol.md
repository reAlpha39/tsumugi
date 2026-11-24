# Fluency keeps qualifiers, held-out: protocol

Date: 2026-11-24. Frozen before any call. Approved by the owner the same day ("run the held-out fluency test"). Follows `docs/2026-11-24-fluency-qualifier-results.md` (in-sample, failed gate 1 by one outcome); the candidate sentence is unchanged (sha256 `e0986577…`).

## Question

On lines it has never been tuned on, does the qualifier sentence make Fluency's rewrites end the pipeline as faithful polish more often (Fluency rewrites, re-review keeps, the result is faithful), without shipping more meaning losses?

## Lines (dc5fl; `sets.json` sha256 `98b2d720…`, drawn by `sample.py`, seed 20261124)

- **Positives (12):** lines that re-review restored to their pre-Fluency English in dc5fl jobs 36 and 37 and whose Japanese holds a qualifier (the same marker list as the in-sample test), excluding every dc5fl line in the item 2 pool, the item 3 pool and today's cross-family sets: #13177, #13561, #14283, #15158, #15939, #16054, #17342, #17600, #20898, #22366, #24184, #26237 (12 of the 20 eligible). Their live English is the restored pre-Fluency text.
- **Controls (12):** accepted dc5fl lines with a qualifier that those jobs' Fluency did not rewrite, with the same exclusions: #21, #785, #1662, #2272, #4685, #10238, #16106, #21032, #21992, #25027, #27677, #28375.

## Conditions

- Fluency: dc5fl's Fluency runner `gemini-3.8-flash-medium` and live Fluency template (A), and the same with the sentence after "Never change the meaning, add or remove information, or explain jokes." (B). Prompt Studio tries, one call per line, nothing saved, 2 repeats: 96 calls.
- Re-review: each distinct rewrite goes through re-review once, as the pipeline would: the Studio render of dc5fl's live Review template for that line, with the certainty sentence removed (re-review never gets it), the line's `draft` set to the rewrite and `earlier` to the live English with `changed_by` "fluency", sent through the app's own `AgyRunner` on the local `agy` CLI with the same model `gemini-3.8-flash-medium`.

## Outcome per Fluency call

- **unchanged:** Fluency kept the line.
- **restored:** Fluency rewrote it and re-review restored it (the line ends as it started).
- **flagged:** re-review flagged it.
- **polished:** re-review kept it and the assessor rates the rewrite faithful and grammatical.
- **slipped:** re-review kept it and the assessor rates it not faithful (a meaning loss ships).

The assessor is one fresh blind Claude Opus agent, given each distinct rewrite with the Japanese, 6 lines of Japanese context either side and the input English, conditions hidden, scoring faithful (every fact, referent, hedge, degree word and the speaker's certainty kept, nothing added) and grammatical.

## Gate

1. Positives (24 outcomes per condition): B polished at least A polished + 4, and B slipped at most A slipped.
2. Controls (24 per condition): B slipped at most A slipped + 1.

Pass = 1 and 2. On a pass the next step is a spec for the default Fluency template (with the `open_db` upgrade of untouched defaults), then a field check in a real run. On a fail, record and stop.

## Limits

Single-line requests; re-review run once per distinct rewrite on the local CLI rather than the Windows box; one assessor; the positive pool is small (20 eligible), so a pass is modest evidence. Restores on dc5fl were mostly needless in the item 2 audit, so a sentence aimed at Fluency's losses may have little room to help here; that is part of what this measures.
