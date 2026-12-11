# Scene notes before Draft: results (2026-12-11)

Protocol: `docs/2026-12-11-scene-notes-protocol.md` (frozen 2026-12-11T08:24:20Z, hashes in `.superpowers/story-notes/FROZEN.txt`; the harness hash was unchanged at the run).

## Arm 1: `vertex-gemini-3.8-flash` (run 2026-12-11 11:32 to 11:35 UTC)

12 scene calls, all answered and parsed the first time; 2,929 to 6,801 prompt tokens, 7 to 30 s per call. 108 distinct notes after pooling (run hidden), labelled by Claude against the whole scene. Labels and reasons: `.superpowers/story-notes/arm1/labels.json`.

| Run | P1 (f161) | P2 (f178) | P3 (f180) | P4 (f153) | Hits | Wrong |
|---|---|---|---|---|---|---|
| r1 | hit | miss | miss | miss | 1 | 0 |
| r2 | hit | miss | miss | miss | 1 | 0 |
| r3 | hit | miss | miss | miss | 1 | 1 |

**Arm 1 fails** (the bar is 3 of 4 points in 2 of 3 runs). Arm 2 was cancelled (below), so the idea stops here.

- **P1:** each run noted on #17816 that 由岐子さん is Mizuha. The key names #17816, so these count.
- **P3:** each run noted the same on #19513, the line that introduces the name in f180, but no note sits on P3's own lines (#19514 to #19528). Counted as a miss by the frozen key. Counting it as a hit would give 2 of 4 per run, which still fails.
- **P2:** no run wrote anything on #19387 (who said 定期健診).
- **P4:** two runs noted on #16633 that Menoa asks them to brief her past self, but none named the subject of たどり着く on #16632.
- **Wrong (1):** r3 calls Souma's home world "Kagami no Kuni" (#19586). カガミの国 is the other realm they visited (#19588).
- **Unsure (2):** the narrator ボク of f153 #16590–16603 is given as "Shou" in one run and "Kuro" in two. Neither name is in the cast, so the scene can't confirm either; both are left out of the count.
- **Other notes:** they were correct but mostly easy: Souma narrating, 二人 = Menoa and Kako, Genzo speaking the ??? line. The model wrote notes where the scene is plain and skipped the lines where Draft went wrong.

## Arm 2

Cancelled 2026-12-12 by the owner, before it ran: the referent test set (`2026-12-11-referent-bench-results.md`) found 4 referent errors in 375 Draft lines, so even a pass could reach only a handful of errors per game. The Windows task and its folder are deleted; arm 1's records are in `.superpowers/story-notes/arm1/`.
