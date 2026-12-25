# Naturalness experiments: prompt, style guide and pipeline stages

2026-11-07. Follow-up to `2026-11-07-daunyasan-translation-review.md`. Read-only: no project prompt, guide or setting was changed. Data is a copy of the daunyasan `project.db` taken from the Windows box on 2026-11-07 (8,879 accepted, 13 drafted). Harnesses, inputs and model outputs are in the git-ignored `.superpowers/translation-eval-2026-11-07/nat/` (game text; do not publish).

## Question

Where does stiff, word-by-word English enter the pipeline, and which change to the prompt, the style guide or the stages would make the English more natural without losing meaning?

## What the project data shows

1. **Draft writes most of the shipped English.** Of the 8,892 lines, the final revision came from Draft for 7,100, Fluency 903, Auto-fix 499, Review 351 and Escalate 39. Whatever Draft writes is, for 80% of the lines, what the player reads.
2. **Literal connectives exist, but they are rare.** Counting typical calques in accepted English: ", though" at the end of a sentence 13.5 per 1,000 lines (from けど/が), "That said/Even so" 6.1, "it's not like" 5.6, "or rather" 3.7 (from というか), "somewhat/somehow" 4.3. Most come from Draft. A scene read by hand (`05_01.ks` 100–170) shows the same kind of thing: "The reason being that Ria is clearly avoiding me" (というのも), "Murmuring that, Ria starts walking" (a participle copied from Japanese clause order), "Naturally, now that I'm older, I do my best to be careful, though" (さすがに … んだが), and a register shift that is lost: Hiroto's sudden polite いえ、なんでもないです after Tomoko's menacing あ？ becomes "No, nothing at all" after "Huh?". The overall level is decent; the stiffness is local, not general.
3. **Auto-fix does not add stiffness.** Auto-fix-final lines contain "or rather" 11 times as often as Draft-final lines, but that is selection bias: comparing each Auto-fix revision with the text it replaced, "or rather" went from 18 to 13 and contractions fell no faster than length (average 148 to 118 characters). Long lines need repair and also hold more connectives.
4. **Review undoes about a fifth of Fluency.** Fluency rewrote 1,293 lines and Review restored 254 of them (another 36 restores came from other stages). Many restore notes compare English words, not meaning: #4620 "dropped 'place' and added 'here now'", #6189 "added 'right'", #2548 a comma turned into an ellipsis, #1582 "swapped the subject from 'My genitals' to 'I'". This is what the Review prompt asks for: *"restore whenever the current English lost, changed or added anything the earlier English said, even if it reads better."* Experiment 4 shows that the decisions behind these notes are mostly right anyway.

## Experiments

All calls used agy and the app's own request builders (`build_request`, `build_fluency_request`, `build_review_request`) on a scratch DB copy, with real characters, glossary, history and preview. Only the guide, the template or the model changed between variants. One call per variant per scene; results are stochastic.

### 1. Draft: guide section, intent field, model

