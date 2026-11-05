# AdvHD as a sixth engine

**Date:** 2026-11-04
**Status:** built
**Test games:** `E:\OFFICELOVE\[v53124] Ero Manga Onee-chan!!…\eromanga` (WillPlus, 2024, `Script.arc` + `Rio.arc` +
`Rio1.arc`), `E:\Sharing\[v24084] Ore no Ue de Agaku…` (2021, `Rio.arc` + `Rio1.arc` + `PRio0.arc`),
`E:\OFFICELOVE\[v52860] Toriko no Shirabe…` (2019), and `E:\OFFICELOVE\虜ノ桜…` (2024, `Scn.arc` + `Rio.arc` +
DLC archives). The first is the field-check target: smallest, and its archives hold the fewest irrelevant entries.

**The four games are two engine generations, and both are in scope.** `AdvHD.exe`'s version resource separates
them, and so does the script's string encoding:

| game | `AdvHD.exe` | version | strings | bundled tool | patched tool |
|---|---|---|---|---|---|
| eromanga | 1,911,808 | 1.9.9.15 | cp932 | 26/26 scripts | 26/26, **identical** |
| toriko | 1,984,512 | 1.9.9.15 | cp932 | 23/23 | 23/23, **identical** |
| oreno | 1,802,752 | 1.9.4.0 | cp932 | 142/143 | 142/143, **identical** |
| 虜ノ桜 | 4,901,376 | 2.1.2.0 | **UTF-16LE** | **0/151** | **149/151** |

The 2.1.x difference is the string encoding and nothing else: **the opcode table is identical** (V3 reads both). The
bundled tool hardcodes cp932 in three places, so against a UTF-16LE script it reads one byte per character, hits a
NUL immediately, and desynchronises — `Failed to read file`, exit 0, no JSON.

### The tool change, measured (2026-11-04)

A five-file change to VNTextPatch's `Scripts/AdvHd/` (52 lines added, 17 removed) makes the encoding a flag on the
disassembler. The UTF-16 read, skip and write primitives already existed in `IoExtensions` / `BinaryPatcher`, so no
new format code was written. Measured:

| check | result |
|---|---|
| 虜ノ桜 `Scn.arc`, 151 scripts, read | **149 read, 15,770 messages** (was 0) |
| 虜ノ桜 every message translated, written, re-extracted, compared | **149 scripts, every message round-trips** |
| 1.9.x eromanga / toriko / oreno | **identical**: 4,636 / 3,577 / 17,753 messages |
| container rebuild, `Scn.arc` (151 entries) and `Rio.arc` (97) | **byte-identical** to the originals |

**Two 虜ノ桜 scripts still fail, and they are story, not leftovers.** `T26_s1_15` and `T26_s4_05` are ordinary scene
scripts with a different preamble — a numeric header (`01 02 8c 00`, `1.0f`, a count) with no `bg01`-style string
table. They hold **35 and 80 quoted dialogue lines** plus 85 and 204 narration runs between them. So this is a real
hole in the read path, not a curiosity: shipping with it means ~115 lines of story stay in Japanese. It is a build
task in this part (see "The two odd scripts"), not a deferred question.

## Intent and why

Tsumugi handles Kirikiri, BGI/Ethornell, Yu-ris, Artemis and SiglusEngine. AdvHD (WillPlus, the engine behind the Ero Manga Onee-chan,
Toriko no Shirabe, Ore no Ue de Agaku and 虜ノ桜 games the owner has) is the largest engine still missing, and the owner
has four of them to translate. Unlike BGI and Yu-ris, **no new binary is added**: the bundled VNTextPatch already
reads and writes `.ws2` scripts, and the container is small enough to own. The tool does need a small change (below),
committed to the same fork the BGI opcodes live in.

What already exists and needs no new code:

- **Script text.** The bundled `VNTextPatch.Shared.dll` carries `Scripts/AdvHd/`: `AdvHdScript` plus three
  disassemblers (`AdvHdDisassemblerV1/V2/V3`, tried in turn). It reads and writes the extension `.ws2`, decodes
  cp932, strips and restores the `%LC`/`%LF`/`%LR` name control codes, and turns `\n` into a real break.
  Verified on the test game: `extractlocal` over the 26 `Rio1.arc` scripts read **4,636 messages** as
  `{"name": …, "message": …}` JSON — the shape every other engine's path already consumes — and `insertlocal`
  wrote all 26 scripts back.
