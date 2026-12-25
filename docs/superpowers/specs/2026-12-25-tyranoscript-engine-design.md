# TyranoScript as a tenth engine

**Date:** 2026-12-25
**Status:** approved by the owner, 2026-12-25. Part 1 (import) and Part 2 (build and install) are
merged, deployed and field-checked.
**Amended after approval, while writing the Part 1 plan (shown to the owner, who said go):** replay scripts are imported like
any other, because "Repeated scenes" already covers them (the approved text imported each scene once); a macro that holds
a click ends a message; which script's `jname` counts when two disagree; text that starts with `&` or `%` is left out.
**Amended while planning and building Part 2 (the first six shown to the owner with the plan, who said go):**

- The import keeps every script it can read, because macros decide where a message ends.
- `build/scripts/` holds the scripts under their project names, and the import record gives the paths.
- The new archive is written as `app.asar.tsumugi-new`.
- An English name spelled like another character's id gets an invisible U+200B at its end, or that character's `#` lines
  would go to the wrong one.
- A message that starts with `/` gets the `_` too: a line of only `/*` opens a comment.
- "This project's own last patch" also means that the files lie where our Install put them. The game applies a maker's
  `.tpatch` by packing the archive again, with our `tsumugi.json` in it; Install refuses that archive.
- Every shown name an id has had is changed to the id on `#` lines, because the engine keeps them all.
- An English name spelled like a shown name that stays gets the U+200B too.
- A fill tag also stands between a message and a blank beside it, and then the last physical line is not empty.

**Test game:** 魔蟲ノ檻 (TyranoScript v5 on Electron 7.1.2). The owner's copy is a RAR in `E:\copied`. An unpacked copy
with the test patch is in `E:\tl_project\tyrano-check\game` on the Windows box.

## Intent and why

The owner asked on 2026-12-25 which engine to add next and said go to a test patch for TyranoScript. Of the paid
Japanese Windows releases on VNDB since 2023, 441 are tagged TyranoScript and 373 Kirikiri. The scripts are plain text,
so a patch needs no tool of anyone else's.

The owner played the test patch on 2026-12-25. The results are under "Checked in the game".

## Measured on the test game

"Measured" means read from the game's files. The probe is in `.superpowers/tyrano-probe/` (git-ignored): `units.py`
reads messages, `check.js` and `chars.js` run the game's own parser, `sim.mjs` and `sim_old.mjs` play the game in a
headless browser, and `make_apply.py` writes the archive. They are a reference, not code to copy in.

### The archive

- The whole game is one file, `resources/app.asar` (1,007,871,683 bytes, 1,379 files).
- The first 16 bytes are four little-endian uint32. The second (`hs`) is the header size and the fourth is the length
  of a JSON table that starts at byte 16. A file's bytes are at `8 + hs + offset`. The offset is stored as a string.
- No entry in this game is marked `unpacked` or `integrity`.

### The scripts

- 41 files `data/scenario/*.ks`. The story files are UTF-16 with a byte order mark and CRLF. The menu files are UTF-8
  with LF. The game loads both.
- The engine reads a script line by line and trims each line first:

| A line starts with | Meaning |
|---|---|
| `;`, or lies between `/*` and `*/` lines | a comment |
| `#name` or `#name:face` | the speaker from here on; `#` alone means nobody |
| `*label` | a label |
| `@tag …` | one tag |
| `_` | text; the `_` is dropped, so it protects a line that would start with one of the signs above |
| anything else | text with `[tag …]` in it |

- `[l]` waits for a click and `[cm]` clears the box. Both follow every message here.
- 2,625 messages in 33 scripts, each on one physical line, with no tag inside except `[r]` (a row break).
- 10 scripts are copies of a scene for the replay menu (`0102_re.ks` of `0102.ks`). All 974 of their messages, with
  speakers, are the same as the original's, in the same order.
- `[chara_new name="zi" … jname="ジクリッド"]` gives a speaker id its shown name. Each name is declared in both
  `0001.ks` and `title.ks`. Narration is a character `t` whose shown name is spaces.
- `[font size=N]` before a message makes it larger until the next `[cm]`: 77 messages at size 30, 49 at 45 and 14
  at 60. The normal size is 24.
