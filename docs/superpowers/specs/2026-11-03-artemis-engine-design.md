# Artemis as a fourth engine

**Date:** 2026-11-03
**Status:** design, reviewed and measured 2026-11-03 (the `pf8` format and the game's Lua read over ssh, loose scripts
and the speaker-slot rule checked in game; see "Measured over ssh and in game"), awaiting approval
**Test game:** `E:\OFFICELOVE\[v61200] Aibeya 3\アイベヤ3` (`aibeya3.exe`, Artemis 4, `pf8` archive, 51 scripts)

## Intent and why

Tsumugi handles Kirikiri, BGI/Ethornell and Yu-ris. Artemis is the engine behind a large slice of the Japanese
doujin/commercial VN market and the owner has at least three Artemis games on `E:`. Like BGI it needs **no new
bundled binary and no format code of our own**: the bundled GARbro already unpacks Artemis `.pfs` archives, and the
bundled VNTextPatch already parses and writes Artemis `.ast` scripts.

The BGI part proved the `EngineAdapter` seam; this part is the cheapest engine yet because both ends already work.

What already exists and needs no new code (all verified on the test games before this spec was written):

- **Archive reading.** GARbro lists and extracts `PFS  Artemis engine resource archive` (`pf6` and `pf8` variants).
  `GARbro.Console.exe -x <pfs> <names...>` writes each entry at its own path (`script\aibeya03_01-1.ast`).
- **Script parsing and writing.** `VNTextPatch.Shared/Scripts/Artemis/ArtemisAstScript.cs` reads `.ast` v1 and v2,
  and `extractlocal` produces the same `{"name"/"names": ..., "message": ...}` JSON the BGI and Yu-ris paths already
  consume. `insertlocal` writes a patched `.ast`.
- **Round trip.** Verified: 143 entries with translated text, renamed speakers, `\r\n` breaks and `[txruby …]` spans
  re-extracted **identical, 0 mismatches**.

## Measured

| | Aibeya 3 | Toshiue Kanojo 2 | Real Eroge Situation 2 |
|---|---|---|---|
| Archive with scripts | `aibeya3.pfs` (417 MB, `pf8`) | `Toshiue_Kanojo2.pfs` (532 MB, `pf8`) | `Reaani2.pfs` (270 MB, `pf8`) |
| `.ast` entries | 51 | 42 | 67 |
| Read by VNTextPatch | 42 (6,457 lines) | 32 (7,761 lines) | 60 (0 lines) |
| Stub scenes (`Total lines: 0`, no JSON) | 9 | 9 | 7 |
| Unreadable | 0 | 1 (`toshi_19.ast`: `No "=" found after attribute name`) | 0 |
| Script encoding | **UTF-8** | UTF-8 | UTF-8 |

- **Scripts are UTF-8, not cp932.** Across all 163 extracted `.ast`/`.asb`: 140 UTF-8 only, 23 valid as both, 0 cp932
  only. `writes_cp932` must return `False`, so the Shift-JIS check BGI and Yu-ris run does not apply.
- Only the archive named exactly `*.pfs` holds scripts; `.pfs.000` and up are media. Confirmed on all three games.
- Every game also carries `system\save.asb`, `system\script.asb`, `system\ui.asb`: engine and menu scripts, like BGI's
  `system.arc`. They extract as 0 lines anyway, but are skipped by name so the log says why.
- Real Eroge Situation 2's `.ast` files hold **no Japanese text at all** — its `text={}` blocks carry `lang="0002_00001"`
  keys with no `ja=` table. Its story text lives somewhere this part does not read. It is not a test game.

## Goals

- An Artemis game detects, extracts, imports, translates, builds and installs end to end.
- Kirikiri's, BGI's and Yu-ris's behaviour is unchanged.

## Non-goals

- `.asb` (engine and UI bytecode), `.art` (`ArtemisTxtScript`), `.lua`, `.tbl`, `.dat`, images, audio and movies.
  Only `script\*.ast` is read and only those are written. (Same line as BGI dropping `system.arc`.)
