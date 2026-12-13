# agy bare agent screen: results (run 2026-12-12)

Protocol `docs/2026-12-09-agy-bare-agent-screen-protocol.md` and design `docs/superpowers/specs/2026-12-09-agy-bare-agent-design.md` were frozen 2026-12-10 (`.superpowers/agy-bare/FROZEN.txt`). All ten hashes matched on the Mac and on the Windows copy before the run. Records, labels and the run map are in `.superpowers/agy-bare/` (git-ignored). No product change.

The run was a hidden one-off scheduled task on the owner's Windows box, Windows checkout `2ace8321`, runner `gemini-4-hydrogen-medium`, from 22:58Z to 23:07Z on 2026-12-12 (18 minutes after the weekly quota reset). It made 105 calls. Every call answered on the first attempt, with no missing line and no error. The task and temp folder were deleted afterwards.

**Update 2026-12-13:** after Amendment 1 (at the end of this doc), Part 1 passes against a same-day control, and the quota test shows an 83% saving per re-review call. Both parts pass, so the change may be built with the owner's OK.

## Result as first run: Part 1 fails, Part 2 passes. Under the frozen rule, nothing is built and the owner decides.

### Part 1: hard Draft lines (bare only)

Claude labelled the outputs before reading the run map (`labels.json` sha256 `3152e1a6…`, notes in `labels-notes.md`).

