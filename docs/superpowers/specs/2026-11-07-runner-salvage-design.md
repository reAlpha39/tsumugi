# Keep what a reply got right, wait out the quota, shorten the blocked ladder

2026-11-07. Asked for by the owner after `daunyasan` job 12 (8,891 lines, agy `agy-gemini-medium`, fallback `deepseek-4-1-1017`).

## Why

Job 12's log shows where runner calls were wasted. A malformed reply is the smallest of the four causes:

| Cause | In job 12 |
|---|---|
| agy's own `--print-timeout` (5 min on this runner): agy exits with code 3, "returning partial output" | 28 chunks of 28 to 30 lines split and re-sent; 12 of them ended on the fallback |
| Prompt filter | one block of 30 lines (#7112 to #7141) took about 50 calls: three context steps, then halves, each half its own three steps, down to single lines |
| Quota (`RESOURCE_EXHAUSTED (code 429): Individual quota reached … Resets in 21m26s`) | retried unchanged, split, then handed to the fallback or failed |
| A reply with no usable entry | 86 lines failed with `Invalid reply: no valid entry after one retry` |

Two facts behind the table, measured on `main` `a46c939`:

- `parse_reply` (`runners.py`) loses every entry of a reply that is cut off. `_objects` decodes whole top-level objects only; for `{"2309": {...}, "2310": {...}, "2311": {"action": "rewr` the outer map fails to decode, the inner objects it then finds have no line ids, and the result is `{}`: both complete entries are thrown away. The owner's sample (`agy reply had no usable entry: {"2309": {"action": "keep", "note": ""}, "2310": …`) has this shape.
- `AgyRunner.translate` raises on any non-zero exit before it reads stdout, so the partial output agy says it returns at its print timeout is never parsed.

The owner's first idea was to have the agent write its output to a temp file, check it, and ask the agent to fix it. Not taken: every agy call runs with its tools off (`AGY_NO_TOOLS`) on purpose, asking agy to read a file has stalled it before (AGENTS.md), and the check already happens on the reply in memory. A repair turn ("here is your broken JSON and the error, send it fixed") costs agy's fixed overhead (about 24K tokens a call) plus a reply as long as the first one, so it saves little; it waits until this part is measured.

## What changes

### 1. Keep every complete entry of a cut-off reply

- `parse_reply` keeps every entry that decodes whole, even when the object around them never closes. When a top-level object fails to decode, the reader walks it as `"<id>": <value>` pairs, decodes each value on its own, keeps those that decode and pass the stage's own entry check (`_reply` or `_review_reply`), and stops at the first value that does not decode. Ids it does not reach are missing, as today.
- The list shape (`[{"id": …}, …]`) gets the same treatment: each whole `{"id": …}` object before the cut is kept.
- A reply with no entry at all still raises `InvalidReply("reply is not JSON")` or yields `{}` exactly as today.
- The kept entries flow through the existing path: the pipeline already re-sends missing ids (`_resend_missing`) and hands the stubborn ones to the fallback.

### 2. Read agy's partial output on a print timeout

- When agy exits non-zero, `AgyRunner.translate` still tries to read a reply out of stdout before it raises: the JSON envelope's `response` when there is one, else the raw stdout. If that holds at least one usable entry for the chunk, the call returns those replies (with the usage it reported, if any) and a `diagnostic_reason` naming the timeout; the pipeline then re-sends the rest through `_resend_missing`, which splits only the missing lines. The run log says so before the re-send: `agy timed out; kept 18 of 30 lines from its partial reply`.
- With no usable entry, it raises as today, with the same reason.
- **Measure first.** Nobody has looked at what agy prints with code 3 after "print timeout … returning partial output": the envelope, the bare text, or nothing. The plan's first task runs agy on the owner's box with a short `--print-timeout` (a few seconds) on a prompt that needs longer, and records stdout and stderr; the tests use that recorded shape. If agy prints nothing usable, this section is dropped and the spec says so.

### 3. Wait out agy's quota instead of failing the lines

- A quota error is its own reason. `AgyRunner` raises `RunnerError(reason="quota")` when agy's stderr or `AGY_ERROR` line says `RESOURCE_EXHAUSTED` or `quota reached`, with the wait read from `Resets in <h>h<m>m<s>s` (any of the parts may be missing) as seconds on the error.
- The run holds one quota gate for every worker, beside `Streaks`. The first worker that meets the error sets the time the quota resets; every worker waits for that time before its next agy call, then sends the same request again, unchanged: no split, no fallback, no context step. A quota error does not count toward the failure or blocked streak.
- The wait honours Pause and Stop the way `_proceed` does (checked about every second), and the run logs it once per quota hit: `agy quota reached. Waiting until 14:32 (21 min) before sending #7803 to #7908 again` (local time of the server).
- When the reset time is missing or more than 60 minutes away, nothing waits: the lines go on as today (retry, fallback, failure), and the log says why (`agy quota reached and resets in 3 h; sending the lines to the fallback`).
- Only agy. `ApiRunner` already retries a 429 with its own back-off.

### 4. Shorter ladder for a blocked prompt

- Today a blocked piece tries the fallback once, then the three context steps (`BLOCKED_STEPS`: 4 lines of history, no history, no history and no characters block), then splits, and each half runs the three steps again, down to single lines.
- New: the three steps run on the piece `_solve` was first given and on a single line. A split part bigger than one line gets one plain call; if that is blocked it splits again at once. The fallback is still asked once per first piece, as today.
- For one bad line in 30 that is about 17 calls instead of about 50, and the line that carries the block still gets every context step before it is marked `Blocked by prompt filter`.

## What does not change

- A runner never overwrites a line a person reviewed or approved; the salvaged entries go through the same save paths.
- The fallback rules (once per first piece, the fallback gate, the judge's own hand-off) and the halt streaks (`FAILED_LIMIT`, `BLOCKED_LIMIT`).
- Escalate keeps its own `blocked_steps`.
- No repair turn and no JSON-schema mode in this part.

## Checks

- Unit, `parse_reply`: a map cut inside the third entry keeps the first two; cut inside a key keeps the ones before; a list cut inside the third object keeps two; an entry that decodes but fails the stage check is skipped and the walk goes on; a whole reply parses exactly as before (existing tests unchanged).
- Unit, `AgyRunner`: code 3 with the recorded partial stdout returns the usable entries and a timeout `diagnostic_reason`; code 3 with nothing usable raises `reason="timeout"` as today; a quota stderr raises `reason="quota"` with the right seconds for `21m26s`, `1h2m`, `45s` and none.
- Pipeline (fake runners): a cut-off reply saves the complete lines and re-sends only the rest; two workers meeting the quota wait once on the same gate and resend unchanged; Stop during the wait ends the run, Pause holds it; a reset over 60 minutes goes to the fallback with the logged reason; a 30-line piece with one blocked line uses the three steps only on the first piece and on that line, and the call count is pinned.
- Field check on the owner's box: re-run Review on a `daunyasan` file with the Draft runner at its 5 minute timeout and see `kept N of M lines from its partial reply` in the log instead of a split of the whole chunk; a quota hit (when one happens on its own; nobody forces one) waits and resumes; a blocked chunk's log is short.
