# Artemis Lua scenarios as a fifth script format

**Date:** 2026-11-06
**Status:** built 2026-11-06 on `feat/artemis-lua-scenarios`; the field check is outstanding (its first step is the open question below)
**Test game:** `E:\OFFICELOVE\[v21894] Real Eroge Situation! Hx3\リアルエロゲシチュエーション！ H×3` (disc image;
`Input\Reaeroh3.exe`, Artemis 2018, `pf6` archives, 303 `scenario\*.lua`)

## Intent and why

Artemis (2026-11-04) reads `.ast` scripts through VNTextPatch. Two of the owner's four Artemis games do not use
`.ast` at all:

| Game | Story format | Artemis part |
|---|---|---|
| Aibeya 3 | `astver = 2.0`, `block_NNNN`, `text.ja` | reads (field-checked) |
| Toshiue Kanojo 2 | v1 `.ast`, `text[N]` plain message table | reads (field-checked) |
| Real Eroge Situation 2 | v1 `.ast`, `text[N].{ja,en,cn,tw}` | **reads 0 strings** |
| Real Eroge Situation H×3 | `scenario/*.lua` Lua tables, no `.ast` at all | **fails: "no .ast scripts"** |

This part makes the fourth one work. It is the cheapest format in the project: plain UTF-8 Lua, no binary, no
bundled tool in the loop, one string per message.

Real Eroge Situation 2 is deliberately **not** in scope. It already ships an official English translation (5,012 of
its 5,013 messages carry `en=`), so translating it would replace a professional translation with ours. Its failure
is left as it is, with the message fixed (below).

## Measured

Read over ssh from `Input/root.pfs.002` (GARbro listing, all 303 `scenario\*.lua` extracted and counted):

| | Count |
|---|---|
| Scripts | 303 |
| Message texts (`["text"] = {[[...]]}`) | 32,084 |
| Messages with a speaker (`{["tag"] = {… [n] = {[1] = "name", ["0"] = [[忍]], ["1"] = [[fem_kan_0001]]}}}`) | 24,933 |
| Choice texts (`sel_text` 57, `charsel_text` 15) | 72 |
| Whitespace-only message strings | 92 |
| Distinct speaker names | 26 |
| Messages holding a newline | 0 |
| Messages holding `]]` | 0 |
| Longest message | 112 characters |
| `[=[` levelled long brackets | 0 |
| Markup inside a message | 1 (`[ruby text="・・・・・"]激し過ぎた[/ruby]`, one file) |

Archive layout:

```
Input/root.pfs        pf6   images, fonts, movies       ← the only file the current code sees
Input/root.pfs.000    pf6   16,199 ogg
Input/root.pfs.001    pf6   7,308 images
Input/root.pfs.002    pf6   303 scenario/*.lua          ← the whole game text
Input/root.pfs.003/4  pf6   movies
```

Script shape (`scenario/01/01_k_01.lua`, UTF-8, CRLF, no BOM):

```lua
scenario["01_k_01"] = {
[1] = 	{
		["text"] = {[[「注意、ここでの会話は…」]]},
		["tag"] = {[1] = {[1] = "終端", ["0"] = [[normal]]}, [2] = {[1] = "origline", ["line"] = [[8]]},
		           [5] = {[1] = "name", ["0"] = [[彩愛]], ["1"] = [[fem_aya_0001]]}, …},
		},
[2] = 	{
		["text"] = {[[「でも、一応聞いてくれると……嬉しいな♪」]]},
		["tag"] = {[1] = {[1] = "name", ["0"] = [[ゆり]], ["1"] = [[fem_yur_0001]]}, …},
		["prev"] = {["endedge"] = {[1] = "1", [2] = [[終端]]}, ["wait"] = {[1] = "1", [2] = [[wait]]}, },
		},
}
```

A choice is a tag, not a block: `[n] = {[1] = "sel_text", ["file"] = [[01/01_k_08h_b]], ["text"] = [[ゆりの膣内に射精する。]], ["label"] = [[select1]]}`.

Every one of the 24,933 name tags sits in the **same block** as the text it names (checked: 0 name tags in a block
with no text, 0 text blocks with a name tag elsewhere).

## The finding that shapes this part: speaker names are images

`system/foundation/system.lua` `name_print()`:

