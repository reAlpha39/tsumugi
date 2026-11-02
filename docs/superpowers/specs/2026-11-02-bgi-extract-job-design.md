# X6: one "get the raw scripts, then import" model for both engines (BGI extraction becomes a job)

Date: 2026-11-02. Extends the BGI engine part (`2026-11-01-bgi-engine-design.md`) and X4 (`2026-10-31-bundled-extract-chain-design.md`). Only what changes is stated here.

## Why

Kirikiri gets its raw scripts in one step (read the `.xp3` directly, Dump by playing, Extract with bundled tools, or Let an agent extract), and every extraction method ends the same way: scripts flat in the project's `dump/` folder, `extracted_dir` pointed at it, then `run_import`. Import is the second, separate step.

A BGI import does both at once: `BgiAdapter.import_scripts` runs GARbro and VNTextPatch on every story archive inside one synchronous HTTP request. That is roughly two tool calls per script (the test games hold about 190 scripts), with no progress, no Stop (the adapter falls back to the plain `subprocess_run`), and a hung tool blocks until `TOOL_TIMEOUT_S`. Every re-import, even one after a parser setting changed, extracts every archive again. Since `27b22a1` the three Kirikiri extraction routes refuse a BGI project as special cases.

The owner wants one model for both engines (2026-11-02): **get the raw scripts** is a job, with a live log and Stop, that leaves scripts in `dump/`; **import** is a quick, shared read of the extracted folder. Only the list of ways to get the scripts differs by engine.

## Goals

- BGI gets **Extract with bundled tools**: a job like X4's, using the existing `app/engines/bgi/extract.py` (`extract_scripts`, `read_one`), that writes the scripts and their VNTextPatch JSON into `dump/`, sets `extracted_dir`, then imports, exactly as `_import_dump` does for Kirikiri.
- The job's subprocesses run through the job's tracked, stop-aware runner (as `cxdec_extract._run_tool` does), wired into `extract_scripts`' `run` callback. Stop kills the running GARbro or VNTextPatch at once.
- The job log names each archive's outcome and every script it could not read (the lines `extract_scripts` already logs), so the unreadable list lives where Kirikiri's extraction problems do.
- A BGI import reads only `extracted_dir`: each `<entry>.bgi` with its `<entry>.bgi.json` beside it. No GARbro, no VNTextPatch at import.
- A BGI import with no extracted folder (or one holding no `.bgi`) fails with a new detail `needs_extraction`. The UI treats it like Kirikiri's `encrypted`: it shows the Get the raw scripts panel with the engine's methods.
- The UI lists only the methods the project's engine supports. BGI: Extract with bundled tools. Kirikiri: unchanged.
- Re-import is a separate step again for BGI (the Re-import card hidden in `7c6aa6f` comes back), because it no longer extracts.

## Non-goals

- No BGI runtime dump (no hook DLL exists). Dump by playing stays Kirikiri-only, and its guard from `27b22a1` stays.
- No agent extraction for BGI in this part. The guard on `POST /extract` stays; a later part can lift it.
- No change to any Kirikiri extraction method, to export, build, install or uninstall.
- No support for a hand-made BGI extracted folder (extensionless GARbro output with no JSON). The folder this job writes is the supported input.

## Anti-goals

- A write to the game folder. BGI extraction reads the archives and writes only under the project folder.
- An import that looks complete while scripts were dropped: a `.bgi` in the folder without its JSON is reported in `unreadable`, never skipped silently.
- A re-extraction that loses translations: the import's matching onto existing lines is unchanged, and `seed_dump_from` keeps scripts only the previous extracted folder held, as it does for Kirikiri.
- A BGI import or extraction that needs the host when today's does not (see "Decided" below).

## Decided

- **Folder layout.** `dump/<entry>.bgi` (the raw script bytes) and `dump/<entry>.bgi.json` (VNTextPatch's entries, as `read_one` returns them). Entry names are flat in both test games; `_check_unique_basenames` still guards the import.
- **One read per script.** `extract_scripts` already parses each script with `read_one` to test it. It returns those entries, so the job writes the JSON without a second VNTextPatch call (this closes review finding 4). Its callers are the adapter's `_stage` (which goes away with this part) and the tests.
- **Route.** `POST /extract/cxdec` (UI name Extract with bundled tools) becomes engine-aware: a BGI project runs the BGI job instead of being refused. The `27b22a1` guard on that route is removed; the dump and agent guards stay.
- **Host gating.** Today a BGI import needs no host, and a LAN device can run it. BGI extraction writes nothing to the game folder, so it keeps that: the BGI branch of the route is not behind `require_host_action`. Kirikiri's branch keeps its gate. (Builder's choice how: a separate dependency check inside the route, or a second route the UI picks by engine.)
- **Existing BGI projects.** None is in the project state list, so there is no migration. A BGI project whose `extracted_dir` is unset answers `needs_extraction` on its next import.

