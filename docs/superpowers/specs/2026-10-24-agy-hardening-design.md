# agy Hardening (H1)

**Design Specification**
**Date:** 2026-10-24
**Status:** Draft, waiting for the owner's approval
**Extends:** `2026-10-23-agy-runner-design.md` and the v1 spec (`2026-10-21-game-translator-design.md`, sections 3 and 5.1). Everything not mentioned here stays as those say. The part list, with the seven items this spec covers, is H1 in `docs/superpowers/plans/2026-10-23-master-plan.md`; the evidence behind the new ones is the G1 section there.

---

## 1. Intent

Make a full agy draft run finish without a person watching it. The first full D.C.5 run (G1) lost about 25 minutes to failed and stalled chunks and needed a manual rescue, although almost every failed line translated fine on its own: 106 of the 107 lines that failed as chunks went through when sent one at a time. The one that did not was blocked by Google's prompt filter, which agy reports as a successful call with a refusal text.

Today a failed agy call fails its whole chunk on the first try, the refusal text is read as an unparseable reply and its words are thrown away, and a Stop cannot reach a call that is already running.

### 1.1 Goals

1. A chunk that fails is retried or made smaller until its lines translate, or until each remaining line has a recorded reason.
2. A prompt blocked by agy's filter is recognised, shown with agy's own words, and retried with less context instead of unchanged.
3. Stop ends the agy call that is running, at once.
4. The Run log shows every retry and step-down with its reason and the lines it concerned, and how long each prompt was.
5. A run where agy cannot work at all (signed out, no quota) stops early; it does not walk every chunk down to single lines.

### 1.2 Non-goals

- Finding why two chunks stalled to the timeout in G1. The ladder rescues them; the cause stays open.
- Getting around the filter by rewording prompts or the style guide beyond the context note already added.
- Any change to API runners: they keep their own 5 attempts and fail a chunk as they do today.
- Stopping an API call in flight. It ends within its own `timeout_s`.
- Retries for the one-line Re-translate button (it has no job, and a single line passed alone in G1).
- Per-line markers for lines translated with reduced context (the log names them; see 2.2).

### 1.3 Anti-goals

- A line given up without a recorded reason, or a blocked line silently dropped.
- A blocked prompt sent again unchanged.
- A Stop that is logged as a failure, or that is followed by a retry or a split.
- A run that makes hundreds of calls because agy is down.
- Any change to a line a human reviewed or approved, or to a translation a finished chunk already saved.

---

## 2. Decided

### 2.1 What the pipeline does with a failed call

The ladder lives in the pipeline's per-chunk translate step (`_translate` in `pipeline.py`), so the existing save, QC and acceptance code is untouched: a chunk still ends with one list of results and one list of failures, and `chunks_done` still goes up once.

A runner error names a reason when the runner knows one. Only `AgyRunner` sets one; an error with no reason, which includes every API runner error, fails the chunk as it does today. The reasons and what follows each (a "piece" is the chunk or any part of it):

| Reason | What the pipeline does |
|---|---|
| `failed` (non-zero exit, `status` not SUCCESS, empty response, no JSON envelope, or a reply with no usable entry at all: prose, a refusal by the model, truncated JSON) | Retry the piece once, unchanged. If it fails again, split it. |
| `timeout` (the hard kill, or any failed call whose measured time was at least `timeout_s`) | Split at once. A retry would wait out the timeout again; both G1 stalls failed twice as chunks and passed alone in 17 to 106 seconds. |
| `too_long` (the command-line limit) | Split at once. The same prompt can never pass. |
| `blocked` | Never sent unchanged. The context steps in 2.2, then split. |

