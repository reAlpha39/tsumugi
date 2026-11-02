# BGI/Ethornell as a second engine

**Date:** 2026-11-01
**Status:** design, awaiting approval
**Test game:** `E:\Sharing\ハッピーウィークエンド_Ver101` (Happy Weekend)
**Second test game:** `E:\OFFICELOVE\トリプルペアリング -Triple Pairing-` (Triple Pairing)
Both BGI/Ethornell, `BurikoCompiledScriptVer1.00` scripts.

## Intent and why

Tsumugi handles Kirikiri only: `identify()` looks for `*.xp3`, the importer reads `.ks`/`.scn`, and the patch is an
`.xp3` built by `Xp3Pack.exe`. BGI/Ethornell is the other big Japanese VN engine, and the owner has a BGI game to
translate. Adding it proves the `EngineAdapter` seam works and opens the second-largest engine family.

What already exists and needs no new code:

- **Extraction.** The bundled GARbro console reads `BURIKO ARC20` archives (`-l` lists, `-x` extracts). Verified on both
  test games.
- **Script text.** The bundled VNTextPatch implements BGI: `EthornellScript` registers the `.bgi` extension and
  `extractlocal`/`insertlocal` work on renamed copies. Verified: a scene archive yields 930 messages as
  `{"name": ..., "message": ...}` JSON — the same shape the `.scn` path already consumes. It needs the six-opcode fix
  below before it reads every script.

What does not exist: any writer for `BURIKO ARC20` in the bundled tools (GARbro's BGI support is read-only; the single
`CanWrite` in `ArcFormats.dll` has no BGI counterpart; `Xp3Pack.exe` is Kirikiri-only), and any BGI awareness in
detection, extraction or patching.

## The blocker the second test game found

The bundled VNTextPatch **cannot read every script**, and it fails without saying so. Measured across both games:

| Game | script entries | parsed | no strings (fine) | **crashed** |
|---|---|---|---|---|
| Happy Weekend | 186 | 140 | 33 | **13** |
| Triple Pairing | 145 | 92 | 38 | **15** |

A crash is the message `The given key was not present in the dictionary.` — an opcode missing from
`EthornellV1Disassembler.OperandTemplates`, reached via `ReadOperands(OperandTemplates[opcode])`. It is not a format
variant: both games' scripts share magic and header size. Upstream has not fixed it (v0.0.41 is the latest release;
`master` has an identical opcode table).

### The fix, found and verified

A faithful Python re-implementation of `EthornellV1Disassembler.Disassemble` (including the `_largestCodeAddressOperandEncountered`
end-of-code rule and the five specialized readers, which consume no operands except `0x0003`) was run over every script
in both games. Exactly **six** opcodes are missing, and all six take **no operands**:

| opcode | occurrences |
|---|---|
| `0x462` | 24 |
| `0x463` | 22 |
| `0x464` | 1 |
| `0x468` | 4 |
| `0x469` | 1 |
| `0x4b0` | 2 |

With those six added, **all 331 scripts in both games walk clean** (was 303 of 331). Each file then ends exactly on
the `0x001B`/`0x00F4` break rule, which is what proves the templates are right rather than merely permissive — an
over-long template would overrun into the string pool and an over-short one would desynchronise immediately.

So the fix is a six-line table addition, not a disassembler rewrite:

```csharp
{ 0x0462, "" }, { 0x0463, "" }, { 0x0464, "" }, { 0x0468, "" }, { 0x0469, "" }, { 0x04B0, "" },
```

Three things follow, and they are requirements:

1. **We ship our own VNTextPatch build.** Fork the six lines, build with MSBuild on the owner's box (the same toolchain
   `tools/README.md` already documents for GARbro), and record the source commit, the diff and the SHA-256 in
   `tools/README.md` like every other bundled binary. Bump the bundled version note from v0.0.41.
2. **`extractlocal` is all-or-nothing even with the fix.** One unreadable script makes it abort the batch and write no
   JSON for *any* file — measured: one crash cost 24 of 29 scenes in `data01620.arc`. So scripts are extracted **one
   file per call**, never as a batch. This also rules out using its "Total lines: 0" as the no-strings signal, since a
   batch reports one total for everything.
3. **The import must never silently drop a scene.** Even with the fix, a future game can hit a new opcode. Every script
   VNTextPatch cannot read is counted and named, and the project must not look complete while scenes are missing. The
   no-strings case (33 and 38 scripts above) is legitimate and is not a failure.

## Goals

- A BGI game imports end to end: detect it, extract its story scripts with the bundled tools, parse them into lines
  through the existing pipeline, and translate like any other project.
- Install and uninstall a translated patch by writing loose script files into the game folder, with no new binary and no
  archive writing.
- Keep Kirikiri's behaviour byte-for-byte unchanged.
- Never claim success while dropping a scene: every script VNTextPatch cannot read is counted and named.

## Non-goals

- Writing `BURIKO ARC20` ourselves. **Every** entry in every archive is DSC-compressed — entry offsets are relative to
  the end of the index, and reading at the absolute offset lands on the archive header, which makes it look as though
  the first entry is stored raw. A writer therefore needs the engine's compressor, not just the 128-byte container. Out
  of scope, and the reason the packer fallback (C) exists.
