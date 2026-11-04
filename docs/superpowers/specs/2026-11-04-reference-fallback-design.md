# Fallback runner for Reference runs

**Design Specification**
**Date:** 2026-11-04
**Status:** Approved by the owner, 2026-11-04 ("lgtm"), from the recommendation given in chat.
**Extends:** the Pipeline fallback (`app/translation/pipeline.py` `_fallback_for`, `_try_fallback`) and the U4 settings spec (`2026-11-04-pipeline-runners-settings-design.md` §2, §2.1). Everything not mentioned here stays as those say.

---

## 1. Intent

A Reference run (`POST /prepare`, `app/translation/prepare.py` `run_prepare`) proposes glossary terms, characters and a style guide. It uses the Reference runner (`stage_runners.prepare`), or the Draft runner when that is unset. When a request fails, it is retried once: a prompt blocked by a filter is retried with fewer samples, any other failure as two halves (`_run_batch`). If that retry fails too, the request's candidates get no proposal and the failure is logged; three batches in a row that yield nothing halt the run (`FAILED_LIMIT`).

The Pipeline already has an answer to this: the project's one Fallback runner takes a piece over once when the stage's runner was blocked or failed after its retries. Reference runs do not use it. This part makes them use it, so a run on a runner that hits a prompt filter (agy on Gemini) still proposes terms instead of dropping them.

### 1.1 Goals

1. A Reference request that fails after its own retry is sent once to the project's Fallback runner.
2. The run's log says when and why the fallback was used; a proposal answered by the fallback says so in its note.
3. No new setting: the existing `stage_runners.fallback` slot serves both Pipeline and Reference.

### 1.2 Non-goals

