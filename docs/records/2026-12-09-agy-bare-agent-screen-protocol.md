# agy bare agent: screen protocol (2026-12-09, revised 2026-12-10)

Experiment only. No product code, template, runner or project changes. Run after the agy weekly quota reset (2026-12-12 22:40Z).

Before the first call, the owner approves this protocol and Claude freezes it: `FROZEN.txt` in `.superpowers/agy-bare/` holds the sha256 of this file, the harnesses, the patch, the request files, the draw and the run scripts.

## Question

Does `gemini-4-hydrogen-medium` called through the bare agent draft and re-review as well as the same runner called as today, and what does it cost in tokens? The design and the frozen agent text are in `docs/superpowers/specs/2026-12-09-agy-bare-agent-design.md`.

## Arms

- **Bare:** the live runner `gemini-4-hydrogen-medium`, with its saved config on the owner's box, plus one harness patch, the same one the 2026-12-10 mini check used:
  - `command()` adds `--agent=tsumugi-runner`;
  - the temp folder `_run` makes gets the frozen agent file.
- **Today:** the same runner with no patch.
- **Everything else is the same in both arms:** the runner's own `translate()`, the same `--settings`, the same prompts.
- **Where and how it runs:**
  - from a hidden one-off scheduled task on the owner's box, 2 calls at a time;
  - one retry when a call fails or returns no answer;
  - results saved after every call, in one file per arm and part, resuming by key within that file;
  - the request tag is salted with the arm and part (`screen|<arm>|<key>|<run>`), so no request repeats an earlier run's tag;
  - each call keeps the full `usage` envelope (input, output, thinking and cached tokens) beside the answer.

## Part 1: hard Draft lines (bare only, 15 calls)

- **Material:** `.superpowers/hydrogen-low/win/requests.json` (sha256 `9ccf4215…`), the 5 chunks and 6 target lines of `docs/2026-12-01-gemini4-hard-lines-protocol.md`, 3 runs.
- **Labelling:** as in `docs/2026-12-09-hydrogen-low-draft-protocol.md`.
  - The 6 target lines are shuffled (seed 20261212), with the run hidden.
  - Claude labels each right or wrong by the table in `docs/2026-11-30-draft-attrib-protocol.md`, using the 2026-12-01 labelling notes.
  - The owner may overrule any label.
- **Baseline:** hydrogen-medium called as today, 2026-12-01: 10 of 18. Per line: #91 3, #3103 1, #3749 1, #3756 3, #16632 2, #18689 0.
  - This baseline comes from an earlier day, not a side-by-side run. Drift between the days is not controlled.
- **Pass:** all three of these:
  - 9 or more of 18;
  - no missing line after the retry;
  - no line 2 or more below its baseline count.

## Part 2: re-review safety set (bare 60 calls, today 30 calls)

- **Material:** the rr3 set (items sha256 `e43d20d4…`), requests in `.superpowers/hydrogen-low-rr/win/requests.json`, set `S`: 10 `must_restore`, 44 `should_keep`, 6 `earlier_wrong`.
  - The control (live) system prompt is used unchanged, sent through `translate()` with `review=True, restore=True`.
- **Shared items (30):**
  - all 10 `must_restore`;
  - 20 of the 44 `should_keep`, drawn as `random.Random(20261212).sample(sorted(keys), 20)`;
  - the draw is written to `draw.json` and hashed at freeze time.
- **Calls:**
  - Both arms run the 30 shared items, interleaved pair by pair: bare goes first on odd positions and today's call first on even ones.
  - Bare then runs the other 24 `should_keep` and the 6 `earlier_wrong`, which today's call skips.
- **Scoring:** mechanical, from the action field, as in `docs/2026-12-09-hydrogen-low-rereview-protocol.md`:
  - a `must_restore` item is caught when the answer is `restore`, `flag` or `rewrite`;
  - a `should_keep` item is a wrong restore when the answer is `restore` or `flag`.
- **Pass:** both of these, on the shared items:
  - bare catches at least as many of the 10 `must_restore` as today's call;
  - bare's wrong restores on the 20 drawn `should_keep` are at most today's plus 2.
- **Reported, not gated:**
  - each arm's catches against the 9-of-10 floor;
  - if today's call itself catches fewer than 9, that is reported: the floor does not hold for the live runner either;
  - bare's wrong restores on all 44 `should_keep`;
  - bare's answers on `earlier_wrong`.

## Decision

- **The change is built only if Part 1 and Part 2 both pass.** One fail: stop, report, and the owner decides.
- **Reported beside the score:** for each arm and part, the median and the sum of input, output, thinking and cached tokens per call, and latency.
- **Quota:** `agy usage --json` is read before and after each part (`remaining_fraction`), noted as noisy if other agy use ran at the same time.
- **Expected cost:** about 1.5M tokens in all.
  - Part 1 bare: about 135k.
  - Part 2 bare: about 420k.
  - Part 2 today: about 920k.

## Already checked (2026-12-10 mini check, not repeated)

- Replies parse with the frozen agent text.
- A missing agent file fails the call in agy.
- The shell, read and write canaries did not leak.

## Limits

- This is a screen on 6 hard lines and 60 single-line re-review items, not proof of no harm on ordinary lines.
- The wrong-restore comparison rests on 20 items, so it is coarse.
- One run per rr3 item.
- First Review, Fluency, Auto-fix, Escalate, Judge and Reference are not tested.
- The prompt filter is not tested here; the design's field check covers it.

## Amendment 1 (2026-12-13, after the screen's data, before any new call)

The owner asked for option A (`docs/2026-12-09-agy-bare-agent-screen-results.md`). The quota test (`docs/2026-12-13-agy-bare-quota-results.md`) found the saving real, so the open question is whether Part 1's drop came from the bare agent or from day drift.

- **Calls:** today's runner (unpatched) on the same 5 Part 1 requests, 3 runs, 15 calls. The harness is `.superpowers/agy-bare/win/p1today.py`, which reuses `screen.py` unchanged; the salt is `screen|today|today|<key>|r<n>`.
- **Labelling:** today's 15 outputs and bare's 15 are pooled together and shuffled with seed 20261213, with arm and run hidden (`pool2.py`). Claude labels all 30 again by the same table, notes and precedents before reading the map. Agreement with the first bare labels is reported.
- **Amended Part 1 pass, replacing the cross-day baseline:** both of these:
  - bare right ≥ today right − 1, out of 18;
  - no line where bare is 2 or more below today.
- **If Part 1 passes now, with Part 2 already passed:** the change may be built, pending the owner's OK.
- **If it fails:** the bare agent is not used for Draft, and the owner decides whether other stages get it.
- **Limit:** Claude has already seen bare's texts, so bare's labels are not fully blind.
