# AdvHD `.ws2` scripts read and written in our own Python

Date: 2026-12-25. Status: approved by the owner 2026-12-25, after a review (see "Review").

## Goal

Import and Build of AdvHD games no longer call VNTextPatch. Existing translations still match their lines with no new
extraction or import. Every written script is checked against its source before Build finishes. The opcodes live in a
table we can edit. Yu-ris and Artemis `.ast` keep using VNTextPatch in this part.

## What the check found (2026-12-25)

Done on copies: all 639 scripts of `tengoku-no-vinea`, `torikoifshirabe`, `toriko` and `eromanga` (305 with text, 55,359
entries), written by VNTextPatch the way our export calls it, and compared by a separate strict decoder. Scripts and
logs are in `.superpowers/ws2-check/` (git-ignored; start with `results.md`).

VNTextPatch damages two games:

- **Jumps (`tengoku-no-vinea`).** Opcode `E6` holds two addresses. VNTextPatch's table has them as plain numbers, so they
  stay where they were when text changes length. There are 27 in 19 scripts. With today's English, 18 of the 19 cannot be
  finished: 17 repeat a scene without end at their first bad jump, and `main_05` jumps outside the file. `main_10` only
  runs some effects twice. This was read from the game's own program; nobody has seen it on screen.
- **A script it cannot write (`tengoku-no-vinea`).** `Scn/laf_00.ws2` ends with a name whose message holds only a control
  code. VNTextPatch stops and leaves a cut-off file, so a Build of this game is refused today.
- **Hearts (`eromanga`).** The game's own heart (bytes `F8 9F`) is written as `81 01` in 653 messages of 13 scripts,
  untranslated ones included.

Our check after writing misses the jumps, because VNTextPatch reads its own file, and it does not look at untranslated
lines at all.

**Installed patches.** `torikoifshirabe` and `toriko` are sound. `tengoku-no-vinea` holds a test build of 2026-11-07 whose
`main_13` repeats without end after line #13680. `eromanga` is not installed.

**Python can do it.** A throwaway reader gave the same entries as VNTextPatch for all 639 scripts. A throwaway writer
gave the same bytes for all 639 with unchanged text. With a marker in every text, and with today's English in the 114
scripts that have any, only the intended texts changed, every address was right, and VNTextPatch read all files back as
intended. No game has run a file from this writer yet.

## Approaches

- **Python, copying every byte except the changed strings and the addresses (chosen).**
- **Correcting VNTextPatch's table** (`E6` as addresses). One line, but it leaves `laf_00`, the hearts, and a check that
  asks the same tool.
- **Appending the new text and jumping to it**, so no byte moves. A `.ws2` keeps its text inside the instruction, and the
  engine also scans scripts from front to back, so extra jumps are a risk nobody has measured.

## Decisions

### A. The opcode table

- `engines/advhd/opcodes_table.json` holds the operand shapes for versions 1, 2 and 3, copied from VNTextPatch, and
  separates an address from a plain number.
- `E6` becomes two addresses.
- **`8C`, `8D` and `8E` are left out.** `8D` and `8E` start with a number that could be an address; we do not know. All
  three have another shape in the programs of `tengoku-no-vinea` and `toriko` than in VNTextPatch's table. No script of the four
  games uses them. A script that does is unreadable, with the opcode named. `B5`, `B8`, `B9` and `BE` are not in
  VNTextPatch's table and differ between the four programs too, so they stay out as well.
- Twelve opcodes are added to version 3: the ones all four game programs define the same way and VNTextPatch lacks (`6D`,
  `89`, `8A`, `91`, `A0`, `A1`, `AA`, `AB`, `AC`, `B4`, `B6`, `B7`). None holds a number that could be an address.
- An unknown opcode is named with its offset, as for BGI: `Opcode 0x8D at 0x724 is not in the operand table`.
- `tools/ws2_opcodes.py` prints the table inside a game's `.exe` beside ours, so a missing opcode is looked up, not
  guessed. It is the check's own script (`engine_table.py`), which worked for all four programs, 32-bit and 64-bit. It
  cannot read a packed `.exe`. The program does not say which numbers are addresses, so the tool marks every 32-bit
  number for a person to decide.

### B. Reading

- Entries follow VNTextPatch's order and rules (`AdvHdScript.GetStrings`), so `source_hash` stays equal:
  - `%LC`, `%LF` and `%LR` are taken out of a name;
  - what matches `(?:%\w+)+$` is cut from the end of a message or choice, and `\n` becomes a line break. This is not the
    pattern in `markup.py`, which finds codes inside a text;
  - a text that is then blank gives no entry, and a name before it goes to the next message. `toriko` has one.
