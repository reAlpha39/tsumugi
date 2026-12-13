# agy bare agent: quota test protocol (2026-12-13)

This is option B after the screen (`docs/2026-12-09-agy-bare-agent-screen-results.md`), and the owner asked for it on 2026-12-13. It is an experiment only: no product change and no project touched.

## Question

Does the bare agent's cut of about 24k input tokens per call cut agy quota by a meaningful share? The screen's quota readings suggested input costs far less than output, and the two arms ran mixed, so that screen could not separate them.

## Calls

- **Harness:** `.superpowers/agy-quota/win/quota.py`. It reuses the screen's `screen.py`, unchanged, for the runners, the bare patch, the retry, the saved usage envelope and the quota read.
- **Requests:** the 20 drawn should_keep re-review requests from `draw.json`. These are input-heavy and their output is short. Both arms used the same requests in the screen, where output and thinking matched (median 763 against 770).
- **Runner:** `gemini-4-hydrogen-medium`, 2 calls at a time, one retry.
- **Blocks:** four single-arm blocks of 20 calls, in the order today, bare, today, bare (t1, b1, t2, b2).
  - Each call's tag is salted with its block, so no block repeats an earlier block's tag.
  - Total: 80 calls, about 1.5M tokens, mostly today's input.
- **Readings:** an `agy usage --json` reading at each of these points:
  - before the first block, then again after 180 s of idling (the start drift);
  - 45 s after each block ends;
  - 180 s after the last block's reading (the end drift).
- **Where it runs:** a hidden one-off scheduled task on the owner's Windows box, as in the screen. The task and its temp folder are deleted afterwards.

## Scoring

Each block's quota use is how far a bucket fell between the reading before it and the reading after it. Each block's use is then corrected for refill: the refill rate per second (the mean of the two idle drifts) times the block's length.

- **Primary bucket:** Gemini 5h. The weekly bucket is reported only, since it moved coarsely in the screen.
- **Quota per call:** `q_today` is the mean of t1 and t2 divided by 20, and `q_bare` the same for b1 and b2.
- **Quota saving:** `S = 1 − q_bare / q_today`.
- **For comparison:** the saving the token counts would predict, `1 − bare total tokens / today total tokens`.

## Rule

- **Worth pursuing (go on to option A, the same-day Draft control):** S is 30% or more, and each bare block used less of the 5h bucket than each today block.
- **Not worth building (close):** S is below 15%, or the blocks' order does not hold.
- **Between 15% and 30%:** the owner decides.

## Limits

- **Other agy use on the owner's box during the run would mix in.** The interleaved order spreads the effect of that and of drift, but does not remove them.
- **The rule of how the 5h bucket refills is unknown.** The idle readings estimate it; they don't prove it.
- **Re-review calls only.** For output-heavy stages such as Draft the saving will be smaller, since output does not change.
