# Hibiki (YaneSDK / CucumberEngine) Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add full `hibiki` engine support (universal `.exe` key/`IDI_ARC` extraction, `.ks` import, `[r]`-wrapped CP932 export, patch `.dat` build, and safe install/uninstall).

**Architecture:** A self-contained `backend/app/engines/hibiki/` package (`dat.py` for PE resource/key recovery + `.dat` read/write, `ks.py` for CP932 `.ks` parsing/ruby/speaker/choice rewriting, `adapter.py` implementing `EngineAdapter`), wired into `app/engines/__init__.py`, `app/patching.py`, `app/api/extract.py`, and `frontend/src/components/projects/projectList.ts`. No external tools or extraction jobs are needed: `import_scripts` reads directly from `game_path` in-process.

**Tech Stack:** Python 3.12+ (`struct`, `re`, `hashlib`, `pathlib`, `json`), React/TypeScript (`ENGINE_LABELS`), `pytest`, `vitest`.

**Spec:** `docs/superpowers/specs/2026-11-17-hibiki-engine-design.md`

## Global Constraints

- Engine name is `"hibiki"` everywhere (`EngineAdapter.engine_name()`, `BY_ENGINE`, `Project.engine`).
- `HibikiAdapter` must appear before `AdvhdAdapter` in `app.engines.ADAPTERS` (`AdvhdAdapter` must remain last).
- `HibikiAdapter` declares `writes_cp932 = True`, `plain_text = False`, `wraps_text = True`, `nothing_to_extract = "..."`, `is_sidecar(rel) -> True`, `patch_filename() -> "patch.dat"`.
- No hardcoded key offsets or external `hibiki_works.dat`: key bytes, `init.txt`, and base `*.lst` TOCs are read from the game `.exe`'s PE `.rsrc` (`ARC/IDI_ARC`) and `.text`/`.rdata`.
- Install never silently overwrites modified/foreign game files (`archive_swap.py` rules for existing archives, SHA-256 tracking for newly created patch slots).
- Every rule/branch has a passing and failing test (TDD: RED → GREEN → refactor).

## Review Focus

1. **Non-hibiki `.exe` or malformed PE / `.dat` files during `identify()`:** `identify(game_path)` must return `False` cleanly (never raise `struct.error` / `UnicodeDecodeError` / `OSError`) when pointed at an arbitrary `.exe`, a corrupted PE, or a folder with unrelated `.dat` files.
2. **Base `.lst` vs inline `.dat` TOCs and load-order overrides:** Base archives (`system.dat`, etc.) have dummy inline sizes/offsets and must use `<stem>.lst` from `IDI_ARC`, while patch/append archives (`add_base.dat`, `add0.dat`, `append01.dat`) use inline `0x80`-XORed headers, and later `init.txt` entries override earlier `.ks` entries case-insensitively.
3. **`@exlink` choice lines must not be `[r]`-wrapped on export:** Sidecar engines with `wraps_text = True` and `plain_text = False` must undo `[[` on `line_type == "choice"` without inserting `[r]` breaks in `collect_exports`.
4. **Ruby `[base'reading]` vs inline tags `[r]` / `[一人称]` / `[hint_text_start]`:** Import rewrites `[base'reading]` to `base《reading》` (leaving `[r]` and other `[...]` tags intact for `kirikiri.ks_parser.mask`), and export strips `《...》` while preserving `[Tn]` / `[r]` / `[一人称]` tags and updating `@nm t="..."` speaker names.
5. **Install/uninstall conflict safety:** Installing to an existing slot uses `archive_swap.py` (`<name>.tsumugi-orig`), installing to a new slot (`append7.dat`) refuses if an untracked file already exists there, and uninstalling refuses if the installed file's SHA-256 was altered by the user/game update.

---

### Task 1: PE `IDI_ARC` reader, key recovery, `init.txt` load order, and `DAT/hibiki` archive codec