- The game has no text choices. The engine has two kinds: `[glink text="…"]`, and text between `[link]` and
  `[endlink]`.

### How the game treats text

- It wraps between words by itself.
- `[` in a message always opens a tag, and there is no escape. The current public version also treats `\` as an escape.
- A text or attribute value that starts with `&` is run as code, and one that starts with `%` is looked up as a macro
  parameter. The current public version no longer does this for text.
- Plain spaces inside an attribute are deleted, so `jname="Young Knight"` shows as `YoungKnight`, and a `#` there
  turns into `=`.
- The log puts the text on the page as HTML.
- A save stores the number of the current tag, counted from the start of the script, and also the shown names. An
  English line with fewer tags than the Japanese one would shift every later save in that script.
- A `#` line may hold the shown name instead of the id. The engine's own sample script does this. Changing `jname` alone
  would then break the lookup.
- `[voconfig]` and `[vostart]` count `#` lines to pick the voice file, so a `#` line must never be added or removed.
- When `<projectID>.tpatch` lies beside the game, the game unpacks `app.asar`, applies the patch, packs it again and
  deletes the `.tpatch`.

## Goals

1. New project recognises a TyranoScript game, and Import raw scripts reads every message and choice, with nothing
   extracted by hand and the game folder unchanged.
2. Build and Install put the English in the game, speaker names included.
3. Uninstall gives back the game's own archive, byte for byte.
4. A save made before the install still loads at the right place.

## Non-goals

- Games packed in another way: a loose `resources/app` folder, NW.js, a single exe, or the browser and phone versions.
- Text in images, text drawn by `[ptext]` or `[mtext]`, and text inside `[iscript]`, `[html]` or a macro.
- Changing the font, the text size or the text box.

## Anti-goals

- Never leave the game without either its own archive or a complete patched one.
- Never import our own English back as the source.
- Never change how many tags a script has without a stated reason, since saves count them.
- Never ship a damaged script silently: Build reads back what it wrote.

## Constraints

- The repo's rules apply: a re-import never loses a translation, export changes only translated lines, and a line a
  person reviewed is never overwritten. Speaker names are an exception here, explained under Part 2.
- No new dependency and no new bundled tool.
- Tests use small scripts and archives written for the test. No game file or script text goes into the repo.

## Approaches considered

How the patch gets into the game:

1. **Replace `app.asar` and keep the original beside it (recommended).** The owner's test patch works this way, and
   Siglus and AdvHD already install like this. The cost is disk space: about 1 GB more for this game while the patch is
   installed.
2. **Add a small `resources\app` folder.** This Electron version looks for `app` before `app.asar`, so a few files of
   ours could start the game and hand it the English scripts, with no original file touched. It has not been tried. It
   puts our own code between the game and all its files, video included, and newer Electron versions can be set to
   ignore the folder.
3. **The engine's own `.tpatch`.** The game rewrites its archive and deletes the patch, so Uninstall could not work.

How scripts are read: a small reader that follows the engine's own rules, not the Kirikiri parser. The two languages
look alike but differ in `#name` lines, `_`, `//`, `/* */` and `[[`.

## The parts

The work is two plans. Part 1 ends with lines imported and translatable; Part 2 adds Build and Install. The closest
engines in the code are CatSystem2 and NScripter2: both read archives in-process, import as a streamed job and keep an
import record.

### Part 1: detection and import

**Adapter (`app/engines/tyranoscript/`).** Engine name `tyranoscript`, shown as "TyranoScript". `writes_cp932`,
`plain_text` and `wraps_text` are false. `is_sidecar` is true for every script, although they are `.ks` files, so that
the shared export does not read them with the Kirikiri parser. `reads_speaker_names` is true. It goes in `ADAPTERS`
before AdvHD.

**Detection.** `resources/app.asar` exists and its table holds `data/scenario/first.ks` and a file under
`tyrano/plugins/kag/`. Only the table is read.

**Which archive.** An archive we wrote holds one extra file, `tsumugi.json`, with the project's folder name and the
SHA-256 of the original. The import reads `app.asar` when that file is not in it. When it is, the import reads the
backup, whose SHA-256 must match, or stops and says which file to restore. So our English is never read as the source,
even when the project has no record of the install.