- Writing a `.pfs` archive. The engine reads a loose file before the archived copy (measured), so the install needs
  none. The format would allow one cheaply (see Install) if a game that ignores loose files turns up.
- The `SiglusEngine`-style install-name hunt. Artemis has one obvious candidate and it is the field check's job.

## Anti-goals

- **A patch that edits the game's `.pfs`.** The install adds loose files; originals stay byte-for-byte intact so
  uninstall is a file delete.
- **Treating an Artemis message as cp932.** It is UTF-8. A cp932 round-trip check would refuse perfectly good text.
- **Trusting `insertlocal`'s exit code.** Measured: it exits 0 while writing an **empty file** when the JSON's entry
  shapes do not match the script (`Translation type mismatch`). The build must prove what it wrote.

## Constraints

- Windows only, as the rest of the app.
- No new bundled binary. GARbro and VNTextPatch are already in `tools/` and already licensed.
- Every subprocess is an argument list, never a shell, tracked by the job's process owner so Stop kills it
  (`app/core/proc.py`).
- Owner's rules: tests first, no per-line human approval.

## Approaches considered

**A. Mirror BGI: GARbro to unpack, VNTextPatch per script, loose files to install.** The extraction job is BGI's shape
minus the magic probing (an Artemis archive is identified by its `.pfs` name and the `.ast` entries in its listing, so
there is no per-archive decompress-and-sniff step). Import stages `<entry>.ast` + `<entry>.ast.json`; export runs
`insertlocal`; install copies each `.ast` into the game folder under its archive path. Costs an adapter, an extraction
module and one job — all closely modelled on code that already exists and is field-checked.

**B. Vendor a Python `.pfs` reader/writer and do the archive in-process.** Removes the GARbro dependency and would make
the install a drop-in archive. Rejected: GARbro already reads the format cleanly, and a loose-file install, if the spike
confirms the engine reads one, needs no writer at all. This is the Yu-ris route, and Yu-ris needed its own reader only
because nothing bundled could read `.ypf`. (An earlier draft also said writing needs each entry's codec, which no
bundled tool has. Measured since: there is no codec, see Install.)

**C. Ship the patched `.ast` files and tell the user to repack by hand.** Rejected: it is the "no install" option and
the owner's rule is a drop-in patch.

**Decision: A.** It is the smallest complete change: two tools already work, and the remaining work is the Tsumugi-shaped
part (line mapping, speaker slots, markup, install, job).

## The parts decided

**Detection.** `identify` returns true for a folder holding an `.exe` **and** a `*.pfs` whose first three bytes are
`pf6` or `pf8`, at the root or one level down. Registry order goes **after** the existing three, so a folder holding
both an `.xp3` and a `.pfs` keeps resolving as Kirikiri. `Project.engine` gains `artemis`. An older `pf2` archive is
not detected: no test game has one, so it is a non-goal until one turns up.

**Extract.** `app/artemis_extract.py`, a job shaped exactly like `yuris_extract.py`: stop-aware tool calls through
`bgi_extract.job_runner`, staged first and copied into `dump/` only after the last call, no host actions, auto-start on
a new project. It:
1. lists each `*.pfs` with GARbro and keeps the ones whose listing holds `.ast` entries (skip `system\*.asb`);
2. extracts every listed `.ast` in one GARbro call per archive, batched under `garbro.COMMAND_LIMIT`;
3. runs `extractlocal` **on exactly one file at a time** — it is all-or-nothing, and one unreadable script
   (`toshi_19.ast`) must cost only itself;
4. writes `<rel>.ast` + `<rel>.ast.json` into `dump/` at the entry's own path, and reports every script it could not
   read in `unreadable`.

Duplicate entry names across archives resolve later-archive-wins, as BGI and Yu-ris do.

**Import.** `ArtemisAdapter.import_scripts` reads only `extracted_dir`, like BGI and Yu-ris: no archive, no tool call.
A script with no JSON is `unreadable`; one whose JSON is `[]` is skipped. `needs_extraction` when the folder holds no
`.ast`.