**Files:**
- Create: `backend/app/engines/hibiki/__init__.py`
- Create: `backend/app/engines/hibiki/dat.py`
- Create: `backend/tests/engines/hibiki/__init__.py`
- Create: `backend/tests/engines/hibiki/helpers.py`
- Create: `backend/tests/engines/hibiki/test_dat.py`

**Interface (`backend/app/engines/hibiki/dat.py`):**
- `class HibikiFormatError(ValueError): ...`
- `@dataclass(frozen=True) class DatEntry: name: str; flags: int; size: int; offset: int`
- `@dataclass(frozen=True) class ExeBundle: exe_path: Path; key: bytes; init_text: str | None; lsts: dict[str, list[DatEntry]]`
- `def parse_toc(raw: bytes) -> list[DatEntry]: ...` — parses `u16 count ^ 0x8080` + `count * 266`-byte `0x80`-XORed records (`256B` CP932 NUL-padded name, `u16 flags`, `u32 size`, `u32 offset`); validates count and record bounds (`HibikiFormatError`).
- `def xor_payload(data: bytes, key: bytes) -> bytes: ...` — XORs `min(len(data), len(key))` leading bytes with `key`.
- `def build_dat(entries: list[tuple[str, bytes]], key: bytes) -> bytes: ...` — writes `u16 count ^ 0x8080`, `0x80`-XORed 266-byte records (`flags=0xFFFF`), and `xor_payload`-encrypted payloads.
- `def extract_rsrc_idi_arc(exe_bytes: bytes) -> bytes | None: ...` — parses PE COFF sections + `.rsrc` directory tree looking for `ARC` -> `IDI_ARC` (any language); returns `None` on non-PE or missing resource.
- `def recover_key(exe_bytes: bytes, idi_arc: bytes) -> bytes: ...` — locates the payload XOR key in `exe_bytes` via:
  1. Scanning `.text` for the XOR loop (`mov cl, [reg + disp32]; xor [reg2 + reg], cl; inc reg; cmp reg, imm32; jb`) and reading `key` from `key_va` for `key_len` bytes, verifying it decrypts `IDI_ARC` entries cleanly.
  2. Fallback: using the `0x80`-padded name tail (`bytes 64..258` of a `*.lst` entry inside `IDI_ARC`, which decrypt to `b"\x80" * ...` after XOR with `key`) to find the key in `.rdata`/`.data` and determine its exact length up to the unencrypted `0x80` boundary in entry 1 (or verified against `*.lst` / `init.txt`). Raises `HibikiFormatError` if unrecoverable.
- `def read_exe_bundle(exe_path: Path) -> ExeBundle: ...` — extracts `IDI_ARC`, recovers `key`, parses `IDI_ARC` entries, decrypts `init.txt` and every `*.lst`.
- `def resolve_archives(game_path: Path, init_text: str | None) -> list[Path]: ...` — parses `@addarc path="..."` and `@add_patch name="..."` (`0`..`9`) from `init_text` (ignoring `;` and `//` comments); fallback if `init_text` is `None`: `sorted(arc/*.dat) + sorted(root/*.dat)`. Returns existing `Path`s in load order.
- `def choose_patch_slot(game_path: Path, init_text: str | None, ks_archives: list[Path]) -> str: ...` — picks the relative POSIX path inside `game_path` for the patch archive: scans `init_text` directives in reverse after the last archive in `ks_archives` for a non-existent `@addarc` target (e.g., `append7.dat`) or first unused `@add_patch` slot (`0`..`9`) after existing ones; falls back to the last archive in `ks_archives` (relative to `game_path`).
- `def read_archive_scripts(game_path: Path, bundle: ExeBundle) -> tuple[list[tuple[str, bytes, Path]], list[Path]]: ...` — loads `.ks` entries across `resolve_archives(game_path, bundle.init_text)` (using `bundle.lsts[stem]` when present, else `parse_toc` on the `.dat`), returning `(winning [(name, decrypted_bytes, source_arc_path)], ks_archives)`.

