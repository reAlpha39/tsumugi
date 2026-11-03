# Artemis as a fourth engine

**Date:** 2026-11-03
**Status:** design, awaiting approval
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
- Writing a `.pfs` archive. There is no bundled Artemis packer, and every entry in the test games is either stored
  raw or compressed by a codec we do not have.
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
the install a drop-in archive. Rejected: writing needs each entry's codec, which no bundled tool provides, and GARbro
already reads the format cleanly. This is the Yu-ris route, and Yu-ris needed its own reader only because nothing
bundled could read `.ypf`.

**C. Ship the patched `.ast` files and tell the user to repack by hand.** Rejected: it is the "no install" option and
the owner's rule is a drop-in patch.

**Decision: A.** It is the smallest complete change: two tools already work, and the remaining work is the Tsumugi-shaped
part (line mapping, speaker slots, markup, install, job).

## The parts decided

**Detection.** `identify` returns true for a folder holding an `.exe` **and** a `*.pfs` whose first three bytes are
`pf6` or `pf8`, at the root or one level down. Registry order goes **after** the existing three, so a folder holding
both an `.xp3` and a `.pfs` keeps resolving as Kirikiri. `Project.engine` gains `artemis`.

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

**Speaker.** A message is `dialogue` when the entry carries a name, `narration` otherwise. Artemis's name is a **list**:
`name={"鈴芽","少女"}` is two character-name slots, most are one. VNTextPatch requires the slot count to match on write
— measured: one slot where the source had two produces `Translation type mismatch` and an **empty output file**, exit 0.
So the export preserves the count and fills every slot with the English speaker, and a build that cannot (a message
whose speaker resolved to nothing) leaves the original names alone.

**The slots are alternative display names for one speaker, not two characters.** All 54 multi-slot messages in the two
readable test games pair a name with a variant of the same person: `鈴芽` / `少女` and `鈴芽` / `幼い鈴芽` (Suzume, and
Suzume as a child), `玲那` / `？？？` and `楓` / `？？？` (named, and before the player has met her), `友梨夏` /
`女性客` (named, and as "a female customer"). So `speaker_raw` takes the **first slot** — the primary display name —
and every slot gets the same English name on export. No second character, no new column, no QC change.

**Markup.** `[txruby text="reading"]base[txruby]` is ruby: 55 spans across 74 scripts. Ordinary furigana must not
survive into English, but a reading sometimes carries a pun or a name — the rule BGI already applies. So
`app/engines/artemis/markup.py` mirrors `bgi/markup.py`: on import a span becomes `base《reading》` (the prompt's
existing "never output 《》" line applies), and on export a `《reading》` left in the text is dropped with its tags.
There is no Artemis analogue of BGI's `FF 01` cue, so nothing needs a `[Tn]` placeholder.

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

**Whether the engine prefers a loose `script\*.ast` over the archived copy is unverified.** `aibeya3.exe` carries
`root.pfs` and `CArtemisPackFile`, and its Lua is inside the archive, so nothing readable says which wins. This is the
part's one real risk, and the plan handles it by **spiking it first**: hand-edit one `.ast`, drop it into `script\`,
launch, look. If the engine ignores loose files, this part still delivers extract, import, translate and build —
which is what makes a project useful — and install is parked with a written reason, the way BGI's packing is. A
`.pfs` writer is not the fallback: no bundled tool has the codecs, so that would be a part of its own.

**Engine plumbing.** `is_sidecar` is true for `.ast` (the export writes the whole script, no regions parsed);
`writes_cp932` returns `False`; `extraction_refusal` answers with the same "this engine reads its archives at import"
message BGI and Yu-ris use, so Dump by playing and Let an agent extract stay Kirikiri's.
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

1. Import `E:\OFFICELOVE\[v61200] Aibeya 3\アイベヤ3`: detection names Artemis, 51 scripts read, 6,457 lines, speakers
   resolve, nothing reported unreadable.
2. Translate one script, build, install, launch, confirm the English shows in game. **If it does not, the loose-file
   install is wrong** — that is the first thing to conclude, before doubting the format.
3. Confirm the game's own `aibeya3.pfs` is unchanged (hash) and uninstall leaves the game in Japanese with no
   leftovers.
4. Stop during an extraction and during a build: the GARbro and VNTextPatch processes must die.
5. A script `VNTextPatch` cannot read (`toshi_19.ast` on Toshiue Kanojo 2) is reported by name and costs only itself.

## Against the v1 spec

Its section 1.2 lists "Engines other than Kirikiri" as a v1 non-goal. That line is already stale from BGI, Yu-ris and
Siglus; this part's spec is the amendment, and the v1 spec stays as the dated record.
