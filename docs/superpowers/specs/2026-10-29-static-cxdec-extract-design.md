# X1: Let an agent extract, static first (Cxdec_Tools)

Date: 2026-10-29. Status: built and merged locally as `05a92e1`; owner field check pending. Part of a two-part change; this spec covers part 1 only.

## Why

Let an agent extract (spec 2.6, PK) failed on dc5fl (D.C.5 FL, CIRCUS, Wamsoft KrkrZ `Hxv4`): in job 1 the agent spent
10 minutes downloading KrkrExtractForCxdecV2 and GARbro, found that the first needs the game running with an injected
DLL and clicks in its dialogs, and the second answers `data.xp3: unknown format`, then started reverse-engineering DLLs
by hand until the owner stopped it.

A field try on 2026-10-29 (over SSH on the owner's Windows box) showed that a static tool solves dc5fl outright:
[Cxdec_Tools](https://github.com/1F1E33-float32/Cxdec_Tools) (MIT, Rust, commit `c25804340610`) derives the key from
the game exe and unpacks the archives without running the game.

- `cxdec-tools.exe recover xp3hnp <input_dir> <output_dir>` on a folder holding only `DC5FL.exe` and `data.xp3`:
  6 seconds, 681 MB out, 1,219 of 2,561 entries named, and all 283 scenes named, in `<out>\data.xp3\scn\`
  (`5fd_aik19610325b.ks.scn` ... `5fd_ykn19610501a1.ks.scn`, the D.C.5 pattern). None of the 1,342 unnamed entries
  starts with a PSB (`PSB\0`) or compressed PSB (`mdf\0`) header, so no scene was left unnamed.
- The same command on the whole game folder unpacks all five archives: 4.5 GB, 23,055 entries, 2,667 named. Only the
  archive with the scripts is needed.
- The 283 scenes, copied flat into `workspace\dc5fl\dump` and imported with `encrypted: true`, gave 283 files and
  29,382 new lines that read correctly (narration, dialogue, speakers). That import is already done on dc5fl.

So the agent needs the right tool and exact instructions, not a game launch. Running the game with approval, a yolo
switch, game-folder cleanup to the Recycle Bin, a hash helper for unnamed files and Dump by playing as a fallback were
agreed with the owner as **part 2**, for games the static tools cannot open. Part 2 gets its own spec when a game
needs it; nothing here builds it.

## Goals

1. Bundle Cxdec_Tools in `tools\Cxdec_Tools\` (binary, license, provenance), like the other bundled tools.
2. Give the agent a usage guide for every bundled tool that matters to extraction, with exact command lines, where the
   output lands and how to tell it worked, so it does not search the web or reverse-engineer what we already ship.
3. Tell the agent to try static extraction first, on a copy of only the exe and the archive that holds the scripts.
4. After the agent ends, the app itself counts the result: scripts in `dump\`, and scene-like files the agent left
   unnamed, and logs both, so the record does not rest on the agent's notes.
5. Keep the agent's folder from growing by gigabytes on every run.

## Non-goals

- Running the game in any form (part 2).
- A name-recovery helper (part 2; dc5fl needs none).
- xp3-brute: its build needs LLVM (libclang) and CMake, which the owner's machine lacks; Cxdec_Tools covers dc5fl.
- Changing the importer, the parser, Dump by playing, or the rule that the game folder is read-only for the agent.
- Re-importing dc5fl: it is imported already.

## Decisions

### Bundled binary

- `tools/Cxdec_Tools/cxdec-tools.exe`, built from commit `c25804340610` with `rustc 1.97.1 (8bab26f4f 2026-07-14)`,
  stable MSVC x86_64, `cargo build --release`, on the owner's machine; SHA-256
  `EA13857B70B74175DC6CBC6AC03C2C70FC49EF26F0AC58FC5D9D977D014ACF86`, 1,841,152 bytes.
  `tools/Cxdec_Tools/LICENSE-Cxdec_Tools.txt` is the repo's MIT license.
- `tools/README.md` gains a Cxdec_Tools section in the style of the others: source, commit, license, the exact build
  command and Rust version (the SHA-256 only reproduces with the same toolchain), the SHA-256. It says the binary is
  our build, not a release asset (the project publishes none).
- The binary is copied from the owner's machine over SSH (`D:\Code\oss\game-translator\tools\Cxdec_Tools\`, where it
  sits untracked today) into this checkout and committed; its SHA-256 is checked after the copy. No `.gitignore` rule
  excludes it. The owner deletes the untracked copy before the `git pull` that brings the committed one. The unrelated
  `.gitignore` change in the working tree is not part of this commit.

### What the agent is told (INSTRUCTIONS.md)

`write_instructions` in `backend/app/extracting.py` changes as follows. Everything else in it stays.

- A new section **Start here**, before Known tools: for an archive whose names are hidden (the archive list already
  says "names hidden"), run Cxdec_Tools first. The steps, with the real paths filled in:
  1. Make `<agent_dir>\cxdec-in\` and copy into it the game exe and one archive: `data.xp3` (or the `data*.xp3` ones)
     first; if that yields no scripts, the smallest other archive marked "names hidden", one at a time, stopping at
     the first that yields scripts. Image, voice and sound archives are not needed. Copy real files: no links or
     junctions. Never point the tool at the game folder itself: its output would hold every archive (gigabytes on
     dc5fl) and the tool reads the folder it is given.
  2. Run `"<tool_dir>\Cxdec_Tools\cxdec-tools.exe" recover xp3hnp "<agent_dir>\cxdec-in" "<agent_dir>\cxdec-out"`.
     `xp3hnp` is the hash domain (the default seed of these games). The last log line is `final summary ...
     restored_files=N unrestored_files=M`.
  3. Output: `<agent_dir>\cxdec-out\<archive name>\<path inside the archive>`. Named files keep their path
     (for example `data.xp3\scn\5fd_aik19610325b.ks.scn`); unnamed ones have no extension.
  4. Copy the story scripts flat into `dump\`, one file per name. Pick them by name and size: on D.C.5 FL (the only
     game this was tested on) they are the `.ks.scn` files under `scn\`; `main\*.ks` and other system scripts are not
     story. For `.scn` files, `VNTextPatch.exe extractlocal` (below) shows that they read.
  5. Check for scenes left unnamed: an unnamed file whose first four bytes are `PSB\0` or `mdf\0` is possibly a
     scene. Say how many in the notes; if any, say that running the game (not offered yet) or Dump by playing can
     name them.
  6. Leave `cxdec-in` and `cxdec-out` in place: the app counts what they hold and then removes them.
  If `recover` fails (an error, `restored_files=0`, or no scripts), try `dump` on the same input (no names, but it
  shows whether the key works), say both results in the notes with their last log lines, and only then fall back to
  the known-tools table and the web.
- **Known tools** gains a Cxdec_Tools row at the top ("static, no game run, key from the exe; tested on D.C.5 FL") and
  the KrkrExtractForCxdecV2 row says it needs the game running and clicks in its dialogs, so it is out of scope here.
- A new section **Bundled tools: how to use**, one entry per tool, from how the app itself calls them:
  - `cxdec-tools.exe`: as above, plus `dump <input_dir> <output_dir>` (unpack without name recovery).
  - `VNTextPatch\VNTextPatch.exe extractlocal <scn_dir> <json_dir>`: turns `.scn` files into JSON; use it to check that
    the scenes read (a scene that does not extract will not import).
  - `KirikiriDescrambler.exe <file>`: descrambles a scrambled `.ks`/`.tjs` text file in place.
  - `Xp3Pack.exe <folder>`: packs a folder into an `.xp3`; the agent never needs it (the patch step uses it).
  - `version.dll`: the dump mode of Dump by playing; it goes in the game folder, so the agent must not use it.
- The prompt stays inline (`PROMPT = "Follow INSTRUCTIONS.md ..."` is unchanged); INSTRUCTIONS.md stays a file the
  agent reads, as today.

### What the app checks after the run

From `_report`, after every run (also a stopped or timed-out one, whose `dump\` is then not imported), in this order:

1. Count script files in `dump\` with the same filter `_import_dump` uses (`SCRIPT_SUFFIXES`, lower-cased, recursive;
   one shared helper in `dumping.py`, not a third copy) and log an `info` event: "dump\ holds N script files" (adding
   "not imported: the run was stopped" when that is so).
2. Scan `cxdec-out` (only it: that is where unnamed entries land) for files with no extension whose first four bytes
   are `PSB\0` or `mdf\0`. When any exist, log a `guard` event (it shows in Decisions): "N possible scenes were left
   without a name". It reads at most four bytes per file, skips files it cannot open (`OSError`, long paths), and
   stops after 50,000 files, saying so. The job's outcome does not change.
3. Remove `cxdec-in` and `cxdec-out` from the agent's folder and log that the app removed them, with their size. Only
   those two fixed names, built by the app, never a name from the agent. A link or junction is never followed: it is
   unlinked only, with a `guard` event. Removal ignores errors (a killed tool may still hold a handle) and logs a
   warning if a folder is still there afterwards; cleanup never fails the job.

### Unchanged

The game-folder guard (snapshot before and after), the downloads log with SHA-256, the notes as the decision, the import
of `dump\`, the 30-minute deadline, Stop, the parsed stream log (`app/agy_stream.py`), and every route.

## Done when

- `tools/Cxdec_Tools/` is committed with the binary (SHA-256 checked), the license and the README section.
- `test_instructions_content` is updated: the Cxdec_Tools row in `KNOWN_TOOLS` (its "verbatim, spec 2.6" comment now
  says it extends spec 2.6), the Start here steps with the real tool path, and the usage section. The template's new
  text escapes any literal braces for `str.format`.
- Tests for the after-run checks on `tmp_path`: a dump with scripts, a possible scene (PSB and mdf) and none in
  `cxdec-out`, an unreadable file, the two folders removed and nothing else, a junction or link only unlinked, a
  removal that fails leaving a warning, and the checks running on a stopped run. One small test that the license file
  exists and the README lists the SHA-256 (the exe is not hashed in tests).
- Field check on the owner's machine, on dc5fl itself (its 283 scenes are already imported, so a correct run imports
  0 new and 283 files' lines kept, and no second project is needed): Let an agent extract; the agent ends with 283
  scenes in `dump\` through Cxdec_Tools, with no web search, in a few minutes; the log shows the counts, the removal of
  `cxdec-in` and `cxdec-out`, and no game-folder change. The job's event log is kept in the check's notes. This also
  checks that agy can run a program from `tools\` (it is an `--add-dir` folder, as VNTextPatch's is).

## Left to the builder

- Wording of the instructions, within the facts above.
- The after-run checks go in a small module (for example `app/extract_checks.py`) called from `_report`, so
  `extracting.py` does not grow much.
- How the scan walks `cxdec-out`, within the limits above.

## Calls made by the author (for the owner to check)

- The agent leaves `cxdec-in`/`cxdec-out` for the app, which counts and then removes them (rather than the agent
  deleting them), so the unnamed-scene count is the app's own.
- Unnamed possible scenes are a warning only; the job still ends `done`.
- The field check reruns on dc5fl instead of a throwaway project.
- On a failed `recover`, the agent tries `dump` before any web search.
