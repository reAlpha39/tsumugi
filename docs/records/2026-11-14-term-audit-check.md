# Term audit: check on a dc5fl copy (2026-11-14)

Spec `docs/superpowers/specs/2026-11-14-term-audit-design.md` (Part 2), plan `docs/superpowers/plans/2026-11-14-term-audit-part2a-backend.md` (Tasks 3 and 9).

## Candidate count

SQLite backup of live `dc5fl` taken 2026-11-14 with the backup API (no active job; live `project.db` SHA-256 `4328538106df789b…` unchanged), opened on the Mac. No model call. Skip set empty (the job also skips audit and Scan keys, so it sends slightly fewer).

As the plan first wrote Step 1 (other kanji runs at `MIN_LINES` = 5):

| Kind | Candidates | Requests | In 4 lines or fewer |
|---|---|---|---|
| Katakana (2+ lines) | 557 | 140 | 354 |
| Kanji ending in a name suffix (2+ lines) | 66 | 17 | 35 |
| Other kanji (5+ lines) | 1,246 | 312 | 0 |
| Address forms (5+ lines) | 40 | 10 | 0 |
| **All** | **1,909** | **478** | 359 |

Translated lines 29,382; term lines per candidate median 9, max 681; prompt per request median 21,176 characters, max 28,108; no term over budget alone.

478 requests is over the plan's 300. A cap that keeps the candidates in most lines first would cut the rare names (2 to 4 lines), which are what the audit is for. The "other kanji" runs are almost all everyday two-character words (出来, 自分, 今日, 一緒, 時間, 本当…); the longer ones include setting terms (定期考査, 応援演説, 勧誘活動, 天体観測).

**Decision:** a plain kanji run (no name suffix) is a candidate only with at least `MIN_PLAIN_KANJI` = 3 characters (and 5 lines, as before); `AUDIT_CAP` stays `None`. Two-character setting terms (魔法, 体育) remain the Scan's, which proposes terms in 5 or more lines.

After the change:

| | Candidates | Requests |
|---|---|---|
| All | 846 (katakana 557, kanji 239 of which 66 with a suffix, address 50) | 212 |

Term lines per candidate median 5, max 336; prompt per request median 17,013 characters, max 27,671.

## Measured check

Branch `feat/term-audit` at Task 8's code (`eec3764`; the final-review fixes came after and change rollback, Judge crediting, the crash recheck and the Judge edit gate, none of which this run exercised), a SQLite backup of live `dc5fl` (SHA-256 `4328538106df789b…` before and after; the scheduled task and its temporary folder deleted), run as a hidden one-off scheduled task in the desktop session. Runners as configured: Reference `agy-gemini-4-medium`, Fallback `vertex-deepseek-4.1-flash`, Judge `vertex-gemini-3.8-flash`.

**Run:** 846 terms, 212 audit requests plus 1 resend (213 replies, median 21.3 s), 10 Judge settlements, 5,059 s wall time; 6,235,031 tokens in and 121,510 out as the runner reported them. End line: `Term audit: 846 terms checked, 24 accepted automatically, 10 settled by the Judge, 809 declined, 3 left for you, 30 lines sent back`. The Judge accepted all 10 majorities (none edited or flagged).

**Assessment:** two fresh Claude Opus assessors, alone and blind to the run's decisions. Packet A: the 15 proposals the run kept with two or more renderings, each rendering's lines (up to 3) with 15 lines either side. Packet B: the 30 lines the run sent back, each with 40 lines either side. Context was cut from the plan's whole scene to keep the packets readable (about 260,000 and 210,000 characters).

| Condition | Needed | Measured | Holds |
|---|---|---|---|
| 1. Proposals with 2+ renderings that both call a real inconsistency | ≥ 80% | 15 of 15 (100%) | yes |
| 2. Proposals left for the owner | ≤ 30 | 3 | yes |
| 3. Sent-back lines both call correct as they stand | 0 | 6 of 30 | **no** |

**Verdict: fail on condition 3.** By the rule the branch stays unmerged. The thresholds are unchanged.

