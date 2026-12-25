# Meaning audit of today's pipeline output: results (2026-12-03)

Protocol: `docs/2026-12-03-meaning-audit-protocol.md`, frozen before any assessor call; Amendment 1 was added under its decision rule. Records, plants and hashes are in `.superpowers/meaning-audit/` (git-ignored). No Gemini call, no product change. No Codex session ran a command.

## Material

- **Lines:** 840 lines of today's live pipeline output (length-budget control, DRACU-RIOT!, 28 windows).
- **Planted:** 12 sealed errors.
- **Assessors:** two Codex `gpt-6-luna` assessors per run; one-sided material calls go to a third session.

## Planted errors: recall

| | Run 1 (first brief) | Run 2 (tightened brief, Amendment 1) |
|---|---|---|
| Assessor 1 flagged | 7 | 7 |
| Assessor 2 flagged | 7 | 7 |
| Either | 7 | 9 |
| **Confirmed material** | **7** | **9** |

**By type:**

| Plant type | Run 1 | Run 2 |
|---|---|---|
| Referent (3) | 3 | 2 (#2731 missed by both) |
| Wrong fact (2) | 2 | 2 |
| Negation (2) | 2 | 2 |
| Dropped clause (3) | 0 | 2 (#3164 missed) |
| Dropped detail (2) | 0 | 1 (#1434 missed) |

- **Run 1 missed every omission.** Neither assessor flagged any of the 5 dropped-content plants. This audit shows one version per line.
  - **The earlier paired gates were different:** they showed two versions side by side, where a dropped phrase is easier to see (the stack gate caught #16622's dropped phrase).
  - **So this does not show those gates were blind.** Whether they were is not measured.
- **Run 2 meets the rule (9 of 12),** so its natural count stands. But 9 of 12 is in-sample.
  - **How it was reached:** the tightened brief was written after seeing that every miss was an omission, then rerun on the same 12 plants.
  - **Each assessor alone still caught 7 of 12,** the same as run 1. The rise to 9 comes from the two assessors missing different plants, plus adjudication.
  - **It lost a referent plant** that run 1 caught.
  - **So this does not show the tightened brief is better.** It shows that two assessors with adjudication rescue misses. The brief needs a fresh plant set before any single gate is trusted on omissions.
- **Never caught in either run:** #3164 (a dropped reason) and #1434 (a dropped object replaced by a vaguer one).

## Natural errors

**1 confirmed material error in 828 unplanted lines (0.12%), found in both runs.**
- Allowing for about 75% recall, today's rate is roughly 1–2 per 840 lines.
- The 95% upper bound from one observed error is about 0.6%.

**#3888** (梓): 別に、男の子と顔をこんなに近づけることなんてなかったから、ちょっとドキドキするとか、そういうわけじゃないんだよ。
- **The error:** the shipped English says "It's not like I've never been this close to a guy's face before…", which reverses the point: she has *not* been this close before.
- **Origin:**
  - **Draft (hydrogen) made it.** The earlier live Draft on Gemini 3.8 Flash had it right.
  - **Fluency fixed it:** "It's not like my heart's racing because I've never been this close to a guy before…".
  - **Re-review restored Draft's wrong line** with the note: "Current English says 'a guy' and drops ', okay?'; the Japanese 顔をこんなに近づける specifically refers to getting close to a guy's face."
- **This is the #1068 pattern again:** re-review restores over a nuance and puts back a material error.

**Also flagged, not confirmed:**
- #2473, "Gecchou Academy" against Tsukinaga elsewhere: a name-consistency issue, judged not material on the context shown.
- #497, "snooping around": judged not material.
- 1 minor in run 1 and 2 in run 2.

## What this says

- **Today's pipeline makes few material errors** on this game: about 1 in 800 lines, near or below what our gates can resolve.
- **Two lessons for meaning gates:**
  - Keep two assessors with adjudication, because one assessor caught 7 of 12 in each run.
  - Whether the tightened brief catches omissions better is not shown, because its 9 of 12 is in-sample. Test it on fresh plants before relying on it.
- **Whole-output meaning A/Bs can no longer tell arms apart.** At about 1 error per 800 lines, an 840-line A/B sees 0 to 2 errors per arm. Meaning work has to target a specific class of error.
- **The one natural error went through re-review's restore,** the track the owner closed on 2026-12-01. It is a lead, not a case for reopening that track on one line.