Three 30-line scenes (one Draft chunk each): `03_01.ks` from ordinal 350 (#677–#706, including #690), `05_01.ks` from 131 (#1821–#1850), `11_01.ks` from 150. Variants:

- **A / A2:** current template and guide, run twice to measure sampling noise.
- **B:** guide plus a "Natural English" section: calque alternatives for というか, けど/が, さすがに, というのも, どこか; no participle openers; follow register shifts; keep wording literal when a later joke needs it; two stiff-to-natural examples taken from outside the test scenes. The text is `nat/natural_section.md`.
- **C:** B plus an `intent` field the model writes before each line's text.
- **D:** current prompt on `gemini-4-argon-medium`.
- **E:** B on `gemini-4-argon-medium`.

The third scene was refused by agy's prompt filter (0 tokens) for A, A2 and D on two attempts, while B, C and E passed: the longer guide changed the filter's whole-prompt verdict. That scene was left out of the comparison. A blind sonnet judge (bilingual-editor brief; candidates anonymised and shuffled per line) picked best and worst per line and marked meaning errors on the other 60 lines:

| Variant | Best | Worst | Errors | Net |
| --- | ---: | ---: | ---: | ---: |
| A (baseline) | 17 | 13 | 3 | +4 |
| A2 (baseline again) | 22 | 8 | 2 | +14 |
| B (guide section) | 25 | 7 | 5 | +18 |
| C (section + intent) | 21 | 6 | 2 | +15 |
| D (Gemini 4) | 17 | 9 | 3 | +8 |
| E (Gemini 4 + section) | 21 | 2 | 1 | +19 |

**The two identical baseline runs differ by 10 points, as much as any variant differs from them.** Only 8 of 30 and 3 of 30 lines were word-for-word the same between A and A2. Nothing here shows that the guide section, the intent field or the model improves naturalness. E had the fewest worst picks and errors and returned in about half the time (24–37 s against 38–55 s, little or no thinking). Not pursued: the server runs Gemini 3.8 for now (owner, 2026-11-07). C cost about 1.5–2× the output tokens.

The judge's notes match point 2 above: the stiffest candidates calque じつは ("To tell you the truth, I actually…"), 仮にも ("what's supposed to be an eatery") and ことがある ("there are times when"), or add "too"/"definitely" for だって/よ. Real meaning slips were rare and were spread over every variant (1845 dropping "true or not" breaks 1846's retort, 1828 the wrong referent for せっかく).

This agrees with the literature: an instruction to write fluent target-language style inside the translation prompt did not reliably reduce translationese for GPT-4 and sometimes increased it, while a separate polish step did (Li et al., *Lost in Literalism*, ACL 2025, https://aclanthology.org/2025.acl-long.630).

### 2. Fluency, English-only against source-aware

The current Fluency template (F0) and a source-aware variant (F1: same user template, each line also carrying its Japanese, a system prompt asking for natural English and to use the Japanese only to keep meaning) ran on the accepted English of the same scenes. On already-accepted lines both changed little: F0 rewrote 8 of 90 and F1 5 of 60 (F1 timed out on the third scene). Almost all were small touches ("then" to "back then"); neither touched "Or rather" in #6114 or "Naturally, … though" in #1842 in a way Review accepted. Both made one bad edit (F0 changed Tomoko's "Ria-chan" to "Ria-nyan" against 莉愛ちゃん; F1 turned バイト into "work there").

### 3. Review restore rule

The current rule (R0) was compared with a meaning-based one (R1, in `nat/run_polish.py`): judge by the Japanese, restore what the Japanese says or clearly implies (fact, who does what, yes/no, a hedge or emphasis, a name, attitude or register), keep rewording, reordering, idiom and dropped words the Japanese does not carry. On the 15 new Fluency rewrites the two rules agreed on every line. Then 30 historical Fluency rewrites that Review had restored were reviewed again under both rules (5 replies missing):

- Both restore: 12. Both keep: 3. R0 restores and R1 keeps: 9.
- Of those 9, four keeps look right (#1582, #1783 "what liking someone 'romantically' feels like", #4259, and #191, where Fluency had moved narration to the guide's present tense and R0 restored the past). One is wrong: #6663, where Fluency turned 「これはそういうのとは別のキスだ」 into "No, that kiss wasn't like that" and R1 let it through. The other four are debatable (#3403 softens 性器 to "down there"; #5004 drops "beginning to"; #6046 "turning us down" for 即答; #7919 drops a question mark).
- R1 also restored #5944, where Fluency undid deliberate baby talk, citing register.

So the current rule throws away real naturalness gains, and a meaning-based rule rescues some of them but lets a real meaning change through. Both rule texts are model judgments on 25 lines; none of this is a bilingual human verdict.

### 4. Restore rule at scale

A middle rule (R2, `MID_RULE` in `nat/run_polish.py`) is R1 plus the cases R1 missed: who or what is meant (this or that, he or she), when something happens, an address form, a character's deliberate way of speaking, and an explicit word the style guide says not to soften. A tense the style guide requires counts as a keep. All 234 lines whose Fluency rewrite Review restored, and which still hold the restored text, were reviewed again under R0 and R2 in chunks of up to 12 lines from one file (78 calls; 4 empty, 26 entries missing after one retry). 221 lines got both verdicts: both restore 94, both keep 36, **R0 restores and R2 keeps 83**, R0 keeps and R2 restores 3, the rest differ by a flag.

A blind sonnet judge (bilingual-editor brief, the two English versions shuffled, two lines before and one after as context) picked the version to ship for the 86 restore/keep disagreements. For the 83 lines R2 would keep:

| Judge's verdict | Lines |
| --- | ---: |
| Fluency version clearly better | 9 |
| Equal, slight preference for Fluency | 28 |
| Equal, slight preference for the earlier English | 17 |
| Earlier English clearly better, no error named | 7 |
| **Fluency version has a meaning error** | **22** |

The 22 errors are mostly the kind the R0 notes name in English words: dropped hedges (ようだ, みたいだ), dropped modifiers (耳, 恋愛, 隣人, ちなみに turned into "Meanwhile"), flattened tense (始めていた, 偉大だった), softened explicit terms, added attitude ("as you want", "I can't believe"). **R2 would buy 9 clear improvements, out of 234 restores, at the price of 22 meaning errors.** The current rule's notes read like word diffs, but its decisions are mostly right, because English-only Fluency often loses something the Japanese carries. The earlier sample of 30, where only one of nine flips was a clear error, was misleadingly small. The judge reads hedges and modifiers strictly; a human may forgive some of the 22, but would need to forgive most of them for R2 to win.

### 5. Targeted Draft test: does the guide section change the calques?

Experiment 1 judged whole scenes, where the target constructions are rare. This test picked six 30-line windows (non-H scripts, outside the earlier scenes and the section's examples) dense in calque-prone constructions (`nat/targets.py`: というか, sentence-final けど/が, さすがに, というのも, じつは, 仮にも, ことがある), and drafted each three times with the current guide (A) and with the "Natural English" section (B): 36 calls, one window lost to the prompt filter. In the accepted English for the whole game, these constructions come out as the listed calque often: というか as "or rather" 36 of 156, a final けど/が as ", though" 57 of 249, 仮にも 4 of 6.

**The section changes Draft's behaviour, consistently.** Calques at the 36 target spots, per run: A 8, 14, 8 (30 of 108); B 3, 6, 4 (13 of 108). The ranges do not overlap. Per construction: というか 15/36 to 3/36, けど/が 11/45 to 8/45, 仮にも 4/6 to 2/6.

**But the result is not better English.** A blind sonnet judge on the 31 target lines (six candidates each, shuffled) gave A 29 best, 14 worst, 5 errors and B 27 best, 19 worst, 5 errors. The B lines it rejected show why: the section taught the model to avoid the listed calques, not to write the right English, so it swapped one stiff phrase for another or for a wrong one:

- というか as a self-correction ("a shopkeeper's―or rather, an adult's face") is fine as "or rather"; the judge chose such lines as best. B replaced it with "More than that" (#5208, a different meaning) or "Either way" (#1917).
- The suggested "obviously" for さすがに turned a hedge into certainty (#3814 さすがに釣り合わないかもな became "we obviously won't look like a match"); "definitely" did the same in #5214.
- A final けど rewritten to avoid ", though" garbled #4942 ("Not that I won't still cherish you").

So the style guide is a strong lever: Draft follows it closely, and the calque rate halves. What matters is what the guide says. A list of banned phrases with stock replacements moves the stiffness around. A useful section would describe the function of each construction and the English for that function, and would protect hedges: というか correcting a word ("A, or rather B") keeps "or rather" or a dash; というか softening a sentence's end (どれでもいいというか) becomes "I guess" or a trailing "..."; さすがに means "really", "as you'd expect" or "even I", and never turns a かも into certainty. That would need its own run of this test before going into the guide.

**A second, function-based section (F) did not help either.** `nat/natural_section_v2.md` replaces the banned-phrase list with the job of each construction (というか correcting a word keeps "or rather", softening an ending becomes "I guess" or "...", さすがに is "really", "by now" or "even I", a trailing けど is "but" or "..."), adds a rule that hedges keep their strength, and uses made-up examples. Three runs on the same windows: calques 7, 14, 9 (30 of 108, the same as A, as intended, since F allows "or rather" for corrections). A blind sonnet judge comparing A's three runs with F's three on the 31 target lines: A 38 best, 18 worst, 5 errors; F 35 best, 25 worst, 6 errors. Per run, worst picks were A 8, 5, 5 and F 11, 6, 8. The judge's notes name phrasings F's list itself suggested: "as you'd expect" for さすがに reads stiff, "or rather" with nothing before it reads stiff, and F's lines more often pad a clause with intensity the source lacks ("at all", "even I").

Both sections changed Draft's English and neither made it better than the current guide at the very constructions they target. The current guide's general instruction ("write idiomatic, readable English rather than following Japanese word order...") already gets Gemini 3.8 to roughly where a rule list can, and a rule list makes the model apply rules, which produces stiffness of its own.

### 6. Source-aware Fluency on fresh drafts

Experiment 2 ran Fluency on accepted lines, which had already been polished. This one ran it on fresh Draft output: the baseline drafts from experiments 1 and 5 (seven 30-line chunks, 210 lines; `nat/run_fresh_fluency.py`). Each chunk went through the production Fluency template (F0, English only) and the source-aware one (F1, from experiment 2: each line carries its Japanese, and the system prompt asks for natural English, uses the Japanese only to keep the meaning, and says to keep most lines). The rewrites then went through the current Review with the draft as the earlier English, so a restore means Review rejected the edit.

| | Rewrites | Review kept | Review restored |
| --- | ---: | ---: | ---: |
| F0, English only | 59 | 47 | 12 |
| F1, source-aware | 31 | 18 | 12 (1 flagged) |

A blind sonnet judge compared each surviving rewrite with its draft (65 pairs, shuffled):

| Surviving rewrites | Rewrite clearly better | Draft clearly better | Equal | Rewrite has a meaning error |
| --- | ---: | ---: | ---: | ---: |
| F0 (47) | 11 | 4 | 32 | 2 |
| F1 (18) | 11 | 0 | 7 | 0 |

F1 also fixed two errors the judge found in the draft, and F0 one. **Both versions make the same number of clear improvements (11 in 210 lines, about 5%), but F1 does it with no losses, no new errors and far less churn.** F0's other 36 survivors are 32 sideways edits and 4 worse lines, two with a meaning error (今さらながら inverted as "too late to regret", 改めて dropped). The F1 lines Review restored were not judged, so whether Review threw away good source-aware edits is unknown; restoring 12 of 31 is a high rate and worth a look. One run per variant, one judge: the counts are small.

**Checks (same day).** Four more chunks were drafted (`04_01.ks`, `06_01.ks`, `12_01.ks`, `14_01.ks` from ordinal 100), and both Fluency versions ran a second time on all eleven chunks (330 lines per run). Every rewrite, kept or restored, was blind-judged against its draft by three sonnet judges splitting 138 unique pairs (identical rewrites judged once; earlier verdicts reused). Totals over both runs:

| | Rewrites | Kept by Review: better / worse / error / equal | Restored by Review: better / worse / error / equal |
| --- | ---: | --- | --- |
| F0, English only | 157 | 21 / 6 / 3 / 86 | 7 / 9 / 10 / 15 |
| F1, source-aware | 96 | 20 / 0 / 1 / 51 | 6 / 6 / 1 / 11 |

Per run, the shipped clear improvements were F0 12 and 9, F1 10 and 10; shipped worse or wrong lines F0 5 and 4, F1 0 and 1. F1's shipped rewrites also fixed two draft errors. The result of the first run holds: the same gain, about 3% of lines clearly better, with F1 shipping one bad line in 660 against F0's nine.

The 23 F1 rewrites Review restored, plus one it flagged, are mixed: 6 were better than the draft and lost, 7 were worse or wrong and rightly undone, 11 sideways. Review is not wasting source-aware edits on a scale that changes the picture, and it still catches F1's mistakes, so it should stay on behind a source-aware Fluency.

## Recommendations

In order of expected value per effort. None is ready to ship as a default on this evidence.

1. **Do not add a naturalness section to the style guide or the Draft prompt.** Experiment 5 tested two (a banned-phrase list and a function-based one) with three runs each on lines chosen for the constructions they target. Draft follows the guide closely, but neither section made English a blind judge preferred to the current guide; both added worst picks. A future attempt should be measured with the targeted test (`nat/run_targeted.py` and a blind check), not the whole-scene one. Examples taken from the owner's own corrections, if any accumulate, are the untested candidate.
2. **Keep the Review restore rule as it is.** Tested at scale (experiment 4), relaxing it gains about 4% of restored lines and lets through more than twice as many meaning errors. The problem it catches is real: English-only Fluency drops hedges, modifiers and tense the Japanese carries.
3. **Let Fluency see the Japanese: the most promising change found.** On fresh drafts, over two runs on eleven chunks (experiment 6 and its checks), the source-aware version shipped as many clear improvements as the current one (20 against 21 in 660 lines) with one bad line against nine and far fewer sideways edits. Its rewrites that Review restored were mixed, so Review stays on behind it. It is a code change, not only a template change: `build_fluency_request` deliberately sends English only, and AGENTS.md describes Fluency as unable to see meaning. The gain is modest, about 3% of lines; the larger benefit is removing the harm the current Fluency does.
4. **Targeted cleanups, separate from naturalness:** the substring glossary false positives (#3678, #2065) and the fix–restore loop on 叔母さん, both from the earlier review.

## Method limits

- One judge (Claude Sonnet, a different model family from the Gemini runners), not a human; candidates were blinded, and only two scenes were judged. One call per variant. Adult scenes and the prompt filter limit which scenes can be compared.
- Accepted lines have already passed Fluency and Review once, so experiment 2 understates what Fluency does on fresh drafts.
- Experiment 3 replays historical lines through today's templates; the historical restore was one stochastic decision and the replay is another.

## Files (private, git-ignored)

`.superpowers/translation-eval-2026-11-07/`: `db/` (the DB copy), `nat/run_draft.py` (Draft variants), `nat/natural_section.md`, `nat/metrics.py`, `nat/run_polish.py` (Fluency F0/F1 and Review R0/R1 rules), `nat/run_restores.py` (30 historical restores, R0/R1), `nat/run_all_restores.py` (all 234, R0/R2; results `nat/all-restores.jsonl`, `nat/all-restores-fluency.json`), `nat/*-results.jsonl`, `nat/judge_key.json` and `nat/judge1.json` (Draft judge), `nat/restore_key.json` and `nat/restore_judge.json` (restore judge; compact `[ship, equal, label with an error]` per line), `nat/targets.py`, `nat/run_targeted.py`, `nat/natural_section_v2.md`, `nat/targeted-results.jsonl` and the targeted judge files `nat/targeted_key*.json`, `nat/targeted_judge*.json`, `nat/run_fresh_fluency.py`, `nat/fresh-fluency.jsonl`, `nat/fresh_key.json` and `nat/fresh_judge.json`, `nat/fresh-fluency-n.jsonl`, `nat/fresh-fluency-run2.jsonl`, `nat/fresh_all_items.json`, `nat/fresh2_key.json` and `nat/fresh2_judge_*.json`. Run the scripts from `backend/` with its virtualenv; each makes agy calls.
