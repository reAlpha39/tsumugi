# Tsumugi against an official English release (DRACU-RIOT! trial scenes): results

Date: 2026-11-25. Protocol: `docs/2026-11-25-dracuriot-official-benchmark-protocol.md` (sample frozen before any Tsumugi output existed).

**Reading.** Each judge, scored by the protocol's pre-set rule, gives "competitive". But the owner's own blind read prefers the official English 4 to 1.
- **Meaning:** Tsumugi is at least as faithful as the official localization.
- **Readability:** the official version reads better to the owner. Tsumugi keeps Japanese sentence shape and words that English does not need.
- **Judges:** Codex matched the owner's picks and Claude did not. Claude Opus is not a reliable stand-in for the owner on English quality. See the two follow-ups.

## What ran

- **Tsumugi arm:** the owner ran the live `dracuriot` project the normal way.
  - **Runners:** Draft `gemini-3.8-flash-medium`; Review, Fluency and Auto-fix `vertex-gemini-3.8-flash`; Escalate and Judge `gemini-4-hydrogen-medium`; Reference `gemini-4-argon-medium`; Fallback `vertex-deepseek-4.1-flash`.
  - **Reference:** a Scan (job 3) left a 6,589-character style guide, 69 characters and 9 glossary entries. 25 character proposals were accepted and 1 was flagged; 9 glossary proposals were accepted and 191 declined.
  - **Pipeline:** jobs 4 and 5 were stopped, and job 6 finished.
  - **End state:** 4,147 of 4,148 lines accepted, 1 drafted. Of the 900 sampled lines, 899 were accepted, 1 was still in Triage, and every line had a translation.
- **Official arm:** the English stored beside the Japanese in each scene file of the Steam build, read from `data.xp3`.
  - `patch.xp3` was decrypted and checked: it holds no scene file (two images and four small text files), so it overrides none of these scenes.
  - The full-game archives (`upgrade*.xp3`) were not checked for revised copies of these scenes.
- **Contamination check:** 44 of 900 sampled lines (4.9%) are near-identical (ratio ≥ 0.9), under the 5% flag. 31 of the 44 are under 25 characters, such as short reactions.
- **Assessment:** 12 fresh blind Claude Opus agents. No chunk was skipped. The arm map stayed sealed until every file was in.

## Gate 1: meaning (source visible)

| | Tsumugi | Official |
|---|---|---|
| Material errors both assessors named | **0** | **25** |
| Named by one assessor only | 0 | 12 |

**Tsumugi is not worse on meaning** (pre-set rule: Tsumugi ≤ official + 3).

Many of the official version's counted "errors" are deliberate localization:
- "Breakfast" for 夕食, for vampires who wake at dusk;
- a pun on 守備範囲 turned into "defend myself … from your stripteasing";
- "pigs" standing in for the police jargon マル暴.

Others are plain slips or rewrites that change what is said:
- #1240, 真剣に考えてる自分がバカらしく思えてきた as "I'm starting to wonder what's going to happen to me";
- #2406, a hedged "there's talk that" made into a statement;
- #4011, "a warning shot" for a shot that freezes Kanewaki;
- #4012, the dealer's continued firing left out.

Assessors were told that an adaptation keeping what the reader understands is not an error, so some of these 25 are disputable. Tsumugi had no error that both assessors named, and none that either named alone, in 900 lines.

## Gate 2: English quality (source hidden)

| | Value |
|---|---|
| Mean chunk score `s` (positive favours Tsumugi) | **+0.82** |
| Tsumugi wins / official wins / ties | **28 / 0 / 2** |
| Official share of decisive chunks | 0% |
| Exact sign test, two-sided | p < 0.0001 |
| Judges' agreement | same direction in 19 chunks, one scored 0 in 9, both 0 in 1, opposite in 1 |

