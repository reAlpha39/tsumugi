# Bundled tools

## KirikiriTools

Binaries from [KirikiriTools](https://github.com/arcusmaximus/KirikiriTools), release tag `1.7`
(<https://github.com/arcusmaximus/KirikiriTools/releases/tag/1.7>), MIT license: see `LICENSE-KirikiriTools.txt`.
Downloaded unmodified from the release assets; the license comes from the repository's `master` branch.

SHA-256 (`shasum -a 256`):

```
c6f4a6f4d74cd293777cd321cefdeae88ff4dd344c4f2a0bcbc88840aa717cb6  tools/Xp3Pack.exe
db129121b210891eaa9a70e754dfea3399392a3f91bf8a004dedd84c1134ac6c  tools/KirikiriDescrambler.exe
52745037818beb55ef3c3006342658080b652f81fc652020780904ed2cf358d2  tools/version.dll
```

## Machine-local paths

A path that differs per machine (a checkout, a toolchain) goes in `local.env` at the repo root, which is git-ignored:
`KEY=value` lines, `#` for comments. `local.env.example` beside it lists the keys and is what to copy:

```
cp local.env.example local.env
```

The backend tests read it (for example `HIBIKI_REAL_GAME`, which runs `tests/engines/hibiki/test_real_game.py` against
an installed game):

```
BGI_REAL_SCRIPTS=path/to/a BGI project/dump
CATSYSTEM2_REAL_GAME=path/to/first game;path/to/second game
NSCRIPTER2_REAL_GAME=path/to/first game;path/to/second game
TYRANOSCRIPT_REAL_GAME=path/to/first game;path/to/second game
```

The product itself never reads `local.env`; the server's own settings live in `settings.json` under `GT_CONFIG_DIR`.

## VNTranslationTools

`VNTextPatch/` is the `VNTextPatch` folder of `VNTranslationTools.zip` from
[VNTranslationTools](https://github.com/arcusmaximus/VNTranslationTools), release tag `v0.0.41`
(<https://github.com/arcusmaximus/VNTranslationTools/releases/tag/v0.0.41>), MIT license: see `LICENSE-VNTranslationTools.txt`.
It needs .NET Framework 4.8. Two files are not the release asset: `VNTextPatch/VNTextPatch.exe.config` sets
`ProportionalLineWidth` and `SecondaryProportionalLineWidth` to `1000000`, so VNTextPatch does not wrap messages (the app wraps them);
and `VNTextPatch.Shared.dll` is our own build (see the next section). Everything else is unmodified.
The app itself no longer runs it: Artemis `.ast`, BGI, AdvHD, Yu-ris and Kirikiri `.scn` scripts are read and written by
our own Python (`engines/artemis/ast_script.py` and `ast_write.py`, `engines/bgi/script.py`, `engines/advhd/ws2.py`,
`engines/yuris/script.py` and `script_write.py`, `engines/kirikiri/psb.py` and `scn.py`). Two things still use it: the
instructions for "Let an agent extract" (`app/extracting.py`), which tell the agent to look at a `.scn` with it, and
`tests/engines/catsystem2/test_real_game.py`, which compares our reader with it on Windows when `local.env` names a real
game.
The AdvHD changes below are still in our DLL, which no longer reads AdvHD scripts for the app; their notes are history.
The license comes from the repository's `v0.0.41` tag. `FreeMote.dll` and `FreeMote.Psb.dll` are CC BY-NC-SA 4.0,
non-commercial: see `VNTextPatch/FreeMote.LICENSE.txt`.

SHA-256 of the release zip (`shasum -a 256`):

```
37fc44f2c2fb73190b783df44bb58b60ce44e70131942f262ee3bf17dfa12439  VNTranslationTools.zip
```

The source of our build is `VNTextPatch/patches/`: seven `git format-patch` files, one per change below, in order.
They apply to upstream commit `36fbe90`, and live on the owner's fork
[`reAlpha39/VNTranslationTools`](https://github.com/reAlpha39/VNTranslationTools), where `main` `119244d` carries all
seven as commits (merged from branch `tsumugi/bgi-opcodes-ona` `9754c8b`, which is what our DLL was built from;
`upstream` stays a remote for fetching newer releases). Either:

```
git clone https://github.com/reAlpha39/VNTranslationTools.git && cd VNTranslationTools
git checkout main && git submodule update --init --recursive
```

or, from upstream:

```
git clone https://github.com/arcusmaximus/VNTranslationTools.git && cd VNTranslationTools
git checkout 36fbe90 && git submodule update --init --recursive
git am --keep-cr <tsumugi>/tools/VNTextPatch/patches/*.patch
```

`--keep-cr` matters: the sources are CRLF. Checked 2026-11-06: applying the then four patches gives the tree `bd2d8b52…`
of `52784d4`, the pinned-reader commit. Then build with the rebuild steps below.

**BGI no longer runs this tool.** Since 2026-12-25 the server reads and writes BGI scripts itself
(`backend/app/engines/bgi/script.py`, with its opcode table in `opcodes_table.json` beside it). The BGI changes below are
still in the DLL we ship, but nothing uses them. To add an opcode, see "Adding a BGI opcode" below.

### Our change: six BGI opcodes (2026-11-01)

Fork branch `tsumugi/bgi-opcodes`, commit `cb53d2e`, based on tag
`v0.0.41` (commit `36fbe909d02f2e9bb187443e03e2df595f56bfec`). The only difference from upstream is the fix below.

VNTextPatch's BGI/Ethornell amd64 scanner (`EthornellV1Disassembler.OperandTemplates`) has no entries for six opcodes,
so any script containing one aborts with `The given key was not present in the dictionary.` In our two test games
(Happy Weekend, Triple Pairing) that hit 28 of 331 scripts, including main chapters. All six take **no operands**;
this was established by re-implementing `Disassemble` (including its `_largestCodeAddressOperandEncountered` end-of-code
rule and the five specialized readers, which consume no operands except `0x0003`) and walking every script in both
games to its `0x001B`/`0x00F4` terminator. With the six added, all 331 walk clean (was 303).

```diff
diff --git a/VNTextPatch.Shared/Scripts/Ethornell/EthornellV1Disassembler.cs b/VNTextPatch.Shared/Scripts/Ethornell/EthornellV1Disassembler.cs
--- a/VNTextPatch.Shared/Scripts/Ethornell/EthornellV1Disassembler.cs
+++ b/VNTextPatch.Shared/Scripts/Ethornell/EthornellV1Disassembler.cs
@@ -562,6 +562,18 @@ namespace VNTextPatch.Shared.Scripts.Ethornell
                 { 0x045C, "" },
                 { 0x045D, "" },
                 { 0x045E, "" },
+                // Tsumugi: opcodes the v0.0.41 table lacks. They appear in Happy Weekend and Triple Pairing, and
+                // without them Disassemble() throws KeyNotFoundException on any script that uses one. All six take no
+                // operands, established by re-implementing Disassemble (including the
+                // _largestCodeAddressOperandEncountered end-of-code rule and the five specialized readers, which
+                // consume no operands except 0x0003) and walking all 331 scripts in both games to their 0x001B/0x00F4
+                // terminator: 303 of 331 walked clean before, 331 of 331 after.
+                { 0x0462, "" },
+                { 0x0463, "" },
+                { 0x0464, "" },
+                { 0x0468, "" },
+                { 0x0469, "" },
+                { 0x04B0, "" },
                 { 0x0480, "" },
                 { 0x0481, "" },
                 { 0x0482, "" },
```

Rebuild steps (Windows, .NET Framework 4.8 + MSBuild; the `external/FreeMote` submodule is required):

1. `git clone https://github.com/reAlpha39/VNTranslationTools.git` (its `main` holds the patches)
   (or `git clone https://github.com/arcusmaximus/VNTranslationTools.git` and apply the patches)
2. `git checkout v0.0.41 && git submodule update --init --recursive` (skip the checkout on the fork)
3. Apply the diff above, if building from upstream.
4. `dotnet restore VNTextPatch/VNTextPatch.csproj -p:RuntimeIdentifiers=win`
5. `msbuild VNTextPatch/VNTextPatch.csproj -p:LangVersion=9 -p:AllowUnsafeBlocks=true -p:Platform=AnyCPU
   -p:Configuration=Release -p:OutputPath=..\Build\VNTextPatch\`
6. Copy `Build/VNTextPatch/VNTextPatch.Shared.dll` over `tools/VNTextPatch/`, and keep the existing
   `VNTextPatch.exe.config` (the `ProportionalLineWidth` 1000000 setting stops VNTextPatch wrapping; a fresh build's
   config has 1000/670 and would wrap every message).

Only `VNTextPatch.Shared.dll` changes; `VNTextPatch.exe` is byte-identical to the release. The build also emits
`FreeMote.LICENSE.txt`, which is new here (the `FreeMote.dll` and `FreeMote.Psb.dll` binaries were already in the
v0.0.41 release and are unchanged).

A DLL built at a different path has a different SHA-256 (the build embeds the source path), so compare behaviour, not
hashes, when rebuilding elsewhere.

SHA-256: superseded by the AdvHD build below (the BGI opcodes are in it: the branch sits on tsumugi/bgi-opcodes)

### Our change: AdvHD 2.x UTF-16LE strings (2026-11-04)

Fork branch `tsumugi/advhd-wide-strings`, commit `7718cb4`, on top of `tsumugi/bgi-opcodes`. The only difference is
`Scripts/AdvHd/`: AdvHD 2.1.x stores script strings as UTF-16LE where 1.9.x uses cp932, and the opcode table is
identical. The encoding is a flag on the disassembler, tried cp932 first and UTF-16LE only if no disassembler read
the script. The UTF-16 read, skip and write primitives already existed in `IoExtensions` / `BinaryPatcher`.

Measured on the owner's games: 虜ノ桜 `Scn.arc` reads 149 of 151 scripts (15,770 messages, was 0), every message
round-trips through `insertlocal`, and 1.9.x eromanga / toriko / oreno are unchanged (4,636 / 3,577 / 17,753).

SHA-256: superseded by the build below (the UTF-16LE strings are in it: the branch sits on tsumugi/advhd-wide-strings)

### Our change: AdvHD opcodes 0xAF and 0xB0 (2026-11-06)

Fork branch `tsumugi/advhd-two-opcodes`, commit `efb36e4`, on top of `tsumugi/advhd-wide-strings`. Two entries added to
`AdvHdDisassemblerV3`'s table. 虜ノ桜's `T26_s1_15` and `T26_s4_05` were thought to open with a different header; they
open with ordinary `0x01` conditional jumps, and each holds one opcode the table lacked: `0xAF` (`hhffff`, at `0x25b`
in `T26_s1_15`) and `0xB0` (`shhffff`, at `0x113` in `T26_s4_05`). `0xB0` has `0x4B`'s shape and `0xAF` is the same
without its string, the way `0x96` is `0x45` without its string. Each occurs once in the archive (values -1, 0, 0.75,
0, 0, 0), so the meanings are inferred; the lengths are measured, since the disassembly stays in step to the end of
both files, and no field can be a jump address.

Measured on the owner's games: 虜ノ桜 `Scn.arc` reads 151 of 151 scripts (+337 messages: 114 and 223), every message
of the two scripts round-trips through `insertlocal`, and eromanga 4,636, Toriko no Shirabe 3,577 and Ore no Ue de
Agaku 19,539 messages are the same as with the previous build (all archives counted, so oreno's figure is larger than
the 17,753 above).

SHA-256: superseded by the build below (the two opcodes are in it: the branch sits on tsumugi/advhd-two-opcodes)

### Our change: a pinned AdvHD reader and the readers line (2026-11-06)

Fork branch `tsumugi/advhd-pinned-reader`, commit `52784d4`, on top of `tsumugi/advhd-two-opcodes`. Only
`Scripts/AdvHd/AdvHdScript.cs` changes. VNTextPatch has six AdvHD readers (disassembler V1, V2, V3, each with cp932 or
UTF-16LE strings); `Load` used to keep the first that reached the end of a script, and a later reader can read more
messages, or read a script our own English has just changed. Now:

- `Load` tries all six, in the order `cp932-1`, `cp932-2`, `cp932-3`, `utf16-1`, `utf16-2`, `utf16-3`, keeps the first
  that reaches the end (the same choice as before; `insertlocal` writes with that disassembler and string width) and
  prints one line to standard output per loaded script, with the file name as the tool prints it (console code page):
  `AdvHdReaders: <file> used=<reader> accepted=<reader>,<reader>`. No line for a script no reader read.
- The `AdvHdReader` key in `VNTextPatch.exe.config` pins one of the six names. Empty (what this folder ships) is the
  behaviour above; a pinned reader is the only one tried, so `accepted` lists just it, and a script it cannot read is
  `Failed to read file` with no line. Any other value fails with `Invalid AdvHdReader value '<v>'; valid values are ...`.

Measured on the owner's games, one `extractlocal` per script (709 scripts), against the `efb36e4` build above:

- Unpinned: every script's JSON and `Total lines` are identical (eromanga 4,636, Toriko no Shirabe 3,577, Ore no Ue
  de Agaku 19,539, 虜ノ桜 18,445 messages); one line per read script.
- Every script pinned to every reader (4,254 calls): a pinned read succeeds exactly when the reader is in the
  unpinned `accepted` list, and the pinned read of the reader that was used equals the unpinned read.
- 虜ノ桜 `T26_s1_03`: unpinned 189 (`utf16-2`), pinned `utf16-3` 191.
- Toriko no Shirabe `RIO1.arc` `scene_A15.ws2` (original reads only with `cp932-3`), 106 invented English lines
  written with `insertlocal`: read back unpinned it is 101 messages (`cp932-2` first, the bug); pinned to
  `cp932-3` it is 106, every line and name in place. The bytes `insertlocal` writes are identical to the previous
  build's. `T26_s1_03` pinned to `utf16-3` round-trips 191 lines and the file stays UTF-16LE.

SHA-256: superseded by the build below.

### Our change: AdvHD opcode 0x30 (2026-11-07)

Patch `VNTextPatch/patches/0005-fix-read-AdvHD-opcode-30.patch`, applied to the pinned-reader source above. The V3
reader now accepts `0x30` followed by a string and a float (`sf`). Tengoku no Vinea's `main_13.ws2` contains two,
both `se01` and `0.5`; after the change the script disassembles to its end and all 36 jump targets land on instruction
boundaries. The opcode's purpose is inferred, not verified from the engine.

The old reader fails this script; the new pinned `utf16-3` reader extracts 716 entries. Three translations at the
beginning, middle and end were written and read back; every other entry and name matched. The bundled-reader regression
test runs on Windows. All 206 other Tengoku no Vinea scripts gave identical results with the old and new pinned reader.
Built in a temporary copy of the fork, using the build steps above.

SHA-256: superseded by the build below (it contains this change).

```
b4c1b60afd895f09d3dd32397ea2d8d5fe8993b44e513057047835ec5f8aa8be  tools/VNTextPatch/VNTextPatch.Shared.dll
```

### Our change: BGI opcodes 0x17B, 0x20D and 0x4B8 (2026-12-05)

Patch `VNTextPatch/patches/0006-fix-add-BGI-opcodes-0x17B-0x20D-and-0x4B8-to-the-V1-table.patch`, applied on top of
the five changes above (fork branch `tsumugi/bgi-opcodes-ona`, commit `0926f07`). ONE NIGHT AFTER (BGI,
the ONE NIGHT AFTER install) fails on four scripts with the same
`The given key was not present in the dictionary.` as the 2026-11-01 change: `setup` and three click-driven h-scene
scripts (`room_click_h_nana`, `room_click_h_ran`, `room_click_h_tukiko`) use opcodes the table lacks.

Found by walking the four scripts with the table's operand templates (a Python port of `Disassemble`, checked against
the 115 scripts the old build already reads: all 115 walk clean and only these four fail). The three opcodes are given
no operands, the same reading as the 2026-11-01 change, but this one is **inferred, not proven**: with no operands the
walks reach each script's `0x001B`/`0x00F4` terminator, all 500 jump targets in a scene land on instruction boundaries,
every string operand falls in the pool and decodes as Shift-JIS, and the messages pair with speakers as real dialogue
(`room_click_h_nana` also sits `0x017B` where the neighbouring call site puts the known no-operand `0x00FE`). Searching
the operand shapes did **not** single out `""`: 21 shapes for `0x017B`, 14 for `0x020D` and only `""` for `0x04B8` also
walk clean, so a wrong shape here would shift a few string operands rather than break the walk. Playing the three
scenes (and `setup`) after Build/Install is the check that settles it.

Read back with `extractlocal` (`setup` 0 strings, the three scenes 247, 242 and 261) and `insertlocal` (text identical
on read-back; the string pool is rewritten, so the bytes are not). All 115 previously readable scripts give
byte-identical JSON with the new DLL. `backend/tests/engines/bgi/test_script.py` covers a script holding the three
opcodes with our own reader; it does not prove their operand counts.

The 12 message strings in those scenes holding `U+F8F3` + `0x01` (control bytes, not text) come back as `?` from
`insertlocal`; they are translated anyway, and no other script in this game has them.

A rebuild trap: the fork checkout `tsumugi/advhd-pinned-reader` did not contain the `0x30` change below (the branch
ends at `52784d4`), so a plain rebuild silently drops it. It was applied from `patches/0005` before this build; the
branch now carries it (`10e88c2`) and this change (`0926f07`). The AdvHD bundled test that checked for `0x30` went
with the app's use of the DLL for AdvHD (2026-12-25).

SHA-256: superseded by the build below (it contains this change).

```
4670eacc57b99fb1473466d9f7f516d3c2606a6a0f03d12e94cca72ff2e13277  tools/VNTextPatch/VNTextPatch.Shared.dll
```

### Our change: name the opcode the table lacks (2026-12-05)

Patch `VNTextPatch/patches/0007-fix-name-the-opcode-and-offset-when-the-BGI-table-lacks-one.patch` (fork branch
`tsumugi/bgi-opcodes-ona`, commit `9754c8b`). `Disassemble()` used the dictionary indexer, so an opcode the table lacks
threw `The given key was not present in the dictionary.` — naming neither the opcode nor where it was, which is the
normal way this throws for a new game. It now throws
`Opcode 0x020D at 0x724 is not in the operand table`, and the offset is counted from the start of the code.

SHA-256:

```
e2388d5384706cac1be8ff8b87dcd5ead21cad72b2508539feac1a7bce1644b8  tools/VNTextPatch/VNTextPatch.Shared.dll
```

## Adding a BGI opcode

The extraction log names the first opcode a new game's script has and the table lacks, with its offset from the start of
the code:

```
Could not read setup: Opcode 0x020D at 0x724 is not in the operand table
```

Add the opcode and its operands to `backend/app/engines/bgi/opcodes_table.json`, restart the server, then extract the
game again. The extraction job writes only readable scripts into `dump/`, so to run the tool on the script the log names,
unpack that entry from the game's archive with GARbro.
`tools/bgi_opcodes.py` walks a script or a whole dump folder with that table and prints the first opcode each script
lacks; `--solve` also suggests operand shapes (a lead, not proof):

    python tools/bgi_opcodes.py <script or dump folder> [--solve]

`backend/tests/test_bgi_opcodes_tool.py` pins the nine opcodes we added.

## Adding an AdvHD opcode

When a game uses an opcode our table lacks, the script cannot be read and the import log names it:

```
Opcode 0x8D at 0x724 is not in the operand table
```

The game's program holds the shape of every opcode it runs. This prints where its version 3 table differs from ours
(it cannot read a packed program):

```
python tools/ws2_opcodes.py path/to/AdvHD.exe
8D  ours: -  program: ?ssbbhs
```

Add the shape to the game's version in `backend/app/engines/advhd/opcodes_table.json`. The letters are `b` 1 byte, `h`
2 bytes, `i` a 4-byte number, `a` a 4-byte address, `f` a float, `s` a string, and `x*` a 1-byte count with that many
`x`. The program does not say whether a 4-byte number is an address, so the tool prints `?`. A `?` is an address only
if it points at an instruction in every script that has it: write `a` then, else `i`. Restart the server and import the
game again.

Run the tool on every AdvHD game's program you have, and add a shape only when they agree: all games share the table.
`8C`, `8D`, `8E`, `B5`, `B8`, `B9` and `BE` are left out because their shape differs between the owner's games.

## Cxdec_Tools

[Cxdec_Tools](https://github.com/1F1E33-float32/Cxdec_Tools), commit `c25804340610`, MIT license: see
`Cxdec_Tools/LICENSE-Cxdec_Tools.txt`. The repository was gone from GitHub on 2026-12-23. This is our build, not a release asset (the project publishes none), built with
`cargo build --release` using `rustc 1.97.1 (8bab26f4f 2026-07-14)`, stable MSVC x86_64.
It unpacks Wamsoft Hxv4 archives statically, taking the key from the game exe; tested on D.C.5 FL.

SHA-256 (`shasum -a 256`):

```
ea13857b70b74175dc6cbc6ac03c2c70fc49ef26f0ac58fc5d9d977d014acf86  tools/Cxdec_Tools/cxdec-tools.exe
```

## GARbro

`GARbro/` is the console of [GARbro](https://github.com/morkt/GARbro), commit
`b09ee4570ccb1daf6ac56710ee8934dc0b8baeb0` (2023-10-27), MIT license: see `GARbro/LICENSE-GARbro.txt`. This is our
build, not a release asset: the release (v1.5.44) ships only the GUI. It unpacks archives statically for the many games
GARbro knows by name, choosing the scheme from the game exe beside the archive; tested on JK Trouble (old `CxEncryption`).
It cannot recover Hxv4 names: on D.C.5 FL's `data.xp3` it prints `unknown format` and exits 0.

Built on Windows with Visual Studio 2022 MSBuild (`MSBuild\Current\Bin\MSBuild.exe`), .NET Framework 4.8:

1. `MSBuild GARbro.sln -t:restore -p:RestorePackagesConfig=true`
2. Create `.nuget\NuGet.targets` holding `<Project xmlns="http://schemas.microsoft.com/developer/msbuild/2003"></Project>`
   (the old projects refuse to build without it).
3. `MSBuild Console\GARbro.Console.csproj` and `MSBuild ArcFormats\ArcFormats.csproj`, each with
   `-p:Configuration=Release -p:TargetFrameworkVersion=v4.8 -p:SolutionDir=<clone>\` (retargeted from 4.6, whose
   targeting pack the build box lacks).
4. Ship `bin\Release` without `*.pdb`, `*.xml` and the localisation folders (`ja-JP`, `ko-KR`, `ru-RU`, `zh-Hans`);
   the console runs without them.

`GARbro.Console.exe.config` has one addition of ours, `<loadFromRemoteSources enabled="true"/>`. Windows marks the files of a
zip downloaded with a browser, and without that line .NET refuses to load GARbro's format DLLs from a marked file: every
archive is then `unknown format` (seen on Windows on 2026-12-23).

The other DLLs are NuGet packages restored by step 1, shipped unmodified: SharpZipLib 1.3.3 (MIT), NVorbis 0.10.4
(MIT), NAudio 1.10.0 (Ms-PL, <https://github.com/naudio/NAudio/blob/v1.10.0/license.txt>), and System.Buffers 4.5.1,
System.Memory 4.5.4, System.Runtime.CompilerServices.Unsafe 4.6.0 and System.ValueTuple 4.5.0 (MIT, .NET).

SHA-256 (`shasum -a 256`):

```
06e5a2ed86530cd299bd8680c8d35e149f08dbd0ff55853011bbfe05dce421c6  tools/GARbro/ArcFormats.dll
c14e135576679e6471b5441edeb2a1f580800e9b925e2269c6162b97d80d9798  tools/GARbro/ArcFormats.dll.config
54039fde222592c911536b0bd3f4d931bd580c66afd96eaefece34ea872f2982  tools/GARbro/GameData/Formats.dat
f2deef0ac329b7e53b1cd5cbdcad140a37e875046b401fb0d3bcbe9297e4ce64  tools/GARbro/GameRes.dll
5ac8ef58fd332253733e98c06ebe74b2f7aadc6e7a2ae00d47f3c41ba5fce115  tools/GARbro/GameRes.dll.config
d54565448ed2c2039a7393e6d6f4d0f14c954ad8553651fbd243c488338f8317  tools/GARbro/GARbro.Console.exe
bf205e1dc3afeb3d6ccbe02294efe095214e1a6c006adca32995ad37f03ae391  tools/GARbro/GARbro.Console.exe.config
c287e9b07a8251828f35914364c89a37db606b0c1d64457f9eb8fa2258f0dee3  tools/GARbro/ICSharpCode.SharpZipLib.dll
bc4bacc3b8b28d898f1671b79f216cca439f95eb60cd32d3e3ecafbecac42780  tools/GARbro/NAudio.dll
5ea5734bc1b921b8753aa94a21a521658f439c47ab272b794a6fd0207531c673  tools/GARbro/Net20.dll
cf47c2fa6f44866b6001f006bdef491176163e8e14faf09b65964222483ebde1  tools/GARbro/NVorbis.dll
423200010a7684763451473a4fb206dfa074fc8249676621ef9d9a13417d364d  tools/GARbro/System.Buffers.dll
3cb4f4f803c41b22c97ec61f752f93efc7be9328f8ceaa9ab0f36d3c5b563ef7  tools/GARbro/System.Memory.dll
c4c3842dddfef79afa8a3ead085429f343d52165f8c4054b0cf4b1003d51343f  tools/GARbro/System.Runtime.CompilerServices.Unsafe.dll
d6fb0dcfee1490a8168117ed1b55758f11db38475417b3668d19f89dcb55cbdd  tools/GARbro/System.ValueTuple.dll
```

## xp3-brute

[xp3-brute](https://github.com/xmoezzz/xp3-brute) is the last step of Extract with bundled tools on a Kirikiri game: it
runs the game's own decryption module in an emulator. Most games do not need it: GARbro, Cxdec_Tools or the plain and
single-byte XOR reader in `extract_attempts.py` come first. If the file is missing, the job logs that the step was
skipped and goes on.

The executable is `v0.3.7-tsumugi.1` of [our fork](https://github.com/reAlpha39/xp3-brute), because one built from upstream may not be
passed on: it links Unicorn (GPL-2.0) together with code under Apache-2.0 only and a GPL-3.0 crate. The fork has its own
`src/win32_host.rs` in place of the one adapted from retrowin32, and turns the features `gpu` and `magic-sniff` off. The
executable is GPL-2.0 (`xp3-brute/COPYING`); `LICENSES.txt` covers the parts inside it. Its complete source, with every
component, is `xp3brute-v0.3.7-tsumugi.1-source.tar.xz` on [the fork's release page](https://github.com/reAlpha39/xp3-brute/releases/tag/v0.3.7-tsumugi.1)
and beside each Tsumugi release zip. Attach that file to every release that holds the executable: GPL-2.0 asks for it.

**Pinned at `7547afd`, not at master (`0bc162e`, 2026-12-05).** The next commit, `f2892d5` "Support host-backed
initialization for legacy Kirikiri x86 TPMs" (`src/x86_filter.rs`, `src/win32_host.rs`), regresses the extraction of
`rearo`'s `patch.xp3`: `summary total=7 solved=2 unresolved=5` and 2 of 8 files, against `solved=7` and all 8 with
`7547afd` and with the previous pin `c82cb14`. Checked by staging that game the way `attempt_xp3brute` does
(`*.exe`/`*.dll`/`*.tpm` plus `plugin/`, one archive) and running
`xp3brute unpack patch.xp3 <out> --exe reaero.exe --filter-exe <staged> --no-hx-name-bootstrap --no-progress`; it
reproduces, `--compute cpu` does not change it, and nor does pointing `--filter-exe` at the real game folder
instead of the staged copy (`solved=2` either way), so it is not our staging. The commit is the merge of upstream
PR #9 (`work/legacy-kirikiri-plugin-host`), which rewrote the emulator's initialization, thread-context and
`QueryFunctions` handling. Re-check `rearo` before moving past `7547afd`. The seven commits
between `c82cb14` and `7547afd` are name recovery for Nana, Yakimochi, MadoCrypt and HXV4 sprites, and change nothing
on `rearo` (byte-identical) or on `dc5`'s `patch.xp3`.

The fork's version is `7547afd5a177cfa6f5fa848e2bf39a41e06f0d1c` with those changes. It gives the same files, byte for
byte, as an unchanged build of that commit (`7e4587225aca2c87f27b66b1f33fdb4f230981c6fee6b56206e428a9d3cc25d2`): checked
2026-12-24 on `data.xp3` of `rearo` (2,686 files) and `ousama` (1,057) and on `rearo`'s `patch.xp3` (7).

```
b5474276e20d7188cc07af3f215f7d08811fba99f7eb5f1b522018e6bde014e2  tools/xp3-brute/xp3brute.exe
6f04ae8364d0079a192b14635f4b1da294ce18724c034c39a6a41d1b09df6100  tools/xp3-brute/COPYING
18df54a7670ff81d39ef8c6be8794daab5afd53e910ea6e82a303db9edfe9802  tools/xp3-brute/LICENSES.txt
0f61e186a7d8c97badedab9c16c894ea2e8b372c7c6e3f1ad3aa8c3a2e53cca3  tools/xp3-brute/THIRD_PARTY_NOTICES.md
```

## KrkrPatch

[KrkrPatch](https://github.com/crskycode/KrkrPatch), tag `v1.2` (release published 2026-02-25), is GPL-3.0
licensed; see `KrkrPatch/LICENSE-KrkrPatch.txt` (the repository's `LICENSE.txt` at that tag). `KrkrPatchLoader.exe`
and `KrkrPatch.dll` are the author's prebuilt release asset (`KrkrPatch_v1.2.zip`), unmodified, not our build.
`KrkrPatch-1.2-source.zip` beside them is GitHub's archive of the same tag (`archive/refs/tags/v1.2.zip`).

The loader starts a game and injects `KrkrPatch.dll`, which serves the game's reads from a plain `patch.xp3`; it is
used for Kirikiri games that reject `version.dll`.

SHA-256 (`shasum -a 256`):

```
012187290bc61f38f2cd8b31eaa524c9e74689cb939a512098408d2660d6a059  tools/KrkrPatch/KrkrPatchLoader.exe
27fdd7b525f4d9ab5b7a7e5913d5fdf201f45d6b0b04725d14f9d231fe49e5ff  tools/KrkrPatch/KrkrPatch.dll
3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986  tools/KrkrPatch/LICENSE-KrkrPatch.txt
3384fa988cdbe9959746dec356a78066f84b52a45cb79a2d11686de5940320c7  tools/KrkrPatch/KrkrPatch-1.2-source.zip
```

## Codex CLI (not bundled)

Codex runners (`type: codex`) drive OpenAI's Codex CLI with the machine's own ChatGPT login. It is not bundled: install it
on the Windows box (`npm install -g @openai/codex`, or the release `codex.exe`), run `codex login` once in the owner's
desktop session, then set its path in Settings > Host and access > Codex path (`codex` if it is on PATH, or the full path
to `codex.exe`). Every call runs `codex exec` read-only in an empty temp folder with the prompt on stdin, the machine's
config and rules files ignored, web search and its other tools off. The nav rail's usage panel reads the plan's limits
through `codex app-server` (no model call).

A codex runner's Reasoning sets `model_reasoning_effort`: Off sends `minimal`, Default sends nothing (the model's own
default), and Low, Medium, High, Extra high (`xhigh`) and Max (`max`) pass through. API runners offer the same levels
(`reasoning.effort` on OpenRouter, `reasoning_effort` elsewhere; Off sends `none`). Which levels a model accepts is the
provider's call (codex-cli 0.178.0 lists low, medium, high, xhigh, max and ultra); a level the model lacks fails the call
with the provider's own error.