- [ ] **Step 1: Write failing tests in `backend/tests/engines/hibiki/test_dat.py`** covering:
  - `build_dat` + `parse_toc` + `xor_payload` round-trip (empty archive, 1 entry, entry shorter than key, entry longer than key, CP932 Japanese filename, filename >= 256 bytes rejected).
  - `parse_toc` rejects truncated/corrupt buffers with `HibikiFormatError`.
  - Synthetic minimal PE builder in `helpers.py` (with `.text` XOR loop + `.rdata` key + `.rsrc` `/ARC/IDI_ARC/1041` holding `init.txt` and `system.lst`) tested against `extract_rsrc_idi_arc`, `recover_key` (both Method A `.text` loop AND Method B `.lst` fallback when `.text` has no pattern!), and `read_exe_bundle`.
  - `extract_rsrc_idi_arc` returns `None` on non-PE / corrupt bytes / PE without `IDI_ARC`.
  - `resolve_archives` + `read_archive_scripts` respects `init.txt` order (`add_base.dat` < `add0.dat` < `append01.dat`, `system.dat` using `system.lst` even with dummy inline header) and later `.ks` overrides earlier `.ks` case-insensitively.
  - `choose_patch_slot` picks `append7.dat` when unused, skips `append7.dat` if it already exists on disk (picks `append0.dat` or next unused slot), and falls back to last `ks_archive` when all slots exist.
- [ ] **Step 2: Run `cd backend && .venv/Scripts/python.exe -m pytest tests/engines/hibiki/test_dat.py` and confirm failure (module missing).**
- [ ] **Step 3: Implement `backend/app/engines/hibiki/__init__.py` and `backend/app/engines/hibiki/dat.py`.**
- [ ] **Step 4: Run `test_dat.py` and verify all tests pass.**
- [ ] **Step 5: Commit (`feat: add hibiki PE/archive reader and writer`).**

---

### Task 2: Hibiki CP932 `.ks` parser, ruby hints, speakers, choices, and export writer

**Files:**
- Create: `backend/app/engines/hibiki/ks.py`
- Create: `backend/tests/engines/hibiki/test_ks.py`

**Interface (`backend/app/engines/hibiki/ks.py`):**
- `@dataclass(frozen=True) class HibikiRegion`: `ordinal: int`, `line_type: Literal["dialogue", "narration", "choice"]`, `start: int`, `end: int`, `raw: str`, `speaker_raw: str | None`, `speaker_span: tuple[int, int] | None` (inside `text`, without quotes), `body_raw: str` (with `[base'reading]` converted to `base《reading》` for messages/choices, `[r]\r\n` / `[r]\n` normalized to `[r]` so `kirikiri.ks_parser.mask` collapses `[r]` cleanly).
  - Wait: check `source_hash`: `hashlib.sha1(raw.encode("utf-8")).hexdigest()` on the original `raw` slice (`text[start:end]`), so changing translations or wrapping never shifts source hashes!
- `def parse_ks(text: str) -> list[HibikiRegion]: ...`
  - Skips blank lines, `;...`, `//...`, `*label...`.
  - Tracks pending speaker on `@nm` (`t="..."` or `t='...'` or `t=bare` -> `speaker_raw` + `speaker_span`, `pending_dialogue = True`) and `@nm_名前` (`speaker_raw = None`, `pending_dialogue = True`). Resets pending speaker on label/jump/message end (`[np]`).
  - On `@exlink ... txt="..."`: emits a `choice` region (`line_type = "choice"`, `start..end` = value span inside quotes, `speaker_raw = None`, `body_raw = ruby_to_plain(raw)`).
  - Accumulates contiguous text lines until `[np]` (including `[np]` in `raw` or ending just before `[np]`? Ending `start..end` at the body before `[np]` keeps `[np]` intact in the script!). Wait: if text ends at `[np]` on the last line, `start..end` covers from start of first text line up to `[np]` (so export replaces `text[start:end]` with `body` and keeps `[np]` right after it!).
  - Rewrites `[base'reading]` -> `base《reading》` via `to_plain_ruby()` (only for `[base'reading]` where neither side contains `[`/`]`/`《`/`》`).
