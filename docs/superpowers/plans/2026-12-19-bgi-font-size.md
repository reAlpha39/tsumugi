# BGI font size Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A BGI message drawn at a larger font size by the script's `_Font` call is wrapped, checked and previewed
against the smaller box it really has, and as a last resort the Build lowers that `_Font` size so it fits.

**Architecture:** A walk of each script's code (`app/engines/bgi/fonts.py`, on a backend copy of the opcode table)
rebuilds VNTextPatch's message order and the font size current at each message. The import stores the size per line
(`Line.font_size`); one `box_for` turns the project box and the size into the line's box for QC, the preview, the
Escalate prompt and the export wrap. At Build, a `_Font` stretch whose translations do not fit is drawn at the largest
size that fits, by rewriting the 4-byte size operand in the staged script before `insertlocal`.

**Tech Stack:** Python 3.12 (FastAPI, SQLAlchemy), React + TypeScript, pytest, vitest.

**Spec:** `docs/superpowers/specs/2026-12-19-bgi-font-size-design.md`

**Branch:** `feat/bgi-font-size` from `main` (`0acbf0ef`, which holds the accented-letters work: `errors_left_out`
in the build record and the Patch page notes).

## Global Constraints

- Setting key `bgi_default_font_size`: int 8..200, unset by default, BGI only. Unset: wrap, QC, preview, prompts and
  export behave exactly as before (byte-identical export).
- Recognised `_Font` call, exactly: `0x0000 n`, `0x0000 _`, `0x0000 _`, `0x0000 1`, `0x0021`, `0x0003 "_Font"`,
  `0x001C`. `n == 0` means the default. Any other call to `_Font` makes the size unknown (None) until the next
  recognised call.
- Message events, as upstream `EthornellV1Disassembler`: `0x0003` pushes a string; `0x001C` pops one name, and
  `_SelectEx` takes every stacked string as a choice (in push order) and clears the stack; `0x0140`/`0x0143` pop the
  message, then the name if one is left, and an empty message is not an event; `0x0160` takes every stacked string as
  a choice; `0x007E`, `0x007F`, `0x00FE` clear the stack. Event *i* is sidecar entry *i*.
- Gate: an unreadable script or an event count other than the sidecar's length gives no sizes for that script and one
  `logger.warning` naming it.
- `Line.font_size` stores the literal size (None for 0, a choice or unknown).
- `box_for(chars_per_line, lines_per_box, default, size) -> (width, rows)`: `floor(cpl × default / size)`,
  `floor(lpb × default / size)`, each at least 1; the project box when size or default is None or
  `size <= default`.
- QC message when the box is not the project box: `Wraps to {n} rows of {w} characters, the box holds {m} at font size
  {s}`; otherwise unchanged (`Wraps to {n} lines, the box holds {m}`).
- Last resort: per call above the default, the target is the largest integer size from the call's size down to the
  default at which every covered translated message that fits at the default also fits; a message that fits nowhere is
  left out. The operand at the call's file offset must read the original size before writing and the new size in the
  written script; either mismatch refuses the Build naming the script.
- Build record and Build reply gain `font_lowered` (number of messages drawn smaller); the Patch page shows
  `N messages are drawn at a smaller font so the text fits the box.` (singular `1 message is drawn ...`), nothing at 0.
- `FontCall.entries`: the messages whose size this call set, up to the next `_Font` call of any form.
- Logging: the gate and an unrecognised `_Font` call log one `logger.warning` naming the script; each lowered call logs
  `logger.info` with script, operand offset, from, to and the number of messages.
- The setting lives in Settings > Text box beside Characters per line and Lines per box (BGI only), saved in the same
  PATCH as `parser_config`; it is listed in `parserKeys.ts` `EXTRACTION_KEYS`, never in `PARSER_KEYS`.



## Review Focus

