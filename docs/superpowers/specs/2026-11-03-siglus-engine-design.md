# SiglusEngine as a fourth engine

**Date:** 2026-11-03 (revised the same day after review)
**Status:** design, awaiting approval
**Test games:** `E:\vmware\ttt\Kami-machi Sana-chan\setupdata\gamedata` (ZION, 2018, 86 scenes) and
`E:\OFFICELOVE\anemoi 体験版\StartData\GameData` (2025, 104 scenes)

## Intent and why

Tsumugi handles Kirikiri, BGI/Ethornell and Yu-ris. SiglusEngine (VisualArts/Key, and most of the Japanese VN market)
is the largest engine still missing, and the owner has two games to translate. Unlike the previous two engines, this one
needs **no new bundled binary and no format code of our own**: an existing, cleanly licensed Python package already
unpacks, decompiles, recompiles and repacks `Scene.pck`, and it round-trips both test games to `PAYLOAD_SAME`.

What already exists and needs no new code:

- **`siglus-ssu` 0.5.8** (`Jirehlov/SiglusSceneScriptUtility`, dual `Unlicense OR 0BSD`). Verified on both test games:
  - `-a` prints the header, scene names, counts and encryption status.
  - `-x` extracts the archive to **human-readable SceneScript `.ss` source** (plus a `.dat` beside each, `.inc`
    files, `Gameexe.ini` and `暗号.dat`).
  - `test` extracts and recompiles the whole archive: **`PAYLOAD_SAME`** on both games (79/79 scenes compared equal,
    no `text_only`, no `real_diff`), in 2.6 s and 1.7 s.
  - `-c` compiles a flat folder of `.ss` sources back to a full `Scene.pck`, compressing and encrypting scenes itself
    (`--no-lzss` skips compression and also drops the embedded sources). It has no `--angou`: it encrypts with the
    `暗号.dat` in its input folder.
  - `-a --payload <a.pck> <b.pck>` compares two archives scene by scene: `same`, `text_only`, `real_diff`, `-`
    (unavailable) or `INCOMPLETE`. The manual warns that exit status `0` alone does not establish equality.
- **Key recovery is already solved inside it.** It read the 16-byte key from `暗号.dat` inside each PCK — the same
  bytes an independent Rust tool recovered — and `--angou` (on `-x` and `-a`, always the last option) additionally
  accepts a key string, raw key bytes, or a game directory. No second recoverer is needed.
- **Const profiles.** Every command runs under a const profile (`--const-profile 0` to `10`, default `0`) that sets the
  command tables and the string XOR. The tool does not detect it; extract, compile and compare must use the same one.
  `test` tries every profile and reports the one that passed (`--report-json`).

Reference: the upstream manual, `Jirehlov/SiglusSceneScriptUtility/manual.md`. The copy in the
`yanmuuuu/SiglusSceneScriptUtility-GUI` fork predates 0.5.0 (it still documents `init`, profiles 0-2 only, no
`--decompile`) and is not used for flags.

Measured on the two games:

| | Kami-machi Sana-chan | anemoi 体験版 |
|---|---|---|
| `Scene.pck` | 5.7 MB | 2.6 MB |
| Scenes | 86 | 104 |
| Header | 92 bytes, `scn_data_exe_angou_mod=1`, `original_source_header_size=614` | same |
| Original sources | 107 `.ss` in the archive | 123 |
| Round trip | `PAYLOAD_SAME`, 79 compared, 0 diff | `PAYLOAD_SAME`, 79 compared, 0 diff |

The archive carries its **own original source** (`original_sources: 107`). That is why the round trip can be exact:
`siglus-ssu` recompiles the shipped sources rather than reconstructing them from bytecode.

### How the two games hold their text (measured 2026-11-03 over ssh, on copies in `%TEMP%`)

The games differ, so neither shape can be assumed:

| | Kami-machi Sana-chan | anemoi 体験版 |
|---|---|---|
| Const profile (`test --report-json`) | **2** | **0** |
| Source shape | a project macro: `KOE(000100020,001)@T("【サナ】「さむっ…」")R` | native statements: `KOE(000400009,005)【六花】「おはようございます、兄さん」R` |
| Text calls | 14,755 `@T`, no `@T_GF` | no `@T` at all |
| In `-m`'s `.dat.csv` | one row per message, kind `3` (other), speaker kept inside as `【name】`, mixed with asset names (`_00ef_ny`, `CG_SN01_gion`) of the same kind | speaker rows kind `2` (4,093) and dialogue rows kind `1` (6,171), one row per occurrence |
| Line breaks in text | `NLI` tokens inside the string | not measured |
| Order and repeats | a repeated string shares one row (14,755 calls, 14,665 rows); 16 of 44 text scenes do not list their rows in source order | row indices ascend; the sampled scene's rows follow play order |

