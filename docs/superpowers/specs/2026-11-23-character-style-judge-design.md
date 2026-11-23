# Scan names speakers first, and a judge for speaking styles: design

Date: 2026-11-23. Approved by the owner in conversation the same day, after an independent reviewer's opinion (recorded under Approaches).

## Why

Every character proposal waits for the owner on Reference; on `dc5t4lm` about 30 speaking-style proposals wait after a Rescan. The glossary has a judge that settles its proposals and flags only the doubtful ones; characters have none. A new-speaker proposal also carries a model-guessed English name, which is how `一登` = "Kazuto" reached the project, and accepting one stores the name as if the owner typed it (`_accept_character` marks `name_en`, `family_en`, `given_en` and `personality_prompt` as user-edited, `backend/app/proposals.py` ~170-178), so later fixes and VNDB refuse to touch it.

## Goals

- One path names speakers: `name_speakers` (glossary English for a glossary-key tag, a checked model guess otherwise). The Scan stops producing guessed-name new-speaker proposals.
- With a Judge runner set, speaking-style proposals settle themselves; only doubtful ones reach the owner.
- A style that names someone with a name the project does not know is flagged, because styles go into every Draft and Fluency prompt.

## Non-goals and anti-goals

- No judge for new-speaker proposals or names. A judge never creates a character.
- Never overwrite a character's style the owner wrote or edited.
- A judge-accepted style is not marked as the owner's edit (owner's decision): "edited" keeps meaning a person did it, and a later Scan may refresh it.
- Judge Off keeps today's behaviour exactly.

## Approaches

- **A. Judge for styles only, Scan names speakers through `name_speakers` (picked).** The reviewer's version: the safe naming path becomes the only one, and the judge only rules on tone text.
- B. Judge also accepts new-speaker names. Rejected: a judge-accepted name would be stored as the owner's, the Kazuto failure without a human in the loop, and two namers would drift.
- Plain auto-accept of styles with no judge. Rejected: nothing would catch a wrong name inside a style, and the "why" note would be empty.

## What changes

### Part 1: the Scan names speakers first

In `run_prepare` (`backend/app/translation/prepare.py`), after `_claim` and before `_plan` builds the character candidates, the Scan runs `name_speakers` (`backend/app/translation/speakers.py`) with the Scan's own runner over `speaker_lines(db, parser_config(project))` (`backend/app/translation/name_job.py`), when any tag is unnamed. It logs what it named and the tags it left unnamed the way the Name speakers job does (`events.record_naming_reply`, `events.record_naming_conflicts`). A failed naming call (`RunnerError`) logs a warning and the Scan continues: the tags then stay unnamed and the existing candidate path still proposes them as new speakers, as today. A Stop during naming stops the Scan as any Stop does.

### Part 2: the style judge

After `_flag_name_conflicts` and the glossary judge phase, with a Judge runner, the Scan judges every `pending` character proposal with `payload["is_new"]` false and no `judged` key, in batches of `JUDGE_BATCH` (10), with its own system prompt `JUDGE_STYLE_SYSTEM`:

- verdicts `accept`, `edit` (with a replacement `style`), `flag`, each with a short reason in `text`;
- the request carries the style guide, the known characters (Japanese = English) and, per proposal, the character, the proposed style and its sample lines (as the glossary judge's samples).

Code gates in a new `settle_style` (separate from the glossary `settle`):

1. The proposal is still `pending`, still not `is_new`, its character still exists and still has no style; otherwise skip it (no verdict written).
2. An edited style must be non-blank; it is cut to the style length limit `_accept_character` uses, if it has one.
3. **Unknown-name gate.** Every token with a Japanese honorific suffix (`-kun`, `-san`, `-chan`, `-sama`, `-senpai`, `-sensei`, `-dono`, `-tan`, case-insensitive) in the final style must have a base that is a word of a known character's English (`name_en`, `family_en`, `given_en`, `speaker_en`) or of a glossary entry's `target_term`, case-insensitive; otherwise the verdict becomes a flag with gate `style names someone the project does not know: <token>`. ("Kazuto-kun" fails once the character is Ichito; "Tokisaka-senpai" and "Atashi-chan-sama" pass.)

An accepted or edited style is written through `accept()` without marking `personality_prompt` as the owner's edit; the note gains `(Accepted by the judge: <reason>)` and the payload `judged` (verdict, reason, runner, gate when flagged). A flag uses `flag(db, prop, reason)` (by the judge). The job summary keeps separate counts under `style_judge` with the same keys as `judge`.

## Left to the builder

- Whether `_judge_all` takes a summary key or the style judge gets its own small loop.
- The sample lines for a style proposal (`payload["sample_line_ids"]`).
- The tests and the Pipeline/Reference strip: the style judge counts need no UI in this part.
