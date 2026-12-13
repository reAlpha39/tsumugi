# KrkrPatch install path (for Kirikiri games that reject version.dll)

Date: 2026-12-13. Extends the Kirikiri install/launch path (`engines/kirikiri/adapter.py` `install_patch`/`uninstall_patch`, `app/patching.py`). Only what changes is stated here.

## Why

The bundled `version.dll` (KirikiriTools) installs a patch by patching the game's in-memory `KrkrSign::VerifierImpl` vtable (signature check off) and `tTVPXP3Archive` vtable (read a plain override archive). D.C.5 to 4 Luminous Memories (`dc5t4lm`, a 2026-10-29 Kirikiri Z build, same core 1.2.0.3 as D.C.5 and D.C.5 FL) ships a newer anti-tamper check that detects those in-memory exe changes and aborts at launch with a message box, "malformed exe/dll detected: dc5t4lm.exe". Confirmed 2026-12-13 by DebugView: `version.dll` does identical patching on dc5t4lm and on D.C.5 FL (byte-identical logs), and FL runs while dc5t4lm errors, so the difference is the newer game's check, not the DLL. D.C.5 and D.C.5 FL are unaffected.

Three evasion routes were tested and only one worked:

- **Repack an encrypted patch (no DLL).** Dead. Our pinned `xp3-brute` recovers the Hxv4 key and index for `data.xp3` but extracts no content ("no executable XP3 content filter found"), so there is nothing to repack; `storycraft/xp3-tool` and its `xp3-rs` library write plain containers only and decline VN encryption by design ("It doesn't (and will not) provide proprietary encryption used in many visual novels"). No off-the-shelf tool carries this game's CXDEC/Hxv4 *encoder*, and we cannot re-sign `data.xp3` (its `.sig` is verified and the signing key is unknown).
- **`crskycode/KrkrPatch` (a different loader).** Works. Field-confirmed in game on `dc5t4lm` 2026-12-13: the English patch loads, no "malformed" error. KrkrPatch injects `KrkrPatch.dll` into the game with Detours from a separate `KrkrPatchLoader.exe` (not a proxy DLL), inline-hooks `GetProcAddress` → `V2Link` → `TVPCreateStream`, and redirects file reads to a plain ("No Crypt") patch archive. It does **not** patch the signature verifier or the archive vtable and does **not** bypass CXDEC or the signature — it leaves the originals intact and overrides individual reads with plain files. Its one exe-code hook (`TVPCreateStream`) lands late, after the first plugin loads, past the startup anti-tamper check. That is why the check does not catch it.

The owner wants KrkrPatch as a second install path, for Kirikiri games that fail `version.dll`.

## Goals

- A per-project choice of install mechanism for Kirikiri: the current `version.dll` path (default) or the KrkrPatch loader path. The owner sets it; nothing is auto-detected.
- When KrkrPatch is chosen, Install places the loader, the DLL, a generated `KrkrPatch.json`, and our plain `patch.xp3` into the game folder; Launch runs the game through `KrkrPatchLoader.exe`; Uninstall removes exactly the files we placed.
- KrkrPatch's loader and DLL are bundled tools with a pinned release and recorded hashes, like the other bundled Windows tools.
- The default `version.dll` path is unchanged for every game that uses it.

## Non-goals