- **Outcome.** Pairs are written to a staging folder and moved into `dump/` only after the last tool call, so a Stop or a failure leaves `dump/` and `extracted_dir` as they were (Kirikiri's "nothing imported" rule). Nothing readable at all ends the job `done_with_errors` with no import. Otherwise the job imports and ends `done` when the import succeeded; the scripts and archives extraction could not read are logged as warnings and merged into the import summary's `unreadable`, so `GetScriptsPanel`'s Outcome shows them. (My call.)
- **Stop.** The stop-aware runner raises when the job is cancelled, so `extract_scripts` stops spawning tools at once; the `Run` callback's signature does not change. (My call.)
- **Time limits and log volume.** No time is measured yet. The BGI job keeps the 600 s per-call timeout but has no job deadline (the field check records how long a full run takes), and it logs one line per archive and per unread script, not each tool's output. (My call.)
- **Case collisions.** Before anything is written, the job applies the import's `_check_unique_basenames` rule to the entry names; a collision fails the job naming both, rather than one file silently overwriting the other on NTFS. (My call.)
- **Shared dump helpers.** `dumping.SCRIPT_SUFFIXES` gains `.bgi`, and `seed_dump_from` copies a `.bgi`'s `.bgi.json` beside it when present; Finish dump is refused for BGI, so its collection is unaffected. `_import_dump`'s "The agent found no raw scripts. Try Dump by playing." becomes engine-neutral ("No raw scripts were found."). (My call.)
- **LAN in the UI too.** The BGI path ignores the host-actions switch everywhere, not only at the route: `ImportPanel` shows the panel, `ExtractJob`'s button is enabled, and the "works only on the machine that runs the server" copy is not shown. (My call, following the host-gating decision.)
- **New project.** A new BGI project starts Extract with bundled tools by itself instead of an import that would fail with `needs_extraction`: it has one method, so there is no choice to ask for, and the owner's agent-centric rule says cut the click. The new-project screen follows the job like any extraction and does not show "its raw scripts were not imported". (My call.)
- **Copy that becomes false.** `GamePage`'s "Not needed: the game is read from its own archives" for the extracted folder and the BGI copy in `GetScriptsSection` are rewritten: the folder is now set by the job. (My call; wording is the builder's.)

## Left to the builder

- Whether the BGI job lives in `cxdec_extract.py` behind an engine branch or in its own module that reuses `_run_tool`, `_finish_job` and `_import_dump`.
- The wording of the BGI method's one-line description in Get the raw scripts.
- Whether the job also deletes `.bgi` / `.bgi.json` in `dump/` that this run did not write (a script that vanished from the archives). Seeding keeps the previous folder's scripts on purpose, so the default is to keep them.

## Tests

- Extraction job on the fake GARbro and fake VNTextPatch: writes the pairs, sets `extracted_dir`, imports, logs unread scripts; Stop mid-run kills the tool and the job ends `cancelled` (shown as Stopped); the game folder is byte-for-byte unchanged.
- Import from a folder of pairs makes no subprocess call; a `.bgi` with no JSON is reported unreadable; an empty or unset folder answers `needs_extraction`.
- `extract_scripts` calls VNTextPatch once per script.
- UI: a BGI project's Get the raw scripts shows only Extract with bundled tools; Re-import is back for BGI; `needs_extraction` from ImportPanel opens the panel.
- Route: a LAN device can start BGI extraction; Kirikiri extraction from the LAN still needs host actions on.

## Field check

On both BGI test games (Happy Weekend, Triple Pairing): create the project, import (answers `needs_extraction`), Extract with bundled tools (log shows each archive, `com03`/`com04`/`nasuka_01` present, Stop during a run ends it and leaves the game folder unchanged), run it again to completion, Re-import (fast, no tool calls in the log), then the outstanding BGI check: translate one archive, build, install, launch, English in game, uninstall. On `dc5`: Extract with bundled tools and Re-import still behave as before.
