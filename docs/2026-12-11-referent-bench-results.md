# Referent test set (VN-RefBench v1): results (2026-12-11)

Protocol: `2026-12-11-referent-bench-protocol.md` (with its Deviations). Records in `.superpowers/refbench/` (git-ignored): `draw1.json`, `draw2.json`, `labels1.json`, `labels2.json`, `owner1.json`, `owner2.json`, Codex replies in `records/`.

## Result

**4 confirmed referent errors in 375 drawn Draft lines (1.1%).** The decision rule's bar is 12, so the set is used for false flags only. No Rank 1 protocol follows on this data.

| Stratum | Drawn (Stage 1 + 2) | Codex wrong_referent | Confirmed | Lines |
|---|---|---|---|---|
| T3 temporal self-reference | 15 + 43 | 0 | 0 | |
| T4 names own or adjacent speaker | 15 + 43 | 1 | 0 | |
| T2 quotative | 15 + 43 | 1 | 1 | #20032 |
| T5 benefactive | 15 + 128 | 5 | 3 | #2112, #17336, #8072 |
| T1 pronoun, no name in Japanese | 15 + 43 | 1 | 0 | |
| **All** | **375** | **8** | **4** | |

Strata sizes after each line is assigned to its first stratum (the draw used these): T3 84, T4 158, T2 506, T5 504, T1 3,397, 4,649 in all; the protocol's table gives each rule's own count (5,254 with overlaps). Weighted by the assigned sizes, the strata hold about 19 errors (0.4%).

The strata do not gather errors usefully: T5, the best, runs at about 2% (3 of 143). T3, built for the past-self error that started this work (#16632), found none in 58.

## The confirmed errors

- **#2112** (T5) 悠斗: 男友達が遊びに来たら追い返す. Draft "chasing off **my** guy friends"; the friends are his sister's. Final English fixed ("her guy friends").
- **#20032** (T2) narration: 愛乃亜と一緒に来た時、確か『もう一度会いたいという想いが溢れた』と言っていた. Mizuha said it; Draft's "she" right after "Menoa" reads as Menoa. **Final still carries it.**
- **#17336** (T5) narration addressing キミ達 (Yuyu and Akari): Draft turns "you" into "they… their". **Final still carries it.**
- **#8072** (T5) narration: 子供の頃に小さな怪我をしたら、灯莉に治してもらったこと, Shirakawa's own childhood injury. Draft "he got a small injury", a "he" nobody in the scene fits. **Final still carries it.**

So 3 of the 4 survive to the final English in this copy: the pipeline after Draft (Review, Fluency, re-review) did not catch them.

## Codex against the owner's labels

- Codex called 8 lines wrong_referent; 4 were kept. The other 4 were read as correct:
  - #3706 "I want people to enjoy their school life": a fair general reading.
  - #7889 "They let me in the house": the household, natural English for 家に入れてもらえた.
  - #9948 "someone who'd do a better job than you": generic "you" for 自分.
  - #13392 "Anyone would get their hopes up a little": the speaker includes himself; at most a style choice.
- Ambiguous: #20313 (a future child as "he"), #5523 (Takasaki-sensei as "he"; the game never states the teacher's sex). Correct after reading: #17411, #16484, both of which one assessor called ambiguous.
- Spot check, 10 lines both assessors called correct (seed 20261213: #635, 7092, 11769, 11803, 14118, 14164, 19906, 20154, 22133, 24022): all correct.
- Codex is a usable first screen (it missed none of the 10 spot-checked, no recall measure beyond that), but half its wrong_referent calls were over-reads of generic or collective wording.

## Not done

- **Planted swaps:** not made. They exist to score a detector, and the rule above means no detector protocol follows.
- **Second game:** the owner's call, if referent work is reopened.

## What it means

Referent errors are real but rare (about 1 in 100 Draft lines in the riskiest code strata, lower outside them), and no code trigger concentrates them. A dedicated referent check cannot be validated on dc5fl, and would spend a call on many lines to catch about one in a hundred. Play-testing and narrow fixes stay the route; the three surviving lines above can be fixed by hand.

## Follow-up research round (2026-12-11)

The outside research agent, given these results, agreed with stopping (85–90% confidence): at 0.4–1.1% prevalence any model-based detector's false flags would outnumber its catches several times over. It proposed three zero-call code checks, one per error shape, each with a frozen pass bar, and the aligned official English of DRACU-RIOT! and DOINAKA as the way to mine positives if the work reopens. Its 2026 citations were not checked.

**Its first check, run dry on `dc5fl-try.db` (no model call):** a line whose Japanese holds an overt second-person word (キミ, あなた, 貴方, お前, あんた, 君 not after a name) while the English has no you-form and has a third-person pronoun. It fires on 7 lines of the whole game's Draft English (8 of the final), and only 1 is an error (#17336). The rest are reported speech turned indirect ("I'll tell him I'm so glad I fell in love with him" for 貴方を好きになって良かったって), an imperative ("Souma, walk her home"), or "both of us" for あたしとあんた. It also fires on one of the drawn correct lines (#7635). It fails its own bar (0 correct lines hit, at least 50% real), so it is not built. Its second and third checks were each fitted to one error (#20032, #8072) and were not run.