- **Reading the archive.** The bundled GARbro console lists and extracts AdvHD `.arc` (measured on all four games:
  every `*.arc` parses, and the script archives are the ones holding `.ws2` entries). Nothing else in the bundle
  can *write* the container.

What does not exist: any AdvHD awareness in detection, extraction, import, export, patching or install, and any
AdvHD `.arc` reader or writer.

## Measured on the test games

| | |
|---|---|
| Detection | `AdvHD.exe` in the folder root, and an `*.arc` at the root whose header parses as this container |
| Archives | One game holds 16 (`Bgm`, `Chip0`–`Chip5`, `Effect`, `Graphic`, `Rio`, `Rio1`, `Script`, `Se`, `SysGraphic`, `SysVoice`, `Voice`), another 60+ with DLC |
| Script archives | `Rio.arc` (48 `.ws2`), `Rio1.arc` (26 `.ws2`), `Scn.arc` (151), `SCN_DLC1.arc` (13), `RIO_DLC1.arc` (5), `PRio0.arc` (28), `PRio1`–`PRio7.arc` (1 each) |
| Media archives | the rest: zero `.ws2` entries, so probing an archive's entry names finds the script archives without reading a 500 MB `Chip5.arc` |
| `Rio1.arc` | 26 `.ws2`, 629,317 bytes |
| Messages | 4,636 from those 26 scripts, 100,539 characters; every entry is `{"name": …}` + `{"message": …}` |
| Speaker | a separate JSON `name` field, sometimes a macro (`<@FIRNAME>`), never inline |
| Breaks | `\n` inside the cp932 string, which `extractlocal` shows as CR LF |
| Silent scripts | a script with no text prints `Total lines: 0` and writes **no** JSON — 49 scripts of `Rio.arc` produced 0 JSON files |
| Control codes | `%LC`/`%LF`/`%LR` prefix some name entries; a message may end in `%K%P`-style codes |

Three findings drive the design.

1. **The container round-trips byte-for-byte.** Header `[uint32 count][uint32 index_size]`, then per entry
   `[uint32 size][uint32 offset][UTF-16LE name][NUL NUL]`, then the payloads from `8 + index_size`. `.ws2` and
   `.json` payloads are stored under a byte-rotate cipher (`b >> 2 | b << 6` to read, `b << 2 | b >> 6` to write);
   everything else is stored raw. Rebuilding `Rio.arc`, `Rio1.arc` and `Script.arc` from their own entries and
   re-encrypting produced **byte-identical files** on all three. So we own ~30 lines, not a format.
2. **`insertlocal` re-wraps every message it writes, changed or not.** At the bundled `MonospaceCharactersPerLine`
   of 50 it broke one untouched 40-character message and grew the script 8,492 → 8,504 bytes. Yu-ris already solves
   this by copying the tool folder with that setting turned off (`yuris/adapter._nowrap_settings`); AdvHD reuses it.
   With the copy, only genuinely changed messages differ.
3. **`insertlocal` exits 0 when it fails.** Given a JSON with 5 entries for a 74-entry script it printed
   `Not enough strings in translation`, still exited 0, and still wrote a truncated 1,000-byte script. The written
   file is the only signal, so every exported script is read back.
4. **An identity export is not byte-identical, and no setting fixes it.** The no-wrap copy stops *new* wrapping of a
   long translated line, but `insertlocal` still writes ` \n` where the original had `\n`: 1,445 of `Rio1.arc`'s
   4,636 messages come back one byte longer even when every message is handed over unchanged. So the build must not
   assume an untouched script round-trips; it rebuilds the archive from the scripts it exported and carries every
   *non-script* entry through untouched. Whether the extra space is harmless in game is a field-check question, and
   if it is not, the fix is to write only the changed messages' bytes — deferred until the check answers.

## Goals

- An AdvHD game imports end to end: detect it, extract its scripts, parse them into `Line` rows, translate like any
  other project.
- Build and install a translated patch that the game loads, keeping the game's original archive recoverable.
- Keep Kirikiri's, BGI's, Yu-ris's, Artemis's and Siglus's behaviour unchanged.

