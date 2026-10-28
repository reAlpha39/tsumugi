# Prompt-filter handling (P1)

**Design Specification**
**Date:** 2026-10-28
**Status:** Done, merged and field-checked on D.C.5, 2026-10-28 (job 36: #3366 answered on the 3 before and 0 after step). Approved by the owner, 2026-10-28. Direction approved by the owner, 2026-10-28 ("park M4b and start P1"; "go with your recommendation": Escalate only, the blocked mark stored on the line with its own Needs you chip, a note on answers from the two new steps, no fallback runner). Checked by a builder-check subagent (sonnet); its two findings are folded into sections 3, 7 and 8.
**Extends:** the escalate stage spec (`2026-10-28-escalate-stage-design.md`) and the agy hardening spec (`2026-10-24-agy-hardening-design.md`). Everything not mentioned here stays as those say. The part's place in the plan is P1 in `docs/superpowers/plans/2026-10-23-master-plan.md`.

---

## 1. Intent

agy's prompt filter (Google's) refuses some prompts outright: about 6 s, 0 tokens, a refusal text instead of a reply. The runner already reads that as reason `blocked`, and every stage retries a blocked prompt with less context. For most lines that is enough. D.C.5 #3366 is the exception: Escalate's prompt for it is blocked at every step of its ladder (50 before and 16 after, 10 and 3, 10 and 3 with no characters block), so every run spends four blocked calls on it, ends with `Runner error: blocked by agy's prompt filter` and asks again next run with the same result.

The spike on 2026-10-28 (AGENTS.md, Escalate known limits) found a whole-prompt classifier at its threshold. Neither the template wording nor any one field causes it, and the verdict changes with the window in no order: 0 before and 0 after was blocked, 3 before and 0 after passed, 10 and 0 was blocked, and 0 and 0 with no characters block passed. So smaller windows help sometimes, and nothing below the provider is sure.

This part does two things for Escalate:

1. Two more ladder steps below today's 10 and 3 floor, so a blocked line gets more chances at an answer.
2. When even those are blocked, a final "Blocked by prompt filter" result, saved once on the line and shown in Needs you, instead of a `Runner error` that is retried every run.

### 1.1 Goals

1. A line blocked at every step today either gets an Escalate answer on a smaller window, or is marked blocked once and is not asked again until its text changes.
2. The owner can tell a blocked line from one the agent judged, and knows what to do with it.
3. An answer made with a thin window says so, so the owner and Spot-check can weigh it.

### 1.2 Non-goals

- **Other stages.** Draft, review, fluency and auto-fix keep their ladders and their failure reasons. Their ladders already go down to no history and no characters block, and on D.C.5 they rescued every blocked line so far; only Escalate has left a line stuck.
- **A fallback runner on another provider.** It needs a non-Google key, a runner slot and routing: a part of its own if more blocked lines pile up.
- **Script search for agy (M4b).** Parked by the owner on 2026-10-28.
- How to render ロリ. That is the owner's translation call, made as a glossary entry.

### 1.3 Anti-goals

