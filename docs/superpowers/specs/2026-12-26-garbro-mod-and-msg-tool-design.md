# GARbro-Mod in place of GARbro, and msg-tool beside it

Date: 2026-12-26. Status: approved by the owner on 2026-12-26. Corrected the same day after two reviews (sections A to F),
before anything was built; the tool order, the forks and what ships did not change.

## Problem

Extract with bundled tools runs GARbro first. Our GARbro is a build of the original project's last commit (2023-10-27).
It does not know newer games: on `daunyasan` it says `unknown format`. It reads no Wamsoft Hxv4 archive (D.C.5 and
later). GARbro-Mod reads only the Hxv4 games it has a list for, and none of the four it was tried on. So those games
depend on Cxdec_Tools alone, whose repository is gone from GitHub. When it fails, only xp3-brute is left.

## Goal

More games come out of the first tool that is tried, and Hxv4 games have a second static tool. Scripts from the games
that work today come out byte for byte the same.

**Non-goals.** msg-tool's script reading and writing (our Python does that). Its list of 510 game titles for older
Kirikiri encryption: it needs the owner to pick a title, and GARbro-Mod picks one from the game exe. A new button or
setting. Any change to import, Build or Install.

**What would make this a failure.** A project that imports only menu scripts and looks finished; a file written outside
the work folder; a program in the public repo that we have no right to pass on.

## What was measured

On the Windows box, 2026-12-26. Games and dumps were only read. Scripts were compared by SHA-256 with each project's
dump.

| Game | Our GARbro | GARbro-Mod 1.0.2.3 | msg-tool |
|---|---|---|---|
| `hpywkd`, `3pairfd`, `one-night-after` (BGI) | all scripts | all | all |
| `rearo2`, `rearohx3-2` (Artemis) | 67, 302 | all | all |
| `jktm` | 146 of 146 | 146 | 146 (title given) |
| `daunyasan` | unknown format | 34 of 34 | 34 (title given) |
| `dc5fl`, `dc5t4lm`, `doinaka`, `dracuriot` (Hxv4) | unknown format | unknown format | 283, 59, 35, 7: all |
| `dc5` (Hxv4) | not run | not run | 402 of 404; the other two are not in `data.xp3` |
| `chaosverse`, `rearo` `patch.xp3` | unknown format | unknown format | errors, no files |

- **Hxv4 needs no title.** msg-tool takes the key from the exe beside the archive and unpacks in 5 to 8 seconds, with no
  copy of the archive first.
- **Scene names need no new code.** msg-tool leaves hashed names. Its output then went through the app's own
  `name_unnamed_scenes`, `_select_scripts` and `check_scripts`. All six Hxv4 games passed, with 396, 283, 59, 35, 7 and
  107 scenes. In the five that have `.scn` in their dump, every name and every byte is the same. No PSB left without a
  name holds text, except that eight in `dracuriot` are PSB version 4, which our reader does not support.
- **The BGI and Artemis fallback works.** With GARbro made to fail on every archive and msg-tool in its place,
  `extract_scripts` gave all 151 scripts of `hpywkd` and all 302 of `rearohx3-2`, the same bytes. The largest archive
  took 1.3 GB unpacked.
- **BGI time**, all 67 archives of `hpywkd` (4.2 GB), one run each: the app today 77 seconds, the app with GARbro-Mod
  93, msg-tool unpacking everything 24. An earlier figure of 1 to 2 seconds for msg-tool was wrong: that test skipped
  every archive over 6 MB.

## Approaches

- **GARbro-Mod first, then msg-tool, for every engine (picked).** The owner's order. GARbro lists an archive and takes
  only the scripts out; msg-tool can only unpack a whole archive. One rule for all engines.
- **msg-tool first for BGI and Artemis.** Saves about a minute on a large BGI game, once per game, and writes the whole
  game to disk to do it. Suggested earlier because of the wrong figure above. Dropped.
- **msg-tool only.** Smaller, but it needs a title for older Kirikiri games.

## Decisions

### A. GARbro-Mod 1.0.2.3 replaces GARbro, unchanged

- `tools/GARbro/` keeps its path and `GARbro.Console.exe`, so the commands in `garbro.py` do not change. MIT licence.
- **Shipped:** the release's console and every unpacker (owner). `-l` lists 686 lines, ours 467. Our `ARC/ZENOS` type is
  gone; no engine of ours uses it.
