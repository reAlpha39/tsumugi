# X4: Extract with bundled tools (GARbro bundled, tried one by one)

Date: 2026-10-31. Extends X1 (`2026-10-29-static-cxdec-extract-design.md`), X2 (`2026-10-29-cxdec-extract-button-design.md`) and X3 (`2026-10-31-api-agent-extract-design.md`). Only what changes is stated here.

## Why

The Extract with Cxdec_Tools button knows one scheme (Wamsoft Hxv4). On JK Trouble (project `jktm`, 2026-10-31) it failed with "salt pointer pattern not found": that game uses the older `CxEncryption`. GARbro knows that game by name, but its release ships only the GUI (`GARbro-v1.5.44.2904.rar` has no console).

A spike on the owner's Windows box (2026-10-31) built `GARbro.Console` from source and ran it on JK Trouble's `data.xp3` in place. With no prompt and no scheme chosen by hand, it picked the scheme from the exe in the folder. It extracted all 146 `.scn` in about 1 second (35 MB); every one starts with `PSB`. VNTextPatch read 143 of them (22,920 lines with speaker names). The other 3 (`charvoice`, `classlist`, `scenelist`) are data with no text.

The owner wants the button to work like the extract agent: try the bundled tools one by one until one gives real scripts. The agent instructions should know the new tool.

## Goals

- GARbro's console is a bundled tool, built by us from source with a pinned commit and hash, like Cxdec_Tools.
- One button, **Extract with bundled tools**, replaces Extract with Cxdec_Tools. It tries the tools in a fixed order and stops at the first attempt whose output passes the check below.
- A tool that exits 0 but writes garbage (a wrong scheme) is a failed attempt, not a success.
- Both agent instruction texts (agy and API) list GARbro as bundled, say when to use it, and name the check.

## Non-goals

- No GUI GARbro, no image or audio conversion (`-c` is never passed).
- No new scheme guessing: GARbro picks the scheme its own way, from `Formats.dat` and the exe name.
- No runtime tools in the chain: `version.dll` needs the game played (that stays Dump by playing). Xp3Pack only packs.
- No change to the agent's runner, mode or approval rules (X3). A bundled tool never asks.

## Anti-goals

- A write to the game folder by any attempt.
- An import of files that are still encrypted or are not scripts.
- A failed attempt's output reaching `dump\` or the next attempt.
- An attempt that runs past Stop or the deadline.

## The bundled GARbro

