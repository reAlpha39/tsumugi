# Draft runner comparison — 2026-11-09

Keep the current Draft assignments. This pilot found no clear overall quality winner. Gemini 4 medium is a promising D.C.5 candidate for a subsequent full-pipeline comparison, but its small Draft advantage is not enough evidence to replace defaults. Production settings and translations were unchanged.

## What ran

On Windows checkout `e047e63`, SQLite backups of `daunyasan` and `dc5` supplied 30 passages from 30 distinct scripts, five consecutive targets each. No target overlaps the recorded prior-target exclusion set or another passage. There were two attempts per runner per passage: **120 attempts, 117 complete replies, 585 of 600 planned target translations**. All successful calls returned all five IDs. Three failed calls were retained in the availability totals; there were no resends or fallback calls.

The baseline was each project's actual Draft runner: `agy-gemini-medium` (`gemini-3.8-flash-medium`) for daunyasan and `agy-gemini-low` (`gemini-3.8-flash-low`) for dc5. The challenger was configured `agy-gemini-4-medium` (`gemini-4-argon-medium`). The initially considered DeepSeek runner could not initialize its credential store under SSH; the switch happened before model calls. These are complete runner-configuration comparisons, including different reasoning levels, not an isolated test of model weights. Agy reports the configured model identifier; the underlying served version was not independently verified.

Production Draft requests were frozen with the actual guide, characters, relevant glossary, ten history lines and three preview lines. Prompts were 9,539–10,289 characters for daunyasan and 5,893–7,387 for dc5. Source-cue groups covered ordinary conversation, referents, register, banter and long messages. Long means the top decile within each game: at least 49 and 48 visible characters respectively. Groups are heuristic, not expert difficulty labels. Selection corrections, including a false banter cue and previously missed sexual references, all preceded model calls. This mostly non-explicit sample includes suggestive dialogue; it does not represent explicit scenes.

Twenty passages were designated comparison and ten confirmation before calls. Four labels were shuffled separately for each passage. One AI judge here scored fidelity, naturalness, voice and continuity, accepting multiple correct translations and ties. Each judgment and packet hash was frozen before the identity key was opened. This is not bilingual human validation. Operational failure identities had been visible during monitoring, reducing anonymity on the three affected passages; the primary paired analysis excludes those passages because they lack four complete candidates.

[Protocol and scoring rubric](2026-11-09-draft-runner-comparison-protocol.md), [source-ID/hash manifest](2026-11-09-draft-runner-comparison-manifest.json), [aggregate evidence](2026-11-09-draft-runner-comparison-aggregates.json).

## Paired quality results

Each cell counts passages favoring **challenger / baseline / tie**. Both repetitions must be complete. Compare the two repeat medians within a passage, prioritizing fidelity, then naturalness, voice and continuity. These ordinal judgments are descriptive, not accuracy percentages or significance tests.

| Project | Comparison passages | Confirmation passages | Combined |
| --- | ---: | ---: | ---: |
| daunyasan | 3 / 4 / 1 | 2 / 3 / 0 | 5 / 7 / 1 |
| dc5 | 4 / 3 / 2 | 2 / 0 / 3 | 6 / 3 / 5 |

The primary comparison covers **27 passages**, not 600 independent observations. Daunyasan's per-repeat results also reverse direction: challenger/baseline/tie is 3/6/4 in repeat one and 5/2/6 in repeat two. D.C.5 is 4/3/7 in each repeat. This argues against a broad winner claim.

Naturalness alone favored challenger/baseline/tie on 5/6/2 daunyasan passages and 6/2/6 dc5 passages. Fidelity alone was 0/1/12 and 3/2/9 respectively. D.C.5's five confirmation passages all tied on fidelity; its two challenger wins there were naturalness preferences. No substantial register or referent advantage emerged, and all four candidates handled the sampled narrator switch correctly.

## Meaning and wording findings

Across every available candidate, the judge identified:

| Project and condition | Scored five-line candidates | Material errors | Minor errors |
| --- | ---: | ---: | ---: |
| daunyasan baseline | 28 | 0 | 0 |
| daunyasan challenger | 30 | 0 | 1 |
| dc5 baseline | 30 | 2 | 2 |
| dc5 challenger | 29 | 0 | 3 |