## Non-goals

- `.json`, `.lua`, `.dat` and media entries. Only `.ws2` is read or written. (Same line as dropping `main/*.ks` for
  Kirikiri.) The engine's own `.lua` menus and its `ED.dat`/`MessageFlag.dat` are not touched.
- Any container but `.arc`. Detection requires the `.arc` header. A `.pfs` game is Artemis's (its adapter detects
  `pf6`/`pf8`), and AdvHD is registered last, after Artemis and Siglus, so such a folder never reaches this engine.
- A new bundled tool. VNTextPatch reads and writes the scripts, and the container is ours: our reader both lists
  and unpacks it, so the job never runs GARbro (GARbro was only the measuring tool).
- Wrapping to the game's own box width for the first version. The export wraps at the project's `chars_per_line`,
  as every engine does; whether the box is 3 lines is a field-check question.
- An exe patch. The archive is replaced; the exe is untouched.

## Anti-goals

- **Losing the original archive.** Install replaces `Rio1.arc`, and no overlay is known for this engine, so the
  original is copied aside **once** (to `Rio1.arc.tsumugi-orig`), never overwritten, and restored only while the file
  in place is still the one we wrote.
- **A patch that ships text the game cannot show.** AdvHD scripts are cp932. The build goes through the shared
  `patching.build` cp932 path and refuses the build with the offending lines named (`UnencodableText`), after the
  `LOOKALIKES` swap (`—` to `―`) every cp932 engine gets.
- **A script the tool wrote nothing into, shipped.** `insertlocal` exits 0 on failure and can write a truncated file.
  Every exported script is read back and must hold the translation, or the build fails naming the script.
- **A silently empty extraction.** An archive that holds no `.ws2` is not a failure; a run that found no `.ws2` in
  any archive is, and says so.

## Constraints

- Windows only, as the rest of the app.
- No new dependency. The container is `app/engines/advhd/arc.py`, ~30 lines, the shape of `yuris/ypf.py`.
- Owner's rules apply: tests first, every subprocess gets an argument list, no per-line human approval.
- Kirikiri, BGI, Yu-ris, Artemis and Siglus tests pass unchanged after every task, except the pins that name the
  adapter list or its last entry (the plan lists them).

## Approaches considered

**A. GARbro reads, VNTextPatch reads and writes the scripts, our own container reader and writer, install by
replacing the archive.** GARbro's console can extract but not pack; the container round-trips byte-identically, so
the writer is small and provable. This is the Yu-ris shape with a simpler container and an existing script tool.

