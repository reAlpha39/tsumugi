# Narrator sentence in Review: results (2026-12-23)

Protocol: `docs/2026-12-23-review-narrator-protocol.md`. Records: `.superpowers/sol-screens/revnar.jsonl`, `revnar_score.py` (git-ignored). 40 Sol calls, no errors.

| | `today` | `new` |
|---|---|---|
| Correct "I" lines turned into "she" or restored to it (56 chances) | 17 | **0** |
| "She" lines meaning the narrator, repaired in first Review (48 chances) | 0 | **48** |
| Narrator changed in the controls (8 chunks, two runs each) | not run | **0** |

## Against the frozen bars

1. **Missed as written.** `today` was to spoil at least half of the correct "I" lines and spoiled 30%. The fault is real but comes and goes: the `ran_b_07` chunk lost 14 of 15 lines in one run and none in the other, `ran_a_01` lost its line both times, and the re-review put back "she" once.
2. **Met.** `new` kept 56 of 56.
3. **Met.** No control line changed narrator, so there was nothing to run on `today`.

Bar 1 only asked whether the fault shows up often enough to measure the fix against it. The repairs answer that better: in every first-Review run that had them `today` repaired none of the "she" lines and `new` repaired all of them. Three `ran_a_01` fragments that say "him" about the protagonist were counted by the script but were never wrong, so they are left out.

## Other effects

- In re-review `new` flagged three lines per run where both versions say "she", which sends them to Escalate. Escalate has no narrator sentence.
- These controls were first Review only and had no third-person scene without the protagonist. Part 2 below covers both.
- In the controls it kept 28 to 30 of 30 lines in every run. No sign of extra rewriting.
- Parts 1 to 3 ran on Sol only, and the failing scenes come from one game. `dc5fl` controls cover a protagonist and heroines narrating about others.

## Part 2: check before merge

14 calls on the same runner, no errors. Passed its bars; part 3 closes the gap named below.

| | `today` | `new` |
|---|---|---|
| Narrator changed in two `dc5` flashbacks told as "she" and "he" (three runs each) | not run | **0** |
| Planted "I" that should be "she", restored in re-review (5 lines, two runs) | 10 of 10 | **10 of 10** |
| Planted "she" that should be "I", restored in re-review (5 lines, two runs) | 10 of 10 | **10 of 10** |

- All six flashback runs kept the person. The only rewrites were two verbs put into the past tense.
- **Those two flashbacks are weak evidence.** Both were controls when the Draft sentence was tuned on 2026-12-21, and the paragraph names their wording ("the girl, the young man"). The riskier case is a scene without the protagonist that follows a named character's thoughts in the third person. Part 3 tests the one such scene that was found.
- Re-review did the same with both prompts here, because every planted line changes who the sentence is about and the material-error rule already catches that. The paragraph's measured gain is in first Review.
- Two of the five harmless rewordings of `ran_b_07` were restored in all four runs, with both prompts. Both changed the meaning slightly, so they were not harmless.

## Part 3: third person about a named character

6 calls on the same runner, no errors. Passed. `dc5_ykn19601104c`, lines 1 to 60, has no protagonist and follows Yukina's actions and thoughts as "Yukina" and "she". No narration line changed person in three runs of each chunk. The rewrites were laughter spelled in English and one glossary term.

It is one scene, and its English was already right when Review read it.

## Part 4: Gemini 3.8 Flash

40 calls on `vertex-gemini-3.8-flash`, new paragraph only, no errors. Passed. The owner chose it in place of Gemini 4 Hydrogen.

| | Sol | Gemini 3.8 Flash |
|---|---|---|
| Correct "I" lines lost (56 chances) | 0 | **0** |
| Narrator changed in the controls and third-person scenes (28 calls) | 0 | **0** |
| "She" lines meaning the narrator, repaired in first Review (48 chances) | 48 | **34** |

- Gemini repairs less. It kept all eight "she" lines of a `ran_b_06` chunk in one run and repaired all eight in the other. It kept three lines at the end of `ran_b_07` both times.
- Those three lines were replayed with the earlier lines as they were that day, already turned into "she". With the paragraph in place Review would have left those earlier lines as "I", so a real run may do better.
- In re-review it kept three lines where both versions say "she". Sol flagged them. Nothing changes for the reader either way until someone acts on the flag.
- Today's prompt was not run on Gemini, because no chunk failed. How often Gemini spoils "I" without the paragraph is therefore unknown.

## Recommendation

Ship it in the default Review prompt, with the same upgrade for untouched templates that the Draft sentence had. Escalate was considered too and left out; the spec says why (`docs/superpowers/specs/2026-12-23-review-narrator-design.md`). Lines already accepted change only if Review runs on them again.
