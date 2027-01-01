# Wordings that only a glossary note allows

Date: 2027-01-01. Branch `feat/note-wordings`.

## Problem

Reference writes an entry's other allowed wordings into its note, as prose: "Nee-chan in address. Use 'big sister' for a plain noun." Every stage reads the note and writes "big sister", but the glossary check knows only the main wording and the listed ones, so it stops the line. Only Accept on a term audit lists wordings.

On 2027-01-01, 827 lines of all projects were stopped by the glossary check. 118 of them followed their entry's own note, and all 118 were right when read.

## Decision

- A last step of each Reference run asks the Reference runner to read the notes of the flexible entries, 20 to a call, and to list the other wordings each note allows, with a few words on when. Entries the Judge accepted in the same run are read too.
- The prompts of the Scan stay as they are. They are tested, and the entries that exist already need the step anyway.
- Code decides what is kept (`note_forms.py`). A wording must stand in the note as whole words. It is dropped when the note forbids it (from "never", "not", "drop" and the like to the end of that sentence or bracket), when it is a pronoun, when it holds a character's name, when the check accepts it already, when the note gives it for another Japanese word, or when a longer term with its own entry has it as its English. An entry still holds at most `FORM_CAP` wordings.
- What is kept becomes a listed wording with the origin `note`. The lines that hold the term are checked again.
- `GlossaryEntry.notes_read` keeps the note as it was last read. An unchanged note is not read again, so a wording the owner removed stays removed. A changed note is read again, and its wordings replace those the old note gave.
- A wording from the note is nobody's edit: Roll back still works, and Reference does not call the entry edited. When the owner changes its "when", it becomes the owner's.
- The step is optional. A call the Reference runner fails goes to the Fallback runner. When that fails too, it is logged, the run still ends well, and the next run asks again.

## Not done

- Reading the notes in code alone. Many notes name a wording without quotation marks, and code cannot tell those from the rest of the sentence.
- Accepting a line because the second look of Read-through kept it. That would also hide real mistakes.
- A change to which terms the Scan asks about. A kana form such as おにいちゃん beside にいちゃん was thought to be held back by a rule. It is not: it stood far down the list, and each Scan asks about 200 terms. The rule holds back only a form with a kanji (お兄さん beside 兄さん). That is on purpose, and it accounts for 27 of the 827 lines.
