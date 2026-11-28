# Fluency recompose pilot: results (2026-11-27/28)

Protocol: `docs/2026-11-27-fluency-recompose-protocol.md`. Plan: `docs/superpowers/plans/2026-11-27-fluency-recompose-pilot.md`. Raw text, seals and records: `.superpowers/fluency-recompose/` (git-ignored).

## Decision

**The candidate did not meet the advancement threshold.** The read part of the frozen rule needed at least 10 wins out of 12 windows, with at least 6 of them "clear". The read scored **candidate 4, current Fluency 4, same 4, and none clear.** Under the protocol the pilot ends at the read: the meaning gate was not run, and the X/Y seal stays closed. The candidate is not tuned or re-run on these windows.

**Who judged:** the owner did not do their own blind read. After reading Codex's hard critique of the 12 blind pairs, the owner adopted Codex's verdicts as their answers ("use the same as codex"). The owner's standing rule is that only their own blind read judges English quality. On DRACU-RIOT! Codex matched the owner once, then disagreed on 3 of 5 chunks. So the result reads: **the candidate did not meet the threshold on Codex's verdicts, which the owner adopted; the owner's own read was not done.** It does not say what the owner would prefer.

Context, not proof of the owner's taste: in 3 of the 12 windows the two versions differ in only 2 or 3 of 30 lines, and Codex called every window "slight". Six clear wins would have needed large differences in most windows.

**An own blind read is still possible.** The answers above are locked, and the owner has not been shown which version is which. Until the owner decides, this document gives totals only. The per-window table and the strata are in `read-score.json`.

## What was tested

- **The candidate:** a recompose brief in the existing Fluency slot. It tells the editor to recompose every editable line in idiomatic English, to answer "keep" only when it would independently write the existing line exactly as it stands, and to flag a line rather than guess. It ends with `RUBY_RULE`. 1,470 characters.
- **The control:** the default `FLUENCY_SYSTEM`.
- **The material:** dc5fl, re-drafted on a copy. 12 windows of 30 lines from 12 files (6 dialogue, 4 mixed, 2 narration), drawn before any model call. Owner edits and approvals, earlier experiment lines and H scenes were left out.
- **How it ran:** one shared checkpoint (speaker naming, Draft, Review; job 39, all 922 lines of the 12 files drafted and reviewed, none missing). The checkpoint was forked into two copies, and each ran one normal pipeline job: Fluency, QC, Auto-fix, re-review, Escalate. Live dc5fl was unchanged before and after (`dbd84540…`). Same runners in both arms; Fluency was `gemini-3.8-flash-medium`.

## Gates before the read (all passed)

- **Export:** no line ships in control but not in the candidate; no shared omissions.
- **Triage in the windows:** control 1, candidate 0 (limit: control + 3).
- **Pair difference:** 12 of 12 windows differ after normalization.

## Descriptive figures

| | Current Fluency | Candidate |
|---|---|---|
| Fluency-eligible lines | 919 | 919 |
| Rewrites requested | 100 (11%) | 200 (22%) |
| Rewrites saved | 96 | 193 |
| Refused by QC (kept) | 3 (box overflow) | 6 (4 box overflow, 2 punctuation) |
| Refused by the guard (flagged) | 0 | 1 (a dropped honorific; the proposal also misspelled a name) |
| No-op rewrites | 1 | 0 |
| Re-review: lines, restored, flagged | 150, 12, 6 | 230, 21, 4 |
| Auto-fix lines (all fixed and clean) | 64 | 62 |
| Escalate: lines, rewrote, flagged | 11, 2, 2 | 10, 4, 0 |
| Final: accepted of 922 | 920 (2 flagged) | 922 |
| Lines changed from the checkpoint, all 922 | 140 | 213 |
| Lines changed from the checkpoint, 360 window lines | 62 | 84 |
| Words per line, all (checkpoint 12.19) | 11.75 | 11.75 |
| Words per line, windows (checkpoint 13.05) | 12.46 | 12.43 |
| Output tokens: Fluency, re-review | 334k, 145k | 455k, 270k |
| Wall time, average call latency | 38 min, 64 s | 53 min, 87 s |

**The mechanism finding:** told to recompose every line and to keep a line only when it would write it the same way, the model still kept 78% of lines. The brief doubled the rewrite rate, from 11% to 22%, but did not produce wholesale recomposition. Re-review restored a similar share in both arms: 21 of the 230 lines it saw in the candidate (9%), against 12 of 150 in control (8%). Line length did not change.

## The Codex critique

Codex was given the same 12 blind pairs, with no Japanese, and asked for a harsh line-level critique and one verdict per window (addendum 8 in `FROZEN.txt`). It preferred A in 7 windows, B in 1, and same in 4; all 12 were "slight". The seal put the candidate on side A in 6 of 12 windows, so Codex's lean to A looks like a position effect. It cancels in the totals.

Its five recurring problems are **all present in both versions**, so they come from the shared Draft and Review stages, not from Fluency:
1. unnatural word combinations ("way too loose with time");
2. dangling or tangled clauses ("Focusing on it again, it's a strange sensation.");
3. administrative wording in personal speech ("supply some staff on that front");
4. emotion explained from a distance instead of shown;
5. a conclusion restated right after the line that showed it.

These are leads for Draft, not for Fluency.

## Deviations from the protocol

1. **Fork bug (freeze 5):** the fork read line ids after its database session had closed, and crashed. It was fixed, the half-made copies were deleted, and the fork was re-run from the same checkpoint. The fork makes no model call, so nothing was selected on outcome.
2. **Codex hard critique (addendum 8):** added at the owner's request after the packet was built. It was meant as a second opinion only, read after the owner's own answers.
3. **The judge:** the owner adopted Codex's verdicts instead of doing their own blind read (see Decision). The answers were locked (`answers/owner-read.txt`, hash in `FROZEN.txt`) before the A/B seal was opened.

The dc5fl re-draft on a copy is not a deviation: the protocol and plan were updated for it before freeze 1.

## Limits

- One game, 12 windows, one run per arm. Windows from the same scene are correlated.
- The read was Codex's, not the owner's.
- Meaning was not checked. The meaning gate runs only after a read that passes.
- The arms ran one after the other (control first, by seed).
- These 12 windows are now spent for this candidate.
