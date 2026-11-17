# Hibiki (YaneSDK / CucumberEngine) engine support

**Date:** 2026-11-17
**Status:** draft (spike verified 2026-11-17 on `新妻ＬＯＶＥＬＹ×Ｃ∧ＴＩＯＮ`)
**Test game:** `E:\OFFICELOVE\hibiki works\ALL×CATION\新妻ＬＯＶＥＬＹ×Ｃ∧ＴＩＯＮ` (`bride.exe`, window class `CucumberEngine`, 20 `arc\*.dat`, 449 unique `.ks` scripts, 53,697 `[np]` messages, 201 `@exlink` choices, 92 `[base'reading]` ruby spans)

## Intent and why

Add `hibiki` as a supported engine in Tsumugi so hibiki works visual novels (YaneSDK `DAT/hibiki` archives + `CucumberEngine` `.ks` scripts) can be imported, translated, built into a drop-in `.dat` patch, and installed/uninstalled cleanly without touching the original game archives.

Measured during the 2026-11-17 spike on `bride.exe`:

- Base `.dat` archives (`system.dat`, `bgimage.dat`, `psb.dat`, etc.) carry dummy header sizes/offsets; their real TOCs live as `*.lst` files inside the game `.exe`'s PE `.rsrc` (`ARC/IDI_ARC`), alongside `init.txt`.
- Patch/append `.dat` archives (`add_base.dat`, `add0.dat`, `append01.dat`, `patch_system.dat`) carry their real TOCs inline (`flag = 0xFFFF`, 266-byte records XORed with `0x80`).
- Every entry's first `min(size, key_len)` payload bytes are XORed with a per-title key embedded in the `.exe` (`259` bytes at `.rdata` `0x0064F3B0` / file offset `0x24E3B0` in `bride.exe`).
- `init.txt` declares the exact archive load order (`@addarc` and `@add_patch name="..."` probing `<name>0.dat`..`9.dat`), with later entries overwriting earlier ones in `ArchiveSystem`'s hash map. In `bride.exe`, `@addarc path="append7.dat"` loads last.
- Live test with `append7.dat` overriding `00共通_010401_00.ks` confirmed the engine loads `append7.dat` and renders English text, and that the engine does **not** auto-wrap on spaces (`wraps_text = True` with `[r]` is required).

## Scope and non-goals

- **In scope:** universal PE/archive extraction from any `hibiki` game folder (no hardcoded offsets or external `hibiki_works.dat`), `.ks` story + `@exlink` choice import/export, `[r]` word wrap, CP932 encoding validation, single-archive patch build (`patch.dat`), and safe install/uninstall via `archive_swap.py`.
- **Out of scope:** translating `.csv` UI tables (`system.dat`/`patch_system.dat`), E-mote `.psb` files, or bitmap font PNG regeneration (`fot-...png` in `font.dat`, used only for a few hard-coded confirm prompts while dialogue/choices use bundled `VL-Gothic`/`VL-PGothic` TTFs).

## Approaches considered

1. **Direct in-process adapter + universal `.exe` extraction (chosen):** detect via PE `/ARC/IDI_ARC` in a root `.exe` + `arc/*.dat`, extract `init.txt`, `*.lst`, and the XOR key directly from the `.exe` during `import_scripts`, stage `.ks` + `hibiki-meta.json` in `source/`, and pack only changed `.ks` files into a patch `.dat` installed to the highest-priority slot from `init.txt`.
   - *Pros:* no external tool needed, instant import (~0.2 s), works on other hibiki works titles without hardcoded offsets, leaves `arc/*.dat` untouched when an unused `init.txt` slot (such as `append7.dat`) is free.
   - *Cons:* requires a small pure-Python PE `.rsrc` reader and key finder.
2. **Hardcode `bride.exe` key/offsets and `append7.dat`:** slightly less code, breaks on any other title or version. Rejected by owner.
3. **Separate extraction job (like BGI/Yu-ris/AdvHD):** unnecessary UI step when pure Python reads all 449 scripts in under a second.

## Design

### Detection (`identify`)

`HibikiAdapter.identify(game_path)` checks that `game_path` has at least one `.exe` in the root containing the PE `/ARC/IDI_ARC` resource (verified as a valid `0x80`-XORed header) and at least one `.dat` archive (e.g., under `arc/` or root). Registered in `ADAPTERS` before `AdvhdAdapter`.

