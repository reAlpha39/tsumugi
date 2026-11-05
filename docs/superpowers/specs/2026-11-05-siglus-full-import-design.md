# Siglus full-game import: design

Date: 2026-11-05. Amends `specs/2026-11-03-siglus-engine-design.md` (the `.ss` parser and the text-map matcher) and `specs/2026-11-05-siglus-english-font-design.md` (the `Gameexe.dat` key). Found on the full anemoi (`E:\OFFICELOVE\[v47937] anemoi\GameData`, project `anemoi`).

## Problem

The parser and matcher rules were measured on the anemoi trial (100 of 104 scenes) and Sana-chan (85 of 86). On the full anemoi the import reads 173 of its story scenes and reports 227 unreadable. A read-only measurement over all 393 story scenes (`D:\tmp\anemoi-measure.json`, 2026-11-05; the developer's `999_サンプルスクリプト.ss` left out) runs the app's own parser and matcher and sorts every failure:

| Cause | Size | Example |
|---|---|---|
| Speaker with no name row in the scene's text map | the largest; counted with retries, so inflated | `KOE(…)【有村さん】「妹にチャイナ服を…」R`: row 111 holds the text, no row holds `有村さん` (nor does `Gameexe.dat`) |
| Inline line break `nl` in native text | ≈145 lines | `【麦】「俺たちは旅の途中で。nl　この先の七竈町…」R`; the rows split there (969, 970) |
| Multi-line choice menu with bare options | ≈420 lines | `@選択肢 = selbtn(` / `生意気盛りの１０歳,` / … / `)@選択肢終了`; one kind 3 row per option (246-249) |
| Repeated string merged into an earlier row | 173 | `……`, `「はい……」` |
| Inline ruby | 59 lines | `【麦】「ruby("りっか")六花ruby──」R`; rows `「` / kind 3 `りっか` / `六花` / `──」` (80-83) |
| `NLI` inside native text | 30 | `…なのでは……NLIなんかパズー…`; the rows split there (347, 348) |
| Other inline shapes | ≈60 lines | a quoted literal `"by "スピカ`, a half-width space `！？ 私`, a trailing command `」@bc(4555, sp13_14)R`, a statement with no `R` (`もしかしたら。`) |

Most unreadable scenes have two or three causes, so none alone clears them.

The same game also breaks the English-font part: its `Gameexe.dat` is encrypted with the key in `SiglusEngine.exe`, not the `Scene.pck` key. Measured: `-x --gei --angou <Scene.pck>` fails (`Failed to decode Gameexe.dat payload`), `--angou <SiglusEngine.exe>` restores it, and `-c --gei` cannot write it back: with the exe beside the `.ini` the result is unencrypted, with `暗号.dat` it is encrypted with the wrong key.

## Decisions

### Gameexe key

1. **Reading tries the exe.** The extraction reads the game font with the `Scene.pck` key and, when that fails, with the game's own `SiglusEngine.exe` (the one `siglus_files` finds). This only feeds `siglus_game_font`.
2. **Writing needs the `Scene.pck` key.** When the staged `Gameexe.original.dat` does not restore with the `Scene.pck` key, the build writes no `build/Gameexe.dat`, records none of the three `Gameexe` keys, and adds the warning `Gameexe.dat uses the engine's own key, which siglus-ssu cannot write back; only font A is renamed`. Install then touches only `Scene.pck`. Font A (`specs/2026-11-05-siglus-font-a-design.md`) still applies; it is what fixed the overlap in game.

### Native text

3. **A native statement is text when, after its markup is read, no unquoted ASCII is left but spaces and the closing `R`.** The markup:
   - `nl`, `NLI` (any case) are line breaks;
   - `ruby("<reading>")<base>ruby`, with spaces allowed around each part, is its base; the reading is dropped from the line's text;
   - `"…"` is a literal: its content is text, ASCII and half-width included;
   - an inline `@name(args)` command anywhere in the statement is removed, as tags are today;
   - half-width spaces are text.
4. **The closing `R` is optional.** A statement that is text by rule 3 is a message with or without `R` (anemoi writes `もしかしたら。` alone on a line).
5. **Rule 3 replaces the "every character non-ASCII" rule for native statements only.** Macro calls (`@T`, `@T_GF`) keep their rules.

### Choices

6. **A `selbtn(` call is a choice menu.** The call may be assigned (`@選択肢 = selbtn(`) or bare, and may span lines until its closing `)`. Each comma-separated argument, bare text or a string literal, is one message of shape `choice` with no speaker, in order. Rule 3's markup applies to each argument.
7. **A choice claims one kind 3 row** whose `original` equals its text, at or after the matcher's cursor, and the export writes its English into that row's `replacement`.

### Matcher

8. **A speaker with no name row matches on its text.** When the scene's text map has no kind 2 row for a native message's speaker, the message claims its text run alone. The speaker still resolves to a character in the app; the export writes no speaker for it (the game shows its own name) and counts these lines in one export warning per scene.
9. **A merged string is shared.** When no unclaimed row at or after the cursor holds a message's text but an earlier claimed row does, the message shares that row. The export keeps the first translation for a shared row, as it already does for Sana-chan's merged rows.
10. **A line break splits the run.** A native message whose text holds a break claims the consecutive rows the break and any ruby split it into, as ruby runs are claimed today.

### Acceptance

11. **A measurement command is the gate.** `python -m app.engines.siglus.measure <dump folder>` prints, for every story scene (a name starting with three digits, `999_` excepted), whether it reads, and a per-cause count for those that do not. The part is done when, on the owner's box, it reports every one of the full anemoi's 393 story scenes readable, Sana-chan at least 85 of 86, and the anemoi trial at least 100 of 104; and re-extracting Sana-chan and the anemoi trial reports `0 orphaned` with every existing translation kept.

## Not in this part

- Where the game gets the names that have no row (`有村さん`): those name boxes stay Japanese (see Amended: they have an alias row). The matcher only stops failing on them; superseded for speakers the game's `.inc` defines, see option C.
- Writing an exe-key `Gameexe.dat`.
- The developer's sample script.

## Field check (full anemoi)

1. Extract again: the import reports no story scene unreadable; `siglus_game_font` is `Noto Sans CJK JP DemiLight`.
2. Translate the first scene with a choice menu, a ruby line, an `nl` line and a no-name-row speaker; Build: the warning about `Gameexe.dat` is logged and no `build/Gameexe.dat` exists; font A is renamed.
3. Install and play: the choices show in English; the `nl` and ruby lines read whole; Reset in the settings gives `ＭＳ ゴシック` and nothing overlaps.
4. Uninstall: the game's `Scene.pck` hash is the original's and its `Gameexe.dat` was never touched.

## Amended after measurement (2026-11-05)

The gate was run on copies of the real dumps after the plan's tasks. Two premises were wrong on the real rows (a half-width space is where the compiler splits rows, and a `【有村さん】`-style speaker does have a name row, under another name, directly above its text row), so these rulings change or extend the rules above. Each line names the rule it touches; the code carries the detail (`backend/app/engines/siglus/ss_parser.py`, `textmap.py`, `vocabulary.py`, `measure.py`).

- Rule 3, half-width spaces: a space outside a literal is where the compiler splits rows and is dropped from the text (kept only in the raw form); inside a literal it stays text.
- Rule 8, alias rows (superseded for defined speakers by the option C line below): the speaker of a nameless message has a kind 2 row directly before its text run, under another name (`町民女性１`); it is claimed but never written, so the name box stays Japanese. Without a row of its own for the speaker, a kind 2 row directly before the run is that alias.
- Rule 6, `selbtn` arguments: a non-text argument that is the call's first or directly follows an option (a mode, a condition such as `$$reverse_flag(@…)`) is skipped; any other refuses the scene.
- Rule 3, U+3000: a full-width space at either end of a run is ignored when comparing rows with the text.
- Rule 10, blank rows: a blank dialogue row inside a run is claimed with it and adds nothing to the text; a run never starts at a blank row.
- Rule 3, literal-only lines: a statement of only `"…"` literals, with no `R`, KOE or speaker, is not a message.
- Rule 3, KOE forms: `KOE(n)`, `KOE(n, m)` and spaces inside the parentheses all read.
- Rules 3 and 10, tag vocabulary: a fused tag name is known when it is written alone anywhere in the game, not only in the scene; the import stores the set as `source/siglus-tags.json` and the export reads it from there.
- Rule 3, inline commands: `PP`, `clear` and `timewait(n)` as whole words outside a literal are removed with nothing left in their place.
- Rule 3, tags before the speaker box: tags directly before `【` are removed before the speaker is split off.
- Rule 3, tag arguments over two lines: a statement ending in an open `@name(` is joined with the next line only when that line closes it.
- Rule 11, counts (final, 2026-11-05, after the `.inc` dictionary below): anemoi 393 of 393, Sana-chan `--all` 85 of 86 (the owner accepts `_000_btn_test.ss`, a developer button-test script whose `@▼` is a define expanding to the text `＃Ｂ００`, as unreadable), the trial `--all` 104 of 104. A story scene is a name starting with three digits and not with `999`; Sana-chan and the trial are counted with `--all`. Earlier on copies of the real dumps: anemoi 391 of 393 (`050_小詠0801` and `060_六花0806` missed, `@揺れ小`), now read, see D4. A main-against-branch comparison on all three dumps shows no scene main read stops reading and no message main read changes.

**The game's own `.inc` dictionary (2026-11-05, the owner's request, branch commit `9d331ee`).** The game ships `.inc` files (`#define`, `#macro`, `#replace`) beside its scenes; they are the compiler's dictionary, so the import reads them first and keeps the inferred rules as the fallback. Gate run 3 on the owner's box: fallback tags 0 and fallback speakers 0 on all three games.
- D1, dictionary: every `.inc` of the game is read (cp932, `//` comments, a `#macro` name ends at its `(`); the import keeps the set of `@` command names and the map of `【…】` names to their `【…】` value (`inc_dict.py`). A malformed line is skipped; the matcher catches a misread.
- D2, commands: an inline `@` token is split by the longest `.inc` command name that is a prefix of it; only when none is does the inferred vocabulary of Rule 3 decide, as before. A game with no `.inc` reads as before.
- D3, speakers (option C): the speaker as written is looked up first, unchanged (so every message main read keeps its speaker); only when that finds no name row does the `.inc` define apply, and the message is stored under the displayed name (`【有村さん】` becomes `町民女性１`), its name row claimed as the speaker row and translated like any named line; the adjacency alias rule of Rule 8 is last, nameless, and counted as a fallback speaker. This overrides "the name box stays Japanese" above for every speaker a define covers.
- D4, `@揺れ小`: `__lib_macro.inc` defines `@揺れ` and `@揺れ弱/中/強` but no `@揺れ小`, so the compiler takes `@揺れ` and leaves `小` as text (a typo in the game, a stray `小` players see). A statement of one command token plus leftover text with no `R`, followed by a speaker-less message, is joined with it as one message (`小雑に背中を叩いてきて…`); the translation replaces both rows.
- D5, record: `source/siglus-tags.json` is an object `{tags, commands, names}`; a missing file keeps the old meaning (scene-local names, no dictionary); a malformed file, or the earlier plain list, raises and asks to import the game again.
- D6, measure: after the cause counts it prints `fallback tags: N` (tokens split by the inferred vocabulary) and `fallback speakers: N` (messages placed by the alias rule), for the default and `--all` runs.
