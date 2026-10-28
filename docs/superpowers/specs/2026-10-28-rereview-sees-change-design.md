# Re-review sees the change (M3c2)

**Design Specification**
**Date:** 2026-10-28
**Status:** Approved by the owner, 2026-10-28. Direction approved by the owner, 2026-10-28 ("go with your recommendation": restore instead of rewrite, a low bar, no weighted Spot-check sample in this part). Checked by a builder-check subagent (sonnet); its two findings are folded into sections 2, 3, 6 and 8
**Extends:** the review stage spec (`2026-10-27-review-stage-design.md`), the fluency stage spec (`2026-10-27-fluency-stage-design.md`) and the escalate stage spec (`2026-10-28-escalate-stage-design.md`). Everything not mentioned here stays as those say. The part's place in the plan is M3c2 in `docs/superpowers/plans/2026-10-23-master-plan.md`.

---

## 1. Intent

Fluency sees only the English, so nothing in it can tell when a polish changes the meaning. In the M3b field check 3 of 64 rewrites did (#3411 an affirmative turned negative, #3378 who is creeped out by whom inverted, #2887 narration "he" turned "she"), and about 7 more were mild shifts (a hedge dropped, a word added; #3346, #2931, #2935, #3421 among them). The re-review (the second review pass over the lines Fluency or auto-fix changed in the run) caught the three big ones only because it read the new English against the Japanese from scratch: it flagged two and wrote a third text for one. It kept the mild ones, because it never saw what the line said before.

This part gives the review the text from before the change and the stage that made it, and adds one answer: **restore**, which puts the earlier text back. The earlier text is one a reviewer already passed (or the draft), so restoring it is safe, costs no extra call, and loses only the polish on that line. A flag sends the line to Escalate (one call on the high model with a 10K to 23K character prompt) or to the owner; a re-review rewrite is a third text that nothing after it checks for meaning, and in the M3c run two of them pushed a line over the box. Because a restore is cheap and safe, the bar for it can be low.

### 1.1 Goals

1. A Fluency change that drops, inverts or adds meaning is undone in the same run, with no per-line approval and no Escalate call. The line is then accepted like any clean line.
2. The mild shifts are caught too, or at least counted (the field check measures both how many it restores and how many of those were fine).
3. Every restore records a short why and shows in the Activity log and History with its diff.
4. Auto-fix changes are judged the same way, at a bar that allows the shortening auto-fix exists to do.

### 1.2 Non-goals

- **A Spot-check sample weighted toward Fluency rewrites.** The master plan named it as a way to measure what is left; the field check measures it directly instead (section 8). Add it later if drift still shows after this part.
- **A code check on auto-fix repairs** (a new capitalised name, a lost number word routed to the `kept` branch, as the master plan suggested). The review now sees the earlier text, which covers the same cases ("Prez" invented for the president) without a heuristic that trips on names and number words.
- Giving Escalate the earlier text. A restore that brings a QC issue back reaches Escalate through that issue (section 6); Escalate reads the current text as today.
- A restore button for the owner. History already holds the old text, and the owner can edit.
- Any change to Fluency, auto-fix, Escalate, the first review of a fresh draft, the Run screen or Needs you.

### 1.3 Anti-goals

- Overwriting human work: a restore never goes back past a person's edit (section 2) and never replaces text that changed while the call was out.
- A loop: a restored line is not polished again, and the run does not re-review it again (section 6).
- A re-review that writes its own unchecked text on a changed line.

## 2. Which lines carry an earlier text

The rule is per line and applies to every review request, first pass and second pass alike. That covers the case where a run stopped after Fluency rewrote some lines (job 28 on D.C.5): the next run reviews them in its first pass, and they still carry the earlier text.

**The earlier text** is the last text a reviewer passed, or that a stage other than Fluency and auto-fix wrote. Walk the line's revisions newest first and stop at the first one that either has a stage other than `fluency` or `autofix`, or is no newer than the line's latest review answer. A review answer is counted the way `needs_review_filter` counts it: an `AiResponse` with stage `review` (any action), or with stage `escalate` and action `kept` or `rewrote`. The text of the revision where the walk stops is the earlier text. The stages of the revisions walked past, oldest first, form **changed by** ("Fluency", "Auto-fix", or "Fluency, then auto-fix").

- If the walk stops at the newest revision, nothing changed since the last check: the line has no earlier text and is reviewed as today.
- If the earlier text equals the current translation (a change that was later undone), the line has no earlier text.
- If the walk runs out of revisions without stopping (a translation with no revision before the change), the line has no earlier text.
- A `human`, `qc` (Fix punctuation), `review`, `escalate` or `draft` revision always stops the walk, so a restore never reaches back past a person's edit or another stage's write.

Example: draft A, then Fluency B in a stopped run, then the next run's first review keeps B, then auto-fix C. In the second pass the walk skips C, then stops at B because B is no newer than the review's keep. The earlier text is B and changed by is "Auto-fix". The polish the review already passed is not thrown away.

**With `review_again`** the walk ignores review answers and stops only at a revision whose stage is not `fluency` or `autofix`. The option already means "ignore earlier review results", and without this rule a line whose Fluency change a reviewer once kept could never be judged against its earlier text again. *(My call, found by the builder check: it is what makes the field check in section 8 possible on lines already reviewed.)*

Selection does not change. The second pass still takes the lines with a `fixed` auto-fix or `rewrote` fluency `AiResponse` in this job that hold no flag; the first pass still uses `needs_review_filter`.

## 3. What is sent

In the `{{lines}}` JSON, a line with an earlier text gets two more fields:

- `"earlier"`: the earlier text, masked the same way as `"draft"`.
- `"changed_by"`: the changed-by string from section 2.

A line with no earlier text has neither field. Everything else in the request (history, preview, characters, glossary, style guide, the retry ladder) stays the same.

**The template.** The default review template gains the two field descriptions, the `restore` action and these rules. The builder writes the exact wording; this is the content:

- A line with `"earlier"` was changed after an earlier check. Compare the current English with the Japanese and with the earlier English, and answer keep, restore or flag. Never rewrite such a line.
- Changed by Fluency: the change was meant only to make the English read better. Restore whenever the current English lost, changed or added anything the earlier English said, even if it reads better. A dropped hedge, a swapped subject, a flipped yes or no, a "he" that became "she", or a new name or nickname all count.
- Changed by auto-fix, or by Fluency then auto-fix: the change had to shorten the line or clear a QC issue, so lost filler and tighter phrasing are fine. Restore only when a fact, a name, who does what to whom, a yes or no, or a number changed, was dropped or was invented. *(My call: the same low bar as Fluency would undo most box-overflow repairs, which Escalate would then shorten again at a higher cost. The mixed case takes this bar because the shortening explains a lost hedge, while the big Fluency drifts seen so far (a flipped yes or no, a swapped subject, "he" turned "she") are still covered. A mixed line carries one earlier text, the one from before Fluency.)*
- Keep when the meaning is the same. Flag only when the earlier English is wrong as well.
- The note is required on a restore: one short sentence saying what the change lost or changed.

Lines without `"earlier"` keep today's rules: keep, rewrite or flag.

**Existing projects.** Templates are seeded only when a stage has no active row, so D.C.5 would keep the M3a text. When a database is opened, an active `review` template whose system and user text still equal the M3a default word for word is updated in place to the new default. Any other text is left alone. Nothing can save a template until M3d, so today every database holds the default. The M3a text is kept in code only for this comparison.

## 4. What comes back

The reply keeps the review shape. `"restore"` is a new action, valid only in the review stage. The fluency and escalate parsers keep refusing it, as an unknown action. A restore without a note is dropped like a note-less review flag, so the missing-entry retry applies. It carries no `"text"`; any text sent with it is ignored.

## 5. The save

As today, a line is written only if its status is still one the request allowed and its translation is still the text that was sent.

- **restore, on a line that carried an earlier text:** a `Revision` with stage `review`, the runner's author, the job and the earlier text (unmasked as it was stored). The translation is set to it, status `drafted`, `apply_qc` runs (keeping `qc_ignored`), an `AiResponse` is written (stage `review`, action `restored`, the note, `revision_id`) and an Activity-log event of the new kind `restored`, added to `DECISION_KINDS`, with the diff (before: the current text, after: the restored text) and the note. The message is "Restored #3411 to the text from before Fluency", using the changed-by string. Using the `review` stage matters: a `fluency` or `draft` revision would hold the line `drafted`, clean and out of sight (section 6).
- **restore, on a line with no earlier text:** an invalid entry, handled as an unknown action is today. The line stays unreviewed, and the next run asks again. *(The builder decides whether the parser or the save step drops it.)*
- **rewrite, on a line that carried an earlier text:** not applied. The line gets a `review` flag whose note holds the agent's note and the proposed text ("Proposed: ...", the way Escalate's refused rewrite does), an `AiResponse` with action `flagged` and a `flagged` event. It shows in Needs you under `Flag`, and Escalate takes it when an escalate runner is set. *(My call: the prompt forbids it, so it is rare, and a flag keeps the line out of the export path until someone has looked.)*
- **keep, flag, and rewrite on a line with no earlier text:** unchanged.