What failed: all six are **not-found lines**: lines whose English leaves the term out, sent back because the term's entry was accepted (spec: "Not-found lines count against automatic acceptance … an accepted not-found line is sent back"). Each replaces a name or an address form with a pronoun or "you", which both assessors judged right: アリス "she" (#20174), 弟くん "you" twice (#26986, #27010), いっくん "your grandma" (#5), 委員長 "her" (#6110), マナバランス "mana stabilization" (#24750). Of the 11 not-found lines sent back, 6 are correct by both; of the 19 minority-rendering lines sent back, none is (the minority path works). `dc5fl` has no character list, so names and address forms reach the audit as terms.

Also found, not covered by the pass rule: two automatic entries are fragments. 体育祭 became "sports" (renderings "sports festival" 11, "Sports Day" 4) and 美人喫茶 became "cafe" ("bijin cafe" 4, "beauty cafe" 3): the shorter rendering covers every line through `target_mentioned`, so the term reads as consistent. The entries send nothing back but would steer later drafts and pass QC on any "sports" or "cafe". Both assessors called both terms real inconsistencies.

| Proposal | Term | Decision, status | Renderings (lines) | X | Y |
|---|---|---|---|---|---|
| 723 | 修練場 | majority, accepted | training grounds (6); training hall (1) | real | real |
| 676 | 委員長 | majority, accepted | class rep (7); committee chair (1) | real | real |
| 1283 | 登山部 | majority, accepted | hiking club (2); mountaineering club (1) | real | real |
| 1060 | 初音島 | majority, accepted | Hatsunejima (2); Hatsune Island (1) | real | real |
| 693 | 部活説明会 | majority, accepted | club orientation (6); club briefing (1); club info sessions (1); club orientation fair (1) | real | real |
| 895 | 認識阻害 | no_majority, pending | perception-blocking (3); Cognition-blocking (1); to cloud common minds (1) | real | real |
| 1044 | ミサンガ | majority, accepted | missanga (2); wish bracelet (1) | real | real |
| 535 | 水鏡餅 | majority, accepted | mizukagami mochi (9); Mizukagami-mochi (3); mizu kagamimochi (1) | real | real |
| 768 | 乙姫様 | majority, accepted | Otohime-sama (5); Lady Otohime (1) | real | real |
| 690 | 美人喫茶 | consistent, accepted | cafe (8); bijin cafe (4); beauty cafe (3) | real | real |
| 881 | 新会長殿 | no_majority, pending | new president (3); new Madam President (2); Madam New President (1) | real | real |
| 792 | 本校生 | no_majority, pending | Main campus students (2); the main school (2); high school life at the main campus (1); high schoolers (1); main school students (1); main-campus student (1); main-school students (1) | real | real |
| 462 | 本島 | majority, accepted | mainland (35); main island (6) | real | real |
| 549 | 体育祭 | consistent, accepted | sports (16); sports festival (11); Sports Day (4) | real | real |
| 1267 | 一年一組 | majority, accepted | Class 1-1 (4); First-year Class 1 (1) | real | real |

| Line | Entry | Why sent back | X | Y |
|---|---|---|---|---|
| #5 | いっくん = Ikkun | not found | correct | correct |
| #212 | 水鏡餅 = mizukagami mochi | minority | use entry | use entry |
| #215 | 水鏡餅 = mizukagami mochi | minority | use entry | use entry |
| #253 | 水鏡餅 = mizukagami mochi | minority | use entry | use entry |
| #903 | 水鏡餅 = mizukagami mochi | minority | use entry | use entry |
| #2825 | 水鏡餅 = mizukagami mochi | not found | use entry | use entry |
| #2827 | 水鏡餅 = mizukagami mochi | not found | use entry | use entry |
| #3178 | あたしちゃん様 = Atashi-chan-sama | not found | use entry | use entry |
| #4932 | 一年一組 = Class 1-1 | minority | use entry | use entry |
| #6009 | 乙姫様 = Otohime-sama | minority | use entry | use entry |
| #6110 | 委員長 = class rep | not found | correct | correct |
| #8326 | 本島 = mainland | minority | use entry | use entry |
| #10860 | ミサンガ = missanga | minority | use entry | use entry |
| #11135 | 委員長 = class rep | minority | use entry | use entry |
| #12306 | 部活説明会 = club orientation | minority | use entry | use entry |
| #12884 | 部活説明会 = club orientation | minority | use entry | use entry |
| #17576 | 初音島 = Hatsunejima | minority | use entry | use entry |
| #18509 | 本島 = mainland | minority | use entry | use entry |
| #20174 | アリス = Alice | not found | correct | correct |
| #20763 | 修練場 = training grounds | minority | use entry | use entry |
| #23374 | マナバランス = mana balance | not found | correct | use entry |
| #24750 | マナバランス = mana balance | not found | correct | correct |
| #25375 | 本島 = mainland | minority | use entry | use entry |
| #25379 | 本島 = mainland | minority | use entry | use entry |
| #25505 | 本島 = mainland | minority | use entry | use entry |
| #26641 | 香々見学園 = Kagami Academy | not found | use entry | use entry |
| #26986 | 弟くん = little brother | not found | correct | correct |
| #27010 | 弟くん = little brother | not found | correct | correct |
| #28400 | 本島 = mainland | minority | use entry | use entry |
| #28529 | 登山部 = hiking club | minority | use entry | use entry |

