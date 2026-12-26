# Bundled tools: maintainer notes

How each program in `tools/` was built or taken, why it differs from the original, and what to test before an update. The
short list with licenses is `tools/README.md`; the checksums are in `tools/SHA256SUMS`, and
`backend/tests/test_bundled_tools.py` compares them with the files.

## GARbro-Mod

Taken from `GARbro-Mod-1.0.2.3.zip` (SHA-256 `1c84d4b9485372729fc0b8825c87e63064033fbfdfbb07c9b536ff74041411d1`), not our
build. It replaced our build of the original GARbro (`b09ee4570ccb1daf6ac56710ee8934dc0b8baeb0`) on 2026-12-26; every format
type of that build is still there except `ARC/ZENOS`. [`reAlpha39/GARbro`](https://github.com/reAlpha39/GARbro) is an
untouched fork that holds this commit, in case the original goes away.

It chooses the scheme from the game exe beside the archive. An archive it does not know prints `unknown format`, and it
exits 0 whatever happens. Tested on Kirikiri, BGI and Artemis games.

We keep 59 of the zip's files:

- **Kept:** the console and everything that opens archives. `GARbro.Console.exe -l` lists 686 lines, as the full release does.
- **Left out, not needed by the console:** `GARbro.GUI.exe` with its WPF libraries, `Image.Convert.exe`, `*.pdb`, `*.xml`
  and the translations.
- **Left out, three name lists:** `motto_haramase...lst` (its names are in `msg-tool/names.txt.gz`), `NCFileMap.dat` and
  `NCFileMap.idx` (NonColor games, an engine Tsumugi does not support).
- **Left out, no license:** the two `Microsoft.Deployment.Compression*.dll` of the package `MSFTCompressionCab`. GARbro then
  cannot open a Windows `.cab` file; nothing else changes.

**Our one change** is `<loadFromRemoteSources enabled="true"/>` in `GARbro.Console.exe.config`. Windows marks the files of a
zip downloaded with a browser, and without that line .NET refuses to load GARbro's format DLLs from a marked file: every
archive is then `unknown format` (seen on Windows on 2026-12-23). The other DLLs are unmodified packages.

## msg-tool

**Why a fork:** the original writes a file outside the output folder when an archive names it so, and links `libsteamless`,
whose license (CC BY-NC-ND 4.0) does not go with the GPL. The fork's branch is `tsumugi`.

**Source:** `msg-tool-v0.4.0-alpha.3-tsumugi.1-source.tar.gz` (SHA-256
`96b05b4f35b4bec6b16e18dcd7423aac632b6d050df114138ea0bf0af27beac9`) holds the complete source with every package. GPL-3.0
asks for it beside every release that holds the executable.

**Build:** on Windows from that file, without a network, with `rustc 1.97.1 (8bab26f4f 2026-07-14)`, stable MSVC x86_64:

```
cargo build --profile tsumugi --locked --offline --no-default-features --features all-arc,all-script
```

**In the app:** on a Kirikiri game one archive gets 3 minutes.

**By hand** (`msg_tool.exe unpack <archive> <folder>.x`):

- It exits 0 even when files fail. Read its last line, `OK: N, Ignored: N, Error: N, Warning: N`; `OK` counts the archive too.
- It drops the last extension of the output folder's name, so add one, such as `.x`.
- Always name the output folder. Without it, the files land beside the archive, in the game folder.
- For a Kirikiri archive add `--xp3-no-mdf-decompress --xp3-no-simple-crypt`, or the scripts differ from the originals.

**The name list:** an `Hxv4` archive stores a hash in place of each file name. `msg-tool/names.txt.gz` holds 194,913 names,
one per line, sorted; `app/msg_tool.py` hashes them and gives the files msg-tool left under a hash their names back. They come
from `GameData/motto_haramase_honoo_no_oppai_isekai_chou_ero_succubus_gakuen.lst` of GARbro-Mod 1.0.2.3 (MIT), without its
hashes (each was checked against its name first) and without 16 names that hold `|`, which Windows does not allow in a file
name.

## Cxdec_Tools

The project ([1F1E33-float32/Cxdec_Tools](https://github.com/1F1E33-float32/Cxdec_Tools), gone from GitHub on 2026-12-23)
published no release, so this is our build of commit `c25804340610`: `cargo build --release` with
`rustc 1.97.1 (8bab26f4f 2026-07-14)`, stable MSVC x86_64.

It unpacks Wamsoft `Hxv4` archives without running the game, taking the key from the game exe; tested on seven games,
D.C.5 FL first. It runs after msg-tool, which reads the same archives faster, and is what reads them when `msg_tool.exe` is
missing.

## xp3-brute

Most games do not need it: GARbro, msg-tool, Cxdec_Tools and the plain and single-byte XOR reader in `extract_attempts.py`
come first.

**Why a fork:** an executable built from upstream may not be passed on, because it links Unicorn (GPL-2.0) together with code
under Apache-2.0 only and a GPL-3.0 crate. The fork has its own `src/win32_host.rs` in place of the one adapted from
retrowin32, and turns the features `gpu` and `magic-sniff` off.

**Source:** `xp3brute-v0.3.7-tsumugi.1-source.tar.xz` holds the complete source with every component. GPL-2.0 asks for it
beside every release that holds the executable.

**The version:** `7547afd5a177cfa6f5fa848e2bf39a41e06f0d1c` with those changes. It gives the same files, byte for byte, as an
unchanged build of that commit (`7e4587225aca2c87f27b66b1f33fdb4f230981c6fee6b56206e428a9d3cc25d2`): checked 2026-12-24 on
`data.xp3` of `rearo` (2,686 files) and `ousama` (1,057) and on `rearo`'s `patch.xp3` (7).

**Stay on `7547afd`; master (`0bc162e`, 2026-12-05) is worse.** The next commit, `f2892d5` "Support host-backed
initialization for legacy Kirikiri x86 TPMs" (`src/x86_filter.rs`, `src/win32_host.rs`), breaks the extraction of `rearo`'s
`patch.xp3`:

| Commit | Summary line | Files |
|---|---|---|
| `7547afd`, and the pin before it, `c82cb14` | `solved=7` | all 8 |
| `f2892d5` | `total=7 solved=2 unresolved=5` | 2 of 8 |

- **How it was checked:** the game staged the way `attempt_xp3brute` does (`*.exe`/`*.dll`/`*.tpm` plus `plugin/`, one
  archive), then `xp3brute unpack patch.xp3 <out> --exe reaero.exe --filter-exe <staged> --no-hx-name-bootstrap --no-progress`.
- **Not our staging:** it reproduces, `--compute cpu` does not change it, and pointing `--filter-exe` at the real game folder
  gives `solved=2` too.
- **The cause:** the commit is the merge of upstream PR #9 (`work/legacy-kirikiri-plugin-host`), which rewrote the emulator's
  initialization, thread-context and `QueryFunctions` handling.
- **Before moving past `7547afd`:** check `rearo` again.

The seven commits between `c82cb14` and `7547afd` are name recovery for Nana, Yakimochi, MadoCrypt and HXV4 sprites. They
change nothing on `rearo` (byte-identical) or on `dc5`'s `patch.xp3`.

## KirikiriTools

Downloaded unmodified from the assets of release `1.7`; the license file comes from the repository's `master` branch.

## KrkrPatch

`KrkrPatchLoader.exe` and `KrkrPatch.dll` are the author's prebuilt release asset (`KrkrPatch_v1.2.zip`, published
2026-02-25), unmodified. `KrkrPatch-1.2-source.zip` is GitHub's archive of the same tag (`archive/refs/tags/v1.2.zip`), and the
license file is the repository's `LICENSE.txt` at that tag.

The loader starts a game and injects `KrkrPatch.dll`, which serves the game's reads from a plain `patch.xp3`.

## BGI opcodes

`tools/bgi_opcodes.py` walks a script or a whole dump folder with our table and prints the first opcode each script lacks.
`backend/tests/test_bgi_opcodes_tool.py` pins the nine opcodes we added.

## Codex CLI

Not bundled. Codex runners (`type: codex`) use the machine's own ChatGPT login. Every call runs `codex exec` read-only in an
empty temp folder with the prompt on stdin, the machine's config and rules files ignored, web search and its other tools off.
The nav rail's usage panel reads the plan's limits through `codex app-server` (no model call).

A runner's Reasoning is sent like this:

| Reasoning | Codex (`model_reasoning_effort`) | API runners |
|---|---|---|
| Default | nothing, so the model's own default | nothing |
| Off | `minimal` | `none` |
| Low, Medium, High | as named | as named |
| Extra high, Max | `xhigh`, `max` | `xhigh`, `max` |

API runners send `reasoning.effort` on OpenRouter and `reasoning_effort` elsewhere. Which levels a model accepts is the
provider's call (codex-cli 0.178.0 lists low, medium, high, xhigh, max and ultra); a level the model lacks fails the call with
the provider's own error.
