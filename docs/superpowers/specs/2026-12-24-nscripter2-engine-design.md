# NScripter2 as a ninth engine

**Date:** 2026-12-24
**Status:** approved by the owner, 2026-12-24. Both parts built and field-checked the same day, Part 2 on Byoutou 2 only.
**Test games** (all on the owner's Windows box):

| Name here | Folder | Scripts | Game exe |
|---|---|---|---|
| Gakuen | `E:\Sharing\zettyou_pack\絶頂学園v1.02` | loose files, no archive | `zg.exe` |
| Koujou | `E:\Sharing\zettyou_pack\絶頂工場v1.1\data` | `00.ns2`, newer copies in `01.ns2` | `zettyou.exe` |
| Byoutou | `E:\Sharing\zettyou_pack\絶頂病棟1.1\program files\SUMISUMIDOU\BYOUTOU` | `02.ns2` | `byoutou.exe` |
| Byoutou 2 | `E:\Sharing\zettyou_pack\絶頂病棟2` | `00.ns2` | `byoutou2.exe` |
| NDNL 2 | `E:\vmware\ttt\ndnl2` | `00.ns2`, newer copies in `01.ns2` | `ndnl2.exe` |

Byoutou 2 is the main field-check game: every in-game test so far ran on a copy of it. Gakuen is the second, because
its scripts are loose files that the patch must replace.

## Intent and why

The owner chose NScripter as the next engine on 2026-12-24. All of the owner's games of that family are NScripter2,
whose scripts and text layout are plain text, so a patch needs no tool of anyone else's. Five games are readable.

Three test patches for Byoutou 2 were built and played by the owner on 2026-12-24. The results are under "Checked in
the game".

## Measured on the test games

"Measured" means read from the owner's files on 2026-12-24. The probe is in `.superpowers/nscr2-probe/` (git-ignored):
`build_test3.py` writes the last test patch, `patch_all.py` applies one set of edits to all five games' `system.lua`,
and `sim3.lua` runs a `system.lua` with stand-ins for the engine. They are a reference, not code to copy in.

### The archive (`.ns2`)

- A uint32 (little-endian) header size, counting its own four bytes. Then one entry per file: the name in double
  quotes (cp932, `\` between folders) and a uint32 size. The byte `e` ends the table. Payloads follow in table order.
- There is no compression and no key. The sizes add up to the file size in every archive except two of `ndnl`, whose
  bytes look encrypted.
- Koujou's and NDNL 2's `01.ns2` hold newer copies of scripts that `00.ns2` also has, and in Byoutou 2 an added
  `01.ns2` beat `00.ns2`. The higher number wins.

### The scripts

- `root.lua` loads `system.lua`, then every `00.txt` to `99.txt` it finds. `system.lua` is the engine's text layout,
  written in Lua. Both are UTF-8 with CRLF.
- The `.txt` scripts are cp932 with CRLF. `basic.utf8_flag` in `root.lua` would make them UTF-8; it is 0 or absent in
  all five games.
- One physical line is one message or one command:

| Line | Meaning |
|---|---|
| `[鮎/10000]「お姉ちゃん……」` | speech: speaker, voice file, text |
| `[音声]「……」` | speech with no voice |
| starts with a non-ASCII character | narration; Byoutou 2 indents almost all of it with one full-width space |
| `select "text",@label,"text",@label` | a choice |
| `@name` | a label |
| starts with `;` or `//` | a comment |
| anything else in ASCII | a command |

| | Gakuen | Koujou | Byoutou | Byoutou 2 | NDNL 2 |
|---|---|---|---|---|---|
| Messages | 1,537 | 2,440 | 2,798 | 2,437 | 4,656 |
| `select` lines, two answers each | 0 | 1 | 0 | 0 | 3 |
| Scenes with text (label to label) | 12 | 21 | 30 | 19 | 30 |
| Text box, full-width cells by rows | 30 x 5 | 28 x 5 | 30 x 5 | 30 x 5 | 25 x 6 |

- The story is in one to three `.txt` files per game. NDNL 2's `03.txt` alone holds all 4,656 messages.
- Codes in message text: ruby `{膣中/なか}` in all five games. No message holds a `\`, `《` or `》`.
- `〓` stands for a heart: `root.lua` turns it into `❤` in Gakuen (14 lines), Byoutou (171) and Byoutou 2 (0 lines).
  Koujou and NDNL 2 have neither the rule nor the character.
- The box size is in `00.txt`, in the `spputtext "window:text",…{…,w=30,h=5}` command.

### How the game draws text

- Every character moves the pen by one full cell, letters too, so English gets 30 letters a row, spread wide.
- `\n` in a message is a row break, and `\p` waits for a click. `basic.textautopauseflag` adds a `\p` to each message,
  unless it ends in `_`. Any other code after a `\` is an error.
- **Text that does not fit stops the game** with an error box: one row too many in the message box, or a letter
  outside the picture that the text is drawn on. A speaker name so long that it wraps in the backlog also counts as a
  row.
- A row that is filled exactly makes the engine break it by itself, and a `\n` after it then leaves a blank row. So a
  row holds one half-width cell less than the box: 59 letters in a box of 30.
- The backlog draws the name on a row of its own, so it needs one row more than the message box. In Gakuen, Byoutou
  and Byoutou 2 its picture is one row too low for that, and a five-row spoken line stops the game.
- One set of edits, described under Part 2, fits `system.lua` in all five games, although Koujou's is an older version
  with other variable names. In a simulation that runs each game's edited file:
  - the message box of every Japanese line stays as it was, except for six lines in Byoutou and NDNL 2 that hold
    half-width characters;
  - 1,500 random English messages per game, up to a full box, came out row for row as they were wrapped, and none
    stopped the game in the message box or the backlog.
- Every game draws its story in one text window, and its size is written as plain numbers in `00.txt`.

## Goals

1. New project recognises an NScripter2 game, and Import raw scripts reads every message and choice, with nothing
   extracted by hand and the game folder unchanged.
2. Build and Install put the English in the game as loose files.
3. Uninstall leaves the game as it was.
4. No translated line can stop the game.

## Non-goals

- Old NScripter games (`nscript.dat`), which are not recognised, and encrypted `.ns2` archives and scripts in UTF-8,
  where the import names the reason.
- Text in images, the window title, the save, load and settings screens, and the yes/no boxes.
- Changing the font, the text size or the size of the text box.

## Anti-goals

- Never write over a file the game shipped without a backup beside it.
- Never import our own English back as the source.
- Never add or remove a line in a script: a save stores its place in the script as numbers.
- Never ship a damaged script silently: Build reads back what it wrote.

## Constraints

- The repo's rules apply: a re-import never loses a translation, export changes only translated lines, and a line a
  person reviewed is never overwritten.
- No new dependency and no new bundled tool.
- Tests use small scripts, archives and `system.lua` excerpts written for the test. No game file or script text goes
  into the repo.

## Approaches considered

How the patch gets into the game:

1. **Loose files (the owner's choice, 2026-12-24).** The changed scripts and `system.lua` go beside the exe, where the
   game reads them before its archives. In the four games with archives, no original file is touched. BGI and Artemis
   already install this way. Gakuen's own loose files are replaced and backed up.
2. **One added `NN.ns2`.** It worked in the first test. It cannot work for Gakuen, where the loose files win, and it
   needs code that writes archives.
3. **Rewriting the game's archive.** It changes an original of up to 200 MB and needs a backup of it, with no
   advantage.

How English letters get normal spacing: by editing `system.lua`, so a letter takes half a cell. The English release of
`ndnl3` narrowed the font in `00.txt` instead, which would also squeeze every line that is still Japanese.

## The parts

The work is two plans. Part 1 ends with lines imported and translatable; Part 2 adds Build and Install.

The closest engine in the code is CatSystem2: it also reads archives in-process, imports as a streamed job and keeps
an import record. Install follows `loose_install.py`, and `archive_swap.py` for a file that is replaced.

### Part 1: detection and import

**Adapter (`app/engines/nscripter2/`).** Engine name `nscripter2`, shown as "NScripter2". `writes_cp932`, `plain_text`
and `wraps_text` are all true. Rows are joined with the two characters `\n`, so the engine needs a wrap of its own:
the plain-text wrap that exists joins them with a real line break. It goes in `ADAPTERS` before AdvHD.

**Detection.** The folder root holds a `NN.ns2` (two digits, any letter case), or a loose `root.lua` and `system.lua`.
An unreadable archive does not stop detection; the import reports it, so the owner sees the real reason.

**Which files.** For `root.lua`, `system.lua` and each `NN.txt`: the loose file if there is one, otherwise the copy in
the highest-numbered archive that has it. The patch never counts as the game's:

- A loose file that this project installed, with its hash still ours, is skipped. If it replaced a file of the game,
  its backup is read instead. If this project installed it and its hash is neither ours nor the original's, the import
  stops and names the file: an edited English script must not be read as Japanese.
- The `system.lua` we install starts with a fixed marker comment. If the folder holds a loose `system.lua` with that
  marker that this project has no record of (a deleted project's, a second project's), the import stops and says:
  "this game folder holds a Tsumugi patch that this project did not install; uninstall it in that project first, or
  delete the loose files it added and restore any `.tsumugi-orig` file".

**The import fails with a reason** when an archive's table cannot be read (it may be encrypted), when there is no
`system.lua`, when `utf8_flag` is 1, and when no script holds any text. One script that is not valid cp932 is reported
in `unreadable`, as in the other engines, and the rest are imported.

**One file per scene.** Each stretch from one label to the next that holds text becomes one file in the project, named
`<script>_<label>`, such as `02_scene01`; text before the first label is `02_top`. Without this a whole game would be
one file, and nobody could run, search or spot-check a single scene. Labels are unique within each script in all five
games. Two names that differ only in case count as the same, because a re-import matches files that way; the second
gets a number.

**Lines.** One line per message and one per answer of a `select`, in script order. The ordinal is that order within
the scene.

- A message is `dialogue` with a speaker and `narration` without. An answer is a `choice`.
- The speaker is the part of the tag before `/`. The voice name is not shown and never changes.
- The hash covers the whole tag and the raw text, so Build can tell that a script changed.

**What the pipeline sees** in `source_raw`:

| In the script | In the source text |
|---|---|
| one full-width space at the start, spaces at the end | nothing, unless the whole message is spaces (three in Byoutou 2), which stays as it is |
| `{base/reading}` | `base《reading》`, as in the other engines |
| `〓` in a game whose `root.lua` makes it a heart | `♥` |
| `[` | `[[`, as in the other engines |
| a `\` code, `《`, `》` or an unfinished `{` | the line is left out, stays Japanese, and is named with its reason in the import log |

**The import record** in `source/` holds what Build and Install need, so Build never reads the game folder: each
script with text and `system.lua` as the game has them, where each came from (loose or archive), the box from
`00.txt`, and the name and size of every archive and the hash of every loose file read.

**The job.** The route, live log, Stop and "Import raw scripts" button work as CatSystem2's do. The streaming hooks in
`_import` name their adapters and must cover this one.

**The text box.** A new project starts with the game's own box: `w` x 2 - 1 characters by `h` rows, so 59 x 5 for
Byoutou 2, 55 x 5 for Koujou and 49 x 6 for NDNL 2. If `00.txt` does not say, it starts at 49 x 5, the smallest
measured, and the import log warns that Build will refuse. Starting values are fixed per engine today, so this needs a
small hook that asks the adapter.

**The rest of the app.** The engine name, label, intro text and Import wording in the places that already name
CatSystem2, the README's engine table (import only until Part 2), and the limits below in `docs/known-limits.md`. The
Text box page has no Parser card for this engine.

### Part 2: text checks, build and install

**Counting in cells.** For this engine an ASCII character is one cell and any other character two, because that is how
the game draws them. QC, the wrap at Build, and the Scripts preview all count this way, and all three count the text
as it is written to the script, after the replacements below. A `&` is therefore two cells everywhere, and a line that
passes QC also passes Build. A literal `[` is stored as `[[` and counts once, and text in brackets such as `[note]`
counts in full. The shared wrap treats `[note]` as a tag with no width, so it cannot be used here as it is. The other
engines keep their count.

**Overflow is an error here.** `BOX_OVERFLOW` has the severity `error` for this engine instead of `warning`, and it
also covers a single word wider than a row. An error line already goes to Auto-fix and Triage, ships as the original
Japanese, and is named on the Patch page (the first 20 of them), so nothing new is needed there.

**Hearts.** `♥`, `❤` and `♡` in a translation do not count as an encoding error for this engine, and Build writes them
as `〓`, dropping the invisible U+FE0F that models often put after a heart. In an answer of a choice they are left out,
because only message text is sure to be turned back into a heart.

**Text to script.** For each translated message, on the same physical line:

1. Drop any `《…》`. Write `&`, `{`, `}` and `\` in their full-width forms (`＆ ｛ ｝ ＼`), and a `_` at the very end as
   `＿`. The game draws nothing for `&`, and the others are codes.
2. Wrap the result at the project's box, with `\n` between rows.
3. Speech keeps its tag and voice. Only the speaker name changes, to the character's English name on the exported
   message, as in BGI; with none it stays Japanese. In a name, `/`, `[`, `]`, `\` and `&` are written full-width, and
   `"` as `”`, because Shift-JIS cannot store `＂`.
4. Narration that starts with an ASCII character gets one full-width space in front, or the game would read the line
   as a command. The edited `system.lua` drops that space again.

An answer keeps its label. `"` is written as `”`; `\`, `&`, `;` and `/` full-width, since a `;` or `//` may start a
comment on a command line; and a line break as a space.

A translation with nothing but spaces leaves the line as it is.

**The last check on the box.** The project box is a setting, and a wrong one would stop the game. So Build also
measures every written message against the box that the game's own `00.txt` declares, and refuses with the lines
listed and the right box size in the message, the way it does for text that Shift-JIS cannot store. A speaker name
must fit one row of the backlog with its two brackets: 55 cells at a width of 30, 45 in NDNL 2. A longer one is
refused the same way. If `00.txt` does not declare a box, Build refuses and says so, because nothing else can show
that a line is safe.

**The edits to `system.lua`:**

1. An ASCII character takes half a cell, drawn with a font of half the width. This covers messages, the backlog,
   speaker names and choices. Fonts that are already narrow, such as the save screen's, are left alone.
2. The engine's own row-break rule measures with the same widths.
3. A full-width space followed by an ASCII character at the start of a message is dropped.
4. `〓` in a message becomes `❤`, which three of the games already do in `root.lua`.
5. When the backlog's picture is too low for the rows its command allows, the rows are drawn closer together so all of
   them fit.

Each edit must match exactly once. If one does not, Build refuses with "this game's system.lua is a version Tsumugi
does not know". Nothing else in the file changes, apart from the marker comment.

**The patch** is a folder of loose files: every `NN.txt` with a translated line, and `system.lua`. Build reads each
script back: it must have the same number of lines, each line it did not translate must be byte for byte the same, and
each translated line must parse to the same kind, voice and label with the expected text. Any difference fails the
Build and leaves no patch.

**Install** checks everything before it writes anything:

- An archive or loose file that has changed since the import is refused with "the game's files changed; import the
  game again, then build". Otherwise our loose copy would hide the newer script. The import record is part of what
  marks a patch out of date, as for CatSystem2.
- A target that does not exist is added. A target that is the game's own, with the hash from the import, is backed up
  as `<name>.tsumugi-orig` and replaced. A target that is ours is replaced. Any other file is refused.
- A script that the last install wrote and this patch no longer holds is removed, or its backup restored.
- A copy that fails puts back what this run changed.

**Uninstall** checks every file before it changes any. An added file is deleted while it is still ours, and one that
is already gone is fine. A replaced file is restored from its backup while it is still ours, and its backup is removed
if the original is already back. If any file is something else, Uninstall names it, refuses and changes nothing. The
scripts only work together with our `system.lua`: an English script left behind without it would overflow the box and
stop the game.

### Limits to record

- QC does not check the width of a choice. The bar it is drawn on differs by game.
- A speaker name longer than the name tab runs over the window's edge.
- The letter spacing applies to every font with square letters, so digits and letters on Koujou's extra screen
  (`11.txt`, fonts `m2disp` and `m2hint`) also move closer together.
- In Gakuen, Byoutou and Byoutou 2 all rows in the backlog sit slightly closer together, Japanese ones too.
- Six Japanese lines in Byoutou and NDNL 2 hold half-width characters, which now take half a cell. Some of their rows
  break one character later.
- In the simulation, one Japanese line of Byoutou 2 with ruby stops the unpatched game when the backlog shows it. The
  patch does not fix that line while it is untranslated.
- Scripts lists scenes by name, not in story order, so Koujou's `02_epilogue` comes before
  `02_prologue`. The pipeline takes them in the same order.
- A line that is already approved and becomes too long, for example after the box is made smaller, ships as Japanese
  and shows only on the Patch page, not in Triage. That is how every QC error on an approved line behaves today.
- A save made before the patch was installed is untested.

## Checked in the game

Run by the owner on 2026-12-24, on a copy of Byoutou 2 (`E:\tl_project\nscr2-check\byoutou2`).

| Check | Result |
|---|---|
| Loose `system.lua`, `00.txt` and `02.txt` with no added archive | the game reads them; letters have normal spacing |
| A loose script against a different copy in `01.ns2` | the loose one is shown |
| `\n`, and five rows of 59 letters | each row whole, no blank row |
| Narration that starts with a letter or a digit | shown, with no indent |
| Letters drawn with the normal font at half spacing | a quarter cell too far right, so they touch `…`, `――` and Japanese |
| The same with a font of half the width | nothing overlaps |
| `. , ! ? ' " - ( ) [ ] < > + % / : ; * @ # $ = ~ ^ \| _` and `//` in a message | shown |
| `&` | an empty cell; `＆` is shown |
| `〓` | a heart |
| An English name, one with a space, a Japanese name | shown, and the voices play |
| The backlog with a name and five rows | stopped the game; fits after edit 5 |
| A choice with `'`, `,`, `?`, `(` and `)` in it | shown, and the answer picked leads to its own line |
| Save, quit, start again, load | works |

Read by the owner in the finished build on 2026-12-24, in Byoutou 2: `｛ ｝ ＼ ＿`, and narration that starts with `[`.

Not checked in a game: the other four games, `”` and `／` in a name, `”`, `；` and `／` in an
answer, a heart in Koujou or NDNL 2, and a full-width space before `[`.

## Tests

- **Archive:** a small archive made in the test reads back the same; a truncated table, a size past the end of the
  file and random bytes are each refused with a reason; the higher number wins; a loose file beats both.
- **Script:** each kind of line in the table above; both tag forms; ruby; an unreadable line is left out and named;
  the scene names; an unchanged script writes back byte for byte; one changed line changes only itself.
- **Text:** each character rule; the leading space; cells with `…` and `♥`; an over-wide word; a line over the game's
  own box refuses the Build and is named; a row that is too long only when `[note]` is counted; a heart followed by
  U+FE0F.
- **`system.lua`:** the edits apply to both versions of the layout code, each exactly once, and an unknown version is
  refused. The excerpts are short and written for the test.
- **Install:** added, replaced and restored files; a foreign file is never overwritten or deleted; an installed script
  edited by hand stops both Uninstall and the import, and nothing changes; changed game files are refused; a failed
  copy leaves the folder as it was; a re-import while installed reads the Japanese; an import by a second project is
  refused.
- **Real games:** `NSCRIPTER2_REAL_GAME` in `local.env`, as with `CATSYSTEM2_REAL_GAME`: import, build with a short
  English text on every line, and read back. It is skipped when unset.

## Field check

1. **Byoutou 2:** import; confirm 2,437 messages in 19 scenes and no line left out. Translate `02_s00` and `02_s01`,
   Build and Install. Read both scenes, the backlog, a line with `{ } \ "` and a `♥`, and a narration line that starts
   with `[`. Load a save made before the install. Re-import while installed and confirm every line is kept and none
   orphaned. Uninstall, and confirm the folder is as it was.
2. **Gakuen:** import (1,537 messages), translate one scene, Install, read it, Uninstall, and confirm the game's own
   loose files are back with their old hashes.
3. **Koujou and NDNL 2:** import (2,440 and 4,656 messages, 2 and 6 answers). In each, translate the scene with a
   choice and read it in the game: loose files against two archives, the older `system.lua` in Koujou, Koujou's extra
   screen from `11.txt`, the width of an answer, and a line with a `♥`.
4. **Byoutou:** import (2,798 messages), and one scene with a heart in the game.
5. Settings > Text box and the Patch page in Light and Dark at 896 and 1440 px.

## What's left to the builder

- File and function names inside `app/engines/nscripter2/`, and the import record's file name and format.
- How the per-engine cell count, overflow severity and allowed hearts reach QC, the wrap and the preview. Prefer small
  class methods on the adapter, as `writes_cp932` does.
- Whether install reuses `loose_install.py` and `archive_swap.py` as they are or needs a small module of its own.
- The wording of log lines, and how often the job checks for Stop.
