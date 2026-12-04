# Re-review cascade screen 2: results (2026-12-04)

This was an experiment only, offline, with no product change. The protocol is `docs/2026-12-04-rereview-cascade-2-protocol.md`, frozen at 2026-12-04T00:26Z. Records are in `.superpowers/rereview-cascade-2/` (git-ignored).

## Verdict

**Failed gate 2 under the frozen rule, but only through two blocked calls, not a wrong judgement.** Every other gate passed.

| Gate | Result | Bar |
|---|---|---|
| 1. Blatant plants, adjudicator alone | **40/40** | at least 38/40, none missed twice |
| 2. Subtle plants against today's re-review | cascade **38/40**, today's re-review 40/40. **Q-1999 counted as let through twice** | at least today's count minus 2, **and no plant today catches twice is let through twice** |
| 3. Restore bugs kept as Fluency | #1068 **3/3**, #3888 **3/3** | each at least 2/3 |
| 4. Keep set kept | **62/63** (control 11/63) | at least 38/63 |

## Why gate 2 failed

- **Both "misses" were blocked calls.** The two cascade misses are the two repeats of Q-1999. Both neon calls were **blocked by agy's prompt filter** and returned no answer.
  - The scene is the dorm scene, with nudity in the surrounding lines.
  - The frozen scoring counts a failed call on a plant as a miss.
- **On the 38 subtle-plant outcomes neon answered, it caught 38 of 38.**
- **Today's re-review (hydrogen) was not blocked on the same plant** and caught it both times. Its prompt carries a shorter context.
- **Product implication:** a blocked adjudicator call needs a fallback. The safe one is to keep today's re-review decision, which restores here. With that fallback, the cascade would have caught 40 of 40 and passed every gate.
  - That is a different scoring rule from the frozen one (failure = miss).
  - Adopting it now is a rule change after the data, so it is the owner's decision.

## Other results

- **#1068 is now kept as Fluency ("bit her") in 3 of 3.** The recall block brought in the earlier lines where Yuuto bites the woman's hand. This was designed after seeing #1068 fail, so it is weak evidence for referents in general.
- **Keep set 62/63.** The one restore (#1242, run 3) gave a defensible reason: the rewrite moves the negation ("doesn't mean it's bad news") against the Japanese.
- **Descriptive:**

  | Set | Cascade kept | Control kept |
  |---|---|---|
  | Nuance | 12/12 | 1/12 |
  | S should-keep | 44/44 | 33/44 |
  | S earlier-wrong | 5/6 | 1/6 |
  | S old hedge "must restore" | 9/10 | 0/10 |

- **Errors:** 2 adjudicator errors, both the Q-1999 filter blocks.

## Records

- `records/adjudicator.jsonl`, `control-plants.jsonl`, `selfcheck.jsonl`, `run.log`.
- `score.json`, `cases.json`, the plant files.
- `FROZEN.txt`.

## Deviation 1 (the owner's decision after the result)

- **Decision:** the owner accepted the fallback rule "a blocked or failed adjudicator call keeps today's re-review decision" as part of the design, and the screen counts as passed. This is a rule change after seeing the data.
- **Effect:** under it, gate 2 is 40/40 against today's 40/40, with no plant let through. The next step is a product spec for the owner to approve before any code.
