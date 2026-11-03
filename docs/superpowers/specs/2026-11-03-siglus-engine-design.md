# SiglusEngine as a third engine

**Date:** 2026-11-03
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
  - `-c` compiles `.ss` sources back to a `Scene.pck`, with `--no-lzss` to skip scene compression.
- **Key recovery is already solved inside it.** It read the 16-byte key from `暗号.dat` inside each PCK — the same
  bytes an independent Rust tool recovered — and `--angou` additionally accepts a key string, raw key bytes, or a game
  directory. No second recoverer is needed.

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

A scene's text lives in `@T("...")` calls, one per message, in cp932 source:

```
KOE(000100020,001)@T("【サナ】「さむっ…」")R
```

The speaker is the `【name】` prefix inside the string, which is the same shape VNTextPatch already strips for Yu-ris.

## Goals

- A Siglus game imports end to end: detect it, extract its scripts, parse them into `Line` rows, translate like any
  other project.
- Build and install a translated patch **without touching the game's `Scene.pck`**.
- Keep Kirikiri's, BGI's and Yu-ris's behaviour unchanged.

## Non-goals

- Rewriting `siglus-ssu` or reimplementing any part of the format. It is a dependency, not a starting point.
- `.dat`, `.dbs`, `.g00`, `.owp`, `.ovk`, `.omv`, `.gan` — images, audio, movies, config and menu strings. Only scene
  scripts are read and only the script archive is written. (Same line as dropping `main/*.ks` for Kirikiri.)
- The `SiglusEngine.exe` patcher (`-p` altkey/lang/info/loc). Out of scope until a game needs it.
- The "Let an agent extract" path and Dump by playing. Siglus reads its archive at import, like BGI and Yu-ris.

## Anti-goals

- **A patch that replaces or edits the game's `Scene.pck`.** The install path is a separate file; originals stay
  byte-for-byte intact so uninstall is a file delete.
- **Two key recoverers.** `siglus-ssu` recovers the key itself. A second implementation can only disagree with it, and
  a wrong key fails silently as garbage text rather than as an error. The Rust tool stays uncommitted.
- **Shipping text cp932 cannot encode.** Scene sources are cp932. Model output contains em dashes, ellipses and curly
  quotes, and BGI's measurements showed cp932-accepted is not the same set as what survives a round trip. A Siglus
  export must validate before writing, and refuse the build with the offending lines named — the rule BGI already
  applies through `UnencodableText`.
- **A build that silently produces an unloadable archive.** The compile step must be followed by a verification that
  the archive it wrote parses, and the build must fail loudly if it does not.

## Constraints

- Windows only, as the rest of the app.
- **`siglus-ssu` is a Python dependency, not a bundled binary.** Installed from source into the venv, built locally
  (native wheel `cp314`), pinned as `siglus-ssu==0.5.8` in `backend/requirements.txt`. Source clone lives at
  `D:\Code\oss\SiglusSceneScriptUtility` (commit `198dbdb`, tag `v0.5.8`).
- Owner's rules apply: tests first, every subprocess gets an argument list, no per-line human approval.
- Every `siglus-ssu` call is a subprocess with an argument list, and must be tracked by the job's process owner so
  Stop kills it (`app/core/proc.py`).

## Approaches considered

**A. Shell out to `siglus-ssu` for extract and compile; own only the `.ss` text parsing and the patch layout.**
Verified working on both games before this spec was written. The heavy format work is already done and round-trips
exactly; what remains is Tsumugi-shaped: mapping `@T("...")` strings onto `Line` rows and back, a cp932 check, and an
install that adds a file rather than replacing one. Costs one Python dependency and a `.ss` source parser we must get
right in both directions.

**B. Vendor the package's internals and call its Python API directly** instead of subprocessing the CLI. Removes
process-spawn overhead and the parsing of CLI output. Rejected: it binds us to private function names in a 0.5.8
package whose API is not documented as stable, and it loses the clean failure boundary a subprocess gives us. The CLI
is the documented surface.

**C. Write the format ourselves**, as Yu-ris did, using `ScePacker`/`SceUnPacker` as the reference. Rejected: those
tools apply only the two fixed XOR tables and never the per-game key, so they are the wrong model, and the work is
already done and verified by a tool with a cleaner license than anything else found.

**Decision: A.** B trades a documented boundary for an undocumented one, and C re-does solved work worse.

## The parts decided

