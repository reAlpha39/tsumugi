# Daunyasan translation review and context experiments

2026-11-07. Read-only review of the owner's daunyasan project and its translation history. No project translations, settings, prompts, or style guide were changed.

## Question and conclusion

Can the pipeline use the nuance of the current line and surrounding dialogue to produce natural English that preserves the speaker's intent and register?

The idea is plausible, but these experiments do **not** establish that adding following lines or a nuance instruction improves Auto-fix. In a controlled three-line comparison, all three variants fit the configured box, and their English was very similar. All three rendered #690 as “I lacked resolve,” despite the goal of more conversational speech. Do not change the default prompt or guide on this evidence alone.

Naturalness and fidelity should be assessed together: an English sentence need not mirror Japanese wording, but should preserve the facts, relationships, tone and emotional intent supported by the scene. More than one translation may be valid.

## Pipeline and project evidence

Draft and Review already receive previous and upcoming lines; Fluency receives English context. Auto-fix supplies the two preceding lines for each target but no following lines. Its current prompt asks for the smallest change that clears QC issues. The daunyasan box is configured as 44 characters by three rows; Tsumugi's `app.wrap.wrap_lines` was used to check candidates in these experiments. This is the application's approximation, not an in-game rendering test.

Job 12 failed after running the pipeline; its summary recorded 1,292 Fluency rewrites, 154 Review rewrites and 86 Review failures. Job 13 completed subsequent work and recorded 275 Review restores plus 15 in its re-review. These are model decisions, not independently verified error counts. Job 12's timeouts, blocks, quota handling and failed replies are documented in `docs/superpowers/specs/2026-11-07-runner-salvage-design.md`; the runner-salvage work is already built and its Windows field check remains outstanding.

The project had 8,879 accepted lines and 13 drafted lines at the time of inspection. This review sampled the opening of `02_01.ks` and selected histories, not the entire game.

### Examples from history

- **#690:** Draft wrote “I guess I just didn't have what it takes.” Review and Fluency kept it. Auto-fix changed it to “I guess I lacked resolve” for box length; Review kept the repair. The source's 覚悟 concerns resolve or commitment. “Didn't have what it takes” is natural and may be valid in context, although it can also suggest a lack of ability. “Lacked resolve” is clear but sounds formal in this exchange. Hiroto speaks casually and candidly to Ria; the next line shows that Tomoko's response hurt him because she seemed to see his lack of a goal.
- **#52:** Fluency changed “she's caught my eye” to “she's been on my mind”; the later reviewer restored the former as a change in meaning. This illustrates why naturalness edits still need source-aware review.
- **#296 and nearby lines:** The glossary note says 叔母さん is “Oba-san” as direct address and “aunt” as a descriptive noun. A correct “my aunt” was changed by Auto-fix to “Oba-san,” restored by Review, then changed again; the latter was accepted. At inspection the entry was flexible but had no listed “aunt” form. A flexible form and avoiding repeated repair of reviewer-rejected wording merit investigation; simply listing both forms would not itself choose the appropriate form for each context.
- **#3678:** A stored QC warning treated プリン inside プリント as the cat's name “Purin.” The substring check can generate false glossary warnings; #2065 has a similar match inside プリンセス.
- Several remaining box-overflow cases have Escalate proposals that claimed to fit but still failed the application's wrap check. Feedback based on measured wrapping could help a retry; the existing guard correctly prevents an overflowing proposal from being applied.

## Controlled Auto-fix comparison

### Method

Three separate `agy -p` calls used model `gemini-3.8-flash-medium`, the active daunyasan Auto-fix template and full project style guide. All three used the same single batch of #690, #691 and #702, their recorded pre-Auto-fix English, the same two preceding lines, 44-by-3 box setting, and the recorded four-row overflow. Each line's following context comprised the next three Japanese lines. Character blocks were simplified, rather than reconstructed exactly as they were in the original production call; glossary was `(none)`. This is a focused experiment, not an exact replay.

