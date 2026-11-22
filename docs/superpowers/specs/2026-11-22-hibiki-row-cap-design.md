# Hibiki English row cap (2026-11-22)

What this part decides against the v1 spec and the Hibiki engine design (`2026-11-17-hibiki-engine-design.md`). Found on `niizumalc` during the meaningful-macros Task 7 in-game check.

## Problem

English in a Hibiki game breaks mid-word after about 30 characters, and each row fills about half the message box. The engine applies two limits per row before drawing a character (layout routine `0x462eb0` in `bride.exe`, sha256 `14ebc2b2…`):

- a character count: row count `[win+0xcc]` against a cap `[win+0xc8]`; and
- a pixel width: `x + cell >= [win+0xc4] - 2*margin`, where `[win+0xc4]` comes from `MsgW` in `arc/patch_system.dat` → `gamesetting.csv` (860).

Window setup `0x460d40` computes the cap from width ÷ 26, then overwrites it with the immediate `mov dword ptr [eax+0xc8], 0x1f` at `0x460d70` (file offset `0x60176` holds the `1F`). Glyphs advance by their real width, so 30 half-width letters use about 420 of 860 px. Japanese (28 px per glyph) reaches both limits at about 30, which is why the cap was never visible.

Owner checks on a disposable copy, 2026-11-22:

| Change | Result |
|---|---|
| `MsgW` 860 → 1720 | No change (the cap fires first) |
| Exe byte `0x60176` `1F` → `3D` (cap 61), layout original | English row runs to 54 characters and reaches the box edge, then the pixel limit breaks mid-word (`…Sakurag / i and`) because our `[r]` is at 60. Japanese still wraps normally inside the box. The game starts and runs. |

## Decisions

1. **Opt-in per project.** `parser_config["hibiki_row_cap"]`: an integer 32 to 255 (one above the game's own 31), absent by default. Absent leaves the exe untouched, as today. `ParserConfig` declares it like `advhd_reader`.
2. **Patch site by pattern, not by hash.** Build finds the byte sequence `C7 80 C8 00 00 00 1F 00 00 00` (the cap store) in the game's exe. Exactly one occurrence is required; zero or several refuses the build with "this game's exe has no known row cap; remove hibiki_row_cap". Only the immediate byte changes. A different-length exe or another Hibiki title with the same store works without a hash list.
3. **Build writes the patched exe** to `build/<exe name>` from the game's own exe, read through `archive_swap.original_for_read` (so a rebuild while our exe is installed reads the `.tsumugi-orig` backup). `hibiki-build.json` gains `exe: {rel, original_sha256, patch_sha256, row_cap}`; absent when the option is unset.
4. **Install and Uninstall follow `archive_swap`.** Install checks the exe and the archive slot before changing either, backs the exe up once as `<exe>.tsumugi-orig`, copies ours, and rolls the exe back if the archive copy then fails. `installed_files` records `{exe rel: patch sha, exe rel + ".tsumugi-orig": original sha}` beside the existing slot keys. Uninstall restores the exe only while it is still ours. A build without `exe` on a project whose last install patched the exe restores the original on install.
5. **The wrap width stays a project setting.** For `niizumalc` the owner sets `hibiki_row_cap` 61 and `chars_per_line` 50: measured pixel limit 54, less room for the dialogue hanging indent and full-width punctuation (…, ―) that `wrap.py` counts as one character. 3 × 50 = 150 characters per box against 90 today.
6. **Import reads the original exe.** The payload key is still recovered from the patched exe (checked on the test copy), but while our exe is installed `import_scripts` reads `<exe>.tsumugi-orig`, as it already does for a replaced archive.

## Not in this part

- The backlog (`messageLogW` 780, another window class; its cap is untraced).
- Width-aware wrapping (full-width punctuation as two cells). Revisit if the field check shows overflow.
- Other Hibiki games: the pattern refuses cleanly where the store differs.

## Field check

On a disposable `niizumalc` game copy: set `hibiki_row_cap` 61 and `chars_per_line` 50, Build (manifest has `exe`), Install (`bride.exe.tsumugi-orig` hashes `14ebc2b2…`), launch: English rows break at word boundaries near the box edge, three-row lines (#326, #459) fit, a Japanese scene wraps inside the box. Uninstall: `bride.exe` hashes `14ebc2b2…` again, no backup left. Unset the option, Build and Install: the exe stays original.