## 6. Gates and what follows

- **Review gate.** The restore's `AiResponse` (stage `review`) is newer than the line's `fluency` and `autofix` revisions, and the `review` revision is outside the list `needs_review_filter` counts, so the line counts as reviewed.
- **Polish gate.** `needs_polish_filter` counts only `draft` revisions, and the line already has a Fluency answer, so a restored line is not held back for polish and is not polished again in later runs.
- **Acceptance.** A restored line that is QC-clean and unflagged is accepted by the run's acceptance pass. A restored text from before an auto-fix repair brings its QC issue back. This is always true for a "Fluency, then auto-fix" line, because Fluency is applied only when it adds no QC issue, so the text before it already held the issue auto-fix later cleared. Such lines are rare: they had a QC issue when Fluency rewrote them. The line stays `drafted` and Escalate, which runs next, takes it as a QC-only line under the strict-progress test, or it sits in Needs you under its QC reason when no escalate runner is set.
- **No loop inside a run.** The second pass runs once. A restore writes a `review` revision, so the line's newest revision is no longer `fluency` or `autofix`, and it carries no earlier text until another change.
- **Across runs.** A restored line with a QC issue may be repaired by auto-fix again in a later run and reviewed again, against the restored text this time. That repeats only for lines that sit in Needs you anyway, which is today's behaviour for auto-fix `kept` lines.

