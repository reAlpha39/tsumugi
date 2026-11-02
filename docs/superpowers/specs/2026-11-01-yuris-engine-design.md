# Yu-ris as a second engine

**Date:** 2026-11-01
**Status:** design, awaiting approval
**Test game:** `E:\OFFICELOVE\あまねぇ` (OFFICE LOVE, `amanee.exe`, Yu-ris 0.494)

## Intent and why

Tsumugi handles Kirikiri only: `identify()` looks for `*.xp3`, the importer reads `.ks`/`.scn`, and the patch is an
`.xp3` built by `Xp3Pack.exe`. The BGI part (`2026-11-01-bgi-engine-design.md`) opened the seam; Yu-ris is the other
large Japanese VN engine, and the owner has Yu-ris games to translate. Unlike BGI, Yu-ris is **archive-complete**:
scripts live in `.ypf` archives that we can both read and write, so a translation ships as a drop-in archive and the
game's own files are never touched.

What already exists and needs no new code:

- **Script text.** The bundled VNTextPatch implements Yu-ris: `YurisScenarioScript` reads `YSTB`, `YurisConfigScript`
  reads `YSCF`, and `YurisScript` dispatches on the magic. Verified on the test game: `extractlocal` over the extracted
  scripts yields **11,189 messages from 80 scenarios**, as `{"name": ..., "message": ...}` JSON — the same shape the
  `.scn` path already consumes.
- **Round trip.** Verified: replacing a line with English, running `insertlocal`, and re-extracting returns the English
  text with all 616 messages of that script intact.
- **Script encryption is self-contained.** A `YSTB` carries its own XOR key in its attribute-descriptor header, so
  VNTextPatch decrypts and re-encrypts without help. This is why the test game worked with no extra step.

What does not exist: any Yu-ris awareness in detection, extraction, import, export, patching or install, and any `.ypf`
reader or writer.

## Measured on the test game

| | |
|---|---|
| Archives | `pac/data.ypf` 1.9 MB (scripts), `pac/cg.ypf` 1.6 GB, `pac/sound.ypf` 529 MB |
| `data.ypf` | YPF version `0x1EE`, 195 entries, all zlib-compressed, filename key `0xFF` |
| Scripts | 188 `ysbin\yst*.ybn` scenarios + 7 engine files (`ysc`, `yscfg`, `yse`, `ysl`, `yst`, `yst_list`, `ysv`) |
| Messages | 11,189 in 80 scenarios; 5,843 with a speaker, 3,697 narration |
| Silent scripts | 108 scenarios contain **zero `WORD` commands** — menus, config and error text, not story |
| Control codes | none. Message text is plain cp932; breaks and pauses are rare enough that none appeared |
| Speaker | a separate JSON `name` field, never inline. Format is `【name】`, and VNTextPatch already strips the brackets |

Two findings drive the design:

1. **The bundled GARbro cannot read this archive.** It prints `data.ypf: unknown format`. GARbro's own issue #79 also
   records a repacked YPF being rejected by the engine, so GARbro is not a writer candidate either.
2. **Every entry is followed by an undocumented block.** A gap of 1,024 bytes plus `n × 8` sits between consecutive
   entries (`00 04 00 00`, a count, then high-entropy data; counts seen: 1, 2, 3, 5, 6, 32, 39). Entry offsets skip
   these gaps, and the file ends with one. A rebuild that copies only the payloads drops 203,836 bytes of them. What
   they mean is unknown, so **the writer must carry them over verbatim, never regenerate them.**

## Goals

- A Yu-ris game imports end to end: detect it, extract the scripts from its `.ypf`, parse them into lines through the
  existing pipeline, and translate like any other project.
- Build and install a translated patch as a drop-in `.ypf`, without modifying or replacing any file the game shipped.
- Read `.ypf` across versions and encryption variants, not just the test game's.
- Keep Kirikiri's and BGI's behaviour unchanged.

## Non-goals

- Decompiling or recompiling Yu-ris scripts. The `shimamura-sakura/yuri` toolchain does that (`.yuri` source in, compiled
  script out); we only swap message strings inside an existing script, which is what VNTextPatch does and all a
  translation needs.
