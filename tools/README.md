# Bundled tools

**Extract with bundled tools** runs these, in this order. It stops at the first one whose scripts pass the check, and a tool
only reads the game folder:

| Engine | Order |
|---|---|
| Kirikiri | GARbro, msg-tool, Cxdec_Tools, xp3-brute |
| BGI, Artemis | GARbro; msg-tool for an archive GARbro could not read whole |

The other engines need no program from this folder. The rest here: `KirikiriDescrambler` opens scrambled `.ks` files,
`Xp3Pack` builds a Kirikiri patch, `version.dll` or KrkrPatch loads it in the game, and `version.dll` also does Dump by
playing.

**A Tsumugi release needs two source files beside its zip,** because the GPL asks for the source of the programs we changed:

- `msg-tool-v0.4.0-alpha.3-tsumugi.1-source.tar.gz`, from [the msg-tool fork's release](https://github.com/reAlpha39/msg-tool/releases/tag/v0.4.0-alpha.3-tsumugi.1)
- `xp3brute-v0.3.7-tsumugi.1-source.tar.xz`, from [the xp3-brute fork's release](https://github.com/reAlpha39/xp3-brute/releases/tag/v0.3.7-tsumugi.1)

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
It unpacks Wamsoft Hxv4 archives statically, taking the key from the game exe; tested on seven games, D.C.5 FL first. It
runs after msg-tool, which reads the same archives faster, and is what reads them when `msg_tool.exe` is missing.

SHA-256 (`shasum -a 256`):

```
ea13857b70b74175dc6cbc6ac03c2c70fc49ef26f0ac58fc5d9d977d014acf86  tools/Cxdec_Tools/cxdec-tools.exe
```

## GARbro (GARbro-Mod)

`GARbro/` is the console of [GARbro-Mod](https://github.com/crskycode/GARbro), a living fork of
[GARbro](https://github.com/morkt/GARbro), release `GARbro-Mod-1.0.2.3` (commit `009c09de1ba67754d9aa8a580a7b2e21a1831cd6`), MIT
license: see `GARbro/LICENSE-GARbro.txt`. The files are the release's own, not our build. It unpacks archives statically
for the many games it knows by name, choosing the scheme from the game exe beside the archive; tested on Kirikiri, BGI and
Artemis games. An archive it does not know prints `unknown format`, and it exits 0 whatever happens. It replaced our build
of the original GARbro (`b09ee4570ccb1daf6ac56710ee8934dc0b8baeb0`) on 2026-12-26; every format type of that build is still
there except `ARC/ZENOS`. [`reAlpha39/GARbro`](https://github.com/reAlpha39/GARbro) is an untouched fork that holds this
commit, in case the original goes away.

Taken from `GARbro-Mod-1.0.2.3.zip` (SHA-256 `1c84d4b9485372729fc0b8825c87e63064033fbfdfbb07c9b536ff74041411d1`), 59 of its
files:

- **Kept:** the console and everything that opens archives. `GARbro.Console.exe -l` lists 686 lines, as the full release does.
- **Left out, not needed by the console:** `GARbro.GUI.exe` with its WPF libraries, `Image.Convert.exe`, `*.pdb`, `*.xml`
  and the translations.
- **Left out, three name lists:** `motto_haramase...lst` (its names are in `msg-tool/names.txt.gz`), `NCFileMap.dat` and
  `NCFileMap.idx` (NonColor games, an engine Tsumugi does not support).
- **Left out, no license:** the two `Microsoft.Deployment.Compression*.dll` of the package `MSFTCompressionCab`. GARbro then
  cannot open a Windows `.cab` file; nothing else changes.

`GARbro.Console.exe.config` has one addition of ours, `<loadFromRemoteSources enabled="true"/>`. Windows marks the files of a
zip downloaded with a browser, and without that line .NET refuses to load GARbro's format DLLs from a marked file: every
archive is then `unknown format` (seen on Windows on 2026-12-23).

The other DLLs are unmodified packages; `GARbro/LICENSES-libraries.txt` lists them with their licenses.

SHA-256 (`shasum -a 256`):

```
f53daf85fad18baa20939c8b20854ec8c6f8f0fda5ae576c9f62991aecd728fe  tools/GARbro/ArcExtra.dll
22135948781a9f1352b32233eb9aa7aed64ce592a7eb5de460d2c0097db07de4  tools/GARbro/ArcExtra.dll.config
ed5f2708927a0ee40b0efa8c4e7a4e4b698c12c51ddc77190cd402510d513c97  tools/GARbro/ArcFormats.dll
270dd53192815add06995361022dfae2cfc794a230a720827f5ed86184b0c6f7  tools/GARbro/ArcFormats.dll.config
eb1ca836525c42fc014ae8a2dc2faef8ebfd7abfb3a95a676703edf01c49db84  tools/GARbro/ArcLegacy.dll
e0df2129cf716c78f9dffa12f595428ab0fc323b1b01f4cb1ec921b9d93cdf81  tools/GARbro/ArcLegacy.dll.config
0cf54e941f45b1694152ac8aeeab5be9a5201d7eedc2f735e9046f062f139b53  tools/GARbro/BCnEncoder.dll
b9be225063940c935bec68f65835c053915a41d21758bdf0dfccf9457b96a6c8  tools/GARbro/CommunityToolkit.HighPerformance.dll
7f07e8d6850d862159b4bf339627d07dd7732f8454bb9da974715c55bb27824b  tools/GARbro/Concentus.dll
34dd2ad9500a937de43ea062fff0b1bd41831ba5ca077e69ae357e31a873c340  tools/GARbro/Concentus.Oggfile.dll
95e7511d2a22e29f25dd61f40803cc28da340c5bd33ceb3caa9ff0b74ad91e0d  tools/GARbro/GameData/bonk_ntr_1.lst
3f54faeb70139558a6d20e7e5b7dd98baaa3adc87cac6dce1cdb89f0c608225b  tools/GARbro/GameData/Formats.dat
7f8d7ae6b9978968244dc4be1edfb9f2acdf46e1dd757eee4918cb0da96bc0b2  tools/GARbro/GameData/gx4_bsz_visual.lst
ffa2fb2876568fb0950e22d06849a452095b0dc9cca960dedad5131b52319075  tools/GARbro/GameData/hibiki_works.dat
e470c447edca843270aa29105b004dec6600f75fbf1234e7903dc728b0d82aa3  tools/GARbro/GameData/kirikiri_bracon.lst
ced5a2b57487be4713e792346d01070b9079e82fc5863df4bb88850415c2132b  tools/GARbro/GameData/kirikiri_keikan.lst
3c608f393b71fd0a687a1dda21d4a5527c466088f4dd22c0f7864d8e9dc9fa40  tools/GARbro/GameData/kirikiri_rhapsody.lst
34ba49a1326685d7bf2457cf16e43150dadb1214b8505a6b034b7d6937f2f304  tools/GARbro/GameData/littlewitch.lst
bb3b874e3c2133aacbe0b3d0e7cc43a4bc52b098ce0ccc51d2e1fefba381a267  tools/GARbro/GameData/logg_ak.lst
32c5d66d4d39b4faf1412df4666936b7ab1a8a49f6b99ed887bb4f740c6c49ea  tools/GARbro/GameData/logg_pl.lst
4b75762b151b711af6f504aa832c6b126b3007fb508e0acfcf748318b326e316  tools/GARbro/GameData/logg_th.lst
b8b7a109779419dd34f48d71a8f21afc3c2cd42c6a7f109b9cde630026952ce9  tools/GARbro/GameData/nekopack.lst
1f10e77760df2eeee9bb95aad5e00a27662baa7ddc7246e7ad768ea7262bb0d2  tools/GARbro/GameData/tanuki.lst
e98b3d4e859688a192ae46d258d9e55ccdd36328fe330438bee17e89e5b1de99  tools/GARbro/GameData/yuyuyu_A.lst
1e82b92b020fdd9fc4a4a263d9a46dbc83056870ae91c2ec69667d53bb3e75ca  tools/GARbro/GameRes.dll
805ee725a66691aa63e794605b32f19364fcfa7e0eb4d54e92237b7367515045  tools/GARbro/GameRes.dll.config
8f8f6c2eb0c34b6c47f5c4687ee36d52de6bdea1b473ec0db7225495ad495e8d  tools/GARbro/GARbro.Console.exe
676d9acf870281dee5482b84239a18e44437c095b63a92926c35b4ef87dd0961  tools/GARbro/GARbro.Console.exe.config
cb9c05b5a1e1db26ff43490ee26f2e02abae3f321d2dd5ddd43a68da48eab83d  tools/GARbro/ICSharpCode.SharpZipLib.dll
6dade79664f48a163d6864c84a0a6c5c55b856bdfaf34ba187c87f18f9167238  tools/GARbro/K4os.Compression.LZ4.dll
3af2d4f4ad5b50c8e78da20c3716781978beff0b684069d5c9fc2957490b26c3  tools/GARbro/LICENSE-GARbro.txt
6aaff11cf37a514826cd11731c40bd70d66a5fa91a99fda4d3dfb29d38da8589  tools/GARbro/LICENSES-libraries.txt
3a4e851ee5fc0f6182aa5a3d65dc56fcd6979b65334b5c3b92fbdc791457c0ab  tools/GARbro/Microsoft.Bcl.HashCode.dll
32ce9e02933c5f917fda4717a024fb5bf2803d72e2efdf0945430bbbac6ff4c3  tools/GARbro/Microsoft.Bcl.Numerics.dll
e9a9d281c1a708aaae366f82fd6a1742f65da2918cc4fa5eaaaada0be24277d9  tools/GARbro/Microsoft.Win32.Registry.dll
ca03780217139b37f7f5b6921d59defb8d24988315b16b167a77fa88caa7d00f  tools/GARbro/NAudio.Asio.dll
fcf493fc47a2f478a65303886b975fbdbf714cbb1f2d79f7fce97e4bb16b01a8  tools/GARbro/NAudio.Core.dll
8bf0f2e8dadf3967757191c2212c269333ccd9d7e59839eea968212c64787be9  tools/GARbro/NAudio.dll
f246e29921797b173b54229685e997a11f9cc388fa1e589c212328abd7a94ebe  tools/GARbro/NAudio.Midi.dll
618ef0e49d64e7a66dfe64bbf6ae81705b9d9683d8a9f321e5c3024d666bdf82  tools/GARbro/NAudio.Wasapi.dll
cf92f2f143c22806b88c82f7ec1556f0d814bbd81aca998814709b0da7437f12  tools/GARbro/NAudio.WinForms.dll
749a01ebbb5edd8b1a03c5263b04de6acadecf52e4cc84d7412bc6e93f180958  tools/GARbro/NAudio.WinMM.dll
ec653f90599281451cdb4957a0dcf156114772fab2a422891a747d6215da2fe1  tools/GARbro/Net20.dll
f0c07af0e84d4dd4da4bd7823ba4535bc0481b3bf623ed40b659b68147a6bb75  tools/GARbro/Newtonsoft.Json.dll
2c6c2281c29344679c97df33a283897ab60c6a676c858d7c675209195315e982  tools/GARbro/NVorbis.dll
4c4e10e4ec27de7bff5b3f4da3cb95f616db6d6eb6570267e004cd0650ee1c8e  tools/GARbro/SixLabors.ImageSharp.dll
41ab3e898db8f34a1172ac96b825c28cf1fb2f96c01192a6ed19fba4121cc120  tools/GARbro/Snappier.dll
2d78d770c9cb997199154ae8c018b9f1d1efbc86729f7264dde6dbad2a12cac3  tools/GARbro/System.Buffers.dll
77dac4e1aa63161d6aff363030a801945d6b8d5b823a6b460b2c2be9ec38d3b7  tools/GARbro/System.Data.SQLite.dll
d5e8e4866f9cfa66f7765660f84b210198893e55335487afe5ebda342c0e913d  tools/GARbro/System.Memory.dll
20c2fa81b8c70d651099d762954f285fd4f942e63b2d7217c145dab8d4b2f4c9  tools/GARbro/System.Numerics.Vectors.dll
08cbd7278b66f1e68425a82d4b97181a4130d93e3dd91831407aba7212ccdacf  tools/GARbro/System.Runtime.CompilerServices.Unsafe.dll
8e71e09c1a2706704333d3ad20e286ace441c8b512dd2dbb6dc69540daec54c8  tools/GARbro/System.Security.AccessControl.dll
b4d8e15adc235d0e858e39b5133e5d00a4baa8c94f4f39e3b5e791b0f9c0c806  tools/GARbro/System.Security.Principal.Windows.dll
df181619be95bbef44bfdb9a07dc702c2b4e1bae005b53d9d5e686bb2584ce12  tools/GARbro/System.Text.Encoding.CodePages.dll
af4e13ef418fd89b432de20cd1dfb7fa10a7179c8dd049c9856316e50c5949ca  tools/GARbro/System.Threading.Tasks.Extensions.dll
abba216bb69d09f5b9dfb9542cc83e6c2fa953604fd097c1da499de08b4a47aa  tools/GARbro/x64/libwebp.dll
1111916dc329a13bd627b2cd90c9b2263de9923fd0bb6059c69c52332f360c37  tools/GARbro/x64/SQLite.Interop.dll
e862283d9714bc4247cf28d08af245f19dbedd9ae99a0f6cb422b92fbbd7b58b  tools/GARbro/x86/libwebp.dll
553693b15bda4bbf7788bee09b8bd325ffe4db151686f432194c58e15b9b4f1e  tools/GARbro/x86/SQLite.Interop.dll
811939a5f29c407a41bda02b732c476b1aa7fa31f55121f994981a43fc376493  tools/GARbro/ZstdSharp.dll
```

## msg-tool

[msg-tool](https://github.com/lifegpc/msg-tool) is the second tool of Extract with bundled tools: for Kirikiri games it runs
between GARbro and Cxdec_Tools, and for BGI and Artemis it unpacks an archive GARbro could not read whole. If the file is
missing, the job logs that the step was skipped and goes on. On a Kirikiri game one archive gets 3 minutes.

When you run it by hand (`msg_tool.exe unpack <archive> <folder>.x`):

- It exits 0 even when files fail. Read its last line, `OK: N, Ignored: N, Error: N, Warning: N`; `OK` counts the archive too.
- It drops the last extension of the output folder's name, so add one, such as `.x`.
- Always name the output folder. Without it, the files land beside the archive, in the game folder.
- For a Kirikiri archive add `--xp3-no-mdf-decompress --xp3-no-simple-crypt`, or the scripts differ from the originals.

The executable is `v0.4.0-alpha.3-tsumugi.1` (branch `tsumugi`) of [our fork](https://github.com/reAlpha39/msg-tool), because the original writes
a file outside the output folder when an archive names it so, and links `libsteamless`, whose license (CC BY-NC-ND 4.0) does
not go with the GPL. `msg-tool/CHANGES-TSUMUGI.md` lists every change. It is GPL-3.0-or-later (`msg-tool/COPYING`);
`LICENSES.txt` covers the parts inside it. Its complete source, with every package, is
`msg-tool-v0.4.0-alpha.3-tsumugi.1-source.tar.gz` (SHA-256 `96b05b4f35b4bec6b16e18dcd7423aac632b6d050df114138ea0bf0af27beac9`)
on [the fork's release page](https://github.com/reAlpha39/msg-tool/releases/tag/v0.4.0-alpha.3-tsumugi.1) and beside each
Tsumugi release zip. Attach that file to every release that holds the executable: GPL-3.0 asks for it.

**One part has no license.** The code that reads the key of an `Hxv4` archive from the game exe is ported from
[cxdec-hxv4-static-analysis](https://github.com/hktkqj/cxdec-hxv4-static-analysis), which stated none on 2026-12-26. It
is here as the original msg-tool has it. If its author objects, remove `msg_tool.exe` and its source from the releases:
every step works without it, and Cxdec_Tools reads those archives too.

Built on Windows from that source file, without a network, with `rustc 1.97.1 (8bab26f4f 2026-07-14)`, stable MSVC x86_64:
`cargo build --profile tsumugi --locked --offline --no-default-features --features all-arc,all-script`.

`msg-tool/names.txt.gz` holds 194,913 file names, one per line, sorted. An `Hxv4` archive stores a hash in place of each
name; `app/msg_tool.py` hashes this list and gives the files msg-tool left under a hash their names back. The names come from
`GameData/motto_haramase_honoo_no_oppai_isekai_chou_ero_succubus_gakuen.lst` of GARbro-Mod 1.0.2.3 (MIT, see
`GARbro/LICENSE-GARbro.txt`), without its hashes (each was checked against its name first) and without 16 names that hold `|`,
which Windows does not allow in a file name.

SHA-256 (`shasum -a 256`):

```
d98d3dd930a7f6926b375ac259143aca03224bcd55b37072a208da2eef865634  tools/msg-tool/CHANGES-TSUMUGI.md
3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986  tools/msg-tool/COPYING
8e00ddff5f2e79910e97e156354301bd4dc7ce5d4f305ffadbc080b333cf6243  tools/msg-tool/LICENSES.txt
8942157accef8ac6ed6a5b7ac04ae4d4cf5fe1cb5ddc0c2b92976a7592150771  tools/msg-tool/msg_tool.exe
8f05f0ef46ebd82c00f3f36509094ec40228cc94e2309bd7ea95ac57f1262b5d  tools/msg-tool/names.txt.gz
```

## xp3-brute

[xp3-brute](https://github.com/xmoezzz/xp3-brute) is the last step of Extract with bundled tools on a Kirikiri game: it
runs the game's own decryption module in an emulator. Most games do not need it: GARbro, msg-tool, Cxdec_Tools or
the plain and single-byte XOR reader in `extract_attempts.py` come first. If the file is missing, the job logs that the step was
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
