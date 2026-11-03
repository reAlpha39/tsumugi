# Artemis part 1: detect, extract, import Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An Artemis game is detected, its `script\*.ast` scenes are extracted by an Extract with bundled tools job (GARbro, then VNTextPatch one script per call, with a live log and Stop), and the import turns each scene into `Line` rows, so an Artemis project can be translated. Export, Build, Install, Uninstall and the speaker-slot write are part 2.

**Architecture:** A new `app/engines/artemis/` package holds the adapter (detection, import, part-2 refusals), a pure markup module (`txruby` ruby and the `exfont` tag) and the extraction (GARbro list and extract, then `extractlocal` per script, behind a `run(command, cwd)` callback, the shape of `engines/bgi/extract.py`). `app/artemis_extract.py` is the job (the shape of `app/yuris_extract.py`, reusing `bgi_extract.job_runner`, `Stopped` and `yuris_extract._copy_tree`). `POST /extract/cxdec` picks it by engine. The import reads `<rel>.ast` + `<rel>.ast.json` pairs from `extracted_dir` and runs no subprocess. Two adapter classmethods, `plain_text()` and `nothing_to_extract()`, replace the engine-name tests in `patching.collect_exports` and `engines.extraction_refusal`.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; the bundled GARbro console and VNTextPatch (tests use fakes); React/TypeScript, Vitest for Task 7.

**Spec:** `docs/superpowers/specs/2026-11-03-artemis-engine-design.md` (as of commit 0aeedb2). Read it with this plan. Read `docs/superpowers/plans/2026-11-03-x7-yuris-extract-job.md` too: the job copies its shape.

## Global Constraints

- Part 1 only: Detection, Extract, Import, plumbing, frontend. `export_scripts` and `build_patch` raise `RuntimeError(PART_TWO)` (the build route answers 424 with the message); `install_patch` and `uninstall_patch` raise `ValueError(PART_TWO)` (`_host_action` answers 422). Nothing writes to the game folder.
- `ArtemisAdapter`: `engine_name()` `"artemis"`, `writes_cp932()` False (scripts are UTF-8), `plain_text()` True, `is_sidecar(rel)` True for `.ast` (case-insensitive), `patch_filename()` `""`, registered in `ADAPTERS` **last** (a folder holding a `.xp3`, `.arc` or `.ypf` keeps its earlier engine; if the Siglus plan has landed, Artemis goes after `SiglusAdapter`).
- Detection: an `.exe` in the folder root **and** a `*.pfs` at the root or one level down whose first three bytes are `pf6` or `pf8`. `aibeya3.pfs.000` and up are not `*.pfs` and are never read. `pf2` is not detected.
- Only `.ast` entries are read. `.asb`, `.lua`, `.tbl`, `.ini` and media are never extracted.
- VNTextPatch's Artemis JSON, measured on all 51 Aibeya 3 scripts: a list of objects with a string `message` and either no speaker, `"name": "<str>"`, or `"names": ["<slot 1>", "<slot 2>"]` (4,092 one-slot, 23 two-slot, 2,342 none, 6,457 messages). Breaks inside a message are `\r\n`. The file is UTF-8 without a BOM, named `<stem>.json`. A stub scene prints `Total lines: 0` and writes no JSON; both exit 0.
- Inline tags in messages, measured: `[txruby text="<reading>"]<base>[txruby]` (47) and `[exfont size="<s>"]…[exfont]` (3). Nothing else.
- `speaker_raw` is **slot 1** (the identity; the game keys faces and voices by it). The shown slot is part 2's concern.
- Every subprocess is an argument list, never a shell, run through `bgi_extract.job_runner` so Stop kills it (`app/core/proc.py`).
- Owner's rules: tests first (RED, GREEN), each new rule or branch gets a passing and a failing test; immutable updates; small files; commit messages `<type>: <description>`; `git add` explicit paths, never `git add .` or `git commit -a`; never commit `tools/VNTextPatch/names.xml`.
- Kirikiri, BGI and Yu-ris behaviour must not change. Do not edit `run_bgi_extract` or `run_yuris_extract`.
- Test fixtures are invented text, never lines copied from a real game.
- UI copy (Task 7): no all-caps labels, no emoji.

