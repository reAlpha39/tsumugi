# AdvHD: one pinned script reader per game

**Date:** 2026-11-06
**Status:** spec, not planned
**Test games:** Toriko no Shirabe (`torikoifshirabe`, the build that fails), 虜ノ桜 (`toriko`), Ore no Ue de Agaku
(`E:\Sharing\[v24084] Ore no Ue de Agaku Rokunin no Togime\…`, no project), eromanga (`eromanga`, the control)

## Intent and why

VNTextPatch has six AdvHD script readers: disassemblers V1, V2 and V3, each with cp932 strings and, since our
`tsumugi/advhd-wide-strings` change, with UTF-16LE strings. `AdvHdScript.Load` tries them in that order (cp932 V1, V2,
V3, then UTF-16LE V1, V2, V3) and keeps the first that reaches the end of the file without throwing. A reader that
reaches the end is not necessarily the right one: several opcode tables can walk the same bytes to the end and see
different instructions. That fails in two places.

1. **The build's read-back refuses a correct script.** `torikoifshirabe`'s Build stops with "VNTextPatch wrote 101 of
   106 entries of RIO1/scene_A15.ws2". The original reads only with cp932 V3. The written script still reads with V3
   (106 messages, every translation in place), but the English changed its bytes so that V2 now also reaches the end,
   with 101 messages. The read-back takes V2 and the build refuses.
2. **The import can lose lines today.** Where several readers accept an original and disagree, the first may be the
   one that reads less.

Measured 2026-11-06 with a Python port of the three opcode tables, which reproduces VNTextPatch's counts (151 of 151
虜ノ桜 `Scn.arc` scripts, 114 and 223 messages in the two Task 7 scripts):

| Game | Originals whose accepting readers agree | Disagree | No text or unreadable |
|---|---|---|---|
| eromanga | 26 | 0 | 48 |
| Toriko no Shirabe | 23 | 0 | 60 |
| Ore no Ue de Agaku | 171 | 6 | 100 |
| 虜ノ桜 | 168 | 1 | 106 |

Of the seven that disagree, three have a first reader that reads fewer messages than a later one: Ore no Ue
`p0001` (cp932 V1 40, V3 41) and `p0004_02_1` (52, 53), and 虜ノ桜 `T26_s1_03` (UTF-16LE V2 189, V3 191). The other
four (Ore no Ue `p_select_02`, `_03`, `_05`, `_06`) read 5 messages in every cp932 reader and 4 in every UTF-16LE one,
so the first reader already reads the most. Whether the extra messages in the three are real text has not been
checked. Of the 26 scripts the three projects export today, one (`scene_A15`) is read back by a different reader than
its original.

A game is built by one engine version, so all its scripts share one reader. Pinning that reader for every VNTextPatch
call on the game removes both failures at their root, instead of guessing per file.

## What this part decides

### The fork: a setting that pins the reader

- A new `VNTextPatch.exe.config` setting, `AdvHdReader`. Empty (the default, and what the bundled config ships)
  keeps today's first-that-reaches-the-end order, so other engines and an unpinned call are unchanged. A value of
  `cp932-1` … `cp932-3` or `utf16-1` … `utf16-3` makes `Load` use that reader only; a script it cannot read fails with
  `Failed to read file`, as an unreadable script does now.
- Unpinned, `Load` tries all six readers instead of stopping at the first, and writes one line per script naming
  every reader that reached the end, the first of them marked as the one used. Tsumugi reads that line. The line goes
  to standard output with the file name, in a fixed format the plan pins, so the existing `_tool_message` filtering
  still finds the tool's own error lines.
- Branch `tsumugi/advhd-pinned-reader` from `tsumugi/advhd-two-opcodes`. `tools/README.md` gains an "Our change"
  subsection, as Task 7 did.

### Tsumugi: find the game's reader at extraction, then use it everywhere

- **The extraction job** (`app/advhd_extract.py`, `engines/advhd/extract.py`) runs its one `extractlocal` per script
  unpinned, as now, and collects each script's accepting readers from the new output line. The game's reader is the
  one every script accepted by exactly one reader agrees on. If those scripts name two different readers, the job
  fails naming the scripts and the readers; it does not guess. If none exists (every script with text is ambiguous),
  the reader is the first one in VNTextPatch's order (`cp932-1` to `utf16-3`) that accepts every script with text,
  which is the reader the tool picks today, and the job log says it is a fallback, not measured; with no such reader,
  or no script with text, the job fails naming the scripts and readers.
  Every script whose first reader is not the game's reader is extracted again with the game's reader pinned, and a
  script the game's reader cannot read is reported unreadable, as now. The job log names the reader and the scripts
  read again.
- **The reader is stored** in `Project.parser_config["advhd_reader"]`, the way the Siglus const profile is stored,
  and declared on `ParserConfig`, so every route that reads the config still works.
- **Export and the read-back** pin it: `_nowrap_settings` already copies the tool folder and rewrites
  `MonospaceCharactersPerLine` in the copy's config, and the AdvHD export sets `AdvHdReader` in the same copy. Both
  `insertlocal` and the read-back `extractlocal` then use the game's reader. The read-back check itself is unchanged.
- **A project extracted before this part** has no `advhd_reader`. Its Build fails with the message "extract again",
  as a part-1 project without `archives.json` does now (424). Re-extraction keeps translations (`importer.py`), and
  lines that a better reader finds come in as new lines.

## What it does not change

- Other engines and the bundled config's default: the setting is empty unless the AdvHD export or extraction sets it.
- The archive container, markup masking, build, install and uninstall.
- Tsumugi gets no disassembler of its own; the Python port stays a measuring tool and is not shipped.

## Checks before the plan's later tasks

1. **Task 0, measure:** for `p0001`, `p0004_02_1` and `T26_s1_03`, dump the messages that only the later reader finds
   and confirm they are real lines of the scene (Japanese prose or dialogue, in story order) and not bytes misread as
   text. If they are not, stop: the game's-reader rule would then add junk lines, and this spec needs revising.
2. Confirm on the four games that the unambiguous scripts agree on one reader each (the port predicts cp932 V3 for
   Toriko no Shirabe and UTF-16LE V3 for 虜ノ桜; eromanga and Ore no Ue are not yet measured).

## Field check

- `torikoifshirabe`: extract again (log names cp932 V3; translations kept), then Build succeeds with `scene_A15`
  included.
- `toriko`: extract again; `T26_s1_03` gains its 2 lines; translations kept.
- `eromanga`: extract again; the line count stays 4,636; Build, Install and Uninstall as before (`Rio1.arc` back to
  `D77ADB15…`).
- A project for Ore no Ue de Agaku is not required; the measurement covers it.
- Backend suite, with tests for: a pinned reader in the export's config copy; extraction picking the reader from
  unambiguous scripts; failing when they disagree or when none is unambiguous; re-extracting a script read by a
  different first reader; Build refusing a project without `advhd_reader`.
