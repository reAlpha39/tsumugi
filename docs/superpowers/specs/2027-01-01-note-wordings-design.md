# Wordings that only a glossary note allows

Date: 2027-01-01. Branch `feat/note-wordings`.

## Problem

Reference writes an entry's other allowed wordings into its note, as prose: "Nee-chan in address. Use 'big sister' for a plain noun." Every stage reads the note and writes "big sister", but the glossary check knows only the main wording and the listed ones, so it stops the line. Only Accept on a term audit lists wordings.

On 2027-01-01, 827 lines of all projects were stopped by the glossary check. Read by hand, the notes allow the wording of 118 of them; the wordings the model listed in the test cover 120. All of these lines were read, and all were right.

## Decision

- A last step of each Reference run asks the Reference runner to read the notes of the flexible entries, 20 to a call, and to list the other wordings each note allows, with a few words on when. Entries the Judge accepted in the same run are read too.
- The prompts of the Scan stay as they are. They are tested, and the entries that exist already need the step anyway.
- Code decides what is kept (`note_forms.py`). A wording must stand in the note as whole words. It is dropped when the note forbids it, when it is a pronoun, when it holds a character's name, when the check accepts it already, when the note gives it for another Japanese word, or when a longer term with its own entry has it as its English. An entry still holds at most `FORM_CAP` wordings.
- A ban ("never", "not", "cannot", "drop", "avoid", "instead of", "prefer X over" and the like) covers the wordings after it up to the end of the sentence. An aside in brackets and the full stop of "Mr." or "e.g." do not end it, and neither does a semicolon before a quoted wording. An open bracket, or a semicolon before anything else, does. A ban right after the wording counts too ("'X' is wrong here", "'X' should be avoided").
- A leading article or possessive ("a guest", "my guest") is cut from what is kept, because the check looks for the whole wording and would stop "what guest". It stays in a title ("my lady", "Your Highness"). It also stays when the note forbids the bare word or a longer wording that holds it, holds it with a suffix ("guest-san"), gives it for another term, or quotes it alone and the model did not list it: code misses some bans, and then the model's silence counts.
- What is kept becomes a listed wording with the origin `note`. The lines that hold the term are checked again.
- `GlossaryEntry.notes_read` keeps the note as it was last read. An unchanged note is not read again, so a wording the owner removed stays removed. A changed note is read again, and its wordings replace those the old note gave. When the owner empties a note, its wordings go at once.
- A wording from the note is nobody's edit: Roll back still works, and Reference does not call the entry edited. When the owner changes its "when", it becomes the owner's.
- The step is optional. A call the Reference runner fails goes to the Fallback runner. A reply that holds nothing counts as a failure. When both fail, the notes of that call are asked about one at a time, so one refused note does not keep the others from being read. A note that fails alone is logged and left for the next run, and three of those in a row end the step. The newest notes come first, so that notes refused in every run do not stand before a new one. The run itself still ends well.

## Not done

- Reading the notes in code alone. Many notes name a wording without quotation marks, and code cannot tell those from the rest of the sentence.
- Accepting a line because the second look of Read-through kept it. That would also hide real mistakes.
- A change to which terms the Scan asks about. A kana form such as おにいちゃん beside にいちゃん was thought to be held back by a rule. It is not: it stood far down the list, and each Scan asks about 200 terms. The rule holds back only a form with a kanji (お兄さん beside 兄さん). That is on purpose, and it accounts for 27 of the 827 lines.
