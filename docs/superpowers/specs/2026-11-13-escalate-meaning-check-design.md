# Escalate meaning check (overflow and glossary QC, Part E)

Escalate is the last stage, and nothing reads its rewrite against the Japanese afterwards (`docs/known-limits.md:78`). Its only test is mechanical: QC must make progress, or add no new issue on a flagged line (`backend/app/translation/escalate_apply.py:152-163`). Owner ruling 3 of `specs/2026-11-12-overflow-and-glossary-qc-design.md` schedules the fix: Review reads each Escalate rewrite and may keep or flag it, never restore. A flag sends the line to Triage. This spec says where that check runs, what it sends, what each answer does, and how it is measured before it ships.

## What E is still for after Part B

Part B gives Escalate the rejected Auto-fix candidate and the re-review's note. On seven restore states it kept the named fact 21/21 with the block against 12/21 without (`docs/records/2026-11-12-restore-feedback-results.md`). So the case that motivated E, Escalate repeating a loss a restore named (#27079 in job 35), is now mostly caught upstream. E is still the only meaning check for:

- Escalate rewrites with no restore behind them: flagged lines and lines failing QC that never went through a re-review restore. These are most of the 22 rewrites in job 34; Part B reached only 5.
- Losses the restore note did not name. The block names one fact; the rewrite can drop another.
- Rewrites from the small ladder steps that answer with little or no context (`docs/known-limits.md:81`: #3366's step-4 rewrite dropped "trying to" again).

## Goals

- Every Escalate rewrite in a run with Review On is read by Review against the Japanese before the run accepts it.
- Review can keep the rewrite (accepted as today) or flag it (Triage, rewrite stays). Nothing is restored or rewritten.
- A rewrite whose check did not happen is not accepted unchecked.

## Non-goals and anti-goals

- No restore. A restore brings back the overflowing or failing text, which Escalate would get again: a loop.
- No second Escalate, no Auto-fix after the check, no rewrite by Review.
- No change to Escalate's prompt, selection or save. Escalate keeps or flags exactly as today.
- No new runner slot, setting, template, template variable or table.
- No per-line approval as the main path: a keep is accepted automatically, only a flag reaches the owner.
- No check of Escalate keeps (nothing changed) or of lines Escalate flagged or marked blocked (already in Triage).

## Decisions

### 1. Where it runs: a Review pass at the end of the pipeline, on the Review runner

A new pass of the Review stage runs in `run_pipeline` after the Escalate block (`backend/app/translation/pipeline.py:2330-2344`) and before the final `_finish_pipeline` (`pipeline.py:2346-2358`), when `review_runner is not None`. It uses the same `run_job(stage="review", ...)` call as the re-review (`pipeline.py:2313-2328`) with a new mode in place of `repairs_only`, the run's Fallback runner and quota gate (`**fb`), and is settled by `_settle_stage` (`pipeline.py:2025-2052`).

It runs whether or not Escalate ran in this run, so a line left unchecked by an earlier Stop or failure is checked by the next run (decision 5). With nothing selected it records `{"selected": 0}` and the strip leaves it out, as every queued stage does (`pipeline.py:1540-1543`).

Review Off: no check. Escalate's rewrite is accepted as today and the known limit stays for that project (it narrows to "with Review Off"). Why the Review slot and no own slot: the check is Review's job (compare meaning with the Japanese), the ruling says "Review reads", and a new slot is a new setting (anti-goal).

### 2. Selection: drafted lines whose newest revision is Escalate's, not yet read by Review

`select_review_lines` (`backend/app/translation/review.py:27-68`) gains a third mode beside `repaired_in_job`. A line is selected when it is drafted, holds a translation and no flag (`review.py:45`), is inside the job scope, parses, and **awaits an Escalate check**: its newest `Revision` has stage `escalate` and no `AiResponse(stage="review")` is newer than that revision. That condition becomes one query helper in `backend/app/queries.py` beside `needs_review_filter`.

The mode skips `needs_review_filter` (`review.py:47-48`), because an Escalate `rewrote` answer counts as a review answer there (`queries.py:119-126`), so the ordinary filter would never pick these lines.

Not scoped to this job (my call): job-scoped selection would leave a line rewritten in a stopped or failed run to be accepted unchecked by the next run's `accept_clean`. The first run after deploy also picks up older drafted, unflagged Escalate rewrites still in scope; these are only lines that failed QC (clean ones were accepted), so the catch-up is small. Measured on live `dc5fl` (read-only, 2026-11-13): 23 lines hold an Escalate revision as their newest with no Review answer after it, and all 23 are already accepted, so the catch-up there is zero and those 23 stay unread by E (it never reads accepted lines). The measured check reads 8 of them as controls and reports anything it flags to the owner.

A line with the owner's Spot-check flag keeps that flag through an Escalate rewrite (`escalate_apply.py:38-40`, `172`), so it is not selected; it is in Triage already.

### 3. Request: the Review request unchanged, as for a line seen for the first time

`build_review_request` (`review.py:71-126`) is reused as is. For a line whose newest revision is Escalate's, `earlier_text` returns None (`backend/app/translation/earlier.py:37-43`: the walk stops at the first revision that is not Fluency or Auto-fix, with nothing collected). So the line goes out without `earlier` and `changed_by`, and the default template applies its first-look rule: default to keep, rewrite only to repair a real error (dropped or invented meaning, wrong subject or voice, glossary or style guide violation), flag what it cannot settle (`backend/app/translation/prompt.py:203`). That is the meaning check E needs. No template change, so no default upgrade, and edited Review templates are used as they are.

Rejected: sending the pre-Escalate text as `earlier` with `changed_by` "Escalate". The template's rule for a change not made by Auto-fix is "restore whenever the current English lost, changed or added anything" (`prompt.py:205`), and a flag-driven Escalate rewrite changes the earlier text on purpose to fix it, so every correction would come back flagged. Also rejected: the box in the request. Review has no `box` variable (`prompt.py:14`), and a box would push it to keep lossy shortenings (Part B spec, decision 3, "Dropped").

The judge is never asked, like the re-review (`pipeline.py:1241`): the pass is started without `**jb`, so `_start` attaches no judge and the request is built with `judge_on=False` (`pipeline.py:1734-1740`). Why: the check cannot rewrite, so a term question has nothing to pick.

### 4. What each answer does

The save goes through `apply_review` (`review.py:138-268`) with a new `check_only` argument:

| Reply | Result |
|---|---|
| keep | `AiResponse(stage="review", action="kept")`, no line change. The rewrite is accepted at the end of the run if QC is clean. |
| flag | The existing flag path (`review.py:224-250`): a `review` flag with the model's note, line stays drafted, rewrite stays the current text. Triage shows it. |
| rewrite | Treated as a flag whose note ends "Proposed: <text>", reusing the branch that already does this for a changed line (`review.py:161-164`). Nothing is written. |
| restore | Treated as a flag with the model's note. No earlier text exists to restore anyway (`review.py:159-160` would drop it as "no result", which here would mean accepted unchecked). |

Why a rewrite or restore becomes a flag and not a keep (my call): under the first-look rule a rewrite means Review found a real error, and a restore means it found something lost. Both are a caught problem. Turning them into a keep would silently accept what was caught; applying them would break the "no rewrite, no restore" ruling.

The flag note is prefixed "After Escalate: " so the owner reading Triage knows which text was judged. The Triage label stays "Flag" (`backend/app/api/lines.py:93`); no new reason group (my call: volume is a few lines per run, and the note says what happened).

A flag has no loop: `needs_escalation_filter` (`queries.py:172-202`) sees Escalate's answer as newer than the line's last non-Escalate revision, so the next run does not escalate the line again unless the owner asks for `escalate_again`.

### 5. Failures: the line is held back, not accepted

A failed or unreadable call, or a line missing from the reply, goes through the normal resend, ladder and Fallback runner steps. If it still fails, it is recorded as a Review failure ("Review failed: ..." in the run log), like any review failure.

Today such a line would still be accepted, because Escalate's `rewrote` counts as a review answer for `accept_clean` (`pipeline.py:1961-1962`, `queries.py:119-126`). So `accept_clean` with `require_reviewed` also skips lines awaiting an Escalate check, and the run's "N lines awaiting review" count includes them (`pipeline.py:1986-2018`). `needs_you_filter`'s review-failed clause (`queries.py:88-91`) also accepts an awaiting line, so a failed check shows in Triage as "Review failed", the same as any other review failure. The next run checks the line again (decision 2).

Why hold back and not accept (my call): a failed check caught nothing, but the point of E is that an Escalate rewrite is not accepted unread. Failures are rare after the Fallback runner, so the added owner work is small. A Stop or halt during the pass leaves the lines drafted and unaccepted, as `_settle_stage` already does for the other review passes.

A Review call that agy's prompt filter blocks at every ladder step is a Review failure like the above. Only Escalate marks "Blocked by prompt filter" (`pipeline.py:1373-1379`), and a line Escalate blocked holds that flag and is never selected.

### 6. Guards

- A line a person edited, reviewed or approved after selection is not touched: `apply_review` returns None unless the line is still drafted and its translation equals the selected text (`review.py:151-153`). Selection itself takes drafted lines only.
- The selected text is the Escalate revision's text by construction, so "the line still holds the Escalate text" is the same equality check.
- Pause and Stop work as in every queued stage: workers poll the job status, and Stop kills the runner's process tree.

### 7. Records

- `AiResponse(stage="review")` with action `kept` or `flagged` and the note (with the answered-by suffix from `with_answered`). History shows it as a Review answer after the Escalate revision.
- Live Logs: the usual Review events (`_record_outcome`, `pipeline.py:1102-1136`), "Flagged #id" with the note, and one summary line from `_record_stage_summary` (`pipeline.py:1779-1816`) labelled "Escalate check", under summary key `escalate_check`.
- Pipeline strip: one item, "Escalate check", after Escalate. That means adding `escalate_check` to `_PIPELINE_ORDER` and an item block in `backend/app/run_strip.py:8` and `:47-49`, and the key, label and text in `frontend/src/types.ts:272`, `frontend/src/components/run/stages.ts` and `PipelineStrip.tsx:14`.

## Tests (each with a passing and a failing case)

- Selection: picks a drafted, unflagged line whose newest revision is Escalate's with no newer Review answer; skips it after a Review answer, after a later revision of any stage, when flagged (Spot-check or blocked), when accepted, outside scope, and an Escalate keep (no revision).
- Selection works across jobs: an Escalate rewrite from an earlier job with no check is selected.
- Request: no `earlier` or `changed_by`, `judge_on` off with the judge configured, an edited Review template used unchanged.
- `apply_review(check_only=True)`: keep records `kept`; flag adds a `review` flag with the "After Escalate: " note; rewrite becomes a flag with "Proposed:" and writes no revision; restore becomes a flag; a changed or approved line gets nothing. Without `check_only` all four behave as today.
- `accept_clean(require_reviewed=True)` skips a clean line awaiting the check and accepts it once a keep is recorded; without `require_reviewed` it accepts it.
- `needs_you_filter` shows an awaiting line with a Review failure; not after a keep.
- Pipeline: with Review On the pass runs after Escalate and before acceptance; with Review Off it does not run; a Stop during the pass accepts nothing; the pass makes no judge call; a keep leads to acceptance, a flag leads to Triage; the next run checks a line a failed call left.
- Strip: the item appears when lines were selected and not when none were.

## Measured check (on copies, serial, by the controller on the owner's box)

**Question:** does the first-look Review flag Escalate rewrites that lost a fact a re-review named, without flagging faithful rewrites?

**Positives** (known losses): the distinct texts that dropped the named fact. These are the live job 35 Escalate rewrite of #27079, plus the distinct Part B current-arm candidates that both assessors marked "named fact not kept" (8 outcomes with text, on #1064, #27079 and #994; fewer once duplicates are merged). Expect about 6 to 9.

**Controls** (faithful): 8 distinct Part B block-arm candidates (both assessors: fact kept, no material loss), picked by a fixed rule before any call.

**The 23 accepted live rewrites** (owner ruling 2): every `dc5fl` line whose newest revision is an Escalate rewrite (23 on 2026-11-13, all accepted unread). Two fresh blind assessors label each against the Japanese before any call. Jointly faithful (no material loss from both) become controls; jointly material become positives; a split label is read and reported but left out of the rule. Any flag E raises on these 23 is reported to the owner whatever the verdict.

**Run:** each text is set as the line's current text on a copy, with an Escalate revision on top, so selection, request and save are the production path on the branch. One line per call, the project's configured Review runner, two repeats: about (8 + 8 + 23) x 2 = 78 calls, fewer once duplicate texts merge.

**Decision rule** (predeclared; numbers are my call):

- E flags at least half of the positive outcomes, and
- E flags at most 6% of the control outcomes, rounded down (2 of 32, or 3 of 62 if all 23 live rewrites are controls). A control flag does not count against E when both assessors, shown its note, say it names a real loss (the control was mislabeled), and
- at most 3% of all outcomes end as failures, rounded up (they hold lines back).

Why these numbers: job 34 had 22 Escalate rewrites. At about 6% false flags, a run of that size sends about one needless line to Triage, which is acceptable owner work. A looser bar is not needed: the current Review template changed none of 137 faithful versions in the 2026-11-09 probes and none of 46 in the fact-focused probe. Half the positives is a modest bar on purpose. Part B's assessors graded these losses minor, not material, so a first-look reviewer that defaults to keep may let some through. Catching half the residual losses at one Review call per Escalate rewrite is still worth shipping.

If the rule fails: stop, record the result, keep the known limit, and do not tune the prompt in this part. The owner then decides whether to try the rejected "earlier English" variant (decision 3).

## Parts and size

1. Query helper and selection mode (`queries.py`, `review.py`), plus the `accept_clean` and `needs_you_filter` changes, with tests.
2. `apply_review(check_only=...)`, with tests.
3. Pipeline wiring: the pass after Escalate, no judge, summary key and label, settle; tests.
4. Strip item: backend and frontend label; tests.
5. Docs: `docs/known-limits.md:78` becomes "with Review Off, nothing re-checks Escalate's rewrite", plus a limit for the first-look check (it does not see the pre-Escalate text). Also the note at `:82` that a keep from the check is what releases the line, and AGENTS.md.
6. The measured check (controller). Merge only if it passes.

## Field check (owner's Windows box, `dc5fl`)

On the next run with Review and Escalate On: Live Logs shows "Escalate check: N lines" after Escalate. Each Escalate rewrite has a Review answer after it in History. A flagged one is in Triage with an "After Escalate: " note and its rewrite as the current text. The strip shows the item in both themes at 896 and 1440 px.

## Left to the builder

The mode's parameter name (it replaces the `repairs_only` boolean's job in `_start`, `_run` and `_record_stage_summary`; an enum of review passes is fine); the query helper's name; the exact note prefix and summary wording (the summary may omit the always-zero "rewritten" and "restored"); the strip item's colour; the check's private storage, following the earlier protocols (IDs and hashes public, raw text private).

## Owner rulings (2026-11-13)

1. The measured check's assessors are Claude Opus subagents in fresh isolated contexts, as for Part B (not native Sol).
2. The check reads all 23 `dc5fl` Escalate rewrites already accepted unread, not only a sample; flags on them are reported to the owner.
3. Spec approved as written above.