- **Control:** current prompt and two preceding lines.
- **Following lines:** control plus the next three Japanese lines, marked context only.
- **Following lines + instruction:** the same following lines, plus: “Read the exchange before repairing. Consider what the speaker responds to, their relationship with the listener, and what the following lines reveal. Preserve the line’s intent and emotional weight in natural English. Use context to resolve ambiguity, but do not add implications the scene does not support.”

One call per variant; results are stochastic. The three calls returned successfully and all nine candidates wrap to three rows. The translation assessment below is a qualitative reading, not a blinded or bilingual expert evaluation.

### Results

| Line | Control | Following lines | Following lines + instruction |
| --- | --- | --- | --- |
| #690 | “Yeah. I guess I lacked resolve. Tomoko-san told me, 'If you graduate college and still want to do it, I'll hire you then.'” | “Yeah. I guess I lacked resolve. Tomoko-san told me, 'If you graduate college and still want to do it, I'll hire you.'” | Same as following-lines variant. |
| #691 | “It felt like she saw right through me, knowing I didn't have any goals or things I wanted to do, and that really stung.” | “It felt like she saw right through me, knowing I had no goals or anything I wanted to do, and it really stung.” | Same as following-lines variant. |
| #702 | “Faint tears even seem to well in her eyes, making me worry that in my desperation I said something completely off base, but...” | “Faint tears even seem to well in her eyes, making me worry I said something completely off base in my desperation, but...” | “Faint tears even seem to well in her eyes, making me worry I said something off base in my desperation, but...” |

All are broadly understandable in context. None visibly pulls facts from the following dialogue into the target line. On #702, the instruction variant drops “completely”; retaining the degree of worry might be preferable, although the English does not have to render every intensifier literally. On #690, all three retain the same formal phrase; adding context did not solve the user's naturalness concern.

This is too small to measure improvement, regressions, or the incidence of adding later information. The variants also differ in prompt length, and one model response per variant cannot separate the effects from sampling variation. There is no evidence here to adopt the extra instruction as a default.

## Earlier focused experiments

These used the active project guide and templates, but manually reconstructed requests and simplified character information. They are exploratory, not controlled production replays.

- **Draft box instruction:** Two neighboring lines were drafted once with the active prompt and once with an added 44-by-3 instruction. Each run produced one fitting line and one overflow; the line that fit differed. The model cannot reliably calculate the application's word wrapping, so any instruction needs the existing deterministic QC check.
- **Auto-fix wording:** On six real overflow cases, the current prompt produced six candidates that fit. An instruction to preserve source meaning and use natural spoken English timed out on a six-line batch; the same variant returned six fitting candidates in two three-line batches. Both versions used “I lacked resolve” for #690. Different batch sizes and a timeout prevent a reliable quality or speed comparison.
- **Review and Fluency:** In single-line calls, Review kept both the original draft of #690 and the Auto-fix repair. This matches its instruction to keep accurate but stiff English. Fluency proposed a more conversational rewrite of the accepted repair, but it wrapped to four rows; the existing Fluency QC guard would reject a new overflow.
- **Fluency retry:** When given that rejected candidate and its measured four-row result, agy returned “Yeah. I guess I didn't have the resolve. Tomoko-san told me, 'If you graduate college and still want to, I'll hire you then.'” It wraps to three rows. This demonstrates feasibility for one case; it does not establish a success rate or prove the wording is ideal.

## Suggested next evaluation

Collect a diverse set of real scenes with informal and formal exchanges, omitted subjects, emotional shifts and actual overflow repairs. Compare multiple runs with matching batch sizes and independently review meaning, register, naturalness, unwanted inference and wrap success. Include cases where following dialogue genuinely changes the interpretation and cases where it must not leak information into the current line.