## Review Focus

1. **Speaker slot shapes.** `names` with two slots, `name` as a string, neither, and malformed (`names: []`, a non-string slot, `name` and `names` both present). Expected: slot 1 is `speaker_raw`, `line_type` `dialogue` only with a speaker, and a malformed entry makes that one script unreadable rather than importing a wrong speaker. (Tasks 1, 5)
2. **Markup the masks do not know.** A tag other than `txruby`/`exfont`, an unclosed `[txruby …]`, a reading holding `]`, a bare `[` or `]`. Expected: the script is reported unreadable with the tag named in the log; `exfont` survives as `[Tn]`; a known message round-trips through `to_plain`/`from_plain` byte for byte. (Tasks 3, 5)
3. **A game with no Japanese text** (Real Eroge Situation 2: every script `[]`), and a mix of stubs and unreadable scripts. Expected: all-stub fails the import with `NO_TEXT`, not BGI's "nothing read"; stubs beside readable scripts are skipped silently; unreadable-only names them. (Task 5)
4. **Stop mid-GARbro and mid-VNTextPatch.** Expected: the tool process dies, no further call starts, job `cancelled`, `dump/` and `extracted_dir` unchanged, work folder removed. (Task 6)
5. **Entry names from the archive.** Backslash separators (`script\a.ast`), an unsafe name (`..\x.ast`, `C:\x.ast`), two names differing only in case (`script\A.ast` and `Script\a.ast`), the same name in two archives, a game path with a space and Japanese (`ゲーム フォルダ`). Expected: `/`-separated rels, unsafe names reported and never written, a case clash resolved later-wins with a log line, the path passed intact. (Task 4)

---

## File Structure

| File | Responsibility |
|---|---|
| `backend/app/engines/artemis/__init__.py` | empty |
| `backend/app/engines/artemis/adapter.py` | `ArtemisAdapter`, detection, entry helpers, import, part-2 refusals |
| `backend/app/engines/artemis/markup.py` | pure: message to masked view and back |
| `backend/app/engines/artemis/extract.py` | GARbro list and extract, `extractlocal` per script, behind a `run` callback |
| `backend/app/artemis_extract.py` | the extraction job |
| `backend/tests/fake_artemis_vntextpatch.py` | fake VNTextPatch for `.ast` |
| `backend/tests/fixtures/artemis/` | invented `.ast` + `.json` pairs and a README |
| `backend/tests/engines/artemis/` | `__init__.py`, `helpers.py`, `conftest.py` and one test file per task |

---

### Task 1: Adapter facts, detection, registry, part-2 refusals

**Files:**
- Create: `backend/app/engines/artemis/__init__.py`, `backend/app/engines/artemis/adapter.py` (`import_scripts` raises `NotImplementedError` until Task 5)
- Modify: `backend/app/engines/__init__.py` (ADAPTERS), `backend/app/dumping.py:17` (`SCRIPT_SUFFIXES` gains `".ast"`)
- Test: `backend/tests/engines/artemis/__init__.py`, `backend/tests/engines/artemis/helpers.py`, `backend/tests/engines/artemis/test_plumbing.py` (all new), `backend/tests/test_patching.py` (the `writes_cp932` test near line 172), `backend/tests/api/test_patch_api.py`