- **Split** means two halves, in order, each a new piece with its own full ladder, down to one line. A line that fails alone is given up on: it stays untranslated, is recorded in the job log and the `failed` event with the reason, and so appears in Needs you through the existing rule (a line in the latest run's failures with no translation).
- A reply with some usable entries and some ids missing keeps today's handling, per piece: one retry of that piece's missing ids as a smaller piece, then `Invalid reply: no valid entry after one retry` for what is still missing. The retry now gets a `retry` event (see 2.4). It does not start the ladder, so a line is never split after that. A reply with no usable entry at all is a `failed` call and does start the ladder (the table above). Together these give a line at most one failure entry.
- agy may end a stalled call itself, at its own `--print-timeout`, with an empty reply or an `ERROR` status instead of waiting for the hard kill. Which one it does is not known, so the measured time decides: a failure at or past `timeout_s` is a `timeout` whichever way it arrived.
- Pieces are saved with the chunk, not one by one. A later piece's history therefore shows the earlier pieces' source lines without their new translations. This is the same limit the missing-id retry has today.
- **Stop between steps.** After any runner error the worker first re-reads the job's status. If the job is cancelled it ends the chunk quietly: no `failed` event, no job log entry, no retry, no split, and the chunk's lines stay as they were. A job that is paused finishes the step in progress and waits before the next one, as it waits before the next chunk today.
- **Run-wide stop.** Two streaks are shared by all workers, and each counts calls in a row that returned no translation:
  - `failed` and `timeout` calls: at 15 the run stops as failed with `agy keeps failing: <last error>`. 15 is more than twice the depth of a 30-line chunk, so one bad line can still be isolated first. These calls are slow, so the limit is what keeps a signed-out or hung agy from taking hours.
  - `blocked` calls: at 30 the run stops as failed with `agy blocks every prompt: <its text>`. A blocked call answers in about 3 s, but if the filter blocked every prompt, every piece down to single lines would use all four calls of 2.2. The ladder is up to 4 calls for each of about 6 levels on the way to one line, so 30 clears a legitimate hunt for one blocked line.
  - Any call that returns a usable reply resets both. A blocked call also resets the `failed` and `timeout` streak, because agy answered.
  - When a limit is hit, the run ends as failed and skips acceptance, as Stop and a crash do: drafted clean lines stay drafted, and the next run accepts them. Each worker finishes the call it is in and saves what its pieces already translated. Lines of those chunks still untranslated get a failure entry with the reason `run stopped: <the message above>`, so they reach Needs you. Chunks not yet started are left untouched; the next run selects them again.

### 2.2 Blocked prompts

- `AgyRunner` recognises the refusal: a `SUCCESS` envelope whose response contains `The prompt could not be submitted` (compared without case) is a `blocked` error that carries agy's full text. It no longer reaches `parse_reply`.
- Context steps, in this order, each one new call: 4 lines of history instead of 10; no history; no characters block (glossary stays). If those all fail, the piece is split, and each half starts again at full context. G1 measured that dropping one history line, or using 8, passed, and that a single line alone passed.
- Each step is a `retry` event saying what was reduced, with the ids of the piece's lines. This is how a later reader (Spot-check, M2c) finds which lines were translated with less context. The step's replies are saved as ordinary drafts.
- A line still blocked at the end gives the reason `blocked by agy's prompt filter` in the job log (short), and agy's text in the event data.

### 2.3 What is kept from a failure

- The job log entry keeps its short error message (about 300 characters), because the job log is sent with every job update on the live stream.
- The `failed` event gets, in its data under the key `detail`, the longer text: agy's full text on a `status 'ERROR'`, on a non-zero exit and on a blocked prompt, and the raw reply when it was unparseable. Each is cut to 2,000 characters, with the prompt's own text replaced by `<prompt>` as today. It is not put under `note`: the Run screen shows `note` in both views, and a 2,000-character text under every given-up line would flood Decisions.
- The Run screen's activity log shows `detail`, under its `failed` event, in the Verbose view only. This needs a small change to `ActivityLog.tsx` (the row must know the view) and a test in `ActivityLog.test.tsx`.
- To carry the raw reply out of the runner without raising, `RunnerResult` gets an optional field for it. How the runners fill it, and how a runner error carries its longer text, is the builder's.

### 2.4 The Run log

- A missing-id retry writes a `retry` event before its call, so the run's retry count is no longer 0 when one happened. Its data follows the existing `retry` events: attempt, wait (0), reason.
- Every call's `chunk_sent` or step event states the prompt length in characters (system plus user, which is what the 30,000 cap measures). Each ladder step logs its own, so a blocked prompt's size can be compared across steps.
- The screen shows only an event's `message` (and `note` on decision events), and `retry` is not a decision kind. So a retry's or step-down's reason, the lines it concerns and the prompt length go in its message text, in a plain sentence, and also in its data. No frontend change is made for them.

### 2.5 Stop ends the running call

- When Stop is accepted, the status is written first and then the agy process of that job is killed (its whole tree, with the existing kill). The order matters: the worker, seeing the kill as an error, re-reads the status and finds the job cancelled (2.1).
- This covers every agy call a job makes, including the speaker-naming call at the start of a pipeline run, not only chunk calls.
- A kill that fails is logged. Stop still succeeds, and the process stays tracked for the exit handler (2.6).
- Pause does not kill anything. Retranslate is not a job and is not affected.
- A new run may start as soon as the status is cancelled, as today. The killed worker unwinds in moments, so no wait is added.

### 2.6 A process that will not die stays tracked

The live-process set drops a process when its block ends, even when the kill failed. It keeps a process that is still running after the block, so the exit handler can kill it. A process that has ended is dropped as today.

### 2.7 Re-translate, 409 text

The item says the button should show the server's 409 text. The line detail screen already shows any string `detail` the server sends, and a test covers only the 502 case. The part adds a test for a 409. If it passes, nothing else is built for this item; if it fails, the screen is fixed to show the text.

---

## 3. Left to the Builder

- How a runner error carries its reason and its longer text; whether `RunnerResult` or the error holds the raw reply.
- How a job's agy processes are found when Stop arrives (the registry key and how the worker threads and the naming call are tagged).
- Whether the context steps are a list of settings passed to the request builder, and how the characters block is left out of it.
- The order and layout of the new log events, and the wording of every message, within the product's plain-sentence rules.
- Where the run-wide streak lives, and how a worker ends the run when it reaches 15.
- How the tests fake agy (a stand-in script, or a patched process call), following the existing agy runner tests.
- Splitting H1 into two plans. The estimate is about ten tasks, so two: H1a (2.1 to 2.4, including the `ActivityLog` change) first, because it is what cost the 25 minutes, then H1b (2.5 to 2.7).

After H1 merges, `AGENTS.md` must be corrected: Stop no longer waits for a running chunk, and the Next line moves on to M2b.

---

## 4. Decision Log

**Owner's decisions:**

- 2026-10-24 (after G1): H1 comes before M2b, with the three failure items added to it.
- 2026-10-24: Stop kills the running agy call. The cheaper option, refusing a new run until the old worker ended, was offered and not chosen.

**Assistant's calls (check these):**

- Retry once, then halve down to single lines, instead of going straight to single lines (keeps context longer).
- A `timeout` and a `too_long` split at once, with no unchanged retry.
- The ladder acts only on agy errors, so API runners are not changed.
- Context steps: history 10, then 4, then none, then no characters block, then split. The order follows the G1 measurements.
- The two run-wide limits (15 failed or timed-out calls in a row, 30 blocked calls in a row), that a block resets the first, and that a stopped run skips acceptance and leaves untouched chunks for the next run.
- A failure at or past `timeout_s` counts as a `timeout` whatever agy printed, because agy's own timeout output was never measured.
- A reply with no usable entry is a `failed` call and uses the ladder; a reply with some entries missing keeps the one missing-id retry and no split.
- Raw text capped at 2,000 characters, under `detail` in the event data, shown in the Verbose view only (one small `ActivityLog` change); the job log stays at about 300.
- Retry and step-down reasons, line ids and prompt length go in the message text, with no frontend change.
- A blocked line that is still blocked after everything goes to Needs you through the existing rule, with no new queue.
- The 409 item is probably already done and gets a test instead of new code.
- Lines translated with reduced context are named in the `retry` event, not marked on the line.