- A re-import after the setting is set writes sizes onto kept lines, not only new ones (Task 2 importer test).
- Every `run_qc` caller passes `font_size`, or Auto-fix judges against the wrong box and loops (Task 3 scan test).
- A script the walk cannot read imports and exports exactly as before (Task 2 import test, Task 4b export test).
- Changing `bgi_default_font_size` re-runs QC on translated lines and leaves no stale box (Task 3 API test).
- With the setting unset, the BGI export wraps at the project box and leaves the script bytes alone (Task 4b test).

---

### Task 1: The walk

**Files:**
- Move: `git mv tools/bgi_opcodes_table.json backend/app/engines/bgi/opcodes_table.json`
- Create: `backend/app/engines/bgi/fonts.py`
- Modify: `tools/bgi_opcodes.py` (`TABLE_PATH = Path(__file__).resolve().parents[1] / "backend/app/engines/bgi/opcodes_table.json"`;
  `--update` writes there; docstring names the new place)
- Modify: `backend/tests/test_bgi_opcodes_tool.py` (any path to the old table, docstring near line 74)
- Modify: `backend/tests/engines/bgi/helpers.py` (new builder)
- Test: `backend/tests/engines/bgi/test_fonts.py`

**Interfaces:**
- Produces:
  - `helpers.bgi_script(*ops: tuple) -> bytes`: each op is `(opcode,)` or `(opcode, operand)`; `(0x0003, "text")`
    places `text` (cp932) in the string pool and writes its address; `(0x0000, n)` writes the int operand. Layout as
    `tests/engines/bgi/test_bundled_opcodes.py` builds scripts: magic `BurikoCompiledScriptVer1.00\0`, `<i 8>`,
    `<i 0>`, code, `0x001B`, pool. Also `font_call(n) -> tuple` returning the seven recognised ops for `_Font(n)`.
  - `FontCall(offset: int, size: int, entries: tuple[int, ...])` (frozen; `offset` is the absolute file offset of the
    4-byte size operand)
  - `ScriptFonts(sizes: tuple[int | None, ...], calls: tuple[FontCall, ...])` (frozen; one size per sidecar entry;
    calls with `n > 0` only)
  - `read_fonts(data: bytes, entry_count: int, name: str = "") -> ScriptFonts | None` (None: not a script, unknown
    opcode, truncated, or event count != entry_count; logs the gate warning naming `name`)
  - `script_fonts(workdir: Path, rel: str) -> ScriptFonts | None` (reads `workdir/"source"/rel` and the entry count of
    `workdir/"source"/f"{rel}.json"`; None when either is missing or unreadable)

- [ ] **Step 1: Write the failing tests** in `test_fonts.py`, scripts from `bgi_script`:
  - `test_font_call_sizes_the_message_after_it`: `font_call(45)`, message A, `font_call(0)`, message B gives
    `sizes == (45, None)`, one call `size == 45`, `entries == (0,)`, and `struct.unpack_from("<i", data, call.offset)
    == (45,)`.
  - `test_name_before_message_is_not_an_event`: name + message pushed, `0x0140` gives one entry.
  - `test_select_ex_takes_stacked_strings_as_choices`: under `font_call(45)`, two strings then `_SelectEx` call give
    two entries of size None, not in `call.entries`.
  - `test_unrecognised_font_call_makes_size_unknown`: `_Font` called with a non-literal first argument gives None for
    the next message, no call, and a warning.
  - `test_count_mismatch_gives_none` (`read_fonts(data, 3)` on a two-message script) and
    `test_unknown_opcode_gives_none`, each logging one warning naming the script.
  - `test_real_prologue_01` (skipped unless `local.env` names `BGI_REAL_SCRIPTS`, a folder with `prologue_01.bgi`
    and `prologue_01.bgi.json`): 1,131 entries, entry 73 size 45.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/engines/bgi/test_fonts.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement `fonts.py`.** Table at `Path(__file__).with_name("opcodes_table.json")`. The instruction
  reader follows `tools/bgi_opcodes.py` `walk` (templates, `SPECIALIZED`, `SIZES`, `z`, the end rule at
  `0x001B`/`0x00F4`) but keeps each instruction's offset and operand values; strings are cp932 bytes at
  `code_start + address` up to NUL. Then the event and `_Font` rules from Global Constraints. ponytail: a second walker
  beside the tool's, which keeps its `solve` and `extra` semantics.
