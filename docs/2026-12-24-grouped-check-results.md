# Grouped re-review check: results (2026-12-24)

**Passed all four bars.** Asking about every disputed line of a re-review request in one call caught the same real errors as one call per line, for 45% of the cost per line. This was a test only: at the time, the product sent one line per call. Grouped calls were merged to local `main` later the same day (`0f1ccee1`).

Rules were frozen before the run in `.superpowers/check-group/FROZEN.md` (git-ignored, with requests, replies and scripts).

## What was tested

The 158 lines Sol disputed in `docs/2026-12-24-rereview-flash-real-results.md`, 10 with real errors and 148 good by Claude's labels. Both arms ran once on `gpt-6.2-sol`, medium, through Codex with Custom agent on.

- **Grouped:** 40 calls, one per re-review request, all 158 lines (1 to 8 per call). Same rules, reworded for several lines. The scene is every line the single calls would have shown, with gaps marked.
- **Single:** today's request, one line per call, on the 10 real lines and 30 good lines drawn at random.

## Result

| Bar | Grouped | Single | |
|---|---|---|---|
| 1. Every call answered in full | 40 of 40 | 40 of 40 | pass |
| 2. Real errors caught (at least single less one) | 10 of 10 | 10 of 10 | pass |
| 3. Good lines cleared, same 30 (at least single less three) | 14 | 14 | pass |
| 4. Credits per line (at most half of single) | 0.103 | 0.231 | pass |

The arms gave the same verdict on 36 of the 40 shared lines. The other four split two each way (#3166, #5603, #21871, #26992).

| | Grouped | Single |
|---|---|---|
| Input tokens (cached) | 332,362 (92,800) | 248,319 (89,600) |
| Output tokens | 16,530 | 4,386 |
| Credits (est. from published rates) | 16.3 for 158 lines | 9.3 for 40 lines |
| Seconds per call | 11.8 | 5.5 |

## What it means for a full pass

At 158 disputes per 1,200 rewrites, `one-night-after` needs about 1,330 checks (est.):

- **Today:** about 310 credits, 1,330 calls.
- **Grouped:** about 140 credits, 340 calls. **Saving about 170 credits.**

This replaces the 600 to 800 credits estimated earlier the same day. That figure came from a run on 2026-12-19 with 11,616 input tokens per call; today's calls used 6,208. It assumes Custom agent is on for Codex on the server.

**Why grouping saves:** not because the lines share one 30-line scene, as first assumed. Disputes are spread over about 70 lines. Most of a single call is fixed overhead from Codex, which grouping pays once.

## What else it shows

- **The check does not lose real errors.** It confirmed all 10 in both arms.
- **The check is stricter than Claude's labels.** Grouped, it cleared only 66 of the 148 lines labelled good and upheld 82. Most of those are small shifts ("cancel" for "freeze", "dinner" for "a meal"), and a few are arguable errors (#1044, #14263, #13944). The two arms are judged on the same labels, so the comparison holds, but "148 good lines" is one reader's line on what counts as material.

## Limits

One game, one run per arm, 10 real errors, one labeller. A difference of one line is noise. H-scenes and explicit lines were left out. Other Escalate runners were not tested.
