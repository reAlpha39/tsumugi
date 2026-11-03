# Artemis engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An Artemis game detects, extracts, imports, translates, builds and installs end to end: its `script\*.ast` scenes come out through an Extract with bundled tools job (GARbro, then VNTextPatch one script per call, with a live log and Stop), the import turns them into `Line` rows, and the build writes translated `.ast` files that install as loose files in the game folder, with the English speaker in the name slot the game shows.

**Architecture:** A new `app/engines/artemis/` package holds the adapter (detection, import, export, build, install), a pure markup module (`txruby` ruby and the `exfont` tag), a pure name-table module (the slot-2 write) and the extraction (GARbro list and extract, then `extractlocal` per script, behind a `run(command, cwd)` callback, the shape of `engines/bgi/extract.py`). `app/artemis_extract.py` is the job (the shape of `app/yuris_extract.py`). The loose-file install BGI already has moves into a shared module that also handles subfolders, and both engines use it. Two adapter classmethods, `plain_text()` and `nothing_to_extract()`, replace the engine-name tests in `patching.collect_exports` and `engines.extraction_refusal`; `export_scripts` gains a `names` map so the export can name the second speaker slot.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; the bundled GARbro console and VNTextPatch (tests use fakes); React/TypeScript, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-03-artemis-engine-design.md` (as of commit bdb07f0). Read it with this plan; it holds the measurements every decision here rests on. Read `docs/superpowers/plans/2026-11-03-x7-yuris-extract-job.md` too: the job copies its shape.

## Global Constraints

- `ArtemisAdapter`: `engine_name()` `"artemis"`, `writes_cp932()` False (scripts are UTF-8), `plain_text()` True, `is_sidecar(rel)` True for `.ast` (case-insensitive), `patch_filename()` `""` (the patch is `build/scripts/`), registered in `ADAPTERS` **last** (a folder holding a `.xp3`, `.arc` or `.ypf` keeps its earlier engine; if the Siglus plan has landed, Artemis goes after `SiglusAdapter`).
- Detection: an `.exe` in the folder root **and** a `*.pfs` at the root or one level down whose first three bytes are `pf6` or `pf8`. `aibeya3.pfs.000` and up are not `*.pfs` and are never read. `pf2` is not detected.
- Only `.ast` entries are read or written. `.asb`, `.lua`, `.tbl`, `.ini` and media are never extracted. The game's `.pfs` files are never written.
- VNTextPatch's Artemis JSON, measured on all 51 Aibeya 3 scripts: a list of objects with a string `message` and either no speaker, `"name": "<str>"`, or `"names": ["<slot 1>", "<slot 2>"]` (4,092 one-slot, 23 two-slot, 2,342 none, 6,457 messages). Breaks inside a message are `\r\n`. The file is UTF-8 without a BOM, named `<stem>.json`. A stub scene prints `Total lines: 0` and writes no JSON; both exit 0. `insertlocal` given a slot count that differs from the script's writes an **empty file** and exits 0 (`Translation type mismatch`).
- Inline tags in messages, measured: `[txruby text="<reading>"]<base>[txruby]` (47) and `[exfont size="<s>"]…[exfont]` (3). Nothing else.
- Speaker slots, measured in game: the name box shows slot 2 when there is one, else slot 1; slot 1 is the identity faces and voices are keyed by, and an English slot 1 loses the face. So `speaker_raw` is slot 1, and the export **never changes slot 1**: one slot `{"鈴芽"}` becomes `{"鈴芽","Suzume"}`; two slots keep slot 1 and get slot 2 from the `names` map (glossary first, then characters), an unmatched slot 2 keeping its Japanese with a log line. A message whose speaker resolved to nothing keeps its names as they were.
- In every written `.ast`, the i-th line matching `^name=\{("[^"]*",?)+\},\r?$` belongs to the i-th JSON entry that has a speaker (measured: all 42 readable Aibeya 3 scripts, no exception).
- The engine reads a loose file in the game folder before the archived copy (measured). The install copies each `.ast` to its archive path (`script\aibeya03_01-1.ast`); `installed_files` keys are `/`-separated archive paths.
- Every subprocess is an argument list, never a shell; the extraction job's run through `bgi_extract.job_runner` so Stop kills them (`app/core/proc.py`).
- Owner's rules: tests first (RED, GREEN), each new rule or branch gets a passing and a failing test; immutable updates; small files; commit messages `<type>: <description>`; `git add` explicit paths, never `git add .` or `git commit -a`; never commit `tools/VNTextPatch/names.xml`.
- Kirikiri, BGI and Yu-ris behaviour must not change: their existing tests pass unchanged after every task. Do not edit `run_bgi_extract` or `run_yuris_extract`.
- Test fixtures are invented text, never lines copied from a real game.
- UI copy: no all-caps labels, no emoji.

## Review Focus

1. **Speaker slots, import and export.** `names` with two slots, `name` as a string, neither, and malformed (`names: []`, a non-string slot, both keys). On export: slot 1 byte-for-byte unchanged, one slot grows to two, slot 2 from the glossary over a character name, an unmatched slot 2 kept and logged, an English name holding `"` or `\`. Expected: slot 1 is `speaker_raw`; a malformed entry makes that script unreadable; the build refuses a name it cannot write, naming it. (Tasks 5, 8)
2. **VNTextPatch failing silently on write.** An empty file from a slot-count mismatch, a written script with fewer name tables than speakers, a message that did not land. Expected: the build fails naming the script; nothing is half-written into `build/scripts/`. (Task 8)
3. **The loose install's tree.** A game folder with no `script\` before the install, a rebuild holding fewer scripts, a file there that is not ours, a locked file, `script/CON.ast`, `..`-like and trailing-dot parts. Expected: `script\` made and recorded, removed on uninstall only if we made it and it is empty; nothing that is not ours overwritten or deleted; unsafe names refused per path part; BGI's install unchanged. (Task 9)
4. **Markup the masks do not know.** A tag other than `txruby`/`exfont`, an unclosed `[txruby …]`, a reading holding `]`, a bare `[` or `]`. Expected: that script reported unreadable with the tag named; `exfont` survives as `[Tn]` and goes back verbatim; a `《reading》` the model left is dropped. (Tasks 3, 5, 8)
5. **Stop and entry names in the extraction.** Stop mid-GARbro and mid-VNTextPatch; backslash names, unsafe names, two names differing only in case, the same name in two archives, a game path with a space and Japanese (`ゲーム フォルダ`), a game with no Japanese text (every script `[]`). Expected: the tool dies and `dump/` is unchanged; `/`-separated rels; unsafe names reported, never written; later archive wins with a log line; the path passed intact; the no-text game fails with `NO_TEXT`. (Tasks 4, 5, 6)

---

## File Structure

| File | Responsibility |
|---|---|
| `backend/app/engines/artemis/__init__.py` | empty |
| `backend/app/engines/artemis/adapter.py` | `ArtemisAdapter`, detection, entry helpers, import, export, build, install |
| `backend/app/engines/artemis/markup.py` | pure: message to masked view and back |
| `backend/app/engines/artemis/names.py` | pure: the shown-slot rule and the name-table edit of a written `.ast` |
| `backend/app/engines/artemis/extract.py` | GARbro list and extract, `extractlocal` per script, behind a `run` callback |
| `backend/app/engines/loose_install.py` | loose-file install and uninstall with hash guards, shared by BGI and Artemis |
| `backend/app/artemis_extract.py` | the extraction job |
| `backend/tests/fake_artemis_vntextpatch.py` | fake VNTextPatch for `.ast` (`extractlocal` and `insertlocal`) |
| `backend/tests/engines/artemis/` | `__init__.py`, `helpers.py` (incl. the fake `.ast` text format), `conftest.py`, one test file per task |

---

### Task 1: Adapter facts, detection, registry

**Files:**
- Create: `backend/app/engines/artemis/__init__.py`, `backend/app/engines/artemis/adapter.py`
- Modify: `backend/app/engines/__init__.py` (ADAPTERS), `backend/app/dumping.py:17` (`SCRIPT_SUFFIXES` gains `".ast"`)
- Test: `backend/tests/engines/artemis/__init__.py`, `backend/tests/engines/artemis/helpers.py`, `backend/tests/engines/artemis/test_plumbing.py` (all new), `backend/tests/test_patching.py` (the `writes_cp932` test near line 172)

**Interfaces (produced):**
- `adapter.PFS_MAGICS = (b"pf6", b"pf8")`.
- `adapter.pfs_archives(game_path: Path) -> list[Path]`: every `*.pfs` (suffix compared case-insensitively) at the root and one level down whose first three bytes are in `PFS_MAGICS`, sorted by path. A file that cannot be opened is skipped, as `bgi._is_bgi_archive` does.
- `adapter.is_ast(rel: str) -> bool`: `rel.lower().endswith(".ast")`.
- `adapter.slots(entry: dict) -> list[str]`: `entry["names"]` when present, `[entry["name"]]` when `name` is present, else `[]`. No validation here (Task 4's `read_entries` validates).
- `adapter.entry_hash(entry: dict) -> str`: SHA-1 hex of `json.dumps([slots(entry) or None, entry["message"]], ensure_ascii=False)` as UTF-8. Over the raw message, not the masked view, so the export's stale check compares like with like.
- `ArtemisAdapter(settings)`: `identify` is `bool(pfs_archives(game_path)) and any(p.suffix.lower() == ".exe" for p in game_path.iterdir())`; facts as in Global Constraints. `import_scripts`, `export_scripts`, `build_patch`, `install_patch`, `uninstall_patch` raise `NotImplementedError` until Tasks 5, 8 and 9 replace them (no test pins the stubs).
- Test helper `helpers.artemis_game(folder: Path, *, archive="game.pfs", magic=b"pf8", sub="") -> Path`: writes `game.exe` (`b"MZ"`) at `folder` and `folder/sub/archive` starting with `magic`, returns `folder`.

- [ ] **Step 1: Write the failing tests** in `test_plumbing.py`:
  - `test_identify` parametrized: exe + `game.pfs` (`pf8`) True; `pf6` True; archive in `data/` one level down True; two levels down False; `GAME.PFS` True; `pf2` False; `game.pfs.000` only False; `.pfs` without an exe False; exe only False.
  - `test_pfs_archives_sorted_and_magic_checked`: `b.pfs` and `a.pfs` (`pf8`) and `c.pfs` (`xyz`) give `[a.pfs, b.pfs]`.
  - `test_adapter_facts`: `engine_name() == "artemis"`, `writes_cp932() is False`, `patch_filename() == ""`, `is_sidecar("script/a.ast")` and `("A.AST")` True, `is_sidecar("a.ast.json")` and `("system/ui.asb")` False.
  - `test_registered_last`: `ADAPTERS[-1] is ArtemisAdapter`; `BY_ENGINE["artemis"] is ArtemisAdapter`; `detect()` on a folder with `data.xp3` (built as `conftest._kirikiri_game`) plus an exe and `game.pfs` is Kirikiri; on an Artemis-only folder is `ArtemisAdapter`.
  - `test_slots_and_hash`: `slots({"message": "a"}) == []`, `slots({"name": "鈴", "message": "a"}) == ["鈴"]`, `slots({"names": ["鈴", "少女"], "message": "a"}) == ["鈴", "少女"]`; `entry_hash` differs between those three and between two messages, and equals itself for equal input.
  - `test_dump_counts_ast`: `dumping.count_scripts` on a folder holding `script/a.ast` and `script/a.ast.json` is 1.
  Also in `tests/test_patching.py` add `assert ArtemisAdapter.writes_cp932() is False` beside the Yu-ris line (the loop already pins that every adapter declares it).

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/artemis/test_plumbing.py tests/test_patching.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.engines.artemis'`

