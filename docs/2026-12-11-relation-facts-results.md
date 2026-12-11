# Relationship facts on characters: results (2026-12-11)

Protocol: `docs/2026-12-11-relation-facts-protocol.md` (frozen 2026-12-11T08:24:20Z).

## Arm 1: `vertex-gemini-3.8-flash` (run 2026-12-11 11:34 to 11:35 UTC)

6 calls (2 batches × 3 runs), all answered. Labels: `.superpowers/story-notes/arm1/labels.json`.

| Character | Fact | Runs | Label |
|---|---|---|---|
| あいか | She has a mother. | 3 | correct (trivial) |
| 八坂 愛乃亜 | 八坂 可子 is her younger sister. | 3 | correct |
| 由岐子 | She has a daughter. | 3 | correct by the rule (#24101: the daughter appears in a vision of the future) |
| 玖星 創眞 | He has a grandchild. | 2 | correct by the rule (the same vision) |
| 白河 灯莉, 桜来 瑞花 | none | | |

11 facts, 0 wrong, 0 known. **Arm 1 fails** (it gave 4 distinct correct facts; the bar is 5), and only one of the four is useful (Kako is Menoa's sister). The two vision facts are worded as present-day facts, which could mislead Draft, although the rule counts them as correct. Arm 2 was cancelled 2026-12-12 before it ran (see the scene notes results), so the idea stops here.
