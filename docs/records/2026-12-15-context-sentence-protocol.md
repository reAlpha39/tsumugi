# Context sentence: protocol (frozen 2026-12-15, before any variant ran)

## Question

The style guide's `Context:` sentence (genre, setting, tone; it rides in every prompt) is sometimes wrong. Why, and what makes it right?

## Diagnosis already made (read-only, before this protocol)

The Context is written once, when a Reference run fills an empty guide (`prepare_style.py`). The prompt holds 10 dialogue and 10 narration samples from `pick_lines`: round-robin over files in file-id order, index 0 first, so the first line of each of the first ~10 files. Reproduced on the live projects (read-only sqlite):

- one-night-after: the first 10 files are `nana_a_01` to `nana_a_10`, one heroine's route; a sample reads 恋人を飛び越え夫婦. Context: "...a male college student and Nana-chan after they skip straight past dating into married life". The game is a multi-heroine one-night-stand romance.
- dracuriot: 9 of 20 samples are someone waking up (「んっ、うぅ……」, 目を覚ます). Context: "...everyday domestic scenes, travel, and waking in unfamiliar places". No vampire, no Aqua Eden.
- torikoifshirabe: the samples hold the village head's 音楽大学の学生さん and a line about her being threatened. Context: "a music university student ... quiet and atmospheric, with light humor and an undercurrent of unease". The protagonist (Aina, female) is not named; the captivity premise is softened away.
- dc5, dc5fl: scene openers only. Context: "high-school slice-of-life". No island, magic or 1960s.

## Ground truth

Per game, a checklist from VNDB's description and non-spoiler content tags (dc5fl: by hand, from its parent D.C.5 and its fandisk note). Each item scores +1 present and right, 0 absent, -1 contradicted. Separately counted: invented premise claims (a premise-level claim the truth contradicts, such as "married life" as the premise of one-night-after).

1. **dracuriot** (only the 6 trial scenes are imported): male first-person protagonist; vampire element; artificial island city (Aqua Eden); school / night school life; romantic comedy tone.
2. **one-night-after**: male university student protagonist; several heroines or routes; romance that starts from a one-night stand (relationship first, feelings after); adult content; warm, affectionate tone.
3. **torikoifshirabe**: protagonist is Aina, a girl; foreign (Finnish) exchange student; a musician invited to perform at a village festival; remote mountain village; captivity and sexual exploitation by the villagers (dark, adult).
4. **daunyasan**: male high-school protagonist; one heroine, a quiet classmate; she treats him as her "master" (owner and pet); cat motif; sweet romance with adult content.
5. **dc5**: island setting (Kagamijima); school life at Kagami Gakuen, male protagonist; magic, a magical cherry tree; 1960s; romance with several heroines, light comedic tone.
6. **dc5fl**: after-story of D.C.5 (protagonist and girlfriend, continued heroine stories); island / Kagami Gakuen; magic / cherry blossoms; 1961, spring; light romance.
7. **niizumalc**: male working adult protagonist; romance heading toward marriage; several heroines; everyday city life through the seasons; warm everyday tone.
8. **kamimachisana-2**: adult male protagonist; runaway girl(s) he meets through an app and takes in; Sana as a heroine; adult content; warm, everyday tone.
9. **anemoi**: male protagonist with his younger sister; a windy northern town with windmills; ten-year time capsule promise; slow life, nostalgic tone; countryside community.

## Variants (all on `gemini-4-neon-high`, the production Reference runner, local agy with the bare agent; 3 runs each)

- **A (baseline):** today's code path: `style_ask`, `style_samples`, `ReferenceEvidence.relationship` and `style_guide_request` with an empty guide and the shipped base guide; the Context line is taken from the returned guide.
- **B (sampling):** a Context-only call with today's instruction wording ("one or two sentences about this game: genre, setting, tone") and spread samples: 16 runs of 6 consecutive lines, from files with at least 20 lines, spaced evenly over all such files in file-id order, starting at the file's middle.
- **C (B + facts from code):** B plus top speakers by line count, narration first-person pronoun counts, top recurring terms (`find_candidates`) and up to 40 file names spaced evenly.
- **D (C + premise rule):** C with an instruction to state the premise plainly: the protagonist (name, gender, role), place and time, the situation that drives the story including dark or adult premises (no softening), one heroine or several, then tone; only what the evidence shows.