Separately test a single bounded Fluency retry when a candidate adds only box overflow: give the measured wrap result, require a fresh QC check and source-aware meaning review, and retain the original if the retry fails. Evaluate whether this helps without increasing omissions or calls disproportionately. Do not assume this experiment authorizes a change to project prompts or pipeline behavior.

## Research: improving naturalness, nuance and register

Research reviewed 2026-11-07. These studies cover different games, language pairs, models and evaluation designs; their results motivate experiments for Tsumugi, not guaranteed improvements to daunyasan.

### What the evidence says

1. **Translate connected passages, then keep the line boundaries.** Karpinska and Iyyer found that translating literary paragraphs improved human judgments over sentence-by-sentence translation across 18 language pairs, including Japanese and English. Omission and other serious errors still occurred. Tsumugi already sends multiple target lines plus surrounding context, so this does not establish that merely enlarging its window will help. The useful experiment is whether **coherent dialogue exchanges**, rather than fixed-size chunks or sparsely selected lines with missing intermediate dialogue, improve meaning and voice. Preserve each original line ID and engine boundary; never merge output across game messages. [Karpinska and Iyyer, WMT 2023](https://aclanthology.org/2023.wmt-1.41/).
2. **Context must solve an identifiable ambiguity.** Japanese often omits subjects or objects that English needs to express; context can determine the referent. But a study of document-level systems found that general document-translation gains did not translate into corresponding pronoun improvements. Sending additional lines is not proof the model used them correctly. Evaluate omitted subjects, shifting referents and ambiguous responses explicitly. [Ri et al., WAT 2021](https://aclanthology.org/2021.wat-1.11/); [Mohammed and Niculae, MT Summit 2025](https://aclanthology.org/2025.mtsummit-1.10/).
3. **Voice and register need their own evaluation.** In subtitle translation including Japanese-to-English *One Piece* dialogue, a study found that higher general translation-metric scores did not reliably correspond to better measured character-personality consistency. Its automatic personality measure is one research proxy, not a definitive assessment of visual-novel voice. For Tsumugi, compare the same speaker across familiar, formal, joking and emotional exchanges; use dialogue context and character notes, without forcing a single permanent formality level. [Fu, Nagata and Chu, AACL 2026](https://aclanthology.org/2026.aacl-long.195/).
4. **Editing can improve fluency without improving meaning.** A 2026 literary-translation study reported that, in its experiments, document-level translation followed by segment-level refinement was the most stable tested combination; observed gains came mainly from fluency, with limited adequacy gains. A separate English-to-Dutch short-story study found that ChatGPT made more edits and introduced more problems than professional post-editors. These findings do not prove that one prompt or stage order is best for Japanese visual novels. They support evaluating naturalness gains and newly introduced errors separately. [Tan et al., ACL 2026](https://aclanthology.org/2026.acl-long.268/); [Macken, Creative-text Translation and Technology 2024](https://aclanthology.org/2024.ctt-1.7/).
5. **Do not let one automatic quality score decide the winner.** A literary evaluation study found that evaluator expertise and method affected judgments, and that the automatic metrics studied performed poorly at distinguishing human literary translations. Another study found weaker performance when ChatGPT evaluated its own translations, in specialized rather than literary text. Use automated checks to catch measurable errors and agents to surface evidence, but calibrate conclusions with blinded comparisons and an independent bilingual reviewer on a small evaluation set. This is a development evaluation, not a requirement for per-line approval during normal translation. [Zhang et al., NAACL 2025](https://aclanthology.org/2025.naacl-long.548/); [Minder et al., MT Summit 2025](https://aclanthology.org/2025.mtsummit-1.15/).

### Experiments to prioritize

These are proposals to test offline; none is an established improvement yet.

1. **Create a small, scene-based evaluation set.** Start with a pilot of roughly 30–50 short excerpts from daunyasan and at least one other game, drawn from both normal and hard cases. Stratify by omitted subjects, formal/casual shifts, speaker relationships, jokes, difficult glossary terms, overflow repairs and ordinary clean lines. Record source, speaker and surrounding exchange; keep any existing human correction as one possible reference, not the only valid wording. Retain a held-out set so prompt tuning is not evaluated on the same examples it used. Respect project and game privacy; do not publish game text without authorization.
2. **Test dialogue-aware context.** Compare the current pipeline against requests that keep a contiguous exchange and include skipped intervening messages as read-only context. Hold runner, prompts, output IDs, total context budget and batch size constant where feasible. Separately vary upcoming context or the nuance instruction; otherwise their effects cannot be distinguished. Check missing lines, cross-line leakage and tag preservation. File order is not always gameplay order: choices, jumps and scene boundaries can make adjacent script text misleading, so use known boundaries and test branching explicitly.
3. **Test naturalness after box repair.** Compare the current pipeline with a targeted, bounded fluency pass after Auto-fix and a source-aware meaning check. Verify the candidate with the same actual QC and wrapping rules; keep the original when the candidate fails, and record the reason. Do not assume this ordering wins: additional editing can introduce errors, and post-fix polish could reintroduce overflow. The prior one-line retry demonstrates feasibility only.
4. **Test the interaction of voice and context without inventing facts.** Compare a concise instruction to write natural dialogue with and without relevant character notes and prior/following dialogue. Notes should inform voice; the source and scene decide what the character says. Include cases in which different English interpretations are acceptable and cases where the subsequent line disambiguates the subject. Avoid requiring speculative relationship labels on every line.
5. **Evaluate blind, with separate measures.** Randomize and anonymize candidates; compare each pair in passage context for meaning, naturalness, character voice/register and continuity, allowing ties and multiple valid translations. Record harmful omissions, invented facts, incorrect referents, register shifts, changed implications and box/tag failures separately. An independent bilingual reviewer can calibrate a small subset; agents can help triage and explain candidates but should not be assumed independent when sharing a model or prompt. Track token use, latency, timeout/fallback rate and the extra owner workload alongside quality. Repeat runs on held-out excerpts before choosing defaults; do not infer broad gains from the three-line test.

### Recommended order

First build and blind-evaluate the scene set; then compare contextual chunking and post-repair fluency separately. Fix independently evidenced glossary false positives and the fix–restore loop as their own issues. Only after the comparisons show meaningful gains without unacceptable meaning regressions or operational cost should prompt, guide, or pipeline changes be proposed.

## Two-game exploratory pilot

Run 2026-11-07 after the research above. The [evaluation manifest](2026-11-07-translation-evaluation-manifest.md) identifies 32 privately held accepted-line centers, 16 per game, and a separate set of post-Auto-fix cases. Source text, contexts, guides and model outputs are retained privately in the git-ignored `.superpowers/translation-eval-2026-11-07/` directory. The sample is a reproducible **convenience sample**, not a balanced or expert-labeled test set: selection did not stratify by known ambiguity, relationship, genre or error. Four centers per game were provisionally held out. Project contents and settings may change; hashes in the manifest cover center sources only.

### Sparse versus intervening context

For four sampled centers per game, the preceding and following messages were translation targets; the middle message was either omitted or included as context only. Both conditions had identical target IDs, outer context, game style guide, model (`gemini-3.8-flash-medium`) and four independent scene records in one request per game. This asks whether preserving an intervening message changes the translations. It is an **artificial sparse-selection scenario**, not a replay of production requests: to batch independent scenes, a custom user wrapper replaced the app's Draft user template. The project character and glossary blocks were omitted, and this test does not prove how often gaps arise in real jobs or whether the extra line is relevant to these targets. All scene records used existing raw text after excluding several obvious tag delimiters; this is not a full test of every engine's masking behavior.

| Game | Targets | Valid replies, sparse / with middle | Exact text unchanged | Candidates over the configured box |
| --- | ---: | ---: | ---: | ---: |
| daunyasan | 8 | 8 / 8 | 4 / 8 | 0 / 16 |
| dc5 | 8 | 8 / 8 | 3 / 8 | 0 / 16 |

All counts above are mechanical checks, not quality scores. In my unblinded reading, the returned pairs mostly differ in wording or emphasis; this small sample did not demonstrate a clear context-dependent correction. For example, the context variant changed D.C.5 #32408 from “I made a promise, after all” to “A promise is a promise.” Both are plausible renderings of the short Japanese response in this excerpt; no basis here proves one is better. The model also rendered 瑞花 as “Mizuka” in both conditions where the project uses “Mizuha.” **This harness omitted the project character block**, so that error must not be attributed to the production pipeline or to intervening context. There was no independent blinded bilingual review, and exact wording differences must not be interpreted as successes or regressions without one.

### Post-Auto-fix Fluency spike

Six accepted lines per game were sampled where the latest revision was Auto-fix, then sent in one English-only batch per game using the active Fluency system prompt and each game's full style guide. A custom per-item context wrapper substituted for the production user template; character and glossary blocks were not supplied to the model. Inputs are convenience samples and original QC reasons were not reconstructed. Current accepted text is the baseline. This tests a possible additional pass, **not** a production run or a statistically meaningful quality comparison.

- daunyasan: 4 keeps, 1 rewrite (#6200), 1 flag (#164).
- dc5: 4 keeps, 2 rewrites (#23248 and #19039).
- The existing Fluency guard, run separately with relevant glossary targets, rejects dc5 #23248 because “boxed lunch” was replaced by “it.” Whether that pronoun is natural and clear in context is a separate question; under current project rules the rewrite would not apply.
- The other two proposed rewrites passed the tested cultural-term guard and the configured wrap check. These checks alone are not a full production QC or proof of meaning preservation.
- The active source-aware Review system prompts, tested with the original and candidate plus source and adjacent context, **kept** dc5 #19039 and **restored** daunyasan #6200. These were separate agy calls using the same model family, simplified reference/character context and a custom per-item context wrapper. They are model judgments, not independent human verification. The #6200 reviewer cited a shift in grammatical subject and clause structure; whether that shift materially changes meaning is debatable. This is exactly the kind of overly literal restoration that needs blinded bilingual assessment before changing review rules.
- The daunyasan #164 flag identified a possible contradiction in the English, but it was not independently resolved. On already accepted lines the production app's handling of flags and whether they reach the owner depends on job options; this simulation did not exercise those state transitions.

The 12-line Fluency sample offers one potentially useful source-reviewed naturalness candidate (#19039), one candidate refused by a term guard, one disputed restore and one unresolved flag. It does **not** establish overall quality gain, precision or cost-effectiveness. The Fluency calls took approximately 65 seconds for dc5 and 133 seconds for daunyasan in this local run; cache and system load differ, so these are observations, not expected production latency. More calls and a source-aware review would add cost and latency.

### Pilot review and next action

The two-game spike built a private manifest and tested the proposed directions, but did **not** complete the research plan's blinded, stratified or independent bilingual evaluation. The controlled outputs show that adding an intervening line can change wording; they do not show a reliable improvement. The naturalness spike demonstrates that a proposed post-repair stage could produce a useful candidate and also collide with an exact glossary guard or a strict re-review. No prompt or pipeline change is justified by these numbers alone.

Before selecting a default, expand the existing manifest with deliberately chosen context-dependent and register-shift cases, freeze source/context and relevant project settings privately, randomize candidate order, and get a bilingual reviewer to assess meaning, naturalness, voice, context leakage and false restores separately. Repeat with production-equivalent character and glossary blocks, engine masking, batch sizes, actual state transitions and held-out scenes. Keep deterministic QC and the source-aware check; evaluate any relaxation of restoration against actual meaning regressions as well as naturalness gains.
