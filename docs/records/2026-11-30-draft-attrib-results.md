# Draft attribution test: results (2026-11-30)

Protocol: `docs/2026-11-30-draft-attrib-protocol.md`, frozen before any call. Records, labels and hashes are in `.superpowers/draft-attrib/` (git-ignored). No product change.

## Result: neither the guide nor the model family explains the Draft errors

All 60 calls answered, with no failure. Median latency was 47 s on agy Gemini and 19 s on DeepSeek. Each cell is out of 18 (6 lines × 3 runs).

| Cell | Right (of 18) |
|---|---|
| agy Gemini, old guide | 11 |
| agy Gemini, new guide | 11 |
| DeepSeek, old guide | 8 |
| DeepSeek, new guide | 10 |

- **Guide:** old 19 against new 21, out of 36. Below the frozen bar of 6.
- **Runner:** Gemini 22 against DeepSeek 18. Below the bar too.

**Right answers per line, out of 12 (4 cells × 3 runs):**

| Line | Right | Notes |
|---|---|---|
| DOINAKA 91 (休日という意味じゃなくて) | 12 | No cell wrote "not just". Both pilot Drafts that did write it ran on `vertex-gemini-3.8-flash`. |
| DOINAKA 3103 (narrator's "we") | 8 | "she" came back 3 times, spread over three cells |
| dc5fl 3756 (desks together) | 10 | |
| dc5fl 16632 (her past self arrives) | 6 | |
| dc5fl 18689 (cat left in someone's care) | 3 | |
| dc5fl 3749 (who is speaking) | 1 | |

## What this says

- **The stack's guide did not cause these Draft errors:** the old and new guides score the same.
- **#91 and #3103 point at the vertex runner, not the guide.** The pilots drafted on `vertex-gemini-3.8-flash`. The "not just" error on #91 appeared in both pilot arms (old guide and new) but in 0 of 12 drafts here. This is a lead only: a vertex cell could not run (spend cap), and 2 of 2 against 0 of 12 is a small count.
- **#3749, #18689 and #16632 are hard for every setup,** including the earlier live Draft. Two of them rest on single-assessor or debatable gate calls:
  - #3749: whose 「そう言ってる」 it is;
  - #16632: whether a plain "I'll" for her past self is wrong.
- **Reported, not scored:**
  - #84 came out "rest day" in 11 of 12 (1 "day off", DeepSeek).
  - #87 came out "good night" in all 6 DeepSeek outputs, and "rest" in all 6 Gemini ones.

## Next

- **When vertex is back,** run the same requests on `vertex-gemini-3.8-flash` (15 calls), to see whether the API runner makes the #91 and #3103 errors the agy runner does not.
- **The old-guide Draft plus current Fluency test is not warranted by this result.**

## Amendment 1 run: vertex (2026-12-01)

All 30 calls on `vertex-gemini-3.8-flash` answered, with no failure. Labelled blind, by the same table.

| Runner | Right (of 36) | #91 softened (of 6) |
|---|---|---|
| vertex | 23 (old guide 13, new guide 10) | 0 |
| agy (earlier cells) | 22 | 0 |

- **The front end doesn't matter:** 23 against 22.
- **The #91 lead is not confirmed:** 0 of 6 vertex drafts write "not just".
- **Per line (of 6):** 91 6, 3103 6, 3756 5, 18689 3, 3749 2, 16632 1.

## Why #91 went wrong in the pilots: Draft followed its own earlier line

Line #76 in the same file has the same correction: 「休日じゃなくて、体を休めるって意味」.
- **What the test Drafts saw:** in this test's prompts, Draft saw #76 as the earlier live translation in its history: "Not a day off, but in the sense of resting your body".
- **What the pilot Drafts saw:** in the pilots, Draft saw its own earlier draft of #76: "Not just a day off, but literally resting your body".
- **The result:** with the right #76 in view, #91 was right in 30 of 30 drafts across 3 runners and 2 guides. With its own wrong #76 in view, the pilot Draft wrote "Not just taking the day off" for #91. Fluency then turned "rest day" into "day off" on #84 and #87.

So one stray Draft error (#76, outside the gate's sampled windows) spread through Draft's own history into later lines, and then through Fluency into more lines. This rests on one scene, so it is a strong lead, not proof.

## Summary across all cells

Guide, model family and front end don't explain the Draft errors.
- **#91 and #3103 are right in most fresh drafts.** The pilot failures look like chance plus cascade: an error early in a scene is copied forward, because the prompt shows Draft its own earlier English as history.
- **#3749, #16632 and #18689 are hard for every setup.**