- [ ] **Step 4: Run** the test file and `tests/test_bgi_opcodes_tool.py`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: read each BGI message's font size from the script's code`.

### Task 2: Setting, column and import

**Files:**
- Modify: `backend/app/engines/kirikiri/ks_parser.py` (`ParserConfig.bgi_default_font_size: int | None = None`,
  `_CHECKS` entry, `to_dict` writes it only when set)
- Modify: `frontend/src/components/settings/parser/parserKeys.ts` (add `'bgi_default_font_size'` to `EXTRACTION_KEYS`;
  `tests/engines/test_parser_keys_schema.py` requires every `_CHECKS` key there or in `PARSER_KEYS`)
- Modify: `backend/app/wrap.py` (`box_for`)
- Modify: `backend/app/engines/base.py` (`ExtractedMessage.font_size: int | None = None`)
- Modify: `backend/app/db/models.py` (`Line.font_size`, nullable int)
- Modify: `backend/app/engines/bgi/adapter.py` (`_stage`/`_messages` set `font_size` from `read_fonts(data,
  len(entries), script.stem)`)
- Modify: `backend/app/importer.py` (`_match_file` writes `font_size` on new, kept and moved lines)
- Modify: `backend/app/api/projects.py` (`_apply` snapshots old `font_size` as it does `old_source`, and re-checks
  translated lines whose size changed)
- Test: `backend/tests/test_wrap.py`, `backend/tests/engines/hibiki/test_row_cap.py`'s pattern for the `_CHECKS` test
  (put it in `backend/tests/test_qc.py` or beside the other parser-config checks), `backend/tests/engines/bgi/test_import.py`,
  the importer's test file, `backend/tests/api/test_projects_api.py` (or where `_apply` is tested)

**Interfaces:**
- Consumes: `read_fonts`, `bgi_script`, `font_call` (Task 1).
- Produces: `box_for(chars_per_line: int, lines_per_box: int, default: int | None, size: int | None) -> tuple[int, int]`;
  `Line.font_size`; `ParserConfig.bgi_default_font_size`; `ExtractedMessage.font_size`.

- [ ] **Step 1: Write the failing tests:**
  - `box_for(48, 3, 36, 45) == (38, 2)`; `box_for(48, 3, 36, 24) == (48, 3)`; `box_for(48, 3, 36, 36) == (48, 3)`;
    `box_for(48, 3, None, 45) == (48, 3)`; `box_for(48, 3, 36, None) == (48, 3)`; `box_for(4, 1, 10, 75) == (1, 1)`.
  - Parser config accepts 36; rejects 0, 7, 201, `"36"`, `True`; `to_dict` leaves it out when None.
  - BGI import: a staged script with `font_call(45)` before entry 0 gives `font_size == 45` on that line; a script
    whose sidecar count differs imports with every `font_size` None and logs one warning naming it.
  - Importer: a kept line (same ordinal, same hash) whose new message carries `font_size=45` becomes 45.
  - `_apply`: monkeypatch `app.api.projects.recheck_lines` (or the function `_apply` calls to re-run QC) and assert a
    translated line whose `font_size` changed on import is passed to it, and one whose size did not change is not.
- [ ] **Step 2: Run** those files. Expected: FAIL.
- [ ] **Step 3: Implement** as listed. `open_db` adds the column.
- [ ] **Step 4: Run** the files, `tests/engines/bgi` and `tests/engines/test_parser_keys_schema.py`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: store each BGI line's font size and the game's default size setting`.