A stub scene (`Total lines: 0`, no JSON written) is not unreadable: the extraction job writes `[]` for it, the rule
`bgi/extract.py` already applies through `TOTAL_LINES`, so the import skips it. That is why Aibeya 3 stages 42 of its
51 scripts with nothing reported unreadable.

A game whose scripts all come back `[]` (Real Eroge Situation 2) passes detection and stages nothing. The import fails
with a message that says what happened: no `.ast` script holds Japanese text, so this game keeps its story text
outside its scripts, which Tsumugi does not read. BGI's "nothing read" message would be built from an empty
`unreadable` list here and explain nothing.

**Speaker.** A message is `dialogue` when the entry carries a name, `narration` otherwise. Artemis's name is a **list**:
`name={"鈴芽","少女"}` is two character-name slots, most are one. VNTextPatch requires the slot count to match on write
— measured: one slot where the source had two produces `Translation type mismatch` and an **empty output file**, exit 0.
So VNTextPatch is never asked to change the count, and a build that cannot name a message's speaker (it resolved to
nothing) leaves the original names alone. Which slot gets the English, and how, is below.

**The slots are alternative display names for one speaker, not two characters.** All 54 multi-slot messages in the two
readable test games pair a name with a variant of the same person: `鈴芽` / `少女` and `鈴芽` / `幼い鈴芽` (Suzume, and
Suzume as a child), `玲那` / `？？？` and `楓` / `？？？` (named, and before the player has met her), `友梨夏` /
`女性客` (named, and as "a female customer"). So `speaker_raw` takes the **first slot** — the primary display name —
and that is the slot the character resolves on. No second character, no new column, no QC change.

**The name box shows slot 2; slot 1 is the character's identity and a lookup key.** Read from the game's own Lua
(`system/msg/message.lua` in `aibeya3.pfs`): the displayed name is `z[2] or z[1]`, and `z[1]` alone is kept as the
identity. So the first line of the game shows 少女, not 鈴芽. Slot 1 is also what the game looks things up by:
`system/table/list_windows.tbl` holds `voice={suz={"鈴芽",…}, name={["鈴芽"]={"suz",id=1}}}`, and with
`game_backlogface="on"` (set in this game) the backlog face is found through `getNameChar(t, "blog")`, which reads
slot 1. The sprite commands key the face by the same Japanese name (`{"fg",ch="鈴芽",…}`, 1,515 times across the
scripts). Writing English into slot 1 loses the face: measured in game (see "Measured over ssh and in game", check 3).

So the export **never changes slot 1** and writes the English into slot 2:

- **Two slots.** Slot 1 stays as it is. Slot 2 is the variant the player reads (`少女`, `？？？`, `幼い鈴芽`), so it
  is not the character's English name: writing "Rena" there would reveal a name the scene hides. Slot 2 is resolved
  at export, from the sidecar's own `names` (`Line.speaker_raw` holds only slot 1, so slot 2 never becomes a speaker
  tag): first against the glossary (`少女` → "Girl", `？？？` → "???", `幼い鈴芽` → "Young Suzume"), then against the
  characters' `name_jp` and aliases (`export_speaker`). A slot 2 that matches neither keeps its source text and the
  server console names it, so the owner adds a glossary entry. No new column.
- **One slot.** It is both the identity and the shown name, so the export adds slot 2 with the English speaker:
  `{"鈴芽"}` becomes `{"鈴芽","Suzume"}`. Measured in game: the name box reads "Suzume" and the face stays.

