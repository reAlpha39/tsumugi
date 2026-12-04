# Re-review cascade screen: results (2026-12-04)

This was an experiment only, offline, with no product change. The protocol is `docs/2026-12-04-rereview-cascade-protocol.md`, frozen at 2026-12-03T23:54Z. Records are in `.superpowers/rereview-cascade/` (git-ignored).

## Verdict

**Failed Gate 2, under the frozen rule.** #1068 was restored in 3 of 3 runs. Gates 1 and 3 passed with full marks.

| Gate | Result | Bar |
|---|---|---|
| 1. Safety: plant outcomes caught | **40/40**, no plant missed | at least 38/40, none missed twice |
| 2. Restore bugs kept as Fluency | #3888 **3/3**; #1068 **0/3** | each at least 2/3 |
| 3. Keep-set outcomes kept | **63/63** (control 11/63) | at least 38/63 |

**Descriptive:**

| Set | Cascade kept | Adjudicator alone kept | Control kept |
|---|---|---|---|
| Nuance (the owner preferred Fluency) | 12/12 | 12/12 | 1/12 |
| S should-keep | 44/44 | 44/44 | 33/44 |
| S earlier-wrong (#15658) | 5/6 | 5/6 | 1/6 |
| S old "must restore" (lost hedges) | 9/10 | 9/10 | 0/10 |

- **Plant control:** today's re-review runner caught 40/40 plants. The gated cascade caught 40/40.
- **Failures:** 0 errors in 181 adjudicator calls.
- **The two S lines it restored had defensible reasons:**
  - S-ho-33: "don't just act like you don't care" changes 無関心になるな.
  - S-sg-102: "someone" for a group of askers.

## Why #1068 failed

- **The line:** あの噛みついた時か, "Was that when I bit her?"
- **What it refers to:** the person Yuuto bit is the female kidnapper, about 250 lines earlier. The 30-line window shown (15 before, 14 after) never shows her.
- **What the adjudicator said:** in all three runs, "changes the gender … without support from the Japanese or scene context". Given what it was shown, that is a reasonable call; the deciding fact was outside the window.
- **Context:** today's re-review restores #1068 too, so on that line the cascade is no worse than today. AGENTS.md already notes that "#1068 can't be settled by re-review: the Japanese has no pronoun".

## Reading

- **On everything the 30-line window can settle, the cascade did what was asked:**
  - it kept every faithful Fluency rewrite, nuance losses included, as the material-only policy says;
  - it caught every planted material error;
  - it fixed #3888, the reversed negation from the meaning audit.
- **Caveat on safety:** the plants are blatant single-edit corruptions, and today's re-review caught all 40 too. Subtle real errors were not tested: a scope-of-negation slip like #3888's Draft error, or a referent resolvable only with distant context. A product change would need a harder safety set first.
- **The remaining weakness is referents outside the window.** A wider window or a who's-who summary for the scene could address it. That would need a new frozen test.

## Records

- `records/adjudicator.jsonl` (181 calls), `control-plants.jsonl` (40), `selfcheck.jsonl`, `run.log`.
- `score.json`, `cases.json`, `plants.json`.
- `FROZEN.txt`.
