# Draft by OpenRouter batch, and run cost (B1)

**Design Specification**
**Date:** 2026-10-29
**Status:** Approved by the owner, 2026-10-29 ("lgtm" on the spec with section 7). Checked by a builder-check subagent (sonnet); its seven questions are settled as the assistant's calls in sections 3 and 5 (where results come from, a probe as task 0, a stage that fails instead of falling back when most of a batch failed, streaks, the waiting label, no wait cap, cost and latency figures). Direction approved by the owner, 2026-10-29: a `batch` switch on an API runner card (no new runner type; a second card such as `deepseek-batch` is picked in the Draft slot), Draft stage only, and one batch with history sent without English ("option 1"). Cost per run added by the owner, 2026-10-29, after the mockups: a Cost row under Tokens in the Run screen's "This run" card, and the same figure in the Logs run detail and Copy log (section 7).
**Extends:** the v1 spec (`2026-10-21-game-translator-design.md`), the runner key spec (R1, `2026-10-28-runner-key-in-form-design.md`) and the review, fluency and escalate stage specs. Everything not mentioned here stays as they say.

---

## 1. Intent

OpenRouter has a Batch API (`POST /api/v1/batches`, launched 2026-09-22): requests sent together run in the background, usually at about half the per-token price, with a 24-hour window (beta median 7 minutes, 90% within an hour). The first full draft of a game is the job where nobody is waiting: dc5fl holds 29,382 untranslated lines, about 980 chunks of 30. B1 lets the Draft stage send all its chunks as one batch and save the answers when it is done, so a first draft costs about half.

### 1.1 Goals

1. An API runner on an `openrouter.ai` endpoint can be marked Batch. Put in the Draft slot, it drafts the run's chunks through the Batch API.
2. Every answer is saved by the same code as a normal draft (parse, missing-id retry, save, QC, events, History), so a batch draft is indistinguishable afterwards except for its log.
3. A chunk the batch fails or answers badly is not lost: it goes through the normal call path with the existing ladder.
4. The Run screen says what is happening while the batch is out (sent, waiting, how many done) instead of looking stalled.
5. Every run shows what its OpenRouter calls cost, batch or not (section 7).

### 1.2 Non-goals

- Review, Fluency, Auto-fix, Escalate, Prepare, speaker naming and Prompt Studio's Try it in batch. A batch runner put in any of those slots (or reached by Auto-fix's fallback to the Draft runner) makes normal calls.
- Waves (chunk 1 of every file, then chunk 2, ...) so that history carries fresh English. Rejected by the owner (2026-10-29) for the wait; it can come later as an opt-in if the field check shows drift at chunk edges.
- Other providers' batch endpoints (OpenAI, Anthropic) and agy (it has no batch mode).
- Resuming a batch after a server restart, or collecting an abandoned batch's results later (section 6).
- The webhook (`callback_url`): the server is on a LAN behind a token, so it polls.
- A price list on the runner card (the model's per-token price from OpenRouter's model list): shown in the first mockup, not chosen by the owner.
- Cost for agy calls, for non-OpenRouter endpoints, for prepare jobs, speaker naming and Prompt Studio tries, and a cost budget or cap.

### 1.3 Anti-goals

- The API key in any event, log line, summary or error text (the existing redaction in `ApiRunner._error_text` applies to batch errors too).
- A batch answer overwriting a line a person edited or approved while the batch was out (`_writable` is checked at save time, as now).
- A run that looks finished while a batch it sent is still billed and unsaved without saying so.

## 2. What the owner sees

