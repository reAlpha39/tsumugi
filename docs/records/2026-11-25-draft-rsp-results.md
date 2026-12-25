# Draft voice sentence (rhetorical silence), pilot: results

Date: 2026-11-25. Protocol: `docs/2026-11-25-draft-rsp-protocol.md` (frozen before any Draft call; one recorded deviation). **Result: fail** on Gate 2. Recorded and stopped.

## What ran

- **Draft calls:** 80 through the app's own `build_request` and `AgyRunner`, on the local `agy` CLI 1.5.16 with `gemini-3.8-flash-medium`, run one at a time on scratch copies of dc5fl, daunyasan and niizumalc.
  - 60 calls are scored: 30 chunks × 2 arms.
  - The other 20 were daunyasan's first draw, discarded unassessed under Deviation 1.
  - Every call returned all 30 lines on its first try: no error, timeout, prompt-filter block or retry.
  - About 21.9k input tokens and 7.2k–7.4k output tokens per call in both arms; 50–85 s per call.
- **A setup error came first:** the first launch passed no agy path, so it failed before any model call (`run-setup-error.log`) and was rerun.
- **Assessment:** 12 fresh blind Claude Opus agents read the scored packets.
  - Gate 1: 2 assessors × 3 batches. Gate 2: 2 judges × 3 batches.
  - The arm map stayed sealed until every file was in. No chunk was skipped.
- **Deviation 1:**
  - The first assessor on daunyasan's original batch declined it, because five chunks came from `*h.ks` sex scenes with a school-setting cast of unstated age.
  - Its three sister agents were stopped.
  - Then, with the owner's choice, daunyasan was redrawn from non-`h` files and drafted afresh, and the new batch went to four new agents.
  - This was decided before any scoring or unsealing.

## Gate 1: fidelity (source visible): pass

| | A (live) | B (sentence) |
|---|---|---|
| Material errors both assessors named | **2** | **0** |
| Of these, certainty or referent | 0 | 0 |
| Named by one assessor only | 1 | 0 |

- A's two counted errors:
  - **daunyasan #4216:** "for the first time ever" where the Japanese means "more than ever".
  - **niizumalc #21758:** a tense or scope slip, classed that way by both assessors.
- A's single-assessor error, daunyasan #4518: "too late for self-loathing" where the Japanese says he is about to slip into it.
- The dc5fl batch drew no material error from either assessor in either arm.
- Pass rule: B ≤ A + 2, and B's certainty or referent errors ≤ A's.

## Gate 2: English quality (source hidden): fail

| | Value |
|---|---|
| Mean chunk score `s` (positive favours B) | **−0.283** |
| B wins / losses / ties | 9 / **17** / 4 |
| Net win share | −26.7% |
| Ties | 13% |
| Judges' agreement | both gave a score in the same direction in 16 chunks; one scored 0 in 10; both scored 0 in 4; they never pointed in opposite directions |
| Exact sign test, two-sided (recorded, not gated) | p = 0.17 |
| Wilcoxon signed-rank, two-sided, normal approx. (recorded, not gated) | p = 0.047, against B |

- **By game:** dc5fl −0.35 (2 wins / 6 losses / 2 ties); daunyasan −0.15 (4 / 5 / 1); niizumalc −0.35 (3 / 6 / 1).
- **By kind:** narration chunks −0.33 (2 / 4); dialogue chunks −0.27 (7 / 13).
- **The rule:** the outcome is fail because mean `s` ≤ 0. Expanding would have needed mean `s` ≥ +0.25 and net wins ≥ 15%.

## Recorded, not gated

- QC: no line with errors in either arm.
- QC warnings: 57 lines in A, 39 in B.

## Reading

- **Fidelity:** B was not worse on meaning. Gate 1 is a non-inferiority check, and 2 errors against 0 is too few to show that B is more faithful.
- **English quality:** the pilot was built to find a voice gain and did not find one. The result leans against B: it read worse in 17 chunks and better in 9.
  - The pre-set sign test gives p = 0.17, and there was one draw per arm, so this shows "no gain, leaning negative", not a proven harm.
  - It is still not marginal on the decision rule: mean `s` is below 0 in each game on its own, so the daunyasan redraw did not decide the outcome.
- **The judges' reasons for B's losses** name stiff, literal or odd lines rather than flattened subtext:
  - a romanised name left untranslated ("Tensai Menoa");
  - "dedicate after school";
  - "got a fracture, you see";
  - an honorific repeated in direct address ("Honoka-chan");
  - wordy self-description.
  - Where B won, the reasons were tighter banter and fixed clunky lines, so the sentence does not hurt every chunk.
- **A hypothesis, not established:** "keep … intact rather than smoothing" and "do not flatten" may read to the model as "stay close to the Japanese". That would fit the finding the research doc cited, that naturalness rules in the translation prompt make output more literal (ACL 2025). But with one draw per arm, any single slip such as "Tensai Menoa" could be draw noise.
- **Gate 2's known bias** (the protocol's limit): a source-blind judge cannot tell faithful indirectness from vagueness. But the losing reasons above are about clumsy English, not ambiguity, so that bias does not explain the result.
- **The scene register brief** (the other half of Gemini's upgrade 4b) was not tested. Its case was weaker from the start, because a chunk already sees its own register shifts.

## Follow-up: re-judged by Codex and the owner (2026-11-26)

**Why it was re-judged:** Claude Opus judges later proved a poor match for the owner on English quality (`docs/2026-11-25-dracuriot-official-benchmark-results.md`).

**How:** 5 of the 30 chunks were re-judged blind, with no new model calls. The chunks were pilot 8, 23, 9, 3 and 14: three from dc5fl, one from niizumalc, one from daunyasan. Fresh A/B labels; the file and key are in `.superpowers/rsp-blind/`, git-ignored.

**Results:**
- **The owner:** a tie in all 5 chunks ("nothing better").
- **Codex:** preferred the live Draft in 3 and called 2 ties. It never preferred the sentence. One reason it gave was the untranslated "Tensai Menoa" in the sentence's version.
- **Claude, on the same chunks:** live 4, sentence 1.

**Conclusion:** the fail stands, and the remaining 25 chunks are not re-judged. To the owner, prompt variants of the same Draft model look the same.

## Decision

The sentence does not go into the default Draft template. The live Draft prompt stays as it is. No confirmation run.

## Limits

- One runner and one draw per arm per chunk.
- Draft only: Review and Fluency would run after it.
- AI judges only.
- daunyasan gives every line a speaker, so the pilot had 6 narration chunks, not 9.
- daunyasan's chunks were redrawn once (Deviation 1).
- History lines showed post-pipeline English.

## Cost

- 80 Draft calls (20 discarded), plus one failed launch with no model call.
- 16 assessor agents: 12 scored, 1 declined, 3 stopped.
- No live data, settings, templates or code changed.
- Working files are in the session scratchpad `rsp/`, private, not committed: `sets.json`, `seal.json`, the drafts, the packets, the assessor files and `score.json`.