- A name, message or choice that does not decode in the reader's encoding makes the script unreadable. All 149,312 decode.
- **A name left over at the end of a script** (`laf_00`) belongs to no entry and is not touched.
- Two names before one message: the message has no speaker and the names are not touched, as today. No script has that.
- The reader is strict. A script is unreadable unless every byte belongs to an instruction, every address is 0, the start
  of an instruction or the end of the code, and the two counts in the last 8 bytes are right. All 639 scripts pass.
- **The counts are stored plainly in the archive, but `arc.py` decodes the whole script**, so in `dump/` and `source/` they
  are scrambled. The reader turns those 8 bytes back first (`arc.encrypt`). The first number counts every `14`
  instruction, those with only codes included; the second counts every choice. Neither is the number of entries.

### C. Which reader a game needs

A `.ws2` does not say its version or whether its text is cp932 or UTF-16. The six names in
`parser_config["advhd_reader"]` stay (`cp932-1` to `utf16-3`).

- **The import picks the reader, not the extraction.** It tries all six and takes the one that reads the most scripts
  with text. On a tie the project's stored reader wins if it is one of them, else the one that reads more
  scripts in all, else the first in today's order. In the
  four games the right one reads all of them (87, 23, 169 and 26), and the next best reads at most 4.
- The import stores it through `ImportResult.parser_keys`, together with the lines. A refused import therefore changes
  neither. The note in the log names the reader.
- Build uses the stored reader. A project without one is told to import again.

### D. Extraction and import

- The extraction job only unpacks the archives. It writes every `.ws2` to `dump/`, the archive copies and
  `archives.json`, and no `.ws2.json`. It no longer needs the tool to be installed.
- **A broken story archive fails the extraction, with nothing written.** Today it is left out, in most cases before the job
  even starts (`script_archives`), and the import then orphans its lines. The job fails when:
  - an `.arc` with a valid header has an index that cannot be read, or its scripts cannot be unpacked;
  - an archive named in the project's `source/archives.json` is still there but no longer has a valid header.

  All 81 archives of the four games read fine. An archive that is gone counts as a changed game, as today.
- The import reads each `.ws2` itself. Old `.ws2.json` files in `dump/` and `source/` are ignored.
- **An unreadable script never costs translations**, as for `.scn` (`ImportResult.unreadable_reasons`): if the project has
  lines from it, the import stops, names the script and the reason, and changes nothing. If it is new, the import goes on
  and lists it. Every script in `unreadable` gets a reason: unknown markup and a script outside an archive folder too.
- Today's rule that a script the game's reader cannot read keeps another reader's result goes away. No script of the
  four games needs it.

### E. Writing

- Build reads the staged `.ws2`, checks each line's stored hash against it (`StaleExport`, as today), and replaces only the
  strings of translated lines: the message or choice, and the name when the export gives one.
- A string keeps what the import hid: `%LC`, `%LF` or `%LR` before a name, and the codes at the end of a message such as
  `%K%P`.
- **A line break in a translated text stays ` \n`, with VNTextPatch's space.** Its author added the space so that the last
  letter of a row is not cut off while the text types out, and the patches played so far have it. Untranslated text no
  longer gets one. A lone line feed or carriage return in a translated message, as the Scripts editor stores one, is
  written as the same break. In a name it refuses the Build.
- Every address moves with the instruction it points at. 0 stays 0. All other bytes are copied, the two counts included,
  so untranslated lines stay exact, hearts too.
- A character the game's encoding lacks refuses the Build with the script's name. The earlier cp932 check stays as it is.

### F. Every Build checks its own output

Before a script goes into the patch it is read again with the strict reader and compared with its source, instruction by
instruction. Build is refused with the script's name unless:

- the instructions are the same, in the same order;
- each address points at the same instruction as in the source;
- every other value, untranslated text and the two counts are the same;
- the entries, read from the written file by the import's own rules, are as many as before. Translated ones equal the
  translation (without the added space), and all others equal the source;
- each replaced string still has the codes its source had before a name or at the end, and holds no real line break.

The last two are read from the file, not compared with the string the writer built, so a mistake in building it shows.

The check of the packed archive stays. This check trusts our table. That the table is right is what the gate proves, with
VNTextPatch and the check's own decoder as outside readers.

Reading all 639 scripts takes about 2 seconds, and writing and checking `tengoku-no-vinea` about 4, on the Mac.

### G. What goes away

- For AdvHD: every VNTextPatch call, the pinned copy of the tool folder, and the parsing of its output.
- VNTextPatch itself stays bundled for Yu-ris and Artemis. Its AdvHD code is then unused.
- The Yu-ris rewrite runs at the same time in another worktree and changes `yuris/adapter.py`. This part only stops
  importing `_nowrap_settings` from there. Whichever merges second removes it if nothing uses it.

## Limits

- **Versions 1 and 2 have no test game.** Their tables are copied unproven. If the counts at the end of the file mean
  something else there, their scripts are refused, not misread.