- **Left out:** the window, its WPF libraries, `Image.Convert`, `.pdb`, `.xml`, translations, and three name lists:
  `motto_haramase...lst` (C has its names), `NCFileMap.dat` and `NCFileMap.idx` (NonColor games only, an engine we do not
  support).
- **Also left out: Microsoft's two cabinet DLLs.** Their package names no licence. GARbro then cannot open an ordinary
  Windows `.cab` file; `-l` still lists the same 686 lines and the other formats load. This is the only unpacker lost.
- The other libraries are MIT, Ms-PL, BSD or Apache-2.0, and SQLite is public domain. That leaves 59 files, 21.6 MB;
  the full list, licences and hashes go in `tools/README.md`.
- **One change of ours:** `<loadFromRemoteSources enabled="true"/>` in `GARbro.Console.exe.config`, as today. The
  release lacks it, and .NET then refuses the format DLLs of a zip downloaded with a browser. The set, with every file
  marked as downloaded, passed on `rearohx3-2`, `daunyasan` and `jktm`, and before the cabinet DLLs were taken out on all
  of `hpywkd`.
- 1.0.2.4-rc.1 has no console, so it is not used.
- **A public backup.** `reAlpha39/GARbro` is an untouched fork, in case the original goes away as Cxdec_Tools did.
  Tsumugi ships the original release's files, not a build of the fork.

GARbro exits 0 on every error, and an error stops the rest of that call's entries. So the Kirikiri chain gets three rules,
for our GARbro as much as for the Mod. On the 18 projects none of them fired on a healthy extraction.

1. A script it was asked for and did not write is a failure, and the next tool tries.
2. So is a last output line that is not `Extracting <name> ...`: the last script may be cut off.
3. GARbro does not pass when more than half the names in one of the archives are hidden (`_hides_names`). The Mod can open
   some Hxv4 games without their real names, and a readable `patch.xp3` beside such a `data.xp3` would pass as the game.

### B. msg-tool, from our own fork

**The unchanged program may not be passed on.** msg-tool is GPL-3.0-or-later, but its Kirikiri part links `libsteamless`,
which is CC BY-NC-ND 4.0 (non-commercial, no changed versions). GPL-3.0 does not allow that combination. This is the
xp3-brute case again. The other 227 packages are GPL-3.0 themselves or under licences that go with it.

The fork is `v0.4.0-alpha.3` (`dcc8a29512a7025577f395d93b89e6666b23f8e6`) with two changes:

1. **`libsteamless` removed.** It unwraps a game exe protected by Steam when the first read of the key fails. Such a game
   now falls through to Cxdec_Tools. None of the six Hxv4 games needed it.
2. **Unsafe entry names refused.** msg-tool joins an archive's entry names to the output folder without a check. On a
   crafted archive the release wrote four files outside the folder, one by absolute path. With the change it wrote none,
   and each refused name counts as an error. The rule is the one in `garbro.unsafe_names`. It covers `export` as well as
   `unpack`, because the extract agent may run either.

- Built with every unpacker and script format, without the image and audio converters (owner): 7.2 MB. The build command
  and toolchain go in `tools/README.md`.
- `tools/msg-tool/` holds the exe, `COPYING`, and the licences of the parts inside it. The complete source, with every
  package, is attached to the fork's release and to every Tsumugi release that holds the exe, as for xp3-brute.
- Creating the public fork and its release is done only when the owner says so at that point.

### C. The names-only list

- `tools/msg-tool/names.txt.gz`: 194,913 of the 194,929 file names in GARbro-Mod's `motto_haramase...lst`, without their
  hashes. The other 16 hold a `|`, which Windows does not allow in a file name. 0.5 MB against 15.8 MB for the original.
  `gzip` reads it, nothing is unpacked to disk. MIT, origin in `tools/README.md`.
- The hash is computed when needed: BLAKE2s-256 of the name plus `xp3hnp`, in UTF-16LE. **Only `A` to `Z` are
  lower-cased**; Python's `lower()` also changes full-width letters and gives a wrong hash (two scenes of `lovelet01`).
- After msg-tool, a file still named by a 64-digit hash gets its name from the list, then `name_unnamed_scenes` runs.
- **It changes no import in any game we have.** Every story scene is named without it. It names `.ks` files (8 of 8 in
  `dc5`, 17 of 31 in `lovelet01`, all menu and system scripts), and `_select_scripts` ignores `.ks` when there are
  scenes. It can only help a scene that does not hold its own name. Included because the owner asked for it; dropping it
  removes this section and nothing else.

