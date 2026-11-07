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
- **Measured 2026-11-07: agy prints nothing usable at its print timeout; this section is dropped.** At `--print-timeout 8s` agy 1.5.2 exits 3 with a JSON envelope whose `status` is `ERROR`, `response` is `""`, `finished_reason` is `print_timeout`, and stderr carries `AGY_ERROR: {..."reason":"print_timeout"}`; there is no partial text to keep. A second cut (`--print-timeout 40s`, 120 ids) ended the same way, before any visible text, so both were measured (`backend/tests/translation/fixtures/agy_print_timeout/`, `mid_output/`); a cut after text has begun streaming was not reproduced. The paragraph above stays only as the question that was asked.

### 3. The owner chooses what a quota hit does: wait, or use the fallback

- A quota error is its own reason. `AgyRunner` raises `RunnerError(reason="quota")` when agy's stderr or `AGY_ERROR` line says `RESOURCE_EXHAUSTED` or `quota reached`, with the wait read from `Resets in <h>h<m>m<s>s` (any of the parts may be missing) as seconds on the error. Only agy: `ApiRunner` already retries a 429 with its own back-off.
- A quota error never counts toward the failure or blocked streak, is never split, and never runs the context steps.

**The setting.** Settings > Pipeline and runners gets "When agy's quota runs out", per project, beside the Fallback runner:

| Choice | What a quota hit does |
|---|---|
| Ask me (default) | the run starts waiting and a dialog asks whether to keep waiting or use the fallback; no answer means it keeps waiting |
| Wait | the run waits, no dialog |
| Use the fallback | no wait: the lines go to the Fallback runner at once, no dialog |

and "Wait at most" (minutes, default 60, 5 to 240). A reset further away than that, or a quota error with no reset time, goes to the fallback under every choice, with no dialog, and the log says why (`agy quota reached and resets in 3 h, past the 60 min limit; sending the lines to deepseek-4-1-1017`).

With no Fallback runner set, only Wait applies: the setting shows the other choices disabled with "Set a Fallback runner to use it", the dialog has no fallback button, and a reset past the limit fails the lines as today (`Runner error: …quota…`).

Stored in project settings as `quota_action` (`"ask"`, `"wait"`, `"fallback"`) and `quota_max_wait_min` (int); a project without them reads as Ask me and 60.

**The run.** The run holds one quota gate for every worker, beside `Streaks`, and one decision per quota hit:

- The first worker that meets the error sets the reset time and the decision (from the setting). A worker that meets it while a hit is already open joins that hit; it does not open a second one.
- Waiting: every worker holds before its next call to that runner until the reset time, then sends the same request again, unchanged. The wait honours Pause and Stop the way `_proceed` does (checked about every second). Logged once per hit: `agy quota reached. Waiting until 14:32 (21 min), then sending #7803 to #7908 again` (the server's local time).
- Using the fallback: until the reset time, every call this run would make to that runner goes to the Fallback runner instead (through the fallback gate, its replies marked as the fallback's as today), so no worker spends a call on a runner it knows is out. After the reset time the run goes back to the stage's own runner. Logged once per hit: `agy quota reached. Sending lines to deepseek-4-1-1017 until 14:32`.
- The judge's own runner and the fallback runner follow the same gate when they are agy.

**The dialog.** On a hit under Ask me, the job records a `quota` event with the runner, the reset time and the choices, and an open question on the job (`GET /jobs/{id}` carries `quota: {runner, resets_at, fallback, decided}`).

- Every page of that project shows the dialog while the question is open, not only Pipeline, because the owner may be on Triage or Scripts. It is a popover-style card (the one shadow the design system allows), not a blocking modal: "agy-gemini-medium has reached its quota. It resets at 14:32 (in 21 min). The run is waiting." with **Keep waiting** and **Use deepseek-4-1-1017 until then**, and the time left counting down.
- An answer goes to `POST /jobs/{id}/quota` with `{"choice": "wait" | "fallback"}`; the first answer wins, a later one gets 409. Choosing the fallback switches the waiting workers at once. Keep waiting, or no answer, closes nothing until the reset time; the dialog then goes away by itself.
- The dialog follows the same host and LAN rules as Pause and Stop: whoever can stop the run can answer it.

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
- Unit, `AgyRunner`: ~~code 3 with the recorded partial stdout returns the usable entries and a timeout `diagnostic_reason`~~ (dropped with section 2: agy prints nothing at its print timeout); code 3 with nothing usable raises `reason="timeout"` as today; a quota stderr raises `reason="quota"` with the right seconds for `21m26s`, `1h2m`, `45s` and none.
- Pipeline (fake runners): a cut-off reply saves the complete lines and re-sends only the rest; two workers meeting the quota open one hit, wait once and resend unchanged; Stop during the wait ends the run, Pause holds it; Ask me with no answer waits; answering fallback mid-wait sends the waiting workers' lines to the fallback until the reset time, then back to the stage runner; Use the fallback never waits; a reset past the limit, or with no reset time, goes to the fallback with the logged reason under every choice; with no Fallback runner it waits, or fails past the limit.
- API: `POST /jobs/{id}/quota` answers once (409 after), refuses a job with no open question, and follows the Pause and Stop access rules. Settings saves and reads `quota_action` and `quota_max_wait_min`, refusing values outside the list and the 5 to 240 range.
- vitest: the dialog shows on a non-Pipeline project page while the question is open, counts down, sends each choice, has no fallback button without a Fallback runner, and goes away when the question closes; the setting's choices disable without a Fallback runner.
- e2e `layout.spec.ts`: Settings > Pipeline with the new setting, and a page with the quota dialog open, in Light and Dark at 896 and 1440 px. a 30-line piece with one blocked line uses the three steps only on the first piece and on that line, and the call count is pinned.
- Field check on the owner's box: re-run Review on a `daunyasan` file whose reply comes back cut with a normal exit (an API Draft or Review runner cut at its output limit): the complete lines are kept and the log shows only the missing ids being re-sent (`<runner> left … out of its reply. Splitting: sending …`), not a split of the whole chunk; agy's own print timeout keeps nothing; a quota hit (when one happens on its own; nobody forces one) shows the dialog on whatever page is open, Keep waiting resumes after the reset and Use the fallback switches at once; a blocked chunk's log is short.
