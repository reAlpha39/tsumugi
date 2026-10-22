# Protected Kirikiri Z Games: Dump, `.scn` Scenarios and Override Install

**Design Specification**
**Date:** 2026-10-22
**Status:** Draft, awaiting owner approval
**Extends:** `2026-10-21-game-translator-design.md` (the "v1 spec"). Everything not mentioned here stays as the v1 spec says.

---

## 1. Intent

Make a protected Kirikiri Z game like D.C.5 translatable end to end in the app: get its scenario scripts out, import them, translate them with the normal pipeline, and install a patch the game actually loads.

**Why:** the first real field check (D.C.5, 2026-10-22) hit three walls that v1 cannot get past:

1. **The archives can't be read.** D.C.5's `.xp3` index renames every entry to a counter character (`倀`, `倁`, … from U+5000) and keeps the real names only as keyed hashes in an `Hxv4` chunk. The contents are encrypted. An extractor that works from the archive alone needs the game's key and name list, which is per-game reverse engineering.
2. **The scenarios are `.scn`.** The story is in compiled `*.ks.scn` files (`mdf\0` + zlib-compressed PSB), which v1 explicitly leaves out. Only a few system scripts are `.ks`.
3. **A plain `patchN.xp3` is unproven there.** The game looks files up by hash, so a patch with plain names may never be found.

