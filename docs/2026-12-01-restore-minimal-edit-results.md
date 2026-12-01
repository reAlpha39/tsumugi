# Re-review: minimal fix instead of restore. Results (2026-12-01)

Protocol: `docs/2026-12-01-restore-minimal-edit-protocol.md`, frozen before any call, with one recorded ruling: the second assessor dropped #2664 and #2672. Records, patches, labels and hashes are in `.superpowers/restore-edit/` (git-ignored). No product change.

**Run:** 159 calls on `vertex-gemini-3.8-flash`, all answered (8 minutes).
- After the frozen patch rules: 122 edited, 24 kept, 13 failed.
- Every failure was a patch covering more than 60% of the line; the line stayed as Fluency wrote it.

## Result: fails Bar 2, so no change

| Bar | Result |
|---|---|
| 1. Safety: at least 54 of 60 S outcomes repaired | **pass, 56 of 60.** 7 of 8 lines repaired in every run. #501's added "Maybe I could have" stayed in 4 of 6: kept twice, and two patches too large. |
| 2a. Lost nuance: at least 8 of 9 | **pass, 8 of 9.** #1415 kept once without "Please". |
| 2b. Fluency better: at least 6 of 9 keep Fluency's correct meaning | **fail, 5 of 9** (4 if "them" is not counted). See below. |
| 3. Codex side by side, 4. owner's read, 5. QC | **not run.** Bar 2 already decides "no change", so the owner's time and Codex sessions were not spent. |

**The failure:** the fix follows a wrong note.
- **#2018:** the note says 寮長 is the "headmaster". In all 3 runs the fix changed Fluency's correct "dorm leader" back to "headmaster".
- **#1068:** the note objects to "her". One run wrote "Was that when I bit back?" (wrong), one wrote "them" (no error, but less specific), and one kept "her".
- **#184:** Fluency's correct "closet pervert wimp" survived only because all 3 patches broke the 60% rule.

**On the 25 lines where the note was unnecessary:**
- In run 1 the fix edited 15 of 25 lines, kept 7, and 3 patches failed.
- The edits were small (median 6% of words changed), and 4 lines ended up identical to the restored English.
- So the fix also usually acts on a false alarm, but lightly.

## What this says

- **Separating the catch from the repair works when the note is right.** All the real losses but one were repaired with small edits (56 of 60).
- **It fails when the note is wrong.** The jp_span and coverage steps did not stop Flash from acting on a confident wrong note. That is the sycophancy risk the outside research named, and 28 of these 33 live notes were unnecessary or wrong.
- **A safe version would need a better note, not a better fixer:** for example, a note checked against the Japanese before any fix. That would be a detector change, the kind that failed three times before.
- Re-review keeps restoring.
