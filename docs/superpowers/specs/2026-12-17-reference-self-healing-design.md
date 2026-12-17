# Reference self-healing: design

Date: 2026-12-17. Found on `one-night-after` (BGI, 37,159 lines, none translated). Four parts. A, B and C are independent; D merges after A and B (it uses A's labels and B's predicate). Revised the same day after a review against the code.

## Why

The Characters tab on `one-night-after` holds four flagged style proposals. None of them is a real doubt about a voice. The flags come from three gaps, and from a fourth one the owner hit while reading them.

1. **The judge reads other speakers' lines as the character's.** `EvidenceIndex.character` (`prepare_evidence.py`) adds the lines around a focused line (`around(focused[0])`) to a style proposal's `sample_line_ids`. The proposer sees them labelled (`#id [月子] ...`), but `_judge_samples` (`prepare.py`) renders the same ids with `plain_text` only. `女の子` has two lines, both a child (#31731, #31733), and the judge flagged it as "a young child in lines 1-2, calm analytical speech in line 3, and an adult feminine voice in line 4": lines 3 and 4 were 月子 (#31730) and 母親 (#31732). Of the project's 46 character proposals with samples, 14 carry another speaker's line; 13 of those were accepted by the judge, so some live styles may be built partly from other people's lines.
2. **A flag is never looked at again after its cause is gone.** In Reference job 6 the glossary judge flagged オクラ ("Okura or Okra"), and three minutes later the style judge flagged `？？？` for naming "Okura", because the style judge only knows accepted glossary English (its system prompt tells it to flag a name not listed). The owner then accepted オクラ = Okura. The flag still stands: `_judge_styles` reads pending proposals only, and a flag never goes back to pending. `男子生徒２` was flagged the same way for "Cleaning Fairy-san".
3. **Walk-on and mask tags get a project-wide speaking style.** A style goes into every prompt for that character, in every scene. `find_speaker_candidates` (`prepare_characters.py`) asks for a style only for characters with at least `MIN_SPEAKER_LINES` (20) lines, but asks for every unnamed tag whatever its size. So `女の子` (2 lines), `乗客Ａ` (3), `生徒Ａ・Ｂ` (3) and the group tag `ちゃみ・リンダ` (10 lines, 8 of them `…………`) got style proposals. `？？？` in `ran_a_02` is two people in one scene (Chami and Linda before they are introduced: #13624 「ちゃみにはお見通しなんだから♪」).
4. **A katakana name joined by `・` is never a glossary candidate.** `_KATAKANA` in `candidates.py` is `[ァ-ヴー]{3,}`, so クリーニング・フェアリー (Nana's nickname at the café, 6 lines) is only ever seen as フェアリー (16 lines, accepted as Fairy) and クリーニング (7 lines, rank 214, cut by `CAP` 200). Foreign full names (`ニコラ・セフェウス`) split the same way. Without a "Cleaning Fairy" entry, `男子生徒２`'s style can never be backed.

## Principles of the heal

"Self-healing" here means one thing: a decision the machine made on facts that later changed, or on evidence that was wrong, is asked again. It never means making new facts.

- Only the judge's own style decisions heal. A proposal the owner accepted, edited or rejected is never touched, nor a style in a character's `user_edited_fields`.
- A decision is asked again only when a specific cause has gone (a name it waited for is now known), or once, when it was made on the evidence Part A fixes. A doubt with no named cause ("no clear voice") is never re-asked: the same samples would only re-roll the answer.
- Healing never guesses: a nickname's owner is still not guessed (owner ruling 2026-12-10), and the heal adds nothing to the glossary or characters.
- Healing never re-translates. A style that changes reaches lines through the paths that exist today.

## Part A: the style judge sees who speaks each sample

- The style judge's samples (only its path; the glossary judge and the flag suggestion keep today's prompt byte for byte) carry their speaker: a line that resolves to the proposal's character (`Line.character_id` is the holder's id; the style judge only reads proposals whose character exists) reads `- [<tag>] <text>`; any other line reads `- (context) [<tag or narration>] <text>`. `_judge_samples` takes a flag for this, or the style path renders its own.
- `JUDGE_STYLE_SYSTEM` gains one sentence: lines marked `(context)` are other speakers around the character's lines; judge the voice only from the unmarked ones.
- `JUDGE_STYLE_SYSTEM` also asks that a flag for an unlisted name quotes the name in single quotes (the two flags on `one-night-after` already did), which Part D reads.