The manual explains why source edits are risky here. Bare text in a `.ss` lexes as a string only for CP932 two-byte
characters, and outside quotes ASCII `A`–`Z` folds to lower case, so English written back into anemoi's unquoted
statements would not compile to the same thing. For `@T`, the macro decides what its argument becomes. The upstream
manual says so directly: "Source `.ss` mutation is deliberately not supported because project macros and replacement
rules can make a source-level string edit change compiled structure."

## Goals

- A Siglus game imports end to end: detect it, extract its scripts, parse them into `Line` rows, translate like any
  other project.
- Build and install a translated patch, keeping the game's original `Scene.pck` byte-for-byte recoverable.
- Keep Kirikiri's, BGI's and Yu-ris's behaviour unchanged.

## Non-goals

- Rewriting `siglus-ssu` or reimplementing any part of the format. It is a dependency, not a starting point.
- `.dat`, `.dbs`, `.g00`, `.owp`, `.ovk`, `.omv`, `.gan` — images, audio, movies, config and menu strings. Only scene
  scripts are read and only the script archive is written. (Same line as dropping `main/*.ks` for Kirikiri.)
- The `SiglusEngine.exe` patcher (`-p` altkey/lang/info/loc). Out of scope until a game needs it.
- The "Let an agent extract" path and Dump by playing. Siglus scripts come from its own Extract with bundled tools job,
  as BGI's (X6) and Yu-ris's (X7) do.
- Line wrapping for the first version (see Export). Added only if the field check shows English breaking badly.
- `Gameexe.dat`. A text patch does not change it, so the build never compiles or installs one.
- An exe patch to load a differently named archive (`-p --lang cjk-path` retargets the engine to `SceneZH.pck`).
  Replacing `Scene.pck` leaves the exe untouched; this stays out unless replacing proves impossible.

## Anti-goals

- **A patch that loses the original.** Install replaces `Scene.pck` (no overlay is known for this engine), so the
  original is backed up once, never overwritten, and restored only when the file in place is still ours.
- **Two key recoverers.** `siglus-ssu` recovers the key itself. A second implementation can only disagree with it, and
  a wrong key fails silently as garbage text rather than as an error. The Rust tool stays uncommitted.
- **Shipping text the game cannot show.** The game's own text is cp932. `siglus-ssu` itself loses nothing (compiled
  strings are UTF-16LE and the CSV is UTF-8), but whether the engine's font renders a character cp932 lacks is
  unknown. So a Siglus export goes
  through the shared cp932 path in `patching.build` and refuses the build with the offending lines named
  (`UnencodableText`), after the `LOOKALIKES` swap (`—` to `―`) every cp932 engine gets.
- **Writing translations into `.ss` sources.** See "How the two games hold their text": a source edit can change
  compiled structure. Translations go into the compiled string tables only.
- **A build that silently produces an unloadable or garbled archive.** The repack is followed by a comparison
  against the game's own `Scene.pck` and a read-back of a translated line; the build fails loudly if either is wrong.

## Constraints

- Windows only, as the rest of the app.
- **`siglus-ssu` is a Python dependency, not a bundled binary.** Pinned as `siglus-ssu==0.5.8` in
  `backend/requirements.txt`; PyPI ships prebuilt wheels (`Requires-Python >=3.12`), so a plain `pip install -r`
  sets it up on Windows and macOS alike.
- Owner's rules apply: tests first, every subprocess gets an argument list, no per-line human approval.
- Every `siglus-ssu` call is `[sys.executable, "-m", "siglus_ssu", ...]`, so nothing depends on the venv's `Scripts`
  folder being on PATH, and is tracked by the job's process owner so Stop kills it (`app/core/proc.py`).

## Approaches considered

**A. Shell out to `siglus-ssu` for extract and compile; own the `.ss` text parsing in both directions.** The extract
and compile round-trip both games exactly (`PAYLOAD_SAME`). But writing English into a source is what the manual
warns against, and anemoi's bare-text statements cannot take it.

**B. Vendor the package's internals and call its Python API directly** instead of subprocessing the CLI. Removes
process-spawn overhead and the parsing of CLI output. Rejected: it binds us to private function names in a 0.5.8
package whose API is not documented as stable, and it loses the clean failure boundary a subprocess gives us. The CLI
is the documented surface.