**B. Add `tamagoarc` (PyPI, MIT) as a dependency and let it read and write the container.** It works (verified on
`Rio.arc`/`Rio1.arc`/`Script.arc`), but it drags in Pillow for the formats we do not use, its ARC writer rebuilds the
index from a folder (so it cannot carry an unchanged entry's original bytes through), and it is a 1.3.0 beta. The
container is 30 lines we can prove byte-identical; a dependency for that is the wrong trade.

**B2. Ship the encoding change as a patch to our VNTextPatch fork**, as the six BGI opcodes were. Verified: five
files, 52 lines added, 17 removed, and the four games measured above. This is not an alternative to A — it is part of
it, and it is the only way a 2.1.x game reads at all.

**C. Install as loose `.ws2` files in the game folder**, the way BGI does. Rejected on evidence: AdvHD only reads a
loose script when the archive name has been blanked inside the game's Lua, which is what the community "Rio.arc
patch" tools do (they ship a modified `ArcFileName.lua`, or blank the string in `AdvHD.exe`). Without that, a loose
file is ignored, so this would report a successful install that changes nothing.

**D. Write our own `.ws2` disassembler** instead of using VNTextPatch's. Rejected: the three disassembler versions
and the address fix-ups are exactly the work that is already done, verified, and shipped.

**Decision: A, with B2's tool change.** It needs no new dependency, no new binary and no exe patch, and every step is
measured. The tool change goes into the existing fork (branch `tsumugi/advhd-wide-strings`, on top of
`tsumugi/bgi-opcodes`) and the bundled `VNTextPatch.Shared.dll` is rebuilt from it, as it already is for BGI.

## The parts

### Detection and adapter (`app/engines/advhd/adapter.py`)

`engine_name()` `"advhd"`, `writes_cp932()` True, `is_sidecar(rel)` True for `.ws2`, `patch_filename()` `""` (the
patch is `build/scripts/`), registered **last** in `ADAPTERS`, after Siglus: a folder holding a `.xp3`, a BURIKO
archive, a `.ypf`, an Artemis `.pfs` or a `SiglusEngine.exe` + `Scene.pck` keeps its earlier engine, because `.exe` +
`.arc` is the loosest check. Until part 2 lands, export and build refuse with a `RuntimeError` and install and
uninstall with a `ValueError`, the split Siglus part 1 settled: the build route reads a `ValueError` as "nothing to
export" and would hide the cause.

`identify()`: an `.exe` in the folder root **and** an `*.arc` at the root or one level down whose header parses
as this container (a non-zero count, an index of at least 12 bytes per entry that ends within the file, and a first
entry name that ends inside the index). At most 536 bytes are read, so a 500 MB `Chip5.arc` is never read whole; telling
script archives from media ones reads each archive's index only (`list_names`). A game folder whose archives are all media is
still detected: the *game* is AdvHD, whether or not a script archive sits at the root.

### The two odd scripts (`T26_s1_15`, `T26_s4_05`)

These two of 虜ノ桜's 151 scripts carry real story — 35 and 80 dialogue lines, 289 narration runs — but start with a
numeric preamble instead of the `bg01` string table the other 149 have:

```
01 02 8c 00 | 00 00 80 3f (1.0f) | 00 00 00 00 | 3a 00 00 00 (58) | ...
```

The text is UTF-16LE in the same `char`-marked form as everywhere else (`"char"\0――時間だ。\n私はいつものように…`),
so only the instruction stream differs. This part adds a fourth preamble to `AdvHdScript`'s try-list. The work is the
same shape as the BGI opcode fix: walk real scripts to their end, establish what each numeric field is, and add the
opcode template — not guess at it. Until that lands, they are named as unreadable, never dropped silently.

### The container (`app/engines/advhd/arc.py`)

`read_arc(path)` → `(entries, order)` where an entry carries its name, its stored bytes and its decoded bytes;
`write_arc(target, entries)` writes the header, index and payloads in the same order, re-encrypting the `.ws2`/`.json`
ones. `list_names(path)` reads the header and index only. A repeated entry name is a format error. A read validates every size and offset against the file's real length before using it, as `ypf.py` does: the
archive comes from the user's game folder. `is_arc(path)` reads 8 bytes and says whether the header parses.

### Extraction (`app/engines/advhd/extract.py`, job `app/advhd_extract.py`)

The job lists each `*.arc` at the root and one level down, keeps the ones whose index names a `.ws2` entry, unpacks
those with our own reader, then reads each script with **one `extractlocal` call per script**, never batched. Measured: a batch call
is all-or-nothing — one script it cannot read aborts the rest. Over 虜ノ桜's 151 scripts a single batch returned 81
JSON files and 1,236 messages, while one call per script returned **149 files and 15,770 messages**. The cost is real
but small: 23 s for 151 scripts. This is the same reason `bgi/extract.py` already calls `extractlocal` once per file. The output lands in `dump/` as `<archive stem>/<name>.ws2` + `.json` — the BGI pair shape, one folder per archive, as Yu-ris and Artemis keep their archive paths — staged first
and swapped in whole after the last call (`dump.new`, then two renames, as the Siglus job does), so a Stop or a
failure leaves `dump/` as it was and a re-extraction leaves no folder of an archive that is gone. Nothing is written to the game
folder. Same stop-aware `run` callback and `Stopped` shape as `bgi_extract`/`yuris_extract`.

The folder records **which archive each script came from**, because the build repacks per archive and the import
only sees `dump/`: a file's `relative_path` is `Rio1/01_00.ws2`. `archives.json` beside the folders holds
`{"archives": [{"path": …, "folder": "Rio1"}, …]}`. The same entry name in two archives is kept twice and logged
(whether the later archive overrides the earlier in game is a field-check question); two script archives with one
stem would share a folder, so they fail the run.

### Import and export

`import_scripts` reads `dump/`'s `<archive>/<name>.ws2` + `.json` pairs only, as BGI's does: no archive, no tool call.
A pair whose JSON is missing or unusable, or a `.ws2` outside an archive folder, is named in `unreadable`; a script that parsed with no text is skipped (it has nothing to
translate and nothing to patch). Every script failing is an import failure.

`export_scripts` writes each sidecar with its translated messages, then **one `insertlocal` call per script**, not
per archive, using the no-wrap tool copy. This departs from the original design: a batch names no failing script, and
the Yu-ris export already settled per script, so one call each is the shape that can name what it could not write.
Each written script is then read back with `extractlocal` and must hold the same entry count and the same
`message`/`name` per translated entry, which is what catches the truncated-file and silent-failure cases above.
`insertlocal` writes a space before a break that the source did not have (finding 4); the read-back drops it on both
sides, and the owner's spike showed the game does not display it.

`build_patch` repacks each archive the project was extracted from: our container writer, with each script's new bytes
and every other entry carried through untouched. An archive whose scripts did not all change is still rebuilt whole,
because that is the only way the engine sees one consistent file. `build/scripts/` keeps one subfolder per archive.

**`installed_patch_name` holds the build folder's name, not one archive's.** AdvHD replaces *N* archives (eromanga's
story spans `Rio.arc` and `Rio1.arc`; 虜ノ桜's six), so the single-name field cannot carry them. `installed_files`
carries one entry per replaced archive, keyed by its game-folder name, and that dict is what install, uninstall and
`_is_ours` read. `installed_patch_name` is set to `"advhd"` and is not used for any path. `installed_patch_sha256` is
the sha256 of `json.dumps(files, sort_keys=True)`, so the record's identity is the set of archives it replaced.

`install_patch` replaces each archive in the game folder, copying the original to `<name>.tsumugi-orig` once and
refusing to overwrite an archive that is not ours and has no original beside it. `installed_files` holds one sha256 per
replaced archive. `uninstall_patch` restores an original only while the archive in place is still the hash we wrote,
and deletes the `.tsumugi-orig` it restored. This is Siglus's single-archive install (`Scene.pck.tsumugi-orig`)
generalised to N archives; part 2 reuses that code rather than writing a third copy.

### The rest of the app
- `app/engines/__init__.py`: register the adapter and add its `nothing_to_extract()` message.
- `app/dumping.py`: `.ws2` joins `SCRIPT_SUFFIXES`, so `dump/` counting sees an AdvHD project's scripts.
- `app/api/extract.py`: `POST /extract/cxdec` routes an `advhd` project to the new job, as `bgi` and `yuris` are.
- Frontend: `ENGINE_LABELS` gains `advhd: 'AdvHD'` (and the missing `siglus: 'Siglus'`); `context.extractsByJob` includes it; `GetScriptsPanel` gives it
  the `JobWays` panel with its own intro line; `PatchPage` says the install replaces the game's script archive, as it
  says BGI's install is loose files.
- `docs/handoff-detail.md`, `docs/known-limits.md`, `AGENTS.md` and the master plan record the part.

## What's left to the builder

- **Speaker macros.** 1,059 of eromanga's 4,636 messages carry `<@FIRNAME>` (and siblings) as the `name`, and 1,983
  have no name at all. Writing an English name over a macro works (verified through `insertlocal`), but whether it
  should is the owner's call: the macro is the game's own "the player's first name" substitution, so replacing it
  loses a feature the game has. Decided for part 1: a `<@…>` name imports as a dialogue line with no speaker, so
  auto speaker naming never invents a character for it, and the sidecar keeps the macro so the export writes it back
  untouched. The owner can override after the field check.
- What a message holds besides text (`[`, `<`, `%`, `\`): part 1's first task measures it on every script of one
  game of each generation, and masking is added before the import if any appear. VNTextPatch is settled: one call per
  script.
- Whether a script name in two archives (`Rio.arc`, `Rio1.arc`) means the later one overrides in game.
- Whether an AdvHD script's `%K%P`-style trailing codes must survive a translation (VNTextPatch re-appends them
  itself, which the field check confirms or denies).
- Whether the game's box holds the wrapped English, and at what width.
- Whether the ` \n` space an identity export adds (finding 4) is visible in game.
- The two odd scripts' preamble. The build task establishes it from the scripts themselves; what each field means is
  not known yet.
