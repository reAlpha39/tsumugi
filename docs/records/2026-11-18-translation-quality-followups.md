# Translation quality follow-ups

Created 2026-11-18 after committing global Reference discovery as `4308d95f`.

This is a checklist for investigating the remaining weaknesses one by one. It does not approve a particular implementation or change live settings. Record the result and evidence under each item before marking it complete.

## Checklist

- [ ] 1. Handle meaningful game macros correctly.
- [ ] 2. Reduce unnecessary re-review restorations.
- [ ] 3. Improve checks for referents, timing and scope.
- [ ] 4. Measure the complete translation again, including an unseen scene.

Start with item 1. Use item 4 as a checkpoint after that fix and after any later candidate change, keeping comparisons separate so we can tell what helped.

## 1. Handle meaningful game macros correctly

**Problem:** All 28 occurrences of `[一人称]` survived in the original Tsumugi script. Some surrounding English treats it as a third-person name or uses it in object and possessive positions. One runtime substitution cannot make all those sentences grammatical.

**Evidence:** Static inspection found a selectable Japanese first-person setting (`僕` or `俺`). A copied Draft trial exposed the token's narrator meaning to the model and allowed English to resolve it: all eight sampled occurrences were grammatical, and both sampled player-name tags survived. This was a prototype, not a product feature or completed runtime check.

