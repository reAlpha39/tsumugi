# Siglus English font: design

Date: 2026-11-05. Amends `specs/2026-11-03-siglus-engine-design.md` (build, install). Found in the anemoi field check.

## Problem

Siglus draws every half-width character in a fixed cell half as wide as `MOJI_SIZE`. A game whose message font draws Latin letters proportionally therefore overlaps wide letters: anemoi's `Gameexe.ini` has `#CONFIG.FONT.NAME = "Noto Sans CJK JP DemiLight"`, `#MWND.000.MOJI_SIZE = 38` and `#MWND.000.MOJI_SPACE = 0, 18`, and in game `R`/`i` and `m`/`o` overlap. Picking `MS UI Gothic` in the game's own font setting still overlaps; picking `ＭＳ ゴシック` (monospaced) fixes it. Sana-chan does not overlap: its font is `モトヤLシーダ等幅` (等幅 is monospaced) from its own `font01.ttf`/`font02.ttf`.

The font lives in `Gameexe.dat`, which the game folder holds beside `Scene.pck` and which is encrypted with the game's key. Measured on anemoi (2026-11-05, `siglus-ssu` 0.5.8, copies under `D:\tmp\fkds-spike`):

- `-x --gei Gameexe.dat <dir> --angou <the original Scene.pck>` restores a 40,011-byte UTF-8 `Gameexe.ini`; without `--angou` it refuses (`encrypted with exe angou`).
- `-c --gei <dir> <dir>` with `Gameexe.ini` and the game's `暗号.dat` in `<dir>` writes a `Gameexe.dat` byte-identical to the game's (`DBFC1D0C537C…`), encrypted. Without `暗号.dat` it writes an unencrypted one that `-a --gei` still calls identical; the game was not tried with that.
- The compile takes well under a second.

## Decisions

1. **A project setting, off by default.** `Project.parser_config["siglus_font"]`: a font name (string) or absent. Absent means the build leaves `Gameexe.dat` alone and the install touches only `Scene.pck`, exactly as today. Sana-chan needs nothing; anemoi sets `ＭＳ ゴシック`. Telling a proportional font from a monospaced one by its name is guesswork, so the app does not decide it; the owner sets it once per game, after seeing the overlap or before.
2. **Where it is set.** Settings > Text box shows a "Message font" field for a Siglus project only: a text input with the game's current font name as its placeholder, and one hint line ("Pick a monospaced font such as ＭＳ ゴシック if English letters overlap in game"). Empty saves as absent.
3. **The import stages the original `Gameexe.dat`.** The extraction already reads the game's own `Scene.pck` (or its backup while our patch is installed); it does the same for `Gameexe.dat`, staging it in `source/` as `Gameexe.original.dat`, read from `Gameexe.dat.tsumugi-orig` while ours is installed. The job also reads the current font name out of it into `parser_config["siglus_game_font"]` for the placeholder. A project imported before this part has no staged `Gameexe.original.dat`; with the setting on, its build refuses with the existing "Extract with bundled tools and import again" message.
4. **The build writes `build/Gameexe.dat` when the setting is on.** Restore the staged original with `-x --gei` and `--angou` the staged `Scene.original.pck`; replace the value of the one `#CONFIG.FONT.NAME = "…"` line (exactly one such line, else refuse naming the count) with the setting, keeping the line's own spacing and the file's encoding and line endings; compile with `-c --gei` in a work folder that also holds the staged `暗号.dat`. Check the result: restoring the built `Gameexe.dat` with `--angou` must give back exactly the edited `.ini` text, and it must not restore without a key (an unencrypted file is refused). `siglus-build.json` records `"font": <name>` and the built file's `gameexe_sha256`; without the setting both are absent and no `build/Gameexe.dat` exists (a build deletes a stale one). A font name holding `"` or a line break refuses.
5. **Install and uninstall treat `Gameexe.dat` like `Scene.pck`.** With a built `Gameexe.dat`, install keeps the game's as `Gameexe.dat.tsumugi-orig` (made once, never overwritten), refuses a `Gameexe.dat` that is neither the original the build read nor our last one, and records both files' hashes; uninstall restores each file only while the one in place is still ours. Installing a build without the font after one with it restores the original `Gameexe.dat`. Either file failing its check refuses the whole install and changes nothing.

## Not in this part

- Shipping a font file. A game that bundles its own fonts (`#FONT_FILE`) could take a monospaced file instead, but that needs a font whose license allows it.
- Any other `Gameexe` setting (`MOJI_SPACE`, `MOJI_CNT`): spacing every character would also spread the Japanese text.
- Detecting overlap automatically.

## Known limits this part leaves

- `ＭＳ ゴシック` exists only on a Windows with the Japanese fonts installed (the owner's does). A player without it gets the engine's fallback.
- A player who already saved a font in the game's own settings keeps it: `Gameexe.dat` sets the default, and the saved choice in `savedata\` wins until the player resets the setting. (To be confirmed in the field check.)

## Field check (anemoi, `E:\OFFICELOVE\anemoi 体験版\StartData\GameData`)

1. Extract again: `source/Gameexe.original.dat` is staged and Settings > Text box shows `Noto Sans CJK JP DemiLight` as the placeholder.
2. Set `ＭＳ ゴシック`, Build: `siglus-build.json` has the font and `gameexe_sha256`; the three existing checks and the new read-back pass.
3. Install: `Gameexe.dat.tsumugi-orig` hashes `DBFC1D0C537C…`. Reset the game's font setting to its default (or start with a fresh `config.sav`), launch: the English opening does not overlap.
4. Clear the setting, Build, Install: the game's `Gameexe.dat` is the original again. Set it again, Install, then Uninstall: both files are the originals and no `.tsumugi-orig` is left.
5. Sana-chan builds and installs as before (no `Gameexe.dat` written).
