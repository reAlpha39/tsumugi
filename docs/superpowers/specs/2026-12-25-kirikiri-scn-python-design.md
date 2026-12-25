# Kirikiri `.scn` scripts read and written in our own Python

Date: 2026-12-25. Status: approved by the owner 2026-12-25, after a review (see "Review"). Built 2026-12-25 on
`feat/scn-python`, merged, deployed and field-checked the same day (results in `AGENTS.md`).
Plan: `plans/2026-12-25-kirikiri-scn-python.md`.

## Goal

Import and Build of `.scn` no longer call VNTextPatch. Existing translations still match their lines with no new
extraction or import. Every written script is checked against its source before Build finishes. Yu-ris, Artemis and
AdvHD keep using VNTextPatch.

## What the check found (2026-12-25)

Done on copies in a Windows temp folder: all 926 staged `.scn` of the six games, 922 of them with text (109,423
messages). VNTextPatch wrote every script the way our Build calls it, and a separate strict decoder compared source and
result value by value.

**VNTextPatch damages no story text here.** With nothing translated, not one message changed in any game.

| Game | Scripts with text | Other changes |
|---|---|---|
| `dc5`, `dc5fl`, `dc5t4lm` | 395, 283, 59 | none |
| `doinaka`, `dracuriot` | 35, 7 | none |
| `jktm` | 143 | 15,344 empty name slots filled with a copy of the speaker's name |

**The three installed patches (`dc5`, `dc5fl`, `dc5t4lm`) are sound.** They changed only messages and speaker names, no
control code is lost, and every line's words match its text now or an earlier version of it. This was read from each
project's `build/` folder, whose hash equals the one recorded at Install; the game folders were not opened.

Three smaller faults exist:

- **Quote marks.** VNTextPatch turns our straight quotes into curly ones, and at the start of a row it picks the
  closing mark: `a simple / ’I’m glad,’`. About 178 installed lines show this (73, 52 and 53).
- **Choices with the same Japanese.** Within one script they all get the translation of the last one. Only `jktm` has
  such choices (26), and it has no build.
- **A broken script stops an import without a word.** VNTextPatch ends at the first script it cannot read, reports
  success, and leaves out every script after it. Tried with three scripts and the middle one cut short: only the first
  came back. None of the six games has lost a script this way.

So the rebuild is not urgent for the installed patches. It removes these faults, and a tool whose output nothing checks.

**Python can do it safely.** A throwaway reader gave the same entries as the stored VNTextPatch JSON for all 922
scripts. A throwaway writer that put every message and name back with its own text gave the same bytes for all 922.
With a marker in each of them, only those places changed, and VNTextPatch read all 922 files back exactly. For `dc5`,
reading, writing and checking took about one second each; VNTextPatch takes about 28 to write. No game has run a file
from this writer yet.

## Approaches

- **Python, rebuilding only what holds a changed string (chosen).** Everything else is copied byte for byte.
- **Python, writing the whole file again from its values.** More code, and every value type becomes a risk.
- **Rust (`emote-psb`).** Another program to build and ship, for a job Python does in a second.

BGI's "append and move one address" does not work alone: a `.scn` stores a string's number in as few bytes as it needs,
an empty name slot has no room for one, and equal values share one place in the file.

## Decisions

### A. Reading

- The reader follows VNTextPatch's order and its rules for names, languages and choices
  (`KirikiriScnScript.GetPsbStrings`), so entries and `source_hash` stay equal.
- It reads plain `PSB` and compressed `mdf`, versions 2 and 3, with the sections in the one order all 926 files have.
  Every offset and count is checked against the file's size, so a file that was cut short is never half read. Anything
  else is unreadable: another version, scrambled offsets, another section order, broken data. VNTextPatch's library also
  knows versions 1 and 4; none of our games use them, so they wait until one does.
- **An unreadable script never costs translations.**
  - If the project already has lines from it, the import stops, names the script and the reason, and changes nothing.
    Leaving the script out would orphan its lines, and an import never matches orphaned lines again.
  - If it is new to the project, the import goes on and lists it, as for BGI. The reason goes to the server log.
  - If no script gives any text, the import fails.
- Export reads the staged `.scn` itself and checks each line's stored hash against it (`StaleExport`, as today). New
  imports stop writing `<name>.scn.json`; existing ones are ignored.

### B. Writing

- New strings go at the end of the string table. Only the lists and dictionaries on the way to a changed string are
  rebuilt.
- Only translated lines are written. Untranslated ones stay exact, empty name slots included, and so does the name of a
  translated line whose speaker has no English name.
- A name goes where VNTextPatch puts it today:
  - with a language list (all games but `jktm`): that language's display name if it has one, else the internal name;
  - without one (`jktm`): the display name, filled in if it was empty.
- A choice is also written to its copy in `selectInfo.select` at the same position, when that copy holds the same
  Japanese. `jktm` has 32 scenes with such copies; VNTextPatch reaches them by accident. Each choice keeps its own
  translation.
- Any resources after the strings move by a multiple of 16 bytes, so they stay aligned. None of the 926 files has one.
- Version 3 gets a new header checksum; version 2 has none.
- The result is a plain `PSB`, as today, also for a compressed source. The three installed patches prove games load it.

### C. Quote marks

**Curly quotes stay, so the games look as they do now, and the start of a row gets the opening mark** (owner, 2026-12-25).

The rule moves into our code, for `.scn` messages and choices. Names are written as they are, as today. In this order:

1. `'` at the start, after a space or after `"` becomes `‘`; every other `'` becomes `’`.
2. `"` at the start or after a space becomes `“`; every other `"` becomes `”`.

