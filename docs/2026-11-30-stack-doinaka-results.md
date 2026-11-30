# Stacked pilot, DOINAKA replication: results (2026-11-30)

Protocol: `docs/2026-11-30-stack-doinaka-protocol.md`, frozen before any model call. Raw text, seals, answers and records: `.superpowers/stack-doinaka/` (git-ignored).

**Decision: the dc5fl result did not replicate. No product change.**
- **The owner's read:** the stacked candidate won 7 of 12 windows; the bar was 9.
- **The meaning gate:** it failed under the owner's "no worse overall" rule, with 4 confirmed errors in the candidate against 2 in the control.

## Run

- **Base:** a fresh backup of live DOINAKA (`eb8519a1…`). Live DOINAKA was unchanged by the run: the same sha before and after.
- **Scope:** 12 files, 1,122 lines.
- **Arms:** both new, on copies.
  - **Control:** the live guide and templates.
  - **Candidate:** the dc5fl stack, with the guide edits applied mechanically to DOINAKA's guide.
- **Runners, both arms:** every model stage on `vertex-gemini-3.8-flash`; Auto-fix on `gemini-4-hydrogen-medium`.
- **Timings:**
  - control ran 02:32–02:48Z;
  - candidate ran 02:48–03:20Z.
  - There was no restart.
- **Key:** $70 left before the run, $56.38 after.
- **Gates passed:** no omissions; Triage 2 against 2; all 12 windows differ.

## Read

The owner read a short packet: up to 3 differing lines from each of 12 fresh windows. None of the lines were from the 30 benchmark chunks.

| | Candidate | Control |
|---|---|---|
| Wins | 7 | 5 |
| Clear wins | 3 | 1 |

- **No side lean:** the owner picked side A 7 times and side B 5 times. The candidate was on side A in 6 windows.
- **Below the bar:** the bar was 9 of 12, frozen before the run, with no further read allowed.

## Meaning gate

**Procedure:** as in the dc5fl pilot.
- **Sessions:** Codex `gpt-6-luna` at reasoning effort high, in isolated folders.
- **A:** 2 assessors × 2 files of 6 windows.
- **B:** 2 single-version sessions on 6 single-assessor allegations.
- **C:** 1 adjudication session on 6 lines and 9 allegations.
- **Integrity checks:**
  - no session ran a command;
  - every reply was hashed before parsing;
  - every chunk and version is accounted for.

| | Candidate | Control |
|---|---|---|
| Confirmed errors (count) | 4 | 2 |
| of which shared and equal | 1 | 1 |
| Alleged, not confirmed | 0 | 1 |
| Unresolved | 0 | 0 |

**The candidate's errors:**
- **Window 2:** three lines render お休み (a rest day) as "a day off". The third, "not just a day off", is shared with the control.
- **Window 12:** a narration line moves the thought to Asumi ("She hadn't said anything…").

Three of these were confirmed by the adjudicator alone; the single-version check called them fine. The rule counts an adjudicator's "yes".

**The control's errors:**
- the shared line in window 2;
- one line that adds teasing (#2745), which both assessors flagged.

## What the stack did

| | Control | Candidate |
|---|---|---|
| Fluency rewrites | 111 of 1,122 | 379 of 1,122 |
| Re-review restored | 22 of 112 | 45 of 379 |
| Final words per line | 9.91 | 9.62 |
| Calls | 168 | 361 |
| Tokens in / out | 0.74M / 0.51M | 1.54M / 0.93M |

As on dc5fl, most of the change came from Fluency.

## Across both games

| | dc5fl | DOINAKA |
|---|---|---|
| Owner's read, candidate wins | 13 of 17 | 7 of 12 |
| Meaning errors, candidate against control | 3 against 4 | 4 against 2 |

- **Combined read:** the candidate won 20 of 29 windows.
- **Not replicated:** the replication bar was not met, and on DOINAKA the meaning count went the other way.

## Limits

- **Scale:** one run per arm, and 3 lines per window in the read.
- **The owner knows DOINAKA's official English,** and the candidate's 8 DOINAKA example pairs are this game's own lines. None was in a read window.
- **Narration stays in the present tense** in both arms.
- **Assessors:** the Codex assessors are close to one judge.
