# CatSystem2 as an eighth engine

**Date:** 2026-12-24
**Status:** approved by the owner 2026-12-24
**Test games** (all on the owner's Windows box):

| Name here | Folder | Game exe |
|---|---|---|
| Yakusoku | `E:\OFFICELOVE\[v22014] Yakusoku no Natsu, Mahoroba no Yume\約束の夏、まほろばの夢` | `cs2.exe`, with a launcher exe beside it |
| Amakano+ | `E:\Sharing\[r63558] Amakano Complete Box\あざらしそふと\アマカノ+` | `amakanoPlus.exe` |
| Amakano PE | `E:\Sharing\[r63558] Amakano Complete Box\あざらしそふと\アマカノ～PerfectEdition～` | `amakanoPE.exe` |
| Kuroinu Gaiden | `E:\vmware\ttt\黒獣2改 ～淫欲に染まる背徳の都、再び～\黒獣外伝 淫欲に溺れた娼姫たちの物語\game01\setup` | `kuroinu_daisyoukan.exe` |

Yakusoku is the main field-check game. Amakano PE is the second, because it already ships update archives.

## Intent and why

The owner asked which engine to add next. CatSystem2 is the best supported choice in their library: four games, every
script readable, and a patch that is one added file. The other engines found there have no reader for their scripts
(Crowd, NekoPack, old NScripter), look already translated (SystemNNN), or cover two games (CSystem).

A one-scene test patch for Yakusoku was built on 2026-12-24 and the owner played it: all five test lines and the
English speaker name appeared.

## Measured on the test games

"Measured" means run on the owner's files on 2026-12-24. What only a running game can show is under "Checked in the games".
The working prototype is in `.superpowers/cs2-probe/` (git-ignored): `kiflib.py` reads and decrypts an archive,
`e2.py` encrypts one, `lines.py` reads a script. It is a reference for the formulas, not code to copy in.

### The archive (`.int`)

- Header `KIF\0`, a uint32 entry count, then 72 bytes per entry: a 64-byte NUL-padded name, a uint32 offset, a uint32
  length. Payloads follow the table.
- **The key is in the game's exe**, in two PE resources. `KEY_CODE` (each byte XOR 0xCD) is a Blowfish key that decrypts
  `V_CODE2` to an 11 or 12 character string. A CRC-like hash of that string seeds the table of contents.
- Kuroinu Gaiden's exe is a small wrapper with neither resource. The real exe is embedded in it, at 0x5f000, and has both.
- The entry `__key__.dat` carries a seed in its length field. An old-style MT19937 (seeded with the 69069 generator, not
  the modern `init_genrand`) turns it into the payload key. Names are a letter shift per entry; each offset and length
  pair, and each payload up to its last whole 8 bytes, is Blowfish.
- Encoding is the exact inverse: re-encoding Yakusoku's table changed 0 of 186 entries, and re-encrypting `00_01.cst`
  gave the original bytes.
- Every update archive of a game opens with the same key as its `scene.int`.
- Pure Python decrypts all of a game's scripts in under 3 seconds.
- The bundled GARbro opens only Amakano PE's `scene.int`, so it cannot be the archive reader.

### The script (`.cst`)

`CatScene`, two uint32 lengths and a zlib body. The body has four uint32 fields, a block table, a string offset table
and the strings. Each string is `0x01`, a type byte, cp932 text and a NUL:

| Type | Meaning |
|---|---|
| `0x20` | a piece of message text |
| `0x21` | the speaker name for the next message |
| `0x02` | wait for a click: the message ends |
| `0x03` | page break (in none of the four games; treated as `0x02`) |
| `0x30` | a command |

| | Yakusoku | Amakano+ | Amakano PE | Kuroinu Gaiden |
|---|---|---|---|---|
| Scripts, updates included | 186 | 1,565 | 1,017 | 78 |
| Messages | 32,925 | 34,495 | 43,131 | 12,525 |
| Messages in more than one non-empty piece | 47 | 15,552 | 16,335 | 31 |
| Of those, with commands between two pieces of text | 38 | 1,183 | 1,378 | 13 |
| Choices | 4 | 20 | 0 | 0 |

- **A reader of our own gives the same text as VNTextPatch.** With line breaks and `\@` removed, the text of each whole
  script is identical in all 2,846 scripts of the four games.
- The two split messages differently. VNTextPatch starts a new message, with no speaker, after a piece that ends in `\@`,
  so 「えへへ……今日は何の日か知ってますか？」 becomes two entries. The game shows them in one box.
- Empty pieces are normal in the original scripts (8,858 in Yakusoku), nearly always after a piece that ends in `\@`.
- Inserting the unchanged text back with VNTextPatch changed strings in 316 of Amakano PE's 322 scripts with text.

### Codes inside the text

| Code | Meaning | Seen in |
|---|---|---|
| `\n` | row break, usually at the start of a later piece | all four |
| `\@` | unknown; often at the end of a piece | all four |
| `[渚沙/なぎさ]` | ruby: base, reading | Yakusoku 206, Amakano+ 59, Amakano PE 84 |
| `[word]` | keeps a word whole when the row wraps, a `$strNN` inside it included | none; VNTextPatch writes it, and it worked in the tests |
| `\fs` `\fss` `\fl` `\fll` `\fn` `\f35` | text size: small, smaller, large, larger, normal, a number | all four, 192 in total |
| `\n\w0;` | a second voice in the same box: 「A」, row break, 「B」 | 14 in total |
| `\c0xff9875ef;` | text colour | 1 |
| `\$39;` | a character by number, here `'` | VNTextPatch writes it. It shows the right character, but Amakano PE draws `'` and `"` written this way too close to the next letter |
| `$str20`, `$str10` | a string variable; 20 and 10 are the player's given name and surname | Amakano+, Amakano PE |

`\@` stays where the game has it and is never added.

### Speaker names

- `$str20` is the speaker of 6,763 messages in Amakano+ and 10,138 in Amakano PE: the protagonist, under the player's name.
- `りんか＠？？？` is an identity, `＠`, and the name shown. It appears 211 times in Yakusoku, 48 in Kuroinu Gaiden and
  once in Amakano+. Writing one English name over the whole string would reveal a character the game is hiding.

### Choices

A choice is a run of `0x30` commands after an `fselect` command: `0 00_08_1 神宮の様子を見に行く` is the index, the
target and the text. Spaces separate the fields. VNTextPatch writes English choices with full-width spaces.

In the game (Yakusoku): a normal space cuts the choice off at the first word. Full-width spaces keep it whole and on one
row, with uneven letter spacing. `'`, `"`, `/` and `-` show as they are. `[word]` loses its brackets, `$50` shows as
`0x50`, a number code shows as text, and a no-break space draws a dot. A row holds 77 half-width characters, a full-width
space counting as two, and the rest is hidden.

Yakusoku also has 121 `scene <title>` commands. No other command in the four games holds Japanese text.

### Update archives

- The exe searches for `update??.INT` once at startup and no setting is needed. The patch in the test was
  `update01.int`, holding one script.
- Amakano+ ships `UPDATE01` (376 scripts, 266 of them replacing one in `scene.int`) and `UPDATE02` (28 scripts, every one
  also in `UPDATE01`, 12 of them different). If the lower number won, those 28 could never be read, so the higher number
  must win. This is evidence from the files, not a test in the game.
- Amakano PE ships `UPDATE01` (11 scripts) and `UPDATE04` (none).

### The text box in Yakusoku

- Small text (`\fs`): about 83 characters per row. Two rows are clean; a third runs into the button bar and loses
  characters.
- Normal text: about 70 characters per row, two rows used.
- Rows wrap between `[word]` groups by themselves at both sizes.
- The box differs by game. Amakano PE holds three rows of about 50 characters at normal size and 58 in small text; a
  fourth row is cut off by the buttons. Kuroinu Gaiden has rows of up to 59 Japanese characters.

## Goals

1. New project recognises a CatSystem2 game, and Import raw scripts reads every line and choice, with nothing extracted
   by hand and the game folder unchanged.
2. Build and Install put the English in the game as one added archive. No original file is replaced.
3. Uninstall removes that archive and leaves the game as it was.
4. A line too long for normal text is drawn small; only a line too long for small text goes to Triage.

## Non-goals

- Text in `kcs.int`, `config.int` and `fes.int` (menus, system messages), and text in images.
- The 121 scene titles in Yakusoku. They stay Japanese in this part.
- Changing the font or the size of the text box.
- Older CatSystem2 games whose exe lacks `V_CODE2` or `KEY_CODE`. None is in the library.

## Anti-goals

- Never write over a file the game shipped, `updateNN.int` archives included.
- Never import our own English back as the source.
- Never reveal a hidden speaker name.
- Never ship a damaged script silently: Build reads back what it wrote.

## Constraints

- The repo's rules apply: a re-import never loses a translation, export changes only translated lines, and a line a
  person reviewed is never overwritten.
- No new dependency and no new bundled tool. Blowfish and the old MT19937 are small and are written in Python, with a
  published Blowfish test vector as a test.
- Tests use small archives made in the test. No game file, script text or key from a game goes into the repo.

## Approaches considered

1. **Our own reader and writer for both the archive and the script (the owner's choice, 2026-12-24).** One in-process
   import job with no external tool. Pieces the game shows together stay one line, and only the strings we translate
   change. The cost is that we own the script format, which is small, and already checked against VNTextPatch.
2. **Our own archive code, with VNTextPatch for the scripts.** This matches BGI, Yu-ris and AdvHD. It would split lines
   mid-sentence with the speaker missing (1,451 extra entries in Amakano+, 1,513 in Amakano PE), rewrite strings nobody
   translated, and always write small text.

## The parts

The work is two plans. Part 1 ends with lines imported and translatable; Part 2 adds Build and Install.

The closest engine in the code is Hibiki: it also reads archives in-process with a key from the exe, imports as a
streamed job, and keeps an import record that Build uses. Follow it rather than AdvHD's `dump/` folder and tool calls.

### Part 1: detection, key and import

**Adapter (`app/engines/catsystem2/`).** Engine name `catsystem2`, shown as "CatSystem2". `writes_cp932` is true,
`plain_text` is true, `wraps_text` is false (the engine wraps between word groups). It goes in `ADAPTERS` before AdvHD.

**Detection.** The folder root holds `scene.int`, in any letter case, that starts with `KIF\0`. A missing key does not
stop detection; the import reports it, so the owner sees the real reason.

**The key.** Try every `.exe` in the folder root, and any PE embedded inside one, until a pair of resources is found that
decrypts `scene.int` to a sane table: more than half of the names end in `.cst`. Offsets do not depend on this key, and a
wrong key still gives readable letters, so the ending is the test (1.0 with the right key in all four games, about 0.04
with a wrong one). With none, the import
fails with "no exe in the game folder holds this game's archive key".

**Which scripts.** `scene.int`, then each `updateNN.int` in number order, a later one replacing a script of the same name
(names compared without case). Our own archives are skipped. `_import` already excludes the one this project
installed, but a deleted project or a second one on the same game leaves an archive nobody recorded, so every archive we
build carries a fixed seed in its `__key__.dat` entry (the seed is free to choose) and the import skips any archive with
that seed, with a log line. A script with no message and no choice is left out. A script that cannot be parsed is reported in
`unreadable` and does not stop the import.

**Lines.** One line per message and one per choice, in script order. The ordinal is that order.

- A message is every `0x20` piece since the last click or page break, joined. Its type is `dialogue` with a speaker and
  `narration` without.
- A choice is a line of type `choice`; only its text is the source.
- The hash covers the raw speaker and the raw pieces, so Build can tell that a script changed.

**What the pipeline sees** in `source_raw`:

| In the script | In the source text |
|---|---|
| `\n` | a real line break, which the models' view already drops |
| `\@` | nothing |
| `[base/reading]` | `base《reading》`, as in the other engines |
| `$strNN`, size, colour, and `\n\w0;` as one unit | a kept `[Tn]` token |
| a single `[` or `]` with no partner (one line in Amakano PE) | ordinary text |
| any other `\` code, `[…]` without `/`, or a literal `《` or `》` | the script is `unreadable`, with the reason |

**Speakers.**

- `りんか＠？？？` is stored as speaker `りんか`, so the models know who is talking.
- `りんか＠巫女` also needs an English name for `巫女`, which no speaker list will show. The import log lists these shown
  names, `？？？` left out, so the owner can add them to the glossary. There are few: in Yakusoku almost all are `巫女` (134 messages).
- `$str20` is stored as speaker `主人公` (protagonist). That differs from AdvHD, which drops its player-name macro. Here it
  is almost a quarter of Amakano PE's messages, and with a tag they stay one character who can have a gender and a style.
  Automatic speaker naming then has a word it can translate, where `$str20` itself would invite an invented name.

**The import record** in `source/` holds what Build needs, so Build never reads the game folder: each imported script as
the game has it, the archive key, and the name and size of every archive read, `scene.int` included.

**The job.** The route, live log, Stop, and "Import raw scripts" button work as Hibiki's do. The streaming hooks in
`_import` are limited to `HibikiAdapter` today and must cover this adapter too.

**The text box.** A new CatSystem2 project starts at 80 characters by 2 lines, instead of the general 60 by 3. A new
setting, `cs2_normal_chars`, starts at 68. All three are just under Yakusoku's measured values, and the owner adjusts them
per game in Settings > Text box.

- The project box is the **small-text** box. QC, Auto-fix, the Fluency guard, Escalate and the preview all use it already,
  so none of them changes.
- `cs2_normal_chars` is how many characters fit a row at normal size. Empty means the project box is measured at normal
  size and small text is never used.

**The rest of the app.** The engine name, label, intro text and Import wording in the places that already name Hibiki,
the README's engine table (import only until Part 2), and the limits below in `docs/known-limits.md`.

### Part 2: export, build and install

**Text to script.** For each translated message:

1. Drop any `《…》` and split the text into words, with each `[Tn]` still a token.
2. In the words, write `/`, `[`, `]`, `\` and `$` by number (`\$47;`), because they have a meaning inside a group. `'`
   is written `\'`, because Amakano PE reads two of them outside `"…"` as a pair of quotes and draws each one twice. `"`
   stays as it is: escaped, it gets an extra `"` at the end of the line, and by number it sits badly against the letters.
3. Write each word as a `[word]` group. A `$strNN` stays inside its word's group: without brackets the row breaks in the
   middle of the player's name. A digit right after it is written by number, or it would read as part of the code. A full
   stop right after it starts a new group (`[$str20][.]`), or the game shows the code's own letters. Size,
   colour and `\n\w0;` codes stay outside and split the word into two groups. The raw codes replace their tokens last, so
   step 2 never touches them.
4. Put the whole English in the message's first non-empty piece, and empty the others. Every piece keeps its own trailing
   `\@`. No string is added or removed.
5. If the text needs more rows than the box has at `cs2_normal_chars`, or holds a word wider than that, start it with
   `\fs`. A line with a size code of its own is left alone.

A translation with nothing but spaces leaves the message's text as it is (four lines in Yakusoku hold only an ideographic
space).

Where a message has commands between its pieces, the English appears before them, so a pause or a change of face in the
middle of the sentence happens after the whole line is shown. That is about 3% of messages in the two Amakano games.

**Where the size is decided.** `collect_exports` knows the project box and the adapter does not. It sets a new flag on
`ExportMessage`, and the adapter writes the code. The Patch page's existing note ("N messages are drawn at a smaller font
so the text fits the box") counts these messages too.

**Speaker names** are written only on translated lines, from the names Build already passes in:

- A plain name is replaced by its English.
- In `identity＠shown`, only the shown part is replaced, by its own English. `？？？` and any shown name with no English stay
  as they are.
- A `$str` speaker is never written, whatever English `主人公` has.
- Names are written as they are, with normal spaces and no number codes, as VNTextPatch does.

**Choices** keep their index and target. Only the text changes, with no word groups, size code or number codes. A space,
`[`, `]`, `$` and `\` are written as their full-width forms; every other character stays as it is.

**The archive.** `build/patch.int` holds `__key__.dat` first and then only the scripts that changed, encrypted with the
game's key. Build then reads the file back. The names must match, and each script must differ from the original only in the
strings that were meant to change. Any other difference fails the Build and leaves no patch.

**Install** copies it to `updateNN.int`, where NN is one more than the highest number the game has, not the lowest free
one as in Yu-ris.

- The archive this project recorded, while its hash still matches, does not count as the game's. A reinstall uses the same
  name while that is still the highest.
- Any other archive with our seed (a deleted project's, another project's) counts as taken: Install goes above it and never
  overwrites it. It is left out of the check for changed archives below.
- If the game already has `update99.int`, Install is refused.
- If `scene.int` or any update archive has changed name or size since the import, Install is refused with "the game's
  archives changed; import the game again, then build". Otherwise an old script would hide the newer one. A link to an
  archive counts, as it does in the import.
- The import record is part of what marks a patch out of date, so after that new import the Patch page asks for a Build,
  even when no translated script changed.

**Uninstall** deletes our archive only while its hash is still ours.

### Limits to record

- `$str20` and `$str10` show the name the player enters. Both Amakano games ask for it on a screen in `fes.int` that starts
  with 須賀川 勇希, and the patch does not change that screen. A player who keeps the default sees a Japanese name in the
  name box and in the text.
- `\n\w0;` starts a new row that the box check does not count (14 messages).
- A line's `$str20` counts as no characters in the box check, so a long player name can push a full line over.
- `\fl` and `\fll` lines hold fewer characters than the box check assumes.
- A choice longer than about 65 letters runs off its row, and QC does not check for it.
- The starting box values come from one game.

## Checked in the games

Run on 2026-12-24 with four hand-made test archives, two per game, before Part 2's plan was written. Each carried our
fixed `__key__.dat` seed. The builder is `.superpowers/cs2-probe/part2_test_patches.py` (git-ignored).

| Game | Check | Result |
|---|---|---|
| Both | The game accepts our key seed | yes |
| Amakano PE | A later piece that is now empty, with nothing between the pieces (two and three pieces) | shows once, one click |
| Both | Later pieces emptied to `\@` or nothing, with commands between them | shows once, one click |
| Yakusoku | `\fs[word]` | works |
| Yakusoku | `\$47;`, `\$91;`, `\$93;`, `\$92;` and `\$36;` | show `/ [ ] $`, and `\` as a yen sign |
| Yakusoku | A choice with normal spaces | cut off after the first word, so spaces are full-width |
| Yakusoku | Each choice leads to its own scene | yes, all four |
| Yakusoku | `りんか＠Shrine Maiden` | the name box says only "Shrine Maiden" |
| Yakusoku | `Ryouta`, `涼太＠Ryouta` and `Rinka` as the name | shown in the same box; the voice button stays lit on voiced lines |
| Amakano PE | `Mizuki` as the name | shown, and her voice plays |
| Amakano PE | `update05.int` against `UPDATE01`, for a script both hold | ours is shown |
| Amakano PE | `$str20-san,` with and without brackets | without, a row breaks inside the name; with, it stays whole |
| Amakano PE | A name typed in English letters | accepted and shown |
| Amakano PE | `'` and `"` as they are, by number, and as curly quotes | as they are looks right; by number is too tight, curly is too wide |

The field check on 2026-12-24 read lines built from the two real projects, and then three more rounds of test lines:

| Game | Check | Result |
|---|---|---|
| Both | `% ~ * & # ; @ \| + = ( ) < > ^ _ { }` and a backtick, half-width | drawn as they are |
| Yakusoku | `―` inside a word group (`Well―no`) | one character |
| Yakusoku | `'` as it is, and `\'` | both right |
| Amakano PE | Two or more `'` outside `"…"`, as they are | each `'` of a pair is drawn twice; a single one is right |
| Amakano PE | `\'`, also inside `"…"` and in small text | right |
| Amakano PE | An odd number of `"`, as they are or as `\"` | an extra `"` at the end of the line |
| Amakano PE | `$str20` followed by `.` in one group | shows `$str20.` |
| Amakano PE | `[$str20][.]` and `[$str20][...]` | the name, then the stop |
| Amakano PE | `$str20` followed by one of `, ! ? - ' " ) : ;` | the name |

Not checked in a game: the full-width `［ ］ ＄ ＼` in a choice, an apostrophe or a player's name in a choice of a game that
pairs quotes (Amakano PE has no choices), and either Kuroinu Gaiden or Amakano+.

## Tests

- **Archive:** a small archive made in the test reads back the same; the wrong key, a truncated table and an offset
  outside the file are each refused with a reason; a key inside an embedded PE is found.
- **Script:** each code in the table above; joined pieces; choices; both speaker forms; an unchanged script writes back
  to the same body; one changed line changes only its own strings.
- **Install:** the slot is above the game's highest number; `update99` is refused; changed game archives are refused; a
  foreign file is never overwritten or deleted; a re-import while installed reads the Japanese; so does an import by a new
  project that never recorded our archive.
- **Real games:** `CATSYSTEM2_REAL_GAME` in `local.env`, as with `HIBIKI_REAL_GAME`. It compares our text with
  VNTextPatch's for every script, and is skipped when unset.

## Field check

1. **Yakusoku:** import; confirm 32,925 messages, 4 choices and nothing unreadable. Translate `00_01` and `00_08`,
   Build and Install. Read both scenes, a line with a dash inside a word
   (`Wait―what`), one line in small text, the choice, and a line holding `% ~ * & # ; @ |` (none of the four games uses
   them half-width, so nothing shows yet how they are drawn). Re-import while installed and confirm every
   line is kept and none orphaned. Uninstall, and confirm the folder is as it was.
2. **Amakano PE:** set the box to 58 x 3 with 50 at normal size, then translate a scene that `UPDATE01` replaces, and
   confirm the English shows from `update05.int`.
3. **Kuroinu Gaiden:** import only, for the embedded key.
4. Settings > Text box and the Patch page in Light and Dark at 896 and 1440 px.

## What's left to the builder

- File and function names inside `app/engines/catsystem2/`, and the import record's file name and format.
- Whether the Hibiki job is generalised to both engines or copied. Prefer sharing it if the change to it is small.
- The wording of log lines, and the label of the new setting (it should say it is for normal-size text).
- zlib level, and how often the job checks for Stop.