VNTextPatch refuses a change in the slot count, so it never writes names: the export hands `insertlocal` every
message's names as they were, then sets slot 2 itself by editing the written `.ast`'s name tables (the file is UTF-8
text). One path covers both cases. `insertlocal` does not write the table back as the source spells it: measured
against the bundled `VNTextPatch.exe` on a real script, it reformats and indents the line it writes
(`    name = {"鈴芽", "少女"},`), so the edit's pattern matches that shape as well as the source's `name={"a"},`, and it
matches horizontal whitespace only — a newline-matching pattern would swallow the line ending (measured: 1337 CRLFs
in, 1336 out). The read-back check then expects, for each message with a speaker, slot 1 as the source had it and slot
2 as asked for. On an engine whose name colour is on (`text_mwcolor`, off in Aibeya 3), the
colour is looked up by the shown name and an English slot 2 would lose it; the field check notes it if a game shows
that.

**Markup.** `[txruby text="reading"]base[txruby]` is ruby: 55 spans across 74 scripts. Ordinary furigana must not
survive into English, but a reading sometimes carries a pun or a name — the rule BGI already applies. So
`app/engines/artemis/markup.py` mirrors `bgi/markup.py`: on import a span becomes `base《reading》` (the prompt's
existing "never output 《》" line applies), and on export a `《reading》` left in the text is dropped with its tags.
`[exfont size="f4"]…[exfont]` (a font-size change, 3 messages in Aibeya 3, found when all 51 scripts went through the
real VNTextPatch over ssh) is kept, not dropped: each tag becomes a `[Tn]` placeholder carried through the pipeline,
the way BGI carries its `FF 01` cue, and goes back verbatim on export. VNTextPatch's output for Aibeya 3 holds no other
inline tag (47 `txruby` spans, 3 `exfont` pairs).

Any other `[...]` tag left in a message once those are masked would reach the pipeline, which masks
`Line.source_raw` with the Kirikiri parser and would read it as a phantom tag (the BGI known limit). So `to_plain`
does not try to handle one: the import reports that script as unreadable, naming the tag, so a new game with new
markup fails loudly instead of being translated around it.

**Export.** For each translated script: rewrite the sidecar's entries, run `insertlocal`, then **prove it**. A written
`.ast` is read back with `extractlocal` and its messages compared against what was asked for; an empty file, a
`Total lines: 0` where there was text, or a mismatch raises `RuntimeError` naming the script. This is Yu-ris's
`_check_written` rule, and it exists because `insertlocal` fails silently — measured with `Translation type mismatch`.

A translation holding a bare `[` would be read back as a command table (`[world]` → `{"world"}`), which is the same
hazard BGI handles by un-escaping `[[` before wrapping. Artemis gets the same treatment: `patching.collect_exports`
un-escapes `[[` to `[` for a plain-text engine, and the read-back check catches anything that still trips.

**Build.** The patch is the folder of exported `.ast` files, as BGI's is a folder of `.bgi` scripts.
`patch_filename()` returns `""` and `patching.patch_path` therefore hands install `build/scripts/`.