**Settings › Runners.** An API card whose endpoint host is `openrouter.ai` (or a subdomain, as `_is_openrouter` decides) shows a checkbox "Batch (about half price, answers in minutes to hours; Draft only)". Other API cards and agy cards show nothing. The key is per runner name as today, so a second card means typing the key again (R1's form).

**Run screen while the batch is out.** The Draft stage runs in three steps, each with an Activity-log event (decision kind for the first and last):

1. "Batch sent: 980 chunks, 29,382 lines, `deepseek-batch` (`model`), batch `batch_…`" (one event per submitted batch if it was split).
2. A status event only when the batch's status or done count changes: "Batch `batch_…`: in progress, 412 of 980 done". The Run header and nav card read "Running · Draft, waiting for batch, 412 of 980".
3. "Batch `batch_…` completed in 9 min 12 s, 975 answered, 5 failed, cost $1.84" (cost from `usage.cost` when present), then the usual per-chunk `reply` events and saves.

The strip's Draft item counts chunks saved, as today, so it stays at 0 until the batch completes. The `chunk_sent` and `context` events are written at submit time, one pair per chunk as now, so the Verbose log and Logs figures still hold prompt sizes.

**Pause** while waiting stops polling and holds the save; Resume picks polling up again. The batch itself keeps running at OpenRouter.

**Stop** while waiting ends the run `cancelled` at once and saves nothing. OpenRouter has no cancel for a running batch (deleting a running batch returns 409 and deleting refunds nothing), so the batch finishes and is billed anyway. The Stop event says so: "Stopped. Batch `batch_…` keeps running at OpenRouter and is billed; its answers are not saved."

## 3. How the Draft stage runs with a batch runner

`RunnerConfig` gains `batch: bool = False`. `PUT /api/settings/runners` refuses (422) `batch` on an agy runner or on an API runner whose host is not OpenRouter.

When the Draft stage starts (both `run_pipeline` and `run_job`) and its runner is an API runner with `batch` on:

1. **Select and chunk** exactly as now (`_start`, same chunk size, same scope and options).
2. **Build every request up front** with the existing `build_context` and `_request`. History neighbours not yet translated carry no English, which `format_context` already handles (it prints `→` only for a line with a translation). This is option 1: no template or prompt change.
3. **Submit.** One `POST /api/v1/batches` with `endpoint: "/v1/chat/completions"`, `model`, and `requests: [{custom_id, body}]`, where `body` is exactly what `ApiRunner._payload` builds for that chunk (JSON mode and reasoning level included) and `custom_id` is the chunk's 1-based index. The documented field order is kept (`endpoint`, `model` before `requests`). A `413` halves the request list and submits each half (recursively); a `402` (balance too low) or any other 4xx fails the stage with the redacted error text; `429` and 5xx retry with the existing backoff and `Retry-After` rules. Batch ids, their chunk ranges and status go in `job.summary["batch"]` (a list), so the Logs page and a failed job show them.
4. **Poll** each batch with `GET /api/v1/batches/{id}` every 30 seconds (no cap on the total wait beyond OpenRouter's 24-hour expiry: Stop is the owner's way out), through `_proceed` (so Pause and Stop are seen between polls), writing a status event only on change. A transient poll error (network, 429, 5xx) is logged and retried at the next poll; ten in a row fail the stage. `failed`, `expired` and `cancelled` (by OpenRouter) end the wait: every chunk of that batch goes to step 6.
5. **Save** a completed batch. Results come inline in the `GET /api/v1/batches/{id}` response of a `completed` batch, as one unpaginated `results` array holding both answers and errors (OpenRouter's batch quickstart); there is no separate download. Results are matched by `custom_id`, never by order. For a result with a `response`, its chat-completion body is turned into a `RunnerResult` by the same code `ApiRunner.translate` uses (shared, not copied: `parse_reply`, usage tokens), and handed to the existing `_finish` (missing ids retried alone as a normal call) and `_save`. A batch has no per-chunk latency, so its `reply` events carry no `latency_ms` and are left out of the Logs page's average-reply figure; the completed event carries the batch's wall time instead. Cost is the batch-level `usage.cost` (summed over the run's batches into `job.summary["batch_cost"]`); per-chunk tokens come from each result's `usage` as in a normal reply.
6. **Fallback.** Guard first (assistant's call, 2026-10-29): a batch that ended `failed`, `expired` or `cancelled`, or a completed batch in which more than half of the chunks have an `error` or no result, does **not** fall back. Its saved answers are kept, the stage ends the run `failed` with the batch's error (for example "Batch `batch_…` expired; 980 chunks were not sent as normal calls"), and the next run drafts the rest. This keeps a systematic failure (a model that refuses batch use, a malformed body) from turning into hundreds of full-price calls. Otherwise each chunk whose result has an `error` or no result goes through the normal path (`_solve` with the existing ladder, a fresh request with fresh history) using the same runner's normal calls, after all batch answers are saved. Its events say "Batch failed chunk 12 (`invalid_request_error`: …). Sending it as a normal call".
7. **Delete** each completed batch afterwards (`DELETE /api/v1/batches/{id}`), so prompts do not sit at OpenRouter for 30 days. A delete failure is an info event, not an error.

Batch-side errors do not feed the run's failed or blocked streaks (`Streaks`); the fallback's normal calls go through `_call` and feed them as now. The waiting state is a flag in `job.summary["batch"]` (for example the current batch's status and done count); `summary["stage"]` stays `draft`, and the Run header, strip and nav card derive "waiting for batch" from it.

The rest of the run (Review, Fluency, QC, Auto-fix, Re-review, Escalate, acceptance) follows unchanged.

## 4. Where the code goes

`pipeline.py` is already about 1,600 lines, so the batch path lives in a new module, `translation/batch_draft.py` (submit, poll, result-to-`RunnerResult`, the stage loop), and the HTTP calls for the batch endpoints in a small client beside `ApiRunner` that shares its headers, base URL handling, retry rules and redaction. `pipeline.py` only branches to it where the Draft stage would start its worker pool. Saving the answers (step 5) and the fallback (step 6) may use the existing per-file worker pool or one thread; that is the builder's call, as long as each file's chunks are saved in order.

## 5. What is left to the builder

- **Task 0, a probe with the owner's key** (two or three tiny requests through the owner's OpenRouter runner, before any parser code): record one normal chat-completion reply (to confirm `usage.cost` is present without asking; if it appears only with `"usage": {"include": true}` in the request, send that for OpenRouter endpoints), and record a real `POST` reply, an `in_progress` `GET`, a `completed` `GET` with one deliberately bad request (for an `error` entry) and a `DELETE`, and keep them, key-free, as the test fixtures. Confirm the status strings and which field counts progress (`request_counts` with a done or completed count). If no live progress count exists, the waiting text drops the count ("waiting for batch, in progress") and the strip stays as described.
- The exact shape of a result entry's `response` (the docs show `custom_id`, `response` or `error`, but not whether `response` is the chat-completion object itself or wraps it in `body` with a status code). Confirm it against a real batch (the owner's OpenRouter runner, two or three small requests) before writing the parser, and record that sample as the test fixture.
- The base path: the runner's `base_url` is `https://openrouter.ai/api/v1`, and the batch routes sit under it (`/batches`).
- Event kinds and the summary keys' exact names, keeping to section 2's wording.

## 6. Known limits (accepted)

- **Cost is what OpenRouter reports, never computed by the app** from tokens and a price list. A run made before B1, a pruned run with no saved cost, an agy call and a non-OpenRouter call have none (section 7).

- **A server restart during the wait fails the job** (Decision 15, `_fail_interrupted_jobs`). The batch runs on and is billed; its answers are not saved. The batch id is in `job.summary["batch"]` and in the failed log line. The next run drafts those lines again (a new batch, billed again). Given the 7-minute median this is rare; resuming is a later part if it bites.
- **Stop does not save money** (section 2).
- **No English in history across chunk edges** (option 1). Inside a chunk the 30 lines are drafted together; across an edge the next chunk sees the Japanese only. Glossary and character blocks still go into every prompt.
- One batch runs on one provider, chosen by OpenRouter (the cheapest that serves the model in batch).
- The per-batch request limit is not documented; the 413 split handles it.

## 7. Cost per run

**Where it comes from.** OpenRouter reports what each call cost in the reply's `usage.cost` (USD), and a finished batch reports its total in `usage.cost`. The app reads those numbers and adds them up; it never multiplies tokens by a price.

- `RunnerResult` gains `cost: float | None`. `ApiRunner.translate` fills it from `usage.cost` when the endpoint is OpenRouter and the field is a finite number ≥ 0, else `None`. agy leaves it `None`.
- The `reply` event's data gains `cost` (omitted when `None`), beside `tokens_in` and `tokens_out`.
- A batch's cost: if the probe (section 5) shows each result carries its own `usage.cost`, the batch's `reply` events carry it like any other reply and the completed event's total is only displayed. If not, the batch total goes in the completed event's data as `cost` and the batch's `reply` events carry none. Either way a batch is counted once. Batch replies and the completed event carry `batch: true` in their data.
- `event_figures` (and so `job_out.stats` and the saved `summary["figures"]` of a pruned run) gains `cost` (the run's total, or `None` when no call reported one), `batch_cost` (the batch part, or `None`), and `cost_partial` (true when at least one `reply` event that is not a batch reply has tokens but no cost, as an agy or local-server call has).

**What the owner sees** (mockups `run-cost-row.html` and `logs-cost.html` in `.superpowers/brainstorm/`):

- Run screen, "This run" card: a **Cost** row under Tokens. `$0.04`; `$2.05 (batch $1.84)` when part of it was a batch; `$0.03 + agy` when `cost_partial` (the word is `agy` because that is the only partial source today; the builder may use "+ other" if a local-server runner is in the run); `–` when `cost` is `None`. Two decimals, or three significant figures below $0.01 (for example `$0.0042`).
- Logs page, run detail: the same text on its own line under the tokens in the Average reply cell.
- Copy log: `, cost <same text>` after the tokens on the second line.
- The live figure grows as replies arrive, as Tokens does.

**Tests.** `usage.cost` read only for OpenRouter and only when finite and ≥ 0; the sum and `batch_cost` with and without per-result batch costs (no double count); `cost_partial` for a mixed agy and API run and not for a batch-only run; figures saved on prune keep cost; the frontend formats `$0.04`, `$2.05 (batch $1.84)`, `$0.03 + agy`, `–` and sub-cent figures in both the card, the Logs cell and Copy log.

## 8. Done when

1. Backend tests (fake transport, recorded result sample): submit body shape and field order; `413` split; `402` fails the stage with the message; status events only on change; a completed batch saves through `_finish`/`_save` with the same History, events and QC as a normal draft; results out of order; an `error` entry, a missing entry and a `failed`/`expired` batch each fall back to a normal call; Pause holds the poll; Stop ends `cancelled` with no save and the billed note; a person's edit during the wait is kept; delete after save, and a delete failure is only info; `batch` refused on agy and on a non-OpenRouter host; a batch runner in the Review slot (and through Auto-fix's fallback) makes normal calls; the key never appears in an event or summary.
2. Frontend tests: the checkbox shows only for an OpenRouter endpoint, saves `batch`, and disappears (and is cleared) when the endpoint changes to another host; the Run header and nav card show the waiting text.
3. Field check on dc5fl with the owner's OpenRouter runner copied as a Batch card: one file (or a small `file_ids` scope) drafted by batch through the Run screen in both themes; read the chunk edges of that file against the middle of chunks for drift, and note the cost and wait, checking the Cost row on the Run screen and the Logs run detail against OpenRouter's activity page for that batch. Not required on real data: 413, expiry, a restart.