- YPF archives embedded in an `.exe` (GARbro's `MZ` + `FindYser` path). Detection should not claim such a game, but
  reading one is out of scope for this cut.
- Images, audio, `ycg`/`psb` assets and asset conversion. Only `.ybn` scripts are read, and only the script archive is
  ever rewritten.
- Yu-ris engine config (`yscfg.ybn`) or menu strings. They parse, but they are not story; the same distinction as
  dropping `main/*.ks` for Kirikiri.
- The "Let an agent extract" path for Yu-ris. Its instructions name `.ks`/`.scn`, so it is a separate part.

## Anti-goals

- A patch that replaces or edits `pac/data.ypf`. The install path is a new archive the engine loads on top; originals stay
  byte-for-byte intact so uninstall is a file delete.
- A writer that regenerates the per-entry blocks from a guess. Carry the original bytes or refuse.
- A build that ships text cp932 cannot encode, for an engine whose scripts are cp932. Model output contains em dashes,
  ellipses and curly quotes; VNTextPatch writes `?` for unencodable input and can produce a script it cannot read back,
  while exiting 0. A cp932 engine's export must validate. Kirikiri is not one (UTF-16 LE `.ks`, UTF-8 `.scn` strings).
- Any change to the Kirikiri or BGI patch formats and install rules.

## Constraints

- Windows only, and **no new bundled binary**: VNTextPatch already covers the text, so the archive work is ours.
- Scripts are cp932. VNTextPatch does the codec; we never decode `.ybn` bytes ourselves.
- Owner's rules apply: tests first, every subprocess gets an argument list, no per-line human approval.

## Approaches considered

**A. VNTextPatch for text + our own Python `.ypf` reader and writer (chosen).** The text half is already bundled and
already proven on the test game. The archive half is the one thing nothing in the repo covers, and it is small: the
reader is ~60 lines and is verified (all 195 entries extracted), and the writer is verified to reparse to identical
names and payloads. No new binary, no new language, and version/key coverage stays ours to extend with a table.

**B. Bundle `shimamura-sakura/yuri` for everything.** Most complete third-party option (Yu-ris 0.247–0.494, which
covers this game, MIT). Rejected: it is a decompiler/compiler with a Python 3.13 floor and three dependencies
(`murmurhash2`, `xor-cipher`, `deflate`), and its workflow is "edit `.yuri` source, recompile the script" rather than
"swap the strings in an existing script". That is more machinery, a second toolchain to pin, and a bigger failure
surface than the problem needs.

**C. VNTextPatch for text + bundle `dreamsavior/ypf-repacker` for archives.** Removes the archive-writing risk. Rejected
as the first cut: it is a fifth Windows binary for one job, and it still needs the version and 8-bit key passed in from
outside, so the version/key knowledge we would avoid writing is knowledge we would still have to compute. **Kept as the
fallback** if the field check shows our writer produces archives the engine rejects.

Decision: build **A**, keep **C** as the fallback.

## The parts decided

**Detection.** `identify` returns true for a folder holding a `*.ypf` whose header parses as YPF **and** at least one
`.exe`. Header parsing rather than a bare glob, because a `.ypf` can sit beside unrelated games. The archive may be at
the root or in a subfolder (`pac/` here), while `game_path` stays the folder the owner picked. A game with both `.xp3`
and `.ypf` resolves by `ADAPTERS` order, and the field check confirms which one the engine actually is.

**The `.ypf` reader.** One module, no engine dependency. Fields: `YPF\0`, version, entry count, directory size, then
`count` entries of `{name hash u32, obfuscated name length, name, file type, packed flag, unpacked size, size, offset,
checksum}`. Three version-dependent pieces:

- *Directory entry size.* `0x12`, plus 4 when version ≥ `0x1DF`, plus 8 when version == `0xDE`. The `0x1D9` this
  design first carried was wrong: on `0x1EE` the walk with the wider tail is what lands exactly on the stated
  directory size, and the build is what proved it. (The `0xDE` branch is unverified — no such archive was found —
  and the reader and its test helper share the assumption, so its test proves nothing.)
- *Name length obfuscation.* The stored byte is **swapped through a table picked by version first**
  (`<0x100`, `0x12C–0x196`, else the wide table), **then XORed with `0xFF`**: `len = swap(stored ^ 0xFF)`. Reading it
  the other way round decodes every length wrong. The swap is an involution over pairs, so one function serves both
  directions.
- *Name key.* One byte, XORed over every name. Unknown in general, so it is **guessed**: the first entry is assumed to
  end in `.xxx`, so `key = raw_name[-4] ^ ord('.')`. Confirmed (`0xFF` here). A wrong guess produces non-cp932 names,
  which is the signal to report a failure rather than guess again.

The header is **`0x20` bytes**: the four header fields, then 16 unused zero bytes before the directory starts. The
reader takes that as its base offset and its minimum directory size, and the writer emits the same 16 zeroes.

Name-hash and checksum fields are **all zero** in the test archive, so neither is validated; both are carried over
unchanged when writing.

**The `.ypf` writer.** Two rules.

*Carry the unknown blocks.* Each entry's trailing block is read as "the bytes between this entry's end and the next
entry's offset" and written back verbatim, with the offset patched to its new position. It is never parsed or
regenerated.

*Two shapes.* **Patch** (the install path) writes a fresh archive holding only the changed scripts, each with its
original block. **In-place** (not the install path, used only if the field check forces it) preserves the original file
byte-for-byte and replaces payloads only, appending any entry that grew. Compact-rebuild is explicitly rejected: it
silently dropped 203,836 bytes of blocks in the test archive.

Payloads are re-compressed with zlib when the original entry was packed. Compression level is ours to pick; the engine
only needs a valid stream.

**The ScriptKey layer — a future part, not in this cut.** Some games declare a YPF-level 32-bit `ScriptKey`, a second
XOR over a script's data regions on top of the key the script carries itself. GARbro's version-dependent region list
(`3..7` for newer versions, `2..4` older, with the total having to equal the file length exactly) is the
specification. VNTextPatch does **not** do this layer, so it would have to be applied on the way in and reversed on
the way out, and only when the archive declares a key.

Nothing implements it: `app/engines/yuris/` has no ScriptKey handling, and a game that needs it will import its
scripts as encrypted bytes and fail to parse. It is a separate part because it cannot be tested here — the test game
declares no key, so it needs a second game to be proven at all.

**Import and export.** Yu-ris reuses the `.scn`/`.bgi` sidecar approach: stage each script with its JSON beside it,
`insertlocal` on export. Two differences, both already true of BGI:

- The speaker is a separate `name` field, not an inline tag. It maps onto `speaker_raw`/`speaker_en` exactly as a
  Kirikiri name tag does, so character resolution, `export_speaker` and the speaker-naming pass work unchanged.
- There are no KAG control codes to mask, so `to_kag`/`from_kag` are not used and QC's tag masking has nothing to keep.

**Scenes with no dialogue.** 108 of 188 scenarios parse to zero messages. That is legitimate, not a failure, and the
existing `extractlocal` signal (`Total lines: 0`) cannot distinguish it from an unreadable script because a batch call
reports one total. Scripts are therefore extracted **one file per call**, the BGI rule, so each file's own result is
known. A file that yields zero messages is recorded as such and is not an error.

**Build and install.** `build_patch` writes one `.ypf` holding the changed scripts. `install_patch` copies it into the
game folder as **the lowest free `update1.ypf` … `update9.ypf`** — the engine's own override slots, listed as strings in
`amanee.exe` next to `pac`. Uninstall deletes only a file whose hash still matches what we wrote, the `_is_ours` rule.

**`Project.engine` is never written today.** `create_project` (`projects.py:41`) does not set it, so it always holds the
`kirikiri` default and `_adapter()` would keep returning Kirikiri. `_checked_adapter` (`api/projects.py:124`) already runs
`detect()` on every import, build and install and throws the answer away. This part keeps it: set `engine` at create and
**re-detect on every import**, correcting the row when a game answers differently. The field check's "a game with both
`.xp3` and `.ypf`" step needs that re-detection to be observable.

**`_adapter` must take the project, not just settings.** `patching.py:24` is `_adapter(settings: Settings)` and both
callers construct it from inside a closed session — `build` (`:86`) even reads `project.parser_config` after the `with`
block, which works only because the session does not expire on commit. Changing the signature to
`_adapter(settings, engine: str)` is the smaller change than threading a `Project` through; an **unknown or missing**
engine value falls back to Kirikiri, which is what every existing project row holds.

**The patch filename is hardcoded.** `patching.install` (`:102`) is `patch = ctx.dir / "build" / "patch.xp3"` and raises
"build the patch first" otherwise, so a Yu-ris `build_patch` returning `build/patch.ypf` makes install fail every time.
The build artefact name comes from the adapter, and `frontend/src/pages/PatchPage.test.tsx:68` asserts `patch.xp3`, so it
needs the same treatment.

**Export must not send a `.ybn` down the Kirikiri path.** `collect_exports` (`patching.py:52`) branches on `is_scn(rel)`
and everything else goes to `_region_kinds` (`:69`), which calls `decode_script` and catches only `ParseError`. A `.ybn`
is binary, so `decode_script` raises `NotText` (`ks_parser.py:13`) and the export 500s. `is_scn` becomes an
engine-supplied "this rel is a sidecar script" predicate; BGI needs the same hook, so it goes in the adapter interface
rather than being duplicated twice.

**Entry names use `\`.** YPF names are `ysbin\yst00034.ybn`, but `ExtractedFile.relative_path` is `/`-separated on every
OS (`base.py:22`) and `_stage_bytes` (`adapter.py:409`) joins it with `/` under an `is_relative_to` guard. A backslash
name gives a nested path on Windows and a literal `\` in a filename on POSIX, so tests and the field check disagree.
Normalise on read; the writer turns `/` back into `\` when building an archive.

**Install must reuse its own slot.** Kirikiri's rule (`adapter.py:333`) is: reuse `installed_name` when `_is_ours`, else
take a free one. Taking "the lowest free `updateN.ypf`" without the reuse arm leaves the previous archive behind on every
re-install — untracked, and uninstall removes only the newest. Yu-ris uses the same two-arm rule over `update1..9`, fails
loudly when all nine are taken by files that are not ours, and **checks both the game root and `pac/`** for an existing
slot; the field check decides which one the engine reads.

**The ScriptKey layer sits outside `source/` (when it exists).** `source/` holds exactly what the script file
contained, because `source_sha256` is computed from those bytes (`adapter.py:255`) and drives the stale-export check
and re-import matching. So YPF-level decryption would be applied in memory after reading an entry and reversed when
writing it, never persisted. The layer itself is the future part above, not built here.

The in-place writer mode is **not in this cut**; only the fresh patch archive is built.

**Engine-specific UI text.** The Kirikiri-only copy (dump, `version.dll`, `.xp3`, Text box defaults) must not claim
Yu-ris needs them. Dump and the DLL stay Kirikiri-only and a Yu-ris project shows neither. Three concrete places:
`NewProjectFlow.tsx:118` says "the game's .exe and .xp3 files"; `write_instructions` (`extracting.py:216`) builds its
archive list by constructing a `KirikiriAdapter` directly and would print `none` for a Yu-ris game; and
`frontend/src/types.ts:209` reads `needs_unencrypted_dll`, which Yu-ris returns `False` for. The Get Scripts panel for a
non-Kirikiri project is the same open question BGI has, and the answer is shared, not per-engine.

**Duplicate entry names.** Unlike BGI, a Yu-ris scenario has a numeric name (`yst00034`), so collisions across archives
are unlikely but not impossible. Kirikiri's `_check_unique_basenames` would fail the whole import. Yu-ris follows
Kirikiri's `archive_order` convention: archives in load order, the later one winning a name, with `update1..9` last
because that is where a patch lives.

**cp932 validation needs a home.** Every exported string of a cp932 engine is validated against cp932 and the build
fails naming the offending lines, because VNTextPatch writes `?` for unencodable input and can emit a script it cannot
read back while exiting 0. The check has one home — `patching.validate_cp932`, called once in `patching.build` — but it
is **engine-scoped**: `EngineAdapter.writes_cp932` says whether the engine's scripts are cp932 at all. Yu-ris is True;
Kirikiri is False, because a `.ks` is written as UTF-16 LE with a BOM and a `.scn` string as UTF-8, so `é`, `—` and
emoji are valid in its patch. `build` (`patching.py`) maps only `RuntimeError`/`ValueError`, and `ValueError` means
"nothing to export" (409), so the check raises `UnencodableText` — deliberately neither — with the file and line ids,
and the route's `UnencodableText` handler answers 422 with them. Same code BGI needs; it declares True and gets it.

## What is left to the builder

- File layout under `backend/app/engines/yuris/`, and how much of the `.scn` sidecar code is shared with BGI versus
  duplicated. Prefer extracting the shared sidecar logic over copying it twice. The "is this rel a sidecar script"
  predicate and the cp932 export check both belong in that shared layer.
- Where the version → swap table and directory-entry-size rules live. The in-place writer mode is out of this cut.
- Which archive to extract from when a game has several `.ypf` files: probe each archive's entries for `.ybn` rather
  than trusting the name `data`, and check that `identify`'s header parse stays cheap on a 1.6 GB `cg.ypf` (it reads a
  32-byte header, so it should).
- Export line-break handling, as for BGI: the sampled scripts have no breaks, so whether to wrap at export is a field
  question, and cp932 validation is required either way.
- Test fakes: a synthetic two-entry `.ypf` fixture, built by the writer under test, so tests run off Windows.

## Field check (owner's box)

1. Import `あまねぇ`; the log names the archive read, the 188 scripts, the 80 with messages and the 108 without, and the
   imported line count is 11,189.
2. Translate one scenario's worth of lines and build.
3. Install, launch, and confirm the English shows in-game. This is the one step that proves both the writer and the
   `update1.ypf` override, and it is the first thing to do.
4. Confirm `pac/data.ypf` is unchanged (hash it before and after), and that uninstall leaves no file behind. Re-install a
   second time and confirm it reuses its own slot rather than taking `update2.ypf`.
5. If the game shows Japanese, confirm the override slot works at all by copying the *original* `data.ypf` to
   `update1.ypf`, then fall back to approach C rather than trying more layouts.
6. Re-import the project with its patch still installed, and confirm the patch is not read as game data: the lines
   keep their source text and the archive list does not name `update1.ypf`.
7. A second Yu-ris game, ideally one with a YPF `ScriptKey`, to exercise the encrypted path (a later part).