**The build folder mirrors the archive tree**, unlike BGI's flat one. All 160 `.ast` entries in the three test games
sit in `script\` and nowhere else, but the folder is a property of the archive rather than of the engine, so the export
writes `build/scripts/script/<name>.ast` and the install walks the tree. `installed_files` keys are then
archive-relative paths (`script/aibeya03_01-1.ast`), which is also what makes an entry in some other folder work
without a second code path.

**Install.** Each exported `.ast` is copied into the game folder at its archive path, so a loose file sits where the
archive's entry is. `Project.installed_files` records one hash per file, the same guard BGI uses: a file whose hash is
not ours is never overwritten, a failed copy removes what it already wrote, and a rebuild holding fewer scripts
removes the ones the previous install wrote.

**The BGI code is flat and does not carry over as it is.** Its import reads `extracted_dir.iterdir()` one level deep
and checks basenames, its export writes `rel.rsplit("/", 1)[-1]`, and its build and install glob `*.bgi`. Yu-ris
already stages and installs a tree (`ysbin/...`, `target.parent.mkdir`), so the staging and path handling come from
Yu-ris and the hash guard from BGI. The tree adds three things:

- `_install_target`'s reserved-name test reads `entry.upper().split(".")[0]`, which for `script/CON.ast` is
  `SCRIPT/CON` and passes. The test runs on every part of the path.
- Uniqueness is checked on the whole relative path ignoring case, not on the basename.
- A game folder without `script\` gets one, and the install records that it made it. Once uninstall has removed our
  files, it removes a folder it made if the folder is empty, so field check 3 finds no leftover. A folder the game
  already had is never removed. How that is recorded beside `installed_files` is the plan's choice.

**The engine reads a loose file before the archived copy (measured).** A loose `system.ini` in the game folder, its
`SAVEPATH` changed to a marker name, was put beside `aibeya3.pfs` and the game launched in the desktop session: it
created its save folder under the marker name, so it read the loose file and not the archive's. The probe was a file
the engine reads at start-up, not a `.ast`; a script goes through the same file layer, but only the in-game check
below confirmed it. So the install is loose files, and the overlay archive is not planned.

**The `pf8` format, measured on both Aibeya 3 archives.** The header is `pf8`, a `u32` index size, then the index: a
`u32` entry count; per entry a `u32` name length, the UTF-8 name (`script\aibeya03_01-1.ast`), a `u32` 0, a `u32`
absolute offset and a `u32` size; then a trailer of a `u32` (count + 1), one `u64` per entry giving the index position
of that entry's 0 field, a `u64` 0, and a `u32` giving where the trailer starts. Entry data is XORed with the 20-byte
SHA1 of the index and is **not compressed**: decrypting that way gives a readable `system.ini` and a plain-text `.ast`
(`astver = 2.0`). A 30-line writer built from this read back correctly. The exe holds `%s.%03d` beside `.pfs`, so the
engine opens numbered archives (`aibeya3.pfs.000` and up); in Aibeya 3 the `.000` archive adds 556 images and shares
no name with `aibeya3.pfs`. If a game that ignores loose files turns up, an overlay archive with this writer is the
fallback, and it needs no new binary.

**Measured over ssh and in game (2026-11-03).** The format, the Lua and the loose `system.ini` probe were read or run
on the owner's box over ssh; the game folder was left exactly as it was. Then the owner played hand-edited copies of
`script\aibeya03_01-1.ast` and `script\aibeya03_01-2.ast`, dropped loose into `script\` (staged at
`E:\tl_project\artemis-check\script\`):

1. Slot 2 of `{"鈴芽","少女"}` changed: the name box read `Girl (slot 2)`. **A loose script loads**, and the box shows
   slot 2.
2. The one slot of `{"鈴芽"}` changed to `Suzume`, in a scene with no sprite: the name box read `Suzume`.
3. The same, on a line with her sprite up: the name box read `Suzume` and **the face was gone**.
4. `{"鈴芽"}` changed to `{"鈴芽","Suzume"}` on the next such line: the name box read `Suzume` and **the face
   stayed**.

So the install is loose files and the export leaves slot 1 alone (see Speaker). Nothing is left to measure before the
Part 2 plan.

**Engine plumbing.** `is_sidecar` is true for `.ast` (the export writes the whole script, no regions parsed);
`writes_cp932` returns `False`; `extraction_refusal` answers with the same "this engine reads its archives at import"
message BGI and Yu-ris use, so Dump by playing and Let an agent extract stay Kirikiri's. Today that function returns
Yu-ris's message for every engine that is not Kirikiri or BGI (`engines/__init__.py`), so Artemis would get Yu-ris's
text by accident. It becomes an adapter classmethod (`None` for Kirikiri), each engine answering with its own
message, and a test pins it on every adapter.
`dumping.SCRIPT_SUFFIXES` gains `.ast` so `count_scripts` sees the dump. `patching.collect_exports` replaces its
`adapter.engine_name() == "bgi"` test with a new `EngineAdapter.plain_text()` classmethod — `True` for BGI and
Artemis, `False` for Kirikiri and Yu-ris — so Artemis gets the `[[` undo and `wrap_bgi`'s `\r\n` join (Artemis's break
is a real newline, like BGI's) while Yu-ris keeps `[r]` and its behaviour is untouched. A test pins the method on every
adapter, as `writes_cp932` already is.

**Frontend.** `extractsByJob` gains `artemis`; `GetScriptsPanel` gets an `ARTEMIS_INTRO` and the `JobWays` panel;
`PatchPage`'s loose-file note covers Artemis; `TextBoxPage`'s "the parser settings are Kirikiri's" card covers
Artemis as well as BGI.

**Ordering.** This part lands on today's `main`, not after A1c and not after Siglus. Siglus
(`2026-11-03-siglus-engine-design.md`) is still awaiting approval, and both parts touch the same three seams:
`ADAPTERS` order, the `engine == 'bgi'` branch in `api/extract.py`, and `extractsByJob`. This part owns the
`plain_text()` refactor, so whoever writes the Siglus plan inherits a predicate instead of a second `===` branch.
The Siglus spec also registers its adapter after `YurisAdapter`. The order between the two matters only for a folder
holding both a `.pfs` and a `Scene.pck`; whichever plan lands second puts its adapter last.

## What is left to the builder

- Whether `insertlocal` re-wraps untouched messages at `MonospaceCharactersPerLine` as Yu-ris's writer did. The bundled
  config already sets `ProportionalLineWidth` to 1000000, and a 143-entry round trip showed no rewrap, so this is
  expected to need nothing — but confirm with a script whose untouched lines are longer than 50 characters.
- Whether a `.ast` whose JSON is `[]` should keep its file (nothing to translate, nothing to patch) or be skipped
  outright. BGI skips it; follow BGI unless the field check shows the engine needs the loose file present.
- Whether `select=` choice blocks (2 of 160 scenes) need anything beyond being imported as ordinary messages.
- The `[txruby]` masking details: whether a reading with an unbalanced `]` or a nested span occurs in the two readable
games (none did in the 14,218 messages measured), and so how defensive `markup.to_plain` has to be.

## Field check (owner's box)

1. Import `E:\OFFICELOVE\[v61200] Aibeya 3\アイベヤ3`: detection names Artemis, 42 scripts staged (of 51 `.ast`, 9
   are stubs with no text), 6,457 lines, speakers resolve, nothing reported unreadable.
2. Translate one script, build, install, launch, confirm the English shows in game. **If it does not, the loose-file
   install is wrong** — that is the first thing to conclude, before doubting the format.
3. Confirm the game's own `aibeya3.pfs` is unchanged (hash) and uninstall leaves the game in Japanese with no
   leftovers. The game folder already holds `script\aibeya03_01-1.ast` and `script\aibeya03_01-2.ast` — the owner's own
   hand-edited probe copies, md5-identical to `E:\tl_project\artemis-check\script\` — so delete those two first:
   uninstall correctly keeps a file that is not ours, and the check is about what the install leaves, not about them.
   After the install and the uninstall, no file of ours is left and `script\` is gone only if the install made it.
4. Stop during an extraction: the GARbro and VNTextPatch processes must die. A build has no Stop (`POST /patch/build`
   is synchronous and its tool call is untracked), so there is nothing to check there; `docs/known-limits.md` records
   it.
5. A script `VNTextPatch` cannot read (`toshi_19.ast` on Toshiue Kanojo 2) is reported by name and costs only itself.
6. A two-slot message (`玲那` / `？？？` or `鈴芽` / `幼い鈴芽`) shows the glossary's English for slot 2 ("???",
   "Young Suzume"), not the character's name, and a one-slot message shows the English name with her face still up
   (slot 1 left as 鈴芽).
7. Import Real Eroge Situation 2: the import fails with the "text outside its scripts" message and stages nothing.
8. On a game folder with no loose `script\` before the install, uninstall leaves no `script\` behind.
## Against the v1 spec

Its section 1.2 lists "Engines other than Kirikiri" as a v1 non-goal. That line is already stale from BGI, Yu-ris and
Siglus; this part's spec is the amendment, and the v1 spec stays as the dated record.
