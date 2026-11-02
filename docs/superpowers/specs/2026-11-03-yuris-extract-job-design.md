# X7: Yu-ris extraction as a job (one "get the raw scripts, then import" model for all three engines)

Date: 2026-11-03. Extends the Yu-ris engine part (`2026-11-01-yuris-engine-design.md`) and applies X6
(`2026-11-02-bgi-extract-job-design.md`) to Yu-ris. Only what changes is stated here.

## Why

Since X6, Kirikiri and BGI get their raw scripts the same way: a job with a live log and Stop leaves the scripts in
`dump/`, sets `extracted_dir`, and ends in the shared import; a re-import only reads that folder. Yu-ris is the odd one
out: `YurisAdapter.import_scripts` reads every `.ypf` archive and runs VNTextPatch once per script (187 calls on the
test game) inside one synchronous HTTP request, with no progress, no Stop, and a hung call blocking until
`TOOL_TIMEOUT_S`. Every re-import, even after a parser setting changed, extracts everything again.

The owner asked (2026-11-03) for Yu-ris extraction to work like Kirikiri's and BGI's.

## Goals

- Yu-ris gets **Extract with bundled tools**: a job like X6's that reads the `.ypf` archives with our own reader
  (`ypf.py`), runs VNTextPatch `extractlocal` once per script with `ysc.ybn` beside it through the job's stop-aware
  runner, writes the result into `dump/`, sets `extracted_dir`, then imports through `_import_dump`.
- A Yu-ris import reads only `extracted_dir`. No archive read, no VNTextPatch call at import.
- A Yu-ris import with no extracted folder (or one holding no story `.ybn`) answers `needs_extraction`, as BGI's does.
- The UI treats Yu-ris as it treats BGI: Get the raw scripts lists Extract with bundled tools only, a new project
  starts it by itself, and it needs no host.

## Non-goals

- No change to Kirikiri or BGI extraction, to export, build, install or uninstall.
- No agent extraction and no runtime dump for Yu-ris; their guards stay (refused through `extraction_refusal`).
- No shared extraction-job module for BGI and Yu-ris (the owner chose a separate job, 2026-11-03). Small helpers of
  `bgi_extract.py` may be reused; BGI's behaviour must not change.
- No support for a hand-made folder of raw `.ybn` files without their JSON. The folder this job writes is the
  supported input; the old "folder of scripts instead of the archive" import path goes away.

## Anti-goals

- A write to the game folder. Extraction reads the archives in place and writes only under the project folder.
- A re-extraction that loses translations or orphans lines: the staged paths stay the archive's entry names
  (`ysbin/yst00001.ybn`), exactly what today's import records, so an existing Yu-ris project's lines match.
- An import that looks complete while scripts were dropped: a `.ybn` with no JSON beside it is in `unreadable`.

## Decided

- **Folder layout.** Under `dump/`, keeping each entry's own folder: `<rel>` (the raw script bytes, for example
  `dump/ysbin/yst00001.ybn`), `<rel>.json` (VNTextPatch's entries; `[]` for a script it parsed with no text), the
  command list at its own entry name (`dump/ysbin/ysc.ybn`), and `dump/archives.json` (the archives read, in read
  order, the same `{"archives": [...]}` the build already reads from `source/archives.json`). Not flattened: the
  relative path is the line's file key, and today's import keeps the folder.
- **Moving the extraction.** Archive reading (`_archive_scripts`, later archive wins by basename, excluded patch
  slot skipped) and the per-script VNTextPatch call move out of the adapter into `app/engines/yuris/extract.py`,
  which takes a `run(command, cwd)` callback like `engines/bgi/extract.py`. Behaviour per script is today's: one
  call, `Total lines:` missing means unreadable (logged with the tool's own message), JSON missing after a parse means
  no text. Every script unreadable means the command list is unreadable: the job fails naming it.
- **Excluded archive.** The job skips this project's installed `updateN.ypf` the way `_import` does today (only
  while its hash is still ours), so our own patch is never extracted as the game's scripts.
- **Import.** Reads `<rel>` + `<rel>.json` pairs under `extracted_dir` (recursively, engine files skipped), stages
  them into `source.new/` with `ysc.ybn` and `archives.json`; checks unique basenames; a pair whose JSON is missing,
  malformed or not a list is `unreadable`; `[]` is a file with no messages, as today. No `ysc.ybn` is an import
  failure; no `archives.json` is allowed (the build then refuses with its existing message). Every script unreadable
  is an import failure, so the lines are not orphaned.
- **Shared dump helpers.** `dumping.SCRIPT_SUFFIXES` gains `.ybn`; `seed_dump_from` copies a `.ybn`'s `.ybn.json`
  beside it as it does for `.bgi`. The job copies its stage into `dump/` keeping subfolders.
- **Route and gate.** `POST /extract/cxdec` runs the Yu-ris job for a Yu-ris project, not behind
  `require_host_action` (same reasoning as BGI: nothing touches the game folder). `extraction_refusal` gives Yu-ris a
  refusal that names Extract with bundled tools, like BGI's `NOTHING_TO_EXTRACT`.
- **Outcome, Stop, time limits, log.** As X6: staged first and copied into `dump/` only after the last tool call;
  Stop kills the running VNTextPatch and leaves `dump/` and `extracted_dir` as they were; 600 s per call, no job
  deadline; one log line per archive, per unreadable script, and a total. Nothing readable ends `done_with_errors`
  without an import.
- **UI.** One helper in `context.ts` says which engines extract with their own bundled-tool job (BGI, Yu-ris), and
  every `engine === 'bgi'` check that is about extraction uses it: `GetScriptsPanel`, `ImportPanel`,
  `NewProjectFlow`, `GamePage` (help text and Get the raw scripts card). The Yu-ris intro line names `.ypf` and
  VNTextPatch. BGI-only checks about the loose-file install or the text box stay as they are.

## Tests

- `extract.py` on fake archives and the fake VNTextPatch: later archive wins, excluded slot skipped, one call per
  script with `ysc.ybn` beside it, unreadable named, empty script gives `[]`, no command list is a named failure.
- Import from pairs: runs no subprocess; missing/malformed JSON is unreadable; `[]` imports a file with no messages;
  `archives.json` and `ysc.ybn` staged; no folder or no story `.ybn` raises `NeedsExtraction`; relative paths keep
  `ysbin/`.
- Job: writes the tree into `dump/`, sets `extracted_dir`, imports; Stop mid-run ends `cancelled` with `dump/`
  unchanged; game folder byte-for-byte unchanged; our installed slot is not read.
- Route: a LAN device without host actions starts Yu-ris extraction; dump and agent extract are refused.
- Export and build still work on a project imported through the job (existing export/patch tests moved onto it).
- UI: a Yu-ris project shows Extract with bundled tools only; a new Yu-ris project starts it; `needs_extraction`
  opens the panel.

## Field check

On `あまねぇ`: create the project (extraction starts by itself; log names the archive; 187 scripts, 11,189 messages,
108 empty, `ysbin/yst00193.ybn` unreadable); run again and Stop mid-run (game folder unchanged, `dump/` as before);
run to completion; Re-import (fast, no tool call). Then the outstanding Yu-ris check: translate one scene, build,
install, launch, English in game, `pac/data.ypf` unchanged, re-install reuses `update1.ypf`, uninstall leaves nothing.
Record how long a full run takes.