- `def rewrite_ks(text: str, messages: list[ExportMessage], rel: str) -> str: ...`
  - Re-parses `text` with `parse_ks(text)`.
  - Verifies every `ExportMessage` ordinal exists and `region.source_hash == msg.source_hash`, raising `StaleExport(rel)` on mismatch.
  - Splices edits in reverse offset order:
    - Strips any leftover `《[^》]*》` from `msg.body`.
    - For `message` regions: splices `clean_body` over `region.start..region.end`. If `msg.speaker` is non-empty and `region.speaker_span is not None`, also splices `msg.speaker` into `region.speaker_span` (safe-checking for `"` inside `msg.speaker` or quoting if needed).
    - For `choice` regions: splices `clean_body` over `region.start..region.end` (escaping `"` if needed).

- [ ] **Step 1: Write failing tests in `backend/tests/engines/hibiki/test_ks.py`** covering:
  - Dialogue with `@nm t="愛子" s=aik_0122` (`speaker_raw == "愛子"`, `line_type == "dialogue"`), `@nm_名前` (`speaker_raw is None`, `line_type == "dialogue"`), and narration (`speaker_raw is None`, `line_type == "narration"`).
  - Multi-line messages joined by `[r]\r\n`, `[base'reading]` converted to `base《reading》` on import and `《reading》` stripped on export, while `[一人称]`, `[hint_text_start]`, `[se ...]` remain intact and survive `kirikiri.ks_parser.mask` + `unmask`.
  - `@exlink txt="何か買って行く" target="*branch_select1_1"` extracted as `line_type == "choice"`, rewritten without `[r]` wrapping.
  - `;` / `//` comments (even holding `《》`) and `*labels` ignored.
  - `rewrite_ks` updates `@nm t="..."` speaker when `msg.speaker` is set, preserves Japanese speaker when `msg.speaker` is `None`, leaves untranslated ordinals untouched, and raises `StaleExport` on hash mismatch or missing ordinal.
  - Empty / comment-only `.ks` returns `[]`.
- [ ] **Step 2: Run `pytest tests/engines/hibiki/test_ks.py` and confirm failure.**
- [ ] **Step 3: Implement `backend/app/engines/hibiki/ks.py`.**
- [ ] **Step 4: Run `test_ks.py` and verify all tests pass.**
- [ ] **Step 5: Commit (`feat: add hibiki .ks parser and exporter`).**

---

### Task 3: `HibikiAdapter` (detect, import, export, build, install, uninstall)

**Files:**
- Create: `backend/app/engines/hibiki/adapter.py`
- Create: `backend/tests/engines/hibiki/test_adapter.py`

