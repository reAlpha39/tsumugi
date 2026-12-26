# Changes in this fork

This is a modified version of [msg-tool](https://github.com/lifegpc/msg-tool) by lifegpc. It starts at the tag
`v0.4.0-alpha.3` (commit `dcc8a29512a7025577f395d93b89e6666b23f8e6`) and keeps its licence, GPL-3.0-or-later (`LICENSE`).
It is made for [Tsumugi](https://github.com/reAlpha39/tsumugi), which ships the built program. Report a problem in this
version to the fork, not to the original project.

## v0.4.0-alpha.3-tsumugi.1 (2026-12-26)

- `libsteamless` is removed. Its licence (CC BY-NC-ND 4.0) does not allow passing it on together with GPL code. It was
  used for one thing: reading the XP3 key from a game exe wrapped by SteamStub, after the first read had failed. A game
  with such an exe is now treated like one without a key: files marked as encrypted give an error each, and other files
  are written as they are, with a warning. (`Cargo.toml`, `Cargo.lock`, `src/scripts/kirikiri/archive/xp3/crypt/cx.rs`)
- `unpack` and `export` refuse a name that could be written outside the output folder: a name in an archive, a name taken
  from a script (including an empty one), and the name of the input file itself. Each is printed and counted as an error.
  Before, such a file was written where its name said. Two cases are left: `--kirikiri-export-chat` still writes beside
  the input or in the current folder, and a link inside an input folder is followed. (`src/main.rs`, `src/utils/files.rs`)
- A resource name in an image no longer keeps a drive letter. (`src/utils/files.rs`)
- A build profile, `tsumugi`, makes a small program. (`Cargo.toml`)

## A part without a stated licence

The original project's `src/scripts/kirikiri/archive/xp3/crypt/cx.rs` reads the key of `Hxv4` archives from the game exe
with code ported from [cxdec-hxv4-static-analysis](https://github.com/hktkqj/cxdec-hxv4-static-analysis). That
repository stated no licence on 2026-12-26. The part is unchanged here. Its author can ask for its removal in an issue on
this fork.

## Build

The program Tsumugi ships is built on Windows with the MSVC toolchain and this command:

```
cargo build --profile tsumugi --locked --no-default-features --features all-arc,all-script
```

The result is `target/tsumugi/msg_tool.exe`. The source archive of each release also holds every package the program is
built from (`vendor/`), so the same command works there without a network.
