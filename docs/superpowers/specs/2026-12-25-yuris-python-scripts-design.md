# Yu-ris scripts read and written in our own Python

Date: 2026-12-25. Status: reviewed by Opus and approved by the owner the same day, with decision D as recommended.
The in-game test passed on 2026-12-25 (see "Checked in the games"); what it changed is written into the decisions.

## Problem

VNTextPatch damages lines we never translated. It rewrites every text of a script, so one translated line is enough to
damage the others in the same script. Measured on the Windows box on 2026-12-25, on copies: each script with text was
written with nothing changed, the way our export does it, and compared through a reader that is not VNTextPatch.

| What changes | amanee | galpapa |
|---|---|---|
| Scripts damaged | 13 of 80 | 49 of 406 |
| `『』` becomes `「」` | 43 lines | 62 lines |
| The outer `「」` is lost, because the text inside starts with `「` or `『` | 3 lines | 88 lines |
| A game variable (the heroine's name) moves to the end of the line | none | 450 lines |
| A line break between two variables is lost | none | 1 line |
| A Windows path loses its backslashes | 1 string | 1 string |

The four scripts we knew about are part of the 13. The `『』` lines were missed before because VNTextPatch's own reader
cannot tell the two kinds of quote apart.

Two more faults come from reading the code and the game's scripts. Neither has been seen in a game:

- **English names would break the name box.** The game finds the speaker by comparing the start of the line with a
  registered name plus an opening mark, such as `【脩平】「`. Our export writes `Shuhei「`, which matches nothing.
- **In 993 galpapa strings the "name" also holds a voice code** (`KOH_strt_010000000100_00【こはる】`). An English name
  would overwrite the code. The import also takes each of the 993 as a separate speaker.

No patch is installed in either game. galpapa has no translated line, and amanee has 21, all system messages.

## Goal

Import and Build of a Yu-ris game no longer call VNTextPatch. The entries, their hashes and every translation stay as
they are. A build changes only what we translated, and checks each script against its source before it finishes.

## What was proven, and what was not

- **Reading.** A throwaway reader gives the stored entries for all 32,914 lines of both games in under a second. It also
  agrees with VNTextPatch on 160,258 entries from eight other Yu-ris archives on the box. It differs on three UTF-8
  games, which both read as garbage, and on two English patches, only in how a broken byte pair is shown.
- **The "unreadable" scripts are readable.** In amanee `yst00193.ybn` and galpapa `yst00171.ybn` no command holds a
  value, so there is no text. Nothing is missing from the projects.
- **Writing.** Rebuilding each script with nothing changed gives the source back byte for byte, 745 of 745. Given each
  line's own Japanese, the writer shows the same bytes for all 32,846 lines it can write; the other 68 are decision D. With test text in every second line of all 486 scripts, VNTextPatch read back exactly
  what was meant, and all 12,017 jumps in them still follow the rule in decision F.
- **In the games.** See the next section.

## Checked in the games

On 2026-12-25, in copies of both games in a temp folder on the Windows box, with a test patch from the throwaway writer.
The game's own AUTO mode turned the pages, because the owner was using the machine.

| Checked | Result |
|---|---|
| amanee: story lines, breaks, `『』`, `「」` and `（）` lines, quotes inside quotes, signs | right |
| amanee: English names in the name box, also on lines left in Japanese | right |
| amanee: a save from before the patch | loads, and goes on in the changed script |
| galpapa: lines with emptied pieces, lines whose speaker is the variable, a three-row line, a choice | right |
| galpapa: the variable inside a sentence, dropped (decision D) | right, after the fix below |
| galpapa: the backlog | English names and text |

What it changed or added:

- **An expression takes an expression.** 10 of the 68 lines of decision D start with the variable. The test script put
  plain English into that first piece, and the game stopped with "不正な識別子を検出しました". The same scene with no
  text changed played on. So the English goes into the first piece that holds plain text, and F checks it.
- **A break inside a string is `EF F0`.** `\n` draws only a blank.
- **amanee shows two rows of text, not three.** Rows 3 to 5 of a test line never appeared. A row holds 74 letters in
  both games, 72 after an opening mark, and the game cuts a longer row in the middle of a word. galpapa shows three
  rows, and its backlog cuts at 61 letters. Both projects are set to 60 x 3, so amanee needs 60 x 2.
- **English choices sit left of the middle,** because the game centres them as if each letter were full width. They fit
  up to about 70 letters. Full-width spaces in front move the text, but cut a long choice, so nothing is added.
- galpapa's phone messages are pictures and stay Japanese.

Not checked: a voice-code string in its own scene (only the break, through the same print command), and the system
dialogs with the new writer (their texts are written like the choices and the names, which were checked).

## Decisions

### A. One module reads and writes: `engines/yuris/script.py`

- One walk gives both the entries and the places their text is stored, so the two cannot drift apart.
- Entries equal today's JSON, in the same order.
- A script whose commands hold no values gives no entries, before any command name is looked up (its commands cannot be
  decoded without a key). It is no longer called unreadable.
- It replaces `ystb.py`; `tests/fakes.py` moves to it.
- A script that is not a valid `.ybn` is still reported by name and never ends the job.

### B. The writer rebuilds the script

- Values are joined again in their own order, and every pointer is worked out again. Commands, line numbers and the
  value of every untranslated text stay the same bytes.
- This differs from BGI, where new text goes at the end of the file. Here the script's key is read from the first
  pointer, which works only while the first value stays first. galpapa `yst00065` starts with a translated text, and
  the append version made it unreadable.
- Before writing, a rebuild with nothing changed must equal the source. If not, the build is refused with the script's
  name. This held for 6,235 of 6,277 scripts in 23 archives; 41 of the 42 others belong to one English release.
- A line stored in several pieces gets its whole text in the first piece, and the others are left empty, as today.

### C. Only the sentence is replaced

- **The start and end of a line come from the source as bytes:** the name tag, the outer `「」`, `『』` or `（）`, a voice
  code, and a variable that is the speaker's name. With B, this fixes every row of the table above.
- A translation can repeat the outer `（）` (or `()`) or the voice code, or wrap the whole sentence of a `「」` or `『』`
  line in one pair of straight quotes. Those are not written twice.
- In two galpapa choices the "name" is ordinary text (`よちよちよち（…）`). It stays in Japanese in front of the English,
  and the build log lists such lines. (Changed after the final review: this spec had it replaced together with the
  sentence, but nobody ever sees that start, so replacing it deleted text from the game.)
- A stored `[[` is written as `[`.
- **English names go into the game's own name list.** Each `es.CHAR.NAME` call has a name to look for and a name to
  show. We write only the second one and keep its brackets: `【Shuhei】`. The backlog uses the same name. Several other
  games on the box already ship a shown name that differs from the first one, such as `【あさみ】` and `あさみ`.
- The English comes from Reference: the tag is looked up as it stands (`【脩平】`), then without brackets (`脩平`). The
  imported lines of the name list stay in the project, but their translations are not used.
- The script with the name list is written whenever one of its names has English, even if none of its lines is
  translated. Names alone are no patch, as with TyranoScript.
- `reads_speaker_names` becomes true, so a renamed character marks the patch `Out of date`. So does an import that
  changes the script with the name list.
- A name goes through the same letter swap as a line (`ū` becomes `u`). One that still cannot be stored in Shift-JIS
  refuses the build and is named.
- The first name is never written, because that would break the speaker's tag everywhere. A shown name that is a
  variable or a file name, or holds no Japanese, is not written either, and is listed as left in Japanese.
- **Some imported strings are settings of the game and must not be written.** amanee keeps its ruby marks `《`, `｜` and
  `》` in three of them; if one changes, the next line with ruby shows an error and the game closes. Others are an image
  path, the font name, and galpapa's `"ユイ"` and `"唯依菜"`, which set the speaker variable. The rule: outside story text,
  choices and the name list, a string is written only if it holds kana or kanji, and is neither a font name, a file
  name nor a listed name without its brackets. In the two games this leaves out exactly these settings (8 and 7 strings).
  None of the texts it lets through is compared inside another expression or used as a label (0 of 47 in amanee, 0 of
  1,745 in galpapa).
- The build log lists every name left in Japanese and every translated string left out this way.

**Voice codes.** 1,249 galpapa strings start with a code such as `XXX_xxxx_000000000000_15`: 21 characters for the voice
file, `_`, then the length of the first row. In 253 of them the length is not `00`, and the game breaks the line after
that many characters, which would cut English in the middle of a word. When such a line is translated, the voice file
stays, the length is written as `00`, and each row break is `EF F0`. The code is taken off before the text is wrapped,
so it does not count towards the row.

**Breaks in other strings.** Choices, system messages and other strings hold no line break in either game, and `\n`
draws only a blank. When such a translation was wrapped, its rows are joined with a space.

### D. A variable inside a sentence (68 lines in galpapa)

These lines read like `<name>は席に着いた`, and the import already shows them without the name. The variable has to stay
Japanese for the name tags to work, so keeping it would put 唯依菜 in the middle of an English sentence.

The English replaces the whole sentence, the variable included, and the build log lists the lines (owner,
2026-12-25). It goes into the first piece that holds plain text, and every other piece is left empty. Existing lines
still match. The cost is that the model does not know a name was there.

An entry that holds only spaces or line breaks is never written. One of the 68 (`yst00162`) is two
variables with a break between them. Draft accepts such a blank line by itself, and writing it would erase both.

### E. Speakers without the voice code

The import takes only `【こはる】` as the speaker of a line that starts with a voice code. The entry and its hash do not
change, and an Import already refreshes the speaker of the lines it keeps. galpapa needs one more Import for this,
before its first run; otherwise naming would create 993 characters.

The 392 lines whose speaker is the variable are imported with the empty tag `【】`. That tag is never sent to naming. The
owner adds it as an alias of 唯依菜 before the first run. The two lines whose "name" is ordinary text get no speaker.

### F. Every build checks its own output

After writing, each script is read back, and the build is refused with the script's name unless:

- each changed value holds the intended bytes;
- each changed expression is empty or one whole string constant;
- every other value, every command, attribute and line number equals the source;
- each jump follows the source's own rule: its offset is the value position of the command it names, of the jump itself,
  or 0, whichever it was in the source. This is worked out from the written script, not from the writer's own map.

Before writing, the entries read from `source/<name>.ybn` must equal its stored JSON. If not, the build is refused as
stale, and the Patch page offers Extract again.

### G. What stays

- Files in `dump/` and `source/`, the JSON beside each script, the archive reader and writer, Install and Uninstall.
  No project needs a new extraction.
- `_inside`, `_copy_in_place`, `_sha256`, `_is_ours`, `_folder_files` and `_hash` in
  `yuris/adapter.py`, and `_copy_tree` in `yuris_extract.py`. AdvHD, Artemis, Siglus and others import them.
  (`_nowrap_settings` was on this list until AdvHD stopped using it the same day; only one test needs it now.)
- The bundled VNTextPatch. Artemis still uses it.

The extraction job no longer requires VNTextPatch, and its messages and the import panel stop naming it.

## Not in this part

- AdvHD and Artemis.
- Yu-ris games whose scripts are UTF-8 (three archives on the box). They are garbled today and stay so.
- Broken ruby marks in a translation. The game's code shows an error and can close when the marks do not pair up
  (`《｜》` in amanee, `≪／≫` in galpapa). 66 amanee story lines use them. Today's build does not check this either.
- English quotes: a spoken line keeps the game's `「」`, because the game needs the opening mark to find the name.

## Order of work

1. **In-game test first, before product code** (done, see "Checked in the games"), with a small test patch made by the throwaway writer. It runs in a copy
   of each game in a temp folder on the Windows box, so the real game folders are not touched. If one fails, this spec
   changes.
   - amanee: a line with a break, a line that fills the text box, a `『』` line, a `（）` line, an English name, and the
     21 saved system messages. `yst00075` has 23 jumps after its messages, so it also tests moved jumps.
   - galpapa: a line whose other pieces are emptied, a line whose speaker is a variable, a variable inside a sentence, a
     choice, a line that fills the text box, and voice-code strings of three rows with each way to write a break.
2. Tests, then the module, then export and import, then the texts and docs.
3. **Gate on Windows, on copies.** Old and new code must give the same JSON for every script of both archives. The new
   build must hold the intended text in every changed value, read with the independent parser from the check, and in
   `extractlocal` for typed story lines. `extractlocal` skips a string with no wide character, so it cannot see amanee's
   21 translated system messages. Any other difference stops the switch.
4. **Field check on `amanee`, in the real game folder with the owner's OK:** Build, Install, a story scene, the
   name box, the backlog, a system dialog, a save from before the patch, then Uninstall. amanee has no choice in its
   story.

## Tests

- Small scripts made by the test helpers, covering each row of the table: `『』`, a nested quote, a variable as the
  speaker, a path with backslashes. Also a voice code with and without a length, a name list,
  a setting that must stay, a jump after longer text, a first value that is translated, a blank
  entry between two variables, a script with no values, and nothing translated giving the same file back.
- Refusals: a file that is not a script, values that are not in order, a stale JSON, a read-back that differs.
- `fake_yuris_vntextpatch.py` goes. Tests of the shared helpers stay.

## Docs to change with it

`docs/known-limits.md` (the VNTextPatch round trip, the re-wrap and the unreadable script), `tools/README.md`,
`AGENTS.md`, and `YURIS_INTRO` in `GetScriptsPanel.tsx`.

## Review

Reviewed by an Opus agent on 2026-12-25 against the code, VNTextPatch's source, the game's own scripts and the copied
data. Verdict: approve with changes. Changed after it, each point checked again first: settings that must not be
translated, the row length inside a voice code, letters Shift-JIS cannot store in a name, doubled quotes, an independent
check for jumps, the empty speaker tag, and the in-game test (choices are tested in galpapa, because amanee has none in
its story). It found the other decisions sound, and nothing beyond what the goal needs.