Marks inside a control code are left alone, `[...]` included, which our own list of codes in `scn.py` leaves out. The
one change is that "the start" also means right after a row break (`\n`). Without that change, a copy of the rule gave
exactly the text of all 78,844 installed messages.

The change turns 185 marks in the three patches: 178 become right, and 7 become wrong, all shortened words such as
`’bout`. Some marks are wrong today and stay so: a shortened word after a space (39), and a quote right after a dash (2).

Not chosen: writing the straight quotes we store. That is simpler, but changes the look of most lines.

VNTextPatch also drops empty rows. Our wrap makes none, and no translated line in the five translated games has one, so
that rule is not copied.

### D. Every Build checks its own output

After writing, each script is opened again and compared with its source. Build is refused with the script's name unless:

- every translated message, name and choice, with the choice's copy in `selectInfo`, holds exactly the text we meant to
  write (a translation equal to its Japanese is fine);
- every other value, the names table, the old strings and any resources are the same as in the source.

This check trusts our reader. That the reader itself picks the right places is what the gate proves, with VNTextPatch as
the outside check.

Parts with identical bytes are skipped, which is why this is fast. On four games it gave the same answer as the full
comparison, for every script.

### E. What else stops using VNTextPatch

- `script_check.py`, which tests extracted `.scn` before they reach `dump/`, uses the new reader and passes, as
  today, when at least one script gives text. `cxdec_extract.py` no longer requires the tool.
- `psb_scene_name` in `extract_checks.py` uses the new module instead of its own small PSB reader.
- The extraction agent's instructions may still offer VNTextPatch as a way to look at a `.scn`, but stop saying the
  importer uses it.
- `scn.py` keeps what other engines import from it (`run_tool`, `VNTEXTPATCH`, `insert`, `entry_hash`).

## Not in this part

- **Which name slot we write.** For most lines VNTextPatch overwrites the character's internal name (`創眞`), while the
  official English of `doinaka` and `dracuriot` fills a separate display name. Whether this affects anything in a game,
  such as voice settings per character, is unknown.
- **The text length stored beside each message.** It stays at the Japanese length, as today. Official English stores
  its own. In `dc5` and `dc5fl` two more Japanese copies of the message follow it, which look like the ones for speech
  and search (`speechtext`, `searchtext` in choices). They stay Japanese too. What the game uses any of these for is
  unknown.
- **`dc4fd`.** Its 215 staged `.scn` are still scrambled, so neither reader can read them. In 192 of them, undoing one
  repeated byte gives a normal header. That is a lead, not a plan.
- **`runLineStr`** in `jktm`, which repeats a choice's Japanese. VNTextPatch leaves it, and so do we.
- **The same orphaning risk in other engines.** BGI, for one, also goes on without a script it cannot read, even when the
  project has lines from it. Worth its own fix.
- `.ks` files, `.xp3` packing, install, and the other engines.

## Tests

- A small test helper builds `.scn` files, so tests run on every machine with no game data. `fake_vntextpatch` loses
  its `.scn` part.
- Reading: name in each slot, no name, language lists, choices, `mdf`, version 2 and 3, an unreadable script beside a
  good one, a cut-short file, another version, and a folder where none can be read.
- Import again: a script with translations that became unreadable stops the import, and lines and staged files stay.
- Writing: an empty name slot, a string number that needs one more byte, two messages sharing one text with only one
  translated, two choices sharing one text, a choice with its copy, a resource after the strings, a translation equal to
  its Japanese, nothing translated giving the same bytes.
- Refusals: a stale hash, and a written file with one other value changed.
- Quotes: start of line, start of row, inside a control code and inside `[...]`, an apostrophe, a name with one.

## Gate before switching

On Windows, on copies, with a temporary `GT_CONFIG_DIR` and `GT_WORKSPACE`; the old side is a checkout of `main`.

1. **Reading:** all 926 scripts give the same entries, and an import into copies of the databases keeps every line.
2. **Writing:** the five translated games exported through both writers from the same database copy. Decoded files must
   match except for row-start quotes. `jktm` has no translations, so it uses markers: untranslated name slots stay
   empty, equal choices each keep their own, and all 119 copies in `selectInfo` match their choice.
3. **Outside check:** VNTextPatch reads the new files and gives the intended text.

Any other difference stops the switch until it is explained.

## Field check

1. `dc5`, never from `dc5v2`: Build and Install, then read a normal line, a name box, a choice, a row that starts with a
   quote, and a save made before. Uninstall leaves the folder as it was; Install again to play.
2. `dc5t4lm`, for the KrkrPatch route: a few lines. `dc5fl`, never from `dc5fl-test`, needs only a new Build and
   Install.
3. `jktm`, the only version 2 game, never built so far: type a few test lines, one of them a choice, then Build, Install
   and read them. Uninstall and discard the test lines.

Besides the quote marks, the new builds bring lines edited since the installed ones: 576 in `dc5`, 2,634 in `dc5fl` and
17 in `dc5t4lm`.

## Docs to change with it

`docs/known-limits.md` (the Kirikiri import line, and that the Patch page does not notice a new writer: a patch built
before can still read `Up to date`), `tools/README.md`, `AGENTS.md`.

## Left to the builder

File and function names, and how the reader, the writer and the check are split.

## Review

2026-12-25, by a separate reviewer and by the author, against the code, VNTextPatch's source and the check logs. Changed:

- a script that becomes unreadable can no longer cost its translations;
- the quote rule, the three places a name can go, and the choice copies in the Build check are written out;
- limits on versions, section order and resources are stated;
- `jktm` joins the field check, because no version 2 script would have been played.

Five figures had no saved log. They were measured again and hold.