### D. The order

| Engine | Order |
|---|---|
| Kirikiri | GARbro-Mod, msg-tool, Cxdec_Tools, xp3-brute |
| BGI, Artemis | GARbro-Mod; msg-tool for an archive GARbro-Mod cannot list or extract |

- **Kirikiri:** msg-tool runs on each group of archives just before Cxdec_Tools, after the existing space check. One
  archive that fails, fails the step for its group. Its output goes through the same naming, `_select_scripts` and
  `check_scripts`, and is removed before Cxdec_Tools starts.
- **A scene left without a name.** msg-tool does not pass when a file it could not name is a scene with text; Cxdec_Tools
  then tries. A file our reader cannot open does not stop it, but the log gives the count.
- **At most 3 minutes** for one archive (owner), so a hang does not use up the job's 30. The games measured took 5 to 8
  seconds. A timeout, a missing exe or an exe Windows blocks fails only msg-tool's own step, and msg-tool is then left out
  for the rest of the job.
- **msg-tool passes only with `.scn`.** With `.ks` alone the names are a guess, and a few known names would import a
  handful of menu scripts and end the chain. Those games go on to Cxdec_Tools as today.
- **BGI and Artemis:** no game we have needs the fallback. It is there because the owner asked for the order. It is
  used when GARbro cannot list an archive, or does not write an entry it was asked for. It unpacks the archive once and
  takes the files as the archive's entries. For BGI every file is tested for the script magic, not only the first, and an
  empty file is reported as unread. The checks after that are the same. Before it unpacks an archive it wants 2.2 times
  that archive's size plus 1 GB free (small BGI archives grew up to 10.7 times), and it removes the files before the next.
  If msg-tool fails too, the result is what it is today.

### E. Calling msg-tool

- `unpack --xp3-no-mdf-decompress --xp3-no-simple-crypt <archive> <folder>`. Without the two flags the scripts differ
  from what the other tools give.
- It exits 0 even when files fail. The step reads the last line (`OK: N, Ignored: N, Error: N, Warning: N`) and fails
  when that line is missing or `Error` is above 0. (`OK` counts the archive itself, so it is never 0.)
- Its other output is not logged: on `rearo` it prints 2,688 lines. The last line is.
- It drops the last extension of the output folder's name, and `_select_scripts` looks for a folder named like the
  archive. So the step passes `out\data.xp3.x`, which gives `out\data.xp3`.
- It runs through `Run.tool`, so Stop and the job's deadline end it.
- If the exe is missing, the job logs that the step was skipped and goes on, as for xp3-brute.

### F. The extract agent

`KNOWN_TOOLS` and the instructions in `extracting.py` get msg-tool, with the command above and the note about its exit
code. The GARbro row says GARbro-Mod. The agent uses msg-tool only for an archive with visible names that GARbro cannot read,
and may give a game title. An archive with hidden names stays with Cxdec_Tools, because the agent cannot turn hashes into
names. The agent's output folder for it is removed after the run like the others.

## What changes

`tools/GARbro/`, `tools/msg-tool/`, `tools/README.md`; a small `app/msg_tool.py` (command, summary line, names);
`extract_attempts.py`, `engines/bgi/extract.py`, `engines/artemis/extract.py`, `extracting.py`, `extract_checks.py`; a fake
msg-tool and the
tests of those files; `test_bundled_tools.py` (hashes, licences, and no `steamless` in the exe). No screen changes.
`tools/` grows from 25 to about 50 MB.

## Left to the builder

File layout and test names, and which licence texts go beside the exe files.

## Field check

On a second server with its own config folder, new projects only, no Install: one Hxv4 game (`dc5fl`), one older
Kirikiri game (`daunyasan`), one BGI, one Artemis. Script count and hashes must equal the existing project's dump. Then
the same Hxv4 game with the msg-tool exe renamed, which must still pass through Cxdec_Tools.

The BGI and Artemis fallback cannot be reached that way, so it has a gate before the merge: a fake GARbro that prints
`unknown format` with the real msg-tool, on `hpywkd` and `rearohx3-2`, hashes compared.

## Found on the way

`lovelet01` holds 48 lines, all from menu scripts. It was extracted on 2026-11-01, 2.5 hours before scene naming was
committed, and its log says 114 possible scenes had no name. The game has 107 story scenes; the 105 read so far give
14,199 entries. Extracting it again with today's version should bring them in. This part does not depend on it.