**Where the judges faulted the official text:**
- stiff calques: "Best regards from now on" twice, for よろしくお願いします; "My companion sitting in front of me is overly excited"; "Special prize special prize";
- slips: "Copy that, Team Alpha?" used as a question; tense slips; a confusing "warning shot" narration;
- jokes that don't land in English.

**Where they credited it:** clear adaptations such as "pigs", and fault-finding in Tsumugi's lines. Tsumugi's faults included "I, Mutsura Yuuto" in narration, the opaque "marubou", a literal "tuna woman" in one chunk, and an over-explained closing line.

## Follow-up: two non-Claude judges (run by the owner, same day)

**What the judges got:** the owner gave the same 30 chunks to Codex (GPT) and to Gemini, in a fresh random order with fresh A/B labels: `.superpowers/dracuriot-blind/blind-read.md`, git-ignored, with its key in `SEAL-do-not-share.json`. The brief was the same source-hidden question. After each score, the judge guessed which version was machine translation.

| Judge | Tsumugi wins / official wins / ties | Mean `s` (positive favours Tsumugi) | Its MT guess named Tsumugi / named official / unsure |
|---|---|---|---|
| Claude Opus (Gate 2 above) | 28 / 0 / 2 | +0.82 | not asked |
| Codex (GPT) | 13 / 9 / 8 | +0.13, sign test p = 0.52 | 10 / 10 / 10 |
| Gemini | 25 / 4 / 1 | +0.97 | **30 / 0 / 0** |

- **Gemini is not independent.**
  - It saw only the text, run through an outside agent. Even so, it named Tsumugi's version as the machine translation in all 30 chunks, which Codex could not do. In the 29 chunks where it picked a side, it preferred the version it had named as MT in 25.
  - Tsumugi's drafts come from Gemini models, so this is a judge recognising its own family's prose. Such judges tend to favour it (Panickssery et al., 2024, "LLM Evaluators Recognize and Favor Their Own Generations").
  - Its score is kept but weighted lowest, because quality and familiarity cannot be told apart here.
- **Codex is the only judge that could not tell the versions apart.** Its MT guesses were at chance. It found the two versions about even.
- **How far the judges agree:** Codex and Claude point the same way in 13 of the 21 chunks where both scored, Codex and Gemini in 15 of 21, Claude and Gemini in 24 of 27.

## Follow-up: the owner's blind read (chunks 1–5 of the blind file)

The owner read the first five chunks of `blind-read.md` blind and picked one version in each.

| Blind chunk | Owner | Codex | Gemini | Claude |
|---|---|---|---|---|
| 1 | official | official | official | Tsumugi |
| 2 | official | tie | Tsumugi | Tsumugi |
| 3 | official | official | tie | Tsumugi |
| 4 | official | official | official | tie |
| 5 | Tsumugi | tie | Tsumugi | tie |

- **Result:** the owner preferred the official version 4 to 1. That is not statistically significant on five chunks (sign test p = 0.375), but it is clear in direction.
- **Codex** never disagreed with the owner (3 agreements, 2 ties).
- **Claude** never agreed with the owner (3 picks of Tsumugi, 2 ties).

**What the owner noticed, on chunk 1:** the official version is easier to read. The reasons, with examples from that chunk:
- **Japanese sentence shape:** Tsumugi keeps Japanese list structure as English fragments, e.g. the narration line "That for a human to become a vampire, they have to…".
- **Unneeded words:** "first" twice, and the listener's name used as a stand-in for "you". In 六連君の知識を確認させてくれる？ the name means "you"; the official says "what you know", Tsumugi says "what you already know first, Mutsura-kun?".
- **Wordier phrasing:** "Especially seawater, which is pretty dangerous" against "Seawater is especially bad."

