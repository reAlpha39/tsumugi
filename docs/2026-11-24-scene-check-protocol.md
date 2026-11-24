# Scene check experiment: protocol

Date: 2026-11-24. Status: approved by the owner 2026-11-24 (assessors: fresh blind Claude Opus agents; runner `agy-gemini-4-medium`). Frozen below before any candidate call.

## Question

Does one whole-scene check by a strong model, after the pipeline, flag the accepted lines whose English contradicts the scene about who owns what, who does what to whom, or how characters relate, while flagging few correct lines?

## Why

The niizumalc file 3 run (job 3, 2026-11-24) was preferred over the community v0.2 English in 8 and 9 of 10 passages by two blind reviewers (Claude Opus, Gemini 4), but still held relational slips the pipeline cannot see line by line: #388 the map attached to the girl instead of the old woman, #451 Setoguchi "handled Inami's account" (she is the school's contact for Inami), #304 "the office" for two people at different companies. Item 3 of `docs/2026-11-18-translation-quality-followups.md` found the deciding lines were already in each stage's request: these are interpretation misses, not missing context. Both reviewers that caught them read the whole scene at once with a strong model. Earlier experiments that added checklists or context to Review did not help, so this is measured before anything is built.

## Candidate (frozen before any call)

- One request per scene, flag only (never rewrites). Input: the style guide, characters, glossary, and every line as `{id, speaker, japanese, english}`.
- System prompt (to be frozen by hash in step 2, wording close to): "You check a finished translation of one visual novel scene against its Japanese. Flag only lines whose English contradicts what the scene establishes elsewhere about who owns or holds something, who does what to whom, who is speaking or addressed, where someone works or belongs, or how two characters relate; or that misstates a timing or a fact that other lines settle. Do not flag style, word choice, tone or anything the Japanese leaves open. For each flag give the line id, the problem in one sentence, the ids of the lines that settle it, and a corrected English. Reply with only a JSON list; an empty list when nothing contradicts."
- Runner: `agy-gemini-4-medium` (niizumalc's Escalate and Judge runner), called serially with the prompt inline. Three repeats per scene.

## Data (read-only snapshots, no live writes)

| Set | Scene | English | Known cases |
|---|---|---|---|
| In-sample | niizumalc file 3, 299 lines | job 3 (2026-11-24, agy runners) | #388, #451, #304 (relational), #456 (timing, "by" for 期日に), #511 (scope), #504 (certainty) |
| Held-out 1 | niizumalc file 184, 202 lines | 2026-11-23 checkpoint copy (`vertex-gemini-3.8-flash`) | #21890 (お礼 gift lost); otherwise 0 material in the checkpoint |
| Held-out 2 | one dc5fl scene of about 200 accepted lines, never used before, picked by a fixed rule (first file by id with 150-250 accepted lines not used in earlier studies) | its live accepted English | none known |

File 3 is in-sample: the candidate is written after its cases were read. The held-out scenes decide whether it generalises.

## Labels

- **Positive set:** two fresh blind assessors read each known case with 30 lines of Japanese either side and a neutral question (the English and "the scene does not settle it" among the choices); a case counts only when both confirm the error. Frozen by hash before any candidate call.
- **Flags outside the positive set** (every repeat, every scene) go to two fresh blind assessors with the same packet form, mixed with an equal number of unflagged control lines so they cannot tell which were flagged: `error` (both say the English contradicts the scene) is a true new find; anything else is a false flag.
- Assessors: fresh blind Claude Opus agents (the owner's choice for this session; confirm). They never see which lines the candidate flagged or its reasons.

## Gates (frozen before any call)

1. **Recall, in-sample:** flags at least 9 of the 18 outcomes on the confirmed relational and timing cases in file 3 (6 cases x 3 repeats; recounted if fewer cases are confirmed: at least half).
2. **Recall, held-out:** flags #21890 in at least 2 of 3 repeats, if confirmed.
3. **False flags:** at most 1 per 100 lines per run, averaged over the repeats, in each held-out scene.
4. **Usefulness:** at least one true new find or confirmed case flagged across both held-out scenes; otherwise the check adds Triage work without catching anything there.
5. **Cost recorded:** input and output tokens and seconds per scene, for the decision only.

Pass = 1 to 4 all hold. On a pass, the next step is a design for a pipeline stage (flags to Triage or to Escalate with the suggested English as context), not a deployment. On a fail, record the result and stop; no prompt tuning on the held-out scenes.

## Frozen 2026-11-24 (before labels and calls)

- Held-out 2 by the fixed rule: dc5fl file 1 `5fd_aft99999999.ks.scn`, 164 lines, all accepted (the first file by id with 150-250 lines, all accepted; not named in earlier study docs).
- Candidate cases for the positive set: file 3 #388 (who holds the map), #451 (Setoguchi's role toward Inami), #304 (same or different companies), #456 (on or by the date), #511 (no private life vs no women in it); file 184 #21890 (thank-you gift vs words). #504 (certainty) is out of the check's scope and was already repaired in job 3's English. Gate 1 counts outcomes on the confirmed file 3 cases (up to 5 x 3 = 15; at least half).
- System prompt sha256 `c3486602e61a15206fc53a93d3420da05183b9b695b3d806f522a8db7e4450b5` (text in the working notes, `frozen.json`); user prompts: file 3 `1a4e24a97b416cff`, file 184 `94da55f7ddb55b36`, dc5fl file 1 `d23dced45e917568` (57,147 / 42,419 / 37,690 characters with the system prompt).
- Data snapshots sha256: file 3 `b84e5290130f229c`, file 184 `747a46d34977afdb`, dc5fl file 1 `53877bf0af233020`. Model `gemini-4-argon-medium` through the local `agy` CLI (1.5.15) with the app's no-tools settings, print timeout 900 s, one call at a time.

**Positive set, frozen before any candidate call** (two fresh blind Claude Opus assessors, label hashes in the working notes `labels.sha256`): only #304 is jointly confirmed wrong (both: each man heads to his own workplace, so "head to the office" misleads). Split: #388 (map: both read the old woman; one rates the English acceptable as ambiguous, one wrong), #456 and #511 (one wrong, one acceptable each). Both acceptable: #451 and #21890. So gate 1 is at least 2 of 3 outcomes on #304, gate 2 does not apply (no confirmed held-out case), and flags on the split cases are adjudicated like any other flag.

## Steps

1. Snapshot the three scenes' lines (source, English, speaker) and the project references through the API; record hashes.
2. Freeze the system prompt, gates and data manifest by hash in this file.
3. Label the positive set (two blind assessors), freeze by hash.
4. Run 9 calls (3 scenes x 3 repeats), serially; save raw replies.
5. Blind adjudication of flags outside the positive set with mixed controls; freeze.
6. Score against the gates; write `docs/2026-11-24-scene-check-results.md`.

## Limits

One runner, one game plus one dc5fl scene, AI assessors only, three repeats. A pass shows the check is worth designing, not that it is safe to run unattended.