- [x] Locate and statically inspect the existing copied-game probe; verify its patch hash and exact modified lines. This does not establish runtime rendering.
- [x] Check the copied game's runtime probe: owner observed 俺 and correct selected given-name substitution. Only this first-person setting and name variable were checked; the English split “doors” across rows.
- [x] Define a recommended treatment for known linguistic macros without requiring the original tag in English, preserving unknown engine codes and player-name variables. Recommendation recorded; no implementation or approved design yet.
- [x] Test subject, object and possessive forms through masking, Draft, Review, Fluency, QC, unmasking and export; confirm original source bytes remain intact. Done by the meaningful-macros part (Task 7 acceptance, matched `agy-gemini-medium` runs on copies, 28/28 candidate first-person lines correct).
- [ ] Check the complete script and its exported patch in the copied game before marking the fix ready. Macro rendering passed in game (2026-11-22); wrapping is fixed by the Hibiki row cap but 12 of the 299 opening lines still exceed 3 rows at width 50 and need Auto-fix, and a row holding a surname tag (#446, which wraps as zero width) has not been read in game under the row cap. Stays open until a live run on `niizumalc` with both settings reads clean in game.

**Success:** English uses grammatical I/me/my where appropriate; required game variables still work; runtime evidence supports the export behavior.

**Result/evidence (2026-11-18 investigation):** [Meaningful macros investigation](2026-11-18-meaningful-macros-investigation.md). The existing copy and `append7.dat` still exist; the patch matches its recorded hash and changes only #235/#238. Static copied-game settings confirm 僕/俺; the later owner runtime report is recorded below. Current requests hide the meaning in every translation stage; deterministic subject/object/possessive probes reproduce required-tag QC errors and Fluency guard refusals when only the narrator macro is resolved. All 94 cached Draft replies revalidated, and the eight macro cases plus two name controls survived a temporary Hibiki export with unchanged source bytes. Existing focused tests: 156 passed. Recommend an explicit project-scoped semantic-macro policy shared by views, guards and QC; keep unknown codes and player names required. Full pipeline/candidate-policy tests, surname runtime substitution and the complete exported-game check remain outstanding. The 28 occurrences are in the opening scene; the frozen whole-game snapshot has 4,026 occurrences in 3,989 rows, including plural usages. Product code, live data/settings and the Windows probe were unchanged; no new model calls or deployment.

**Runtime follow-up:** the owner reported a displaced dialogue box. The copy was missing the original's `arc/patch_system.dat`, which supplies message-window coordinates. That existing file was copied only into the probe, with matching hashes and no original/live-data changes; the narrator probe patch stayed unchanged. The owner confirmed restored dialogue position, `Macro probe: 俺`, and `Good morning, <selected name>-kun.`. The English sentence displayed as `English probe: I live three do` / `ors down.`: substitution works, but this unwrapped probe splits a word. Only 俺 and the given name are confirmed; 僕, surname and a complete correctly wrapped translated export remain untested. Item 1 stays open with no product implementation. Details and evidence are in the investigation report.

**Design:** [Meaningful first-person macros](../superpowers/specs/2026-11-18-meaningful-macros-design.md), approved by the owner on 2026-11-18 after runtime observation. It specifies project-scoped semantics, stable required-variable identity, legacy/history behavior, QC/export/install safeguards and validation on copies. The [seven-task implementation plan](../superpowers/plans/2026-11-18-meaningful-macros.md) is written and self-reviewed; execution awaits plan review. No product change or live activation has begun.

**Status (2026-11-23):** the meaningful-macros part is merged to `main` and pushed (`953e4705`); evidence `docs/2026-11-18-meaningful-macros-verification.md` and `docs/2026-11-18-meaningful-macros-acceptance.md`. The owner's in-game check on a disposable copy confirmed I/me/my, the plural rows, #238 given name and #446 surname substitution, English name boxes and the 僕/俺 switch. The wrap failure it found (the engine counted each English letter as a full-width cell) is fixed by the Hibiki row cap (`b880268b`, merged and pushed; evidence `docs/2026-11-22-hibiki-row-cap-verification.md`). The Meaningful macros form control is merged and pushed (`fdf3fd96` through `e737413c`). Live activation on `niizumalc` (semantic macros, `hibiki_row_cap` 61, `chars_per_line` 50, re-import, Build) is not done.

## 2. Reduce unnecessary re-review restorations

**Problem:** Re-review can undo fluent English to restore punctuation, redundant thought markers or wording that does not protect additional meaning. It currently keeps, restores the whole earlier line, or flags; it cannot merge a better sentence itself.

**Evidence:** The pilot had seven restorations. A targeted prompt replay kept the fluent version at #316 and avoided a flag based on discarded wording at #395, while retaining the tested meaning controls. It still made some overly literal restores. A broader relaxation missed real meaning changes and is unsuitable for adoption.

- [ ] Freeze the current prompt and targeted candidate, and label fresh cases before comparing replies.
- [ ] Include unnecessary restores and real losses of certainty, expectation, timing, referents and narrative mode, plus faithful controls.
- [ ] Measure unnecessary restores avoided, real losses caught, new errors, flags and runtime. Keep repeated outcomes separate from distinct source cases.
- [ ] Adopt a prompt change only if fresh evidence supports it. Consider a targeted repair/merge action separately if keep-or-restore remains the limiting factor.

**Success:** Fewer unjustified restores without weakening protection against real meaning changes. Known-case improvements alone are insufficient.

**Result/evidence:** Pending; both prompt experiments remain outside production defaults.

**2026-11-23 matched replay, stopped at its own gate before any model call.** Protocol, pool and labels in `.superpowers/rereview-2026-11-23/` (private). Pool: 60 latest re-review outcomes on Fluency rewrites from read-only snapshots of dc5fl (26), dc5 (17) and daunyasan (17), stratified 36 restored, 16 kept, 8 flagged; reviewed by agy Gemini 3.8 medium (daunyasan, half of dc5fl), agy Gemini 4 medium (the other half of dc5fl) and the DeepSeek API preset (dc5). Two fresh blind Claude assessors (owner's choice for that session) labelled the current and earlier English of every case against 12 lines of Japanese context each side, frozen by hash before unblinding. Derived truth: 56 `keep`, 2 `loss`, 2 `both_bad`, 0 disputed.

- 35 of the 36 historical restores were jointly labelled `keep`: the Fluency rewrite was not materially wrong (27 faithful in both labels, 8 with a minor nuance from one or both). So on these runners nearly every restore was unnecessary, and the problem is real.
- The two `loss` cases are mechanical, not meaning changes: C49 (dc5, restored) wraps speakerless narration in quotation marks, and C13 (daunyasan, flagged) replaced 「…………」 with leaked instruction text ("Save, standard three-dot ellipsis"). Both `both_bad` cases are quoted narration in both versions. Historical re-review handled all four correctly; a candidate must not lose that.
- Fewer than 5 distinct `loss` cases, so gate criterion 4 makes the comparison inconclusive whatever criteria 1 and 3 would show. The replay (28 agy calls) was not run: the gate already decides it. The targeted wording is not adopted.
- Protection cannot be measured from history alone, because history holds almost no real meaning losses. Showing it needs seeded meaning losses (certainty, expectation against habit, timing, referent, narrative mode) authored without sight of the candidate and confirmed `material` by two blind labelers, with #316 and #395 excluded (the candidate was tuned on them) and the 2026-11-23 checkpoint's vertex restores reported separately from agy outcomes.
- Runner context: the 2026-11-23 checkpoint on `vertex-gemini-3.8-flash` restored 1 of 45 and 3 of 39 (one run each; identical runs vary 1 to 8), against 7 of 39 in the agy pilot. Live dc5 and dc5fl review on `agy-gemini-medium`, daunyasan on `vertex-gemini-3.8-flash`; live niizumalc has no Review slot set yet.
- Side note, not verified: 36 of 14,456 translated dc5 narration lines (no speaker, source not opening with 「, 『 or （) and 1 of 9,438 in dc5fl start with a quotation mark. Some may quote speech inside narration; read them before treating it as a defect. The count misses daunyasan, whose narration speaker is 心の声.

## 3. Improve checks for referents, timing and scope

**Problem:** Better style guidance and clean mechanical QC do not establish fidelity. The later Draft trial still contained these weaknesses:

| Case | Remaining weakness |
|---|---|
| #388 | The map appears to be held by the girl rather than the elderly woman. |
| #456 | Delivery on an appointed date becomes delivery by that date. |
| #511 | The absence of women in the narrator's private life becomes having no personal life. |

- [ ] Reconfirm each interpretation against enough Japanese scene context; retain uncertainty where the source does not settle it.
- [ ] Keep these known examples as regression cases and select fresh examples with faithful controls.
- [ ] Identify whether the miss originates in Draft or survives Review, and whether the needed evidence is present in that stage's actual request.
- [ ] Test one focused intervention at a time against the unchanged pipeline. Measure faithful repairs and false changes, rather than assuming a longer checklist or more context improves accuracy.

**Success:** More source-supported corrections on fresh cases, with faithful controls preserved. Do not treat the community version as an answer key: it also broadens the meaning at #511.

**Result/evidence:** Pending. Earlier Review experiments did not establish a general benefit from longer checklists or Japanese-first interpretation.

**2026-11-23, steps 1 and 3 (trace and reconfirmation).** Working notes in `.superpowers/item3-2026-11-23/` (private). Cases are the three above plus the checkpoint's #504 and #21890, read from the 2026-11-23 checkpoint copy (`vertex-gemini-3.8-flash` on every stage).

- Stage trace: all five enter at Draft and survive Review and Fluency, which both kept them. Each stage's request held the whole 30-line chunk as targets plus 10 lines before (and 3 after where the file continued), so the lines that settle #21890 (#21892, #21896) were in every request. The misses are interpretation, not missing evidence; more context alone is unlikely to fix them.
- Two fresh blind Claude assessors (owner's choice for this session) read 30 lines of Japanese either side, with no English and a neutral multiple-choice question per case including "the scene does not settle it"; answers frozen by hash. Confirmed by both at high confidence: #456 delivery on the date (期日に, not 期日までに), #504 a guess (んじゃないだろうか), #511 no women in his private life (continues 「いない。身の回りに、女性。」), #21890 a gift (later お受け取り, 頂戴, お渡し).
- #388 is disputed (one assessor: the elderly woman; the other: not settled), and the English "an elderly woman and a girl holding a map" keeps the same attachment ambiguity, so it is dropped as an error case.
- Regression set: #456 (timing), #504 (certainty), #511 (scope), #21890 (object). Fresh cases with faithful controls and one focused intervention are next. A rough look at hedged Japanese (かも, だろう, らしい, 気がする and similar) found the hedge dropped in other lines too (for example #302 イメージ通りかも as "she's just like I imagined"), but a regex check is too noisy to serve as a QC rule.

**2026-11-23, step 4 (certainty only).** Only the certainty type is frequent enough for a fresh natural set; #456, #511 and #21890 stay as reported regression cases. Neither the base guide nor the default Draft and Review templates say anything about certainty (only re-review's "a dropped hedge", against earlier English). Gate, sample and candidate were each frozen by hash before the step that used them (`protocol.md` in the working notes).

- Fresh set: 60 accepted lines whose Japanese carries a hedge marker (だろう, かもしれない, かも, らしい, みたい, ようだ, 気がする, んじゃないか and similar) from read-only snapshots of dc5fl, dc5 and daunyasan, 48 where the English has no hedge word and 12 where it has one, none seen earlier in the session. Two fresh blind Claude assessors with 12 lines of Japanese either side: 10 joint certainty losses (8 minor in both labels, 1 material in both, 1 split), 43 joint keeps, 7 disputed. About 19% of lines whose English has no hedge word lost the hedge; several strengthen rather than drop it ("clearly", "definitely", "I was sure").
- Candidate: one sentence added to Review's system prompt (keep the speaker's degree of certainty; English that states a guess, hearsay or impression as fact has dropped meaning; rewrite with a natural hedge; a set phrase or retort is not a hedge). Replay on frozen English, `vertex-gemini-3.8-flash`, 2 repeats, 24 calls, against the unchanged Review template.
- Result: current Review repaired 0 of 20 loss outcomes; the candidate repaired 16, covering all 10 distinct losses (6 in both repeats). On the 86 control outcomes, current made 1 false change and the candidate 0; every rewrite in either arm was rated non-material by both assessors (blind to arm). Output tokens roughly tripled on these chunks (65,172 against 21,529). Pass under the frozen rule.
- This is an in-sample result, not a held-out one. The candidate and the pass thresholds were written after the 10 losses and their English had been read; the sentence's examples ("clearly", "definitely") come from that set, and its marker list mirrors the sampler, which guarantees every case has one of those markers.
- The sentence was inserted after the shared "Compare meaning..." line, so it also reaches re-review, which may never rewrite. The replay had no earlier English, so that path is untested; it could add re-review restores or invalid rewrites. The held-out candidate must move it inside the "For a line without earlier English:" sentence.
- Not adopted on this result alone. Every case had a hedge marker, so the effect on other lines (added hedges, needless rewrites) was unmeasured; step 5 below measures it.

**2026-11-23, step 5 (held-out script, owner's call: one other script instead of a full-pipeline run).** dc5fl `5fd_mzh19610205d.ks.scn`, 172 lines, none used before (same project as 2 of the 10 in-sample losses). The sentence was moved, unchanged, inside "For a line without earlier English:"; template, gates and blind pre-labels of every line were frozen by hash before any call. First Review on each line's Draft text (every line, chunks of 30 as the runner is set), plus re-review on the 19 lines Fluency or Auto-fix had changed (3 restores rebuilt). `vertex-gemini-3.8-flash`, 2 repeats, 28 calls, no fallback.

- Pre-labels: 34 hedge lines, 1 joint certainty loss, 0 added; the draft's only joint material error was L010 「んじゃお先に」 as "Well, after you."
- First Review: both arms rewrote 14 of 344 outcomes and flagged none; the same lines almost everywhere (L010 fixed in all four outcomes, a gendered child fixed in all four, style-guide tense and dash edits). Changes on lines both assessors rated clean: current 10, candidate 9. Jointly harmful rewrites: 0 and 0; no added hedge. Output tokens: the candidate used 0.76 × current's, so step 4's tripling came from hedge-dense chunks, not the sentence itself. Neither arm repaired the one hedge loss.
- Re-review: no `rewrite` answer in either arm. Restores: current 2 (only in its second repeat), candidate 0. Production's re-review restored both: #20196 (Fluency "I guess not..." for 「そうね……」) and #20335. Per call, three of the four re-review replies were bare keeps of exactly 402 output tokens (both candidate repeats and current's first); only current's second ran long (4,206 tokens) and restored. So current also missed both in one repeat, which at first pointed to run-to-run variance; step 6 overturned that (with more repeats, bare keeps came 4 of 6 times with the sentence against 1 of 6 without). The gate here only checked for extra restores, not missing ones.
- All five frozen gates pass. On first Review the moved sentence did no measurable harm on a whole held-out scene; on re-review, whether it lowers restores is unresolved. The moved placement's repair effect has not been measured: step 4's 16 of 20 used the old placement, and here the one loss (a borderline case one assessor rated faithful) was repaired in 0 of 2 outcomes. One script, one project, one runner, Judge off, AI assessors only.
- Still not adopted as a default. Before shipping it as Prompt Studio's default (an untouched-default upgrade), two small checks: rerun step 4's frozen replay with the moved template, candidate arm only (about 12 calls, against the existing current-arm replies), and a few more re-review repeats on the same 19 lines (two calls per repeat). Without them the default would ship a placement whose benefit was never measured. Trying it first on one project's Review template, or gathering a hedge-dense held-out script set, does not need them.

**2026-11-23, step 6 (the two checks, owner approved; rules frozen before any call).**

- Repair with the moved placement: step 4's frozen replay, candidate arm only, 12 calls. Repaired 14 of 20 loss outcomes (9 of 10 distinct losses; rule: at least 12), 0 false changes on 86 control outcomes (rule: at most 2); the 6 new rewrite texts were all faithful with certainty kept for two fresh blind assessors. Output tokens 1.28 × current on those chunks (the old placement's 3 × is gone). **Pass.**
- Re-review restores: 4 more repeats per arm on step 5's 19 lines, pooled to 6. Current restored the two real Fluency regressions (#20196, #20335) 9 times of 12; with the sentence, 4 of 12 (rule: at least current minus 1). With the sentence, 4 of 6 replies were bare 402-token "keep all 19" answers with no notes; current gave one. Every long reply in either arm restored both lines. No rewrite or flag answers in either arm. **Fail.**
- Decision under the frozen rule: keep the current Review template. In this sample, even inside the new-line paragraph, the sentence went with re-review rubber-stamping more often; first Review and re-review share one system prompt. Six repeats per arm show an association, not an established cause, but the rule was set beforehand and it failed.
- What could pass: render the sentence only into requests whose lines have no earlier English (first Review), so re-review prompts stay byte-identical to today. That is a small code change in how the Review request is built, not a template edit. It would need its tests and a short re-run of the first check (repairs), since re-review would be unchanged by construction. Not started; owner's call.

## 4. Measure the complete result again

**Problem:** Reference's software checks prove retrieval and safeguards, not translation-quality gains. The prior macro follow-up was Draft-only with different chunk boundaries. The main comparison covered one 299-line opening scene.

- [ ] Freeze the code revision, project setup, runner assignments, source scope and comparison criteria on copies. Keep community English out of generation requests.
- [ ] Repeat the complete 299-line script through all enabled production stages, recording fallback use, restorations, unresolved issues, runtime and usage.
- [ ] Include an unseen scene from another project to check generalization. Compare one candidate change at a time against a matched baseline.
- [ ] Review anonymous outputs against the Japanese with enough scene context; vary presentation order and score fidelity, sentence flow and character voice separately.
- [ ] Check exports in game and record remaining defects, including accepted lines that still need real editorial changes.

**Success:** A documented comparison supports a useful quality improvement without new meaning errors in the assessed sample. State sample limits; do not extrapolate one scene into a whole-game quality claim.

**Result/evidence:** Pending. Cross-project real-runner checking of the newly committed Reference behavior is also outstanding.

**2026-11-23 checkpoint:** [Translation checkpoint](2026-11-23-translation-checkpoint.md). Code `e737413c` on a copy of niizumalc, every stage on `vertex-gemini-3.8-flash`, file 3 (299 rows) and unseen file 184 (202 rows), against community v0.2 with two blind Claude assessors per scene. All mechanical gates pass; no material error in either version; fidelity near a tie; the current run reads more smoothly in the opening. Three minor slips traced to their stage: #395 (Fluency followed the base guide's stranger rule; guide fixed in `85d09559` and in the live niizumalc guide), #504 and #21890 (Draft slips Review kept; item 3 cases). #388, #456 and #511 read as before and were not flagged this round; #388 may not be a valid case. One run per scene, not a single-change comparison. Item stays open until the copy's patch is read in game.

## Existing evidence

- [Original full-script comparison](2026-11-17-niizumalc-community-comparison.md)
- [Macro and re-review follow-up](../../.superpowers/niizumalc-followup/results.md) — private local evidence.
- [Global Reference verification](2026-11-18-reference-discovery-global-verification.md)
- [Earlier Review evaluation summary](2026-11-09-review-generalization-summary.md)

For each completed item, add the implementation revision or experiment report, observed result, remaining limits and deployment status here. Keep an unsuccessful experiment unchecked and record why it was rejected.