- [ ] **Step 3: Implement** the package and adapter per Interfaces, append `ArtemisAdapter` to `ADAPTERS`, add `".ast"` to `SCRIPT_SUFFIXES`. `plain_text` is declared in Task 2; leave it out here.

- [ ] **Step 4: Run them to verify they pass**, then the whole backend suite (`-n auto`) to confirm nothing else moved.

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/artemis/__init__.py backend/app/engines/artemis/adapter.py backend/app/engines/__init__.py backend/app/dumping.py backend/tests/engines/artemis/__init__.py backend/tests/engines/artemis/helpers.py backend/tests/engines/artemis/test_plumbing.py backend/tests/test_patching.py
git commit -m "feat: detect an Artemis game and register its adapter"
```

---

### Task 2: `plain_text()` and `nothing_to_extract()` on every adapter

The two engine-name tests this replaces (`patching.py:62` `adapter.engine_name() == "bgi"`, and `extraction_refusal`'s chain that hands every engine but Kirikiri and BGI Yu-ris's message) are the seams the spec says this part owns. If the Siglus part 1 plan has already landed, `SiglusAdapter` gets both methods too: `plain_text()` False (it keeps today's behaviour) and `nothing_to_extract()` its own `NOTHING_TO_EXTRACT`, and its explicit lookup in `extraction_refusal` goes.

**Files:**
- Modify: `backend/app/engines/base.py`, the four adapters (`kirikiri/adapter.py`, `bgi/adapter.py`, `yuris/adapter.py`, `artemis/adapter.py`), `backend/app/engines/__init__.py` (`extraction_refusal`), `backend/app/patching.py:62-75`
- Test: `backend/tests/test_patching.py`, `backend/tests/api/test_bgi_extract_refused.py`

**Interfaces (produced):**
- `EngineAdapter.plain_text() -> bool` (classmethod, default False): True when the engine's message text is plain, so `collect_exports` undoes the `[[` escape and joins wrapped lines with a real `\r\n` (`wrap_bgi`) instead of `[r]`. Declared in every adapter: Kirikiri False, BGI True, Yu-ris False, Artemis True.
- `EngineAdapter.nothing_to_extract() -> str | None` (classmethod, default None): why Kirikiri's ways of getting raw scripts do not apply. Declared in every adapter: Kirikiri None, BGI `bgi.adapter.NOTHING_TO_EXTRACT`, Yu-ris `yuris.adapter.NOTHING_TO_EXTRACT`, Artemis `artemis.adapter.NOTHING_TO_EXTRACT = "Dump by playing and Let an agent extract are Kirikiri's; an Artemis game's scripts come from Extract with bundled tools"`.
- `extraction_refusal(engine)` becomes `BY_ENGINE.get(engine, KirikiriAdapter).nothing_to_extract()`; same signature.

- [ ] **Step 1: Write the failing tests**:
  - In `test_patching.py`: `test_every_adapter_declares_plain_text_and_nothing_to_extract` (loop over `ADAPTERS`: both names in `cls.__dict__`; `plain_text()` is False, True, False, True for Kirikiri, BGI, Yu-ris, Artemis). `test_an_artemis_export_is_plain_text`: an `artemis` project (built like `yuris_project`, `ScriptFile` `script/a.ast`) with one accepted line whose translation is `"a [[b]] c"`; `collect_exports(db, project, ArtemisAdapter(settings))["script/a.ast"][0].body == "a [b] c"`; with `chars_per_line` set to 10, the translation `"one two three four"` exports joined with `"\r\n"` and holds no `"[r]"`.
  - In `test_bgi_extract_refused.py`: `test_an_artemis_project_refuses_the_dump_and_the_agent` (the Yu-ris test with engine `"artemis"`: 409 with `extraction_refusal("artemis")`, no job, no DLL), and in `test_only_kirikiri_is_offered_kirikiri_extraction` add `extraction_refusal("artemis") == ARTEMIS_NOTHING_TO_EXTRACT`, that it contains `"Artemis"` and `"Extract with bundled tools"`, and that `extraction_refusal("nope")` is None.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_patching.py tests/api/test_bgi_extract_refused.py -v`
Expected: FAIL (`plain_text` not declared; the Artemis refusal returns Yu-ris's text)

- [ ] **Step 3: Implement** the two classmethods, the four declarations, the one-line `extraction_refusal`, and `plain = adapter.plain_text()` in place of the `bgi` test in `collect_exports` (computed once, before the loop).

- [ ] **Step 4: Run them to verify they pass**, then the whole backend suite (`-n auto`): every existing BGI and Yu-ris export test must pass unchanged.

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/base.py backend/app/engines/kirikiri/adapter.py backend/app/engines/bgi/adapter.py backend/app/engines/yuris/adapter.py backend/app/engines/artemis/adapter.py backend/app/engines/__init__.py backend/app/patching.py backend/tests/test_patching.py backend/tests/api/test_bgi_extract_refused.py
git commit -m "refactor: adapters declare plain text and their extraction refusal"
```

---

### Task 3: Artemis markup

**Files:**
- Create: `backend/app/engines/artemis/markup.py`
- Test: `backend/tests/engines/artemis/test_markup.py`

**Interfaces (produced):**
- `class UnknownMarkup(ValueError)`: carries the offending text in `str(e)`.
- `to_plain(message: str) -> tuple[str, tuple[str, ...]]`: the pipeline's view and the tokens export needs back.
  - `[txruby text="R"]B[txruby]` becomes `B《R》`; a blank `R` becomes `B`. Non-greedy, so two spans in a row stay two (`[txruby text="あ"]安[txruby][txruby text="す"]鈴[txruby]` → `安《あ》鈴《す》`).
  - Each `[exfont …]` and `[exfont]` becomes `[Tn]` (n counting from 0 in order) and is appended to the tokens verbatim. The view stores `[Tn]`, not `[[Tn]]`, for the reason in `bgi/markup.py`'s module note: the Kirikiri parser masks `[Tn]` as a kept tag that QC checks.
  - Anything else in square brackets, an unclosed `[txruby text=…]`, a `[txruby]` with no opening, or a bare `[` or `]` left after the above raises `UnknownMarkup` naming it.
- `from_plain(view: str, tokens: tuple[str, ...]) -> str`: `[Tn]` back to `tokens[n]` (an out-of-range `n` is left as it stands), and every `《…》` dropped (the engine would draw it over English).

- [ ] **Step 1: Write the failing tests**:
  - `test_ruby_becomes_a_reading_hint` with the two-span example above and `"[txruby text=\"\"]安[txruby]"` → `("安", ())`.
  - `test_exfont_is_kept_as_a_token`: `'[exfont size="f4"]「ふん」[exfont]'` → `('[T0]「ふん」[T1]', ('[exfont size="f4"]', '[exfont]'))`.
  - `test_plain_text_and_breaks_pass_through`: `"あ\r\nい"` → `("あ\r\nい", ())`.
  - `test_unknown_markup_is_refused` parametrized: `"[rt2]あ"`, `'[txruby text="あ"]安'`, `"安[txruby]"`, `"a [ b"`, `"a ] b"`, `'[txruby text="a]b"]安[txruby]'`; each raises `UnknownMarkup` and the message contains the offending bracket text.
  - `test_round_trip`: for each accepted message above, `from_plain(*to_plain(m))` equals `m` with the ruby spans replaced by their base (the reading is dropped on purpose), and for the `exfont` message equals `m` exactly.
  - `test_from_plain_drops_a_left_reading_and_keeps_an_unknown_token`: `from_plain("Azumino《あずみの》 [T0] [T5]", ("[exfont]",)) == "Azumino [exfont] [T5]"`.

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/artemis/test_markup.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement** `markup.py`: ruby first, then tokens, then a final scan for any `[` or `]` left (which is what catches unknown tags and unbalanced spans).

- [ ] **Step 4: Run to verify it passes**

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/artemis/markup.py backend/tests/engines/artemis/test_markup.py
git commit -m "feat: mask Artemis ruby and font tags for the pipeline"
```

---

### Task 4: Extraction (GARbro, then `extractlocal` per script)

**Files:**
- Create: `backend/app/engines/artemis/extract.py`, `backend/tests/fake_artemis_vntextpatch.py`
- Modify: `backend/app/engines/artemis/adapter.py` (`read_entries`), `backend/tests/engines/artemis/helpers.py` (the fake `.ast` format and test data)
- Test: `backend/tests/engines/artemis/conftest.py` (the `tools` fixture, as `tests/engines/bgi/conftest.py`), `backend/tests/engines/artemis/test_extract.py`

**Interfaces:**
- Consumes: `bgi.extract._list`, `_extract`, `_local`, `subprocess_run`, `Run`, `Log`; `garbro.unsafe_names`, `garbro.extract_commands`; `kirikiri.scn.VNTEXTPATCH`; `bgi.adapter.named`; `adapter.pfs_archives`, `adapter.is_ast` (Task 1).
- Produces:
  - `adapter.read_entries(path: Path) -> list[dict] | None`: the JSON's entries, or None when the file is missing, is not UTF-8 JSON (`utf-8-sig`), or is not a list of dicts each holding a string `message` and at most one of `name` (a non-empty string) or `names` (a list of one or more non-empty strings).
  - `extract.TOTAL_LINES = "Total lines:"`; `extract.subprocess_run` re-exported from `bgi.extract` (Task 8's read-back looks it up on this module at call time, so tests can replace it).
  - `@dataclass(frozen=True) class Extracted`: `scripts: dict[str, bytes]` (every readable `.ast` by `/`-separated rel, stubs included), `entries: dict[str, list[dict]]` (same keys; `[]` for a stub), `unreadable: list[str]` (sorted rels or archive names).
  - `extract.read_one(settings: Settings, rel: str, data: bytes, work: Path, run: Run) -> tuple[list[dict] | None, str]`: writes `data` as `<tmp>/script/<basename>` (keeping `.ast`: `extractlocal` reads by extension), runs `[VNTextPatch.exe, "extractlocal", <script dir>, <json dir>]` with both folders created first, and returns: the JSON's entries when `<json dir>/<stem>.json` exists and `read_entries` accepts it; `(None, "VNTextPatch wrote a JSON that cannot be read")` when it exists and is refused; `([], "")` when there is no JSON, the exit is 0 and the output holds `TOTAL_LINES`; otherwise `(None, <the last non-blank output line, or "VNTextPatch could not read it">)`. Task 8's read-back check reuses it.
  - `extract.extract_scripts(settings: Settings, game_path: Path, work: Path, log: Log, run: Run = subprocess_run) -> Extracted`. Per archive of `pfs_archives(game_path)`, in order: list it (`_list`; None logs `Could not list <name>; its scripts are reported unread` and puts the archive name in `unreadable`); keep the `.ast` names (none: log `Skipped <name>: no .ast scripts` and go on; log `Skipped <n> engine scripts (.asb) in <name>` when it had any); refuse the archive when `garbro.unsafe_names` finds any `.ast` name (log it, add those names to `unreadable`); extract only the `.ast` names in a temporary folder (`_extract`, batched by `garbro.extract_commands`; a failure puts every name in `unreadable`); for each name, a symlink or a missing file goes to `unreadable` with a log line; the rel is the name with `\` turned into `/`; a rel whose lower-cased form is already taken replaces the earlier one, logged `<rel> in <archive> replaces <earlier rel> from an earlier archive`. Then `read_one` on every taken rel in sorted order; an unreadable one is logged `VNTextPatch could not read <rel>: <message>` and named in `unreadable`. Raises `ImportFailed("", 0, "no .ast scripts in the game's .pfs archives")` when no archive held one, and `ImportFailed("", 0, f"could not read any story script: {named(unreadable)}")` when none was readable.
- Fake `.ast` format (tests only, in `helpers.py`): `render(entries: list[dict]) -> bytes` writes `astver = 2.0\r\n` then, per entry, `{\r\n`, a `name={"a","b"},\r\n` line when it has a speaker (the shape the real files use, so Task 8's name-table edit runs on it), `msg=<json.dumps(message)>\r\n`, and `}\r\n`; UTF-8. `parse(data: bytes) -> list[dict] | None` reads that back into the JSON shape (`name` for one slot, `names` for two; None for anything else). `render([])` is a stub.
- Fake VNTextPatch: `fake_artemis_vntextpatch.py`, docstring as `fake_bgi_vntextpatch.py`, importing `render`/`parse` from the helpers by path. `extractlocal <script_dir> <json_dir>`: for each `*.ast`, `parse` it; a list with entries writes `<stem>.json` (UTF-8, no BOM) and prints `Total lines: <n>`; an empty list prints `Total lines: 0` and writes nothing; None prints `No "=" found after attribute name` and writes nothing. Exit 0 in all three. `insertlocal <script_dir> <json_dir> <out_dir>`: for each script with a `<stem>.json`, when every entry's slot count matches the script's, writes `render(json entries)` to `<out_dir>/<name>`; otherwise prints `Translation type mismatch` and writes an **empty** file; exit 0 either way. A script with no JSON is copied unchanged. `FAKE_VNTEXTPATCH_SLEEP` sleeps first (Task 6's Stop test).
- Test data (invented text, in `helpers.py`): `SCENE_A` = four entries: a narration with `\r\n`, a one-slot `name`, a two-slot `names`, and a narration holding one `txruby` span; `SCENE_B` = one one-slot `exfont` message and one plain narration.

- [ ] **Step 1: Write the failing tests** in `test_extract.py`, building games with `artemis_game` and a GARbro plan as `bgi.helpers.bgi_game` does (entry names with backslashes, as GARbro lists them; entry bytes from `render`):
  - `test_reads_every_ast_one_call_each`: `game.pfs` holds `script\scene_a.ast`, `script\scene_b.ast`, `system\ui.asb`, `image\bg.png`. `scripts` keys are `["script/scene_a.ast", "script/scene_b.ast"]`, `entries` equal `SCENE_A` and `SCENE_B`, `unreadable == []`, `extractlocal` ran twice with one `.ast` each, the GARbro extract call named only the two `.ast`, and the log holds `Skipped 1 engine scripts (.asb) in game.pfs`.
  - `test_a_stub_is_read_as_empty` and `test_an_unreadable_script_costs_only_itself`: the stub's entries are `[]`; the unreadable one (`b"garbage"`) is in `unreadable` with the log line naming it and the tool's message, and the readable one is still there.
  - `test_unsafe_names_are_refused`: `..\x.ast` and `C:\x.ast` in an archive: that archive's names are in `unreadable`, nothing is written outside `work`.
  - `test_later_archive_wins`: `a.pfs` and `b.pfs` both hold `script\scene_a.ast` with different entries, and `b.pfs` also holds `Script\SCENE_A.ast`: one script remains, the last listed in `b.pfs`, and the replace line is logged.
  - `test_unlistable_archive_is_reported` (`unknown` in the plan), `test_no_ast_at_all_fails` (`ImportFailed` with `"no .ast scripts"`), `test_nothing_readable_fails` (every script garbage: `ImportFailed` naming them).
  - `test_read_one_rules` parametrized over the four outcomes of `read_one`, including a JSON that is not a list (`None`, `"cannot be read"`), with the work folder under `tmp_path / "ゲーム フォルダ"` passed through intact.
  - `test_read_entries` parametrized: valid shapes accepted; `names: []`, `names: [1]`, `name: ""`, both `name` and `names`, a missing `message`, not-JSON, a missing file give None; a BOM-prefixed valid file is accepted.
  - `test_fake_insertlocal_refuses_a_slot_change`: a script with a one-slot entry and a JSON giving it two slots writes an empty file and prints `Translation type mismatch` (pins the fake to the measured behaviour Task 8 guards against).

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/artemis/test_extract.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.engines.artemis.extract'`

- [ ] **Step 3: Implement** `read_entries`, `extract.py`, the helpers and the fake per Interfaces.

- [ ] **Step 4: Run to verify they pass**

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/artemis/adapter.py backend/app/engines/artemis/extract.py backend/tests/fake_artemis_vntextpatch.py backend/tests/engines/artemis/helpers.py backend/tests/engines/artemis/conftest.py backend/tests/engines/artemis/test_extract.py
git commit -m "feat: extract Artemis scripts with GARbro and VNTextPatch"
```

---

### Task 5: Import

**Files:**
- Modify: `backend/app/engines/artemis/adapter.py` (`import_scripts`, `NO_TEXT`)
- Test: `backend/tests/engines/artemis/test_import.py`

**Interfaces:**
- Consumes: `read_entries`, `slots`, `entry_hash`, `is_ast` (Tasks 1, 4); `markup.to_plain`, `UnknownMarkup` (Task 3); `yuris.adapter._folder_files`; `kirikiri.adapter._stage_bytes`, `_safe_relative`; `bgi.adapter.named`.
- Produces:
  - `adapter.NO_TEXT = "no .ast script holds Japanese text: this game keeps its story text outside its scripts, which Tsumugi does not read"`.
  - `ArtemisAdapter.import_scripts(...)` (base signature; `game_path`, `config`, `exclude_archives`, `encrypted`, `first_import` unused): the `.ast` rels of `_folder_files(extracted_dir)`; none raises `NeedsExtraction`. Rels are checked unique on the whole lower-cased rel (`ImportFailed(rel, 0, "duplicate script name: …")`) and with `_safe_relative`. Per rel, in sorted order: `read_entries(<rel>.json)` None puts it in `unreadable`; `[]` skips it (no file, no `ExtractedFile`); a message `to_plain` refuses puts it in `unreadable` and logs a warning `"<rel>: <UnknownMarkup message>"`. A readable script is staged at `workdir/source.new/<rel>` with its JSON beside it as `<rel>.json`, and returns `ExtractedFile(rel, sha256(bytes), messages)` where message `i` is `ExtractedMessage(i, "dialogue" if slots else "narration", slots[0] if slots else None, to_plain(message)[0], entry_hash(entry))`. Nothing staged: `ImportFailed("", 0, NO_TEXT)` when `unreadable` is empty, else `ImportFailed(unreadable[0], 0, f"could not read any story script: {named(unreadable)}")`. The stage is removed on any failure; `workdir/source` is never touched. Returns `ImportResult(files sorted by rel, False, None, sorted(unreadable))`.

- [ ] **Step 1: Write the failing tests** in `test_import.py`, with an `extracted_dir` laid out the way Task 6 writes it (`script/scene_a.ast` from `render(SCENE_A)` + `script/scene_a.ast.json`):
  - `test_imports_messages_with_slot_one_as_speaker`: scene_a gives 4 messages; the two-slot one has `speaker_raw` equal to slot 1 and `line_type` `dialogue`; the narrations have `None` and `narration`; the ruby message's `source_raw` holds `《`; `source_hash == entry_hash(entry)`; the staged files exist under `source.new/script/`.
  - `test_exfont_is_masked`: scene_b's message `source_raw` is `[T0]…[T1]`.
  - `test_stub_is_skipped_quietly`: a `[]` sidecar beside scene_a gives one `ExtractedFile` and `unreadable == []`.
  - `test_missing_or_bad_sidecar_is_unreadable` and `test_unknown_markup_is_unreadable` (a JSON message holding `[rt2]`; the warning names the script and the tag; the other script still imports).
  - `test_every_script_empty_says_no_text`: three `[]` sidecars raise `ImportFailed` whose reason is `NO_TEXT` (and not BGI's `_nothing_read` text).
  - `test_every_script_unreadable_names_them`, `test_no_ast_needs_extraction` (empty folder, and a folder of only `.json`), `test_case_clash_fails` (`script/A.ast` and `Script/a.ast`), `test_failure_leaves_source_alone` (a pre-existing `workdir/source/x` survives a failing import and `source.new` is gone).
  - `test_reimport_keeps_translations`: through `app.importer` the way `tests/engines/yuris/test_yuris_import.py` does it: import, set a translation on a line, re-import the same folder, the translation is still on that line.

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/artemis/test_import.py -v`
Expected: FAIL with `NotImplementedError`

- [ ] **Step 3: Implement** `import_scripts` per Interfaces.

- [ ] **Step 4: Run to verify they pass**

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/artemis/adapter.py backend/tests/engines/artemis/test_import.py
git commit -m "feat: import Artemis scripts with slot one as the speaker"
```

---

### Task 6: The extraction job and its route

**Files:**
- Create: `backend/app/artemis_extract.py`
- Modify: `backend/app/api/extract.py:89-94` (an `artemis` branch beside `bgi` and `yuris`)
- Test: `backend/tests/engines/artemis/test_extract_job.py`, `backend/tests/api/test_artemis_extract_job_api.py`

**Interfaces:**
- Consumes: `extract.extract_scripts`, `Extracted` (Task 4); `bgi_extract.job_runner`, `Stopped`; `yuris_extract._copy_tree`; `cxdec_extract` `_status`, `_cleanup`, `_ToolStillRunning`; `extracting._import_dump`, `_log`; `pipeline._fails_job_on_error`, `_finish_job`, `_locked_job`; `garbro.GARBRO`, `scn.VNTEXTPATCH`, `core.tools.tool_path`.
- Produces:
  - `artemis_extract.WORK = "artemis-work"`.
  - `start_artemis_extract(ctx: ProjectContext, settings: Settings) -> int`: as `start_yuris_extract`: 409 `"a run is already active"` on an interrupted or active extract job; `check_inputs`; 409 `"no .pfs archive in the game folder"` when `ArtemisAdapter(settings).identify` is False; `tool_path` for both GARbro and VNTextPatch before the job row exists (a missing tool is a `ToolMissing`, not a mid-run failure); the job row `Job(stage="extract", runner={"name": "cxdec"}, scope={}, options={"extract": True, "method": "cxdec"}, log=[])`; a daemon thread runs `run_artemis_extract`.
  - `run_artemis_extract(ctx, settings, job_id) -> None`: `run_yuris_extract`'s body with `WORK` and `_extract` swapped. `_extract` calls `extract_scripts(settings, game_path, work / "tmp", log, job_runner(ctx, job_id))`; logs `Read <n> messages from <k> scripts` (stubs counted in k) and, when any, a `guard` event `<n> could not be read: <named(...)>` with `{"unreadable": [...]}`; writes every script and its JSON (`[]` for a stub) into `work / "stage"` at its rel; returns `"cancelled"` if the job was stopped by then, else copies the stage into `dump/` with `_copy_tree` and returns `"import"`. `ImportFailed` logs `failed` with its reason and finishes `done_with_errors`.
  - Route: `if engine == 'artemis': return {'job_id': _host_action(artemis_extract.start_artemis_extract, ctx, request)}` (no `require_host_action`: it reads archives in place and writes only the project folder).

- [ ] **Step 1: Write the failing tests**, routing tools the way `tests/engines/yuris/test_yuris_extract_job.py` does (wrap `cx._run_tool`, swapping the real exe for `fake_garbro.py` when the command's first element ends with `GARbro.Console.exe`, else for `fake_artemis_vntextpatch.py`):
  - `test_extracts_into_dump_and_imports`: a game holding `script\scene_a.ast` and a stub; job ends `done`; `dump/script/scene_a.ast` and `.ast.json` exist and the stub's `.json` is `[]`; the project has scene_a's lines and one `ScriptFile`; the log holds `Read 4 messages from 2 scripts`.
  - `test_unreadable_is_reported_and_the_rest_imports`: a garbage script beside scene_a: the guard event lists it, the job ends `done` with scene_a imported.
  - `test_stop_during_garbro` and `test_stop_during_vntextpatch` (`"sleep"` in the GARbro plan, `FAKE_VNTEXTPATCH_SLEEP`): `POST .../jobs/{id}/stop` while the call runs; the tool process is gone (checked as the Yu-ris test checks it), the job is `cancelled`, `dump/` and `Project.extracted_dir` are as before, `artemis-work` is removed.
  - `test_no_ast_fails_the_job`: an archive with only `.asb`: the job ends `done_with_errors` with `no .ast scripts` in the log and nothing in `dump/`.
  - `test_refuses_without_a_pfs` and `test_refuses_while_a_run_is_active` (409s) and `test_missing_tool_is_reported_before_a_job_exists` (`ToolMissing`, no job row).
  - In `test_artemis_extract_job_api.py`: `POST /api/projects/{slug}/extract/cxdec` on an `artemis` project with host actions off answers 201 and starts `run_artemis_extract` (monkeypatched to record the call); the BGI and Yu-ris branches are unchanged.

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/artemis/test_extract_job.py tests/api/test_artemis_extract_job_api.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.artemis_extract'`

- [ ] **Step 3: Implement** `artemis_extract.py` and the route branch.

- [ ] **Step 4: Run to verify they pass**, then the whole backend suite (`-n auto`).

- [ ] **Step 5: Commit**

```bash
git add backend/app/artemis_extract.py backend/app/api/extract.py backend/tests/engines/artemis/test_extract_job.py backend/tests/api/test_artemis_extract_job_api.py
git commit -m "feat: extract an Artemis game as a job with Stop"
```

---

### Task 7: The `names` map reaches `export_scripts`

**Files:**
- Modify: `backend/app/engines/base.py` (`export_scripts`), `kirikiri/adapter.py`, `bgi/adapter.py`, `yuris/adapter.py`, `artemis/adapter.py` (signatures only), `backend/app/patching.py` (`speaker_names`, `build`)
- Test: `backend/tests/test_patching.py`

**Interfaces (produced):**
- `EngineAdapter.export_scripts(self, workdir, config, messages, out_dir, names: Mapping[str, str] | None = None) -> list[Path]`: `names` maps a Japanese name as it stands in a script to its English. Kirikiri, BGI and Yu-ris accept and ignore it. (If the Siglus plan has landed, `SiglusAdapter.export_scripts` gets the same parameter.)
- `patching.speaker_names(db: Session) -> dict[str, str]`: every `Character` whose `export_speaker(speaker_en, given_en, name_en)` is not blank maps its `name_jp` and each alias to it; then every `GlossaryEntry` with a non-blank `target_term` maps `source_term` to it, **replacing** a character entry of the same key (the glossary is the owner's explicit rendering of a variant like `少女` or `？？？`).
- `patching.build` computes `names = speaker_names(db)` in its first session and passes `names=names` to `export_scripts`.

- [ ] **Step 1: Write the failing tests** in `test_patching.py`: `test_speaker_names_maps_characters_aliases_and_glossary` (character `鈴芽` with `given_en` `Suzume` and alias `すず`, character `幸介` with no English, glossary `少女` → `Girl`, glossary `鈴芽` → `Suzu`: result is `{"鈴芽": "Suzu", "すず": "Suzume", "少女": "Girl"}`, and `幸介` is absent); `test_build_passes_the_names_map` (monkeypatch the adapter's `export_scripts` on a BGI project to record its `names` keyword: it equals `speaker_names(db)`).

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_patching.py -k "speaker_names or names_map" -v`
Expected: FAIL with `AttributeError: module 'app.patching' has no attribute 'speaker_names'`

- [ ] **Step 3: Implement** the parameter on the base and the four adapters, `speaker_names`, and the call in `build`.

- [ ] **Step 4: Run to verify they pass**, then the whole backend suite (`-n auto`): every engine's export tests unchanged.

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/base.py backend/app/engines/kirikiri/adapter.py backend/app/engines/bgi/adapter.py backend/app/engines/yuris/adapter.py backend/app/engines/artemis/adapter.py backend/app/patching.py backend/tests/test_patching.py
git commit -m "feat: hand the export a map of Japanese names to English"
```

---

### Task 8: Export with the shown-slot write and the read-back check

**Files:**
- Create: `backend/app/engines/artemis/names.py`
- Modify: `backend/app/engines/artemis/adapter.py` (`export_scripts`)
- Test: `backend/tests/engines/artemis/test_names.py`, `backend/tests/engines/artemis/test_export.py`

**Interfaces:**
- Consumes: `slots`, `entry_hash`, `read_entries` (Tasks 1, 4); `markup.to_plain`, `from_plain` (Task 3); `extract.read_one`, `extract.subprocess_run` (Task 4); `kirikiri.scn.insert` (the `insertlocal` call); `StaleExport`.
- Produces in `names.py`:
  - `NAME_LINE = re.compile(r'^name=\{((?:"[^"]*",?)+)\},\r?$', re.M)`.
  - `shown_names(source: list[str], speaker: str | None, names: Mapping[str, str]) -> tuple[list[str], str | None]`: the slots to write and, when slot 2 had no English, the Japanese left in it (for the log). `speaker` None or `source == []`: `(source, None)`. One slot: `([source[0], speaker], None)`. Two slots: `([source[0], names[source[1]]], None)` when the map has it, else `(source, source[1])`.
  - `set_names(text: str, wanted: list[list[str]]) -> str`: `wanted[i]` is the slot list for the i-th `NAME_LINE` match; each matched line is rewritten as `name={"a","b"},` keeping the line's own ending. Raises `RuntimeError` when the match count differs from `len(wanted)`, and when a slot holds `"`, `\`, `\r` or `\n` (naming the slot: the `.ast` string syntax for those is not measured).
- Produces in the adapter: `ArtemisAdapter.export_scripts(workdir, config, messages, out_dir, names=None) -> list[Path]`. `out_dir` is emptied first (removed and recreated). For each rel with messages, in sorted order:
  1. read `workdir/source/<rel>.json` (`read_entries`); for each message, an ordinal outside the entries or `entry_hash(entry) != m.source_hash` raises `StaleExport(rel)`;
  2. the entries handed to `insertlocal` keep every `name`/`names` exactly as the source had them (VNTextPatch refuses a slot-count change), and an exported message's `message` becomes `from_plain(m.body, to_plain(entry["message"])[1])`;
  3. `insertlocal` on that one script in its own temporary folders (input folder holding only `<basename>`, JSON folder only `<stem>.json`), a `CalledProcessError` becoming `RuntimeError(f"VNTextPatch failed on {rel}: …")`;
  4. the written file's text gets `set_names` with, for every entry that has a speaker in order, `shown_names(slots(entry), m.speaker, names or {})` for an exported entry and `slots(entry)` for any other; each Japanese slot 2 left is logged as a warning `"<rel> line <ordinal>: slot 2 '<japanese>' has no glossary entry or character; kept in Japanese"`;
  5. the result is written to `out_dir/<rel>` under a temporary name (folders made) and read back with `read_one(self.settings, rel, bytes, <tmp>, extract.subprocess_run)` (looked up on the module at call time): `None` raises `RuntimeError(f"cannot read back the {rel} VNTextPatch wrote: <message>")`; a different entry count, or an exported entry whose `message` or slots differ from what was asked, raises `RuntimeError(f"VNTextPatch wrote {rel} without line {ordinal}")`. Only a script that passes is renamed to `out_dir/<rel>`.
  Returns the written paths.

- [ ] **Step 1: Write the failing tests**:
  - `test_names.py`: `shown_names` for each branch (`(["鈴芽"], "Suzume", {})` → `(["鈴芽", "Suzume"], None)`; `(["鈴芽", "少女"], "Suzume", {"少女": "Girl"})` → `(["鈴芽", "Girl"], None)`; `(["玲那", "？？？"], "Rena", {})` → `(["玲那", "？？？"], "？？？")`; speaker None → source unchanged; `[]` → `[]`); `set_names` on a two-entry text with `\r\n` endings rewrites both lines and nothing else, keeps `\r\n`, raises on a count mismatch and on `'Su"zu'` and `"Su\\zu"`.
  - `test_export.py`: insertlocal routed to the fake by monkeypatching `app.engines.kirikiri.scn.run_tool` (as `tests/engines/bgi/test_export.py` does), and the read-back by monkeypatching `app.engines.artemis.extract.subprocess_run` to run the fake. Stage `source/script/scene_a.ast` (`render(SCENE_A)`) + `.json` as the import would, then:
    - `test_a_one_slot_speaker_gains_slot_two`: exporting the one-slot entry with speaker `Suzume` writes `name={"<slot 1>","Suzume"},` and the read-back has those two slots and the translated message.
    - `test_a_two_slot_speaker_keeps_slot_one_and_takes_the_glossary`: with `names={"<slot 2>": "Girl"}` slot 2 is `Girl` and slot 1 byte-for-byte the source's; without it slot 2 stays Japanese and the warning names it.
    - `test_no_speaker_keeps_the_names`: `speaker=None` leaves the slots as they were.
    - `test_markup_goes_back`: an `exfont` message exported as `[T0]Hmph![T1]` writes `[exfont size="f4"]Hmph![exfont]`; a body left holding `《reading》` writes without it.
    - `test_untouched_entries_keep_their_names`: an entry not exported keeps its slots and message.
    - `test_stale_source_refuses` (`source_hash` changed, ordinal out of range: `StaleExport`).
    - `test_an_empty_write_fails_the_build`: make the fake write the measured `Translation type mismatch` empty file (hand it a JSON whose slot count differs, by monkeypatching the sidecar step): `RuntimeError` naming the script, and `out_dir` holds no file for it.
    - `test_a_message_that_did_not_land_fails` (monkeypatch the fake to write the source unchanged): `RuntimeError` naming the line.
    - `test_a_name_it_cannot_write_fails` (speaker `'Su"zu'`): `RuntimeError` naming it, nothing in `out_dir`.

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/artemis/test_names.py tests/engines/artemis/test_export.py -v`
Expected: FAIL with `ModuleNotFoundError` / `NotImplementedError`

- [ ] **Step 3: Implement** `names.py` and `export_scripts` per Interfaces.

- [ ] **Step 4: Run to verify they pass**

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/artemis/names.py backend/app/engines/artemis/adapter.py backend/tests/engines/artemis/test_names.py backend/tests/engines/artemis/test_export.py
git commit -m "feat: export Artemis scripts with the English name in the shown slot"
```

---

### Task 9: Shared loose-file install, then Artemis build, install, uninstall

BGI's `install_patch` and `uninstall_patch` (`bgi/adapter.py:181-260`, with `_install_target`, `_is_ours`, `_sha256`, `_manifest`) move into `app/engines/loose_install.py` and learn subfolders; BGI calls them with its flat entries and behaves exactly as before (its `tests/engines/bgi/test_install.py` passes unchanged). Artemis calls them with its tree.

**Files:**
- Create: `backend/app/engines/loose_install.py`
- Modify: `backend/app/engines/bgi/adapter.py` (install and uninstall call the shared module; the moved helpers go), `backend/app/engines/artemis/adapter.py` (`build_patch`, `install_patch`, `uninstall_patch`)
- Test: `backend/tests/engines/test_loose_install.py`, `backend/tests/engines/artemis/test_install.py`

**Interfaces (produced):**
- `loose_install.FOLDER_MARK = ""`: an `installed_files` value of `""` under a key ending in `/` records a folder the install made (`{"script/": ""}`); no new column.
- `loose_install.install_target(game_path: Path, entry: str) -> Path`: BGI's `_install_target` checked **per `/`-separated part**: `garbro.unsafe_names([entry])`, a part ending in `.` or space, a part whose upper-cased stem before the first `.` is a reserved device name (`script/CON.ast` refused), and the resolved path inside `game_path`. Raises `InstallConflict`.
- `loose_install.install(files: list[tuple[str, Path]], game_path: Path, installed_files: dict[str, str] | None) -> InstallResult`: `files` is `(entry, patch file)` pairs. BGI's algorithm unchanged (check every target first, `.tsumugi-new` then `os.replace`, roll back temporaries on failure, a file byte-equal to this patch's counts as ours, remove the previous install's files this patch lacks while still ours, keep a locked one tracked), plus: each missing parent folder is created and recorded as `"<folder>/": FOLDER_MARK` (every level it made), and folder marks from the previous install are carried over. `ValueError("the patch holds no scripts; build it again")` for an empty `files`. Returns `InstallResult(f"{n} files", manifest, False, files_and_marks)` with `n` counting files only.
- `loose_install.uninstall(game_path: Path, installed_files: dict[str, str] | None) -> None`: deletes each file still ours, then removes each marked folder, deepest first, only when it exists and is empty.
- BGI: `install_patch` passes `[(script.stem, script) for script in sorted(patch.glob("*.bgi"))]`; `uninstall_patch` calls `uninstall`.
- Artemis: `build_patch(scripts_dir, out_dir, workdir)` returns `scripts_dir` when it holds any `**/*.ast`, else `RuntimeError(f"no script to install in {scripts_dir}")`. `install_patch` passes `[(p.relative_to(patch).as_posix(), p) for p in sorted(patch.rglob("*.ast"))]`; `uninstall_patch` calls `uninstall`. No DLL.

- [ ] **Step 1: Write the failing tests**:
  - `test_loose_install.py`: `test_a_nested_entry_makes_and_records_its_folder` (game without `script/`: after install `script/a.ast` exists and `installed_files` has `"script/": ""`; uninstall removes the file and the folder); `test_a_folder_the_game_had_is_never_removed` (game with `script/` and its own `script/own.ast`: no mark recorded, uninstall leaves `script/` and `own.ast`); `test_a_marked_folder_that_is_not_empty_stays` (the user put a file in it); `test_reserved_and_dotted_parts_are_refused` parametrized (`script/CON.ast`, `script/aux.txt.ast`, `script./a.ast`, `script /a.ast`, `../a.ast`: `InstallConflict`, nothing written); `test_a_reinstall_keeps_the_folder_mark` (two installs then uninstall: folder gone).
  - `artemis/test_install.py`: `test_install_copies_the_tree_and_hashes_each_file`; `test_install_refuses_a_file_that_is_not_ours`; `test_a_rebuild_with_fewer_scripts_removes_the_dropped_one`; `test_uninstall_removes_only_ours_and_the_folder_it_made`; `test_build_patch_refuses_a_folder_with_no_ast`; `test_patch_path_is_the_scripts_folder` (`patching.patch_path(build, "artemis", settings) == build / "scripts"`); `test_an_artemis_project_builds_installs_and_uninstalls` through `patching.build`, `install`, `uninstall` with the Task 8 fakes (`build/scripts/script/scene_a.ast` written; the game's `.pfs` byte-for-byte unchanged afterwards; `Project.installed_files` set then cleared; no `script/` left in the game folder).

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/test_loose_install.py tests/engines/artemis/test_install.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.engines.loose_install'`

- [ ] **Step 3: Implement** `loose_install.py` by moving BGI's code and adding the per-part check and folder marks; switch BGI to it; implement the Artemis methods.

- [ ] **Step 4: Run to verify they pass**, then `tests/engines/bgi/test_install.py` unchanged, then the whole backend suite (`-n auto`).

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/loose_install.py backend/app/engines/bgi/adapter.py backend/app/engines/artemis/adapter.py backend/tests/engines/test_loose_install.py backend/tests/engines/artemis/test_install.py
git commit -m "feat: install Artemis scripts as loose files in their archive folders"
```

---

### Task 10: Frontend and hand-off docs

**Files:**
- Modify: `frontend/src/context.ts:10-18`, `frontend/src/components/projects/GetScriptsPanel.tsx:340-351`, `frontend/src/pages/settings/TextBoxPage.tsx:153-161`, `frontend/src/pages/PatchPage.tsx:150-165`, and their comments that list "BGI or Yu-ris"; `AGENTS.md`; `docs/superpowers/plans/2026-10-23-master-plan.md`; `docs/known-limits.md`
- Test: `frontend/src/context.test.ts` (create if absent), `frontend/src/components/projects/GetScriptsPanel.test.tsx`, `frontend/src/pages/settings/TextBoxPage.test.tsx`, `frontend/src/pages/PatchPage.test.tsx`

**Interfaces:**
- `extractsByJob(engine)` is True for `bgi`, `yuris` and `artemis`.
- `GetScriptsPanel`: `if (engine === 'artemis') return <JobWays … intro={ARTEMIS_INTRO} />` with `const ARTEMIS_INTRO = "Reads the game's .pfs archives with GARbro and each story script with VNTextPatch and saves them for import, without running the game. The game folder is not changed."`
- `TextBoxPage`: the "parser settings are Kirikiri's" card shows for `bgi` and `artemis` (a small `Set`, not a second `===`).
- `PatchPage`: the "installed as loose script files" note shows for `bgi` and `artemis` (the same kind of `Set`).
- If the U3 branch (`feat/u3-projects-home`) has merged, `frontend/src/components/projects/projectList.ts` gains `artemis: 'Artemis'` in its engine labels and the engine filter offers it; add that to this task's tests.

- [ ] **Step 1: Write the failing tests**: `extractsByJob('artemis')` True and `('kirikiri')` False; `GetScriptsPanel` with engine `artemis` shows `ARTEMIS_INTRO` and the Extract with bundled tools button, and not Dump by playing or Let an agent extract; `TextBoxPage` with engine `artemis` shows the card and not the parser fields; `PatchPage` after an install on an `artemis` project shows the loose-files note.

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/context.test.ts src/components/projects/GetScriptsPanel.test.tsx src/pages/settings/TextBoxPage.test.tsx src/pages/PatchPage.test.tsx`
Expected: FAIL on the four Artemis cases

- [ ] **Step 3: Implement** per Interfaces.

- [ ] **Step 4: Verify**: the four files pass; then `npm test`, `npm run build`, `npm run lint` (only the three existing `set-state-in-effect` warnings) and `npm run e2e` all pass; the backend suite (`-n auto`) passes.

- [ ] **Step 5: Docs.**
  - `AGENTS.md`: add Artemis to "What this is" (engines and test game) and to the Architecture "Engine layer" paragraph (`engines/artemis/`: detection by a `pf6`/`pf8` `.pfs`, extraction job `app/artemis_extract.py` writing `<rel>.ast` + `.ast.json` into `dump/`, the import reads only those pairs, slot 1 is the speaker, `txruby` and `exfont` masked, the export writes English into slot 2 and reads each script back, install is loose files through `engines/loose_install.py`); "Data model and behaviour": `Project.engine` can be `artemis`, `installed_files` keys ending in `/` mark folders the install made; add "Artemis engine" under "Built, field check outstanding" with the check below; refresh "Last test counts".
  - Master plan: add the part with status built and the same check.
  - `docs/known-limits.md`: an Artemis section: a speaker name holding `"` or `\` refuses the build (the `.ast` escape is unmeasured); a slot 2 with no glossary entry stays Japanese (logged); an engine with `text_mwcolor` on loses the name colour on an English slot 2 (off in Aibeya 3); `pf2` archives are not detected; a game that ignores loose files needs the `pf8` overlay writer the spec describes, not built.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/context.ts frontend/src/context.test.ts frontend/src/components/projects/GetScriptsPanel.tsx frontend/src/components/projects/GetScriptsPanel.test.tsx frontend/src/pages/settings/TextBoxPage.tsx frontend/src/pages/settings/TextBoxPage.test.tsx frontend/src/pages/PatchPage.tsx frontend/src/pages/PatchPage.test.tsx AGENTS.md docs/superpowers/plans/2026-10-23-master-plan.md docs/known-limits.md
git commit -m "feat: Artemis in the frontend; docs: Artemis engine built"
```

---

## After the last task

Final whole-branch review, then the owner's field check (spec section "Field check"), on `E:\OFFICELOVE\[v61200] Aibeya 3\アイベヤ3`:

1. Import through the New project page: detection names Artemis, the job auto-starts, 42 scripts staged (9 stubs skipped), 6,457 lines, speakers resolve, nothing unreadable. Stop during the extraction kills GARbro or VNTextPatch.
2. Translate one script, build, install, launch: the English shows; a one-slot speaker shows its English name **with her face**; a two-slot `鈴芽` / `少女` line shows the glossary's `Girl`. If nothing shows, the loose-file install is wrong — conclude that first.
3. Untouched lines longer than 50 characters in the translated script are not re-wrapped by `insertlocal` (the spec's open builder question).
4. `aibeya3.pfs` is byte-for-byte unchanged (hash); uninstall leaves the game in Japanese with no `script\` folder left.
5. Toshiue Kanojo 2 reports `toshi_19.ast` by name and imports the rest; Real Eroge Situation 2 fails with the "keeps its story text outside its scripts" message.