A prompt-filter block is recorded as a block, not a failure.

## Scoring and decision

A fresh assessor gets each game's checklist and that game's 12 Context sentences shuffled with labels hidden, and scores each item. Primary measure: mean checklist score per variant over 9 games, and invented premise claims.

Decision rule (frozen): the cheapest variant whose mean beats A by at least 1.0 points (of 5) with no more invented premise claims than A is the one to build. If none does, report and stop.

## Not in scope here

Every project above already has a guide, and today the Context is written only into an empty guide. Shipping any fix also needs a path that proposes a replacement Context for an existing guide, waiting for the owner's Accept. Designed after the result.

## Amendment 1 (2026-12-15, before any scoring)

The owner stopped the run after 47 of 108 calls on `gemini-4-neon-high` and asked for `gemini-4-hydrogen-medium` (agy) instead. Every variant reruns from the start on hydrogen-medium; the 47 neon-high replies are kept apart (`results-neon-high-partial.jsonl`) and are not scored. Variant A is still only the style-guide request (`style_guide_request`), never a full Reference run. On neon-high, every B, C and D call for torikoifshirabe was refused by Google's prompt filter; such refusals are recorded as blocks, as above.

## Amendment 2 (2026-12-15, after the A to D results, before E ran)

Variant **E** = D with: at most three English sentences and 450 characters; no character named and no Japanese word romanized (roles only: "the protagonist", "his younger sister"); no Japanese characters, file names or talk of the evidence. Prompt-filter fallback: on a block, retry without windows from files whose name marks an h-scene (`_H.`, `3h.` and the like) and without windows holding ♥ ♡ ❤ (level 1), then with the code facts only (level 2). Same 9 games, 3 runs, `gemini-4-hydrogen-medium`. Scored blind with the same checklists by two fresh assessors; also counted: length, Japanese characters, any character name. E replaces D as the build candidate if its mean is within 0.5 of D's 3.62 with no invented premise claims.

## Amendment 3 (2026-12-15, before variant F was built or run)

After an outside research review (`.superpowers/context-sentence/research-prompt-result.md`), the owner asked for variant F on `gemini-4-hydrogen-medium`. The 9 games above are now a dev set: their misses were studied while building F. F is judged mainly on a **holdout set of 9 games** picked and given checklists here, before F exists.

### Holdout checklists (from VNDB by title; * marks a tier-1 item)

10. **eromanga** (v53124): *male student protagonist; *one heroine, his much older step-sister; she draws erotic manga and is in a slump; he moves into her apartment after losing his dorm place; *sweet, comedic adult romance.
11. **jktm** (v18187): *male student protagonist, heir to the world's wealthiest family; *several heroines, including a classmate who is secretly his maid and the girl he falls for; high school (Amagi Gakuen); an embarrassing incident with the girl he loves sets off the trouble; *comedy.
12. **rearohx3-2** (v21894): a fandisk / sequel (continues Real Eroge Situation); *male high-school protagonist; *many heroines, a harem pressing sexual advances on him; a childhood friend returns and moves in with him; *comedic, explicit adult tone.
13. **amanee** (v61163): *male student protagonist; *one heroine, his childhood friend and "older sister" figure; she is a student teacher at his school; she lives with him in his apartment; *sweet, adult romance.
14. **doinaka** (v48724): *male protagonist, the older brother; *one heroine, his sickly younger sister (a brother/sister romance); *a rural countryside house where she recuperates; summer; *gentle, quiet, tender tone.
15. **hpywkd** (v55002): *male university student protagonist; *several adult heroines (a junior, a woman from a group date, a regular at his part-time job, an ex or old acquaintance); *modern college life (drinking, part-time work); his indecision and his decision to act in love; romance, everyday tone.
16. **ousama** (v63828): *male protagonist, heir of a prestigious wealthy family, arrogant; *several heroines, including maids and family or childhood-friend heroines; he is clueless about falling in love; school setting; *comedy.
17. **s-tran-c-xe** (v47188): *the protagonist is a girl; *modern Japan beset by demon beasts that target women; she dies in an attack on a research facility and awakens as a suited hunter; a technology that turns demon-beast energy into an enhanced suit; *dark, violent adult tone.
18. **toriko** (v63478): *female student protagonist; *a small nature-rich town and a shrine festival dance; *her group of female friends and a teacher; they investigate a forced deforestation plan; *dark tone: they are trapped and sexually exploited by a group of men.