**Interface (`backend/app/engines/hibiki/adapter.py`):**
- `NOTHING_TO_EXTRACT = "Dump by playing and Let an agent extract are Kirikiri's; a hibiki game's scripts are read directly from its archives"`
- `META_FILE = "hibiki-meta.json"` (stored in `workdir/source/` on import: `{"key": "<hex>", "slot_rel": "<posix rel>", "replaces_existing": <bool>, "original_sha256": "<hex|null>"}`).
- `BUILD_MANIFEST = "hibiki-build.json"` (stored in `out_dir/` beside `patch.dat`: `{"slot_rel": ..., "patch_sha256": ..., "replaces_existing": ..., "original_sha256": ...}`).
- `HibikiAdapter(EngineAdapter)`:
  - `engine_name() -> "hibiki"`, `writes_cp932() -> True`, `plain_text() -> False`, `wraps_text() -> True`, `nothing_to_extract() -> NOTHING_TO_EXTRACT`, `is_sidecar(rel) -> True`, `patch_filename() -> "patch.dat"`.
  - `identify(game_path)`: checks `game_path` has a root `.exe` with `/ARC/IDI_ARC` (`extract_rsrc_idi_arc` returns non-None) and at least one `.dat` file in `game_path` or `game_path / "arc"`. Returns `False` on `OSError` or non-hibiki folders.
  - `import_scripts(...)`:
    - Reads bundle from the `.exe` (`game_exe` if provided, else first root `.exe` carrying `IDI_ARC`). Raises `ImportFailed("", 0, ...)` on failure.
    - Reads `.ks` scripts via `read_archive_scripts` (when a patch is already installed and replaced an existing archive, prefers `<target>.tsumugi-orig` via a small helper or `backup_of` if `replaces_existing`).
    - Stages each `.ks` into `workdir / "source.new" / name` (CP932 bytes, SHA-256 of raw bytes) and parses messages via `parse_ks`; skips scripts with 0 messages, raises `ImportFailed("", 0, "no .ks scripts found")` if none have messages.
    - Writes `META_FILE` into `source.new`.
  - `export_scripts(...)`:
    - Reads each translated script from `workdir / "source" / rel`, decodes CP932, calls `rewrite_ks`, encodes CP932 (raising `UnencodableText` if CP932 cannot encode any character — note `patching.py` already checks CP932 before calling `export_scripts`, and checking here too guards direct callers), writes to `out_dir / rel`.
  - `build_patch(scripts_dir, out_dir, workdir)`:
    - Reads `META_FILE` from `workdir / "source"`, collects exported `.ks` files from `scripts_dir`, builds `out_dir / "patch.dat"` with `build_dat`, writes `BUILD_MANIFEST` last (`patch_sha256` recorded), returns `out_dir / "patch.dat"`.
  - `install_patch(patch, game_path, needs_dll, installed_name, installed_sha, installed_files)`:
    - Reads `BUILD_MANIFEST` beside `patch`, verifies `patch` matches `patch_sha256`.
    - Validates `slot_rel` stays inside `game_path`.
    - If `replaces_existing`: uses `archive_swap.check_install`, `make_backup`, `_copy_in_place`, returning `InstallResult(slot_rel, patch_sha256, False, {slot_rel: patch_sha256, slot_rel + ".tsumugi-orig": original_sha256})`.
    - If new slot (e.g. `append7.dat`): refuses with `InstallConflict` if target already exists and isn't our `installed_sha` (`installed_name == slot_rel`), copies `patch` into place (creating parent dirs if needed), returns `InstallResult(slot_rel, patch_sha256, False)`.
  - `uninstall_patch(game_path, installed_name, installed_sha, installed_dll, installed_files)`:
    - If `installed_files` has `.tsumugi-orig` entry: uses `archive_swap.check_uninstall`, `_copy_in_place`, `finish_uninstall`.
    - Otherwise (new slot like `append7.dat`): if target missing, returns silently; if present and SHA-256 != `installed_sha`, raises `InstallConflict`; else unlinks target.

- [ ] **Step 1: Write failing tests in `backend/tests/engines/hibiki/test_adapter.py`** covering:
  - `identify()` positive on synthetic hibiki folder, negative on empty folder, Kirikiri `.xp3` folder, AdvHD folder, or corrupt `.exe`.
  - `import_scripts()` reads `.ks` from `add_base.dat` overridden by `add0.dat` and `append01.dat`, stages `source.new` + `hibiki-meta.json`, skips comment-only `.ks`, preserves translations on re-import, raises `ImportFailed` when no `.ks` scripts exist.
  - `export_scripts()` + `build_patch()` produces valid `patch.dat` with `[r]`-wrapped dialogue, unwrapped `@exlink` choices, updated `@nm t="..."` speaker, `《...》` stripped, and `hibiki-build.json`. Raises `StaleExport` if source hash mismatches.
  - `install_patch()` + `uninstall_patch()` for BOTH new-slot (`append7.dat`) and replace-existing (`archive_swap` with `.tsumugi-orig` backup), including conflict cases (foreign file at `append7.dat`, modified `append7.dat` on uninstall/reinstall, modified patch on disk before install).
- [ ] **Step 2: Run `pytest tests/engines/hibiki/test_adapter.py` and confirm failure.**
- [ ] **Step 3: Implement `backend/app/engines/hibiki/adapter.py`.**
- [ ] **Step 4: Run `test_adapter.py` and verify all tests pass.**
- [ ] **Step 5: Commit (`feat: add HibikiAdapter`).**

---