**For the owner:** fix before a re-check (spec change): (1) a term with any not-found line is never accepted automatically (it waits for the owner, the card listing the lines that leave it out), or names and address forms are kept out of the audit; (2) "consistent" needs a single rendering group, and a group whose head is a word inside another group's spelling cannot cover that group's lines.

## Re-check after the owner's rulings (2026-11-14)

Code at `aef27b2` (exclusive rendering groups; a term with a not-found line waits for the owner and skips the Judge). A fresh SQLite backup of live `dc5fl` (SHA-256 `4328538106df789b…` before and after; task and folder deleted). **Reference runner changed on the copy only to `vertex-gemini-3.8-flash`** (owner's choice): `agy-gemini-4-medium`'s subscription quota ran out after 21 requests of a first attempt, which was stopped and discarded. Fallback `vertex-deepseek-4.1-flash` (unused), Judge `vertex-gemini-3.8-flash`. 846 terms, 214 replies, 399 s. End line: `Term audit: 846 terms checked, 23 accepted automatically, 9 settled by the Judge, 799 declined, 15 left for you, 18 lines sent back` (Judge: 8 accepted, 1 edited, 1 flagged). Same assessment method as above; Packet A 19 proposals, Packet B 18 lines.

| Condition | Needed | Measured | Holds |
|---|---|---|---|
| 1. Proposals with 2+ renderings both call a real inconsistency | ≥ 80% | 15 of 19 (79%) | **no** |
| 2. Proposals left for the owner | ≤ 30 | 15 | yes |
| 3. Sent-back lines both call correct as they stand | 0 | 4 of 18 | **no** |

**Verdict: fail on conditions 1 and 3.** The two fixes worked: no pronoun or "you" line was sent back (アリス, いっくん, あたしちゃん様, マナバランス, 委員長 and 香々見学園 now wait for the owner), and 体育祭 became "sports festival", 美人喫茶 waits for the owner.

What failed:
- Condition 1: two of the four "not" are a possessive split into its own group (恒玄さん "Kougen-san's", 分家 "branch family's": the grouping's same-word-count rule counts the `'s` as a word); the other two are an ordinary short form of the same name (バレンタイン "Valentine's" / "Valentine's Day", エイプリルフール "April Fools'" / "April Fools' Day").
- Condition 3: three lines use the entry's form in a coordinated phrase that glossary QC cannot see ("culture and sports festivals", "a sports or culture festival", "cultural and sports festivals" for 体育祭 = sports festival: #5299, #5307, #26347); one line says "mainlanders", which QC refuses because the entry kept the article ("the mainland" for 本島: #9355).

| Proposal | Term | Decision, status | Renderings (lines) | X | Y |
|---|---|---|---|---|---|
| 713 | エイプリルフール | no_majority, pending | April Fools' Day (4); April Fools' (3) | not | not |
| 704 | バレンタイン | majority, accepted | Valentine's (6); Valentine's Day (2) | not | not |
| 768 | 乙姫様 | majority, accepted | Otohime-sama (5); Lady Otohime (1) | real | real |
| 725 | 体育祭 | majority, accepted | sports festival (11); Sports Day (4); sports (1) | real | real |
| 771 | 修練場 | majority, accepted | training grounds (6); training hall (1) | real | real |
| 577 | 分家 | majority, accepted | branch family (13); branch family's (1) | not | not |
| 1064 | 初音島 | majority, flagged | Hatsunejima (2); Hatsune Island (1) | real | real |
| 684 | 委員長 | majority, pending | class rep (6); class rep's (1); committee chair (1) | real | real |
| 753 | 子供会 | no_majority, pending | children's club (4); children's association (2); kids' association (1) | real | real |
| 602 | 恒玄さん | majority, accepted | Kougen-san (9); Kougen-san's (1) | not | not |
| 603 | 文化祭 | majority, accepted | culture festival (8); culture (2); School festivals (1) | real | real |
| 869 | 新会長殿 | no_majority, pending | new Madam President (2); new president (2); Madam New President (1) | real | real |
| 498 | 本島 | majority, accepted | the mainland (33); the main island (6); mainland (2) | real | real |
| 527 | 水鏡餅 | majority, pending | mizukagami mochi (9); Mizukagami-mochi (3); mizu kagamimochi (1) | real | real |
| 1275 | 登山部 | majority, accepted | hiking club (2); mountaineering club (1) | real | real |
| 817 | 紙芝居 | no_majority, pending | kamishibai (4); picture-story show (4); picture story show (2) | real | real |
| 686 | 美人喫茶 | no_majority, pending | bijin cafe (4); beauty cafe (3); cafe (1) | real | real |
| 895 | 認識阻害 | no_majority, pending | perception-blocking (3); Cognition-blocking (1); cloud (1) | real | real |
| 673 | 部活説明会 | no_majority, pending | club orientation (5); club briefing (1); club info sessions (1); club orientation fair (1) | real | real |

| Line | Entry | X | Y |
|---|---|---|---|
| #2200 | 体育祭 = sports festival | use entry | use entry |
| #2249 | 体育祭 = sports festival | use entry | use entry |
| #5299 | 体育祭 = sports festival | correct | correct |
| #5307 | 体育祭 = sports festival | correct | correct |
| #5468 | 文化祭 = culture festival | use entry | use entry |
| #6009 | 乙姫様 = Otohime-sama | use entry | use entry |
| #8326 | 本島 = the mainland | use entry | use entry |
| #9355 | 本島 = the mainland | correct | correct |
| #13743 | 体育祭 = sports festival | use entry | use entry |
| #14506 | 体育祭 = sports festival | use entry | use entry |
| #18509 | 本島 = the mainland | use entry | use entry |
| #20763 | 修練場 = training grounds | use entry | use entry |
| #25375 | 本島 = the mainland | use entry | use entry |
| #25379 | 本島 = the mainland | use entry | use entry |
| #25505 | 本島 = the mainland | use entry | use entry |
| #26347 | 体育祭 = sports festival | correct | correct |
| #28400 | 本島 = the mainland | use entry | use entry |
| #28529 | 登山部 = hiking club | use entry | use entry |

## Third check (2026-11-14)

Code at `98ac1cd` (possessives group with their name, entries drop a leading article, glossary QC reads coordinated phrases). Fresh SQLite backup of live `dc5fl` (`4328538106df789b…` before and after), Reference `vertex-gemini-3.8-flash` on the copy only, as in the re-check. 846 terms, 431 s, no fallback. End line: `Term audit: 846 terms checked, 25 accepted automatically, 8 settled by the Judge, 798 declined, 15 left for you, 15 lines sent back` (Judge: 7 accepted, 1 edited). Glossary QC with and without coordinated phrases on copies of `dc5` and `dc5fl`: no line cleared or gained (463 and 11 lines with a glossary issue either way).

| Condition | Needed | Measured | Holds |
|---|---|---|---|
| 1. Proposals with 2+ renderings both call a real inconsistency | ≥ 80% | 16 of 18 (89%) | yes |
| 2. Proposals left for the owner | ≤ 30 | 15 | yes |
| 3. Sent-back lines both call correct as they stand | 0 | 1 of 15 | **no** |

**Verdict: fail on condition 3, by one line.** #5 says "your grandma" for いっくんのおばあさん (Arisa speaking to Ikkun), which both assessors call right. The model reported "your" as that line's rendering of いっくん instead of leaving it empty, so the line counted as a minority rendering, not a not-found line, and the majority "Ikkun" was accepted and sent it back. The not-found protection therefore missed a pronoun the model labelled as a rendering. The two "not" in condition 1 are the same いっくん term and バレンタイン ("Valentine's" for "Valentine's Day", an ordinary short form).

| Proposal | Term | Decision, status | Renderings (lines) | X | Y |
|---|---|---|---|---|---|
| 682 | いっくん | majority, accepted | Ikkun (6); your (1) | not | not |
| 696 | バレンタイン | majority, accepted | Valentine's (6); Valentine's Day (2) | not | not |
| 776 | 乙姫様 | majority, accepted | Otohime-sama (5); Lady Otohime (1) | real | real |
| 597 | 体育祭 | majority, accepted | sports festival (12); Sports Day (4) | real | real |
| 731 | 修練場 | majority, accepted | training grounds (6); training hall (1) | real | real |
| 1060 | 初音島 | majority, accepted | Hatsunejima (2); Hatsune Island (1) | real | real |
| 692 | 委員長 | majority, pending | class rep (7); committee chair (1) | real | real |
| 713 | 子供会 | no_majority, pending | children's club (4); children's association (2); kids' association (1) | real | real |
| 885 | 新会長殿 | no_majority, pending | new Madam President (2); new president (2); Madam New President (1) | real | real |
| 442 | 本島 | majority, accepted | mainland (35); main island (6) | real | real |
| 539 | 水鏡餅 | majority, pending | mizukagami mochi (9); Mizukagami-mochi (3); mizu kagamimochi (1) | real | real |
| 1285 | 登山部 | majority, accepted | mountaineering club (2); hiking club (1) | real | real |
| 641 | 紙芝居 | no_majority, pending | kamishibai (4); picture-story show (4); picture story show (2) | real | real |
| 686 | 美人喫茶 | no_majority, pending | bijin cafe (4); beauty cafe (3); cafe (1) | real | real |
| 891 | 認識阻害 | no_majority, pending | perception-blocking (3); Cognition-blocking (1); cloud (1) | real | real |
| 643 | 説明会 | no_majority, pending | club orientation (6); orientation (6); briefing session (1); club briefing (1); club info sessions (1); club orientation fair (1); info session (1) | real | real |
| 644 | 部活紹介 | no_majority, pending | club orientation (4); club intros (2); club presentation (2); club introduction (1) | real | real |
| 681 | 部活説明会 | no_majority, pending | club orientation (5); club briefing (1); club info sessions (1); club orientation fair (1) | real | real |

| Line | X | Y |
|---|---|---|
| #5 | correct | correct |
| #2200 | use entry | use entry |
| #2249 | use entry | use entry |
| #6009 | use entry | use entry |
| #8326 | use entry | use entry |
| #13743 | use entry | use entry |
| #14506 | use entry | use entry |
| #17576 | use entry | use entry |
| #18509 | use entry | use entry |
| #20763 | use entry | use entry |
| #25375 | use entry | use entry |
| #25379 | use entry | use entry |
| #25505 | use entry | use entry |
| #28400 | use entry | use entry |
| #28529 | use entry | use entry |

## Fourth check (incomplete, 2026-11-15)

Code `8eb7a9c`: a rendering that is only a pronoun (I, you, your, he, him, his, she, her, it, its, we, us, our, they, them, their, and their -self forms) counts as leaving the term out, so its line is not-found and the proposal waits for the owner.

Same setup as the third check (copy of `dc5fl`, `vertex-gemini-3.8-flash`, fallback `vertex-deepseek-4.1-flash`). The job failed after 283 s: the OpenRouter key reached its weekly limit ($50.06 of $50.00, resets 2026-11-16 00:00 UTC) and the fallback runs on the same key. 134 replies came back before that; 534 terms were answered (499 not terms, 35 pending), the rest got no proposal, and the job ended before any accept or send-back. The conditions cannot be scored from this run.

What it does show: the model again rendered いっくん as "your" in "…even your grandma are involved too.", and that line is now in `not_found` (group "Ikkun" 6 of 7 lines), so the term waits for the owner rather than sending the line back. Live `dc5fl` unchanged (`4328538106df789b`); the box task and folder were removed.

Next: run the check again after the key resets.

## Fifth check, on agy (2026-11-15)

Code `8eb7a9c`. At the owner's choice the copy's Reference and Judge slots used `agy-gemini-medium` (the agy CLI, Gemini 3.8 Flash medium) with `agy-gemini-low` as fallback, because the API key had reached its weekly limit; live settings untouched. Fresh SQLite backup of live `dc5fl` (`4328538106df789b…` before and after). 846 terms, 6,798 s (212 requests about 40 s each, two at a time), one fallback, no failure. End line: 29 accepted automatically, 14 settled by the Judge (12 accepted, 2 edited), 782 declined, 21 left for the owner, 26 lines sent back. Same two blind Claude Opus assessors' brief as before.

| Condition | Needed | Measured | Holds |
|---|---|---|---|
| 1. Proposals with 2+ renderings both call a real inconsistency | ≥ 80% | 21 of 30 (70%) | **no** |
| 2. Proposals left for the owner | ≤ 30 | 21 | yes |
| 3. Sent-back lines both call correct as they stand | 0 | 1 of 26 | **no** |

**Verdict: fail on conditions 1 and 3.** The pronoun fix held: いっくん's "your grandma" line was not sent back. The failures come mostly from the runner, not the code:

- Six of the nine "not" are words the API runner called not a term in the third check and agy called terms: 麻雀大会 (tournaments / tourney), ジジイ (old man / old geezer / old guy), 食堂 (cafeteria / a made-up "Diner" name), エイプリルフール (April Fools' Day / April Fools'), ミスコン (beauty pageant / pageant), 会長選 (election, abbreviated in the Japanese too). Of these the Judge accepted ジジイ and 食堂.
- The one sent-back line both call correct is #27, "an old guy his age" for a generic ジジイ, sent back because the Judge accepted ジジイ = "old man".
- Two "not" are grouping gaps the code could close: 弟くん, where the model returned "Your little brother" and "our little brother" as their own spellings (a leading possessive pronoun is not dropped the way a leading article is), and 分家, where it returned "branch family's place" for one line.
- バレンタイン ("Valentine's" / "Valentine's Day") is the same short-form case as the third check.

Not comparable with the third check: a different runner changed which words count as terms. A run on `vertex-gemini-3.8-flash` after the key resets is the like-for-like check of `8eb7a9c`.

## Sixth check, on agy (2026-11-15)

Code `6a091b7`: a leading possessive pronoun before a lowercase word is dropped like an article ("Your little brother" groups as "little brother"; "Your Highness" keeps it), and the audit prompt says what a common word is (an ordinary noun with a usual English word, a casual way to refer to someone, a holiday with its usual English name). Same setup as the fifth check: copy of `dc5fl`, Reference and Judge on `agy-gemini-medium`, fallback `agy-gemini-low`, live settings untouched, fresh SQLite backup (`4328538106df789b…` before and after; box task and folder removed). 846 terms, 5,824 s, 214 replies, no failure. End line: 24 accepted automatically, 9 settled by the Judge (8 accepted, 1 edited, 1 flagged), 795 declined, 18 left for the owner, 17 lines sent back. Same two blind Claude Opus assessors' brief.

| Condition | Needed | Measured | Holds |
|---|---|---|---|
| 1. Proposals with 2+ renderings both call a real inconsistency | ≥ 80% | 20 of 21 (95%) | yes |
| 2. Proposals left for the owner | ≤ 30 | 18 | yes |
| 3. Sent-back lines both call correct as they stand | 0 | 1 of 17 | **no** |

**Verdict: fail on condition 3 only.** The prompt sentence removed the common words of the fifth check (declined 795 against 782; none of 麻雀大会, ジジイ, 食堂, エイプリルフール, ミスコン or 会長選 reached the packet), and 弟くん's possessive renderings grouped.

The one "not" and the one wrong send-back are the same proposal: 出汁巻 ("dashimaki tamago" on four lines, "Dashimaki" on #2514). Both assessors call "Dashimaki" a clipped form of the same dish in an excited line; the Judge accepted the majority, so #2514 was sent back. This is the short-form case seen in the third check (バレンタイン, "Valentine's" against "Valentine's Day"): a rendering that is the leading word of the majority rendering.

## Seventh check, on agy (2026-11-15)

Code `e18f36a`: when every other rendering is the leading words of the main one ("Dashimaki" of "dashimaki tamago", "Valentine's" of "Valentine's Day"), the proposal is consistent and the entry flexible, with the short forms as listed forms, so glossary QC does not send their lines back. Any other rendering beside a short form keeps the proposal a majority for the Judge (体育祭's "sports" stays its own group because "Sports Day" sits beside it).

Same setup as the fifth and sixth checks: copy of `dc5fl`, Reference and Judge on `agy-gemini-medium`, fallback `agy-gemini-low`, live settings untouched, fresh SQLite backup (`4328538106df789b…` before and after; box task and folder removed). 846 terms, 6,408 s, no failure. End line: 24 accepted automatically, 7 settled by the Judge (6 accepted, 1 edited), 801 declined, 14 left for the owner, 15 lines sent back. Same two blind Claude Opus assessors' brief.

| Condition | Needed | Measured | Holds |
|---|---|---|---|
| 1. Proposals with 2+ renderings both call a real inconsistency | ≥ 80% | 16 of 16 (100%) | yes |
| 2. Proposals left for the owner | ≤ 30 | 14 | yes |
| 3. Sent-back lines both call correct as they stand | 0 | 0 of 15 | yes |

**Verdict: pass on all three conditions.**

Limits of this pass:

- The short-form rule was not exercised: this run agy called 出汁巻 (and バレンタイン, 弟くん, ジジイ) not a term, so no proposal was flexible. The rule rests on its unit tests and the sixth check's #2514.
- The runner's term calls vary between runs (the fifth and sixth checks differ in which common words became terms), so one pass on agy is one sample. The like-for-like run on `vertex-gemini-3.8-flash` was dropped on 2026-11-16 by the owner: it would only have compared runners, and this pass already settles the code.
- Assessor Y reported reading full context for 2 of 16 terms and 6 of 15 lines (packet A was too large to read whole); assessor X read the packets fully. Both labels agree on every item.

## Review of the check fixes (2026-11-15)

A fresh Claude Opus reviewer read `8eb7a9c`, `6a091b7` and `e18f36a`: nothing critical, three important findings, all fixed in `aba5c71`:

- `e18f36a` accepted a short-form proposal automatically as consistent and flexible. That skipped the majority threshold (a 2/2 "Student Council President" / "student council" split was accepted), put a clip that drops meaning into the glossary as a listed form ("student council" for 生徒会長, "Mount" for 羽休山), and made an entry the owner could not roll back (its listed forms count as an edit). Now the proposal keeps its own decision, records `short_forms`, and the job leaves it for the owner, Judge or not; nothing is sent back. The sixth check's 出汁巻 would wait for the owner (one more than its 18).
- `6a091b7` dropped "my" from "my lady" and "your" from a lowercase "your highness", giving entries "lady" and "highness". Forms of address (lady, lord, liege, highness, majesty, grace, excellency) now keep the possessive.

Both changes only hold back what the job decides or keep a spelling whole, so the seventh check's measured outcome stands: none of its proposals had short forms, and no rendering in it was a possessive address. Deferred minors: self-references outside the pronoun list ("This one", "you guys") still group; a split only on whitespace never treats "Kougen" as a clip of "Kougen-san" (it stays a majority).

## Field check on live `dc5fl` (2026-11-15)

Windows `main` `9bd9bbd`, server restarted by the owner. The project's Reference and Judge slots were set to `agy-gemini-medium` and Fallback to `agy-gemini-low` for the run (the API key is out until 2026-11-16), then put back to the saved slots afterwards (`agy-gemini-4-medium`, `vertex-gemini-3.8-flash`, `vertex-deepseek-4.1-flash`; read back equal).

**Run (job 38):** 846 terms, 212 batches, 1 h 37 min, no failure. Summary line: 846 checked, 22 accepted automatically, 8 settled by the Judge (7 accepted, 1 edited), 801 declined, 15 left for you, 16 lines sent back. Glossary 39 to 69 entries.

**Waiting list against the summary:** the tab's Waiting count and `GET /audit` both say 15, and each of the 15 waits for its stated reason: 5 consistent and 3 majority terms with a line that leaves the term out, 7 with no majority. The 30 accepted proposals are the 22 automatic plus the 8 judged. The minority renderings of the accepted entries are on 17 lines; 16 are in Triage as `Glossary`, the summary's 16. The 17th, #27567, names both 山岳部 and 登山部 ("the mountaineering and hiking clubs"), was grouped under "mountaineering club", already holds "hiking clubs" and stays accepted. The Judge's one edit, 登山部 to "hiking club" against a 2-to-1 majority for "mountaineering club", keeps it apart from 山岳部 and is right.

**Actions, on terms read against their lines** (through the UI in Playwright's Chromium, headless, from the Mac):

- Pick a rendering: 香々見学園, Use "Kagami Academy" (fixed, entry 70). #26641 ("Kagami's seniors") was sent back.
- Keep several: 子供会, "children's club" and "children's association" kept as flexible (entry 71). #12825 ("kids' association") was sent back; Roll back is disabled with "A flexible entry can't be rolled back; change it in Settings > Glossary."
- Not a term: 本校一年一組 (本校 plus 一年一組, which has its own entry), now Rejected with Restore.
- Roll back an automatic entry: カテゴリー ("Category", a mage rank, correct). The entry was removed and the proposal returned to the waiting list marked rolled back; then Use "Category" accepted it again (entry 72), so the glossary holds the same entry.

After the actions: glossary 71 entries, audit 12 waiting, 32 accepted, 1 rejected, Triage 29 to 31. No error shown.

**Layout:** the Audit tab in Light and Dark at 1440 and 896 px, before and after the actions: no page overflow and no card wider than its box; waiting cards, accepted cards with their pills and the disabled Roll back with its reason read correctly in both themes.

**Seen, not fixed (minor):** after the owner accepts a rolled-back term again, its note still ends "(Accepted automatically: 4 of 4 lines say "Category".)" beside the "Accepted by you" pill. The rolled-back card itself (its "Rolled back" text) was not captured on screen; the rolled-back flag was read from `GET /audit`.

**Touched on live `dc5fl`:** glossary entries 40 to 72 (job 38 and the four actions; the first カテゴリー entry was deleted by the rollback), lines sent back by job 38 (#2200, #2249, #4932, #6009, #8326, #10860, #13743, #14506, #17576, #18509, #20763, #25375, #25379, #25505, #28400, #28529) and by the actions (#26641, #12825), proposals 538, 737, 905 and 1284.

## Minors fixed (2026-11-15)

Commit `c06711f`, branch `fix/term-audit-minors`:

- A rollback drops the "(Accepted automatically: …)" or "(Accepted by the judge: …)" reason from the proposal's note (`proposals.rollback`), so a term the owner accepts again reads only "Accepted by you". カテゴリー on live `dc5fl` keeps its old note: it was accepted again before this fix.
- A rendering that is a pronoun phrase ("this one", "that one", "you guys", "you all", "y'all", "yours truly", with or without a possessive) leaves its line not found, as a bare pronoun does. Whole phrases only: "One" or "Guy" as a name still groups.
- The Audit card says why a majority whose other renderings only clip the main one waits: "The other renderings are shorter forms of the main one. Use the main one, or keep them as flexible if the short forms read right."

Still deferred: a split only on whitespace never treats "Kougen" as a clip of "Kougen-san". Backend 5,730 passed, 10 failed (the nine known Siglus failures and `test_post_routes_honour_after`, which passes alone), 4 skipped; frontend 2,082 passed, build passes. No field check needed beyond the next audit run.