- **Saves hold a position in the script.** According to other people's notes on this engine, a save stores the byte where
  the script stood. A new patch moves the text, so an old save may continue at the wrong place. Today's patches have the
  same limit; it was never written down. The field check tries it.
- A patch built before this can still read `Up to date` on the Patch page.

## Not in this part

- **Hearts in English.** QC and Build refuse the game's heart and `♥` in a translation today, so a translated line that
  has one ships as Japanese. This part only keeps the hearts of untranslated lines. It needs an answer before `eromanga`
  is translated.
- `.lng` and Lua files, images with text, install, and the archive format.
- The same rule for unreadable scripts in other engines.

## Tests

A small helper builds `.ws2` files, so tests run on every machine with no game data. `fake_tool.py` and the test that runs
the bundled DLL go.

- **Reading:** cp932 and UTF-16, versions 1 and 3 (the message has one byte more), a choice screen, a leftover name, a
  name carried over a message with only codes, two names, a heart. Refused: an unknown opcode, a cut-short file, an address
  inside an instruction, a string that does not decode, wrong counts. At least one script comes out of an `.arc` whose
  stored counts are plain, so the test cannot share a mistake about them with the reader.
- **Reader choice:** each encoding picked, a tie with and without a stored reader, no script readable.
- **Import:** an unreadable script with lines stops it and leaves lines, staged files and the stored reader alone; a new
  one is listed; an old `.ws2.json` that says something else is ignored.
- **Extraction:** a broken index and a broken header of a known archive each fail the job; Stop leaves `dump/` as it was.
- **Writing:** longer and shorter text, addresses before, inside and after it, all four kinds (`01`, `02`, `06`, `E6`), an
  address of 0, a choice's own jump, nothing translated giving the same bytes, an untranslated heart kept.
- **Refusals:** a stale hash, a character the encoding lacks, and a written file with one address, one other value or one
  untranslated text changed, a lost `%K%P`, a lost `%LF`, or a real line break.

`tools/ws2_opcodes.py` gets no tests of its own; the gate runs it on the four programs.

## Gate before switching

On Windows, on copies, with a temporary `GT_CONFIG_DIR` and `GT_WORKSPACE`; the old side is a checkout of `main`.
`open_db` is never called on a live project.

1. **Reading:** the new extraction job runs on copies of the four games' archives and gives the same `.ws2` files as today.
   All 639 scripts give the same entries, and an import into copies of the four databases keeps every line and picks the
   same reader.
2. **Writing:** the four games exported through both writers from the same database copy. The old side runs script by
   script, because its export stops at `laf_00`. Decoded files may differ only in the space before line breaks of
   untranslated text, the `E6` addresses and untranslated hearts. `laf_00` exists only on the new side.
3. **Outside check:** VNTextPatch reads every new file and gives the intended text, and the check's own decoder finds
   every address right. Done twice: with today's English, and with a marker in every text of all 639 scripts.
4. `tools/ws2_opcodes.py` prints the same tables as the check for the four programs.

Any other difference stops the switch until it is explained.

## Field check

1. Import again on all four projects, with no job running on them: every line kept, none newly orphaned.
2. `tengoku-no-vinea`: Build and Install. Play `main_03` past line #10434, the first bad jump in the story, and `main_13`
   past #13680, where the installed patch repeats. Read a name box, a line with a break and a choice, and load a save made
   before.
3. `eromanga`, the cp932 side, never installed: type one test line in `02_01h`. Build, Install, and read it and an
   untranslated heart. Uninstall leaves the folder as it was; discard the test line.
4. `torikoifshirabe`: Build, Install and read one scene. Its installed patch is sound, so this can wait.

Until this is deployed, do not Build `tengoku-no-vinea`. Clearing the lines of `laf_00` would let the Build pass with the
broken jumps inside.

## Docs to change with it

`docs/known-limits.md` (the AdvHD part: the pinned-reader lines and the readers line go; the space line changes; saves,
versions 1 and 2, hearts in English, and `8C` to `8E` come in), `tools/README.md` (what uses VNTextPatch, and "Adding an
AdvHD opcode"), `AGENTS.md`.

## Left to the builder

File and function names, and how the reader, the writer and the check are split.

## Review

2026-12-25, by a separate reviewer against the code, VNTextPatch's source and the check data. The author confirmed the
main points before changing the spec:

- the two counts are scrambled in the files the reader gets; built as first written, it would have refused nearly every
  script with text;
- a broken archive is dropped before the job starts, so the first rule would have caught almost nothing;
- a heart in a translation is refused by QC and Build, so the spec no longer promises one;
- the space before a line break stays, because VNTextPatch's author added it for a reason;
- the Build check reads the entries back instead of comparing with the string the writer built;
- `8C` joins the opcodes left out, a tie keeps the stored reader, and the exact patterns are named;
- the gate runs the new extraction, and the field check runs Import again.