**Which scripts.** Every `.ks` under `data/scenario/`. A script that is neither UTF-8 nor UTF-16 with a byte order mark
is reported in `unreadable`, and the rest are imported. The app matches files by their last name only, so a script in a
subfolder is named by its path with `_` for each `/` (and for `\` and `:`, which Windows would read as a path), and a
name that is already taken gets a number. A script keeps the name it had in the last import, read from the import record,
so a script that a game update adds cannot take it and orphan its lines. A script whose
messages hold no Japanese at all is left out: `cg.ks` has one stray piece of text from a mistyped tag.

**Lines.** One line per message and one per choice, in script order. The ordinal is that order within the script.

- A message is all text up to the next `[l]`, `[p]`, `[cm]`, `[er]`, `[ct]`, `[s]`, label, `#` line, choice or jump,
  even when it spans several physical lines. Those lines are joined with nothing between them, as the game draws them.
  A macro of the game's own whose body holds one of these tags ends a message too.
- Tags inside a message stay in `source_raw` as they are, so `[r]`, ruby and the rest are masked by the code that
  already does this for Kirikiri. Tags before the first text and after the last are not part of the message, except a
  `[ruby]` right before the first character, and an `[emb]` (or a macro that holds one and ends no message), which
  draws a value such as the player's name.
- The speaker is the shown name: the `jname` of the id on the `#` line. If no `[chara_new]` declares the id, it is the
  text of the `#` line itself. When scripts disagree about an id, the script's own declaration counts, then the first
  script's by name. A message with no speaker, or with one whose name is only spaces, is `narration`.
- The hash covers the speaker as written on the `#` line and the raw text.
- `font_size` is the size from the last `[font size=N]` since the font was last reset.
- A message that the shared tag code would split into other pieces than the game does is left out, stays Japanese, and
  is named in the import log. Examples are one that starts with `;`, `*`, `@` or `//`, or holds `[[`. The same goes for
  a message or a choice with text that starts with `&` or `%`, which the engine runs as code. This game has none.

**Replay scripts are imported like any other.** The engine needs no rule for copies: "Repeated scenes", merged on
2026-12-25, already leaves a repeated scene out of a run and copies the first one's English at the end. Run over this
game's lines, it picks exactly the 974 replay lines and no other. So 1,651 lines cost model calls and 2,625 get English.
A later edit by hand to one copy does not reach the other, as that part accepts for every engine. (The first draft of
this spec had its own rule, written before that part was known here.)

**The import record** in `source/` holds what Build and Install need: every script with an imported message or a
`[chara_new]` that has a `jname`, with its path in the archive, the archive's size and SHA-256, and the game's normal font size.

**The job.** The route, live log, Stop and Import raw scripts button work as CatSystem2's do. The log also names speaker
names written straight on `#` lines without a `[chara_new]`, and counts Japanese text in `[ptext]`, `[mtext]` and
macros, since none of that will be translated.

**The text box.** A new project starts with the box computed from the game's `[position]` for the message layer and
`Config.tjs`, where the settings stand after a `;`:

- characters: the width inside the margins divided by 0.52 of the font size, which gives 90 here. In the owner's
  screenshots full rows hold 92 to 99 characters.
- rows: the height inside the margins divided by the font size plus the line spacing, rounded, which gives 3 here. The
  game cuts off a fourth row.

If the values cannot be read, it starts at the default box and the log says so. The normal font size is stored too, so
the existing rule for larger text (`box_for`, made for BGI) shrinks the box for the 140 larger messages. That rule reads
the parser key `bgi_default_font_size`. This engine uses the same key, and Build changes no font size.

A line that is too long is a warning, as in most engines: the game cuts it off but does not stop.

**The rest of the app.** The engine name, label, intro text and Import wording in the places that already name
CatSystem2 and NScripter2, the README's engine table, and the limits below in `docs/known-limits.md`. The Text box page
has no Parser card for this engine.

### Part 2: build and install

**Text to script.** For each translated message:

1. Tags inside the message stay where the translation has them, in its order. `[r]` is dropped, because the game wraps
   by itself, and so is `[ruby]`, as in Kirikiri.
2. A literal `[`, `]`, `\` and `<` become `［ ］ ＼ ＜`. An `&` or `%` at the start of a piece of text, and an `&` that
   would read as an HTML entity (`&amp;`), become `＆` and `％`. The game's font draws `\` as `¥` in any case.
3. If the message starts a physical line with `;`, `#`, `*`, `@`, `_`, `/` or a space, it gets one `_` in front.
4. The English goes on the message's first physical line, and the message's other physical lines become empty.
5. If the message now has fewer tags and pieces of text than the Japanese one, `[eval exp="0"]` fills the difference.
   It does nothing, and old saves keep their place.

A choice in `[glink]` gets the same signs, `"` as `”`, `#` as `＃`, and `&Tab;` for each space, which the game shows as
a space and may wrap at. A choice in `[link]` is ordinary text and follows the rules for messages.

A translation with nothing but spaces leaves the line as it is.

**Speaker names.** The English name goes into the `jname` of every `[chara_new]` that has that Japanese name, in every
script. Spaces become no-break spaces, and the signs change as in a choice. A name is shared by the whole game, so a
line that is still Japanese also shows the English name. That is the exception to the rule above; a name on some lines
only would need a second character. A `#` line that holds the shown name instead of the id is changed to the id, in
every script, so the lookup still works. No other `#` line changes. A name with no `[chara_new]` stays Japanese.

**The patch** is a folder, `build/scripts/`, with only the changed scripts under their project names, beside a copy of
the import record, which has their paths in the archive. Each keeps its encoding, byte order mark and line endings. The 1 GB archive is never copied into the
project.

Build reads each script back with our reader and compares it with a list made beforehand: the original's tags and text,
with each translated message, name and changed `#` line put in. Any difference fails the Build and leaves no patch.

**Install** checks everything before it writes anything:

- `app.asar` must be the original the import recorded, or this project's own last patch with that original as its
  backup. Otherwise it is refused with "the game's archive changed; import the game again, then build". A patch from
  another project is refused with "uninstall it in that project first". The import record is part of what marks a patch
  out of date.
- A backup that is already there must be that same original, or it is refused and never overwritten.
- The game's drive needs room for one more copy of the archive. If there is not enough, the message gives both sizes.
- An archive that marks one of the changed scripts `unpacked` is refused with the reason, because no game like that has
  been tested. A script marked `integrity` gets a new hash, and a game whose exe checks its archive is refused
  (amended 2026-12-25, `2026-12-25-tyranoscript-integrity-design.md`).

Then it writes `app.asar.tsumugi-new`: a new table, the original's bytes unchanged, and the changed scripts at the end. It
reads that file back, renames the original to `app.asar.tsumugi-orig` and the new file to `app.asar`. Renaming the
original avoids a third copy. A second install reads the original from the backup.

If a step fails, for example because the game is running and holds the file, Install puts back what it changed, removes
`app.asar.tsumugi-new`, and says to close the game.

If the PC or the server stops partway, the project has no record of the install and the Patch page reads
`Not installed`. Pressing Install again repairs it. When `app.asar` is missing and the backup is the recorded original,
the backup goes back first. When `app.asar` is this project's patch according to its `tsumugi.json`, with a good backup,
it is treated as our last patch. After that Uninstall works as usual.

**Uninstall** follows `archive_swap.py`: while `app.asar` is still the archive we installed, the backup goes back. If
the original is already back, a leftover backup is removed. Anything else is refused and nothing changes.

### Limits to record

- Only games packed as `resources/app.asar` are recognised.
- Installing needs free space for a second copy of the archive, and it stays in use until Uninstall.
- The width of a row is an estimate, since letters differ in width. A line with many wide letters can wrap earlier than
  QC expects. A single word longer than a row runs off the screen.
- A save made before the install shows Japanese speaker names until a new game is started. The line on screen at the
  time of that save also stays Japanese once.
- A translation that puts text on both sides of a tag that stood at the edge of the Japanese line adds one to the tag
  count. Older saves in that script, after that line, then load one tag early.
- Names written on `#` lines without a `[chara_new]`, and text in `[ptext]`, `[mtext]` or macros, stay Japanese.
- A `.tpatch` from the maker, added while our patch is installed, changes `app.asar`. Uninstall then refuses, and the
  backup has to be restored by hand.
- Two or more spaces in a row are drawn as one.

## Checked in the game

Shown in the owner's screenshots of 2026-12-25, from the test copy with a replaced `app.asar`:

| Check | Result |
|---|---|
| The game starts and runs with the rebuilt archive | yes |
| Three rows at the normal size | all readable, wrapped between words, 92 to 99 characters a row |
| Four rows | the fourth is cut off by the buttons |
| `" ' ( ) , . ! ? : ; - – — … % & / + = ~ @ # * _ \| ^ { } $` | shown |
| `\` | drawn as `¥` |
| `é ï “ ” ‘ ’ ♥ ♪ ★` in the log | shown |
| `<b>` and `&amp;` | shown as typed in the box; in the log the text turns bold and `&amp;` becomes `&` |
| An English name with no-break spaces | shown with its spaces |
| A choice with plain spaces | the spaces are gone |
| A choice with no-break spaces, and one with `&Tab;` | both right; the second wraps inside its button |

Seen only in the headless browser that runs the game's own code, not in the game:

- a line that starts with `#`, `*`, `@` or `;` behind a `_`, and larger bold text;
- save and load on an English line, and a save from the Japanese scripts loaded into the English ones: one click leads
  to the right next line;
- a very long word running off the screen, and the choice leading to its own line.

Not checked anywhere: whether each voice still plays on its line (the tags that pick it are unchanged), `［ ］ ＼ ＜ ＆ ％ ＃`
in the game's font, an archive with the extra `tsumugi.json`, and `[link]` choices.

## Tests

- **Archive:** a small archive made in the test reads back the same; a cut-off table, an offset past the end of the
  file and random bytes are each refused with a reason; the rewritten archive keeps every other file byte for byte.
- **Reader:** each kind of line in the table above; a message over two physical lines; two scripts of one name in two
  subfolders; `[iscript]`, comments and macros
  skipped; UTF-8, UTF-16, and a file that is neither; an unchanged script writes back byte for byte.
- **Speakers:** an id, a shown name on the `#` line, a name with no `[chara_new]`, and a blank `jname`.
- **Text:** each sign rule; the `_` guard; the filling tags for one, two and no `[r]`; a tag inside a message, two tags
  the translation swaps, and ruby at the start and in the middle; a name and a choice with spaces, `'`, `"`, `]`, `#`
  and a leading `&`.
- **Install:** a changed archive, too little space, an `unpacked` script and a file in use are refused with
  nothing changed; a failure at each step leaves the original in place; a stop after each of the two renames is
  repaired by the next Install; another project's patch is refused; a re-import while installed, with and without a
  record of the install, reads the Japanese; Uninstall gives the same SHA-256 as before.
- **Real game:** `TYRANOSCRIPT_REAL_GAME` in `local.env`, as with `NSCRIPTER2_REAL_GAME`: import, build with a short
  English text on every line, and read back. It is skipped when unset.

## Field check

On a fresh unpacked copy of the game:

1. Import: 2,625 lines in 33 scripts, nothing unreadable, box 90 x 3. A second import keeps every line. A run over
   `0102` and `0102_re` says it holds 87 lines.
2. Make a save in the Japanese game. Translate `0101` and `0102`, Build and Install.
3. Read both scenes and the replay of `0102`. Check that voices match their lines, one larger shout, the log, and the
   signs `［ ］ ＼ ＜`. Load the old save, then save and load a new one.
4. Import again while installed: every line is kept and none is orphaned.
5. Install with the game running: refused, and nothing changes. Uninstall: `app.asar` has its old SHA-256 and no file
   of ours is left.
6. Settings > Text box and the Patch page in Light and Dark at 896 and 1440 px.

## What's left to the builder

- File and function names inside `app/engines/tyranoscript/`, and the import record's file name and format.
- Which parts of `archive_swap.py` are used as they are. Its backup copies the file, while this engine renames it.
- What else `tsumugi.json` holds.
- Whether `bgi_default_font_size` keeps its name. A rename must read existing projects.
- The wording of log lines, and how often the job checks for Stop.
