# BGI font size: wrap and box checks per line, and a smaller font as the last resort

Date: 2026-12-19. Status: reviewed (opus, approve with changes; changes applied, see "Review").

## Problem

Found on `one-night-after` (BGI): `prologue_01.bgi` line 73 (a shout) runs out of the message box in game. The English
shows on three rows and the third is cut in half.

The game changes the font size from the script's code, not from the message text. Just before line 73 the script calls
`_Font(45, 0, 0, -1)`, and after it `_Font(0, 0, 0, -1)` (0 is the game's default size). Bytecode, from our own walk
of `source/prologue_01.bgi`:

```
push 45; push 0; push 0; push 1; 0x0021 (neg); push "_Font"; 0x001C (call)    ← size 45
push "主人公（名）"; push "「何が春の先取りじゃ！　12月だぞ！　\n　季節感ぶっ壊すんじゃねぇ！！」"; 0x0140
...
push 0; push 0; push 0; push 1; 0x0021; push "_Font"; 0x001C                  ← back to the default
```

Our export wraps every BGI message at the project's box width (`chars_per_line` 48, `lines_per_box` 3), measured at
the default size. At 45 a row of 48 characters is wider than the box, so the game breaks it again, and the box holds
fewer rows. QC's `BOX_OVERFLOW`, the Auto-fix and Escalate prompts and the Scripts game-window preview cannot see
this either. The patch keeps the `_Font` call (we only replace strings), which is right: the size is the scene's
emphasis.

Measured across the game's 160 scripts: 79 scripts and 574 messages show at a size other than the default. Sizes
seen: 45 (154 calls), 65 (106), 50 (89), 62 (75), 55 (75), 60 (27), and 24 to 75 for the rest.

The default size is not written in any readable file: the system programs in `sysprg.arc` are bytecode with no names,
and the config is in the binary save data. It is set per project (decision A).

## Decisions

### A. A project setting: the game's default font size

- New parser setting `bgi_default_font_size` (int, unset by default), declared on `ParserConfig`, shown in
  Settings > Text box for a BGI project only, beside Characters per line and Lines per box.
- Unset: nothing below applies; wrap, QC, prompts and preview behave as today.
- Changing it needs no new code path: a `parser_config` PATCH already re-runs QC on every translated line
  (`api/projects.py`), and the pipeline's mid-run settings check already compares `parser_config`.
- The owner measures it once (field check step 1).

### B. Read each message's font size on import

- A new module `app/engines/bgi/fonts.py` walks a script's code and rebuilds VNTextPatch's own message order, as
  upstream `EthornellV1Disassembler` produces it: `0x0003` pushes a string; `0x001C` pops one as internal (a
  `_SelectEx` call starts a choice screen); `0x0140` and `0x0143` pop the message, then the name if one is left (an
  empty string is internal); `0x0160` pops every pushed string as choices; `0x007E`, `0x007F` and `0x00FE` clear the
  stack. Sidecar entry *i* is the *i*-th non-internal message event (`JsonScript` folds a name into the next message).
  On `prologue_01` this accounts for 1,131 entries against 1,125 `0x0140` calls.
- Measured 2026-12-19 with a prototype of this walk (push, `0x1C` with `_SelectEx` taking the stacked strings as
  choices, `0x0140`/`0x0143`, `0x0160`, the three stack clears) over `one-night-after`'s 118 scripts that have a
  sidecar: 117 give exactly the sidecar's entries, text for text; `op_skip` gives 4 events against 10 entries and
  falls under the gate below. `prologue_01` entry 73 comes out at size 45.
  The implementation's walk matched all 118 scripts, `op_skip` included (read-only sweep on the Windows box, 2026-12-19); the prototype's 4 events against 10 entries on `op_skip` came from the prototype.
- The walk tracks the current size. Only the exact sequence `push n; push; push; push 1; 0x0021; push "_Font";
  0x001C` sets it to `n` (0 is the default). Any other `_Font` call sets it to unknown until the next recognised call,
  and is logged. A script starts at the default. A message takes the size current at its display opcode; a choice
  takes none.
- Gate: if the walk's message count differs from the sidecar's length, or the walk meets an opcode the table lacks,
  that script gets no sizes and one `logger.warning` line (BGI import is not a job; this is how its unreadable list
  is reported today, `adapter.py`).
- The opcode table moves from `tools/bgi_opcodes_table.json` into the backend as package data, and
  `tools/bgi_opcodes.py` (`TABLE_PATH`, `--update`) and `tests/test_bgi_opcodes_tool.py` point at the new place. One
  copy only.
- `ExtractedMessage` gains `font_size: int | None = None` (frozen and shared; other engines leave it None). The BGI
  import sets it to the literal argument (null for 0, a choice or unknown).
- New column `Line.font_size` (int, null). The importer writes it on **every** import, for kept, moved and new lines
  (`importer._match_file`), because it comes from the code, not the text. `api/projects.py` `_apply` re-runs QC on
  lines whose `font_size` changed, as it does for a changed source.
- The value stored is the literal argument; it is compared with `bgi_default_font_size` only when used, so changing
  the setting leaves nothing stale.
- Execution order is the code's order; a jump into the middle of a `_Font` stretch from elsewhere is not followed
  (`docs/known-limits.md`).

### C. The line's box everywhere the project box is used today

- One function `box_for(chars_per_line, lines_per_box, default_size, font_size) -> (width, rows)`:
  `width = floor(chars_per_line × default / size)`, `rows = floor(lines_per_box × default / size)`, each at least 1.
  It returns the project box when `font_size` is null, the default is unset, or `font_size <= default`: a smaller
  font never widens the box (line spacing at small sizes is not measured).
- QC: `run_qc` gains a `font_size=` keyword, passed the way `line_type=` is; the default size comes from the
  `ParserConfig` `run_qc` already receives, so `QcEnv` is unchanged. `BOX_OVERFLOW` checks against `box_for`. Every caller passes `line.font_size`: `apply_qc`,
  the Fluency guard (`fluency.py`), `escalate_apply.py`, Auto-fix acceptance (`autofix.py`, both calls), the Re-check
  preview (`qc/recheck.py`), and any other `run_qc` caller the plan finds.
- The `BOX_OVERFLOW` message carries the width when the size is not the default:
  `Wraps to N rows of W characters, the box holds M at font size S`. It reaches Auto-fix through the issues it already
  sends; `_issue_id` ignores the message for this rule, so progress checks are unchanged.
- Escalate handles one line per request, so its `{{box}}` is that line's box. Auto-fix's chunk-wide `{{box}}` stays
  the project box; the issue message gives the line's own width and rows.
- The Scripts game-window preview (`api/lines.py` `_preview`) wraps and counts rows with the line's box, so "Fits the
  game window" is right for both the stored and the live preview.
- The BGI export wraps each message at the box of the size it will be drawn at (D decides that size).
- Choices are not wrapped by size.

### D. Last resort: a smaller font for a message that still does not fit

- At Build, before wrapping: for each recognised `_Font` call above the default, take the messages it covers (up to
  the next `_Font` call). A message "fits" a size when its translation, wrapped at `box_for(size)`, has no more rows
  than `box_for(size)` allows. If every covered message fits the original size, nothing changes. Otherwise the target
  is the largest size from the original down to the default at which every covered message that fits at the default
  also fits. A message that does not fit even at the default is left out of that choice; it overflows as any long
  line does today, and QC shows it.
- The export then wraps each covered message at `box_for(target)` and writes the target into the `_Font` size operand
  of the staged copy of the source, before `insertlocal`. This needs the BGI export to receive unwrapped bodies, each
  message's size, and the box settings: today `collect_exports` wraps and `export_scripts` gets only
  `parser_config`; the plan changes both for BGI only.
- Why the operand can be written in place: upstream `EthornellScript.WritePatched` copies the file up to the end of
  the code section and patches only string operands, and the fork's BGI patches touch only the disassembler's opcode
  table. So the operand sits at the same offset in the output.
  - Before writing, the export checks the 4 bytes at that offset hold the original size, and after `insertlocal` it
    reads the new size back from the written script; either mismatch refuses the Build naming the script (the walk
    read the same staged file, so a mismatch means the file or the tool changed under us).
  - A Windows-only test with the real DLL (like `tests/engines/bgi/test_bundled_opcodes.py`) writes longer strings
    and a changed `_Font` operand, then checks the code bytes are unchanged apart from string operands and that
    operand.
- The build record and the Build reply gain `font_lowered: int` (messages drawn smaller); the Patch page shows after a
  Build `N messages are drawn at a smaller font so the text fits the box.` (`1 message is drawn ...`). The count is every translated message under a lowered call, not only the ones that overflowed. The detail goes to the server log.
- QC keeps the original size: such a line keeps its `BOX_OVERFLOW` warning and stays `drafted`, which exports. So
  Triage still lists a line the Build fixed with a smaller font (`docs/known-limits.md`).

## Not in this part

- Kirikiri `[font size=…]` and other engines.
- Reading the default size from the game files.
- Following jumps when tracking the size.
- A larger box for sizes below the default.

## Tests

- `fonts.py`, on synthetic scripts built with the BGI test helpers: `_Font(45…)` before a message and `_Font(0…)`
  after give that message 45 and the next null; a name before a message does not shift the index; `0x0143`, a choice
  screen and a stack clear are counted as VNTextPatch counts them; an unrecognised `_Font` call gives null until the
  next one; a count mismatch or unknown opcode gives no sizes and a warning. And on the real `prologue_01` source if
  the test machine has it (`local.env`, as the Hibiki real-game tests do): 1,131 events, entry 73 at 45.
- Import: lines get `font_size`; a re-import of an unchanged source writes it onto kept lines; a changed size re-runs
  QC on that line.
- `box_for`: 48 × 3 at default 36 and size 45 gives 38 × 2; size 24 or 36 gives 48 × 3; no default gives 48 × 3.
- QC: a size-45 line overflowing 38 × 2 is flagged by `apply_qc`, by the Re-check preview and by the Auto-fix
  acceptance check alike, with the new message; a default line is unchanged.
- Preview: `_preview` of a size-45 line reports rows against 2.
- Escalate: the request's box for a size-45 line is 38 × 2.
- Last resort: a stretch with one message that fits at 50 but not at 65 is lowered to the largest fitting size and
  wrapped at that box; a message that fits nowhere is left out of the choice; a call at or below the default is left
  alone; a pre-write or read-back mismatch refuses the Build; nothing changes when `bgi_default_font_size` is unset; the
  Windows-only real-DLL test above.
- Frontend: the setting shows for a BGI project only; the Build outcome shows the lowered count.

## Field check

On `one-night-after`:

1. Measure the default: compare characters per row on a full default-size line and on line 73 in a screenshot;
   default = 45 × (characters per row at 45 ÷ characters per row at default). Cross-check: line 73's box at 45 should
   hold floor(3 × default ÷ 45) rows; "the third row cut in half" means about 2.4, so the default is about 36. Set
   `bgi_default_font_size`.
2. Re-import (reads `extracted_dir`, no re-extraction) so lines get `font_size`; Re-check QC preview, then Re-check.
3. Run Auto-fix on the lines QC flags; Build; read line 73 and three other shout lines in game; one lowered font if
   the build reports one.
4. The Text box setting, the Scripts preview of line 73 and the Patch page in Light and Dark at 896 and 1440 px.

## Known limits to record

- The default size lives in the save data, so if the player can change the text size in game, every box shifts.
- Jumps into a `_Font` stretch are not followed.
- A line lowered by the Build keeps its QC warning and stays in Triage.

## Review

Opus review 2026-12-19, verdict approve with changes. Applied: the per-line box reaches `run_qc` and every caller
(Fluency guard, Escalate apply, Auto-fix acceptance, Re-check preview), not only `apply_qc`; the importer writes
`font_size` on every import, including kept lines, and QC re-runs when it changes; the sidecar is aligned by
rebuilding VNTextPatch's own message events (upstream `EthornellV1Disassembler`), not by text; only the literal
`_Font` sequence is recognised; the size is taken at the display opcode; choices get none; the in-place operand
write is backed by upstream `WritePatched` and checked by bytes, with a Windows-only real-DLL test; the target size
is chosen before wrapping, so the text is wrapped for the box it is drawn in; a hopeless message is left out of the
choice; sizes below the default never widen the box; a mismatch refuses (amended while planning: the walk reads the very file it patches, so a mismatch is a fault, not a case to ship past); the
`BOX_OVERFLOW` message carries the width for Auto-fix, and Escalate and the Scripts preview use the line's box; one
copy of the opcode table; the Patch page shows a count, not links; "or Rescan" dropped from the field check.
