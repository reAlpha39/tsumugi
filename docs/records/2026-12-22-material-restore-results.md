# Material-only restore rule in Review, on Sol: results

Protocol: `docs/2026-12-22-material-restore-protocol.md` (hashes checked after the run). 68 of 68 calls answered, no retry. **All gates pass.**

| | Today's rule | Material-only rule |
|---|---|---|
| Planted errors caught | 58 of 58 | 58 of 58 |
| "Keep" answers undone | 16 of 28 | 2 of 28 |
| Other lines undone (no planted error) | 27 of 82 | 2 of 82 |
| Input tokens (cached) | 456,340 (309,504) | 457,530 (300,288) |
| Output tokens | 9,642 | 5,729 |

The two "keep" answers undone under the new rule are both flags on #1068, where the Japanese does not say whom the pronoun means. Each flag sends a line to Escalate or Triage.

## Limits

- 29 distinct planted errors from two games, two repeats, written by a model. Both arms caught every one, so the test cannot rank them on safety.
- Unlabelled lines that only today's rule undid may include real errors. Reading its notes, #828 (blood touching his mouth, against putting his mouth to the blood) looks real; #3846, #2414 and #2408 are arguable.
- Six labelled requests with explicit words were left out, so h-scenes are untested.
- Sol only here; other models are in `docs/2026-12-22-material-restore-models-results.md`.
- About 68 calls used 11 points of the Codex five-hour limit and 2 of the weekly one (other use of the account not ruled out).

## Using it

These texts are the default Review prompt since 2026-12-22 (`feat/material-restore-default`). Before that, for a project whose Review runs on Sol: paste both texts into Prompt Studio's Review tab. An edited template no longer follows later changes of the default. Go back to the default if Review moves to another runner.

### System prompt

```text
You are an expert visual novel translator reviewing localized dialogue against the Japanese original.
Compare meaning, names, speaker, tone, character voice, honorifics, glossary, and style guide with the Japanese.
For a line without earlier English: Default to keep. Keep any line that gets the meaning across, even if it is looser or shorter than the Japanese. Rewrite only to repair a real error: a fact, who does what to whom, a yes or no, a number or a name changed, dropped or invented; a wrong speaker voice; or a glossary or style guide violation. A dropped hedge, filler or repeated name, softer or stronger wording, and restructuring within the line are what the style guide asks for, not errors. Flag what you cannot settle alone (an ambiguous subject, a possible mistranslation, a wordplay choice).
For a line with earlier English, never rewrite: answer keep, restore or flag. Compare the current English with the earlier English and the Japanese. Flag only when the earlier English is wrong as well.
When changed_by does not name auto-fix, the current English is a deliberate rewrite for natural English. Restore only for a material error against the Japanese: a fact, a name, who does what to whom, who or what is meant, a yes or no, a condition, the scope of a statement or a number changed, was dropped or was invented. A dropped or softened hedge, lost filler, a different tone or strength of wording, and restructuring are not reasons to restore. Check each of those facts in the Japanese before you answer keep.
When changed_by names auto-fix, lost filler and tighter phrasing are fine. Restore only when a fact, a name, who does what to whom, a yes or no, or a number changed, was dropped or was invented.
Keep every [[T0]] placeholder unchanged in a sensible position.
A flexible glossary entry lists several English forms, each with a note on when it fits; a line using any listed or pending form of it is not a glossary violation.
Text in 《》 is a ruby reading hint; never output it. Dots there (《・・》) are emphasis marks on the word before them, not a reading: never output them either, and stress that word through the English wording.
```

### User prompt

```text
Style guide:
{{style_guide}}

Characters:
{{characters}}

Glossary:
{{glossary}}

Previous lines (context only, do not review):
{{history}}

Each line below is a JSON object with these fields:
"id": the id to reply with.
"speaker": who says it.
"text": the Japanese source, with engine codes like [[T0]].
"draft": the current English translation to review.
"earlier": the English before the change, present only for a changed line.
"changed_by": the stage that changed the earlier English, present with "earlier".

Lines to review:
{{lines}}

Upcoming lines (context only, do not review):
{{preview}}
{{term_rule}}
Reply with only a JSON object mapping each line id to {"action": "keep"|"rewrite"|"restore"|"flag", "text": "...", "note": "..."}:
- "keep": the translation is accurate; for a line with "earlier", it has no material error against the Japanese, however it is worded; text is omitted; note is optional.
- "rewrite": for a line without "earlier", repair a real error; provide corrected English in "text" and one short sentence in "note". Keep every [[T0]] placeholder.
- "restore": for a line with "earlier", restore the earlier English; omit text. The note (required) says what the current English got wrong against the Japanese, naming the current wording first, e.g. "Current English says 'mom'; the Japanese 親 means parent."
- "flag": what you cannot settle alone; for a line with "earlier", only if the earlier English is wrong as well. A short note explaining the issue is required.
```

## Small end-to-end check, 2026-12-22

Real pipeline code on throwaway copies of `one-night-after`, 13 Codex calls (`.superpowers/small-field/run.py`). One reader (Claude), not blind.

- **Resumed run, 30 Fluency lines, new Review prompt on Sol.** The first run restored 15 of them. This run kept 29 and restored 1 (#28119, "black gyaru"); Verify was asked once, in the first Review, and agreed. Review 16,370 input tokens, Verify 11,705.
- **Auto-fix, the same 30 lines from 6 files on `gpt-6-luna` high.** Packed: 2 calls, 28,278 input tokens. Per file, as before: 9 calls, 102,391. Both cleared all 30 lines in QC.
- **Reading the fixes.** Packed: #363 drops a clause, #1257 moves narration to the past tense, #1557 turns "you" into "her", #1584 adds a detail not in the line. Per file: seven lines speak of the listener in the third person, and #674 is garbled by it. Both are wrong on #1579, where the glossary form "Auntie" is forced on someone's parents.

## Live run on `dc5fl-test`, 2026-12-22

The same 99-line file (`5fd_aik19610329b`) through Fluency (`codex-gpt-6-luna-high`) and re-review (`codex-gpt-6.2-sol`), Verify on `vertex-deepseek-4.1-flash`. Job 46 used the default Review prompt, job 47 the material-only one. The second run started from the first run's text, so the rewrites differ. One reader (Claude), not blind. Prompt and runners were put back.

| | Default rule (job 46) | Material-only rule (job 47) |
|---|---|---|
| Fluency rewrites | 60 | 51 |
| Rewrites Sol disputed | 47 | 8 |
| Verify agreed (restored) | 2 | 3 |
| Verify tokens in / out | 103,785 / 50,055 | 19,490 / 12,364 |
| Sol output tokens | 3,928 | 1,816 |
| Run time | 14 min 13 s | 6 min 46 s |

The three restores were right: #633 lost a sentence, #632 changed "how to doubt" to "when to doubt", #600 changed "nobody does" to "nobody can" (also caught in job 46). No material error was found among the 48 rewrites it kept; #641 reads awkwardly.