### Task 3: The line's box in QC, Auto-fix, Escalate and the preview

**Files:**
- Modify: `backend/app/qc/rules.py` (`run_qc(..., *, line_type, font_size: int | None = None)`; `BOX_OVERFLOW` uses
  `box_for(env.chars_per_line, env.lines_per_box, config.bgi_default_font_size, font_size)`; `apply_qc` passes
  `line.font_size`)
- Modify: every other `run_qc` caller passes `font_size=line.font_size`: `app/translation/fluency.py:383`,
  `app/translation/escalate_apply.py:153`, `app/translation/autofix.py:188` and `:216`, `app/qc/recheck.py:49`
- Modify: `backend/app/translation/escalate.py:124` (`{{box}}` from the line's box: `"{w} characters per row, {r} rows"`)
- Modify: `backend/app/api/lines.py` (`_preview` takes the line's box; callers at about `:147` and `:323` pass it)
- Test: `backend/tests/test_qc.py`, `backend/tests/test_qc_recheck.py`, `backend/tests/translation/test_autofix.py`,
  `backend/tests/translation/test_escalate_request.py`, `backend/tests/api/test_line_preview.py`,
  `backend/tests/api/test_projects_api.py` (or where a `parser_config` PATCH is tested), new
  `backend/tests/test_run_qc_callers.py`

**Interfaces:**
- Consumes: `box_for`, `Line.font_size`, `ParserConfig.bgi_default_font_size` (Task 2).

- [ ] **Step 1: Write the failing tests** (config `bgi_default_font_size=36`, env 48 × 3,
  `sixteen = " ".join(["aaaa"] * 16)`, 79 characters):
  - `run_qc` on `sixteen` with `font_size=45` gives `BOX_OVERFLOW` with message
    `Wraps to 3 rows of 38 characters, the box holds 2 at font size 45`; with `font_size=None` none.
  - Re-check preview reports that line as changed the same way `apply_qc` does.
  - Auto-fix acceptance: a candidate that fits 48 × 3 but not 38 × 2 is not progress for a size-45 line.
  - Escalate request for a size-45 line renders `38 characters per row, 2 rows`.
  - `_preview` of a size-45 line reports `chars_per_line == 38`, `lines_per_box == 2`.
  - API: a translated BGI line with `font_size=45` and translation `sixteen`; PATCH `parser_config` adding
    `bgi_default_font_size: 36` gives it `BOX_OVERFLOW`; a PATCH without the key clears it.
  - `test_run_qc_callers.py`: every `run_qc(` call under `backend/app` (regex scan of the source, the call's argument
    text up to its closing paren) contains `font_size=`, except the definition.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `.venv/bin/python -m pytest tests/test_qc.py tests/test_qc_recheck.py tests/translation tests/api -n auto -q`.
  Expected: PASS.
- [ ] **Step 5: Commit** `feat: QC, Escalate and the preview use the line's box at its font size`.

### Task 4a: Choosing the drawn size and writing it into the script

**Files:**
- Modify: `backend/app/engines/base.py` (`ExportMessage.font_size: int | None = None` drawn size;
  `font_from: int | None = None` the call's original size, set only when lowered)
- Modify: `backend/app/engines/bgi/fonts.py` (`fit_size`, `drawn_sizes`)
- Modify: `backend/app/engines/bgi/adapter.py` (`export_scripts`: after copying each script into `scn_dir`, for each
  call of `script_fonts(workdir, rel)` whose covered `ExportMessage`s carry `font_from == call.size`, check the operand
  reads `call.size`, write their `font_size`; after `insertlocal`, read each written operand back from the output;
  either mismatch raises `RuntimeError` naming the script; `logger.info` per lowered call)
- Test: `backend/tests/engines/bgi/test_fonts.py`, `backend/tests/engines/bgi/test_export.py`,
  `backend/tests/engines/bgi/test_encoding.py`, new `backend/tests/engines/bgi/test_bundled_fonts.py`

**Interfaces:**
- Consumes: `script_fonts`, `FontCall`, `ScriptFonts`, `bgi_script`, `font_call` (Task 1); `box_for` (Task 2).
- Produces:
  - `fit_size(call_size: int, texts: list[str], cpl: int, lpb: int, default: int) -> int`
  - `drawn_sizes(fonts: ScriptFonts, texts: dict[int, str], cpl: int, lpb: int, default: int) -> dict[int, tuple[int, int | None]]`:
    ordinal to `(drawn size, font_from)` for every entry with a size; `texts` holds the translated entries only.

- [ ] **Step 1: Write the failing tests:**
  - With `ten = " ".join(["aaaa"] * 10)` and `forty = " ".join(["aaaa"] * 40)`: `fit_size(65, [ten], 48, 3, 36) == 54`;
    `fit_size(65, ["aaaa"], 48, 3, 36) == 65`; `fit_size(65, [forty], 48, 3, 36) == 65` (5 rows even at 36: left out);
    `fit_size(65, [ten, forty], 48, 3, 36) == 54`.
  - `drawn_sizes`: a call of 65 covering entries 0 and 1 with `texts={0: ten}` gives `{0: (54, 65), 1: (54, 65)}`;
    a call at or below the default (`font_call(30)`, default 36) gives `{0: (30, None)}` and is never lowered; a
    call whose texts fit gives `(65, None)`.
  - Export (with an `insertlocal` fixture that copies the staged script to the output, `shutil.copyfile`): messages
    with `font_size=54, font_from=65` leave the written script's operand at 54; messages with no `font_from` leave
    the script bytes equal to the source.
  - Mismatch: a staged copy whose operand is not `call.size` raises `RuntimeError` naming the script; an
    `insertlocal` fixture that rewrites those 4 bytes fails the read-back the same way.
  - `with_lookalikes` keeps `font_size` and `font_from`.
  - `test_bundled_fonts.py` (skip off Windows or without the bundled DLL, as `test_bundled_opcodes.py` does): run
    `extractlocal` on a `bgi_script` with a `font_call(65)` and a message, lengthen the JSON message, lower the
    operand to 50 in the input copy, run `insertlocal`; the output's code region equals the input's except string
    operands and that operand reads 50, and `extractlocal` on the output reads the English back.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement.** `fit_size` steps down one size at a time from `call_size` to `default` using
  `wrap_lines(text, width)` against `box_for`.
- [ ] **Step 4: Run** `.venv/bin/python -m pytest tests/engines/bgi -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: the BGI export can draw a message at a smaller font size`.

### Task 4b: Build wiring

**Files:**
- Modify: `backend/app/patching.py` (`collect_exports`: for a BGI project with `bgi_default_font_size` set, gather
  each file's translated message texts first (`[[` undone as today), call `script_fonts` and `drawn_sizes`, wrap each
  message with `wrap_bgi(text, box_for(cpl, lpb, default, drawn)[0])` and set `font_size`/`font_from` on its
  `ExportMessage`; with the setting unset or `script_fonts` None, today's code path unchanged; `_build` passes
  `font_lowered = sum(m.font_from is not None for msgs in messages.values() for m in msgs)` to `write_build_policy`)
- Modify: `backend/app/build_policy.py` (`write_build_policy(..., errors_left_out: int, font_lowered: int)`;
  `build_policy_matches` strips `font_lowered` as it strips `errors_left_out`; `read_font_lowered(build_dir) -> int | None`)
- Modify: `backend/app/api/patch.py` (Build reply adds `font_lowered` when the record has it)
- Test: `backend/tests/test_patching.py`, `backend/tests/test_build_policy.py`, `backend/tests/api/test_patch_api.py`

**Interfaces:**
- Consumes: `drawn_sizes`, `script_fonts` (Tasks 1, 4a); `box_for` (Task 2); `ExportMessage.font_size/font_from` (4a).
- Produces: Build reply `font_lowered?: number`.

- [ ] **Step 1: Write the failing tests:**
  - Setting unset: a `font_call(65)` script with a long message exports a body equal to `wrap_bgi(text, 48)`, every
    `font_from` None, and the build record's `font_lowered == 0`.
  - Setting 36: the same message (`ten`) exports wrapped at 32 with `font_size == 54`, `font_from == 65`; the record's
    `font_lowered == 1`; the Build reply carries `font_lowered: 1`.
  - Gated script (sidecar count changed) with the setting 36: body equals `wrap_bgi(text, 48)`, script bytes untouched.
  - `build_policy_matches` ignores `font_lowered`; an old record without it still matches.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `.venv/bin/python -m pytest tests/test_patching.py tests/test_build_policy.py tests/api/test_patch_api.py tests/engines/bgi -q`.
  Expected: PASS.
- [ ] **Step 5: Commit** `feat: the BGI build lowers a font that does not fit and records how many messages`.

### Task 5: Settings and Patch page

**Files:**
- Modify: `frontend/src/pages/settings/TextBoxPage.tsx` (`TextBoxSection`: a `Default font size` number field (8 to
  200, blank = off) beside Characters per line and Lines per box when `engine === 'bgi'`; saved in the same PATCH as
  `parser_config: {...project.parser_config, bgi_default_font_size}`, the key dropped when blank; refresh the project
  after the save as `MessageFontSection` does with `onSaved={refreshProject}`; the BGI fixed card under
  `PARSER_IS_KIRIKIRIS` drops its last clause for BGI only (Artemis keeps it): BGI reads `The parser settings are Kirikiri's. This
  game's scripts come from Extract with bundled tools.`)
- Modify: `frontend/src/types.ts` (`PatchBuilt` gains `font_lowered?: number`)
- Modify: `frontend/src/pages/PatchPage.tsx` (Build outcome: `N messages are drawn at a smaller font so the text fits the box.`)
- Test: `frontend/src/pages/settings/TextBoxPage.test.tsx`, `frontend/src/pages/PatchPage.test.tsx`

- [ ] **Step 1: Write the failing tests:** the field shows on a BGI project and not on Kirikiri; entering 36 and
  saving sends `parser_config` with `bgi_default_font_size: 36` and the project's other keys; clearing it sends
  `parser_config` without the key; a Build reply with `font_lowered: 3` shows
  `3 messages are drawn at a smaller font so the text fits the box.`, with 1 `1 message is drawn at a smaller font so the text fits the box.`,
  with 0 or absent nothing.
- [ ] **Step 2: Run** `npx vitest run src/pages/PatchPage.test.tsx src/pages/settings/TextBoxPage.test.tsx`.
  Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `npm test`, `npm run build`, `npm run lint` (only the three existing warnings),
  `npx playwright test e2e/layout.spec.ts -g "text box"` (or the Text box section's sweep). Expected: PASS.
- [ ] **Step 5: Commit** `feat: default font size setting and the lowered-font note`.

### Task 6: Docs and full run

**Files:**
- Modify: `docs/known-limits.md` (BGI: the spec's three known limits, scripts the walk gates out such as `op_skip`,
  and that the setting is measured by hand)
- Modify: `AGENTS.md` (a "Where the plan stands" entry: what changed, tests, the spec's field check)
- Modify: `tools/README.md` (the table's new home)

- [ ] **Step 1:** Write the entries.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest -n auto -q`. Expected: only the known failures.
- [ ] **Step 3: Run** `cd frontend && npm run build && npx playwright test e2e/layout.spec.ts`. Expected: PASS
  (known narrow-log failure aside).
- [ ] **Step 4: Commit** `docs: record BGI font size handling`.
