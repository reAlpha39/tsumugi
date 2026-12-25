# BGI scripts read and written in our own Python

Date: 2026-12-25. Status: approved by the owner 2026-12-25, after a self-review (see "Review"). Built the same day on `feat/bgi-python-scripts`; the gate passed; deployed and partly field-checked the same day (`AGENTS.md` lists what is left).

## Problem

**Every BGI patch we build today damages part of the text.** Some messages hold the two bytes `FF 01`, a mark of the
game's own that we carry through translation untouched. VNTextPatch cannot write it back: it writes `81 01 01`
instead. It rewrites every string of a script it touches, so untranslated messages are damaged too.

Measured on the Windows box on 2026-12-25, read-only:

| Project | Messages with `FF 01` | In the current build |
|---|---|---|
| `one-night-after` | 758 of 37,159, in 50 of 118 scripts | all 758 hold `81 01 01` |
| `3pairfd` | 261 of 4,345, in 9 of 30 scripts | none left in the 3 built scripts that had it |
| `hpywkd` | 221 of 35,455, in 7 of 151 scripts | no built script has one |

The patches of `one-night-after` (118 scripts) and `3pairfd` (3 scripts) are installed in their games now.
`one-night-after-orig` holds the same damage in its build and points at the same game folder, with nothing installed
from it. No extracted message in our Yu-ris and AdvHD projects holds a byte of this kind; Artemis and Kirikiri `.scn`
were not scanned.

Most are in h-scenes, after っ, … or ！ and near the end of the line. What the mark does, and what the game shows for
`81 01 01`, has not been looked at in a game.

VNTextPatch is also the wrong place to keep fixing this. It is C#, archived upstream, and needs a Windows rebuild for
every change. Three of our seven patches to it are for BGI, and `fonts.py` already walks the same bytecode in Python.

## Goal

BGI scripts are read and written in Python, in the server process. The text we import stays exactly the same, and a
build changes only what we translated.

## Approaches

- **Python in the server (picked in conversation, 2026-12-25).** The walk exists, tests run on any machine, and an
  opcode is added by editing one JSON file. A throwaway version read all 299 stored scripts (76,959 messages) with
  results equal to VNTextPatch's JSON, in under 5 seconds.
- **Rust.** Another program to build and ship, for a job Python does in seconds.
- **Keep VNTextPatch and patch its encoder.** The smallest change, and it fixes the mark. Every later BGI fix still
  needs a C# rebuild on Windows.

## Decisions

### A. One module reads and writes: `engines/bgi/script.py`

- `read(data)` returns the messages in VNTextPatch's order. Each has its raw bytes, its name or names, and the offset
  of each string operand. The `{name?, names?, message}` entries made from it are equal to today's, so `source_hash`
  and every translation survive.
- It follows VNTextPatch's rules where the bytecode is odd: a call with nothing pushed is skipped, a message with
  nothing pushed makes the script unreadable, and a name before an empty message goes to the next message.
