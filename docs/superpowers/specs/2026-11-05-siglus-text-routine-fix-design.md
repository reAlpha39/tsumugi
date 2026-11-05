# Siglus text-routine fix: design

Date: 2026-11-05. Amends `specs/2026-11-03-siglus-engine-design.md` (part 2, build). Found in the Sana-chan field check.

## Problem

Sana-chan's `@T` macro does not print its text itself. It calls `$fkds_sys_text` in the game's own scene `_00_fkds.ss`, which walks the string one character at a time. Both of its paths (`$$text_ABS` for the message window, the bubble loop for speech bubbles) test for `N` to find the `NLI` line-break token and have no branch for an `N` that is not one:

```
IF($stmp[00]=="N"){                                         // bubble path, line 316
    IF($msg_fk.mid($count[00],3)=="NLI"){ ...line break... }
}
case("N")	IF($msg_org.mid($tmp[00],3) == "NLI"){$tmp[00] += 2}   // window path, line 990
```

Siglus compares strings without case, so every `n` and `N` in an English line is dropped (`She crouches dow i frot of the statio`). Japanese text never holds an ASCII `N`, which is why the game works as shipped. The same routine also eats `#` and the character after it, and reads any `nli` as a line break.

Measured on Sana-chan (2026-11-05, `siglus-ssu` 0.5.8, spike in `D:\tmp\fkds-spike`):

- `-c` of the extracted sources (every `.ss`, `.inc` and `暗号.dat`, profile 2) takes about 1 s, and its `_00_fkds.dat` has a payload identical to the game's own.
- With the two sites patched, the compiled `_00_fkds.dat` is a `real_diff` (its bytecode grows 247 bytes; name tables identical).
- An archive staged the build's way with that `.dat` swapped in compares as 84 `same`, the translated scene `text_only`, and `_00_fkds` `real_diff`. In game every `n` shows at normal width and Japanese `NLI` breaks still work.
- Full-width `ｎ` in the export also shows, but the owner ruled it does not look good.

## Decisions

1. **The build patches the routine, not the text.** When the project's `source/` holds `_00_fkds.ss` (any case) and that file contains each of the two sites exactly once, the build rewrites them:
   - `IF($stmp[00]=="N"){` becomes `IF(($stmp[00]=="N")&&($msg_fk.mid($count[00],3)=="NLI")){`, so a lone `N` falls through to the routine's ordinary-character branch.
   - `case("N")	IF($msg_org.mid($tmp[00],3) == "NLI"){$tmp[00] += 2}` (one tab after `case("N")`) gains `else{$msg_bl += $msg_org.mid($tmp[00],1)}` at its end.
   The file is read and written as cp932, line endings untouched.
2. **Only that one scene is recompiled.** The build copies every `.ss`, `.inc` and `暗号.dat` from `source/` into a work folder, writes the patched `_00_fkds.ss` there, runs `--const-profile N -c <folder> <work>/routine.pck`, unpacks it with `-x`, and copies its `_00_fkds.dat` over the staged one **after** `-m --apply` and before `-c --dat-repack`. Every other scene keeps the `.dat` the game shipped. `source/` and the game folder are never written.
3. **A routine that is not this one is left alone.** No `_00_fkds.ss`: nothing happens. A `_00_fkds.ss` where either site is missing or appears more than once: the build logs a warning naming the file and builds without the fix. No other game is known to have this routine; anemoi's native text does not pass through `@T`. The fix is keyed to the routine, not to Sana-chan: any game whose source holds this exact `_00_fkds.ss` (the developer may share it across titles) gets it, and a game whose text code differs is never rewritten. A looser match (any script testing `=="N"`) is ruled out because it would rewrite code nobody has read. Widening the fix means adding another game's routine to the known list once its own field check has measured it.
4. **The payload check allows exactly the patched scene.** With the fix applied, the `_00_fkds` row must be `real_diff` (anything else means the fix did not reach the archive, and the build refuses), the summary's `real_diff` must be exactly 1, and every other scene keeps the existing rule (`same` or `text_only`). Without the fix the check is unchanged.
5. **The routine scene is not translatable.** If the export filled a text map for the patched scene, the build refuses: the swap would throw that translation away.
6. **The record says so.** `siglus-build.json` gains `"routine_fixed"`: the patched scene's stem, or `null`. The build log has one line when the fix is applied.
7. **English `nli` is warned, not fixed.** The patched routine still reads `nli` in any case as a line break (`moonlight`, `unlike`, `online`). When the known routine is present, the export adds a warning per macro line whose English holds `nli` (any case), naming `rel:ordinal`; it reaches the build log through `siglus-export.json` as the existing warnings do. A case-sensitive check (`get_code`, which Siglus strings have) is deferred: whether it raises past the end of a string is only measurable in game.

## Not in this part

- `#` in English is still eaten with the character after it. No translation seen so far holds one.
- Case-sensitive `NLI` (decision 7).
- Any other game's text routine. A new game is found in its own field check.

## Field check (Sana-chan, `E:\vmware\ttt\Kami-machi Sana-chan\setupdata\gamedata`)

1. Build with the opening scene translated (plain ASCII `n`): the log names the fix, `siglus-build.json` has `"routine_fixed": "_00_fkds"`, all three checks pass.
2. Install, launch: every `n`/`N` shows at normal width, including a line ending in `n` and one starting with `N`; a Japanese scene still breaks at its `NLI`.
3. A line holding `moonlight` builds with the warning in the server log.
4. Uninstall restores `6DE1B420…`.
