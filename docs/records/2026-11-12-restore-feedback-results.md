# Restore feedback check: results (2026-11-12)

Protocol: `docs/2026-11-12-restore-feedback-protocol.md` (written before any call). Manifest with IDs, SHA-256s, tokens and latency: `docs/2026-11-12-restore-feedback-manifest.json`. Raw replies and assessor packets stay private.

## Outcome

The decision rule passed: Part B merges.

| Arm | Outcomes | Kept the named fact (both assessors) | Jointly material loss | Any material loss | Minor loss (both) | Mean naturalness | Fits 44 x 3 | Median output tokens | Median latency |
|---|---|---|---|---|---|---|---|---|---|
| current | 21 (1 reply without text) | 12 | 0 | 0 | 15 | 3.75 | 19 of 20 | 4,168 | 34 s |
| block | 21 | 21 | 0 | 0 | 15 | 3.86 | 20 of 21 | 9,221 | 65 s |

Per state, kept outcomes out of three (current against block): j34-1064 0 / 3, j34-8532 3 / 3, j34-8554 3 / 3, j34-8639 3 / 3, j34-27079 1 / 3, j35-994 2 / 3, j35-27079 0 / 3. The block never did worse than the current request on any state; the gain sits in the three states where today's Escalate repeats the restored loss (#1064, both #27079 states) and partly in #994.

The two assessors agreed on every "kept" judgment (41 of 41) and on 37 of 41 loss grades. Neither marked any candidate in either arm as a material loss.

## Cost

With the block, Escalate thought about twice as long on these lines: median output 9,221 against 4,168 tokens and 65 s against 34 s per call. The block reaches only lines whose current text is a restore of an Auto-fix candidate: 5 lines in job 34 and 2 in job 35, so the added cost per run is a few minutes on the API runner.

## Run

Seven states on six `dc5fl` lines, frozen on SQLite backups as the protocol describes; all seven held a stored rejected candidate, and #1064 held two restores. 42 serial calls to `vertex-gemini-3.8-flash`, three repeats per arm, run on the owner's Windows box as a one-off scheduled task in the logged-in session, because an SSH logon cannot read the Windows credential store; the task and the temporary folder were deleted afterwards. One call in the `current` arm (j34-1064, repeat 1) returned no text and counts as not kept. The live `dc5fl` database hash and job list were the same before and after.

Assessors: two fresh Claude Opus agents in isolated contexts, given only the blind packet (source, five lines either side, the earlier faithful English, the restore notes, anonymous candidates). The packet gave both #27079 states the same label prefix; each assessor separated them by order, and the merge mapped them back by that order. The spec and AGENTS.md name native Sol assessors; the owner chose Claude subagents for this session's work, so this gate rests on Claude assessment. A Sol re-assessment can reuse the private packets without new model calls.

## Limits

Seven states on one project, one runner, three repeats: a direction check, not a rate. "Kept" and "loss" are AI judgments without a bilingual human check. The flags Escalate saw were not reproduced. The block raises Escalate's thinking time on the lines it reaches; it has no length cap, so a very long rejected candidate could push a line to `ESCALATE_TOO_LONG`, which fails visibly. Latency and tokens are those of the attempt that succeeded; the script did not hook the runner's retry callback, so a call that timed out and then succeeded would not show its earlier attempt.