These are supported local judgments, not exhaustive verified error rates. Both material errors occurred once in the current dc5 low runner's two repeats: #26156 changed physical exhaustion into boredom, and #36492 changed insufficient magical resources into exhausted resources. Both were comparison passages; neither error reproduced in the other repeat. Minor findings included a local conjecture becoming definite, an unspecified approval authority being assigned to the family, and small temporal/detail losses. Gemini 4 is not immune to these: both dc5 challenger repeats dropped a local conjecture qualifier on #24660, though the following line retained uncertainty.

The long daunyasan passage containing #156 remained awkward across configurations, especially a literal visual idiom and its correction. Raw baseline replies also omitted the closing quote on continuation #154 in both repeats. This is a Draft finding, not a claim about the final pipeline or installed patch. The existing quote helper intentionally leaves partial dialogue alone. The experiment did not run Review, Auto-fix or Fluency, so it cannot establish which differences survive those stages.

## Availability, wrapping and latency

| Project and condition | Complete calls | Median successful call, seconds | Translated lines over box limit |
| --- | ---: | ---: | ---: |
| daunyasan baseline | 28/30 | 31.8 | 19/140 |
| daunyasan challenger | 30/30 | 19.8 | 17/150 |
| dc5 baseline | 30/30 | 11.6 | 9/150 |
| dc5 challenger | 29/30 | 23.6 | 3/145 |

Actual application QC and wrapping used 44×3 and 46×3 character boxes. Maximum observed wrapping was five and four rows respectively. No other QC rule flagged these outputs. The targets contained no protected-tag placeholders, so this gives little evidence about tag-heavy text. Overflow counts include repeated versions of the same source line and precede Auto-fix; they are not shipped-patch failure rates.

Three early calls failed: daunyasan baseline on `banter-1` repeat one and `register-1` repeat two, and dc5 challenger on `register-1` repeat one. Two retained safe diagnostics identifying process exit; the initial failure had no finer category. Some failures finished alongside successful concurrent calls, but later mixed-runner pairs succeeded. A concurrency cause was not established. No call was classified as quota exhaustion. The run completed without reaching the stop threshold.

CLI usage fields were present on the 117 successful calls. Reported input/output totals were 193,709/97,542 and 160,170/15,160 for daunyasan baseline/challenger, and 270,639/7,276 and 112,576/18,803 for dc5. Accounting semantics were not independently verified; do not equate these with visible translation tokens or compare billing from them. **USD cost is unknown**, not zero. There are no usage estimates for the failed calls.

## Decision and next experiment

The [targeted pipeline follow-up](2026-11-09-pipeline-followup.md) was subsequently completed on the same date. One judged meaning error survived Review/Fluency and was auto-accepted; the other error could not be assessed after Review-call failures. Live defaults remain unchanged. The original recommendation and rationale follow.

Retain both live Draft assignments. Daunyasan does not show a quality gain. D.C.5 has a modest challenger preference and fewer observed material errors/overflows, balanced against approximately twice the median latency, one failed call and no fidelity advantage on the small confirmation set.

Next, pass the frozen D.C.5 candidates through the actual Review and subsequent stages on copies. Check whether Review catches #26156/#36492, whether it preserves faithful alternatives, and whether the final accepted output still favors Gemini 4. Carry the difficult daunyasan idiom and continuation into that evaluation too. If overflow remains after the existing repair stages, measure one retry with actual wrapped-row feedback and recheck meaning; do not add another retry mechanism solely from pre-Auto-fix counts. No context expansion is justified by this pilot's narrator/referent results alone.

Evidence integrity: all 30 request hashes and all 30 scored packet hashes verified; 117 available candidates scored; source/translation/reference table digests on both live databases matched before and after. Final read-only checks also confirmed unchanged runner configurations and matching live/snapshot stage assignments, guides and box settings. Scores SHA-256: `2ec3494a7be2d4dc77e243dbd06230a169dc38155ed47735e24facf08d139521`. Private prompts, source text, replies and label key remain in ignored local experiment storage and the isolated Windows Temp directory. Public files contain IDs, hashes and aggregate findings only. No product code or live settings changed, and no deployment is required for this experiment.