- Replacing the original archives in place. Loose files are the install path; see Approaches.
- BGI's `.gdb` (engine config), `.sud` (save data) and image/audio formats. Only scripts are read.
- Other Ethornell variants (`.bn`, the v0 script format). Detection rejects what it cannot read rather than guessing.
- The "Let an agent extract" path for BGI. Its instructions say `.ks`/`.scn` and `count_scripts`/`_folder_scripts`
  filter on those suffixes, so extensionless BGI scripts fall through all of it. Making it BGI-aware is its own part.

## Anti-goals

- A patch that looks installed but silently does nothing. If loose files are ignored by the engine, install must fail
  loudly in the field check, not report success.
- A build that ships text the engine cannot display. See the Shift-JIS section — this is required, not a nicety.
- Any change to the Kirikiri patch format or install rules.

## Constraints

- Windows only. The only new bundled binary is our own VNTextPatch build (six opcodes added), built on the owner's box
  with the documented MSBuild toolchain.
- Scripts in the test game are extensionless inside the archives (`008_com_01`, `flow`, `main`). `system.arc`,
  `sysprg.arc` and `sysgrp.arc` hold engine/system scripts, not story — the same distinction as dropping `main/*.ks`
  for Kirikiri.
- BGI script strings are Shift-JIS. VNTextPatch does the codec; we never decode `.bgi` bytes ourselves.
- Owner's rules apply: tests first, every subprocess gets an argument list, no per-line human approval.

## Approaches considered

**A. Loose files in the game folder (chosen).** Install copies translated scripts next to the exe under their archive
entry names; uninstall deletes them. Engine override behaviour is documented by three independent sources
(openbgi.net, the Senmomo/Operation Bellflower translation team, and Jair4x/ethornell-tools, which tests exactly this
way with decompressed files). Least code — less than Kirikiri's install path, since there is no archive to build and no
DLL to place. Risk: unproven on this specific game until the field check.

**B. Our own `BURIKO ARC20` writer.** Rejected. The container is the easy half; every entry is DSC-compressed, so this
means the engine's compressor. Also makes archive discovery and precedence our problem.

**C. Bundle a third-party packer** (`msg_tool`, `arc-reader`, `Jair4x/ethornell-tools`). Least code, but puts a GPL-3.0
binary in `tools/` with a build step on the owner's box, to produce an archive we only need if A fails. **Kept as the
fallback.**

Decision: build **A**, keep **C** as the fallback if the field check shows the engine ignores loose files. B stays out
unless C also fails.

## The parts decided

