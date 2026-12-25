# Scene check v2: protocol

Date: 2026-11-24. Follows `docs/2026-11-24-scene-check-results.md` (v1 failed: every call answered `[]` in about 10 s with 0 thinking tokens). Approved by the owner 2026-11-24: same runner at medium reasoning; assessors fresh blind Claude Opus agents.

## Question

With the same runner (`agy-gemini-4-medium`, model `gemini-4-argon-medium`, medium reasoning), does a whole-scene check that must first write out the scene's facts flag English lines that contradict those facts, with few false flags, on scenes it has never seen?

## What changes from v1

- **Reasoning in the reply.** The model must write pass 1, the facts the Japanese settles (possession, who does what to whom, workplace and relationships, timings and amounts) with line ids, before pass 2, the flags. v1 allowed an immediate `[]`.
- **Planted errors.** v1 had one confirmed natural error, too few to measure recall. Here a separate author plants clear contradictions into faithful lines of the fresh scenes; two blind assessors must confirm each plant before any call.
- **Fresh held-out scenes** none of v1's three: dc5fl file 21 `5fd_aik19610421d2.ks.scn` (161 lines), dc5fl file 30 `5fd_aik19610429b.ks.scn` (163), dc5 file 31 `dc5_aft19601020a1.ks.scn` (154). Picked by the fixed rule: first files by id with 150-250 lines, all accepted, not named in earlier study docs, excluding v1's.
- niizumalc file 3 (299 lines, job 3 English, unchanged) stays as the only natural-error check (#304, in-sample).

## Candidate (frozen)

System prompt sha256 `c272f2e4367fc76276e452d83d74fd37fc729ffbf6cf88b588af24f9ac82aa4c` (text in the working notes, `sc2/frozen.json`). User prompt: the v1 builder (style guide, characters, glossary, every line as `{id, speaker, japanese, english}`). Local `agy` CLI 1.5.15, the app's no-tools settings, print timeout 900 s, serially, 3 repeats per scene: 12 calls.

## Plants (authored and validated before any candidate call)

- A fresh Claude Opus author, who does not see the candidate prompt, picks 5 lines per fresh scene (15 in all) whose meaning depends on a fact the Japanese of the scene settles, spread across each scene, and rewrites only their English so it contradicts that fact while reading naturally: at least one each of possession, who does what to whom, workplace or relationship, timing or amount. It records the original English, the planted English, the fact and the settling ids.
- Two fresh blind assessors see each planted line with 30 lines of Japanese either side and the planted English among unplanted controls; a plant counts only when both rate it wrong. Plants not confirmed by both are reverted to the original English before the calls.
- The planted scenes (confirmed plants in, others reverted) are frozen by hash.

## Gates (frozen)

1. **Planted recall:** at least 60% of confirmed plant outcomes flagged (confirmed plants x 3 repeats), and a flag counts when it names the planted line.
2. **Correction:** at least 80% of caught plant outcomes give an `english` that two blind assessors rate as restoring the scene's fact (the suggestion Escalate would use).
3. **False flags:** at most 1 per 100 unplanted lines per run, averaged over repeats, in each fresh scene. Flags on unplanted lines go to two blind assessors mixed with an equal number of unflagged controls: both `wrong` is a real natural find, anything else a false flag.
4. **Natural:** #304 flagged in at least 2 of 3 file 3 runs.
5. Recorded, not gated: tokens and seconds per call, reasoning tokens, and real natural finds.

Pass = 1 to 4. On a pass the next step is a design for a pipeline stage (flags with the corrected English handed to Escalate), not deployment. On a fail, record and stop; no tuning on these scenes.

## Data snapshots (sha256)

dc5fl 21 `309446b5…`, dc5fl 30 `60bfc161…`, dc5 31 `ff0d8ecb…`, niizumalc file 3 `b84e5290…` (unplanted originals; planted versions hashed after validation).

## Plants, frozen before any candidate call

15 plants authored (agent 5, timing 4, relation 3, possession 3). Two fresh blind assessors, each plant mixed with 15 unplanted controls: 14 plants rated wrong by both; d31 #3609 split (one assessor counted "time flows more slowly" for 時間という概念は無意味 as outside the listed points) and is reverted to its original English. No control was rated wrong by either. Gate 1 denominator: 14 plants x 3 repeats = 42 outcomes (at least 26 flagged). Planted scenes sha256: dc5fl 21 `d6b736bd…`, dc5fl 30 `bca520ab…`, dc5 31 `1eaaf7e0…`.

## Limits

Plants are made to be clear, so recall on them is an upper bound for natural slips, which are subtler and often disputed (v1: one of six candidate cases confirmed). One runner, AI assessors only, three repeats.