- Folder `tools/GARbro/`: `GARbro.Console.exe` and what it loads at run time: `GameRes.dll`, `ArcFormats.dll`, `GameData/Formats.dat`, and the DLLs they reference (whatever the build puts in `bin\Release`, minus `.pdb`, `.xml` and the localisation folders if the console runs without them). Plus `LICENSE-GARbro.txt` (MIT).
- Source: <https://github.com/morkt/GARbro>, commit `b09ee4570ccb1daf6ac56710ee8934dc0b8baeb0` (2023-10-27).
- Build, as the spike did it with Visual Studio 2022's MSBuild:
  1. `MSBuild GARbro.sln -t:restore -p:RestorePackagesConfig=true`
  2. Create `.nuget\NuGet.targets` holding `<Project xmlns="http://schemas.microsoft.com/developer/msbuild/2003"></Project>` (the old projects refuse to build without it).
  3. `MSBuild Console\GARbro.Console.csproj` and `MSBuild ArcFormats\ArcFormats.csproj`, each with `-p:Configuration=Release -p:TargetFrameworkVersion=v4.8 -p:SolutionDir=<clone>\`. (The box has no 4.6 targeting pack; 4.8 is what VNTextPatch already needs.)
  4. Add `Legacy` (`ArcLegacy.dll`) only if a game needs it; the spike did not.
- `tools/README.md` gets a GARbro section like Cxdec_Tools: commit, build steps, toolchain, SHA-256 of every file shipped.
- Usage: `GARbro.Console.exe <archive>` lists entries as `<size> [<offset>] <name>`; `GARbro.Console.exe <archive> <entry> [<entry> ...]` extracts those entries into the current folder under their paths; `-x <archive>` extracts all. Entry names match case-insensitively. Output is UTF-8 (the console sets it).
- Facts from the spike and a probe (2026-10-31):
  - The scheme comes from the archive's own folder (the game folder), not the working directory. The spike ran from a temp folder and worked.
  - An archive it cannot open prints `<path>: unknown format` on stderr and **exits 0**, at once. D.C.5 FL's `data.xp3` (Hxv4) gives exactly that, and so does a non-archive. So the exit code says nothing. "Unknown format", or a listing with no script entry, is a failed GARbro attempt.

## The button

### What it runs

Order, stopping at the first attempt that passes:

1. **GARbro**, one attempt over all `data*.xp3` in load order, each read in place (no copy). For each archive it lists the entries, then extracts only the entries ending in `.scn`, else `.ks`, into `cxdec-work\garbro\<archive name>\` (the working directory of the call). Other entries are not extracted. The check below runs on the combined set, so `.scn` over `.ks` and later-archive-wins work as in X2. *My calls:*
   - **Entry names are checked before extraction.** A name that is absolute, has a drive, or has a `..` part is refused, as `adapter._safe_relative` does. The attempt fails with that name in the log.
   - **Nothing extracted may be a link.** After extraction, a link or junction anywhere under the output also fails the attempt.
   - **Long entry lists are split.** Entry names go in batches, so each command line stays under 30,000 characters.
2. **Cxdec_Tools `recover xp3hnp`**, as X2 runs it now (exe and `data*.xp3` copied into `bundled-work\cxdec\in`).
3. **Cxdec_Tools `dump`** on the same copied input, only if `recover` failed. Its output has no names, so a passing `dump` imports nothing. It only reports that the key works and how many possible scenes it found. The job ends `done_with_errors` with that line and points to Let an agent extract or Dump by playing.
4. **Other archives that hide their names** (the `describe_archives` "names hidden" mark, not `data*`), when steps 2 and 3 found no scripts in `data*.xp3`. These are tried smallest first, one at a time, with `recover` then `dump`. Archives whose names are visible are not tried here; GARbro's step already reads the `data*.xp3` ones. *My calls:*
   - **Archives skipped:** image, voice and sound archives are skipped, as the agent instructions already tell the agent. They are matched by name prefix, case-insensitively on the stem: `bgimage`, `fgimage`, `voice`, `bgm`, `sound`, `se`, `image`, `evimage`. `unencrypted.xp3` and `patch*.xp3` are skipped too.
   - **No `data*.xp3`:** a game with none is still refused at start (409), as today.

Each attempt is one log line when it starts ("Trying GARbro on data.xp3") and one when it ends (pass, or why it failed).

### The check

An attempt passes only when all of these hold for what it took:

- At least one script, with a real name (has an extension, is not a counter or hash name).
- Every `.scn` starts with `PSB\0` or `mdf\0`.
- VNTextPatch `extractlocal` on the taken `.scn` files reads at least one line from at least one file. A `.scn` with no JSON is fine (data files such as `scenelist.scn`); the attempt fails only if none reads.
- Every `.ks` decodes as text (UTF-16 with BOM, UTF-8 or Shift-JIS), after KirikiriDescrambler when it starts with the scrambled marker (`FE FE`). One `.ks` that does not decode fails the attempt.

A failed check logs what it saw, for example "GARbro: 146 .scn, 0 start with PSB (wrong scheme?)", and removes that attempt's output before the next one.

The check runs on the attempt's output **before** anything is copied to `dump\`. This changes X2: `_take_scripts` copied first.

VNTextPatch runs inside the check like every other tool call. It goes through the same launch as the tools (`cxdec_process`, Job Object), so Stop and the deadline kill it. It does not use `core.tools.run_tool`. Its JSON goes into the work folder and is thrown away; the import runs VNTextPatch again as it does now. *My call:* `.ks` text is checked with the importer's own `decode_script` and the `_SCRAMBLED` marker. That is stricter than "decodes as text", and that is wanted: what passes is what imports.

### Taking the scripts

As X2: `.scn` wins over `.ks`, one file per name with the later archive winning, copied flat into `dump\`, which is not cleared. The import runs after the first passing attempt, as X2 does.

*My call:* a passing attempt ends the chain whatever the import then reports. That includes "0 new, N kept" and an import that ends `done_with_errors`. The scripts read, so another tool would give the same files.

### Unchanged from X2

- **Code ids are unchanged** (*my call*, as with the Triage and Reference renames): route `POST /extract/cxdec`, `options.method` `cxdec`, `startCxdecExtract`, the work folder `cxdec-work` and its entries in `extract_checks`. Only the UI text changes, so the route-table tests stay as they are. One job (`stage` `extract`), the live log, Stop, and the Windows Job Object for every tool call.
- **Before start:** the checks are game exe set and present, `data*.xp3` present, the dump finished, no live run, and both bundled tools present (`tool_path`, 409 if missing). The disk space check counts only the copies the Cxdec steps need. It runs before step 2, not at start, so a game GARbro handles never needs that space. Too little space there fails that step with the same message, and the chain ends.
- **Time limits:** each tool call has its own 10-minute timeout. *My call:* the whole job has a 30-minute deadline. At the deadline the running call is killed, the work folder is removed, nothing is imported, and the job ends `failed` ("Extract with bundled tools timed out after 30 minutes"), as X3's agent does.
- **Following a tool's output:** `_follow_tool` is Cxdec-specific: the `restored_files=` summary, its failure text, and a nonzero exit counting as failure. GARbro and VNTextPatch need their own small rules for what counts as failure. How to share the following code is left to the builder.
- **Cleanup:** the work folder is removed after every attempt and at the end, including on Stop, without following links or junctions.
- Starting it is a host action (`require_host_action`).

### Messages

- Button: "Extract with bundled tools". Its note: "Tries GARbro, then Cxdec_Tools, without running the game."
- All attempts failed: the job ends `done_with_errors` with one line per attempt, then "No bundled tool could extract the scripts. Try Let an agent extract or Dump by playing."
- The "salt pointer pattern not found" panic from Cxdec_Tools reads "Cxdec_Tools does not know this game's encryption (not Hxv4)". The full output stays in the event detail. That needs a match on the output tail, which the code does not do today.

## Tests

- A fake GARbro beside `fake_cxdec.py`. It covers: a listing, extraction into the working directory, "unknown format" with exit 0, an unsafe entry name, and garbage output.
- `tests/test_bundled_tools.py` gains the GARbro files.

## Agent instructions

In `extracting.py`:

- `KNOWN_TOOLS`: the GARbro row becomes "GARbro console (bundled): static unpack for the many schemes GARbro knows by game, picked from the exe in the game folder. Reads the archive in place. Tested on JK Trouble (old CxEncryption). It cannot recover Hxv4 names." It moves to the top beside Cxdec_Tools.
- "Start here" becomes a short order:
  1. For an archive whose names are visible, try GARbro first: list it, then extract the scripts into a folder under the working folder.
  2. For an archive marked "names hidden", run Cxdec_Tools as today.
  3. Whatever extracted them, check before copying to `dump\`: `.scn` starts with `PSB`/`mdf` and VNTextPatch reads it, and `.ks` reads as text after KirikiriDescrambler if scrambled. If the check fails, record it in the notes and try the next tool.
- "Bundled tools: how to use" gets the GARbro usage lines above. They tell the agent to run it with the working directory under its working folder, because GARbro writes into the current folder.
- `API_TOOLS`: names `run(program=<GARbro.Console.exe>, args=[archive, entry, ...], cwd=...)` beside the Cxdec line.
- One line: "The owner may have tried Extract with bundled tools already; if GARbro and Cxdec_Tools fail here too, go to the known-tools table and the web." (*My call:* the agent is not shown the button's earlier log.)

## Left to the builder

- How the attempts are laid out in code (a list of attempt functions is the obvious shape), and how much of `cxdec_extract.py` moves into new files.
- How the tool-following code is shared between Cxdec_Tools, GARbro and VNTextPatch.
- Whether the shipped GARbro needs the localisation folders (drop them if the console runs without them).

## Field check

- On `jktm` (with the real exe `恋がさくころ桜どき.exe` set as the game exe): GARbro passes on the first attempt, 146 `.scn` taken, the import holds about 22,900 lines, and the game folder is unchanged.
- On `dc5fl`: GARbro says "unknown format" (seen in the probe), then Cxdec_Tools `recover` passes as in X2 (283 `.scn`, `Imported: 0 new, 29382 kept`).
- Stop during each of the two attempts: `cancelled`, the work folder removed, nothing imported.
- Let an agent extract on `jktm` with an API runner: the agent uses the bundled GARbro with no approval card.