**C. Write the format ourselves**, as Yu-ris did, using `ScePacker`/`SceUnPacker` as the reference. Rejected: those
tools apply only the two fixed XOR tables and never the per-game key, so they are the wrong model, and the work is
already done and verified by a tool with a cleaner license than anything else found.

**D. Edit the compiled scenes instead of the sources**: `-m` dumps a scene's string table to `.dat.csv`
(`index` = the string's id, `kind`, `original`, `replacement`), `-m --apply` writes the `replacement` column back into
the `.dat` in place, keeping its encryption and LZSS state, and `-c --dat-repack` packs the `.dat` files without
compiling. `--apply` refuses a file whose `original` no longer matches, leaving it unchanged, which is the stale-export
check for free.

**Decision: A to read, D to write.** Writing sources (A alone) is what the manual warns against and what anemoi's
bare text cannot take. The CSV alone (D alone) cannot be the line set: in Sana-chan every message is kind `3` beside
asset names, repeats are merged, and a third of the scenes are out of source order. So the source gives the line set
(order, speaker, what is text), and the CSV is where translations are written. B trades a documented boundary for an
undocumented one, and C re-does solved work worse.

## The parts decided

**Detection.** `identify` returns true for a folder holding a `SiglusEngine.exe` (or `SiglusEngine.exe.org`) and a
`Scene.pck`, at the root or in a subfolder. Both test games put them under `StartData\GameData\`; `game_path` stays the
folder the owner picked. The 92-byte header is what both test games have, not a rule: older builds may differ, so
detection does not depend on it, and the extraction job's `-a` call is the real check that the archive is readable.
Registry order goes **after** the existing three: a folder holding both a `.xp3` and a `Scene.pck` keeps resolving as
Kirikiri, and the field check confirms which engine the game actually is.

**Extract.** A job, like X6 and X7: `app/siglus_extract.py`, started from `POST /extract/cxdec` by a `siglus` branch in
`api/extract.py` beside the `bgi` and `yuris` ones, and a `siglus` answer from `extraction_refusal` saying the scripts
come from Extract with bundled tools. The job runs `test --report-json` once to find the game's const profile (about
2 s on both test games) and stores it as `parser_config["siglus_const_profile"]`; every later call passes it as
`--const-profile N`. A game no profile passes fails the extraction with the report's reason, rather than guessing; a report whose
`status` is `EXACT` (byte-identical repack) or `PAYLOAD_SAME` passes, and any other status is refused.
Then one `-x <pck> <outdir>` into `extracted_dir`. Its output folder is timestamped
(`output_YYYYMMDD_HHMMSS_nnnnnnnnn`, printed after `Output:`), so the job passes an explicit base directory and takes
the one subfolder that lands there rather than guessing the name. Last, `-m <that folder> --angou <game Scene.pck>`
writes a `.dat.csv` beside every scene `.dat` (measured: 86 of 86 and 104 of 104). The job refuses an archive with no
embedded sources (see the builder's list) and says why.

**Import: the line set comes from the `.ss`.** Reads the `.ss` and `.dat.csv` files in `extracted_dir`; `.inc`,
`Gameexe.ini` and `暗号.dat` are left alone. A scene's text map is found by lower-cased path, because the tool does not
always use the scene's case (`_00_GION.ss` has `_00_gion.dat` and `_00_gion.dat.csv`, 10 of Sana-chan's 86 scenes), and
every staged `.dat` takes its scene's case so the build's `<stem>.dat` + `<stem>.dat.csv` pairing is exact. No `.ss` at all raises `NeedsExtraction`. A scene whose `.ss` is
unparseable, or whose messages cannot all be matched to CSV rows, is reported in `unreadable`, never dropped silently —
the same contract BGI and Yu-ris use. The parser reads both shapes measured above:
- `@T("...")` (and `@T_GF`, if a game uses it): the string argument, consumed as a literal (the only escapes are
  `\\`, `\"` and `\n`), never by searching for the next `"` or `)`.
- A native text statement: an optional `【name】`, then the text up to the end-of-message `R`, after any `KOE(...)`.

Either way a leading `【name】` becomes `speaker_raw` and the rest `source_raw`; without it the line is narration. This
mirrors the Yu-ris `name` field, so character resolution, `export_speaker` and the speaker-naming pass work unchanged.
`NLI` inside Sana-chan's text is a line break: it is stored as a newline so the model never sees the token. Ordinals,
not content, identify a message.

Each message is then matched to the CSV row(s) holding it, by `original` string, in order: for `@T`, the one kind `3`
row equal to `【name】text`; for a native statement, the kind `2` row for the name and the kind `1` row for the text.
The matched indices are stored with the line. A message that matches no row makes the scene unreadable.
A scene where any dialogue (kind `1`) or speaker (kind `2`) row is claimed by no message is reported unreadable too,
because importing the rest would ship Japanese lines with nothing saying so; an unclaimed kind `3` row is an asset
name and is ignored.

**Export: write the CSV, not the source.** `is_sidecar` returns `True` for `.ss`, so `collect_exports` treats every
line as a message without running the Kirikiri region parser. For each scene with translated lines, a copy of its
`.dat.csv` gets the `replacement` column filled: for `@T`, `【speaker】body` back into the one row; for a native
statement, the speaker into the kind `2` row and the body into the kind `1` row. A newline goes back as `NLI` in
Sana-chan's shape and as `\n` in the CSV. Rows no translated line touches keep `replacement` equal to `original`.

Sana-chan merges repeated strings into one row, so two lines with the same Japanese share it. When their translations
differ, the export writes the first and the build log names both lines; it does not fail the build.

No wrapping in the first version. `collect_exports` gives Siglus the same branch as BGI at `patching.py:62` for undoing
the `[[` escape, but writes the text unwrapped: `wrap_for_export` joins with `[r]`, a Kirikiri code that would show as
literal text. The field check reads the result in game; if English breaks mid-word, wrapping is added then, with
`NLI` or a newline.

**The cp932 check.** `siglus-ssu` stores compiled strings as UTF-16LE and the CSV is UTF-8, so the tool loses nothing;
whether the engine's font renders a character cp932 lacks is what is unknown. The shared `bgi.encoding` check is
reused as it is (its extra lead-byte rule only refuses PUA and NEC/IBM-extension characters drafts do not produce).

**Build.** Measured 2026-11-03 on a copy of Sana-chan's `Scene.pck` (profile 2, `siglus-ssu` 0.5.8, run as
`python -X utf8 -m siglus_ssu --const-profile 2 ...`). The stage is a flat copy of the extracted folder's `.dat` files,
its `.inc` files and `暗号.dat`. With the `.dat` files alone, `-c --dat-repack` silently drops the archive's global
tables (`-a` header: `inc_prop_cnt: 356 -> 0`, `inc_cmd_cnt: 158 -> 0`); with the `.inc` files staged they stay 356 and
158. The filled CSVs (`<scene>.dat.csv`, UTF-8 with BOM, header `index,kind,original,replacement`, written back with
`csv.writer` in `utf-8-sig`) go beside their `.dat` files, then
`siglus-ssu --const-profile N -m --apply <stage> --angou <original Scene.pck>` prints `textmap: applied 1 changes` and
`textmap: <scene>.dat: no changes to apply` per untouched file (exit 0). The CSVs are deleted from the stage, then
`siglus-ssu --const-profile N -c --dat-repack <stage> <out>/Scene.pck` (exit 0; prints `IA: <name>.inc`,
`[PARALLEL] LZSS compressing 86 scenes...`, `OS: <name>.inc`, `OS: 暗号.dat`) writes only `Scene.pck`, no `Gameexe.dat`.
Nothing is compiled from source. `--apply` exiting `1` (an `original` that no longer matches) fails the build naming
the scene. The repacked archive embeds the `.inc` files and `暗号.dat` as original sources but not the `.ss` (107
original sources, 20 built; 4,843,705 bytes against 5,719,204), which is expected and needs no `--no-os`.

The original `Scene.pck` is the `--angou` key source and the comparison baseline. The extraction job keeps a copy
(`Scene.original.pck` in the extracted folder, staged into the project's `source/` by the import), because once the
patch is installed the game's own `Scene.pck` is ours.

The build then checks its own output and fails if any check does. Every output is parsed; an exit code alone proves
nothing.
- **Counts.** `-a <archive>` prints a `counts:` block (`  inc_prop=356  inc_cmd=158` and
  `  scn_name=86  scn_data_index=86  scn_data_cnt=86`). The built archive's counts must equal the original's.
- **Payload.** `-a --payload <original> <built> --angou <original>` prints a `==== Compare ====` report with a header
  difference (`original_source_header_size: 614 -> 358`, expected) and a table of the sections that differ
  (`START1 LAST1 SIZE1 START2 LAST2 SIZE2 ID PAYLOAD NAME`; unchanged scenes do not appear). A row whose NAME is a
  scene (no `.ss` or `.inc` suffix) must have PAYLOAD `same` or `text_only`; anything else (`real_diff`, `-`,
  `INCOMPLETE`) fails the build naming it. Rows naming `.ss` or `.inc` are embedded-source chunks (the `.ss` ones are
  expected to be missing) and are ignored.
- **Read-back.** `-x <built> <dir>` (prints `Output: <dir>\output_...`, `Extracted original sources: 20`,
  `Extracted scenes: 86`), then `-m <that folder>\<scene>.dat --angou <original>`: the CSV row of a translated line
  reads exactly as applied (`【Sana】"So cold..."`). A comparison cannot catch a wrong key or string XOR; a readable
  translated line can.

Every call prints `key source try: ...` and `key source accepted: ...` lines holding the key bytes. They are dropped
from every log and message; only summaries are logged.

**Install.** Replace the game's `Scene.pck`, backed up as `Scene.pck.tsumugi-orig` beside it. The backup lives in the
game folder rather than the project folder so it survives deleting the project and can be restored by hand.
- Install refuses (`InstallConflict`) when the `Scene.pck` in place hashes to neither the recorded original nor our
  last installed patch.
- The backup is made once, on the first install, and never overwritten. A reinstall swaps only the patch.
- `Project.installed_files` records the hash of the patch we put in place and of the original we backed up.

**Uninstall.** Restores the backup only when the `Scene.pck` in place still hashes to our patch, then deletes the
backup. If the file changed (a game update replaced it), uninstall raises `InstallConflict` and touches nothing.

An overlay (a second archive the engine loads ahead of `Scene.pck`, as Yu-ris loads `update1.ypf`) is not designed
for: the `siglus-ssu` manual describes none, and the only way it offers to load a differently named archive is patching
the exe (a non-goal).

**Engine plumbing.** `Project.engine` gains `siglus`, registered in `ADAPTERS` after `YurisAdapter`. `writes_cp932`
returns `True`; `patch_filename` returns `Scene.pck`.

## What is left to the builder

- ~~Whether `-c --dat-repack` embeds the original Japanese sources again~~: measured. It embeds the `.inc` files and
  `暗号.dat` and not the `.ss` (see Build), and the payload comparison reports those chunks by name, which the build
  ignores.
- The 11 anemoi scenes whose CSV rows a plain `str.find` could not place in the source (a statement spanning lines,
  or text the CSV escapes): what the parser must handle there.
- How anemoi breaks a line inside a message, if it does.
- Whether `.ss` holds player-visible text outside the measured shapes — choice labels, chapter titles — and whether
  those belong in the line set. `@EC` and `@emote_TL*` take strings but are asset names and stay out.
- Whether a game whose sources were **not** embedded (`original_sources: 0`) needs `-x --decompile` rather than a plain
  `-x`. The manual calls decompiled output a reconstruction (macros, comments and formatting lost), and `test` skips
  such archives. Neither test game exercises this; until one does, the extraction job refuses an archive with no
  embedded sources and says why.

## Field check (owner's box)

1. Import `E:\vmware\ttt\Kami-machi Sana-chan\setupdata\gamedata`: detection names Siglus, Extract with bundled tools
   runs and records const profile 2, scenes import with text, speakers resolve from `【name】`, nothing reported
   unreadable.
2. Same for `E:\OFFICELOVE\anemoi 体験版\StartData\GameData` (profile 0, native text statements).
3. Translate one scene, build, install, launch, confirm the English shows in game and the untranslated scenes still
   play in Japanese. Note how English lines wrap.
4. Hash check: `Scene.pck.tsumugi-orig` matches the original `Scene.pck`; uninstall restores it, removes the backup and
   leaves no other file behind; the game plays in Japanese again.
5. Replace `Scene.pck` by hand with a different file, then uninstall: it refuses and changes nothing.
6. Stop during an extraction and during a build: the `siglus-ssu` process must die.
7. A build holding `é` or `–` fails with its lines named; one holding `—` builds and shows `―` in game.
8. No `Gameexe.dat` or other file appears in the game folder besides `Scene.pck` and its backup.

## Against the v1 spec

Its section 1.2 lists "Engines other than Kirikiri" as a v1 non-goal. That line is already stale from BGI and Yu-ris;
this part's spec is the amendment, and the v1 spec stays as the dated record.