**Detection has to look below the root.** The test game's root holds the exe and three `BURIKO ARC20` archives
(`system.arc`, `sysprg.arc`, `sysgrp.arc`) that are engine/system only; all 64 story archives are in `Archive\`. So
`identify` must find a `BURIKO ARC20` archive in the folder *or a subfolder*, while `game_path` stays the folder the
owner picked — install and launch work from there, which is what loose-file install needs.

**Extraction.** Two rules, both forced by the findings above.

*Which archives.* Because every entry is compressed, the script magic is invisible until an entry is decompressed, so
entries cannot be filtered before extracting — and extracting all 67 archives means 23,853 entries and ~4.0 GB, of
which ~3.9 GB is images and voice. **Size does not separate them**: Happy Weekend's script archives reach 0.46 MB while
Triple Pairing has a 0.46 MB media archive, and Triple Pairing's script archives reach 0.60 MB. The reliable test is
content: GARbro lists an archive without decompressing, and decompressing its **first entry** tells you the kind
(`BurikoCompiledScript` for scripts, `CompressedBG` for images). Probe one entry per archive, extract only the script
archives. Measured: 14 script archives for Happy Weekend, 15 for Triple Pairing, out of 67 and 70 total. Always exclude
`system.arc`, `sysprg.arc` and `sysgrp.arc` by name.

*One file per VNTextPatch call,* because of the all-or-nothing abort. For Happy Weekend that is 186 calls, which is
fine; the plan must still bound the loop and report progress rather than appear hung.

`script_check.check_scripts` rejects extensionless files as "no scripts with a real name"; for a BGI project it instead
verifies by running VNTextPatch `extractlocal` on copies renamed to `.bgi` — the same "does the tool actually read
these" test it already applies to `.scn`, and it must tolerate the no-strings case, which is legitimate.

**Duplicate entry names.** 73 names repeat across archives in the test game (`ak_5557` in both `data03600.arc` and
`data04130.arc`, `emo_01` in `data02550.arc` and `data03100.arc`, different sizes). `_check_unique_basenames` would fail
the whole import. Kirikiri answers this with `archive_order`; BGI needs its own rule, and it must match what the engine
does or the wrong scene text is imported. Archive load order is unverified, so the plan starts with a probe: assume the
higher-numbered archive wins (Kirikiri's later-wins convention), and confirm it in the field check.

**Import and export.** BGI reuses the `.scn` sidecar approach rather than the `.ks` parser: stage each script as
`<entry>.bgi` with its JSON beside it, `insertlocal` back on export. Two differences from `.scn`:

- The speaker is a separate `name` field in the JSON, not an inline tag. It maps onto `speaker_raw`/`speaker_en` exactly
  as a Kirikiri name tag does, so character resolution, `export_speaker` and the speaker-naming pass work unchanged.
- There are no KAG control codes to mask, so `to_kag`/`from_kag` are not used and `source_raw` is the message
  verbatim. **This was too optimistic and the Task 4 review caught it.** The rest of the pipeline still runs
  `tags.mask(line.source_raw, config)` (`translation/chunker.py` `_parses` and `select_lines`, `qc/rules.py`), and the
  Kirikiri parser treats `[` as tag syntax. Measured on this branch: `"a[b"` raises `ParseError: unclosed tag`, so
  `_parses` drops the line and the job logs *"Skipped 1 line whose source no longer parses"* — a misleading message for
  a line that is fine and will never be translated; `"[sic] desu"` becomes a phantom tag the translation is then asked
  to preserve; and `"a\r\nb"` masks to `"ab"`, losing the break. In the two test games no message contains `[`, `]`,
  `%` or `\` (1,315 messages checked), so this does not bite today, but it is a real limit: **BGI lines containing `[`
  will not translate correctly** until the pipeline masks per engine rather than with the Kirikiri parser. Recorded in
  `docs/known-limits.md`; the fix is its own part, not this one.

**Line breaks.** Two things are wrong with reusing the Kirikiri wrap path. `wrap_for_export` joins wrapped lines with
`[r]`, which BGI's `insertlocal` writes literally (it round-trips as the four characters `[r]`), while `\r\n` survives
as a real break. And the sampled scenes contain no breaks at all (no `\n`, no `\r`, no escapes across 930 messages), so
whether the engine wraps by itself is unknown. The plan therefore gives BGI its own join token, and leaves the field
check to decide whether wrapping at export is wanted at all — if the engine wraps, BGI should export unwrapped text and
QC's line-count rule should not apply.

**Shift-JIS is a silent-corruption risk, and the likeliest form of the anti-goal.** Model output is full of em dashes,
ellipses and curly quotes. Verified against cp932: `…` and `“ ”` encode fine, but `–` (en dash), `é` and any emoji
raise `UnicodeEncodeError`. VNTextPatch is worse than an error — on unencodable input it writes `?`, and an emoji
produced a file `extractlocal` could not read at all **while exiting 0**. The build must therefore validate every
exported string against cp932 and fail with the offending lines, rather than ship a patch that is silently wrong or
unreadable.

**Build and install.** `build_patch` produces a folder of translated scripts rather than an archive, and `install_patch`
copies each into the game folder under its entry name. Uninstall removes only files whose hash still matches what we
wrote — the same "never delete someone else's file" rule `_is_ours` enforces for Kirikiri.

**Where the installed list lives.** `Project` has one `installed_patch_name` and one `installed_patch_sha256`; BGI
installs N files and must hash-check each. This needs a new JSON column (`{entry name: sha256}`), picked up by
`open_db`'s add-column path like every other column. `installed_patch_name` then holds a count for the Patch page. A
manifest file under `build/` was rejected: it breaks if the build folder is cleared or the project moves between boxes.

**`Project.engine` is never written today.** `create_project` does not set it, so it always holds the `kirikiri` default
and `_adapter()` would keep returning Kirikiri for a BGI project. Setting it from `detect()` is part of this part, for
new projects and for existing ones.

**Engine-specific UI text.** The Kirikiri-only copy (dump, the DLL, `.xp3`, Text box defaults) must not claim BGI needs
them. Dump and the DLL stay Kirikiri-only and a BGI project shows neither.

## What is left to the builder

- Exact `BgiAdapter` file layout under `backend/app/engines/bgi/`, and whether the `.scn` sidecar code moves to a shared
  module or is duplicated. Prefer extracting the shared sidecar logic over copying it.
- The archive-size threshold for extraction, and how the run reports what it skipped.
- Whether the loose-file install needs a subfolder. If the field check shows the engine does not look in the game root,
  try `Archive\` next before falling back to option C.
- Test fakes: a `fake_garbro` BGI mode and a tiny synthetic `BURIKO ARC20` fixture (two entries) so the tests run off
  Windows. The fixture does not need real DSC data if the fake GARbro decompresses it.

## Field check (owner's box)

1. Import both games; story lines appear, system scripts do not, and the log names the archives probed and the scripts
   VNTextPatch could not read (13 for Happy Weekend, 15 for Triple Pairing, per the measurement above).
2. Translate one scene archive's worth of lines and build.
3. Install, launch the game, confirm the translated text shows in-game.
4. Uninstall, confirm the game is back to Japanese and the folder holds no leftover files.
5. If step 3 shows Japanese, record it and fall back to option C (bundle a packer) rather than trying more install
   layouts.
6. Confirm the scenes that used to crash now translate: `com03`, `com04`, `nasuka_01` (Triple Pairing) and
   `206_hinata_com_06`, `309_koharu_com_09` (Happy Weekend) must appear with text.
