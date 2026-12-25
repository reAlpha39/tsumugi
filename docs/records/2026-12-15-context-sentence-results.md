# Context sentence: results (2026-12-15)

Protocol: `2026-12-15-context-sentence-protocol.md` (Amendment 1: every variant on agy `gemini-4-hydrogen-medium`). 108 calls: 99 replies, 9 blocked (torikoifshirabe B, C and D, all three runs, refused by Google's prompt filter; its A calls passed). Two fresh Claude assessors scored each reply blind against the frozen checklists; item agreement 473 of 495.

## Scores (mean of both assessors and 3 runs; checklist range -5 to 5; invented premise claims in brackets)

| game | A (today) | B (spread) | C (+facts) | D (+premise rule) |
|---|---|---|---|---|
| dracuriot | 1.00 [3] | 3.00 | 2.17 | 3.00 |
| one-night-after | 0.00 [3] | 3.00 | 3.33 | 2.67 |
| daunyasan | 1.00 | 2.00 | 2.67 | 4.00 |
| dc5 | 1.50 | 3.00 | 4.17 | 5.00 |
| dc5fl | 1.67 | 2.67 | 3.33 | 4.00 |
| niizumalc | 1.50 | 2.00 | 3.33 | 4.00 |
| kamimachisana-2 | 2.17 | 1.67 | 2.67 | 4.00 |
| anemoi | 0.00 | 2.00 | 1.00 | 2.33 |
| **mean, 8 games** | **1.10 [6]** | **2.42 [0]** | **2.83 [0]** | **3.62 [0]** |
| torikoifshirabe | 3.17 | blocked | blocked | blocked |

A on hydrogen-medium repeats both live mistakes: dracuriot "traveling past the ocean, waking up in unfamiliar rooms" and one-night-after "a university student and Nana-chan ... become a married couple".

## Decision rule

The rule picks the cheapest variant at least 1.0 above A with no more invented claims: **B** (+1.32). D is +2.52 at the same cost per run (one call; C's and D's facts are counted by code), so the rule's "cheapest" does not separate them in practice.

## Problems found in D's replies (not in the checklist)

- **Name readings.** D lists the cast with its own romanizations, and some are wrong: dc5 愛乃亜 "Ainoa" (the game's Menoa), 瑞花 "Mizuka", 雪那 "Setsuna" (Yukina). The Context rides in every prompt beside the Characters block, so a wrong reading there competes with the right one.
- **Length.** Median 679 characters (A 277), up to about 900; the guide cap is 10,500 with the base at about 8,900.
- **Japanese left in the text** (佑斗, 風紀班, 香々見学園) and file-name details ("per the script filenames").

## Still missed by every variant

The one-night-stand-first premise (one-night-after), Ria treating Hiroto as her "master" (daunyasan), the time capsule (anemoi), and school life in dracuriot (likely not in its 6 trial scenes).

## Prompt filter

The spread samples pull lines from h-scenes, and every B, C and D request for torikoifshirabe was blocked. A shipped version needs a fallback: leave out windows from files the filter is likely to refuse, or retry with fewer and tamer windows.

## Variant E (Amendment 2)

E = D with roles instead of names, English only, at most three sentences and 450 characters, and the prompt-filter fallback. 27 jobs on `gemini-4-hydrogen-medium`, all answered: torikoifshirabe was blocked at level 0 in all three runs and answered at level 1 (no h-scene files, no windows with hearts); no job needed level 2. Two fresh assessors, item agreement 131 of 135.

| game | A | D | E |
|---|---|---|---|
| dracuriot | 1.00 | 3.00 | 2.83 |
| one-night-after | 0.00 | 2.67 | 3.00 |
| daunyasan | 1.00 | 4.00 | 3.00 |
| dc5 | 1.50 | 5.00 | 5.00 |
| dc5fl | 1.67 | 4.00 | 3.00 |
| niizumalc | 1.50 | 4.00 | 4.00 |
| kamimachisana-2 | 2.17 | 4.00 | 4.50 |
| anemoi | 0.00 | 2.33 | 1.00 |
| **mean, 8 games** | **1.10** | **3.62** | **3.29** |
| torikoifshirabe | 3.17 | blocked | 3.67 |

No invented premise claims, no character named, no Japanese characters; length 354 to 451 characters (median 420). E is within 0.5 of D, so by Amendment 2 it is the build candidate. D and E were scored by different assessor pairs, so the 0.33 gap is within assessor noise.

Still weak: anemoi (a "seaside town", no windmills or time capsule), dc5fl (not called an after-story), and the premises noted above.

## Variant F: not run (agy account disabled)

Every one of the 81 F and holdout-E calls (2026-12-15) failed with `agy exited with code 3: error: This service has been disabled in this account for violation of Terms`, from the first call on. The run before (variant E) had finished normally. No F result exists; the experiment is halted and no further agy call was made. Over this experiment the local agy account sent 21 requests that Google's prompt filter refused (torikoifshirabe samples from h-scenes), and many prompts held explicit adult lines. That may have caused the suspension; it is not confirmed.

## Variant F against E on the holdout (vertex-gemini-3.8-flash, Amendments 3 to 5)

Run 2026-12-15 on the Windows box as a one-off scheduled task, two calls at a time: all 54 F calls answered (every one at level 0, no retry needed), 26 of 27 holdout E calls answered (toriko E run 2 came back empty with 0 tokens; left out). No sample line with hearts or an explicit word was sent. F replies: median 518 characters (max 602); E: median 388 (max 430); no Japanese characters in either.

Scored blind by one Claude subagent and one Codex `gpt-6-luna` (reasoning high), each in its own folder, 80 texts shuffled with hidden labels; item agreement 340 of 400. Means over both assessors and the runs, range -5 to 5.

| Holdout game | F | E |
|---|---|---|
| eromanga | 4.00 | 3.17 |
| jktm | 3.50 | 3.50 |
| rearohx3-2 | 4.17 | 2.50 |
| amanee | 4.33 | 4.50 |
| doinaka | 3.50 | 3.50 |
| hpywkd | 3.50 | 3.83 |
| ousama | 3.00 | 3.50 |
| s-tran-c-xe | 1.83 | 2.50 |
| toriko | 2.83 | 3.00 |
| **Mean** | **3.41** | **3.33** |

Tiered: F 3.35, E 3.33. Tier-1 contradictions: F 3, E 0. Invented premise claims: F 7, E 0.

**Decision (frozen rule): F does not replace E.** It is +0.08 against the +0.5 needed, wins 2 games and loses 5 (6 wins needed), and has more tier-1 contradictions (3 against 0).

- F's misses: all three s-tran-c-xe replies set the story in "a futuristic high-tech city surrounded by war ruins" (the game is modern Japan), and one had her train to replace a dead sister; on kamimachisana-2 (dev) every F reply called the tone cynical or exploitative where the checklist says warm. The `Setting & era:` field appears to push the model into stating a setting it cannot tell.
- F's gains: the fandisk structure (rearohx3-2) and eromanga's premise, where the opening window held the hook.
- Dev set: F 3.78 against E's 3.29 (E on agy hydrogen, so only indicative). F gained on the games it was built from and not on new ones, which reads as fitting to the dev set.
- E on Flash scored 3.33 on the holdout, about what it scored on the dev set with agy hydrogen (3.29): the cheaper runner did not lower E.

**Build candidate stays E**: spread samples plus code facts, at most three sentences and 450 characters, no names, the premise rule. Product notes from this round: send no line with hearts or an explicit word (screen before the call, not after a block), and a 3.8 Flash runner is enough.