- A separate fallback slot for Reference.
- A fallback for a fallback (chains).
- Changing what happens when the Reference slot is empty (it still uses the Draft runner).
- Speaker naming (`POST /name-speakers`, and the naming step at the start of `run_pipeline`). It keeps its current runner and behaviour.
- Changing the Reference retry itself (fewer samples on a block, halves otherwise).
- Resending the unparsed candidates of a partly answered batch (the pipeline's `_resend_missing` has no Reference counterpart yet).

## 2. Behaviour

### 2.1 Which fallback

The Reference run reads `stage_runners.fallback` at start, in `start_prepare` (`app/api/setup.py`), the same way `api/jobs.py` does for a pipeline run:

- Unset or empty: no fallback, behaviour unchanged.
- Set but the runner cannot be built: the route answers 409 with `no fallback runner` (or the `AgyPathError` text), as `api/jobs.py` does. `RunHeader.tsx` already maps `no fallback runner` to a message. Whether the Reference page shows that message the same way is left to the builder; it must not show a raw status code.
- Set to the same runner as the one the Reference run uses (by name): no fallback, as `_fallback_for` rules for a pipeline stage. Reuse `_fallback_for` if it can be imported without a cycle; otherwise apply the same name check.

### 2.2 When the fallback is called

Per request (a batch, or one half of a split batch), after the Reference runner's own attempts are spent:

1. First try on the Reference runner (unchanged).
2. One retry on the Reference runner (unchanged): blocked means the same batch with fewer samples; anything else means two halves.
3. Each request of step 2 that still yields nothing (an error, an empty reply, or an unusable reply) is sent once to the fallback.

What the fallback receives (my call): the request for that same part of the batch, built with the full sample count (`blocked=False`). For a blocked batch the part is the whole batch; for a split batch it is the half that failed. The fallback is called once per failed part, never split further and never retried on a block.

**A reply that yields no proposal counts as failed** (owner's choice, 2026-11-04). Today `_harvest_of` marks every glossary or character reply usable, even when no candidate in it parses, so such a batch is neither retried nor sent anywhere and it resets the `FAILED_LIMIT` streak. From this part on, a glossary or character reply in which no candidate parses (zero proposals, pending or declined) is unusable: it goes through the retry, then the fallback, and counts toward `FAILED_LIMIT` if all fail. This changes behaviour with Fallback off too, on purpose. A reply in which some candidates parse stays usable; the unparsed rest are not resent (non-goal). The style guide keeps its rule: an unparseable reply is unusable, a "no change" reply is usable.

A part the fallback answers counts as usable for `FAILED_LIMIT` exactly as a Reference-runner answer does. A part the fallback also fails is logged as failed, as today, with both errors in the message (my call, mirroring `pipeline._failure`): `Request failed: <reference error> (fallback <name> also failed: <fallback error>)`.

### 2.3 Concurrency

Calls to the fallback are capped by the fallback runner's own `max_concurrency`, through one `threading.Semaphore` per Reference run, as `pipeline._carry_fallback` does. The Reference workers' pool size stays the Reference runner's `max_concurrency`.

### 2.4 Stop, halt and crash

A fallback call obeys the same rules as any Reference call: no call starts once the run is halted, crashed or stopped (`_ask` raises `_Stopped`), and a Stop during the call writes nothing of that batch. The fallback's child processes are tracked by the existing `procs.owned_by` scope in `_work_batch`, so Stop kills an agy fallback too.

### 2.5 What is recorded

- **Job log.** Before each fallback call, one event of kind `fallback` on the prepare stage (`record(..., PREPARE_STAGE, "fallback", ...)`), with `data = {"kind": "blocked" | "failed", "fallback": <name>}`. The text names the runner, what it was asked and why, in the pipeline's wording:
  - blocked: `<runner> blocked the prompt for <what>. Sending it to <fallback>`
  - failed: `<runner> still failed on <what> (<error, first 120 chars>). Sending it to <fallback>`
  `<what>` describes the part: for glossary terms and characters the count and kind (`12 glossary terms`, `3 characters`), for the style guide `the style guide`. The exact phrasing is the builder's.
  `EventRow.tsx` already colours a `fallback` event.
- **Proposal note.** A proposal whose reply came from the fallback gets the pipeline's sentence appended to its note, after the model's own note and one space: `(Answered by <fallback>: <runner> blocked the prompt.)` or `(Answered by <fallback>: <runner> failed.)`. This applies to declined proposals too. No new column.
- **Job summary.** `summary.runners` records the fallback beside `prepare` (`{"prepare": ..., "fallback": runner_record(fallback)}`) when one is in use, and `job.options` gets `"fallback": true|false`, as a pipeline run does. Whether the Reference page or run header shows the fallback is left to the builder; no new UI is required.
- **Reply event.** A fallback reply gets the usual `reply` event (tokens, latency, cost) through `_record_reply_event`; its text names the fallback runner (my call), e.g. `Reply in 4.2 s from <fallback>`. Its `data` carries `"fallback": true` (my call), so `events.stage_figures` books its tokens and cost under the fallback runner, not the Reference runner, on Overview.

### 2.6 Smaller rules (my calls, from the builder check)

- **Which error decides.** When the first try and the retry fail differently, the retry's error decides the event `kind`, the note sentence and the "also failed" text. An empty or unusable reply (no `RunnerError`) is `kind: failed` with the text `empty reply`, as `_log_failed_request` writes it today.
- **Batch Draft runner.** When the Reference slot is empty and the Draft runner is a batch runner, `_fallback_for` rules the fallback out; Reference follows that rule.
- **409 even when unused.** A set but unbuildable Fallback answers 409 at start even if `_fallback_for` would then rule it out, as `api/jobs.py` does.
- **Assistant.** The assistant's prepare tool (`assistant/tools/run_control.py`) calls `start_prepare` and passes the new 409 through unchanged.

## 3. Settings copy

The Fallback row's description in `PipelineStages.tsx` (U4 §2) says it "Takes over a line". It now also covers Reference requests. My call for the new text: "Takes over in two cases, in a run or on Reference: the runner was blocked by a prompt filter, or it failed after its retries. Put it on another provider, so the same block does not stop it too." The builder may shorten it; it must name Reference.

## 4. Tests

Backend, in the existing prepare tests with fake runners:

- Fallback unset: a request that fails twice is logged as failed, no fallback event (today's behaviour).
- A glossary or character reply where no candidate parses is retried, then sent to the fallback, and counts toward `FAILED_LIMIT`; a reply where one candidate parses is not retried. A declined proposal counts as parsed.
- Blocked twice on the Reference runner: the fallback is called once with the full sample count; its proposals carry the `(Answered by …: … blocked the prompt.)` note; one `fallback` event with `kind: blocked`.
- Failed twice (split into halves): only the failing half goes to the fallback.
- Fallback also fails: logged once with both errors; counts toward `FAILED_LIMIT`.
- Fallback answers: the failed-in-a-row streak resets.
- Fallback is the same runner as the Reference runner: not called.
- Stop during the fallback call: nothing of that batch is written.
- The semaphore caps fallback calls at the fallback's `max_concurrency` (a fake runner that counts overlapping calls).
- Route: `stage_runners.fallback` set to a missing runner answers 409 `no fallback runner`; the job's `summary.runners.fallback` and `options.fallback` are set when a fallback is in use.

Frontend: the Fallback description test updated to the new copy.

## 5. Field check

On `dc5` (Windows box): Reference runner `agy-gemini-low`, Fallback an API runner. Start a Reference run; when agy blocks or fails a request, the log shows the fallback event and the proposal on Reference shows the "Answered by" note. Stop once during a fallback call. Then set Fallback to Off and confirm the run behaves as before.

## 6. Left to the builder

- Where the fallback step lives in `prepare.py` (`_retry`, `_ask`, or a new helper), as long as `prepare.py` does not grow a copy of the pipeline's fallback path beyond what is needed.
- Whether `_fallback_for` is moved to a shared module to avoid an import cycle.
- The exact log wording within the shapes in §2.5.
