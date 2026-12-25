# Translation checkpoint: niizumalc opening and one unseen scene (2026-11-23)

Follow-up item 4 in `docs/2026-11-18-translation-quality-followups.md`. The current production pipeline ran on a copy of `niizumalc` over the opening scene and one unseen scene, and two blind Claude assessors per scene compared the result with the community v0.2 English. Neither version has a material meaning error in either scene; fidelity is close to a tie, and the current run reads more smoothly in the opening. The in-game check is still outstanding, so item 4 stays open.

## Setup

- Code `e737413c` (isolated checkout on the Windows box), one copy of live `niizumalc`: box 50 x 3, `hibiki_row_cap` 61, `semantic_macros` `{"一人称": "first_person"}`, Reference as live (style guide, five characters, no glossary).
- Every stage (Draft, Review, Fluency, Auto-fix, Escalate) on `vertex-gemini-3.8-flash` (OpenRouter `google/gemini-3.8-flash`, reasoning medium); fallback `vertex-deepseek-4.1-flash`; Judge off; quota action fallback on the copy.
- Scenes: file 3 `00共通_010401_00.ks` (299 rows, the scene earlier work was tuned on) and file 184 `02雪_011101_00.ks` (202 rows, 雪 route, never used before). Community v0.2 covers both: file 184's script aligns 202/202 by script label, two community line splits joined.
- Protocol frozen before the first model call; live `project.db`, WAL, logical dump and `settings.json` digests matched before prep, after the runs and after cleanup.

## Runs

| | File 3 | File 184 |
|---|---|---|
| Wall time | 10.5 min | 7.8 min |
| Review | 291 kept, 8 rewrote | 199 kept, 3 rewrote |
| Fluency | 36 rewrote | 35 rewrote, 1 flagged |
| Auto-fix | 10 fixed, QC-clean | 6 fixed, QC-clean |
| Re-review | 45 checked, 1 restored | 39 checked, 3 restored |
| Escalate | 0 | 1 (kept) |
| Final | 299 accepted, QC clean | 202 accepted, QC clean |
| Tokens in / out | 140,331 / 100,697 | 105,864 / 73,980 |

No fallback call, prompt-filter block, retry or failure. Re-review restored 1 of 45 and 3 of 39 lines, against 7 of 39 in the 2026-11-17 agy pilot and 4 of 28 in the Task 7 agy candidate. One run each; this may mean fewer needless restores on this runner or a more lenient re-review (#395 above is a loss it kept). The runner records a cost of 0.0 for every reply, so no cost is reported. The four re-review restores are saved as fresh cases for follow-up item 2.

## Mechanical gates (all pass, both scenes)

- Every row translated; none still Japanese.
- No raw `[一人称]` or `⟪SELF` in final English; `[名前]` kept in #238, `[苗字]` in #446 and in all five file-184 rows that hold it.
- 0 rows over 3 lines at width 50. #446 takes 2 rows with the surname written as "Sasaki".

## Blind assessment

Two fresh Claude assessors per scene (owner's choice for this session). Each read the whole Japanese scene first, then both columns. Column order was shuffled per passage (seed 20261123) and the mapping and verdicts were frozen by hash before unblinding. Quotes, dashes, ellipses and name tags were normalised in both columns.

| Scene | Assessor | Current: minor / material / uncertain | Community: minor / material / uncertain |
|---|---|---|---|
| File 3 | A | 1 / 0 / 1 | 0 / 0 / 1 |
| File 3 | B | 1 / 0 / 0 | 0 / 0 / 0 |
| File 184 | A | 1 / 0 / 0 | 1 / 0 / 0 |
| File 184 | B | 1 / 0 / 0 | 3 / 0 / 1 |

Passage preferences (current / community / tie):

| Scene | Assessor | Fidelity | Flow | Voice |
|---|---|---|---|---|
| File 3 | A | 0 / 1 / 9 | 9 / 0 / 1 | 5 / 0 / 5 |
| File 3 | B | 0 / 1 / 9 | 7 / 0 / 3 | 1 / 0 / 9 |
| File 184 | A | 1 / 1 / 5 | 2 / 0 / 5 | 3 / 0 / 4 |
| File 184 | B | 2 / 1 / 4 | 1 / 0 / 6 | 1 / 0 / 6 |

Mean passage flow, current against community: file 3 4.9/4.5 against 4.0; file 184 4.0 against 4.0 for both assessors.

### Findings on the current run

- #395 (file 3, A, minor): おばあちゃん, the girl's word for the stranger, becomes "This lady here", losing the cue for the protagonist's question at #402. Draft had "Grandma here"; Fluency rewrote it citing the style guide's rule that family terms for an unrelated stranger denote age, and re-review kept the rewrite. A guide rule applied where the word itself carries the plot cue, and a loss re-review missed (item 2).
- #504 (file 3, B, minor): the narrator's guess about Junichi (あれは『頑張って親をしてる』んじゃないだろうか) becomes a statement. The slip is Draft's; Review and Fluency kept it. The 2026-11-17 pilot kept the question.
- #21890 (file 184, both assessors, minor): お礼を差し上げる becomes "express our gratitude", losing the thank-you gift that #21892 and #21896 later hand over. The slip is Draft's; Review and Fluency kept it, though the later lines that settle it were in the same chunk (item 3).

Community findings: #21715 drops ほとんど (both file-184 assessors), plus single-assessor minors at #21714 and #21867 and an uncertain gendered pronoun at #21709. #312's place-name reading is uncertain in both versions.

### Known weak lines

No assessor flagged #252, #388, #456, #461, #473 or #511 in either version this time. The wording of #388, #456 and #511 in the current run is essentially the same as in the 2026-11-17 pilot, where one assessor called each a minor issue: delivery is still "by the specified date" and the narrator still has "zero personal life"; these are not fixed, and this round's assessors judged them faithful. At #388 one assessor this round said the Japanese does not settle who holds the map, so #388 may not be a valid regression case; item 3 should reconfirm it against the scene.

## Limits

- One run per scene, AI assessors only, no human bilingual validation. Two scenes; no whole-game claim.
- Not a single-change comparison: against the 2026-11-17 pilot this run changes runner, box width and code at once.
- File 184 ran after file 3 on the same copy, so speaker naming from file 3 had added seven characters; two of them speak in file 184 (four lines took their English speaker names from that).
- House style still differs visibly after normalisation (the current run keeps honorifics such as "Onii-chan"; community writes "Big Brother"), so an assessor could tell the columns apart by style.
- Assessor sensitivity varies: the known minors above were not flagged this round.

## Outstanding

Build the copy's patch, Install it into the disposable game copy and read file 3 (including #446) and, if reachable, file 184 in game. Item 4 stays open until then.

Raw text, packets, verdicts, the mapping and the run harness stay private in `.superpowers/checkpoint-2026-11-23/`.
