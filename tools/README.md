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

## VNTranslationTools (not bundled any more)

`VNTextPatch` from [VNTranslationTools](https://github.com/arcusmaximus/VNTranslationTools) read and wrote the scripts of
five engines until our own Python took over, the last one (Artemis) on 2026-12-26. It was then removed. Our readers follow
its order of lines and its opcode tables, so its MIT license stays here: `LICENSE-VNTranslationTools.txt`.

To compare with it again, take the folder and its notes (our seven changes, build steps, checksums) from the git history,
`git show 22c4d84b:tools/README.md`, or build the owner's fork
[`reAlpha39/VNTranslationTools`](https://github.com/reAlpha39/VNTranslationTools). It includes FreeMote, which is for
non-commercial use only.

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
