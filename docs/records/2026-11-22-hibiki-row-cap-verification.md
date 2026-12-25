# Hibiki English row cap: verification (2026-11-22)

Branch `feat/hibiki-row-cap`. Spec `docs/superpowers/specs/2026-11-22-hibiki-row-cap-design.md`, plan `docs/superpowers/plans/2026-11-22-hibiki-row-cap.md`.

## Tests

Full backend `-n auto`: 6,136 passed, 9 skipped, 9 failed (the known Siglus baseline). Focused Hibiki/patching/archive_swap/parser: 414 passed, 5 skipped (real-game tests). Independent Claude review: no CRITICAL or HIGH; its medium and four low findings were fixed with tests. On a copy of the owner's `bride.exe` (14ebc2b2…), `patch_row_cap(exe, 61)` changes only 0x60176 (row cap 1F→3D) and 0x61A0B (name box divide `sar edx,3`→`2`), giving cdaced7d….

## Field check (disposable copies on the owner's Windows box)

Project copy of `niizumalc` with file 3 translated, `hibiki_row_cap` 61, `chars_per_line` 50, `lines_per_box` 3; game copy under Temp. Live settings and live `niizumalc` database digests unchanged throughout.

- Re-import with the branch code: 53,898 kept, 0 orphaned, translations byte-identical; the staged exe hashes 14ebc2b2…. A re-import while our exe is installed reads the backup.
- Production Build and Install: manifest `exe` with original 14ebc2b2…, patch cdaced7d…, `row_cap` 61, `name_box` true; game `bride.exe` cdaced7d…, `bride.exe.tsumugi-orig` 14ebc2b2…, `append7.dat` equal to the build. Uninstall restored 14ebc2b2… with no backup left; Install again restored the patched state; with the option removed, Build wrote no exe and Install put the original back.
- Owner in game (the same exe bytes, first as hand-made test files, then produced by the build): English rows break only at our `[r]` and reach the box edge; Japanese still wraps inside the box; speaker names of 15 and 22 characters ("Nursery teacher", "Nursery teacher (test)") fit on one row and the name frame widens to fit. A fourth text row is drawn below the box, so lines must fit `lines_per_box` 3 (QC `BOX_OVERFLOW` and Auto-fix handle that; 12 of 299 already-translated opening lines exceed 3 rows at width 50).

## Open

- The backlog window's limits (untraced).
- A surname or name tag (`[苗字]`, `[名前]`) counts as zero width in the wrap, so a row holding one can run past the pixel limit (#446 not yet observed).
- Live use: the owner sets `hibiki_row_cap` 61 and `chars_per_line` 50 on `niizumalc` and re-imports once before the next Build.
