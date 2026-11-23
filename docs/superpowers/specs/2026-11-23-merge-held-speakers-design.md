# Merge stale new-speaker proposals into their character: design

Small change. Date: 2026-11-23. Approved by the owner in conversation the same day.

## Why

On `dc5t4lm` an early Scan proposed speaker tags such as `有里栖` and `二乃` as new speakers (character proposals with `is_new`), before the owner added the characters. The owner then added `鷺澤 有里栖` with alias `有里栖`, the tag's lines now resolve to that character, and a later Scan proposed a speaking style for `鷺澤 有里栖` (an existing-character proposal). Reference now shows two proposals for one character (about 15 pairs: 192/612, 193/613, ...). Accepting the old one fails ("already held by 鷺澤 有里栖"), because it would create a second character. Some of the old ones were also flagged by the name check (`雪那` = Setsuna against `常坂 雪那` = Tokisaka Yukina), which is the same staleness seen from another side.

## What changes

A Scan pass, `merge_held_speakers`, in a new module `backend/app/translation/speaker_merge.py`, run in `run_prepare` after the batches and before the align pass, the name conflict pass and the judge (same condition: no failed limit, no Stop). It looks at every character proposal that is open (`pending` or `flagged`) with `payload["is_new"]` true whose key a character now holds (`character_keys`).

- When that character already has a speaking style (`personality_prompt`), or any character proposal already has the character's `name_jp` as its key (any status), the stale proposal is closed: status `declined`, note gains ` (Merged into <name_jp>: the speaker is that character now)`. Declined proposals are hidden from Reference.
- Otherwise it becomes that character's speaking-style proposal: key `name_jp`, a new payload with `is_new` false, no `name`, `held` filled from the character (`name_en`, `gender`, `notes`), style, line count and samples kept, status `pending` (a name-check flag no longer applies), note gains ` (Now the speaking style for <name_jp>)`.
- One `judged` log line per proposal changed, like the align pass.

## Never

- Never change a character, an accepted or rejected proposal, or a proposal whose key no character holds.
- No model call.

## Approaches

- **Close or re-key in the Scan (picked).** Automatic, no owner work, the same pattern as the align pass.
- Refuse at Accept with a clearer message. The duplicate stays on screen and the owner still has to reject it.
- Let Accept of a stale proposal write the style onto the holder. Hidden behaviour behind a "New speaker" label; rejected.

## Left to the builder

The tests (`backend/tests/translation/test_speaker_merge.py`), and whether the unique key on proposals forces the re-key to check for a clash first (it must not raise).
