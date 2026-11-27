# House style: narration tense check and the 先生 example (short design)

Date: 2026-11-27. Status: revised after a Codex review, for the owner's approval.

## Intent

The owner wants Tsumugi's English to read more like the official localizations of DOINAKA and DRACU-RIOT!, as one house style for every game. After a second opinion from Codex, the owner chose a small, concrete path:
- check whether Tsumugi's narration drifts in tense;
- fix the base guide's 先生 example, which caused a meaning error.

This is a meaning-error correction. It does not by itself make Tsumugi read more like official localizations.

## What the checks found

**Narration tense.**
- **The two official translations chose opposite tenses, each kept for the whole script.** DOINAKA is past (645 clearly past narration lines against 46 present, across the Steam script). DRACU-RIOT! is first-person present, with past for earlier events, the same rule as Tsumugi's base guide.
- **A targeted check found mostly justified past forms.** It covered the 51 narration lines in the DOINAKA sample (30 chunks) that contain a past form.
  - Most describe an earlier event, a habit, a recollection or a finished result.
  - After Codex's review, no line is a clear temporal slip. #2285 is hypothetical ("couldn't … even if she concluded"). #1662 and #1130 are defensible in context. #651 and #1961 could take the present perfect, but the simple past is not wrong.
  - The check did not look at present-tense lines that should be past, so it gives no error rate. It does not show a need to change the house tense.
  - Lines and labels are in `.superpowers/doinaka-bench/tense-audit.md` (git-ignored).

**先生.**
- **The base guide's own example caused #1613.** Under Honorifics it says: `Used as a plain noun about someone ("she's my 先輩", "the 先生 said"), translate naturally ("my senior", "the teacher").` Draft's saved note for #1613 reads: "Translated sensei as 'the teacher' per the style guide rule for third-person noun references."
- **Draft also had no way to know who 先生 is.**
  - The doctor's character record is keyed on the speaker tag せんせい, with no alias and no notes, so 先生 in a line does not bring it into the request.
  - #1613's Draft request held only Brother and Asumi, and no glossary.
- **Across doinaka, 先生 lines** (164) were rendered "doctor" 87 times, "Sensei" 75 times and "teacher" twice. The error is rare.

## Decision

- **Narration tense: no change.**
- **The 先生 example:** replace that one sentence with
  > `As a plain noun ("the 先生 said"), say who they are ("my senior", "the teacher", "the doctor"); if unclear, "Sensei".`
  - The sentence shows that the rendering depends on the person.
  - It falls back to "Sensei" when the context does not say who they are, which is what DOINAKA's official English does.
  - It leaves direct address unchanged: "Sensei" alone, and "-sensei" after a name.
- **Length:** the shipped guide goes from 6,498 to about 6,497 characters, inside the 6,500 limit (`BASE_GUIDE_CUT`) that Settings enforces when the guide is saved. Nothing else in the guide changes.

## Approaches considered

1. **Consistency check plus the 先生 fix (chosen).**
2. **A controlled read of present against past** on unfamiliar games: not now, since nothing suggests the owner prefers past.
3. **A scene-level editor pass for flow:** a separate project, later if at all.

**Rejected for tense:** counting Japanese endings per game, letting the Reference model choose, and switching the house tense to past.

**Rejected for 先生:**
- **An unconditional 先生 = doctor:** wrong for other games and other people in the same game.
- **Raising the guide limit:** the wording fits without it.

## Not in scope

- **Linking 先生 to the right character per game.** For example, Reference could give a character a kanji alias for its kana speaker tag, or record a role note. That is a Reference change of its own.
- **Repairing doinaka.** Its guide keeps the old sentence, and a Rescan won't replace it. Fixing it means:
  - replacing the sentence in its guide;
  - optionally giving the せんせい character the alias 先生;
  - re-running the two "teacher" lines.
  This is a separate, owner-approved step.
- **Other existing project guides and a custom base guide in Settings.** They keep their text. An exact-sentence replacement can be offered later, skipping any edited passage.

## Check

1. **Test:** the shipped guide fits `BASE_GUIDE_CUT`, and saving it through `PUT /api/settings/base-style-guide` succeeds. Reading the file alone would miss the 422.
2. **Paired Draft run:** frozen chunks, same runner and context, old guide against new, two runs each.
   - **Chunks:**
     - doinaka #1613's chunk;
     - one doinaka chunk where 先生 already reads "doctor" or "Sensei";
     - two chunks from a school-setting project where 先生 is a teacher.
   - **Pass:**
     - no teacher becomes a doctor or the reverse;
     - #1613 reads "the doctor" or "Sensei";
     - address rules unchanged ("Sensei", "Name-sensei").
   - This is a bounded regression check, not evidence of better prose.
3. **Scan, if the Windows box is reachable:** one empty-guide Scan on a scratch project. Confirm the new sentence survives into the saved guide (doinaka's Scan kept the base sentence word for word).
