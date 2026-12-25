# Cross-family Review: results

Date: 2026-11-24. Protocol: `docs/2026-11-24-cross-family-review-protocol.md` (frozen before any call). Result: **fail**; recorded and stopped.

## What ran

136 Prompt Studio try calls (nothing saved), 68 per arm. Seven current-arm calls on daunyasan (`vertex-gemini-3.8-flash`, repeat 1) failed with HTTP 429 after five attempts and were run once more, all completing; the protocol had no rule for failures, so this retry is a recorded deviation. 15 distinct rewrites and flags went to one fresh blind Claude Opus assessor, arms hidden.

## Outcomes

| | Current Review runners | `vertex-deepseek-4.1-flash` |
|---|---|---|
| Positives caught (of 28) | 6 | 8 (7 after the correction below) |
| Controls: false changes or flags (of 40) | 1 | 1 |
| Controls: harmless rewrites | 4 | 1 |

Gate: the candidate needed at least 4 more catches; it had 2 by the scoring script. **Fail.**

Correction to the scripted count: the candidate's one #456 rewrite only changed "today" to "this time" and kept "by the specified date"; the assessor rated it faithful because it also rated the current #456 English faithful (a split with item 3's two assessors, who confirmed 期日に as "on the date"). Counting it as a catch is wrong, so the candidate's real figure is 7 against 6.

## By kind of slip

- Certainty (10 lines, 20 outcomes per arm): the current arm caught 4 outcomes (dc5fl #25400 twice, daunyasan #8717 twice), the candidate 5 (#25400 twice, #8717 twice, a flag on dc5 #3372 once more). Both kept most.
- Non-certainty (four lines, 8 outcomes per arm): dc5 #26156 (fatigue from 遊び疲れて) was caught by the current arm 2 of 2 and by the candidate 1 of 2. **Neither arm caught niizumalc #304 (workplace), #456 (timing) or #511 (scope) in any repeat.**
- The one false change, in both arms, was dc5fl #22759: "probably" added to a rhetorical だろう.

## Reading

A Review on another model family did not catch the slips that a Gemini Review keeps. On the referent, timing and scope slips that started this line of work, both families kept every one. The shared blind spot is not the model family: single-line Review, told to keep accurate lines by default, does not treat these English choices as errors. Cross-family Review is not worth a runner change on this evidence.

## Limits

Single-line requests, one candidate model, one assessor (who split with earlier assessors on #456), two repeats, the current arm differing by project, and the retried calls.

## Cost

137 calls, one assessor agent. No live data, settings or code changed.
