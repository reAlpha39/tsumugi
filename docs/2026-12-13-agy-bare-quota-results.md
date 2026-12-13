# agy bare agent: quota test results (2026-12-13)

Protocol: `docs/2026-12-13-agy-bare-quota-protocol.md`, frozen before any call (`.superpowers/agy-quota/FROZEN.txt`). `score.py` was hashed during the run, before any record was read. No product change.

The test ran on the owner's Windows box from 23:35Z to 23:51Z on 2026-12-12, as a hidden one-off task (removed afterwards). It made 80 calls, all answered on the first attempt, with no errors.

## Result: worth pursuing

On the frozen rule, the 5h saving is 30% or more and each bare block used less than each today block.

| Block | Arm | 5h used (points) | Weekly used (points) | Total tokens | Cache reads |
|---|---|---|---|---|---|
| t1 | today | 3.37 | 0.34 | 362,583 | 244,564 |
| b1 | bare | −0.17 | 0.05 | 121,329 | 0 |
| t2 | today | 2.04 | 0.90 | 364,551 | 244,591 |
| b2 | bare | 1.10 | 0.28 | 122,351 | 0 |

**Quota per call:**

| Bucket | Today | Bare | Saving |
|---|---|---|---|
| Gemini 5h | 0.135 points | 0.023 points | 83% |
| Gemini weekly | 0.031 points | 0.008 points | 74% |

- **Expected from the token counts:** `score.py` predicted a 66% saving. But agy leaves cache reads out of `input_tokens` and `total_tokens`: about half of today's calls had the 24.5k overhead served from cache, and those calls report only about 5k input.
  - Counting cache reads, today used 1,216k tokens against bare's 244k, an 80% saving.
  - That matches the measured 83%.
- **Cache reads cost quota.** They seem to be charged about like ordinary input. Bare had none.
- **Output and thinking were the same in both arms:** 15.9k and 18.3k output per today block, against 14.7k and 15.7k per bare block.
- **Idle drift was 0 in both 180 s windows.** No refill was seen, so no correction was applied.

## Caveats

- **The readings lag behind the calls.**
  - b1's 5h reading rose slightly (−0.17), and the weekly bucket fell 0.7 points while nothing of ours ran before the test (23:07Z to 23:35Z).
  - So part of each block's use shows up in the next reading. The arms alternate, so the lag mostly moves today's use into the following bare block, which makes the saving look smaller, not larger.
- **This corrects the screen's quota note.** `docs/2026-12-09-agy-bare-agent-screen-results.md` read its small Part 2 movement as a sign that input is cheap. This test, with single-arm blocks, shows the overhead does cost quota; the screen's reading was most likely lag.
- **Re-review calls only.** Draft calls are output-heavy (about 3k output against about 6k bare input), so the saving per Draft call will be smaller.
- **Other agy use on the box during the run can't be ruled out.**

## Next

By the frozen rule, go to option A: a same-day "today" arm on the Part 1 hard Draft lines. That settles whether the Draft drop (bare 7 of 18 against a 2026-12-01 baseline of 10) is the bare agent or day drift. It changes the screen after its data was seen, so it needs the owner's OK.