### Universal `.exe` & archive layer (`backend/app/engines/hibiki/dat.py`)

- **PE resource reader:** parses COFF/PE sections and `.rsrc` tree to locate `ARC/IDI_ARC` (and any language ID).
- **Key recovery:** scans `.text` for the `xor [reg+reg], cl; inc reg; cmp reg, imm32; jb` loop referencing `.rdata`/`.data` to read `(key_va, key_len)` directly; falls back to matching the `0x80`-padded name tail of a `*.lst` entry inside `IDI_ARC` against `.rdata`/`.data` and verifying that `init.txt` + `*.lst` headers decrypt cleanly.
- **Archive reader & `init.txt` load order:** parses `init.txt` from `IDI_ARC` for `@addarc path="..."` and `@add_patch name="..."` (`0`..`9`), resolving `.lst` TOCs from `IDI_ARC` where present and inline `.dat` headers otherwise. Later archives override earlier `.ks` entries by lowercased filename.
- **Archive writer:** writes `[u16 count ^ 0x8080]` + `266`-byte `0x80`-XORed TOC records (`flag = 0xFFFF`) + payloads with the first `min(size, len(key))` bytes XORed with `key`.

### Script parser and export (`backend/app/engines/hibiki/ks.py`)

- **Decode/encode:** CP932 (`writes_cp932 = True`, `plain_text = False`, `wraps_text = True`).
- **Messages:** contiguous non-comment, non-`@command`, non-`*label` text ending at `[np]` becomes a `message` region (`line_type = "dialogue"` if preceded by `@nm` or `@nm_名前`, else `"narration"`).
  - `@nm t="..."` supplies `speaker_raw` (and `speaker_span` for export replacement). `@nm_名前` marks dialogue with `speaker_raw = None` (runtime protagonist name).
  - Inline `[base'reading]` ruby is rewritten to `base《reading》` on import and `《...》` is stripped on export (`base` kept). Other `[...]` tags (`[r]`, `[一人称]`, `[hint_text_start]`, `[se ...]`, etc.) stay intact for `kirikiri.ks_parser.mask` and `wrap_for_export`.
- **Choices:** `@exlink txt="..."` becomes a `choice` region (`line_type = "choice"`), not `[r]`-wrapped on export (`patching.py` skips wrapping for `choice` lines on sidecar engines).
- **Empty/comment/unparseable:** files with no messages or choices are skipped (`0` lines).

### Import, build, install (`backend/app/engines/hibiki/adapter.py`)

- **Import (`import_scripts`):** reads `.ks` scripts directly from `game_path` (no extraction job; `extractsByJob('hibiki')` is `false` on frontend, `nothing_to_extract` explains that scripts come directly from the archives). Stages decoded/raw `.ks` scripts in `workdir/source` along with `hibiki-meta.json` (key bytes in hex + candidate patch slot from `init.txt`: prefers the last non-existent `@addarc` / `@add_patch` slot after all `.ks`-bearing archives, e.g. `append7.dat`, falling back to replacing the last `.ks`-bearing archive).
- **Build (`build_patch`):** exports only files with translated lines (`collect_exports`), writes `build/patch.dat` + `build/hibiki-build.json` (`slot_rel`, `patch_sha256`, `original_sha256` if replacing an existing file). Refuses with `StaleExport` if any staged `.ks` or metadata changed.
- **Install / Uninstall (`install_patch` / `uninstall_patch`):** uses `app.engines.archive_swap` when replacing an existing archive (`<name>.tsumugi-orig` backup), or writes/tracks a newly added slot archive (`installed_patch_name = slot_rel`, `installed_patch_sha256 = sha256`) and removes it on uninstall only while its SHA-256 matches.

### Integration touchpoints

- Backend: `app/engines/__init__.py` (`ADAPTERS` + `BY_ENGINE`), `app/patching.py` (don't `[r]`-wrap `line_type == "choice"` on sidecars), `app/api/extract.py` (refuse `POST /extract/cxdec` via `nothing_to_extract`).
- Frontend: `ENGINE_LABELS.hibiki = 'Hibiki'` in `frontend/src/components/projects/projectList.ts`.