- No auto-detection of which games need KrkrPatch, and no automatic fallback from `version.dll` to KrkrPatch. The "malformed" error is a game message box we cannot read programmatically; the owner flips the flag by hand after seeing it.
- No new patch build format. KrkrPatch consumes the plain `build/patch.xp3` we already produce with `Xp3Pack` (a No-Crypt XP3 with the scripts' directory structure); the same archive we install as `unencrypted.xp3` today.
- No change to the `version.dll` path, the override-archive logic, or the signature/CXDEC handling for games that keep using it.
- Not for non-Kirikiri engines. KrkrPatch is a Kirikiri loader only.
- No building KrkrPatch from source if the prebuilt release suffices (the release ships only two files; see "The bundled tool").

## Anti-goals

- Overwriting any game file that is not ours (an official `KrkrPatchLoader.exe`, a pre-existing `patch.xp3`, a `KrkrPatch.json` we did not write).
- Leaving any KrkrPatch file behind after Uninstall, or deleting a file that is not ours.
- Installing KrkrPatch while a `version.dll` install of ours is still present (two mechanisms at once), or the reverse.
- Running the KrkrPatch loader on a game that works with `version.dll` (the loader adds a separate launcher and a second process; `version.dll` is cleaner where it works).

## The bundled tool

- Folder `tools/KrkrPatch/`: `KrkrPatchLoader.exe` and `KrkrPatch.dll` from the prebuilt release, plus `LICENSE-KrkrPatch.txt` (GPL-3.0) and the project's notices.
- Source: <https://github.com/crskycode/KrkrPatch>, release `v1.2` (asset `KrkrPatch_v1.2.zip`, published 2026-02-25), GPL-3.0. The release ships exactly `KrkrPatchLoader.exe` (224,768 bytes) and `KrkrPatch.dll` (391,680 bytes). `tools/README.md` gets a KrkrPatch section like the others: the repo, the release tag, that it is the author's prebuilt asset (not our build), and the SHA-256 of both files.
- **Licensing is the owner's decision.** KrkrPatch is GPL-3.0. Bundling and shipping an unmodified prebuilt binary alongside Tsumugi is distribution of a GPL-3.0 work; the owner decides whether that is acceptable for this repo and what notice it needs. The plan does not land the binary until the owner says so.

### KrkrPatch.json

We write it into the game folder at install. Format (from the project README):

```json
{
  "gameExecutableFile": "<game exe file name>",
  "gameCommandLine": "",
  "logLevel": 0,
  "patchProtocols": ["arc://", "archive://"],
  "patchArchives": ["patch.xp3"],
  "patchNoProtocol": true
}
```

- `gameExecutableFile` is the game exe's own file name (the base name of `project.game_exe`), since the loader sits in the game folder beside it.
- `patchArchives` is `["patch.xp3"]`: the plain archive we place beside it.
- `patchNoProtocol` is `true`. The field-tested config used `true`, and the game's scenes loaded; it overrides any file read whose name matches an entry in `patch.xp3`, and our archive holds only the translated `.scn`, so nothing else is affected.
- `KrkrPatch.dll` and `KrkrPatch.json` must keep those names (the loader hardcodes them); only the loader exe may be renamed, which we do not.

## The choice

- A new project field (Kirikiri only), `install_method`: `version_dll` (default) or `krkrpatch`. Stored on `Project`; `open_db` adds it with the default.
- Settings > Game gets a control for it on a Kirikiri project (hidden on other engines and when the game is not protected / does not need a DLL): "Loader for the patch", with the default "version.dll (built-in)" and "KrkrPatch loader (for games that reject version.dll)", and one line saying when to pick the second: *if the game shows "malformed exe/dll detected" after installing.*
- Changing the method is refused while a patch of ours is installed (the install record names the other method's files). The owner uninstalls, changes the method, then installs again. This keeps Uninstall able to remove exactly what the live method placed.

## Install, uninstall, launch

The adapter's `install_patch` already receives `installed_name`, `installed_sha`, `installed_files` and returns an `InstallResult(name, sha256, dll_installed, files)`. KrkrPatch mode is a branch on the project's `install_method`, threaded in like `needs_unencrypted_dll` is today.

### Install (KrkrPatch mode)

The patch is `build/patch.xp3` (the plain archive; `patch_path` already returns it for Kirikiri). Install, under the project lock as now:

1. Refuse (409, nothing written) if the game folder holds a `version.dll`, `unencrypted.xp3`, `KrkrPatchLoader.exe`, `KrkrPatch.dll`, `KrkrPatch.json` or `patch.xp3` that is **not** ours (not recorded in `installed_files` with a matching hash). An official or user file is never overwritten.
2. Everything is checked before any file is written; a copy that fails rolls back every file this call wrote (as `archive_swap`/the Kirikiri install do today).
3. Place, in the game folder: `KrkrPatchLoader.exe` and `KrkrPatch.dll` from `tools/KrkrPatch/`, the generated `KrkrPatch.json`, and `patch.xp3` copied from `build/patch.xp3`.
4. `installed_patch_name` = `"krkrpatch"` (names no single path, like the AdvHD install). `installed_files` records `{file name: sha256}` for all four placed files. `installed_patch_sha256` = the sha256 of `json.dumps(files, sort_keys=True)` (as AdvHD does). `installed_dll` stays `False` (no `version.dll`).

### Uninstall (KrkrPatch mode)

Remove each of the four files **only if** it is still ours (present and its hash matches `installed_files`). A file a person changed is left and reported. Clear the install record as the other paths do.

### Launch (KrkrPatch mode)

`app/patching.py` `launch` runs `KrkrPatchLoader.exe` (in the game folder) instead of the game exe, because the loader is what injects the DLL and then starts the game itself (`gameExecutableFile` from the JSON). If `locale_emulator_path` is set, it wraps the loader exactly as it wraps the game exe today (`-run <KrkrPatchLoader.exe>`); the loader then starts the game under that locale. The loader must exist (it does after a KrkrPatch install); Launch refuses with a clear message if the method is `krkrpatch` but no loader is installed.

- Open question for the box: confirm Locale Emulator around `KrkrPatchLoader.exe` carries the locale into the game the loader spawns. If it does not, Launch for a KrkrPatch game runs the loader without LE, and the owner sets the game's own locale another way. Settle during the plan with a field check.

## What is unchanged

- The build (`Xp3Pack` → `build/patch.xp3`), the QC, the export, and every `version.dll` game's install/uninstall/launch.
- Re-extraction keeps translations; the install never writes into the game's own archives; the patch is additive.
- The project lock, the "finish the dump first" and "build the patch again: macro policy changed" guards, and the `check_inputs` game-path checks all still run.

## Field check (on the owner's Windows box)

- On `dc5t4lm`: set the loader to KrkrPatch in Settings > Game; Install; Launch; the game runs through `KrkrPatchLoader.exe`, dialogue shows in English, no "malformed exe/dll detected"; the four files are in the game folder and nothing else of the game's changed. Uninstall removes exactly those four and leaves the game stock (hash the game exe and `data.xp3` before and after).
- Switching methods is refused while installed, allowed after Uninstall.
- On a `version.dll` game (`dc5` or `dc5fl`): the default is still version.dll, Install/Launch/Uninstall unchanged, no KrkrPatch control forced on.
- Settings > Game in Light and Dark at 896 and 1440 px, the control present on a Kirikiri game and absent on a non-Kirikiri one.

## Open questions for the owner

1. GPL-3.0: is bundling and shipping the prebuilt KrkrPatch binaries acceptable for this repo, and with what notice? (Blocks landing the binary.)
2. Locale Emulator around the loader (field check above): acceptable, or should KrkrPatch games launch without LE?
3. Should the KrkrPatch control appear on every Kirikiri project, or only on ones currently marked as needing a DLL (`needs_unencrypted_dll`)? The spec assumes the latter (it is the only case where it helps).