## 7. What the owner sees

- **Activity log:** a `restored` event in Decisions with the diff and the note, under the review stage chip.
- **Run summary:** `summary["review"]` and `summary["rereview"]` gain `"restored"`. The info line reads "Re-review: 12 lines, 8 kept, 0 rewritten, 3 restored, 1 flagged" (and the same shape for "Review").
- **History:** the restore's revision appears with the title "Restored" (one entry in `ACTION_TITLES`), its note and its diff against the changed text.
- **Needs you, the Run strip and the nav card:** no change.

## 8. Testing and the field check

Unit tests for every branch: the walk in section 2, including a stop at a human edit, a stop at a review keep, the equal-text case, the no-revision case and the "Fluency, then auto-fix" string; the fields in the request, present and absent; the parser accepting `restore` only for review; each save branch, including a stale line, a QC issue coming back and the rewrite turned into a flag; the gates accepting a clean restored line; the template migration on default and on non-default text; the summary counts. The frontend change is one title.

**Field check on D.C.5** (Review `agy-gemini-medium`, Fluency `agy-gemini-low`):

1. **The mild shifts.** Run `review_accepted` and `review_again` over files 24 and 29. With `review_again` the walk ignores the earlier re-review's keeps (section 2), so every line whose newest revision is still the Fluency one (about 55 lines, including #3346, #2931, #2935 and #3421) carries its earlier text. Count the restores and read each one: was it a real change of meaning, or polish lost for nothing?
2. **The big changes.** #3411, #2887 and #3378 no longer have a Fluency text as their newest revision (Escalate or the review rewrote them), so run `fluency_accepted` and `fluency_again` over the same files and read every restore and every keep the re-review makes on the new rewrites. If no rewrite changes the meaning this time, unit tests cover the mechanism and the report says so.
3. Check the Activity log, History and the summary line in both themes.

**Done when** (from the master plan, measured as above): on D.C.5 the re-review restores a Fluency change that broke the meaning, and the mild shifts it kept before are caught or measured.

## 9. Known limits

- A false restore loses the polish on that line for good, since it is not polished again. The field check measures how often that happens.
- When the earlier text holds a QC issue and goes to Escalate, Escalate sees only the current text and may write the same drift again. History holds both texts.
- The review's own first-pass rewrites are still not re-checked (unchanged from M3a).
- The template migration only recognises the exact M3a default. Once M3d lets the owner edit templates, a later template change needs its own rule.

## 10. Calls I made (check these)

- One rule per line for both passes, rather than a second-pass-only change, so a line Fluency changed in a stopped run gets the same treatment next run.
- The earlier text stops at the last review answer, so a polish a reviewer already passed is not undone by a later auto-fix check. With `review_again` it does not stop there.
- A lower bar for Fluency changes than for auto-fix changes, and the auto-fix bar for a line both changed (section 3).
- A rewrite on a changed line becomes a flag with the proposed text, not an applied rewrite.
- The weighted Spot-check sample and the auto-fix code check are left out (section 1.2).
