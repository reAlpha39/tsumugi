# Fallback runner (P2)

**Design Specification**
**Date:** 2026-10-30
**Status:** Approved by the owner, 2026-10-30 ("lgtm" to the spec with the builder-check calls in section 7). Direction approved by the owner, 2026-10-30 ("add fallback runner if the default one blocked by prompt / error etc"; "lgtm" to the recommendation: one fallback per project, a blocked prompt goes straight to it with the full prompt, a failure goes to it after the usual retries; "lgtm" to the mockup).
**Extends:** the prompt-filter handling spec (`2026-10-28-prompt-filter-handling-design.md`), the agy hardening spec (`2026-10-24-agy-hardening-design.md`) and the stage specs (review, fluency, escalate). Everything not mentioned here stays as those say. The part's place in the plan is P2 in `docs/superpowers/plans/2026-10-23-master-plan.md`.

---

## 1. Intent

Every stage of Run pipeline talks to one runner. When that runner gives up on a line, the line fails: a `Runner error` in Needs you, retried next run with the same runner and often the same result. Two kinds of giving up matter:

1. **Blocked.** agy's prompt filter (Google's) refuses some prompts. The stages answer with a ladder that strips context until the prompt passes. That costs up to six blocked calls of about 6 s each, and an answer from the bottom steps is made with little or no context: D.C.5 #3366's answer on the 3-before, 0-after step dropped "trying to" again, the drift the re-review had restored, and nothing after Escalate re-checks it. A line blocked at every step still fails (or, in Escalate, is marked `Blocked by prompt filter`).
2. **Failed.** A timeout, a crash, an empty or unusable reply, a prompt too long for agy's command line. The stages retry once and split the chunk down to single lines; a line that still fails stays failed.

A runner on another provider does not share agy's filter or its outages. This part adds one optional **fallback runner** per project that answers the lines a stage's own runner gave up on, so those lines get a full-context answer instead of a failure or a thin-context one.

### 1.1 Goals

1. A blocked prompt is answered by the fallback with the same full prompt, not by the context-stripping ladder.
2. A line that still fails after the stage's usual retry and split is answered by the fallback.
3. Every answer the fallback writes says so: in its note, its History author, the Activity log and the run summary, so the owner and Spot-check can weigh it.
4. A project with no fallback set behaves exactly as today.

### 1.2 Non-goals

- **Prepare, name speakers, Prompt Studio Try it and the assistant.** They keep their own runner and their own failure handling.
- **A chain of fallbacks**, or a fallback per stage.
- **Switching the whole run to the fallback** when the primary keeps failing. The streak halts stay as they are.
- **Retrying a line on the fallback because the primary's answer was poor.** Only a runner failure reaches the fallback; a keep, rewrite or flag the primary made is final as today.

### 1.3 Anti-goals

- Disguising or rewording the text to get past a filter.
- A fallback answer that cannot be told from the stage runner's answer.
- A project with no fallback that spends one more call, or shows one more word, than today.

## 2. Setting

- Settings › Pipeline gains a **Fallback** row under Escalate, with the select `Off (no fallback)` as its default option and every runner listed. The row text: "Answers a line any stage's runner gave up on: a prompt filter block goes here at once with the full prompt, a failure after the usual retries. Pick a runner on another provider", with the meta line "Lines it answers say so in their note and History." (as the mockup).
- Stored as `stage_runners["fallback"]` (my call: it is saved, missing-runner-marked and validated the same way as the other rows, with no new column).
- Any runner kind may be the fallback (an agy runner as the fallback of an API runner is valid for failures).
- At run start, a set fallback whose runner no longer exists refuses the run with 409 `no fallback runner`, as the other optional stages do.
- For a stage whose own runner is the fallback runner (same name), the fallback is skipped: there is nothing different to ask.

## 3. When the fallback answers

Applies to the stages draft, auto-fix, review, fluency (both passes) and escalate, through the shared chunk solver (`_solve` in `pipeline.py`).

### 3.1 Blocked

When the stage runner's first call on a piece (a chunk or a split part) is blocked and a fallback is set:

1. The same request, unchanged (same lines, same window, same characters block), is sent to the fallback. An Activity log event of kind `fallback` says "<runner> blocked the prompt for <lines>. Sending it to <fallback> with the full prompt, N characters".
2. If the fallback answers, its replies go through the stage's normal save path (missing ids get the usual "retrying them alone" call, to the fallback).
3. If the fallback fails (any `RunnerError`, or a reply with none of the asked ids), the stage runs its blocked ladder exactly as today, starting from step 1, and every outcome after that is today's: an answer from a ladder step, the split, a `Runner error`, or Escalate's `Blocked by prompt filter` mark. The fallback is not asked again for that piece or its parts.

So with a fallback set, the order is: stage runner, fallback, stage runner's ladder. Without one: stage runner, ladder (today).

### 3.2 Failed

When the stage runner fails on a piece for any reason other than a block (`failed`, `timeout`, `too_long`, or no reason), not because of a Stop or a streak halt, and a fallback is set:

1. The stage's usual one retry runs first where it does today (reason `failed`).
2. If the piece still fails, the same request is sent to the fallback once, for the whole piece, before any split (full context; `too_long` is the case where an API fallback with no command-line limit helps). Activity log event kind `fallback`: "<runner> still failed on <lines> (<short reason>). Sending them to <fallback>".
3. If the fallback answers, its replies go through the normal save path.
4. If the fallback fails, the piece splits and fails as today, with the stage runner only. A line that ends failed has a failure text naming both: "Runner error: <primary error> (fallback <name> also failed: <error>)".