### Task 4: Wire `hibiki` into backend registry, `collect_exports`, `extract` API, and frontend

**Files:**
- Modify: `backend/app/engines/__init__.py` (add `HibikiAdapter` before `AdvhdAdapter` in `ADAPTERS`)
- Modify: `backend/app/patching.py` (in `collect_exports`, when `adapter.is_sidecar(rel)` and `line.line_type == "choice"`, treat as `"attr"` so choices are not `[r]`/`\r\n` wrapped)
- Modify: `backend/app/api/extract.py` (in `start_cxdec`, return 409 with `nothing_to_extract` if `extraction_refusal(engine)` is set and engine isn't one of the 5 job-extract engines, i.e. `hibiki`)
- Modify: `frontend/src/components/projects/projectList.ts` (add `hibiki: 'Hibiki'` to `ENGINE_LABELS`)
- Modify: `backend/tests/test_patching.py` (update adapter declarations assertion + add sidecar choice non-wrap test + hibiki build pipeline test)
- Modify: `backend/tests/engines/hibiki/test_adapter.py` (add `ADAPTERS` / `BY_ENGINE` / `detect` ordering assertions and `POST /extract/cxdec` 409 check)
- Modify: `frontend/src/components/projects/projectList.test.ts` (if `ENGINE_LABELS` is tested, or add a test for `'hibiki'` label)

- [ ] **Step 1: Write failing tests** in `backend/tests/test_patching.py` (including `HibikiAdapter` in the adapter declaration matrix and testing that `collect_exports` does NOT wrap a `hibiki` `choice` line while wrapping a `hibiki` `dialogue` line with `[r]`), plus `ADAPTERS.index(HibikiAdapter) < ADAPTERS.index(AdvhdAdapter)` in `tests/engines/hibiki/test_adapter.py`.
- [ ] **Step 2: Run `pytest tests/test_patching.py tests/engines/hibiki/` and confirm failures.**
- [ ] **Step 3: Apply edits to `backend/app/engines/__init__.py`, `backend/app/patching.py`, `backend/app/api/extract.py`, and `frontend/src/components/projects/projectList.ts`.**
- [ ] **Step 4: Run `pytest tests/test_patching.py tests/engines/hibiki/ tests/engines/advhd/test_import.py tests/engines/test_adapter_signatures.py` and `cd frontend && npx vitest run src/components/projects/projectList.test.ts` — verify all pass.**
- [ ] **Step 5: Commit (`feat: wire hibiki engine into backend and UI`).**

---

### Task 5: Full-suite verification & real-game `新妻ＬＯＶＥＬＹ×Ｃ∧ＴＩＯＮ` check

**Files:**
- Test only (add real-game guarded integration test in `backend/tests/engines/hibiki/test_real_game.py`, skipped automatically if `E:\OFFICELOVE\hibiki works\ALL×CATION\新妻ＬＯＶＥＬＹ×Ｃ∧ＴＩＯＮ` is not present).

- [ ] **Step 1: Add `backend/tests/engines/hibiki/test_real_game.py`** verifying on the real game folder (when present):
  - `detect(REAL_GAME) == HibikiAdapter`
  - `read_exe_bundle` recovers the 259-byte key, `init.txt`, and 15 `*.lst`s
  - `import_scripts` imports all 449 `.ks` files cleanly (with `0` unreadable and `53,000+` messages/choices)
  - A sample export + `build_patch` round-trips `00共通_010401_00.ks` into a `patch.dat` (in `tmp_path` workdir; never touches the real game folder!) whose extracted `00共通_010401_00.ks` contains the `[r]`-wrapped English text.
- [ ] **Step 2: Run `cd backend && .venv/Scripts/python.exe -m pytest -n auto` and `cd frontend && npm test && npm run build && npm run lint`.**
- [ ] **Step 3: Commit (`test: verify hibiki engine against real game and full suites`).**
- [ ] **Step 4: Live field-check on `新妻ＬＯＶＥＬＹ×Ｃ∧ＴＩＯＮ` (only if owner wants it / or report exact verification ready).**
