# Siglus font A: design

Date: 2026-11-05. Amends `specs/2026-11-05-siglus-english-font-design.md`. Found in its anemoi field check.

## Problem

The English-font part rewrites `#CONFIG.FONT.NAME` in `Gameexe.dat`, and the build, install and uninstall of that file passed the anemoi field check. The overlap did not go away: anemoi's own settings screen picks the font itself. `__sys_config.ss` sets it only from a list the game script fills:

```
_config_text.ss:71   $$set_config_prefont_name(0, "Noto Sans CJK JP DemiLight")   // font A
_config_text.ss:72   $$set_config_prefont_name(1, "FOT-キアロ Std B")              // font B
$$update_font_setting(mode)   ->  syscom.set_font_name($prefont_name[mode])        // the A / B buttons
$$init_moji_setting           ->  syscom.set_font_name($prefont_name[0])           // Reset
```

Nothing calls `syscom.set_font_name` at start-up, so `Gameexe.dat` sets the font only until the player touches A, B or Reset. After that the saved choice wins, and Reset always restores Noto.

Both names are string literals, so they sit in the scene's compiled string table: `_config_text.dat.csv` row 0 is `0,3,Noto Sans CJK JP DemiLight,…`. Measured on anemoi (2026-11-05): replacing only that row's `replacement` with `ＭＳ ゴシック` and building the way the build does applies 23 rows (22 translations, 1 font row), and the payload compares as `text_only` for two scenes and `real_diff` for none; in game, A and Reset then give `ＭＳ ゴシック` and the English does not overlap.

## Decisions

1. **The export renames font A when the font setting is on.** It looks through the staged `.ss` scenes for the call `$$set_config_prefont_name(0, "<name>")`: index `0`, a plain string literal, outside comments (read the way `ss_parser` reads comments). Exactly one such call across all scenes is the known shape; none, or more than one, renames nothing.
2. **It changes rows, not code.** In that scene's text map, every kind 3 row whose `original` equals `<name>` gets `replacement` = the font. The scene's `.dat.csv` is written even when the scene has no translated line, and merged with its translated rows when it has some. Nothing is recompiled: `-m --apply` writes the string, and the payload check sees `text_only` for that scene as it does for any translated one.
3. **Font B is left alone.** It is the player's other choice; the patch only changes the default the game itself returns to.
4. **The record says what happened.** The export record gains `"font_scene"`: the scene's path, or `null`. With the font set and no known call found, it adds one warning: `no $$set_config_prefont_name(0, …) found; the game's own font setting may still pick its old font`. The build log carries both, as it carries the export's other warnings.
5. **`Gameexe.dat` stays as built.** It still sets the font before the player opens the settings, and the install and uninstall of it are unchanged.
6. **No font, no change.** Without `siglus_font` the export writes no extra text map and the record's `font_scene` is `null`.

## Not in this part

- Renaming font B, or adding a third choice to the settings screen.
- Another settings-screen shape. A game that sets its fonts another way gets the warning and the `Gameexe.dat` default; its own field check decides what to add.

## Known limits this part leaves

- A player who picked font A before the patch keeps the old name in `savedata\` until A or Reset is pressed again.
- The settings screen draws its A/B labels as images, so the label does not say `ＭＳ ゴシック`.

## Field check (anemoi)

1. With `ＭＳ ゴシック` set, Build: the build log names `_config_text.ss` as the font scene and the three checks pass (the payload shows `_config_text` as `text_only`).
2. Install, launch, press Reset in the settings: font A is `ＭＳ ゴシック` and the English opening does not overlap; B still gives `FOT-キアロ Std B`.
3. Clear the setting, Build: no `_config_text.dat.csv` in `build/scripts`, `font_scene` is `null`. Uninstall restores both originals.
