# Fluency on another model: results (2026-12-01)

Protocol: `docs/2026-12-02-fluency-runner-protocol.md`, frozen before any model call. Records, seals, answers and hashes are in `.superpowers/fluency-runner/` (git-ignored). No product change.

## Run

**Shared checkpoint:** a fresh backup of live dc5fl, 12 files and 1,428 lines. Draft and first Review ran on `vertex-gemini-3.8-flash`, and 1,425 lines were eligible for Fluency in every arm.

| Arm (Fluency runner) | Fluency rewrote | Re-review restored | Restore rate | Final words per line (240 window lines) |
|---|---|---|---|---|
| control (`vertex-gemini-3.8-flash`) | 424 | 38 | 9.0% | 9.22 |
| deepseek (`vertex-deepseek-4.1-flash`) | 709 | 38 | 5.4% | 9.23 |
| hydrogen (`gemini-4-hydrogen-medium`, agy) | 528 | 60 | 11.4% | 9.07 |

**Two infrastructure interruptions:**
- **DeepSeek arm:** 16 Escalate calls were refused because OpenRouter's $30 workspace daily budget ran out. One of those lines (#24353) is in a read window. Leaving it out does not change the screen.
- **Hydrogen arm:** stopped by hand at its start for the same reason, then restarted from the checkpoint copy once the owner raised the budget. It finished with no failed calls.

## Screen

- **DeepSeek: out.** Its lines were not tighter: 9.23 against 9.22 words per line (9.22 against 9.20 without #24353). Its Codex gate was not run.
- **Hydrogen: passed all three checks:**
  - restore rate 11.4% (limit 20%);
  - 9.07 words per line against 9.22;
  - Codex meaning gate on the packet-1 windows: control 1 and hydrogen 2 confirmed errors (limit control + 1).
    - **#12448**, "grown so attached to us", is in both arms, from the shared Draft.
    - **#24274** is hydrogen only: 「普段の姿で」 ("in her usual form") became "in my true form".
  - **Two rulings, both recorded:** an assessor filed #12448 under the wrong chunk number, and an early record line was written by a failed shell chain before any Codex call.

## Owner's read (hydrogen against control, blind, sides sealed)

| Packet | Hydrogen | Control | Tie |
|---|---|---|---|
| 1 | 8 | 3 | 1 |
| 2 | 7 | 4 | 1 |
| Total | 15 | 7 | 2 |

- Every pick was "slight". The owner picked side A in 16 of 22 decisive windows; hydrogen was on side A in 12 of 24.
- **The frozen bar is not met.** Packet 1 landed in the 7–9 band, so packet 2 was read, and hydrogen needed at least 17 of 24 in total.
- On 22 decisive windows, 15–7 has a one-sided sign-test p of about 0.07. It is a consistent lean, not a clear win.

## Decision (frozen)

Fluency stays on Gemini 3.8 Flash where it runs on the API, and a Fluency model swap is closed alongside the guide and prompt attempts.

**Note for the owner:** since 2026-12-01 every project's agy stages run on `gemini-4-hydrogen-medium`, because agy no longer serves Gemini 3.8 Flash. Any project whose Fluency slot was on agy already uses hydrogen. This result says that is not worse to the owner's eye (15–7), but it is not a proven gain.
