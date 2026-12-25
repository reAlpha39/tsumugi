# Referent test set (VN-RefBench v1): protocol (2026-12-11)

Building a test set only. No Gemini call, no product, template or project change. Scripts and records are in `.superpowers/refbench/` (git-ignored).

## Question

The outside research round of 2026-12-11 ranked first a Draft-blind referent check between Draft and Fluency: code flags risky lines, a call that never sees Draft's English answers "who is meant here", and only a cited contradiction changes a line. To test it, or anything else aimed at referent errors, we need more than our 5 or so confirmed cases. This protocol builds a set of Draft lines labelled for referent errors, with:

- an **evaluation draw**, picked uniformly within code-defined strata and never ranked or filtered by a model, so a later test can report honest recall and false-flag rates on it;
- **hard negatives**: drawn lines labelled correct, which a later test must leave alone;
- **planted swaps**: correct lines with one pronoun changed to a fluent wrong one, scored on their own, never counted as real errors;
- the **known cases**, reported apart.

The research round also proposed ranking candidates by Flash disagreement. That step is dropped: a set chosen by model disagreement would favour detectors built the same way, so a test on it would be circular.

## Material

- `dc5fl-try.db`, the read-only copy of dc5fl taken before pipeline job 41 (so the Mizuha lines still hold their errors). Every one of its 29,382 lines has a Draft revision.
- **Draft's English**, the first `draft` revision of each line, because the check under test runs between Draft and Fluency. Those Drafts are mostly `gemini-3.8-flash-low` (27,732 lines), some DeepSeek (1,650) and `gemini-3.8-flash-medium` (74); today's Draft runner is `gemini-4-hydrogen-medium`. The final English is recorded beside each line, with whether it still carries the error (code: the same wrong pronoun or name is still there).
- Japanese is shown masked as the pipeline shows it (`[r]`, the full-width indent and other tags removed).

## Strata (code, `triggers.py`, no model)

Measured before any label:

| Stratum | Rule | Lines |
|---|---|---|
| T3 | a line within ±3 lines of a temporal self-reference (過去の, 昔の, あの頃の, 未来の, 当時の + 私, あたし, 俺, 僕, 自分…) | 84 |
| T4 | a spoken line naming its own speaker or the line before's or after's speaker, with he/she/they in Draft's English | 158 |
| T2 | a quotative in the Japanese (って言って, と言って, って聞い, だって, …) | 519 |
| T5 | a benefactive (くれ, あげ, もら, くださ) with he/she/they in Draft's English and no third-person word in the Japanese | 555 |
| T1 | he/she/they in Draft's English, with no third-person word (彼, あいつ, あの人…) and no character name in the Japanese | 3,938 |

The counts are each rule's own; a line in several strata belongs to the first in the order above (rarest first), which gives T3 84, T4 158, T2 506, T5 504, T1 3,397. The 9 known lines (#17818, 17819, 19387, 19514, 19515, 19523, 19527, 19528, 16632) are kept out of every draw; 8 of them fall in a stratum (#19528 in none). All strata together hold 4,649 lines (15.8%).

**Expected yield is low.** The 2026-12-03 audit found 1 material error in 828 finished lines, and referent errors are only part of that. Even inside the strata the rate may be 1% or less. Hence two stages.

## Stage 1: measure the yield

- Draw 15 lines from each stratum with seed 20261211, uniformly (75 lines).
- Label them (below).
- Report confirmed referent errors per stratum.

## Stage 2: the main draw

Frozen now, sized from Stage 1:

- **If Stage 1 finds no referent error in any stratum:** stop. The strata do not gather errors at a usable rate; the report says so, and the known cases stay the only positives.
- **Otherwise:** draw 300 more lines with seed 20261212, split across strata in proportion to (Stage 1 errors + 0.5) and capped at each stratum's size, then label them. No further draw after this one.

## Labelling

- **Assessors:** two Codex `gpt-6-luna` sessions (reasoning high), each given whole scene files (Japanese and Draft English for every line, speaker tags with their English), with the drawn lines marked. Sessions hold up to about 800 scene lines; assessor 1 reads scenes in draw order, assessor 2 in reverse. Fresh empty folder, `-s read-only`, `--ephemeral`, `--ignore-user-config`; a session that runs a command is void and runs again; an unparseable reply gets one retry.
- **Brief:** for each marked line, say who acts, speaks, is spoken to or is meant in the Japanese, then label Draft's English:
  - `wrong_referent`: it names, or uses a pronoun for, a different person or group than the Japanese means (including "she" for someone present and spoken to, or the present self for a past self);
  - `correct`;
  - `ambiguous`: the scene does not settle who is meant;
  - `other_error`: a meaning error not about who.
  Each `wrong_referent` gives the right person and the id of the line that shows it.
- **Confirmed:** both assessors say `wrong_referent`. When only one does, a third session decides, shown both views.
- **The owner** reads every confirmed or adjudicated `wrong_referent`, every line either assessor called `ambiguous`, and 10 lines both called `correct` (seed 20261213), each with its scene window. The owner's label wins.
- **Hard negatives:** drawn lines both assessors called `correct` and the owner did not overrule.

## Planted swaps

After Stage 2's labels, before any detector is built or run:

- 30 lines drawn (seed 20261214) from the hard negatives whose Draft English has exactly one pronoun for a person.
- Claude changes that one pronoun to a fluent wrong one (person or gender: you to she, I to she, she to he, they to she), keeping the rest of the line.
- Sealed in `plants-do-not-share.json` with a sha256 recorded in this document before any test uses them.

## Measures

1. Confirmed referent errors per stratum and in total (evaluation draw).
2. How many of them the final English still carries.
3. Codex against the owner: how many of the assessors' confirmed errors the owner kept, and how many of the 10 spot-check lines the owner overruled.
4. `other_error` lines: counted, not used.

## Decision rule

- **At least 12 confirmed referent errors in the evaluation draw:** the set is fit to measure recall and false flags for a referent check. The Rank 1 check gets its own frozen protocol on it.
- **Fewer than 12:** the evaluation draw is used for false flags only (its hard negatives); recall is reported on the known cases and planted swaps, marked as small. Before any later test, the owner decides whether to add a second game.

Cost: no Gemini or DeepSeek call. Codex: about 6 to 16 sessions. The owner: about 20 to 40 minutes, depending on how many lines need reading.

## Deviations (recorded after the runs)

1. **Ids Codex mistyped.** Codex sometimes dropped a digit from a line id (12190 as 2190) and once changed one (17988 as 17888). An answer whose id was not marked in its session is mapped to the one unanswered marked id it matches with one digit dropped or changed, only when exactly one fits (`bench.py` `answers`). Checked by hand on #17988: the answer's text describes that line.
2. **Fill sessions.** Lines a session left unanswered were sent again in a fill session for the same assessor (whole scenes, only those lines marked): Stage 1 `1a1fill`, `1a2fill`; Stage 2 `2a1fill`, `2a2fill`, then `2a1fill2`, `2a2fill2` for the four still missing. A dispute a fill created was adjudicated in a second adjudication session (`1adj2`).
3. **Session count.** Stage 1 took 18 assessor sessions and Stage 2 took 54, not the 6 to 16 estimated: the drawn lines are spread over most scenes.
4. **Owner labels.** For both stages the owner adopted Claude's reading of the lines the protocol sends to the owner ("use your recommendation"), so the owner column is Claude's read accepted by the owner, not an independent read.