- Disguising or rewording the text to get past the filter (fragile, and against Google's terms).
- A blocked line accepted, or counted as reviewed or polished.
- A blocked mark that throws away the reasoning an earlier stage left on the line.

## 2. The ladder

Escalate's blocked steps (`ESCALATE_STEPS`) gain two steps after the three it has:

| Step | Lines before | Lines after | Characters block |
|------|--------------|-------------|------------------|
| 1 (today) | 50 | 16 | yes |
| 2 (today) | 10 | 3 | yes |
| 3 (today) | 10 | 3 | no |
| 4 (new) | 3 | 0 | yes |
| 5 (new) | 0 | 0 | no |

- Steps 4 and 5 are the only Escalate requests under the 10 and 3 floor. The first request and the budget trimming keep the floor as today.
- A step's window is exact: the budget trimming never cuts a step's window below what the step asks for. A step that is still over budget fails as too long, as today (steps 4 and 5 are smaller than step 3, so in practice they fit).
- Step 5 still carries the target line, its flags and QC issues, the style guide and the glossary. Only the neighbouring lines and the characters block are gone.
- Each step writes the usual "blocked the prompt. Retrying line #N with <label>" note in the Activity log. The labels are "3 lines before and 0 after" and "no context and no characters block".
- The ladder of every other stage (`BLOCKED_STEPS`) is unchanged.

**An answer from step 4 or 5** (keep, rewrite, flag, or the flag a note-less reply becomes) has a sentence appended to its note: "(Answered with 3 lines before and 0 after.)" or "(Answered with no context.)". The note is stored that way in the `AiResponse` and in the escalate flag when there is one, so it shows in History, Needs you and the Activity log. Answers from steps 1 to 3 and from the first request are unchanged.

## 3. Blocked at every step

When step 5 is blocked too, the line gets a **blocked** result instead of a failure. In the same transaction as the rest of the chunk's save, and only if the line is still `drafted` and its translation is still the text that was sent (the rule `apply_escalate` already uses):

- An `AiResponse` with stage `escalate`, action `blocked`, the runner's author, the job and the note below.
- A flag entry `{"stage": "escalate", "kind": "blocked", "author", "note", "created_at"}` added to the line's flags. Unlike an escalate flag, it does **not** remove the line's review or fluency flags: the blocked result judged nothing, and those flags hold the only reasoning on the line. An earlier blocked flag on the line is replaced, so a line holds at most one.
- A decision event in the Activity log (Escalate stage, the line id, the note), worded "Blocked #3366: agy's prompt filter refused every window".
- No `Failure`: nothing goes to `job.log`, so Needs you shows no `Runner error` for it, and a blocked line alone does not end the run `done_with_errors`.

The note reads: "agy's prompt filter refused every prompt for this line, down to no context. Shorten or reword it by hand, add a glossary entry for the term that trips the filter, or approve it."

If the line changed while the calls were out (a person edited or approved it), nothing is written, as for any Escalate answer.

**The blocked flag is never sent to the runner.** `build_escalate_request` leaves flags with `kind` `blocked` out of the line's `flags` list. The flag is not a doubt about the translation, and its note names the prompt filter, which is extra text for a classifier that sits at its threshold on exactly these prompts. Selection is unchanged: a line whose only flag is the blocked one is still selected when it is re-asked (section 4).

## 4. Not asked again until the text changes

No new rule is needed. `needs_escalation_filter` treats any escalate `AiResponse` newer than the line's newest non-escalate revision as answered, so the blocked line is skipped by later runs. It is asked again when:

- a new non-escalate revision lands on it (auto-fix, review, fluency or a Re-translate),
- a Spot-check send-back is newer than the blocked answer, or
- a run uses `escalate_again`.

The gates count only an escalate `kept` or `rewrote` answer (`needs_review_filter`, `needs_polish_filter`), so a `blocked` answer never stands in for a review or a polish, and the flag keeps the line out of the acceptance pass anyway.

The blocked flag goes away with a later Escalate keep or rewrite (they clear the `escalate` stage's flags), a later Escalate flag (which replaces the agent flags), a Re-translate (`save_translation` clears agent flags), or the owner's edit or Approve (which clear every flag).

## 5. What the owner sees

- **Needs you:** a flag whose `kind` is `blocked` gets the reason label "Blocked by prompt filter" (instead of "Flag"), in a new reason group `blocked` placed right after `flag` in `REASON_GROUPS`. The chip and its count come from the server as for every group. The tone is crimson (the default in `reasonTone`), since the agent could not judge the line. The detail shows the note.
- **All lines inspector:** the Flags block shows it as it shows any flag.
- **History:** the `blocked` answer shows with the title "Blocked by prompt filter" (one entry in `ACTION_TITLES`) and its note.
- **Activity log:** the five retry notes, then the decision event, under the Escalate chip.
- **Run summary:** `summary["escalate"]` gains `"blocked"`, counted from the `AiResponse` actions like the others, and the info line reads "Escalate: 5 lines, 1 kept, 3 rewritten, 0 flagged, 1 blocked". `flagged` does not include blocked lines. Review and fluency summaries are unchanged.

## 6. Testing and the field check

Unit tests: the five Escalate steps in order with their exact windows; the trim not cutting a step's window; other stages' ladders unchanged; the note sentence on answers from steps 4 and 5 (including a note-less reply saved as a flag) and not on earlier ones; the blocked result writing the `AiResponse`, the flag and the event, keeping a review flag, replacing an older blocked flag, writing nothing to `job.log`, and writing nothing on a line that changed; the run status with only a blocked line; the line skipped by the next selection and selected again after a new auto-fix revision, a Spot-check send-back and `escalate_again`; the gates not accepting it; a later keep clearing the flag; the Needs you label and group count; the summary count and line; the History title.

**Field check on D.C.5** (Escalate `agy-gemini-high`): run Run pipeline by API on file 29 with `escalate_again`, so Escalate asks #3366 again.

- If a new step answers, the Activity log shows the retry notes down to that step, History holds the answer with "(Answered with ...)" in its note, and a rewrite is accepted if QC-clean.
- If every step is blocked, Needs you shows #3366 under "Blocked by prompt filter" with the note, the run is not `done_with_errors` because of it, and a second run on file 29 with no option selects 0 lines for Escalate.

The spike passed #3366 at 3 before and 0 after, so the first case is the likely one, and the blocked path may then rest on unit tests. The filter is not consistent, so the report says which case happened. Check the Needs you chip, History and the summary line in both themes for whichever case it was.

**Done when** (from the master plan): #3366, or another line blocked at every step, either gets an Escalate answer on a lower step or shows once as "Blocked by prompt filter" and is not asked again until its text changes.

## 7. Known limits

- A line blocked at every step in draft, review, fluency or auto-fix still fails as today (`Runner error`, `Review failed`, `Fluency failed`) and is retried every run.
- An answer from step 4 or 5 decides with little or no context and may be worse; its note says so, and History and Spot-check are the net.
- A blocked line now costs up to six blocked calls in a run. The run-wide blocked streak (30) still counts every blocked call and is still reset only by a reply, so it halts a run after about five fully blocked Escalate lines in a row; the line in flight then gets a `Runner error` (asked again next run) instead of a blocked mark, and the lines marked before the halt keep theirs. This is on purpose: if agy started blocking every prompt (an account or service problem), a streak that a blocked mark reset would mark every Escalate line blocked for good, and they would not be asked again.
- If auto-fix later clears the QC issue of a blocked line, the blocked flag stays until Escalate answers again (it re-asks, because of the new revision) or the owner approves. With no escalate runner set, it stays in Needs you.
- The filter's verdict varies between calls, so a blocked line might pass on a later try. It is not retried on its own; `escalate_again` or a change to the line asks again.

## 8. Calls made without the owner (check these)

- The blocked flag keeps the review and fluency flags, where an escalate flag replaces them (section 3).
- A blocked line does not count as a run error (section 3).
- The blocked flag is left out of Escalate's request; selection still takes the line (section 3). Found by the builder check.
- The blocked streak is unchanged and a blocked mark does not reset it (section 7). Found by the builder check.
- The new reason group sits after `flag` and is crimson (section 5).
- The wording of the note, the event and the "(Answered with ...)" sentence.

Left to the builder: how the step reaches the save (the request, the result or the ladder), how an exact window is expressed for steps 4 and 5 (today `window_caps` derives the lines after from the lines before and applies the floor), and whether the decision event uses kind `flagged` or a new kind (a new kind must be added to `DECISION_KINDS` and read right in the Run log and the Logs page).
