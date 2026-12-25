# Targeted pipeline follow-up — 2026-11-09

The existing pipeline **kept and auto-accepted the judged fatigue/boredom error on dc5 #26156**. Review received both the Japanese source and the erroneous draft, answered keep, and Fluency also kept it. This locates the weakness in Review’s semantic judgment on this case. The other original material error could not be assessed because its Review calls failed and the configured fallback was unavailable under SSH.

Keep live runner assignments pending a targeted Review comparison. The next quality priority is testing a stronger Review configuration on semantic contrasts and faithful controls. Actual wrap-feedback is also worth testing: one line still overflowed after both existing repair stages, despite each proposal fitting the nominal character allowance. No product code, production translations or settings changed.

The subsequent [Review and wrap probes](2026-11-09-review-wrap-results.md) are complete: both Review configurations kept both observed phrases, and extra row feedback offered no demonstrated advantage over plain failed-candidate feedback. The earlier full-run findings below are unchanged.

## Method and limits

The owner authorized this after the [Draft runner pilot](2026-11-09-draft-runner-comparison.md). All four frozen drafts for each of two error passages, one formerly reserved faithful control, and the difficult daunyasan passage were replayed through the real `run_pipeline` entry point on independent database copies at `e047e63`. Sixteen planned runs, eighty target versions. No new Draft generation, hand-written repairs or replacement runners were introduced.

The normal Draft save, Review, Fluency, Auto-fix, re-review, Escalate, optional Judge behavior and acceptance logic were used. Five targets per file-scoped run; other non-orphaned lines were locked approved on copies solely to bound selection. Original source, templates, references and surrounding English stayed frozen; project IDs were made unique for process ownership. Every replay checked the original Draft request hash. A no-provider control dry run first proved selection and acceptance of exactly five targets.

Downstream assignments matched the live projects: dc5 Review/Judge on Gemini 3.8 medium, Fluency/Auto-fix on Gemini 3.8 low, Escalate on Gemini 4 low; daunyasan's enabled downstream stages on Gemini 3.8 medium. The configured DeepSeek fallback remained in place, but could not initialize its credential store under SSH. A needed but unavailable fallback ended that branch; no silent replacement or clean rerun.

All four final packets were scored under anonymous labels before opening branch identities and stage traces. The judge here already knew the original cases and error locations. This is an exploratory, outcome-selected test with one AI judge and substantial missing data, not an independent blind test, human validation or a general runner ranking. The formerly reserved control is no longer a new held-out confirmation set.

[Protocol](2026-11-09-pipeline-followup-protocol.md), [input IDs/hashes and configurations](2026-11-09-pipeline-followup-manifest.json), [aggregate evidence](2026-11-09-pipeline-followup-aggregates.json).

## Completion and quality

| Passage | Runs completed / planned | Accepted target versions | Final judged material errors in completed runs |
| --- | ---: | ---: | ---: |
| dc5 referent-2 | 4/4 | 20 | 1 |
| dc5 long-1 | 3/4 | 14 | 0 |
| dc5 referent-3, faithful control | 4/4 | 20 | 0 |
| daunyasan long-2 | 1/4 | 5 | 0 |
| Total | 12/16 | 59/80 | 1 |

Twelve runs completed with sixty final text versions; one of those sixty stayed drafted because it still overflowed. Four incomplete runs contributed another twenty versions that were not accepted and were excluded from final prose scoring. They remain in the completion denominator. In completed runs, the judge found no new meaning errors among the **59 initially faithful line versions**. All twenty control versions remained faithful and were accepted. This says nothing about the final quality of the nineteen initially faithful versions in incomplete runs.

### Fatigue error survived and was accepted

Input `dc5-referent-2:baseline:1`, #26156: the draft's normal English reading implies boredom/loss of interest where the Japanese describes physical exhaustion after having fun. Initial Review kept all five lines. Fluency changed #26155's phrasing but kept #26156. Re-review checked the changed #26155 only; it did not recheck the unchanged error line. #26156 had clean mechanical QC and no flag, so normal acceptance accepted it. Escalate did not select it.

The other three versions of this passage retained the physical-fatigue meaning. A better Draft helped on this instance, but the targeted sample does not establish a general default-runner advantage. It does establish that the existing downstream stages did not eliminate every observed Draft difference.

### Resource error remains unmeasured

Input `dc5-long-1:baseline:2`, #36492: the original draft substituted exhausted magical resources for insufficient resources. Review produced no usable reply in its two attempts, then fallback initialization failed. The copy's run ended incomplete with the target still drafted and over the box limit. This is **not** evidence that Review kept, caught or corrected this error. The three other versions of the passage were judged faithful at their completed endpoints; one still had an unresolved overflow.

### Existing repairs helped one hard line

Input `daunyasan-long-2:challenger:2`, #156: initial Review kept the line. Fluency smoothed the syntax and visual idiom, but the text still wrapped to five rows. Auto-fix shortened it from 185 to 130 characters, clearing the 44×3 box limit; re-review kept that repair and the line was accepted. The final reading preserved the borrowed shirt, lower-body clothing, underwear conjecture and overstimulation, with no new meaning error identified. Some literal phrasing remained; naturalness rose from 2 to 3 under the pilot rubric.

Review also restored the missing closing quote on continuation #154 in both baseline copies. Those two full runs subsequently failed in Fluency, so only the Review-stage formatting repair is established. The sole completed version already had its closing quote before the run.

## A measured wrapping issue after both repair stages

The faithful input `dc5-long-1:baseline:1`, #36492, started at 155 characters and four wrapped rows in a 46×3 box. Review and Fluency kept it. Auto-fix proposed 130 characters, yet actual word wrapping still required four rows. Escalate proposed 134 characters and claimed it fit; actual wrapping again required four rows. Both are below the nominal 138-character allowance, which is insufficient to predict row fit because word boundaries consume space.

The application's progress guard correctly refused both proposals. The original faithful line remained drafted with its overflow and an Escalate flag; the other four lines were accepted. No oversized repair was auto-accepted. This is direct evidence supporting a small offline experiment with one retry carrying the actual candidate's wrapped-row feedback. It does not justify weakening the guard or dropping source details to fit.

## Reliability and evidence integrity

There were **51 runner invocations**: 47 Agy CLI calls (37 successful, 10 failed) and four fallback initialization attempts with no provider request. Review/re-review accounted for 24 CLI calls, Fluency 18, Auto-fix 4 and Escalate 1. Judge was enabled but received no question, so it made no call. The four incomplete runs were two daunyasan baselines (Fluency failures), one daunyasan challenger (Auto-fix failures), and the dc5 resource-error baseline (Review failures). Failure classifications were retained without provider diagnostic text; no more specific cause is established. No quota was classified, and the stop/call limits were not reached.

Usage fields on 37 successful calls reported 296,883 input and 76,478 output tokens. Native accounting semantics were not independently verified; USD cost is unknown. Original Draft usage was not counted again during playback. No gameplay or full-game quality claim follows from this assay.

All sixteen target request identities, branch outcomes, score/packet hashes and public totals were checked. The original pilot scores remained unchanged. Final scores SHA-256: `2420787cd9dc6895f6fa873593444884e66de76b43ec45ba0e2861770415914a`. Live source/translation/reference and relevant project-settings digests matched before and after; runner configurations were checked separately. Private databases, source, prompts, replies, scores and traces remain in ignored local experiment storage and the isolated Windows Temp directory. Public files contain IDs, hashes, counts and findings.