**What the field check proved** (on the owner's machine, in the real game):

- Our bundled `version.dll` (KirikiriTools 1.7) has a dump mode. With an empty `extract-unencrypted.txt` in the game folder, it saves every file the game reads, decrypted and under its real name, into `<game>\unencrypted\`. Only files the game actually opens are saved, so the user has to skip through every route.
- VNTextPatch v0.0.41 (arcusmaximus/VNTranslationTools, MIT) extracts a `.scn` into JSON (`[{"name"?, "message"}]`, speaker names included) and inserts edited JSON back. Its output is an uncompressed PSB.
- A rebuilt English `.scn` placed loose in `<game>\unencrypted\` was loaded by the game, and the owner saw the English lines in-game.

**Who:** the owner, for their own use, on their Windows machine. Not published as a cracking tool (see 1.3).

### 1.1 Goals

1. **Dump by playing.** One action starts the game in dump mode; another collects what was dumped and imports it. Repeatable: later sessions add the routes that were missed.
2. **Import and export `.scn` scenarios** through VNTextPatch, so `.scn` lines go through the same pipeline, QC, Needs you and re-import matching as `.ks` lines.
3. **Install a patch the protected game loads,** using the `version.dll` override (`unencrypted`), and uninstall it cleanly.
4. **Or let an agent extract.** As an alternative to playing, hand the extraction to an agent (`agy`) that works out how to get this particular game's scripts out (2.6).

### 1.2 Non-goals

- Our own decryptor, key extraction or `Hxv4` name cracking. The game decrypts for us through the DLL.
- Knowing how complete a dump is. The app can't know how many scenes exist, so it only reports how many it has.
- Strings in `.tjs` and the system `.ks` scripts of a `.scn` game (title, config and other menus). Same rule as v1's `.tjs` non-goal.
- Byte-identical `.scn` round trips. VNTextPatch rewrites the PSB; the bar is "the game loads it and shows the right text".
- Other engines, even though VNTextPatch supports them.

### 1.3 Anti-goals (failure even if it technically works)

- Leaving dump mode on: `extract-unencrypted.txt` still in the game folder after the user finished or cancelled a dump.
- Deleting or overwriting anything in `<game>\unencrypted\` (or an `unencrypted.xp3`) that the app didn't put there.
- Dumped original scripts left in `<game>\unencrypted\` while a patch is installed. Loose files there override every archive, so they would silently hide the translation.
- A dump that captures the user's game assets into the repo, or any game file committed as a test fixture.
- Shipping decryption code. The only thing that decrypts is the game itself.
- A `.scn` import that turns VNTextPatch's ruby or line-break markup into placeholders the translator must copy.

---

## 2. Decided

### 2.1 Tooling

- **Bundle VNTextPatch v0.0.41** under `tools/VNTextPatch/` (the release zip's `VNTextPatch` folder, unmodified except the config below), next to the KirikiriTools binaries. Record the zip's SHA-256 (`37FC44F2C2FB73190B783DF44BB58B60CE44E70131942F262EE3BF17DFA12439`) and the MIT license in `tools/README.md`, the same way as KirikiriTools. It needs .NET Framework 4.8, which Windows 10/11 has.
- **Turn off VNTextPatch's wrapping:** `.scn` messages go through its proportional wrapper, so set `ProportionalLineWidth` and `SecondaryProportionalLineWidth` to `1000000` in `VNTextPatch.exe.config` (`MonospaceCharactersPerLine` doesn't affect `.scn`). Our `wrap.py` owns wrapping. With this config an unchanged extract-and-insert round trip returns identical text (checked on D.C.5).
- **Call it through `run_tool`** with argument lists, like Xp3Pack: `extractlocal <scn folder> <json folder>` and `insertlocal <scn folder> <json folder> <out folder>`. A missing tool is a 424, as for the descrambler.
- **Off Windows, tests use a fake** VNTextPatch that honours the same folder and JSON contract. Real-tool checks run only on Windows and are skipped elsewhere.

### 2.2 Dump by playing (host only)

Lives in Settings next to Re-import, only on the host (it launches the game, like Launch).

- **Start dump** refuses if our patch is installed (uninstall first), or if a dump is already running. Then it:
  1. copies the bundled `version.dll` into the game folder if none is there, and records that it is ours. If a `version.dll` that isn't ours is there, stop with the existing "not ours" conflict.
  2. records which files already exist in `<game>\unencrypted\` (or that the folder doesn't exist),
  3. creates `extract-unencrypted.txt` and records the dump as running (in the project DB, so it survives a server restart),
  4. launches the game the same way Launch does.
- **While running,** the section shows when the dump started and how many `.scn` and `.ks` files have appeared so far, and tells the user to skip through every route.
- **Finish dump:**
  1. deletes `extract-unencrypted.txt`,
  2. moves every `.scn` and `.ks` that appeared since Start from `<game>\unencrypted\` into `<workspace>\<slug>\dump\` (a later dump replaces a file of the same name). Scripts that were already there before Start are **copied**, not moved: the game reads those loose copies instead of the archive, so the DLL never dumps them again, and they would otherwise be missing from the import.
  3. deletes the other files that appeared since Start (images, voices), and removes `unencrypted\` if Start found no such folder and it is now empty. Files that were there before Start are never moved, changed or deleted.
  4. sets the project's extracted folder to `<workspace>\<slug>\dump\` and runs Import.
- **There is no separate Cancel.** Finish is safe at any point, including after the game crashed, and Import is cheap and repeatable. Scripts already dumped are never thrown away.
- The dumped DLL stays in the game folder (the patch needs it); Uninstall removes it as today.
- If the game is still running, Finish may fail on a locked file. Report "close the game first" and change nothing, so it can be retried.
- The encrypted-import error message mentions Dump as the way forward, next to GARbro and KrkrExtract.

### 2.3 `.scn` import

- **Where `.scn` files come from:** the extracted folder (a dump or a manual extraction), and also plain archives. The current "`.scn` not supported in v1" error goes away.
- **System scripts:** if the script set contains any `.scn`, its `.ks` files are treated as system scripts and are not imported (1.2).
- **Per file:** stage the `.scn` byte for byte into `source/` as today, run VNTextPatch `extractlocal` on the staged files, and turn each JSON entry into a line:
  - `ordinal` = the entry's index in the file's JSON array,
  - `speaker_raw` = `name` (absent means none), `source_raw` = `message`,
  - `line_type` = `dialogue` with a name, `narration` without (choices: see 3),
  - `source_hash` = SHA-1 over the speaker and message together, so a speaker change counts as a change, as with `.ks` regions,
  - `relative_path` = the `.scn` path, `source_sha256` = the hash of the `.scn` bytes.
- Re-import matching, orphans and progress work unchanged.
- **Tags:** `.scn` messages use the PSB control codes VNTextPatch passes through (its `KirikiriScnScript.ControlCodeRegex`), not KAG tags:
  - ruby: `[reading]` before the base character (seen as `[とう]滔`). Shown to the translator as `滔《とう》` and dropped on export.
  - `\r\n` (a `\n` in the PSB): a reflow break, removed before translation.
  - keep, as `[[Tn]]` placeholders: escapes `\x`, `%f…;`, `%b.` `%i.` `%s.` `%e.`, `%<n>;`, `%B`, `%S`, `#…;`, `%r`, `%C`, `%R`, `%L`, `%p…;`, `%d…;`, `%w…;`, `%D…;`, `$…;`, `&…;`.
  - Ruby and breaks must never become placeholders.
- **Choices:** VNTextPatch lists a scene's choices (`selects`) after its texts as nameless messages, so the JSON can't tell them from narration. They import as `narration`.

### 2.4 `.scn` export

- For each `.scn` file with at least one exported translation, write a JSON with every entry: the translation (wrapped) for translated lines, the original `message` for the rest, and the same order and count as the import. Speakers export the way `.ks` export does today: the original `name` unchanged until M2 adds `Character.name_en`, then the English name. Then run `insertlocal` from `source/` into `build/scripts/`.
- `.scn` files with no translations are not exported (the originals stay in the game's archives).
- Hash check before export: the entry count and each untranslated entry must still match the source. Otherwise stop with `StaleExport`, as for `.ks`.
- **Known VNTextPatch quirk, accepted:** straight quotes in messages become curly quotes. Cosmetic.

### 2.5 Install for games that need the DLL

- When `needs_unencrypted_dll` is set, the patch installs as **`unencrypted.xp3`** in the game folder (Xp3Pack output, renamed), not `patchN.xp3`. The DLL's README documents `unencrypted.xp3` as an override archive. The single-file install, ownership hash, reinstall and uninstall code stays as it is; only the name changes.
- If an `unencrypted.xp3` that isn't ours exists, stop with a conflict.
- **Install refuses while `<game>\unencrypted\` holds any `.ks` or `.scn` the app didn't install,** and names them. Loose scripts there override every archive, so they would hide the patch (1.3). The user moves them away; the app never deletes them. This is what catches scripts left from a manual dump, or from before a Start.
- **This needs one in-game check before it is relied on** (3). If `unencrypted.xp3` doesn't load, install as loose files in `<game>\unencrypted\` instead (proven in the field check). That needs a per-file ownership manifest (name to SHA-256) in place of the single name and hash, and never overwrites a file in that folder that isn't ours.
- Games that don't need the DLL keep `patchN.xp3`.

### 2.6 Agent extraction (the "Agent" option)

Getting the scripts out has two options wherever the app offers it: **Dump by playing** (2.2, the user skips through the game) and **Let an agent extract** (this section). Both are offered right after a project's import reports the game as encrypted, and in Settings next to Re-import. Host only.

- **What the agent does:** it works out how to get this game's story scripts out, and does it. It doesn't play the game.
- **Which agent:** the `agy` CLI, at the path configured in Settings (v1 spec 8). This is a one-off task launch, not the M4 `AgyRunner`, so it doesn't wait for M4.
- **What it is given,** as an instruction file in its working folder:
  - the goal: the story scripts (`.ks` or `.scn`), decrypted and under their real file names, in `<workspace>\<slug>\dump\`, plus `extract-notes.md` saying what it tried, what worked and why, and anything left undone (for example "only Dump by playing can get the rest");
  - the game folder path, the bundled tools folder, and what the app already found (engine, hidden entry names, `Hxv4`, encrypted contents);
  - the rules below.
- **Rules:**
  - Working folder `<workspace>\<slug>\agent-extract\`. The game folder is read-only for the agent.
  - It may use the bundled tools, tools the user has put in a folder named in Settings, and tools it downloads itself (for example GARbro or KrkrDump). Downloads go into `agent-extract\downloads\`.
  - **Every download is recorded in `extract-notes.md`:** the URL, the file name, its SHA-256 and why the agent needed it. The app also lists `downloads\` with each file's SHA-256 in the run log, so the record doesn't rest on the agent's word alone.
- **Known tools.** The instruction file includes this list, so the agent starts from tools known to fit instead of searching the web. Nothing here is bundled except where noted. A tool that proves to be what a real game needed gets promoted into `tools/`, pinned with its SHA-256 like the others.

  | Tool | What it's good for | Notes |
  | :--- | :--- | :--- |
  | `version.dll` dump mode (KirikiriTools, bundled) | Runtime dump with real names | Only files the game opens (2.2). Proven on D.C.5. |
  | [KrkrExtractForCxdecV2](https://github.com/YeLikesss/KrkrExtractForCxdecV2) (AGPL-3.0) | Whole-archive unpack for Wamsoft KrkrZ CxdecV2 / `Hxv4` games (2021.11+), plus runtime filename-hash logs | D.C.5's scheme. Its README: names can be incomplete, one archive at a time, tested on Windows 7 only, and the game's encryption authentication must be removed first. Untested here. |
  | [KrkrDump](https://github.com/crskycode/KrkrDump) (GPL-3.0) | Runtime dump through a loader and a JSON config | Only files the game opens. |
  | [KrkrzExtract](https://github.com/xmoezzz/KrkrzExtract) | Next-generation KrkrExtract | On D.C.5 it dumped only startup files (`krkrz_dump\`, before this design). |
  | [GARbro](https://github.com/morkt/GARbro) (MIT) | Static archive browser with per-game keys | Probably can't recover `Hxv4` names. |
  | [FreeMote](https://github.com/UlyssesWu/FreeMote) | PSB / `.scn` decompile and inspection | For checking `.scn` files, not extraction. |
  | VNTextPatch (bundled, 2.1) | `.scn` text extraction | Used by the importer itself. |

- **Guard:** before and after the run, the app lists the game folder (top level and `unencrypted\`: names, sizes, modified times) and reports any difference in the run log as a warning. The app can't stop an agent from writing there; it makes any change visible.
- **Runs as a job** (`extract`), so it reuses the live log, Stop and the process-tree kill on timeout (default 30 minutes). The agent's output streams into the Verbose view; its `extract-notes.md` is shown as the job's decision.
- **Afterwards:** if `dump\` has `.ks` or `.scn` files, set it as the extracted folder and run Import, as Finish does. If not, show the notes and offer Dump by playing.

---

## 3. Left to the Builder

Verify these on D.C.5 (the owner's machine is reachable over SSH; the game itself must be started from the desktop) and record what you find in the plan:

- Whether `unencrypted.xp3` loads in D.C.5 (2.5), and the loose-file fallback if not.
- Whether the engine wraps `.scn` text on its own. If it does, skip `wrap.py` for `.scn`; if not, wrap at `chars_per_line` and join with `\r\n`.
- The fake VNTextPatch for tests, and the shape of the new DB fields (dump state, files seen at Start).
- Layout of the Dump block in Settings.
- The `agy` command line, the wording of the agent's instruction file, and how its output is split into log events.

---

## 4. Decision Log

**Owner's decisions (2026-10-22):**

- Automate dumping with a tool the user runs locally (option 2), not our own decryptor.
- For the owner's own use.
- Try VNTextPatch's latest release for `.scn`; after the in-game test worked, write this design.
- The GitHub repo is private (made private on 2026-10-22, before this work was pushed).
- Known extraction tools are listed in the agent's instructions, not bundled; a tool is bundled only once a real game proves it is needed.
- Two ways to get scripts out: dump by playing, and an agent (for example `agy`) that works out how to extract the game, offered after the game is chosen.
- The agent may download tools, and every download goes in its notes.

**Assistant's calls on the agent option (check these):**

- `agy` launched as a one-off task, not through the M4 runner.
- Downloads land in `agent-extract\downloads\`, and the app logs each one's SHA-256 independently of the agent's notes.
- The game folder is read-only by instruction, with a before/after listing reported as a warning.
- Runs as an `extract` job with the live log, Stop and a 30-minute timeout; success imports automatically.
- UI labels: "Dump by playing" and "Let an agent extract".

**Assistant's calls (check these):**

- Use the bundled `version.dll` dump mode, not KrkrDump (no new tool, same DLL the patch needs).
- VNTextPatch v0.0.41 bundled, wrapping turned off in its config.
- Dumps live in `<workspace>\<slug>\dump\` and become the extracted folder automatically.
- Finish deletes non-script files the dump created; files that existed before Start are untouched.
- Start refuses while our patch is installed.
- Finish copies scripts that were in `unencrypted\` before Start; Install refuses while any foreign script is in `unencrypted\`.
- No Cancel action: Finish covers it, so dumped scripts are never discarded.
- Speaker names stay Japanese in `.scn` patches until M2's `Character.name_en`, same as `.ks`.
- In a game with `.scn` files, `.ks` files are system scripts and are skipped.
- `.scn` files without translations are left out of the patch.
- `unencrypted.xp3` as the install name for DLL games, pending the in-game check, with loose files as the fallback.
- VNTextPatch's curly quotes accepted as cosmetic.
- `.scn` choices import as `narration`, since VNTextPatch's JSON doesn't mark them.