### 3.3 Once per piece

The fallback is asked at most once per piece the solver is first given (a chunk, or a one-line request), by whichever of 3.1 or 3.2 comes first. Split parts and ladder steps never go to the fallback. If the fallback answers only some lines, the leftovers get the usual "retrying them alone" call, to the fallback; lines still missing after it fail with the usual missing-ids error (no ladder, no split).

### 3.4 What does not change, and streaks

- Pause, Stop and the streak halts are checked before every fallback call as before every ladder call. A Stop during a fallback call ends it the same way it ends a stage-runner call of that kind.
- The fallback call runs on the worker thread that holds the piece. Fallback calls in one run are capped at the fallback runner's own `max_concurrency` (a per-run semaphore), since every worker could hand off at once in a block burst.
- Fallback is a Run pipeline feature only (`POST /pipeline`, which the assistant's `start_run` uses). A direct draft job (`POST /jobs`) neither uses it nor checks it.
- Streaks:
  - The blocked streak counts the stage runner's blocked calls as today, and a fallback answer resets it: a block the fallback rescued is not a reason to halt.
  - The failed streak counts the stage runner's failed and timed-out calls as today, and a fallback answer does **not** reset it: a stage runner that is down still halts the run after its usual streak, instead of spending two timeouts per chunk while the fallback carries the run.
  - A fallback call that fails counts toward the failed streak (a blocked fallback call toward the blocked streak), so a fallback that keeps failing halts the run too.
- Escalate's budget (28,500 characters) and window rules apply to the request before it is sent, so the fallback gets the same request the stage runner got.

## 4. What the owner sees

- **Note.** Every saved outcome that came from a fallback reply (a draft, a repair, a keep, rewrite, restore or flag, and the flag a note-less reply becomes in Escalate) has a sentence appended to its note: "(Answered by <fallback>: <runner> blocked the prompt.)" or "(Answered by <fallback>: <runner> failed.)". It is stored with the note, so it shows in History, Needs you and the Activity log. A reply that had no note keeps having none for the stage's own note-less rules (Escalate's "gave no reason" flag, review's checks); the sentence is added after those rules ran, the same way P1's `answered_with` sentence is. A draft with no note gets the sentence as its note.
- **Author.** The revision and `AiResponse` the fallback's reply writes carry the fallback runner's author and model, not the stage runner's. History shows the fallback's name.
- **Activity log.** The `fallback` events above, a decision kind with its own chip "Fallback" (indigo tint) and filter entry beside the other kinds. Line ids link as in other events.
- **Run summary.** `summary["fallback"] = {"answered": n, "blocked": a, "failed": b}` counts lines the fallback returned an entry for (counted where the reply arrives, whether or not the stage then saves it, keeps it or refuses it), split by why they reached it; it is left out when no line reached the fallback. The Run screen shows "N answered by fallback (a blocked, b failed)" next to the stage results once the run has a count.
- **No new Needs you reason.** A line the fallback answered is saved like any other; a line it could not answer fails as today.

## 5. Tests that matter

- No fallback set: every existing ladder and failure test passes unchanged, and no `fallback` event or summary key appears.
- Blocked, fallback answers: one stage-runner call, one fallback call, no ladder step; the saved note ends with the blocked sentence; author is the fallback's.
- Blocked, fallback fails: the ladder runs from step 1; Escalate's blocked mark still lands when every step is blocked.
- Failed after the retry: one fallback call for the whole piece, before any split; success saves with the failed sentence; on fallback failure the split runs on the stage runner only and the failure text names both runners.
- Once per piece: a split part or ladder step never calls the fallback; partial fallback replies retry the leftovers on the fallback once, then fail as missing.
- Streaks: a fallback answer resets the blocked streak, not the failed one; a stage runner that keeps timing out halts the run although the fallback answers.
- Fallback calls never exceed the fallback runner's `max_concurrency`.
- Stop and streak halt before a fallback call: no fallback call.
- Stage runner equal to the fallback: no fallback call.
- Escalate note-less reply from the fallback becomes the "gave no reason" flag with the sentence appended.
- 409 `no fallback runner` for a missing runner name.
- Settings row: saves `fallback`, shows Missing runner, defaults to Off.

## 6. Left to the builder

- How the fallback's author and sentence travel from the solver to the stage save paths (a field on `Reply` like `answered_with`, or a per-result runner). Every save path that uses `run.runner.author` today must use the answering runner's author.
- Where the `fallback` events and counts are recorded, as long as section 4 holds.
- The Run screen placement of the summary line, matching the mockup's "Run summary" panel.

## 7. Calls I made

- The fallback is stored in `stage_runners` under the key `fallback`.
- When the fallback fails on a blocked prompt, the stage runner's ladder still runs, so the outcome is never worse than today.
- A fallback that is the stage runner is skipped instead of refused.
- One event kind (`fallback`) for both the blocked and the failed hand-off.
- A failure goes to the fallback for the whole piece after the retry and before the split, in one request (cheaper than one call per line after the split, and the case `too_long` needs).
- The fallback is asked at most once per piece; split parts and ladder steps never go to it.
- A dead stage runner still halts the run on its failed streak even while the fallback answers; only the blocked streak is reset by a fallback answer.
- Fallback calls are capped at the fallback runner's own `max_concurrency`.
- Pipeline runs only; direct draft jobs do not use it.
- The summary counts lines the fallback replied to, not lines a stage then saved.

The builder check (sonnet, 2026-10-30) raised seven questions; all are settled above as calls.
