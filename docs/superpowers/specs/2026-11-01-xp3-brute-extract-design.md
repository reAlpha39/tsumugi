# X5: xp3-brute as a bundled extract tool, and blank-line messages

Date: 2026-11-01. Extends X4 (`2026-10-31-bundled-extract-chain-design.md`). Only what changes is stated here.

## Why

Real Eroge Situation! (project `rearo`, OFFICE LOVE, 2017, Kirikiri 2) defeats both bundled tools: GARbro says `data.xp3: unknown format` and Cxdec_Tools panics with `salt pointer pattern not found` (not Hxv4). The API extract agent then spent its whole 30 minutes (job 7, 2026-10-31) writing its own XP3 reader and never decrypted a file.

A spike on the owner's Windows box (2026-11-01) ran xp3-brute (already built at `D:\Code\oss\xp3-brute`, commit `c82cb14302138125640478556723705aa720007b`) on a copy of the game's exe, `plugin\` folder and archives:

- The game decrypts through a plugin, `plugin\reaero.tpm`, not the exe. xp3-brute emulates each module's XP3 filter callback and keeps the one whose output matches the entries' Adler-32: the first hypothesis passed (`adlr=32/32`).
- `patch.xp3`: 7 of 7 entries in a few seconds. `data.xp3` (1.4 GB): 2,686 of 2,686 entries in 253 s, 1,420 MB out, 248 `.ks` among them. Files keep their real names (the index is not hashed).
- The `.ks` files are UTF-16 (246 of 248), and `decode_script` reads them.

On D.C.5 FL (Hxv4, 2026-10-29) xp3-brute found the key but its name bootstrap named no scene in 20 minutes, so it goes after Cxdec_Tools, not before.

The import has a second problem. 242 of the 248 rearo scripts have no `[p]`, `[l]`, `[cm]` or `[er]`: a blank line ends each message, and a speaker line `【忍】` sits above its text. The parser closes a message only on a boundary tag, so the sample scene `k01_22b_h(彩愛4).ks` (855 lines) parsed into 4 regions of about 3,000 characters each. With a boundary at each blank line (tried by inserting `[p]` there), all 248 scripts parse with no error into 26,993 messages, none over 300 characters, with speakers resolved (忍 6,847, 環奈 3,010, 彩愛 2,922, ... and 7,909 narration).

## Goals

- xp3-brute is a bundled tool, built from a pinned commit with a recorded hash, like GARbro.
- Extract with bundled tools tries it after the Cxdec_Tools attempts, on `data*.xp3`.
- Both agent instruction texts list it, say when to use it, and the "When to stop early" rule counts it.
- A project can say "a blank line ends a message", and rearo's scenes import as one line per message.

## Non-goals

- No GPU path. The spike ran on the CPU kernel (`gpu_*_jobs=0`).
- No xp3-brute `pack`, asset conversion (`--tjs`, `--tlg`, `--psb`, `--pbd`, `--amv` stay at their defaults, which convert nothing) or name dictionary.
- No change to GARbro, Cxdec_Tools or the order between them.
- No new parser for `@name voice=` commands: the `【name】` speaker pattern already names the speaker.

## Anti-goals

- A write to the game folder. xp3-brute reads a copy, as Cxdec_Tools does.
- An xp3-brute run on an Hxv4 game that sits in the 20-minute name bootstrap.
- A project that imported fine before this part changing how its lines split.

## The bundled xp3-brute

- Folder `tools/xp3-brute/`: `xp3brute.exe` (one file, 26.8 MB, no DLLs beside it) and `LICENSE-xp3-brute.txt`.
- Source: <https://github.com/xmoezzz/xp3-brute>, commit `c82cb14302138125640478556723705aa720007b` (2026-10-09). Built on the owner's box with `cargo build --release`, libclang and CMake from a local venv, under VS 2022's `vcvars64`; the exact steps go in `tools/README.md` with the SHA-256, like GARbro's section.
- Licence: xp3-brute is MIT (`Cargo.toml`). The exe links unicorn (GPL-2.0) statically. `tools/README.md` says so and names both source repositories; for the owner's private use nothing more is owed, and sharing the bundled exe means offering that source.
- Usage the app relies on: `xp3brute.exe unpack <archive> <out-dir> --exe <game.exe> --filter-exe <folder> --no-hx-name-bootstrap --no-progress`. The last summary line reads `summary total=N solved=S unresolved=U ...`; exit 0 on success.

## The button

### Where it sits

Order (X4's, with one step added):

1. GARbro on `data*.xp3`.
2. Cxdec_Tools `recover`, then `dump`, on `data*.xp3`; then on each other hidden-name archive, smallest first.
3. **New: xp3-brute on `data*.xp3`**, one archive at a time in load order, after every Cxdec_Tools attempt has failed.

Then the existing final failure.

### What it copies

Into `cxdec-work\in` (removed and made fresh for this attempt):

- the game exe;
- every `*.dll` and `*.tpm` at the top of the game folder and directly in `plugin\` (not deeper), keeping `plugin\` as a folder;
- the `data*.xp3` archives.

Copy real files only, as X2 does; a link in the source is skipped. The disk check uses X4's `SPACE_FACTOR` on the archives plus the copied modules. *My call:* no other folder is copied: the filter lives in a module, and the spike needed only these.

### What it runs

For each `data*.xp3`, in load order: `unpack in\<archive> out\<archive name> --exe in\<exe> --filter-exe in --no-hx-name-bootstrap --no-progress`, working folder `cxdec-work`.

- A non-zero exit, or a summary with `solved=0`, fails the attempt with the last log lines.
- `unresolved` above 0 is logged (`xp3-brute left N of M entries unresolved in data.xp3`) but does not fail the attempt; the script check decides.
- *My call:* the call's own timeout is the time left before the job deadline, not X4's 600 s per call: `data.xp3` took 253 s on rearo, and a larger game can pass 600. Stop and the deadline kill it through the Job Object as for every tool.

Then the X4 selection (`.scn` over `.ks`, the later archive wins a name) runs on `out\`, and the X4 script check decides. A file with no extension is not a script, so an Hxv4 game that reaches this step (names left hashed by `--no-hx-name-bootstrap`) fails the check instead of waiting on the bootstrap.

### What the log says

- `Trying xp3-brute on data.xp3, data2.xp3`
- per archive: `xp3-brute solved 2686 of 2686 entries in data.xp3`
- the X4 lines for the check and what was taken.

## Agent instructions

- Bundled tools: a line for `xp3-brute\xp3brute.exe` with the `unpack` call above, the copy rule (exe, top-level and `plugin\` modules, one archive), and that it emulates the game's own decryption module.
- Start here: step 2b, after Cxdec_Tools: "If GARbro and Cxdec_Tools both fail, run xp3-brute on a copy."
- Known tools: the bundled row.
- When to stop early: the list gains "xp3-brute solves nothing or its files fail the check".
- `API_TOOLS` names `run(program=<xp3brute>, ...)`.

## Blank-line messages

### The setting

`ParserConfig` gains `blank_line_ends_message: bool`, default `False`. When `True`, an empty line (two newline tokens with only whitespace text between them) closes the current message as a boundary tag does. Boundary tags still close messages too, so the 6 rearo scripts that use `[p]` keep working.

Settings › Text box already edits `parser_config` as JSON, so the key is set there; no new control. It joins `REGION_SETTINGS` in `TextBoxPage.tsx` (words: "blank-line messages"), so changing it shows the existing "Re-import needed" note like the other region-shaping keys.

### When it turns on by itself

*My call, agent-centric:* on the first import into a project (it has no lines yet) whose `parser_config` has no `blank_line_ends_message` key, the app counts the `.ks` files that hold text. If at least 10 do and fewer than 1 in 10 of them contain a boundary tag, it parses with `blank_line_ends_message: true` and saves that to the project with the import. The import's answer carries `parser_note: "Most scripts have no [p], [cm] or [er]: a blank line ends a message (Settings › Text box)"`, and an import run by a job (the extract button, the agent) logs it as an `info` event. Otherwise it saves `false` and says nothing. The count reads the decoded text of each `.ks` before parsing; a scrambled `.ks` counts after descrambling, as the import already descrambles it. Either way the key now exists, so the decision is made once and the owner's later change stands. A project that already has lines and no key is parsed as before (`false`) and gets nothing saved, so no existing project changes how its lines split. D.C.5 and other `.scn` projects never reach this (no `.ks` holds their text).

### What a region is under it

The rest of `_parse` is unchanged: the speaker pattern matches the first text of the region (`【忍】`), `_BODY_GAP` skips the line break after it, and the body is the text lines up to the blank line, inner line breaks kept. Export splices the translation over that span, as now.

## Field check (rearo)

1. Settings › Game: the game exe is `reaero.exe`. Extract with bundled tools: GARbro fails, Cxdec_Tools fails (not Hxv4), xp3-brute solves `data.xp3`, the check passes, 248 `.ks` taken, the import says the blank-line setting turned on.
2. Scripts: `k01_22b_h(彩愛4).ks` shows one line per message, `【彩愛】` as the speaker, and a narration line with two text rows kept as one line.
3. Stop during the xp3-brute step ends the job `cancelled` and removes `cxdec-work`; the game folder is unchanged.
4. dc5fl: Cxdec_Tools still passes first; xp3-brute never runs.
5. Let an agent extract (API) on rearo reaches xp3-brute from the instructions.
