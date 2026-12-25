# Narrator sentence in Review

Date: 2026-12-23. Status: merged to local `main` `63eb727b`, not deployed. Checks before merge passed on Sol and on Gemini 3.8 Flash, which the owner chose in place of Hydrogen; the owner approved the merge on 2026-12-23. Builds on `docs/records/2026-12-21-narrator-rule-results.md`, which gave Draft a similar sentence.

## Problem

When a scene switches to another character's narration, the English should read "I". On `one-night-after`, 41 narration lines in three scenes that Ran narrates read "she". History shows Review made about half of them:

| Place | What happened |
|---|---|
| `ran_b_07`, 16 lines (#21775 to #21803) | Draft wrote "I". First Review changed them to "she". |
| `ran_b_06`, #21283, #21299, #21300, #21303 | Draft wrote "she", Fluency corrected them to "I", re-review restored "she". |
| `ran_a_01`, #12819 | Draft wrote "I". First Review changed it to "she". |

Draft has had its narrator sentence since 2026-12-21 and Review has none, so Review can still undo a correct Draft or a correct Fluency rewrite. The owner found the `ran_a_01` and `ran_b_06` scenes by play-testing. That `ran_b_07` is wrong is Claude's reading; the owner has not confirmed it.

## Measured

`docs/records/2026-12-23-review-narrator-{protocol,results}.md`: 40 calls on `codex-gpt-6.2-sol`, medium reasoning. Line text and History were rolled back to the moment of each recorded Review call; the prompt and project data are today's.

| | Today | With the paragraph |
|---|---|---|
| Correct "I" lines turned into or restored to "she" (56 chances) | 17 | 0 |
| "She" lines meaning the narrator, repaired in first Review (48 chances) | 0 | 48 |
| Narrator changed in 8 control chunks, two runs each | not run | 0 |

- One of the three frozen bars was missed: today's prompt was to spoil at least half of the correct lines and spoiled 30%. The other two were met.
- The spoiling is concentrated: 14 of the 17 come from one run of one `ran_b_07` chunk. The repairs are spread over all three scenes.
- The controls were first Review only, and in most of them the narrator is present and watching someone. A third-person scene with no protagonist in it was not among them. "Check before merge" covers that.

## Change

**Prompt.** `REVIEW_SYSTEM` gains one line, `REVIEW_NARRATOR_RULE`, directly before "Keep every [[T0]] placeholder". It is the measured text, byte for byte (725 characters and a line break):

> Narration can switch to another character's point of view partway through a chunk, usually at a scene change. After such a switch, if the protagonist is not in the scene and the narration follows one character's own actions and thoughts, that character is narrating: those lines belong in that character's first person (I, my), even when the lines before them say she or he. For a line without earlier English, keep a correct I, and rewrite she or he to I when it means that narrator. For a line with earlier English, never restore she or he over a correct I. While the protagonist is in the scene, or when the narration describes characters from outside (the girl, the young man), keep the person the earlier narration uses.

It serves first Review and the re-review. The user template does not change.

**Projects that already exist.** `prompt.py` keeps the current text as `REVIEW_SYSTEM_PRE_NARRATOR`. `session.py` gains `_upgrade_review_narrator_template`, run directly after `_upgrade_material_template`: a review template that is exactly `(REVIEW_SYSTEM_PRE_NARRATOR, REVIEW_USER)` takes the new default, and an edited one stays. The older upgrade steps write the current default, so a project that skipped versions also ends on the new text.

**Cost.** No extra calls. About 150 more input tokens per Review call. On Codex the text is part of the cached base session. On agy it counts against the 30,000-character command limit, so a Review call already near it may take one more ladder step.

## Not changed, and why

- **Escalate.** The first version of this spec added a paragraph there, for lines where both versions say "she". With first Review repairing those lines, few should reach the re-review. The three flagged in the test were left over from a first Review without the paragraph. The wording was also untested, and most projects run Escalate on another model. Add it only if the field check shows Escalate leaving or creating a wrong "she".
- **The re-review check.** It reads any restore or flag on a line Fluency changed, and its "keep" replaces Review's answer. So when both versions say "she" and Review flags the line, the check can drop the flag and the line stays "she", as it would today. When Fluency has corrected a line to "I", Review now keeps it and the check is not asked.
- **Fluency.** It corrected four of these lines without a rule. The other wrong lines reached it as "she".
- **Auto-fix.** It makes the smallest change that clears a QC issue.
- **Lines already translated.** They change only when Review runs on them again.

## Check before merge

Frozen protocol first, database copies only, on Sol, about 14 calls:

1. **Third person that must stay.** Two `dc5` flashbacks with no protagonist in them, told about "the girl" and "the young man" and including her thoughts (`dc5_mzh19610117a` lines 1 to 30, `dc5_mzh19601120a1` lines 31 to 60). First Review with the new prompt, three runs each. Today's prompt runs only on a chunk that changes. 
2. **Re-review, both directions,** new prompt and today's, two runs each:
   - one of those flashbacks with five lines planted as a Fluency rewrite that wrongly says "I"; Review should restore them;
   - a `ran_b_07` chunk with five correct "I" lines planted as a Fluency rewrite that wrongly says "she"; Review should restore "I".

Pass: no narrator changed in 1. In 2, the new prompt restores at least 8 in 10 of the planted lines in each direction, or is no worse than today's prompt.

If 1 fails, the paragraph does not ship as worded.

**Result (2026-12-23):** passed. No narrator changed in the flashbacks, and all planted lines were restored in both directions, with today's prompt as well. See part 2 of the results.

**Part 3 (2026-12-23): passed.** The flashbacks in 1 were already used to tune the Draft sentence and match its wording, so they do not cover a named character. `dc5_ykn19601104c`, lines 1 to 60, has no protagonist and follows Yukina's actions and thoughts as "Yukina" and "she". First Review with the new prompt, two chunks, three runs each: 6 calls on Sol. Pass: no narrator changed. A change means rewording the paragraph and repeating the measurement.

**Gemini 4 Hydrogen (owner's decision).** Most projects run Review on `gemini-4-hydrogen-medium`, and only Sol was measured. The first wording of the Draft sentence pushed Gemini 3.8 Flash into wrong "I" lines, so the risk is real. Recommended before merging: the 2026-12-23 replays and controls plus parts 1 and 3 above, new prompt only, about 40 calls from the Windows box, leaving out any chunk the explicit filter catches. Report repairs as well as harm. Pass: no control line changes person and no correct "I" is lost.

**Result (2026-12-23):** the owner chose `vertex-gemini-3.8-flash` instead. It passed: nothing lost, no control changed, 34 of 48 wrong lines repaired. Hydrogen itself stays untested, so step 3 of the field check matters most on the first Hydrogen run.

**Owner:** confirm that `ran_b_07` #21775 to #21803 should read "I".

## Tests

- The Review default differs from `REVIEW_SYSTEM_PRE_NARRATOR` by exactly that one line, in that position, and the line is pinned to the measured wording.
- `open_db` gives the new text to an untouched default and leaves an edited one; a second open changes nothing.
- A database on an older Review default, from before the material rule, ends on the new default.
- `test_the_material_rule_changes_only_the_two_measured_lines` compares with today's default and moves to `REVIEW_SYSTEM_PRE_NARRATOR`. A trial of this change in a throwaway copy broke only this test: the full backend run had 7,733 passed, and the other 11 failures are the known ones (nine Siglus, `test_xp3_brute_is_bundled_with_its_license_and_provenance`, `test_post_routes_honour_after`). On the branch, with the tests above added: 7,739 passed and the ten known failures.

## Limits to record in `docs/known-limits.md`

- All failing scenes come from one game and one narrator.
- The paragraph speaks of "the protagonist". A game with no single protagonist is untested, and so is a scene with two narrators.
- When the protagonist is present but someone else narrates, Review keeps the person used before, which may be wrong.
- It forbids restoring "she" over a correct "I", but does not say to restore "I" over a wrong "she". That is left to the material-error rule.

## Field check after deploy

1. Prompt Studio, on a project with the default: the Review tab shows the paragraph.
2. With the owner's OK, run Review again on one Ran scene of `one-night-after` and read its narration. Lines that already have a Review answer are skipped unless the run is started with `review_again`, which the UI does not offer (`POST /pipeline` does), together with "Review accepted lines".
3. After the first full run on another project, read every narration line whose person Review, the check or Escalate changed. If Escalate leaves or creates a wrong "she", bring its paragraph back.

## Changed after review

The reviewer (sonnet, 2026-12-23) said go with changes. Checked against the code and accepted: the check can drop the flags Escalate was meant to receive; the Escalate change would have stranded one old template and broken a golden fixture; the controls lacked the riskiest case and any re-review; the evidence is concentrated in one unconfirmed scene. Dropping Escalate settles the first two, and "Check before merge" answers the others. The line count was corrected from "about 44" to 41.