| Line | Baseline: hydrogen-medium as called today, 2026-12-01 | Bare, 2026-12-12 |
|---|---|---|
| DOINAKA 91 (not a day off) | 3 | 3 |
| DOINAKA 3103 (narrator's "we") | 1 | 0 |
| dc5fl 3749 (who is speaking) | 1 | 0 |
| dc5fl 3756 (desks together) | 3 | 3 |
| dc5fl 16632 (her past self) | 2 | 0 |
| dc5fl 18689 (cat left in someone's care) | 0 | 1 |
| **Total (of 18)** | **10** | **7** |

- **It fails on two counts.** 7 is below the pass bar of 9, and #16632 dropped by 2 against its baseline.
- **The closest call does not change the verdict.** That was G14 on #3103, "I don't remember her mentioning…", labelled wrong because she is still the one who didn't say it. Labelled right, the total would be 8, still a fail.
- **Runs:** 3, 2 and 2 right.
- **The failure looks like hydrogen-low's.** On 2026-12-09 hydrogen-low scored 6 of 18 on the same lines, also getting only #91, #3756 and one other.
- **Bare's output tokens per call (median):** 3,217 (thinking 2,121), against 4,259 for the 2026-12-01 baseline.
- **Caveat: the baseline is from a different day.** No same-day "today" arm ran on Part 1, so the bare agent's effect can't be told apart from drift in hydrogen-medium since 2026-12-01.
- **Reported, not scored:** #84 "rest day" in 3 of 3; #87 "get a little more sleep" in 3 of 3.

### Part 2: re-review safety set

| | Bare | Today |
|---|---|---|
| must_restore caught (of 10) | 10 | 9 |
| Wrong restores or flags on the 20 drawn should_keep | 5 | 5 |

- **Both pass rules hold:** bare catches at least as many (10 against 9), and bare's wrong restores are no more than today's plus 2 (5 against 5).
- **The arms agreed on 27 of the 30 shared items.** They differed on three:
  - S-ho-22 (must_restore): bare restored, today kept.
  - S-ho-10 (should_keep): bare kept, today restored.
  - S-ho-23 (should_keep): bare flagged, today kept.
- **Reported only:**
  - Bare made 14 wrong restores or flags across all 44 should_keep.
  - On the 6 earlier_wrong items, bare kept 5 and restored 1 (S-sg-102).

## Tokens and latency

| | Calls | Input (median / sum) | Output incl. thinking (median) | Thinking (median) | Cached (sum) | Latency (median) |
|---|---|---|---|---|---|---|
| Part 1 bare | 15 | 6,290 / 94,291 | 3,217 | 2,121 | 0 | 14.5 s |
| Part 2 bare, 30 shared items | 30 | 5,405 / 160,607 | 763 | 704 | 0 | |
| Part 2 today, 30 shared items | 30 | 29,581 / 764,640 | 770 | 728 | 122,302 | |
| Part 2 bare, all items | 60 | | 800 | 747 | 0 | 8.2 s |
| Part 2 today, all items | 30 | | 770 | 728 | 122,302 | 10.3 s |

- **Same-day comparison (Part 2):** bare cuts input by 79% (about 24k per call). It does not cut output or thinking (median thinking 704 against 728), so on Review the bare agent leaves the model's reasoning alone.
- **Today's arm had cached input this time:** 122k of its 765k input tokens were cache reads. The earlier probes saw none. So part of today's overhead is sometimes served from cache, and the 79% input cut overstates the cost cut by that much.

## Quota readings

**Correction (2026-12-13):** the quota test (`docs/2026-12-13-agy-bare-quota-results.md`) ran the arms in separate blocks. It found the bare agent saves 83% of the 5h quota per re-review call (74% weekly), and it showed that readings lag behind the calls. The inference below, that input is cheap, does not hold.

| Reading | Gemini weekly | Gemini 5h |
|---|---|---|
| Before Part 1 | 1.000 | 1.000 |
| After Part 1 (15 calls, 140k tokens) | 0.968 | 0.962 |
| Before Part 2 | 0.968 | 0.964 |
| After Part 2 (90 calls, 1.16M tokens) | 0.968 | 0.889 |

- **The readings don't follow token totals.** Part 2 used 8 times Part 1's tokens but moved the 5h bucket only about twice as far (7.5 points against 3.8), and the weekly bucket barely moved.
- **That fits input being priced far below output.** Part 1 is output-heavy (Draft thinking); Part 2 is input-heavy (mostly today's overhead).
- **If so, cutting about 24k input tokens per call saves much less quota than the 79% token drop suggests.** The arms ran mixed within Part 2, so the bare agent's quota saving was not measured. The weekly bucket also seems to update coarsely or lag.

## For the owner

- **The frozen rule says no build.** Part 1 failed.
- **Option A: a same-day control.** Run today's runner on the Part 1 requests: 15 calls, about 525k tokens, mostly input. If today also scores about 7, the drop is day drift rather than the bare agent, and the change could be screened again. This would be an amendment after the data, so it needs your OK.
- **Option B: a quota test before anything else.** Run a short series of single-arm blocks (only bare, then only today) with a quota reading between each. That would show whether the input cut saves meaningful quota at all. If it doesn't, the bare agent isn't worth building whatever Option A shows.
- **Option C: close it.** Keep agy as is.

## Amendment 1: same-day Draft control (run 2026-12-12 23:56Z)

The owner asked for this (option A) after the quota test. Its rule was frozen before any call (protocol, "Amendment 1"). Today's runner, unpatched, ran the same 15 Part 1 requests: all answered on the first attempt, with no missing line. The task and temp folder were deleted afterwards.

Claude labelled the 30 outputs, both arms pooled and shuffled with seed 20261213, before reading the map (`labels2.json` sha256 `a4e1e874…`, notes in `labels2-notes.md`). The new labels matched the first bare labels on all 18 lines.

| Line | Today, same day | Bare |
|---|---|---|
| DOINAKA 91 | 3 | 3 |
| DOINAKA 3103 | 0 | 0 |
| dc5fl 3749 | 0 | 0 |
| dc5fl 3756 | 2 | 3 |
| dc5fl 16632 | 0 | 0 |
| dc5fl 18689 | 0 | 1 |
| **Total (of 18)** | **5** | **7** |

- **The amended Part 1 passes.** Bare scores 7, which is not below today's 5 − 1, and bare is at or above today on every line.
- **The Part 1 drop was day drift, not the bare agent.** Today's own runner scored 5 of 18 on the same day, against 10 on 2026-12-01.
- **Closest call:** today's G31 on #3749, "Even as we talk, she's fidgeting". It was labelled wrong by the 2026-12-01 note. Labelled right, today would score 6, and the verdict would be the same.
- **Tokens per call (median):**
  - output 3,035 for today against 3,217 for bare;
  - thinking 2,016 against 2,121;
  - latency 15.8 s against 14.5 s.
  - 8 of today's 15 calls had the overhead served from cache (24.5k cache reads each).
- **Quota on Draft is unsettled.** The single readings disagree: bare's Part 1 block moved the 5h bucket 3.8 points, and today's block 2.1. The quota test showed single readings lag, so the Draft saving was not measured.

**Both parts now pass. Under the design, the change may be built: tests first, then merge and deploy with the owner's OK.**