- It decodes with Python's `cp932`, which turns `FF` into `U+F8F3` and back.
- An unknown opcode raises an error with today's wording: `Opcode 0x020D at 0x724 is not in the operand table`.
  Truncated code is an error too, and so is a bad address or an unterminated string, but only for a string we need (a
  message, a name, a choice or a called function's name). A script with an error is reported as unreadable, as today,
  and never ends the job. So is a script whose header names another version.
- `fonts.py` uses this walker instead of its own and still returns None, with its log line, for a script it cannot
  walk. The sizes it finds in the three games must not change.

### B. The writer appends; it does not rebuild

- The original file is kept byte for byte. New strings go at the end, and only the address operands of translated
  messages and names are changed to point at them, plus a lowered `_Font` size, as today. The old Japanese strings
  stay in the file, unused. If a file does not end in a zero byte, one is added first; all 299 scripts do.
- Many messages share one string (1,363 in `one-night-after`). Each message has its own operand, so translating one
  leaves the others alone.
- A message with several names keeps its Japanese names. None of the three games has one.
- This keeps `FF 01` and every untranslated line exact. It is also safer where an opcode's operand shape is inferred:
  an address we do not recognise still points at the right text.
- A fully translated `one-night-after` should grow by about 11% (about 2 MB over 118 scripts, estimated from its
  current English); today's build grows by 1%. VNTextPatch already changes the size of the string area and those
  patches run, so the risk is small, but the game must confirm it.
- VNTextPatch reads such files correctly. A throwaway writer replaced every second message in all 299 scripts, and
  `extractlocal` read back exactly the intended text and names, with all 1,240 marked messages intact.
- The writer adds no wrapping of its own. VNTextPatch drops an empty row; ours keeps it. Our wrap never makes one, so
  this matters only if a translation holds one itself.

### C. Every build checks its own output

After writing, each script is read back, and the build is refused with the script's name unless:

- each translated message and name equals the intended bytes, and every other one equals the source's;
- every original byte outside the changed string and `_Font` operands is the same.

This takes over from `_check_fonts` and the "VNTextPatch wrote no ..." check. Before writing, the entries walked from
`source/<name>.bgi` must equal its stored JSON. If not, the build is refused as stale, and the Patch page offers
Extract again.

### D. Files on disk stay as they are

Extraction still writes `<entry>.bgi` and `<entry>.bgi.json`, and GARbro still unpacks the archives. Existing projects
need no new extraction or import. `markup.py` keeps masking the mark as `[Tn]`, because the translator must still keep
it and stored translations already hold it that way.

Stop still works between GARbro calls and before anything is copied to `dump/`. Reading the scripts takes seconds, so
it has no Stop of its own.

### E. What stops using VNTextPatch

- The BGI extraction job no longer requires it. Its step text, log lines and `BGI_INTRO` on the import panel stop
  naming it.
- `opcodes_table.json` becomes the source of truth. `tools/bgi_opcodes.py` keeps its walk and `--solve`; `--update`,
  `--source` and `VNTRANSLATIONTOOLS_DIR` go.
- The bundled DLL and all seven patches stay as they are: Kirikiri `.scn`, Yu-ris, Artemis and AdvHD use it.

## Not in this part

- The 2,262 characters the build refuses (such as `〜` U+301C). The limit exists because of VNTextPatch, but QC and
  the other Shift-JIS engines share it, so loosening it for BGI is a separate change.
- Older scripts without a `BurikoCompiledScript` header, which extraction skips today.
- Reading or writing the `.arc` archives, and proving the inferred operand shapes.
- The other engines that use VNTextPatch.

## Tests

- The two real scripts in `tests/fixtures/bgi/`: entries equal to the stored VNTextPatch JSON. Neither holds `FF 01`,
  so that case uses a script from the test helpers.
- Writing: a translated message with its mark, an untranslated one with its mark, a name, a choice, a text shared by
  two messages with only one translated, a lowered font, a file without a final zero byte, and nothing translated
  giving the same file back.
- Refusals: unknown opcode, truncated code, a bad address in a message, a stale JSON, a read-back that differs. A bad
  address in a string we never read is not one.
- `fake_bgi_vntextpatch.py` goes. The helpers' `EMPTY` and `BROKEN` scripts are not real bytecode, so they become real
  small scripts. `test_bundled_opcodes.py` and `test_bundled_fonts.py` run the DLL for BGI; their cases move to the
  Python module and run on every machine. The tests in `test_bgi_opcodes_tool.py` for `--update` and its source go.

## Gate before switching

On the Windows box, on copies, with the game folders only read. The old side is a checkout of `main`; both use a
temporary `GT_CONFIG_DIR` and `GT_WORKSPACE`, so nothing opens a live project's database.

1. **Reading.** Extract all three games from their archives with the old and the new reader. Entries, scripts without
   text and unreadable scripts must match. The comparison above covered only scripts with text: `one-night-after` has
   160 scripts and 118 are stored, so the rest are untested.
2. **Writing.** Export the same copy of `one-night-after` through both writers and read both back. Messages and names
   must match except where the source holds `FF 01`, and there the new one must hold it. Lowered font sizes must match
   too. Take the copy with SQLite's backup from a read-only connection, since a plain file copy can miss recent
   writes, and never Install from it: its game folder is the real one.
3. **Independent read.** Run `extractlocal` on the scripts the new writer made in step 2 and compare with the intended
   text. The check in decision C uses our own walker, so it cannot notice the walker's own mistake.

Any other difference stops the switch until it is explained.

## Field check

On `one-night-after`, never from `one-night-after-orig`:

1. With the current patch, look at one line with the mark in `ran_a_01` or `nana_a_05`.
2. Uninstall, and look at the same line in Japanese. This is the only way to know what the mark should look like.
3. Build and Install, then look at it again. The Patch page will say `Up to date` before the Build, because it tracks
   the translations, not the code that writes them. Build works anyway.
4. In the new patch: a normal line in `prologue_01` (the largest script), a name box, a choice, a line whose font was
   lowered, and a save made before the change.
5. Uninstall leaves the game folder as it was. Install again to play.

`3pairfd` needs a new Build and Install too.

## Docs to change with it

`docs/known-limits.md` (the BGI extraction and 2,262-character lines), `tools/README.md` (adding an opcode),
`AGENTS.md`, `local.env.example`, and the note in `markup.py` that says the mark is written as `?`.

## Left to the builder

Names and types inside `script.py`, how the tests are split, and whether the reader and writer end up in one file or
two. `engines/artemis`, `yuris`, `siglus` and `advhd` import helpers from `engines/bgi/extract.py`
(`subprocess_run`, `_list`, `_extract`, `_local`, `Run`); those must keep working.

## Review

Self-review 2026-12-25 against the code, VNTextPatch's source and the 299 stored scripts. Changed: bad addresses are
errors only for strings we use, since VNTextPatch does not read the others when it extracts; its rules for odd
bytecode are written down; the missing final zero byte, shared strings and several names are covered; the growth
figure uses real translations, not short test lines; the gate says how to run both writers without touching live data;
the field check sees the original line first; and VNTextPatch checks the new writer from outside. Checked and fine:
every message survives decoding and encoding unchanged, no string lies outside the string area, and nothing follows it
in any script.