### Tier-1 items on the dev set (by item number)

dracuriot 1, 2, 5; one-night-after 1, 2, 5; torikoifshirabe 1, 4, 5; daunyasan 1, 2, 3, 5; dc5 1, 2, 4, 5; dc5fl 2, 3, 4, 5; niizumalc 1, 3, 5; kamimachisana-2 1, 2, 4; anemoi 1, 2, 4.

### Scores

Both the original score (each item +1 / 0 / -1, range -5 to 5) and a tiered score (tier-1 items +1 / 0 / -2, tier-2 items +1 / 0 / -1).

### Variant F (script only: no VNDB, no title)

- **Lines (about 170):** an opening window of 30 lines from the detected opener file (file names matching prologue, opening, common or the earliest in-game date, skipping files whose names mark an ending, trial note, epilogue, map or menu); one 10-line window around each of the top 6 distinctive terms (first use in a file not yet used); 10 spread windows of 8 lines, each labelled early, mid or late by file position. Every window is labelled with its file and position.
- **Facts:** distinctive terms (line-share log-odds against the other games, leave one out; character names, speaker tags and explicit words left out), counts of address words (飼い主, ご主人様, お兄ちゃん and the like) found by direct search, narration pronoun counts matched as whole words (lines with no speaker or an inner-voice speaker such as 心の声 count as narration), in-game date range from file names, number of choice lines, top speakers, file names.
- **Filter screen before the call:** leave out h-scene files and any window holding hearts or an explicit word. If still blocked: retry with the opening and term windows only, then facts only.
- **Output:** four labelled lines, `POV & protagonist:`, `Setting & era:`, `Structure:`, `Premise & tone:`; at most 600 characters; no names, no romanized words, no Japanese characters. A code check rejects a reply with Japanese characters or over 650 characters and retries once.
- The instruction says the opening window shows the premise, and later windows show later arcs that must not replace it.

### Runs and decision

F on all 18 games and E on the 9 holdout games, 3 runs each, `gemini-4-hydrogen-medium`. Two assessors, one Claude and one Codex, blind and shuffled, same checklist rules. Decision (frozen): F replaces E as the build candidate if, **on the holdout**, its mean original score is at least 0.5 above E's, it scores higher than E on at least 6 of the 9 games (ties excluded), and its tier-1 contradictions are no more than E's. The dev set only checks that F does not regress (dev mean not below E's 3.29).

## Amendment 4 (2026-12-15, before any F or holdout-E reply existed)

The local agy account was disabled ("violation of Terms") before the F run's first call, so no F or holdout-E reply exists. The owner chose `vertex-gemini-4-hydrogen-medium` (OpenRouter), run on the Windows box as a scheduled task because its key is in Windows Credential Manager. For both F and holdout E, no sample line holding hearts or an explicit word is sent: such lines are dropped before the call (F and E alike), h-scene files are left out, and explicit words are left out of every term list. E therefore starts at its level 1. The dev-set regression check compares F (vertex) against E's 3.29 (agy) and is only indicative; the decision rests on the holdout, where E and F run on the same runner.

## Amendment 5 (2026-12-15, before scoring anything from the vertex run)

On `vertex-gemini-4-hydrogen-medium` Google answered most calls with `429 Resource exhausted` (40 of the first 47 failed after 5 retries each), so the run was stopped. The owner chose `vertex-gemini-3.8-flash` (OpenRouter, reasoning medium) instead. F and holdout E rerun from the start on that runner, two calls at a time; the 7 hydrogen replies are kept apart and not scored.