The same official chunk also carries a meaning error that both assessors named (#2477, the speaker's plan misattributed). So the official version buys readability by rewriting freely.

## Follow-up: a stronger Gemini model as writer (2026-11-26)

**1. Diagnostic, not blind.** All four stages ran on `gemini-4-hydrogen-medium` (local agy) on the 5 chunks the owner had already read (19, 23, 28, 8, 15).
- Narration lines starting "That…" fell from 9 to 5 (official: 7).
- "first" went from 4 to 5 (official: 1). Honorifics stayed at 17 (official: 12).
- Words per line went from 11.43 to 11.21 (official: 10.51).
- #2479 still kept "Mutsura-kun".
- Hydrogen's Review left "this offshore city" where live Review had corrected it to "Aqua Eden".

**2. Blind, on unseen chunks** (1, 11, 18, 24, 27, one per scene). Hydrogen ran Draft only; `gemini-3.8-flash-medium` ran Review, Fluency and re-review. The output was read against the official English.
- **The owner preferred the official version 4 to 1**, the same as against the current pipeline.
- **Codex preferred hydrogen 4 to 1.** It agreed with the owner on only 2 of 5 chunks.
- **The counts agree with the owner:** hydrogen-Draft output runs 12.49 words per line, against the current pipeline's 12.22 and the official 10.54. Later stages barely changed it: Review altered 3 lines, Fluency 17, re-review 2.

**Reading.**
- A larger Gemini model does not make the English more economical; it is slightly wordier.
- Over 10 blind chunks the owner preferred the official English in 8, against two different Tsumugi setups.
- No AI judge tracks the owner's taste reliably. Codex matched the owner in the first read and not in the second.
- The owner's own read is the only valid style gate on this question.

## Follow-up: worked examples in the style guide (2026-11-26)

**What changed, on a scratch copy only.** Two edits to the style guide, approved by the owner:
- **The address rule** became direct: "When a character uses the listener's name or title in place of 'you', write 'you' and drop the name and its honorific. Keep the name when someone calls out to a person or when it carries feeling." The existing guidance on which name form to keep, and "never add a name", stays.
- **Eight example pairs** were appended, each Japanese with its official English. They come from DRACU-RIOT! trial lines outside every benchmark chunk and its context, and each was checked to keep the meaning. Patterns: name to "you" (2), a list made into one sentence (1), crisp narration (3, one of them keeping its hedge), no literal "That" (1), まず not rendered as "first" (1).

**How it ran.** The current pipeline (Draft, Review, Fluency, re-review), every stage on `gemini-3.8-flash-medium` (local agy), on 5 chunks the owner had not read: 7, 13, 20, 21 and 30, one per scene. The output was read blind against the official English.

**Results:**
- **The owner preferred the examples version in 3 of 5 chunks**, the official in 2. Both earlier setups lost 1 to 4.
- **Counts:** words per line went from 11.09 in live Tsumugi to 10.91 (official 10.17). Narration lines starting "That…" went from 2 to 1. Honorifics stayed at 11.
- **Caveat:** these are different chunks from the earlier reads, and chunk difficulty varies. A paired read on the same chunks is the clean test.

**Paired read (the clean test).** Benchmark chunks 2, 14, 17, 22 and 26, none read before by the owner.
- **The two versions:** the examples guide against a control with the unchanged guide, both on `gemini-3.8-flash-medium` (local agy) for every stage, so the guide is the only difference. A side-by-side CSV was given as well.
- **Result:** the owner picked the examples version 3 times and the control 2 times, every preference "a bit" or "almost no difference".
- **One pick was a meaning error, not style.** Chunk 26 was decided by Nicola's gender. The control called Nicola "she"; the examples run and the official text say "he". On style alone it was 2–2.
- **Conclusion:** the examples make no difference the owner can reliably see.

**A data fault behind the gender slip.** dracuriot has two character records for Nicola: `ニコラ・ケフェウス` (Nicola Cepheus, male) and a separate `ニコラ` with no gender. Lines tagged `ニコラ` resolve to the genderless record, so the model guesses the pronoun. Folding `ニコラ` into the full record as an alias, or setting its gender, fixes it. Other short-name duplicates may do the same.

## Follow-up: a non-Gemini Draft writer (2026-11-26)

**What was tested:** Draft on `deepseek-4-1-1017` (the OpenRouter preset, reasoning high; not `vertex-deepseek-4.1-flash`, so the result applies to that preset only) against a control Draft on `gemini-3.8-flash-medium`. Review, Fluency and re-review ran on `gemini-3.8-flash-medium` in both arms, from one read-only snapshot of dracuriot, so the Draft writer was the only difference.

**Round 1, paired blind read by the owner.** Benchmark chunks 5, 10, 16, 25 and 29, none read before; md and side-by-side CSV.
- **Result:** DeepSeek 4, control 1. Three of the four DeepSeek picks were "lean" or "a bit"; chunk 1's was "some of the lines are compacted".
- **Position caveat:** the owner picked A in 4 of 5 chunks, and DeepSeek sat in A in 3 of them (A/B was drawn at random, not balanced). A reader who always picked A would have scored 3–2 for DeepSeek. Only chunk 1 is a pick against position. So this is a weak positive.
- **Counts show no economy change:** words per line 11.49 against 11.53 (official 9.70); "That…" starts 4 against 4 (official 3); honorifics 6 against 6 (official 3). It does not close the measured gap to the official English.
- **A concrete register difference:** in chunk 4 (benchmark 16), casual おはよう/おはよー became "Morning." in DeepSeek's Draft and "Good morning." in the control; おはようございます became "Good morning." in both. DeepSeek's split matches the official script.
- **The owner's reasons point at two readability cues:** tighter lines (chunk 1) and plain vocabulary. On #1291 (嫌味ったらしい; official "unpleasant") they preferred the control's "sarcastic" over DeepSeek's "snide", because it is the more familiar word. Both are faithful.
- **The Gemini stages changed DeepSeek's drafts more:** 38 of 150 lines changed between Draft and final, against 18 of 150 in the control. So the arm tested is a DeepSeek Draft partly pulled back towards Gemini phrasing. The three largest changes checked against the Japanese were all corrections: #3843 kept the source's "??", #3866 fixed あい・さー ("He-ey~" to "Aye-aye, sir~"), and #2164 restored the smile in 笑顔の可愛いらしい that DeepSeek's draft dropped.

**Round 2, replication with the official English as a third version.** The same harness on the last unread benchmark chunks, 3, 4, 6, 9 and 12 (three prologue files: chunks 3 and 4 share one, 6 and 9 another). The owner and GPT each ranked the three versions per chunk; slots were rotated, so each version sat in A, B and C.

| Blind chunk (benchmark) | Owner | GPT |
|---|---|---|
| 1 (6) | official > Gemini = DeepSeek | official > Gemini = DeepSeek (guessed the official as human) |
| 2 (12) | no pick: "A, B, C differ per line" | DeepSeek > Gemini = official |
| 3 (3) | DeepSeek, "maybe"; lines almost the same | DeepSeek > official = Gemini (guessed the official as human) |
| 4 (4) | Gemini first; the official better in some lines | Gemini > DeepSeek > official |
| 5 (9) | Gemini, leaning, over DeepSeek | Gemini = DeepSeek > official |

- **DeepSeek against Gemini did not replicate:** the owner 1–2 (one tie, one no pick); GPT 2–1 (two ties). Across both rounds the owner's read is DeepSeek 5, Gemini 3, with 2 ties or no pick. That difference is too small and too inconsistent to act on.
- **The official English led less on these chunks:** the owner put it first in 1 of 4 picks, against 8 of 10 in the two earlier reads. These are action and narration scenes from the prologue, where the official text is also long: 11.2 words per line, against 12.14 for Gemini and 11.83 for DeepSeek. In round 1's chunks it was 9.70.
- **GPT agreed with the owner this round:** the same first pick in chunks 1, 3 and 4, and compatible in 5. It ranked the official last or tied last in 4 chunks, and named it correctly both times it guessed.
- **The owner's comment matters:** within a chunk, each version wins different lines. No writer is better line after line.
- **The Gemini stages again changed DeepSeek's drafts more:** 33 of 150 lines against 22 of 150.

**Decision:** no Draft runner change. Neither the Draft writer, a stronger Gemini model, prompt sentences nor style-guide examples produced a difference the owner sees consistently.

## Follow-up: a register and length rule in the style guide (2026-11-26, stopped at its gate)

**What was tested:** the owner's own cues from the DeepSeek reads (tight lines, familiar words), written as a "Word choice and length" section in dracuriot's style guide, placed before "Narration":
- **Register:** match the Japanese register in word choice. An everyday Japanese word gets an everyday English word; a rare, literary or old-fashioned English word only where the Japanese is itself rare, literary or old-fashioned, or where the character's speaking style calls for it.
- **Length:** keep each line about as long as the Japanese ("Morning." for casual おはよう, "Good morning." for おはようございます). Add no words, softeners or explanations the Japanese doesn't have; long lines stay long where the Japanese is long.

**How:** a paired run on scratch copies of the post-pipeline snapshot. `gemini-3.8-flash-medium` (local agy) ran Draft, Review, Fluency and re-review in both arms; the guide was the only difference.
- **Chunks:** 5 freshly drawn dialogue-heavy chunks (seed 20261212, one per file, at least 70% speaker lines, none from the benchmark set; `chunks.json` sha256 `11a2b333…`). On these the official English runs 10.01 words per line and live Tsumugi about 11.5.
- **Pre-set gate:**
  - the rule arm at least 0.5 words per line shorter;
  - a meaning read of every line the rule shortened by 3 or more words;
  - at most 2 missing lines.
- **The owner's read** only if the gate passed.

**Result: failed the length gate.**
- **Words per line:** 11.52 against 11.59 in the control (Draft alone: 11.46 against 11.60). The gate needed a drop of 0.5; the gap to the official text is about 1.5.
- **No direction:** the rule arm was 3 or more words shorter on 9 lines and 3 or more words longer on 8, and two of the five chunks came out longer. 32 of 150 final lines were identical.
- **The 9 shortened lines kept their meaning** and read tighter ("Plus, I'm being kicked off the island…", "That laugh was totally forced, wasn't it?"). So the rule does nudge individual lines, but not the overall length.
- **Nothing is missing:** 0 missing lines in either arm, from 40 of 40 calls.

**Decision:** no style-guide change; no owner read. This is the third instruction-level attempt at economy on Gemini to show no measurable effect, after the Fluency paragraph and the examples guide. Gemini's line length behaves as a property of the model, not of the prompt.

**Afterwards, at the owner's request (2026-11-26/27):** the rule guide ran on all 30 benchmark chunks and was read against the official English in a new 30-chunk blind file. Setup: Gemini on every stage, 118 of 118 calls, 0 missing lines; A/B balanced 15/15; same judge prompt as the original file; private, in `.superpowers/dracuriot-blind-rule/`.
- **GPT:** Tsumugi 10, official 11, 9 ties, mean 0.00. Codex on the original file (live output, same chunks and prompt) gave 13–9 with 8 ties, mean +0.13. These are different GPT harnesses and the difference is within noise, so this is not a change.
  - **MT guesses:** GPT named a version as machine translation in 19 chunks and was right in 12.
- **The owner, blind chunks 1–5 (benchmark 23, 18, 28, 13, 8):** official 3, Tsumugi 2. The owner had read all five chunks in earlier files, so the official side was familiar.
  - On the three chunks read before against live output: 23 and 28 went to the official both times; 8 moved from the official to Tsumugi.
- **A real meaning error the owner caught, caused by re-review.** #1068 あの噛みついた時か (the official has "Was it that time when I bit that woman's hand?"):
  - Draft wrote "Was that when I bit into him?";
  - Fluency corrected it to "Was that when I bit her?";
  - re-review restored Draft's "him".
- **Re-review restores cost readability in this run:**
  - **Scale:** it restored 33 of 127 Fluency rewrites. Most restores put back stiffer wording: "feeling pleasure" over "enjoying it", "Looking forward to getting along" over "Looking forward to having you here", "I don't have the confidence" over "I really don't think I can".
  - **What GPT cited:** in three chunks it named a restored line as a reason the official read better (blind chunks 11, 20 and 26, benchmark 27, 29 and 16):
    - #3570 "To be treated as a slut even by Miu", where Fluency had "To have even Miu call her a slut";
    - #3856 "play at youth", where Fluency had "play out your youth";
    - #2165 "having a large chest is a big bonus", where Fluency had "her big chest is definitely a bonus".
  - **Fits the earlier finding:** on 2026-11-23, 35 of 36 historical restores were judged needless (`docs/2026-11-18-translation-quality-followups.md`, item 2).
- **The owner's blind read of the 33 restored lines (2026-11-27):** Fluency's rewrite against the restored English, A/B balanced 17/16, with two lines of English context; private, in `.superpowers/restore-blind/`.
  - **Result:** the owner preferred Fluency's version on 26, the restored version on 6 (#184, #1031, #1034, #1694, #1769, #1771), and called 1 the same (#828). There was no position lean: 18 of 32 picks were A.
  - **Meaning, checked against the Japanese by Claude before the read and frozen:**
    - **Fluency's version is more faithful on 3 lines:** #1068, material (the bitten person is a woman); #2018 (寮長 is dorm leader, not "headmaster"); and #184 (the restore drops ヘタレ).
    - **The restored version keeps a minor nuance on 5 lines:**
      - #1415, the polite 下さい;
      - #1694, where Fluency adds a "but";
      - #2664 and #2672, where Fluency softens 感じる to "enjoy";
      - #3856, where Fluency loses ごっこ.
    - **The other 25 are equal in meaning.**
  - **Reading:** on this run, re-review's restores undid English the owner prefers on 26 of 33 lines. Meaning-wise they guarded only minor nuances (5 lines) and kept 3 errors, 1 of them material.
  - **The owner's taste and the guide conflict on two lines:** on #2664 and #2672 the owner preferred Fluency's "enjoy" for 感じる, which the guide's "do not soften" rule protects. That nuance can't be seen from the English alone.
  - **The catch:** the 2026-11-24 safety set holds 20 real losses that re-review must still restore. Earlier attempts to loosen the rule restored fewer of them.
  - **Limits:** one run, with re-review on agy rather than live's Vertex runner. It agrees with the 2026-11-23 finding (35 of 36 restores needless).
- **Follow-up test, re-review "repair, don't revert" (2026-11-27, failed, stopped):**
  - **What was tested:** the two re-review lines of the Review template replaced. The new wording: keep Fluency's wording wherever it is faithful; if it lost, changed or added anything the Japanese says, answer rewrite with only that part repaired; restore only when the current English is too far off.
  - **Control:** the live rule.
  - **Gates:** frozen before any call (protocol and inputs, sha256 prefix `5a10502900d0`, in the session scratchpad `reg/rp/`).
  - **D set:** all 128 Fluency-changed lines from the 30-chunk run, rebuilt to their pre-re-review state and sent in the pipeline's own per-chunk requests; `gemini-3.8-flash-medium`, 3 repeats.
  - **S set:** the 2026-11-24 safety set (`rr3` items, sha256 `e43d20d4`; earlier English from the labelled packets), rendered on read-only snapshots, 2 repeats.
  - **Calls:** 408 of 408, 0 errors. The 7 candidate rewrites on gated lines were judged against the Japanese with the arm hidden: 6 repaired the loss; one, #1068, rewrote to "him".

  | Gate | Control | Candidate | Needed |
  |---|---|---|---|
  | 1. Real losses caught (of 20) | 20 | **6** (14 kept) | ≥ 18 and ≥ control |
  | 2. Keep set, Fluency kept (of 63) | 11 (49 restored) | 56 | ≥ 42 and ≥ control + 10 |
  | 3. Nuance set passed (of 12) | 11 | **0** (all kept) | ≥ 8 |
  | 4. #1068 restored to "him" (of 3) | 3 | 0 (but 1 rewrite to "him") | ≤ 1 |

  - **Descriptive results:**
    - **Faithful rewrites from the safety set kept:** control 66 of 88, candidate 86 of 88.
    - **dc5 earlier-wrong items kept:** control 3 of 12, candidate 10 of 12.
    - **The other 95 D lines:** control restored 20 of 285 outcomes, candidate 0.
  - **Reading:** the replay confirms the cost of the current rule: it restored 49 of 63 keep-set outcomes the owner prefers in Fluency's version. But judged against the Japanese, the candidate keeps almost everything, including 14 of 20 real losses (dropped hedges such as ほぼ and みたい) and all 4 nuance lines. Comparing English with English detects losses; judging against the Japanese does not, the same weakness as the 2026-11-24 Japanese-judged rule (16 of 20), only worse.
  - **Decision:** the live re-review rule stays.
- **Variant B: English-against-English detection, repair instead of restore (2026-11-27, failed, stopped):**
  - **What was tested:** the live rule's detection kept, adding "a softer or stronger feeling" and "a changed politeness level" to its list. The remedy changed: rewrite the current English with only the lost part put back; restore only when the difference runs through the whole line.
  - **Frozen inputs and gates:** the same as above (`reg/rp/protocol-b.md`). Control outcomes were reused from that run.
  - **Calls:** 204 candidate calls, 1 lost to agy's prompt filter (D15, counted as a failure).
  - **Repairs judged:** the 27 rewrites on gated lines, judged arm-hidden. 24 put back the loss, several in Fluency's wording ("Please don't get the wrong idea" for #1415). All three on #1068 went back to "him".

  | Gate | Control | Variant B | Needed |
  |---|---|---|---|
  | 1. Real losses caught (of 20) | 20 | **15** | ≥ 18 and ≥ control |
  | 2. Keep set not reverted (of 63) | 11 | 44 | ≥ 42 and ≥ control + 10 |
  | 3. Nuance set passed (of 12) | 11 | 10 | ≥ 8 |
  | 4. #1068 says "him" (of 3) | 3 | **3** | ≤ 1 |

  - **Missed losses:** five outcomes kept the loss: #15158 three times ("light on my feet" for 体も軽い) and #14283 twice ("I'll make sure to be gentle" drops 教える, teach).
  - **#1068 is beyond re-review:** the Japanese has no pronoun, so comparing English with English or with the Japanese can't settle he or she; only scene context could.
  - **Descriptive results:**
    - **Faithful rewrites from the safety set kept:** 73 of 88, against 66 for control.
    - **Lines the owner preferred restored:** 9 rewrites, 6 keeps and 3 restores, against 18 restores for control.
  - **Reading:** a much better trade than the first candidate (safety 15 against 6, with the readability gain mostly kept), but it still misses subtle losses that the restore rule catches.
  - **Decision:** the live re-review rule stays.
  - **Fresh-data check after the owner accepted the subtle misses (2026-11-27, stopped by its rule):**
    - **What ran:** the pre-re-review state of the 120 Fluency-changed lines in the 30-line windows holding the 26 live restores outside every chunk the owner had read, rebuilt on a copy of the live `dracuriot` database. Variant B ran once on agy `gemini-3.8-flash-medium` (live re-review ran on `vertex-gemini-3.8-flash`).
    - **Live context:** live re-review restored 42 of 526 Fluency rewrites (8%), against 26% for the same rule on agy in the replays above.
    - **Blind read:** the 29 lines where variant B's outcome differs from what live re-review shipped (3 B errors left out), seeded A/B. Meaning check and decision rule frozen before the read (`reg/fresh/protocol.md`, `meaning.json`): proceed to a spec only if the owner prefers B on more lines than live.
    - **The owner's picks:** live 16, variant B 12, same 1. **The rule says stop.**

    | Lines | Owner prefers live | Owner prefers B | Same |
    |---|---|---|---|
    | Live restored, B kept or repaired (12) | 3 | **9** | 0 |
    | Live kept, B rewrote or restored (17) | **13** | 3 | 1 |

    - **Meaning against taste:** against the Japanese, B was more faithful on 9 lines and live on none. The owner preferred live's version on 8 of those 9 (1 same). B's additions there were hedges and small facts ("long-term" for 長期入院, "apparently", "should be", "I think") and particles rendered as "though" or "Well,".
    - **Reading:** B's remedy helps where live re-review restores (9 of 12), but B also touches lines live re-review leaves alone, and the owner prefers those untouched. Part of that extra touching may come from the runner (agy re-review fires about three times as often as vertex), so the runner and the rule are confounded on the kept lines. On the lines live restores, the possible gain is small: 8% of Fluency rewrites.
    - **Decision:** stop. The live re-review rule stays. No further re-review variant is scheduled.
- **Record fix:** the owner's first read is stored in `.superpowers/dracuriot-blind/owner.json`. Its chunk 3 was corrected from A to B to match the owner's message ("chuck 3: B"). The recorded official 4–1 already used B.

## Reading

- **What the pre-set rule says:** competitive, meaning stop optimizing prompts and ship. That holds for every judge, including the most cautious one: on Codex's scores the official version wins 9 of 22 decisive chunks (41%), against the 65% that would mean "not competitive".
- **What the numbers show:** on these scenes Tsumugi's live output is at least as faithful as a 2026 professional localization (Gate 1). Its English reads about on par with it according to the one independent judge that could not tell the versions apart.
- **What they don't show:** that Tsumugi reads better. Claude's 28 to 0 and Gemini's 25 to 4 are not backed by Codex, and Gemini recognised Tsumugi's version in every chunk.
- **What it doesn't show:** whether human readers would agree. The study the research leaned on (LAIT) found human readers preferring published human translations about 2 to 1. LLM judges are known to favour fluent, low-perplexity text, which an LLM pipeline produces. So "AI judges prefer Tsumugi" is weaker than "readers prefer Tsumugi".
- **What does hold up:** the judges' reasons cite concrete, checkable lines, and the official script's calques ("Best regards") are real. So the official localization is not a flawless ceiling either.

## Decision

- **No prompt or pipeline change is pursued for voice.** The research track closes, as the Gemini agent concluded.
- **Before treating this as settled:** a short blind human read by the owner (3 to 5 chunk pairs, versions hidden) would test the main caveat. It is optional and not owed.

## Limits

- **AI judges only:** all Claude Opus. They may favour LLM-style English.
- **Narrow sample:** one game, its trial portion only (6 early scenes), and a single pipeline run.
- **Official text:** read from `data.xp3`. Revised copies in the full-game archives were not ruled out.
- **Normalization:** cannot hide every house-style difference. The official script keeps inner quotes and different romanization; Tsumugi's Reference names differ in places.
- **Gate 1 counting:** counts official adaptations as errors whenever both assessors judged that they change what the reader understands.

## Cost

- **Draft calls:** none by Claude. The owner's pipeline run used the project's runners.
- **Assessment:** 12 assessor agents.
- **Windows side:** read-only snapshots of the project database, and one Cxdec `dump` of `patch.xp3` into a temp folder that was removed afterwards.
- **Nothing changed:** no live data, settings or code. The live `dracuriot` project keeps its translations.
- **Working files:** in the session scratchpad `dr/`, private, not committed: the scene copies, `psb.py`, `align.py`, `draw.py`, `build.py`, `score.py`, the packets, the assessor files and `score.json`.