**Interfaces (produced):**
- `adapter.PFS_MAGICS = (b"pf6", b"pf8")`.
- `adapter.PART_TWO = "Artemis builds arrive in part 2 of the Artemis engine; this version imports and translates an Artemis game but cannot build a patch yet"`.
- `adapter.pfs_archives(game_path: Path) -> list[Path]`: every `*.pfs` (suffix compared case-insensitively) at the root and one level down whose first three bytes are in `PFS_MAGICS`, sorted by path. A file that cannot be opened is skipped, as `bgi._is_bgi_archive` does.
- `adapter.is_ast(rel: str) -> bool`: `rel.lower().endswith(".ast")`.
- `adapter.slots(entry: dict) -> list[str]`: `entry["names"]` when present, `[entry["name"]]` when `name` is present, else `[]`. No validation here (Task 5's `read_entries` validates).
- `adapter.entry_hash(entry: dict) -> str`: SHA-1 hex of `json.dumps([slots(entry) or None, entry["message"]], ensure_ascii=False)` as UTF-8. Part 2's stale check compares against this, so it is over the raw message, not the masked view.
- `ArtemisAdapter(settings)`: `identify` is `bool(pfs_archives(game_path)) and any(p.suffix.lower() == ".exe" for p in game_path.iterdir())`; facts as in Global Constraints.
- `export_scripts`, `build_patch` raise `RuntimeError(PART_TWO)`; `install_patch`, `uninstall_patch` raise `ValueError(PART_TWO)`. Same parameter lists as the base class.
- Test helper `helpers.artemis_game(folder: Path, *, archive="game.pfs", magic=b"pf8", sub="") -> Path`: writes `game.exe` (`b"MZ"`) at `folder` and `folder/sub/archive` starting with `magic`, returns `folder`.

- [ ] **Step 1: Write the failing tests** in `test_plumbing.py`:
  - `test_identify` parametrized: exe + `game.pfs` (`pf8`) True; `pf6` True; archive in `data/` one level down True; two levels down False; `GAME.PFS` True; `pf2` False; `game.pfs.000` only False; `.pfs` without an exe False; exe only False.
  - `test_pfs_archives_sorted_and_magic_checked`: `b.pfs` and `a.pfs` (`pf8`) and `c.pfs` (`xyz`) give `[a.pfs, b.pfs]`.
  - `test_adapter_facts`: `engine_name() == "artemis"`, `writes_cp932() is False`, `patch_filename() == ""`, `is_sidecar("script/a.ast")` and `("A.AST")` True, `is_sidecar("a.ast.json")` and `("system/ui.asb")` False.
  - `test_registered_last`: `ADAPTERS[-1] is ArtemisAdapter`; `BY_ENGINE["artemis"] is ArtemisAdapter`; `detect()` on a folder with `data.xp3` (built as `conftest._kirikiri_game`) plus an exe and `game.pfs` is Kirikiri; on an Artemis-only folder is `ArtemisAdapter`.
  - `test_slots_and_hash`: `slots({"message": "a"}) == []`, `slots({"name": "鈴", "message": "a"}) == ["鈴"]`, `slots({"names": ["鈴", "少女"], "message": "a"}) == ["鈴", "少女"]`; `entry_hash` differs between those three and between two messages, and equals itself for equal input.
  - `test_part_two_methods_refuse`: `export_scripts(tmp, {}, {}, tmp/"o")` and `build_patch(tmp, tmp, tmp)` raise `RuntimeError` matching `"part 2"`; `install_patch(...)` and `uninstall_patch(...)` raise `ValueError` matching `"part 2"`.
  - `test_dump_counts_ast`: `dumping.count_scripts` on a folder holding `script/a.ast` and `script/a.ast.json` is 1.
  Also: in `tests/test_patching.py` add `assert ArtemisAdapter.writes_cp932() is False` beside the Yu-ris line (the loop already pins that every adapter declares it); in `tests/api/test_patch_api.py` add `test_build_on_an_artemis_project_says_part_two` (create the project through `POST /api/projects` on `artemis_game(...)` with `game_exe` `game.exe`, then `POST /patch/build`: status 424, `detail` contains `"part 2"`).

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/artemis/test_plumbing.py tests/test_patching.py tests/api/test_patch_api.py -k "artemis or Artemis or writes_cp932 or identify or pfs or slots or part_two or dump_counts or registered" -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.engines.artemis'`

- [ ] **Step 3: Implement** the package and adapter per Interfaces, append `ArtemisAdapter` to `ADAPTERS`, add `".ast"` to `SCRIPT_SUFFIXES`. `plain_text` is declared in Task 2; leave it out here.

- [ ] **Step 4: Run them to verify they pass**, then the whole backend suite (`-n auto`) to confirm nothing else moved.

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/artemis/__init__.py backend/app/engines/artemis/adapter.py backend/app/engines/__init__.py backend/app/dumping.py backend/tests/engines/artemis/__init__.py backend/tests/engines/artemis/helpers.py backend/tests/engines/artemis/test_plumbing.py backend/tests/test_patching.py backend/tests/api/test_patch_api.py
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
- `extraction_refusal(engine)` becomes `BY_ENGINE.get(engine, KirikiriAdapter).nothing_to_extract()`; same signature and docstring purpose.

- [ ] **Step 1: Write the failing tests**:
  - In `test_patching.py`: `test_every_adapter_declares_plain_text_and_nothing_to_extract` (loop over `ADAPTERS`: both names in `cls.__dict__`; `plain_text()` is False, True, False, True for Kirikiri, BGI, Yu-ris, Artemis). `test_an_artemis_export_is_plain_text`: an `artemis` project (built like `yuris_project`, `ScriptFile` `script/a.ast`) with one accepted line whose translation is `"a [[b]] c"` and `chars_per_line` 46; `collect_exports(db, project, ArtemisAdapter(settings))["script/a.ast"][0].body == "a [b] c"`; with `chars_per_line` set to 10, the translation `"one two three four"` exports joined with `"\r\n"` and holds no `"[r]"`.
  - In `test_bgi_extract_refused.py`: `test_an_artemis_project_refuses_the_dump_and_the_agent` (the Yu-ris test with engine `"artemis"`: 409 with `extraction_refusal("artemis")`, no job, no DLL), and in `test_only_kirikiri_is_offered_kirikiri_extraction` add `extraction_refusal("artemis") == ARTEMIS_NOTHING_TO_EXTRACT` and that it contains `"Artemis"` and `"Extract with bundled tools"`; `extraction_refusal("nope")` is None.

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
- `from_plain(view: str, tokens: tuple[str, ...]) -> str`: `[Tn]` back to `tokens[n]` (an out-of-range `n` is left as it stands), and every `《…》` dropped (the engine would draw it over English). Part 2's export uses it.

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
- Create: `backend/app/engines/artemis/extract.py`, `backend/tests/fake_artemis_vntextpatch.py`, `backend/tests/fixtures/artemis/README.md`, `scene_a.ast` + `scene_a.json`, `scene_b.ast` + `scene_b.json`
- Test: `backend/tests/engines/artemis/conftest.py` (the `tools` fixture, as `tests/engines/bgi/conftest.py`), `backend/tests/engines/artemis/test_extract.py`

**Interfaces:**
- Consumes: `bgi.extract._list`, `_extract`, `_local`, `subprocess_run`, `Run`, `Log`; `garbro.unsafe_names`, `garbro.extract_commands`; `kirikiri.scn.VNTEXTPATCH`; `adapter.pfs_archives`, `adapter.is_ast` (Task 1); `adapter.read_entries` (produced here, used by Task 5).
- Produces:
  - `adapter.read_entries(path: Path) -> list[dict] | None` (in `adapter.py`, so the import shares it): the JSON's entries, or None when the file is missing, is not UTF-8 JSON (`utf-8-sig`), or is not a list of dicts each holding a string `message` and at most one of `name` (a non-empty string) or `names` (a list of one or more non-empty strings).
  - `extract.TOTAL_LINES = "Total lines:"`.
  - `@dataclass(frozen=True) class Extracted`: `scripts: dict[str, bytes]` (every readable `.ast` by `/`-separated rel, stubs included), `entries: dict[str, list[dict]]` (same keys; `[]` for a stub), `unreadable: list[str]` (sorted rels or archive names).
  - `extract.read_one(settings: Settings, rel: str, data: bytes, work: Path, run: Run) -> tuple[list[dict] | None, str]`: writes `data` as `<tmp>/script/<basename>` (keeping `.ast`: `extractlocal` reads by extension), runs `[VNTextPatch.exe, "extractlocal", <script dir>, <json dir>]` with both folders created first, and returns: the JSON's entries when `<json dir>/<stem>.json` exists and `read_entries` accepts it; `(None, "VNTextPatch wrote a JSON that cannot be read")` when it exists and is refused; `([], "")` when there is no JSON, the exit is 0 and the output holds `TOTAL_LINES`; otherwise `(None, <the last non-blank output line, or "VNTextPatch could not read it">)`.
  - `extract.extract_scripts(settings: Settings, game_path: Path, work: Path, log: Log, run: Run = subprocess_run) -> Extracted`. Per archive of `pfs_archives(game_path)`, in order: list it (`_list`; None logs `Could not list <name>; its scripts are reported unread` and puts the archive name in `unreadable`); keep the `.ast` names (none: log `Skipped <name>: no .ast scripts` and go on; log `Skipped <n> engine scripts (.asb) in <name>` when it had any); refuse the archive when `garbro.unsafe_names` finds any `.ast` name (log it, add those names to `unreadable`); extract only the `.ast` names in a temporary folder (`_extract`, batched by `garbro.extract_commands`; a failure puts every name in `unreadable`); for each name, a symlink or a missing file goes to `unreadable` with a log line; the rel is the name with `\` turned into `/`; a rel already taken under the same lower-cased key is replaced by the later one with the log line `<rel> in <archive> replaces <earlier rel> from an earlier archive`. Then `read_one` on every taken rel in sorted order; an unreadable one is logged `VNTextPatch could not read <rel>: <message>` and named in `unreadable`. Raises `ImportFailed("", 0, "no .ast scripts in the game's .pfs archives")` when no archive held one, and `ImportFailed("", 0, f"could not read any story script: {bgi.adapter.named(unreadable)}")` when none was readable.
- Fake: `fake_artemis_vntextpatch.py extractlocal <script_dir> <json_dir>`, docstring as `fake_bgi_vntextpatch.py`. For each `*.ast` (case-insensitive) in `script_dir`: bytes equal to a fixture `.ast` in `FAKE_VNTEXTPATCH_KNOWN` write that fixture's `.json` as `<stem>.json` (UTF-8, no BOM) and print `Total lines: <n>`; bytes equal to `b"astver = 2.0\r\n-- EMPTY"` print `Total lines: 0` and write nothing; anything else prints `No "=" found after attribute name` and writes nothing. Exit 0 in all three (the real tool exits 0 for the stub; the plan does not rely on the exit for the unreadable case). `FAKE_VNTEXTPATCH_SLEEP` sleeps first (Task 6's Stop test).
- Fixtures (invented text): `scene_a.json` holds one narration with `\r\n`, one one-slot `name`, one two-slot `names`, one `txruby` span; `scene_b.json` one `exfont` message and one plain message. The `.ast` files are short invented `astver = 2.0` texts whose only job is to be byte-distinct. README says where the JSON shapes come from (the measured VNTextPatch output, spec section Measured) and that the text is invented.

- [ ] **Step 1: Write the failing tests** in `test_extract.py`, building games with `artemis_game` and a GARbro plan as `bgi.helpers.bgi_game` does (entry names with backslashes, as GARbro lists them):
  - `test_reads_every_ast_one_call_each`: `game.pfs` holds `script\scene_a.ast`, `script\scene_b.ast`, `system\ui.asb`, `image\bg.png`. `scripts` keys are `["script/scene_a.ast", "script/scene_b.ast"]`, `entries` equal the fixture JSON, `unreadable == []`, `extractlocal` ran twice with one `.ast` each, the GARbro extract call named only the two `.ast`, and the log holds `Skipped 1 engine scripts (.asb) in game.pfs`.
  - `test_a_stub_is_read_as_empty` and `test_an_unreadable_script_costs_only_itself`: the stub's entries are `[]`; the unreadable one is in `unreadable` with the log line naming it and the tool's message, and the readable one is still there.
  - `test_unsafe_names_are_refused`: `..\x.ast` and `C:\x.ast` in an archive: that archive's names are in `unreadable`, nothing is written outside `work`.
  - `test_later_archive_wins`: `a.pfs` and `b.pfs` both hold `script\scene_a.ast` with different bytes, and `b.pfs` holds `Script\SCENE_A.ast` too: one script remains, from `b.pfs`, and the replace line is logged.
  - `test_unlistable_archive_is_reported` (`unknown` in the plan) and `test_no_ast_at_all_fails` (`ImportFailed` with `"no .ast scripts"`), `test_nothing_readable_fails` (every script broken: `ImportFailed` naming them).
  - `test_read_one_rules` parametrized over the four outcomes of `read_one`, including a JSON the tool wrote that is not a list (`None`, `"cannot be read"`), and a game folder under `tmp_path / "ゲーム フォルダ"` passed through intact.
  - `test_read_entries` parametrized: valid shapes accepted; `names: []`, `names: [1]`, `name: ""`, both `name` and `names`, a missing `message`, a BOM-prefixed valid file (accepted), not-JSON, missing file (None).

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/artemis/test_extract.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.engines.artemis.extract'`

- [ ] **Step 3: Implement** `read_entries`, `extract.py`, the fake and the fixtures per Interfaces.

- [ ] **Step 4: Run to verify they pass**

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/artemis/adapter.py backend/app/engines/artemis/extract.py backend/tests/fake_artemis_vntextpatch.py backend/tests/fixtures/artemis backend/tests/engines/artemis/conftest.py backend/tests/engines/artemis/test_extract.py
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
  - `ArtemisAdapter.import_scripts(...)` (base signature; `game_path`, `config`, `exclude_archives`, `encrypted`, `first_import` unused): the `.ast` rels of `_folder_files(extracted_dir)`; none raises `NeedsExtraction`. Rels are checked unique on the whole lower-cased rel (`ImportFailed(rel, 0, "duplicate script name: …")`) and with `_safe_relative`. Per rel, in sorted order: `read_entries(<rel>.json)` None puts it in `unreadable`; `[]` skips it (no file, no `ExtractedFile`); a message `to_plain` refuses puts it in `unreadable` and logs a warning `"<rel>: <UnknownMarkup message>"`. A readable script is staged at `workdir/source.new/<rel>` with its JSON beside it as `<rel>.json`, and returns `ExtractedFile(rel, sha256(bytes), messages)` where message `i` is `ExtractedMessage(i, "dialogue" if slots else "narration", slots[0] or None, to_plain(message)[0], entry_hash(entry))`. Nothing staged: `ImportFailed("", 0, NO_TEXT)` when `unreadable` is empty, else `ImportFailed(unreadable[0], 0, f"could not read any story script: {named(unreadable)}")`. The stage is removed on any failure; `workdir/source` is never touched. Returns `ImportResult(files sorted by rel, False, None, sorted(unreadable))`.

- [ ] **Step 1: Write the failing tests** in `test_import.py`, with an `extracted_dir` laid out the way Task 6 writes it (`script/scene_a.ast` + `script/scene_a.ast.json` from the fixtures):
  - `test_imports_messages_with_slot_one_as_speaker`: scene_a gives 4 messages; the two-slot one has `speaker_raw` equal to slot 1 and `line_type` `dialogue`; the narration has `None` and `narration`; the ruby message's `source_raw` holds `《`; `source_hash == entry_hash(entry)`; the staged files exist under `source.new/script/`.
  - `test_exfont_is_masked`: scene_b's message `source_raw` is `[T0]…[T1]`.
  - `test_stub_is_skipped_quietly`: a `[]` sidecar beside scene_a gives one `ExtractedFile` and `unreadable == []`.
  - `test_missing_or_bad_sidecar_is_unreadable` and `test_unknown_markup_is_unreadable` (a JSON message holding `[rt2]`; the warning names the script and the tag; the other script still imports).
  - `test_every_script_empty_says_no_text`: three `[]` sidecars raise `ImportFailed` whose reason is `NO_TEXT` (and not BGI's `_nothing_read` text).
  - `test_every_script_unreadable_names_them`, `test_no_ast_needs_extraction` (empty folder and folder of only `.json`), `test_case_clash_fails` (`script/A.ast` and `Script/a.ast`), `test_failure_leaves_source_alone` (a pre-existing `workdir/source/x` survives a failing import and `source.new` is gone).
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
  - `test_unreadable_is_reported_and_the_rest_imports`: a broken script beside scene_a: the guard event lists it, the job ends `done` with scene_a imported.
  - `test_stop_during_garbro` and `test_stop_during_vntextpatch` (`"sleep"` in the GARbro plan, `FAKE_VNTEXTPATCH_SLEEP`): `POST .../jobs/{id}/stop` while the call runs; the tool process is gone (`cxdec_process` as the Yu-ris test checks it), the job is `cancelled`, `dump/` and `Project.extracted_dir` are as before, `artemis-work` is removed.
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

### Task 7: Frontend and hand-off docs

**Files:**
- Modify: `frontend/src/context.ts:10-18`, `frontend/src/components/projects/GetScriptsPanel.tsx:340-351`, `frontend/src/pages/settings/TextBoxPage.tsx:153-161`, and their comments that list "BGI or Yu-ris"; `AGENTS.md`; `docs/superpowers/plans/2026-10-23-master-plan.md`
- Test: `frontend/src/context.test.ts` (create if absent), `frontend/src/components/projects/GetScriptsPanel.test.tsx`, `frontend/src/pages/settings/TextBoxPage.test.tsx`

**Interfaces:**
- `extractsByJob(engine)` is True for `bgi`, `yuris` and `artemis`.
- `GetScriptsPanel`: `if (engine === 'artemis') return <JobWays … intro={ARTEMIS_INTRO} />` with `const ARTEMIS_INTRO = "Reads the game's .pfs archives with GARbro and each story script with VNTextPatch and saves them for import, without running the game. The game folder is not changed."`
- `TextBoxPage`: the "parser settings are Kirikiri's" card shows for `bgi` and `artemis` (a small `Set`, not a second `===`).
- If the U3 branch (`feat/u3-projects-home`) has merged, `frontend/src/components/projects/projectList.ts` gains `artemis: 'Artemis'` in its engine labels and the engine filter offers it; add that to this task's tests.
- `PatchPage`'s loose-file note is part 2's.

- [ ] **Step 1: Write the failing tests**: `extractsByJob('artemis')` True and `('kirikiri')` False; `GetScriptsPanel` with engine `artemis` shows the `ARTEMIS_INTRO` text and the Extract with bundled tools button, and not Dump by playing or Let an agent extract; `TextBoxPage` with engine `artemis` shows the card and not the parser fields.

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/context.test.ts src/components/projects/GetScriptsPanel.test.tsx src/pages/settings/TextBoxPage.test.tsx`
Expected: FAIL on the three Artemis cases

- [ ] **Step 3: Implement** per Interfaces.

- [ ] **Step 4: Verify**: the three files pass; then `npm test`, `npm run build`, `npm run lint` (only the three existing `set-state-in-effect` warnings) and `npm run e2e` all pass.

- [ ] **Step 5: Docs.** In `AGENTS.md`: add Artemis to "What this is" (engines), to the Architecture "Engine layer" paragraph (`engines/artemis/`: detection by a `pf6`/`pf8` `.pfs`, extraction job `app/artemis_extract.py` writing `<rel>.ast` + `.ast.json` into `dump/`, import reads only those pairs, slot 1 is the speaker, `txruby` and `exfont` masked), add "Artemis part 1" under "Built, field check outstanding" with the check below, and refresh "Last test counts". In the master plan, add the part with status built and the same check.

Field check (owner's box, from the spec): import `E:\OFFICELOVE\[v61200] Aibeya 3\アイベヤ3` through the New project page: detection names Artemis, the job auto-starts, 42 scripts staged (9 stubs skipped), 6,457 lines, speakers resolve, nothing unreadable; Stop during the extraction kills GARbro or VNTextPatch; Toshiue Kanojo 2 reports `toshi_19.ast` by name and imports the rest; Real Eroge Situation 2 fails with the "keeps its story text outside its scripts" message.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/context.ts frontend/src/context.test.ts frontend/src/components/projects/GetScriptsPanel.tsx frontend/src/components/projects/GetScriptsPanel.test.tsx frontend/src/pages/settings/TextBoxPage.tsx frontend/src/pages/settings/TextBoxPage.test.tsx AGENTS.md docs/superpowers/plans/2026-10-23-master-plan.md
git commit -m "feat: offer Extract with bundled tools for an Artemis project"
```

---

## After the last task

Final whole-branch review, then the owner's field check above. Part 2 (export with the slot-2 write and read-back check, build, loose-file install with the tree, uninstall, `PatchPage`'s note) gets its own plan; it replaces Task 1's part-2 refusals and deletes the tests that pin them.
