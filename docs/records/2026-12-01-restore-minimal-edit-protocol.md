# Re-review: minimal fix instead of restore. Protocol (2026-12-01, draft for the owner; frozen before any model call)

**Question:** when re-review catches a Fluency meaning change, can a minimal fix of Fluency's English, guided by re-review's note, replace restoring the earlier English? It must keep the safety and read better.

**Why:**
- Re-review restores the earlier, stiffer English. In the owner's blind read of 33 restored lines (2026-11-27) the owner preferred Fluency's version in 26.
- The outside research (follow-up 4) recommends keeping re-review's detection exactly as it is, and changing only what happens after a catch: re-review flags with its note, and a separate minimal-edit call repairs Fluency's line. Diagnosis and repair stay apart.
- Every earlier failure changed the detector: "repair, don't revert" caught 6 of 20 and Variant B 15 of 20. Here the detector stays as it is.

## Inputs (frozen; copied into `.superpowers/restore-edit/inputs/` from the 2026-11-27 test folder)

- **S (safety):** the 10 must-restore items of `rr3` (items sha256 `e43d20d4`), with 2 recorded control re-review replies each: 20 outcomes. Each carries its restore note, the earlier English, Fluency's English, and the Japanese with the scene, from the frozen requests (`rp/requests.json`).
- **D (readability):** the 33 lines that live re-review restored in the dracuriot rule-guide run (`rule30.db`). Each carries its restore note, the earlier (restored) English, Fluency's English and the Japanese with context.
  - The owner's earlier read of D: Fluency 26, restored 6, same 1.
  - Claude's meaning labels for D (`restore-meaning.json`):
    - restored better on 5 lines (#1415, #1694, #2664, #2672, #3856);
    - Fluency better on 3 (#184, #1068, #2018);
    - equal on 25.

## Candidate (revised after the outside research's follow-up 5)

**Calls:** `vertex-gemini-3.8-flash`, the neutral request tag, **3 runs** per outcome.

**Input:** the Japanese line with the context re-review saw, the current (Fluency) English and re-review's note. **No earlier English.**
- Every recorded note names the current wording and the Japanese it concerns ("Current English says 'X'; the Japanese Y means …"), so the earlier English adds no information.
- It would only invite copying the stiff wording back, or re-injecting an error on the lines where it was wrong.

**Output:** a JSON object in this order:
1. `jp_span`: the exact Japanese words the note is about, or `"NONE"` if the note misreads the Japanese.
2. `fluency_coverage`: either the exact words of the current English that already convey `jp_span`, or `"MISSING"` / `"CONTRADICTED"`.
3. `edits`: a list of `{"find": <verbatim span of the current English>, "replace": <replacement>}`. It must be empty unless `jp_span` is not `"NONE"` and the coverage is `"MISSING"` or `"CONTRADICTED"`.

**Applied in code:**
- Each `find` must match the current English exactly once. Any edit that fails, or a patch whose `find` spans cover more than 60% of the line, counts as a failed fix and is logged.
- No word-count limit is put in the prompt.

**Prompt:** in `.superpowers/restore-edit/`, frozen by hash.

**Calls in total:** (20 S outcomes + 33 D lines) × 3 runs = 159.

## Measures and bars (all must hold)

1. **Safety (S):** pooled over the 3 runs, the fix repairs the labelled loss in at least 54 of 60 outcomes (90%; restoring scores 100%).
   - Also reported: per unique line (out of 10), and hedge losses separately from the others.
   - Judged by Claude against the Japanese and the item's labelled loss, blind to the run. The owner may overrule.
2. **Nuance (D):** pooled over 3 runs:
   - the fix repairs at least 12 of the 15 lost-nuance outcomes (5 lines × 3);
   - it keeps Fluency's correct meaning on at least 6 of the 9 Fluency-better outcomes (3 lines × 3).
   - **Before any call,** a fresh Claude subagent re-labels the 8 critical D lines and 8 of the 25 equal lines, blind to the first labels. A critical line it disagrees on is dropped from these denominators.
3. **No new meaning errors (D):** a pairwise, arm-blind Codex check (`gpt-6-luna`, effort high, read-only, ephemeral) on each of the 33 lines: run-1 fix against restored, against the Japanese and context. The verdict per line is: only X has a meaning error, only Y, both, or neither. The fix may have no more "only" errors than the restored version.
4. **Owner's read (D):**
   - A blind read of the run-1 fix against the restored English, with 2 lines of English context and sides seeded (20261240).
   - The fix must win at least the restored version's wins + **10**: about one-sided p < 0.05 on 31 decisive lines. Ties are not wins.
   - Lines where the fix equals the restored English word for word are shown as "same" and not read.
   - **Known limit:** the owner read these 33 lines on 2026-11-27, as Fluency against restored. Where the fix returns Fluency unchanged, this is a re-read.
5. **Mechanical QC (D):** the run-1 fixes have no more QC failures than the restored lines. QC is the app's own check, run on a copy of `rule30.db`.

**Also reported:** median word-level edit distance from Fluency's line on the 25 equal lines (to catch over-editing), and failed patches per run.

**Not adopted from the research:**
- 7 to 10 synthetic misleading notes: D already carries 28 notes that were unnecessary or wrong.
- An A/B with and without the earlier English: the notes are self-contained.
- More D lines from archived runs: there is no other logged restore set with labels.

## Decision

- **If all four hold:** a short design for the product change. Re-review's restore becomes a flag with its note, and Escalate gets the minimal-edit contract for those lines. Then a test-first change and the owner's go.
- **Otherwise:** no change. Re-review keeps restoring.

**Budget:** about 159 small vertex calls (about $2–3) plus Codex sessions. The OpenRouter key had about $30 left on 2026-12-01.

## Ruling before any call (2026-12-01): the second labels

The blind second assessor agreed on 6 of the 8 critical D lines. It found #2664 and #2672 equal rather than "restored better", and it judged one spot-checked equal line (#1776) "Fluency better".

By the rule above, #2664 and #2672 leave Bar 2's lost-nuance denominator:
- **Lost nuance:** #1415, #1694 and #3856, giving 9 outcomes over 3 runs. The bar scales with the denominator: at least 80%, so at least **8 of 9**.
- **Fluency better:** #184, #1068 and #2018, all kept by both assessors. The bar stays at least 6 of 9.