**Detection.** `identify` returns true for a folder holding a `Scene.pck` whose first `u32` is `92` **and** a
`SiglusEngine.exe` (or `SiglusEngine.exe.org`), at the root or in a subfolder. Both test games put it under
`StartData\GameData\`; `game_path` stays the folder the owner picked. Registry order goes **after** the existing three:
a folder holding both a `.xp3` and a `Scene.pck` keeps resolving as Kirikiri, and the field check confirms which engine
the game actually is.

**Extract.** One `siglus-ssu -x <pck> <outdir>` call per import. Its output folder is timestamped
(`output_YYYYMMDD_HHMMSS_nnnnnnnnn`), so the adapter passes an explicit output directory and reads what lands there
rather than guessing the name. The import keeps only `.ss` files; `.dat`, `.inc`, `Gameexe.ini` and `暗号.dat` are
left alone. A scene whose `.ss` is absent is reported in `unreadable`, never dropped silently — the same contract BGI
uses.

**Parsing a `.ss`.** A message is the string argument of a `@T("...")` call. The `【name】` prefix, when present,
becomes `speaker_raw` and is stripped from `source_raw`; without it the line is narration. This mirrors the Yu-ris
`name` field mapping exactly, so character resolution, `export_speaker` and the speaker-naming pass work unchanged.
`to_kag`/`from_kag` are not used: Siglus has no KAG codes, and the text is stored verbatim.

Two parsing hazards to handle explicitly, both because the source is real compiled-then-decompiled text rather than a
clean export:
- A `@T(` string may hold escaped quotes and parentheses. The parser must consume the string literal properly rather
  than searching for the next `"` or `)`.
- The same string may legitimately appear twice in a scene (the decompiler does not deduplicate). Ordinals, not
  content, identify a message.

**Export.** For each translated message, replace that `@T("...")` argument in the `.ss` source, preserving everything
else byte-for-byte, then run `siglus-ssu -c` over the folder of edited sources. The cp932 check runs on the wrapped
text **before** anything is written and raises `UnencodableText` naming up to 20 lines, as BGI's does.

**Build.** The patch is a compiled `Scene.pck` holding only the changed scenes. `siglus-ssu -c --no-lzss` skips scene
compression, so we never implement a compressor — the same escape hatch Yu-ris used for its trailer. The build then
verifies its own output with `siglus-ssu -a` and fails if the archive does not parse or its scene count is wrong.

**Install.** A separate file beside the game's `Scene.pck`. The exact name is **not decided here** and is the field
check's first question: the engine must be shown to prefer our file over `Scene.pck` before anything ships. Candidates,
in the order the field check tries them: `Scene.pck` replaced with the original kept as a backup, a same-named file in a
higher-priority folder, and an engine-level update archive if one exists. Whatever wins, `Project.installed_files`
records a hash per installed file so uninstall deletes only what is still ours, and the game's own `Scene.pck` is
either untouched or restored from its recorded hash.

**Engine plumbing.** `Project.engine` gains `siglus`. The adapter interface already carries `is_sidecar`,
`patch_filename`, `writes_cp932` and `unreadable`; Siglus uses `is_sidecar` for `.ss`, returns `True` from
`writes_cp932`, and answers `extraction_refusal` with the same "this engine reads its archives at import" message Yu-ris
uses.

## What is left to the builder

- Whether a message ever spans several `@T` calls, or a scene's text appears in a command other than `@T`/`@T_GF`.
  Measured on Sana-chan: neither, over 14,756 calls — but anemoi's 104 scenes have not been checked the same way.
- Whether `.ss` holds player-visible text outside the text commands — choice labels, chapter titles — and whether those
  belong in the line set. `@EC` and `@emote_TL*` take strings but are asset names and stay out.
- Which install filename the engine actually accepts (above).
- Whether a game whose sources were **not** embedded (`original_sources: 0`) needs `-x --decompile` rather than a plain
  `-x`, and whether a decompiled-then-recompiled scene is still `PAYLOAD_SAME`. Neither test game exercises this.

## Field check (owner's box)

1. Import `E:\vmware\ttt\Kami-machi Sana-chan\setupdata\gamedata`: detection names Siglus, scenes import with text,
   speakers resolve from `【name】`, nothing reported unreadable.
2. Same for `E:\OFFICELOVE\anemoi 体験版\StartData\GameData`.
3. Translate one scene, build, install, launch, confirm the English shows in game. **If it does not, the install
   filename is wrong** — try the next candidate before concluding the format is broken.
4. Confirm the game's original `Scene.pck` is unchanged (hash) and uninstall restores the game to Japanese with no
   leftovers.
5. Stop during an import and during a build: the `siglus-ssu` process must die.
6. A build holding an em dash or a curly quote fails with its lines named, rather than shipping a corrupted archive.

## Against the v1 spec

Its section 1.2 lists "Engines other than Kirikiri" as a v1 non-goal. That line is already stale from BGI and Yu-ris;
this part's spec is the amendment, and the v1 spec stays as the dated record.
