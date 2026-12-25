# Neon scene localization pilot: results (2026-12-03)

This was an experiment only, on copies, with no product change. The protocol is `docs/2026-12-03-neon-scene-protocol.md`, frozen at 10:22Z. Scripts, records and seals are in `.superpowers/neon-scene/` (git-ignored).

## Verdict

**Stopped at the owner's read: candidate 6, control 6, every pick slight.** The rule says 6 or fewer stops. By the owner's decision before the run, this was the last readability pilot, so readability research stops here and effort goes to play-testing and Triage.

A stronger model (`gemini-4-neon-medium`) rewrote 77% of the lines of each scene. The owner did not find the result better than today's live pipeline.

## Gate 1, mechanism: passed

| Measure | Value | Bar |
|---|---|---|
| Lines differing from control (of 840) | 649 (77%) | at least 40% |
| Median edit distance on the differing lines | 0.286 | at least 0.25 |
| Audit flags | 1 | at most 84 |
| Lines the audit restored | 0 (its one flagged line, #129, was unchanged) | |
| Localize replies missing lines | 0 of 28 (all 30 lines every time; no retry needed) | |

- **The audit was empty in 27 of 28 scenes.** As a safety layer it did almost nothing; meaning safety rested on Codex.
- **The run:** 56 neon calls, about 1.7 minutes per window, serial. The check job (QC, Auto-fix and Escalate) accepted all 840 lines with clean QC. Live dracuriot was unchanged.

## Gate 2, meaning: failed as frozen, passed after an owner-approved re-check

- **As frozen (5 lines of Japanese context):** 649 items, two Codex assessors in 7 sessions each, 20 cases sent to adjudication.
  - Confirmed material errors: candidate 5 (#2607, #2516, #3818, #2453, #2454), control 3 (#2622, #2516, #2453).
  - Net 2, against the owner's bar of at most 1, so **failed**.
- **Deviation 2, the owner's choice after the failure:** Codex re-adjudicated all 8 confirmed errors in both arms, with the whole 30-line scene in Japanese as context.
  - It cleared #2453 (both arms) and #2454. The "he" is Yuuto, the newly turned vampire; the 5-line window had led Codex to read it as Azusa.
  - It also cleared #2607 ("ease into it").
  - It kept candidate #3818 (rejecting "this guy" as the suspect became "he didn't look like this"), control #2622 ("do it properly" dropping the act of drinking blood), and #2516 in both arms.
  - Net 0, so **passed**.
- **Method lesson:** a 5-line Japanese window is too short for referent questions. The same was found on 2026-11-13 (#9361). Future Codex meaning gates should show the whole scene.
- **Minor labels:** candidate 80, control 66.

## Gate 3, the owner's read: stop

The packet was shown as a diff view at the owner's request (Deviation 3): lines that were the same in both versions appeared once, and differing lines as A/B pairs. 147 of the 180 lines differed.

| Scene (window, half) | Winner | Owner's note (paraphrased) |
|---|---|---|
| 1 (1, first) | control | preferred a line of the control's |
| 2 (2, first) | candidate | "tiny shred of male pride" line |
| 3 (5, first) | candidate | see the mismatch note below |
| 4 (6, first) | candidate | "call you an idiot in a roundabout way"; asked why "the guy" in narration (both versions have it) |
| 5 (8, first) | control | "wording a bit more varied" |
| 6 (9, first) | candidate | "Fair enough." |
| 7 (10, first) | control | quoted two lines, both from the control |
| 8 (12, first) | candidate | narration in "I" (the candidate's "When I think…"; control had a generic "you") |
| 9 (13, second) | control | "word choices", "...About what?" |
| 10 (14, second) | control | the straw line |
| 11 (15, second) | control | "word choices" |
| 12 (16, second) | candidate | "word choices"; the "jumps her" hypothetical (candidate) read oddly |

- **Mismatch note:** in scene 3 the owner picked B (candidate) but quoted a line from A (control). If A was meant, the score is 5–7. Either way the result is a stop.

## Reading

- **The research agent's rank-1 design met every mechanical aim.** It used a different and stronger model, rewrote whole scenes instead of sparse edits, and Gate 1 confirmed substantive rewrites (77% of lines, median edit distance 0.29). Even so, the owner read it as even with today's pipeline.
- **The owner's reasons on both sides are word choices on single lines.** Neither side won on scene flow.
- **Across every Tsumugi-against-Tsumugi readability pilot,** results cluster near even with slight picks (recompose 4–4–4, unit size 8–4, the hydrogen runner 15 of 24, length budget 14 of 24, this one 6–6). Within the allowed models and Flash-class cost, varying the rewriting stage does not move the owner's whole-scene preference. The gap to the official English (13 of 15 whole-scene reads) stays open.
- **Meaning:** heavy rewriting on neon did not add confirmed material errors once Codex saw the whole scene (2 against 2 on the differing lines). The scene audit call added no measurable safety.

## Deviations

1. **Codex session a1-5** answered 99 of 100 items. It was rerun once as a whole, under the retry rule; the incomplete reply is kept.
2. **The whole-scene re-adjudication of all confirmed errors in both arms** (the owner's choice after Gate 2 failed at net 2). This is a rule change after seeing the data, recorded as such.
3. **The diff view for the read** (the owner's request). The scenes and sides were unchanged, but the owner saw the versions interleaved line by line rather than as two whole scenes.

## Records

- `.superpowers/neon-scene/records/`: `candidate-calls.jsonl` (28 localize and 28 audit calls), `candidate-job.json` (check job 8), `selfcheck-calls.jsonl`, `state.json`, `inputs.json`, `run.log`.
- `gate/`: sessions, records, `seal-do-not-share.json`, `score.json`, `recheck-score.json`.
- `read/`: `owner-read-1.md`, `owner-read-1-diff.md`, `SEAL-1-do-not-share.json`, `answers-1.txt`, `score-1.json`.
- `mechanism.json`.
- `FROZEN.txt` holds every hash and deviation.

## Follow-up (owner's question after the read)

- **The owner asked about a hybrid:** neon's text on dialogue lines and today's on narration.
- **The research agent's follow-up 13** (`.superpowers/flow-check/research-followup13-result.md`):
  - It puts the hybrid's odds of 10 of 12 under 5%. In the owner's own quoted preferences, today's dialogue led 4–2 and narration was 2–2, and splicing two versions together creates seams between lines.
  - An LLM judge built from the owner's roughly 170 picks would likely reach 62–68%. Keeping the owner's preferred version per line would need about 80%.
  - Its recommendation is to stop, with 92% confidence. Reopen only when a clearly stronger model is available at Flash-class cost, using one frozen packet against today's pipeline.
- **A blind Claude (Sonnet) wording comparison** of packet 1 preferred neon 9–3 but agreed with the owner on only 7 of 12. The lines it ranked worst ("Fwoo... fwoo...", "Mlem, lick.") are ones the owner quoted as preferred.
