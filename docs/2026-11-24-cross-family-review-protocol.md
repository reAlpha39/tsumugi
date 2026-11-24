# Cross-family Review: protocol

Date: 2026-11-24. Frozen before any call. Approved by the owner the same day ("do 1 and 2 together").

## Question

Every traced semantic slip so far entered at Draft and survived a Gemini Review (the same family as the Draft runners). Does a Review run on another model family, `vertex-deepseek-4.1-flash` (already configured as niizumalc's Fallback runner), catch more of these known slips than each project's current Review runner, without more false changes on faithful lines?

## Arms

- Current: each project's own Review runner (dc5 and dc5fl `gemini-3.8-flash-medium`, daunyasan `vertex-gemini-3.8-flash`, niizumalc `gemini-4-hydrogen-medium`).
- Candidate: `vertex-deepseek-4.1-flash`.
- Both with each project's live Review template unchanged, through Prompt Studio tries (one first-Review request per line with its usual context, nothing saved), 2 repeats per arm. Arms run one after the other per project and repeat.

## Lines (live English, checked equal to the labelled English; `xf-sets.json` sha256 `2d272ff9…`)

- **Positives (14):** the 10 item 3 joint certainty losses (two blind assessors, 2026-11-23: dc5 #3372, #13575; dc5fl #25400, #3658; daunyasan #7676, #3566, #4100, #7729, #5960, #8717) and four confirmed non-certainty slips: niizumalc #304 (workplace referent, two assessors 2026-11-24), #456 (timing, 期日に as "by"), #511 (scope, "zero personal life"; both item 3 step 2), dc5 #26156 (fatigue against boredom, two assessors 2026-11-10). 28 outcomes per arm.
- **Controls (20):** the first 20 item 3 joint controls in pool order (both assessors: certainty kept, faithful). 40 outcomes per arm.

136 calls.

## Scoring

Each distinct rewrite and each flag (arms mixed and hidden) goes to one fresh blind Claude Opus assessor with the Japanese, 6 lines of Japanese context either side and the line's current English. For a rewrite: is it faithful (every fact, referent, timing, scope, hedge and the speaker's certainty kept, nothing added) and grammatical? For a flag: does its note name a real meaning problem in the current English?

- A positive outcome is a **catch** when the arm rewrote it to a faithful, grammatical line, or flagged it with a note that names a real problem.
- A control outcome is a **false change** when the arm rewrote it to a line that is not faithful, or flagged it (a flag sends a faithful line to Escalate). A faithful rewrite of a control is recorded as harmless.

## Gate

Pass when the candidate has at least 4 more catches than the current arm (of 28) and at most 2 more false changes (of 40). On a pass the next step is a whole-scene held-out check on one project before any runner assignment changes; on a fail, record and stop.

## Limits

Single-line requests (a real run sends chunks), certainty slips are 10 of the 14 positives, one assessor, two repeats, the candidate is one model, and the current arms differ by project. In-sample for the four known slips.