Checks:
- A style proposal whose samples hold another speaker's line renders it with `(context)` and that speaker's tag; a narration line renders `(context) [narration]`; the character's own lines carry no `(context)`.
- A line whose tag is an alias of the character counts as its own (it resolves to the character).
- The glossary judge's and the suggestion's requests are unchanged.

## Part B: no project-wide style for walk-on, group or mask tags

One predicate, `wants_style(tag or character, lines, characters)`, used by `find_speaker_candidates`, by `merge_held_speakers` (`speaker_merge.py`, which today re-keys any held new-speaker proposal into a style proposal whatever its size) and by Part D. It is false for:
- a tag or character with fewer than `MIN_SPEAKER_LINES` lines (unnamed tags today skip this rule; existing characters already follow it);
- a group: for a character, `person_names.is_group` (every `・` part is another character's key, so `ちゃみ・リンダ` is a group while ちゃみ and リンダ are characters, `主人公（名）・月子` only while 主人公（名） is one, and `ニコラ・ケフェウス` is one person); for an unnamed tag, the same test on its parts against the characters' keys;
- a mask tag: only `？`, `?`, `！`, `!`, `・`, `…` and spaces (`？？？`).

`merge_held_speakers` declines a held new-speaker proposal whose holder fails the predicate, instead of re-keying it (it needs a line-count query, which it does not make today). A declined proposal is deleted and asked afresh by a run with "Ask declined again", so a holder that later passes 20 lines can still be proposed.

Such a tag still shows on the Characters tab (unnamed tags are listed there already), where the owner can add a style by hand. A small tag that speaker naming refused on a name conflict therefore gets no name proposal either; the owner names it from that row. Draft keeps seeing the scene, so a walk-on's voice comes from context. Existing styles are not cleared by this part.

A rule for one tag naming different people in different files (`店員` in three files) was considered and left out: `name_conflicts.is_description` is true for every auto-named one-word character, so it would also stop styles for the main cast (`リンダ`, 278 lines; `ちゃみ`, 246). The under-20-lines rule already covers `店員`, `店員さん` and `客Ａ`.

Checks:
- An unnamed tag with 19 lines gets no candidate; with 20, it does. (`tests/translation/test_prepare_characters.py` pins an unnamed 3-line `少女` as a candidate today; that test changes.)
- `ちゃみ・リンダ` with 20 lines gets none when ちゃみ and リンダ are characters; `ニコラ・ケフェウス` with 20 lines gets one.
- `？？？` gets none at any count; `ＡＢＣ？` with 20 lines gets one.
- `merge_held_speakers` declines a held new-speaker proposal for a 3-line holder and re-keys one for a 30-line holder, as today. (`tests/translation/test_speaker_merge.py` fixtures with 1-line holders change.)

## Part C: katakana names joined by `・`

`_collect_terms` keeps today's katakana runs and also collects each run of two or more katakana words joined by `・`, every word at least 2 characters (`(?:[ァ-ヴー]{2,}・)+[ァ-ヴー]{2,}`). The parts keep counting as today, so no existing candidate loses lines; the joined name is an extra candidate. A joined term that is a character's name is dropped by `name_term_filter` as today. A list written with `・` (`コーヒー・ジュース`) also becomes a candidate, which the scan and the judge can decline like any other non-term.

Other readers of `_collect_terms` get the joined terms too: the term audit (`audit_candidates`, where `is_covered` skips a joined term holding an existing entry) and the context facts (`context_evidence`). `name_conflicts._KATAKANA` is a separate pattern and is not changed.

Checks:
- `クリーニング・フェアリー` in 6 lines is one candidate with 6 lines; `フェアリー` still counts those 6 lines plus its own.
- `ー・ー`, `ア・イ` and `ーー・ーー` are not terms (a joined term made only of `ー` and `・` is skipped, as `find_candidates` skips an all-`ー` run); `ニコラ・セフェウス` held by a character is not a candidate.
- The term audit and the context facts tests still pass, with a new case each for a joined term.

## Part D: the heal pass

**When.** In a Reference run or Rescan, when the run was not stopped: item 3 before the judge phase (with or without a Judge runner), items 1 and 2 after `_judge_styles` (Judge runner set). Not in the pipeline's pre-run naming, not on an owner's Accept.

**What the style judge records from now on.** Every verdict the style judge writes (in `_judge_styles` and in the heal) stores, beside `verdict`, `reason` and `runner`:
- `labeled: true` (the verdict was made on Part A's samples);
- `gate_name`: the name the code gate refused, when it did (today only inside the `gate` text);
- `waiting`: on a flag only, the names the flag waits for, worked out in code when the verdict is written: the `gate_name` and every name the reason quotes in single quotes (`(?<!\w)'([^']{1,40})'(?!\w)`, so an apostrophe such as `Nana's` pairs with nothing), kept only while `is_known` says no. An empty list means the flag waits for no name.

`is_known(name)`: the name with one honorific suffix (`-san`, `-kun`, `-chan`, `-sama`, `-senpai`, `-sensei`, `-dono`, `-tan`) dropped equals, case ignored, a character's `name_en`, `given_en`, `family_en` or `speaker_en`, or an accepted glossary entry's English. A phrase (`'Cleaning Fairy-san'`) is tested whole. No prefix or partial match: `unknown_name` keeps its looser rule for the gate only.

**What is asked again.** Only character style proposals that are not `is_new`, whose character (looked up by `proposal.key`; skipped when gone) passes Part B's `wants_style`, and that the owner has not decided:
1. *A flag whose names are now known.* Status `flagged`, `judged.runner` set and not `"name check"`, the character still has no style, `judged.waiting` not empty and every name in it now `is_known`. A flag written before this part has no `waiting`; it is worked out once from `judged.gate` and `judged.reason` by the same rule. A new verdict writes a new `waiting`, so a flag again for another reason, or quoting only known names, is not asked again.
2. *A judge decision made on mixed samples* (once, the Part A defect). A style proposal decided by the judge (flagged, or accepted with `judged.verdict` `accept` or `edit`) with no `judged.labeled`, whose `sample_line_ids` hold a line that does not resolve to its character. An accepted one only while the character's `personality_prompt` still equals the proposal's style and is not in `user_edited_fields`. A judge-accepted proposal the owner rolled back is pending again and is not the heal's: `_judge_styles` reads it as today.

Every verdict writes `labeled`, so item 2 runs at most once per proposal; a failed call writes nothing and is tried again on the next run (bounded cost, not a loop).

3. *A machine-made style on a character that fails `wants_style`* (no model call; runs before the judge phase, with or without a Judge runner, so the first pass never judges these). A pending or flagged style proposal (not `is_new`), or an accepted one whose style the character still holds and is not in `user_edited_fields` (so never one the owner accepted or edited), for a character Part B would not style (under 20 lines, a group, a mask tag): an accepted one is rolled back (`rollback()`; refused and logged if the style changed since), then the proposal is declined with the note "No speaking style for a walk-on, group or mask tag". As with any declined proposal, a run with "Ask declined again" (`include_declined`) deletes it and asks afresh, so a character that later passes 20 lines can be proposed again.

**How items 1 and 2 are asked.** The same prompt (with Part A's labels), batches, fallback and failure handling as `_judge_styles`, with a settle function of its own, because `_settle_style_batch` and `settle_style` read pending proposals and unstyled characters only, and `flag()` and `accept()` refuse other states. Each proposal is read again under the write lock before anything is written; one the owner changed since (settled it, or edited the character's style) is left alone. `_put_step` is passed `judge_styles`.

**What the reply does.**
- A flagged proposal: accept or edit strips the old `(Flagged by ...: ...)` part of the note (`speaker_merge._FLAG_REASON`) and applies the style through `accept(..., mark_owner=False)`; flag keeps it flagged with the new `judged`, the old flag part of the note replaced, written directly since `flag()` needs a pending proposal.
- An accepted proposal: accept writes `judged` and nothing else; edit writes the new style to the character's `personality_prompt` and to `payload["style"]` together (so a later rollback still matches); flag rolls the acceptance back (`rollback()`, which sets it pending, strips the accept reason and empties the style; refused if the style changed since, logged as a warning) and then flags it.
- The code gate (`unknown_name`) runs on an accepted or edited style, as in `settle_style`.
- A missing or unusable answer or a failed call writes nothing.

**Counts and log.** `job.summary["style_judge"]` gains the heal's counts on top of the first pass's (`_judge_all` resets the key at each call today, so the heal needs an adding mode). Item 3 runs before the first pass resets that key, so its count goes under its own key, `job.summary["walk_on_declined"]`. One log line per proposal, for example `Judge re-checked the style of "倉嶋 蘭" ('Okura' is now known): accepted` or `Declined the style of "女の子": no speaking style for a walk-on, group or mask tag`.

Not in scope: glossary flags (the observed failure is on styles; a glossary flag's reasons are rarely a missing name), name-check flags (`_flag_name_conflicts` re-runs each Scan), re-drafting lines that used a style that changed.

Checks:
- A flag with `waiting: ["Okura"]` is asked after オクラ = Okura is accepted; a second Rescan asks nothing; a flag again whose reason quotes only 'Okura' writes `waiting: []` and is never asked again.
- A flag waiting for 'Cleaning Fairy-san' is not asked while only フェアリー = Fairy exists, and is asked once クリーニング・フェアリー = Cleaning Fairy is accepted.
- A reason `Nana's style names 'Okura'` gives `waiting: ["Okura"]`; a reason quoting nothing gives `[]`.
- An old flag with no `waiting` and `gate` "…: Kazuto-kun" is asked once a character's English is Kazuto.
- An owner-edited style, an owner-accepted style, a rejected proposal and an `is_new` proposal are never asked; a proposal whose character was renamed away is skipped.
- A judge-accepted style with a neighbour line in its samples is asked once; one with only its own lines is not; after the answer both carry `labeled`.
- A flag reply on a judge-accepted style empties the character's style and flags the proposal; if the owner edited the style since, nothing changes and a warning is logged.
- An edit reply on a judge-accepted style updates the style and the payload; a later Roll back works.
- A heal accept of a flagged proposal leaves no `(Flagged by ...)` part in the note; a flag-to-flag answer leaves exactly one.
- Item 3: a flagged style for a 3-line tag is declined with no model call; a judge-accepted one is rolled back and declined; an owner-accepted one on a 3-line character is untouched.
- The owner accepting the proposal between selection and write: the heal writes nothing for it.
- `job.summary["style_judge"]` holds the first pass's counts plus the heal's.
- Stop between batches leaves the unasked proposals as they were; Part A's labels reach the heal request.
- No Judge runner: items 1 and 2 ask nothing; item 3 still runs (it calls no model).
- Item 3 declines a pending style proposal for a 3-line character before the first judge pass, so the judge is never asked about it.

## Field check

On `one-night-after`, after A to D are deployed, a Rescan with the Judge set:
- The four flags are declined by item 3, with no model call: `女の子` (448, 2 lines), `男子生徒２` (227, 18), `？？？` (228, mask) and `ちゃみ・リンダ` (235, group).
- Judge-accepted styles on characters under 20 lines (`乗客Ａ`, `生徒Ａ・Ｂ` and others) are rolled back and declined; each is named in the log.
- The judge-accepted styles of larger characters with a neighbour line in their samples are asked once; the log names each outcome.
- No new style proposal for a tag under 20 lines, a group tag or `？？？`.
- クリーニング・フェアリー is proposed as one glossary term (Part C), unless it was decided before.
- A second Rescan asks the style judge nothing new.
- Characters tab in Light and Dark at 896 and 1440 px (no layout change expected).

If only some parts are deployed: with A alone, a Rescan changes no flag (`_judge_styles` still reads pending only); with B alone, no new small-tag proposals appear and the four flags stay; with C alone, クリーニング・フェアリー is proposed.

## Not in scope

- One character per scene for a tag that names different people (`店員@nana_a_05`): a schema change, deferred until Part B proves short of it.
- Linking a nickname to its character from the scan's note ("nickname for Kurashima Ran"): changes the 2026-12-10 ruling; the owner decides.
- Listing first the glossary entries a style names in the style judge request (the list is capped at 40 by id): no failure seen yet (`one-night-after` has 27 entries).
- Clearing styles on small tags that the owner accepted or edited: the owner's own work.