```lua
local namepath = init.mw_name..param.data      -- init.mw_name = "image/system/main/mw/name/name_"
e:enqueueTag{"lyc", id=name_lyid, file=(namepath)}
```

`init.mw_name` is set from `system/csv.lua` (`["mw_name"] = "image/system/main/mw/name/name_"`), and `root.pfs` holds
38 plates: `name_忍.png`, `name_彩愛.png`, `name_なずな＆本音.png`, … There is **no text fallback**: a name with no
plate renders nothing. Only the backlog uses the name as text (`set_backlog_name(scr.name["0"])`).

So writing English into `["0"]` would blank the speaker plate on 24,933 lines. This part therefore **never touches a
name tag** (owner's decision, 2026-11-06). Generated English plates are a later part.

## Goals

- An Artemis game whose story is `scenario/*.lua` detects, extracts, imports, translates, builds and installs end to end.
- Kirikiri, BGI, Yu-ris and the `.ast` Artemis path are unchanged.
- The misleading "keeps its story text outside its scripts" message stops being shown for a game that simply uses a
  layout this app does not read.

## Non-goals

- **Speaker names.** Left Japanese (see above). Generated `name_<English>.png` plates are a later part.
- **Real Eroge Situation 2's v1 `.ast` with per-language tables.** It ships official English; replacing it is not
  wanted.
- Writing a `.pfs` archive. The install is loose files, as the `.ast` Artemis install already is.
- `.iet`, `.sli`, `.asb`, `.tbl`, `.dat`, images, audio, movies.
- The rest of the `scenario/` folder: only `scenario/*.lua` files that hold a `scenario["…"] = {` table are read.

## Anti-goals

- **Guessing the format from the file extension.** `.lua` is also how the engine's own system scripts are written
  (`system/*.lua`), so a file is a scenario only when it holds a `scenario["<name>"] = {` assignment with numbered
  blocks. Content decides, not the name.
- **A Lua interpreter or a Lua parser dependency.** The file is generated, not written by hand: `[n] =`, `["key"] =`,
  `{[1] = "x", ["k"] = [[v]]}`, `[[…]]` strings. One reader for exactly that shape, refusing anything else, is smaller
  and safer than a general parser and a new dependency.
- **Regex-replacing the text in the file.** The export writes the file back from the parsed structure, so a message
  holding `]]`, `\` or a quote cannot corrupt the script.

## Constraints

- Windows only, as the rest of the app.
- No new bundled binary and no new Python dependency.
- Owner's rules: tests first, immutable updates, subprocesses as argument lists.
- `.lua` scripts are UTF-8 with CRLF. The export must preserve both exactly: the engine's own loader reads the file as
  UTF-8, and the game's diffability does not matter but a changed line ending does.

## The parts decided

**Archive matching.** `pfs_archives()` currently matches the suffix `.pfs`, so `root.pfs.002` is invisible. It becomes:
a file whose **name** starts with a `.pfs` part and whose first three bytes are `pf6`/`pf8` — `*.pfs`, `*.pfs.000`,
`*.pfs.002` — at the root or one level down, sorted by path. Magic decides, not the suffix, so a media split that is
`pf2` is still not detected. This also makes Real Eroge Situation 2's `.pfs.000`…`.011` visible, which is harmless:
they hold no `.ast`.

**Detection.** Unchanged (`identify`): an `.exe` and a `pf6`/`pf8` archive. An Artemis project is still one engine; the
script format is discovered by the extraction, not by detection.

**Extract.** `app/artemis_extract.py` gains a second pass, in the same job:

1. GARbro lists each archive. An archive holding `.ast` entries is handled exactly as today.
2. An archive holding **no** `.ast` but holding `scenario/*.lua` entries is the new path: GARbro extracts those entries
   into the staged tree as-is, and each is parsed in-process (no VNTextPatch call) into the same
   `{"name"/"names": …, "message": …}` JSON the other engines produce.
3. `<rel>.lua` + `<rel>.lua.json` land in `dump/` at the entry's own path, exactly like the `.ast` pairs.
4. An archive holding neither `.ast` nor `scenario/*.lua` is skipped with its reason in the log.

A game with **both** (no test game has both) is imported with both, `.ast` first, later-archive-wins by rel.

**The reader.** `app/engines/artemis/lua_scenario.py`:

- `read_entries(data: bytes) -> list[dict] | None` — the blocks of every `scenario["<name>"] = { … }` table in the
  file, in file order, as `{"name": <speaker>, "message": <text>}` (no `name` for narration), plus the choice texts as
  messages of their own in the order they appear inside the block's `tag` table.
- `write_script(data: bytes, messages: list[ExportMessage]) -> bytes` — the same bytes with only the message and
  choice texts replaced, everything else byte-identical.
- Returns `None` for a file it does not fully understand (unknown token, a block shape outside the measured grammar),
  so the caller reports the script as unreadable rather than importing half of it.

**Import.** The shared `import_scripts` reads `<rel>.lua` + `<rel>.lua.json` pairs from `extracted_dir`. A `.lua` with
no sidecar is `unreadable`; a sidecar of `[]` is skipped. `needs_extraction` when the folder holds neither `.ast` nor
`.lua`.

**Export.** `build` writes each `.lua` from its sidecar by replacing the message strings in place; the read-back
re-extracts the written file and compares every entry with the source, as the `.ast` export already does.

**Speaker.** The name tag's `["0"]` is the speaker key (`speaker_raw`), resolved onto `Character` exactly as the other
engines do. **It is never written.** `speaker_en` and the glossary still work: they feed the prompt and the QC, and
they name the character in Triage, History and Scripts; they just do not reach the screen.

**Install.** Loose `scenario/*.lua` files through `engines/loose_install.py`, which BGI and `.ast` Artemis already
share. One hash per file, folders marked, uninstall deletes only files still ours.

**Text box.** Artemis's existing card ("the parser settings are Kirikiri's") stays. The wrapper is not used: a message
is one line, 112 characters at the longest, and the box is the game's own.

**The message fix.** `NO_TEXT` in `engines/artemis/adapter.py` currently claims the game "keeps its story text outside
its scripts". For Real Eroge Situation 2 that is false (the text is in the scripts, in a layout VNTextPatch does not
read). It becomes: "no .ast script in a layout Tsumugi reads: this game's `.ast` files hold their text in per-language
tables (`text[N].ja`), which VNTextPatch cannot read". The Lua path does not use this message.

## Open question the plan's first task settles

**Does the engine read a loose `scenario/*.lua` before the archived copy?** Aibeya 3 measured yes for `.ast` (loose
`script/*.ast` wins), and this game's `scefile_load()` calls `e:include(csv.scepath[scr.nowfile])` through the same
resolver, but it is a 2018 build. The plan's task 1 is a spike: extract one script, translate one line by hand, drop it
in `scenario/`, launch, look. If the answer is no, the install needs a `.pfs` writer and this part splits.

**Still unanswered after the build (2026-11-06).** The spike needs the game installed (`Input\setup.exe`, default
`Documents\自宅すたじお\リアルエロゲシチュエーション！ H×3`), so it waits for the owner. Everything else in the part is
built and tested; the install half is what the answer decides.

## Test plan

- Reader: every shape measured above, plus the refusals (unknown token, a block with no text, a `[=[` string, a
  message holding `]]`).
- Round trip: read then write with no translation changes produces **byte-identical** files for all 303 scripts of
  the test game (a copy of the extracted tree, offline).
- Export: one translated line in, one changed string out, everything else identical; a translated line holding `]]`
  or a backslash round trips.
- Archive matching: `root.pfs.002` found, a `pf2` media split not found, Aibeya 3 unchanged.
- Job: the new pass runs, a `.lua` it cannot parse is named unreadable and costs only itself.

## Field check

On `E:\OFFICELOVE\[v21894] Real Eroge Situation! Hx3\リアルエロゲシチュエーション！ H×3` (installed copy), the owner's
steps:

1. New project: detected as Artemis, the job runs, 302 scripts staged (303 listed; `scenario\label.lua` is a label
   index), 298 files / 32,156 lines imported (the 4 stub scripts keep no file), speakers resolve onto characters.
2. Translate one script, build, install, launch: the English text shows in the message window; the speaker plate is
   still Japanese (this part's decision, not a bug); choices show English.
3. Uninstall: the game is Japanese again and no `scenario\` folder is left behind.
4. `root.pfs.002` is byte-for-byte unchanged (hash).
5. Aibeya 3 still imports and installs as before.
6. Real Eroge Situation 2 still fails, now with the corrected message.
