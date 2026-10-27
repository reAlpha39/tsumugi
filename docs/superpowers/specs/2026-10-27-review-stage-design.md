# Review stage (M3a)

**Design Specification**
**Date:** 2026-10-27
**Status:** Draft, waiting for the owner's approval
**Extends:** the v1 spec (`2026-10-21-game-translator-design.md`: 5.2 for the stage, 5.5 for the prompt variables and the reply format, 3 for `AiResponse` and flags, 6 for the Run screen). Everything not mentioned here stays as the v1 spec says. The part's place in the plan is M3a in `docs/superpowers/plans/2026-10-23-master-plan.md`. It builds on M2f (Auto-fix) and carries over M2f's "name every stage" item for the Run header and strip.

---

## 1. Intent

QC cannot see a translation that reads well and is wrong. M2f showed it: the repairs invented the nickname "Prez" (#2839) and dropped "trying to" (#3366) and "you two" (#1325), and all three were accepted. 3,553 D.C.5 lines are accepted and no agent has compared them with their Japanese. Review is the only stage that does: it reads each drafted line against its source and keeps it, rewrites it, or flags it for the owner, each with a note. M3a adds the stage to Run pipeline, shows its flags, and makes the Run header and strip name every stage.

### 1.1 Goals

1. One Run pipeline press reviews every unreviewed `drafted` line against its source, with no per-line approval.
2. A rewrite applies by itself. History keeps the old text and the note says why.
3. A flag puts the line in Needs you with its note, and a flagged line is never accepted automatically.
4. In a run that has a review stage, no line is accepted without a review result, and that includes the lines auto-fix repaired.
5. The Run header and strip name the current stage for every stage.
6. The status `reviewed` reads "Edited" in the UI, so it no longer collides with the AI `review` stage.

### 1.2 Non-goals

- Smoothing English that is accurate but stiff: that is Fluency (M3b). Review fixes accuracy only. This narrows the v1 spec's "and fixes awkward English" (my call).
- The cultural guard (M3b), escalate, the wide context and the script search (M3c, M4b), Prompt Studio (M3d), the API key in the runner form (R1).
- A one-line review shortcut or button (not asked for; add later if wanted).
- Renaming any stored id: `Line.status` values, stage names, `stage_runners` keys and revision stages stay as they are.

### 1.3 Anti-goals

- Churn: a reviewer that rewrites lines that were fine costs tokens and adds new drift. The prompt defaults to keep.
- A rewrite that breaks QC unseen. QC runs on every rewrite and Auto-fix repairs it (see 2 and 4).
- Review overwriting human work. It never touches `reviewed` or `approved` lines, and never replaces text a person changed while the call was out.

## 2. Where it runs and which lines

Order inside Run pipeline: speaker naming, the draft job, the **review** stage, the auto-fix stage, a second short review pass over the lines auto-fix repaired in this job, the acceptance pass. Today it is draft, auto-fix, acceptance (`run_pipeline`). The second pass exists because auto-fix is the stage known to drift (M2f's "Prez", and the lost "trying to" and "you two"). It is the same stage with the same runner and template, so it adds no row or prompt. A rewrite or flag from it is not auto-fixed again: a QC issue it causes ends in Needs you (my call, taken when the owner asked for my recommendation). The stage reuses the existing chunk loop, retry ladder, failure streaks, and Pause and Stop checks. Chunk numbering continues the job's, as it does for auto-fix.

The stage is optional: it runs only when the project has a review runner (see 5). A Stop, or a halt of the draft job, skips it as today. A halt inside the stage ends the run `failed`, and acceptance does not run ("nothing was accepted", like a halt in the draft job), because accepting unreviewed lines in a run that has review would defeat the stage (my call).

**A line needs review when** it is `drafted`, has a translation, holds no flag, its source parses, it is inside the run's scope, and it has no `review` `AiResponse` newer than its newest `draft` or `autofix` revision. Consequences, all intended: a freshly drafted line is reviewed; a Re-translate makes a line unreviewed again and clears its review flags (see 4); an Auto-fix repair makes it unreviewed again, which is what the second pass picks up; a run that was halted leaves its unreviewed lines for the next run; a line Spot-check sent back (it holds a flag) is skipped. A pass reviews a line only when it needs review, which is also how a resume works. The second pass takes only lines that have a `fixed` auto-fix `AiResponse` in this job and still need review.

`options.review_accepted` (new, default false) adds `accepted` lines to the selection, with the same predicate. This is how the 3,553 accepted D.C.5 lines get their first review, and it is repeatable and cheap: a second run skips what a first one reviewed. To review everything again after a style guide change, the owner uses the existing `include_drafted`, which re-drafts, which makes the lines unreviewed. To review again **without** re-drafting (tuning the prompt, repeating the field check), `options.review_again` (new, API only, default false) ignores earlier review results; it still skips flagged and human-locked lines (my call). A changed default template reaches an existing project only when its `review` row is absent, because the seed runs when no active row exists. While tuning, the field check deletes the row and the seed re-creates it; Prompt Studio (M3d) replaces that (my call).

**Acceptance.** When the review stage ran in the job, the acceptance pass skips a line that needs review (a chunk of it failed, say). It stays `drafted`, clean and unflagged, and the next run reviews it. The run's last info event counts these lines.

**A line whose review keeps failing** is shown, not hidden: Needs you lists a `drafted` line that needs review and whose review chunk failed under a new reason group, `Review failed`, with the error as its message. It carries no flag, so the next run retries it by itself, and Approve as is accepts it (my call, taken when the owner asked for my recommendation). `needs_you_filter` and the failure lookup extend to drafted lines for this; today a failure shows only for a line with no translation. The reason group goes into `REASON_GROUPS` so its chip and count work like the others.

## 3. What is sent and what comes back

Per line: id, speaker, the masked source, the current translation (masked, `[[Tn]]` placeholders as in the draft prompt). Per chunk: the style guide, the characters and glossary blocks and the history and preview lines, built by the draft stage's own builders, so a reviewer sees the scene around the line (builder may pick a smaller chunk than the draft's if the prompt grows). The default template is seeded as stage `review`, the way the auto-fix template was.

The prompt tells the reviewer to compare meaning, names, who is speaking, tone, character voice, honorifics, the glossary and the style guide with the Japanese, to keep any line that is accurate even if it could be phrased better, to rewrite only to repair a real error (dropped or invented meaning, wrong subject or voice, a glossary or style guide violation) and keep every placeholder, and to flag what it cannot settle alone (an ambiguous subject, a possible mistranslation, a wordplay choice). The reply is the v1 shape, `{"<id>": {"action": "keep" | "rewrite" | "flag", "text": "...", "note": "..."}}`. A note is optional except on `flag`. An unknown action, a rewrite without text, or a flag without a note counts as a missing entry, and the existing missing-id retry applies. A rewrite whose text equals the current translation is a keep. Today `parse_reply` drops an entry that has no text, and keep and flag have none, so the review parse is its own path.

## 4. The save

For each reply, a line is written only if it is still `drafted` (or `accepted`, with `review_accepted`) and its translation is still the text that was sent. A person's edit, approval or Re-translate while the call was out wins, and no row is written.

- **keep:** an `AiResponse` (stage `review`, action `kept`, the note). No revision.
- **rewrite:** unmask as `save_translation` does, a `Revision` (stage `review`, the runner's author), set the translation, status `drafted` (an accepted line goes back), `apply_qc`, and an `AiResponse` (action `rewrote`, the note, `revision_id`). There is no strict-subset guard: the stage's job is meaning, and the new issues QC finds are repaired by the auto-fix stage that follows, or end in Needs you. `qc_ignored` is kept, as in auto-fix, so a warning the owner dismissed stays dismissed (my call).
- **flag:** one entry added to `Line.flags` (`stage` `review`, author, note, `created_at`), status `drafted` (an accepted line goes back, as a Spot-check Send back does), and an `AiResponse` (action `flagged`, the note). A human edit or approval clears flags, as v1 says. A new `draft` revision (Re-translate, or a re-draft with `include_drafted`) clears the line's **review** flags too, because their note was about the old text; a Spot-check "Sent back" flag stays, since it is the owner's verdict (my call; today `save_translation` leaves flags alone, so it gains this one rule).

Needs you already lists any non-Spot-check flag under the reason group `Flag`, and `accept_clean` already refuses flagged lines, so neither needs new rules. The chip label stays `Flag` (my call).

## 5. Runner and Settings

The stage has its own slot, `stage_runners["review"]`, with **no fallback to the draft runner**: review doubles the tokens of a run, so a project that never chose a review runner behaves as it does today. This differs from auto-fix, which falls back, and from what I first suggested in chat (my call, after reading `runner_for` and the optional-stage rule in the v1 spec). agy works for the stage, so no API runner and no R1 are needed. Settings, Pipeline gets a third row, Review, with the first option "Off (skip review)"; the choice saves at once like the other rows. The Draft row's hint says it is also the default for Auto-fix and for Setup. Starting a run resolves the review runner too: a set but missing runner or a bad agy path refuses the run with a 409 before a job exists. Existing projects get the `review` template seeded the way auto-fix's was.

## 6. Run screen

- **One stage list for the header and the strip.** The strip shows the stages the run actually has, in order, each with its count and the current one highlighted (done stages get the check): Draft, Review, QC, Auto-fix, Re-review. Review and Re-review (the second pass) appear only when the project has a review runner, and Re-review only when auto-fix repaired lines. A run that drafted nothing (review of accepted lines) shows no Draft item, and Re-review shows a line count, not "n of m", because its `AiResponse` rows are the first pass's stage (found while planning M3a2). The header says "Running, review stage" and so on. The strip's stage counts come from the job; how the current stage is stored is the builder's call, with one constraint: `Job.stage` is `draft` for the whole job today, and `select_lines` raises on any other value, so the Logs page, pruning and resume must keep working.
- **Activity log.** `stages.ts` gets a `Review` entry (indigo, as Draft; ochre stays for Needs you). A rewrite is a `rewrote` event with its note and `data.diff = {before, after}`, which the Decisions row already renders; a flag is a `flagged` event with its note; kept lines appear in Verbose as counts. The `flagged` kind is also the auto-fix "kept as it was" event; the stage chip tells them apart (my call).
- **End of stage.** An info event, "Review: 120 lines, 104 kept, 11 rewritten, 5 flagged", also stored as `summary["review"]` with the counts. Run counters count distinct lines across stages, as M2f decided.
- **Run pipeline option.** One checkbox next to Run pipeline, "Also review lines already accepted", sends `review_accepted`; shown only when a review runner is set (my call; builder places it).
- **Lines.** The All lines grid already marks a line that has flags (flag icon) and one that has an AI note (note icon, the latest note on hover), so nothing is built there; the inspector gains a Flags block listing each flag with its note (found while planning M3a2). Needs you shows the flag note under "Why it's here", as it does for a Spot-check flag.

## 7. Labels

The pill for status `reviewed` in All lines, its filter chip and any other place that shows the word read **Edited**. The stored value `reviewed` does not change, so no migration. The Patch page already says "edited by you". Stage names stay Draft, Review, Fluency, Auto-fix, Escalate; status labels stay Drafted, Accepted, Edited, Approved. Docs keep saying `reviewed` for the stored value.

## 8. Tests and the field check

Tests first. Each branch gets a passing and a failing test: keep, rewrite, flag; each invalid entry; a rewrite equal to the text; a human edit while the call is out; a locked line untouched; an accepted line rewritten and flagged under `review_accepted` and going back to `drafted`; the needs-review predicate (fresh draft, Re-translate, auto-fix revision, flagged line, halted run); the second pass takes only the lines auto-fix repaired in the job; Re-translate clears a review flag and keeps a Spot-check one; a line whose review chunk failed shows in Needs you as `Review failed` and is retried by the next run; acceptance withheld from an unreviewed line, and from a repaired line whose second review failed; no review runner means no stage and no strip item; the run order; the label rename.

Model behavior cannot be unit-tested, so the field check on D.C.5 uses a bounded scope (a few files, `review_accepted` on, a review runner set). It is expected to catch #2839, #3366 and #1325 (my target, not a promise), to leave most lines kept, and to show a rewrite in Decisions with note and diff and a flag in Needs you with its note, in both themes. The cost of the whole game would be about as long as the draft (about 90 minutes on agy), so it is not run in full.

## 9. Left to the builder

The prompt wording, chunk size, how the blocked-prompt ladder trims a review request, where the strip's counts come from, the icons' exact look and the checkbox's place. Split into two plans if it grows past about 8 tasks: M3a1 (the stage, parser, save, order, acceptance rule, Settings row) and M3a2 (the strip and header, log, flags UI, label, checkbox) (my call).
