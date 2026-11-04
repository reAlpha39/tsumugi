# Artemis Lua scenarios Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An Artemis game whose story lives in `scenario/*.lua` Lua tables (Real Eroge Situation H×3) detects, extracts, imports, translates, builds and installs end to end, with speaker names left Japanese.

**Architecture:** A pure `lua_scenario.py` module reads and writes the game's generated Lua (no Lua interpreter, no new dependency) and produces the same `{"name"/"names", "message"}` entry shape every other engine already consumes, so `import_scripts` and the pipeline need no change. `pfs_archives()` stops matching the `.pfs` suffix and starts matching the name prefix plus the `pf6`/`pf8` magic, so `root.pfs.002` becomes visible. The extraction job gains a second pass that parses `scenario/*.lua` in-process instead of calling VNTextPatch. The export writes the `.lua` back from its parsed structure and reads it back, as the `.ast` export already does. The install is the shared `loose_install`.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; the bundled GARbro console (tests use a fake); React/TypeScript, Vitest for the two UI strings.

**Spec:** `docs/superpowers/specs/2026-11-06-artemis-lua-scenarios-design.md`. Read it with this plan; it holds the measurements every decision here rests on. Read `docs/superpowers/plans/2026-11-03-artemis-engine.md` too: this part extends the code it built, and its Global Constraints still apply.

## Global Constraints

- **Speaker names are never written.** The name tag's `["0"]` is a lookup key into `image/system/main/mw/name/name_<name>.png`; there is no text fallback, so an English name blanks the plate on 24,933 lines. `speaker_raw` is the name; `speaker_en`, the glossary and the characters still work everywhere except the name plate.
- **Only `scenario/*.lua` files holding a `scenario["<name>"] = {` table are read.** `.iet`, `.sli`, `.asb`, `.tbl`, `.ini` and media are never read or written. `system/*.lua` is never read (it is Lua, but it is not a scenario).
- **Scripts are UTF-8 with CRLF and no BOM.** A written script keeps both. A message is a `[[…]]` long string; `[=[` is not used in this game but the reader must refuse it rather than mis-parse it.
- **A file the reader does not fully understand is unreadable, not half-read.** One bad script costs only itself, as `toshi_19.ast` does.
- **The round trip is byte-identical.** Reading and writing 303 scripts with no translation must produce identical bytes; this is the export's proof, not a nicety.
- **`.pfs` matching is by magic, not suffix.** `*.pfs`, `*.pfs.000` … at the root or one level down, `pf6`/`pf8` only. `pf2` is still not detected. Aibeya 3, Toshiue Kanojo 2 and Real Eroge Situation 2 keep their current behaviour.
- **Kirikiri, BGI, Yu-ris and the `.ast` Artemis path must not change.** Their tests pass unchanged after every task. Do not edit `run_bgi_extract` or `run_yuris_extract`.
- Every subprocess is an argument list, never a shell. The Lua path runs **no** subprocess for text; GARbro still lists and unpacks.
- Owner's rules: tests first (RED, GREEN), each new rule or branch gets a passing and a failing test; immutable updates; small files; commit messages `<type>: <description>`; `git add` explicit paths, never `git add .` or `git commit -a`; never commit `tools/VNTextPatch/names.xml`.
- Test fixtures are invented text, never lines copied from a real game.
- UI copy: no all-caps labels, no emoji.

## Review Focus

1. **The reader's grammar.** A block with no text, a block with text and no name tag, a name tag in a different block, a choice tag (`sel_text`, `charsel_text`), `["prev"]` present and absent, a message holding `]]` inside a quoted string, a `[=[` string, a numeric-keyed vs named-keyed block, a file with two `scenario[...]` tables, a file that is valid Lua but not a scenario. Expected: every measured shape parses; anything else returns None and the script is reported unreadable by name. (Task 2)
2. **The writer's exactness.** Untouched bytes outside the message strings, CRLF preserved, a translated message holding `]]` or `\` or a quote, a message count that does not match the script, an empty translation. Expected: only the message strings differ; a count mismatch fails naming the script; the read-back proves it. (Task 3)
3. **Archive matching.** `root.pfs.002` found; `root.pfs.000` (all ogg) listed and skipped with a reason; a `pf2` split not found; Aibeya 3's single `*.pfs` unchanged; a game with both `.ast` and `.lua` imports both. (Tasks 1, 4)
4. **The job.** A `.lua` it cannot parse costs only itself; Stop mid-extraction leaves `dump/` untouched; the log says which archive held which format. (Task 5)
5. **Install and uninstall.** Loose `scenario/*.lua`, the `scenario/` folder made and recorded, uninstall removes only ours and the folder only if empty and ours. (Task 6)

---

## File Structure

| File | Responsibility |
|---|---|
| `backend/app/engines/artemis/lua_scenario.py` | pure: read a scenario `.lua` into entries, write translated entries back |
| `backend/app/engines/artemis/adapter.py` | `pfs_archives` magic matching, `.lua` in import/export/build/install, the corrected `NO_TEXT` |
| `backend/app/engines/artemis/extract.py` | the Lua pass beside the `.ast` pass |
| `backend/app/artemis_extract.py` | the job writes `.lua` + `.lua.json` pairs |
| `backend/tests/engines/artemis/test_lua_scenario.py` | the reader and writer |
| `backend/tests/engines/artemis/test_lua_adapter.py` | import, export, build, install for `.lua` |
| `backend/tests/test_artemis_extract_lua.py` | the job's Lua pass |

---

## Task 1: The spike — does a loose `scenario/*.lua` win?

The whole part rests on this. Settle it before writing code.

**Files:** none (a manual check on the owner's box)

- [ ] **Step 1:** Ask the owner to install the game (`Input\setup.exe`, default
  `Documents\自宅すたじお\リアルエロゲシチュエーション！ H×3`) and confirm it launches.
- [ ] **Step 2:** Extract `scenario\01\01_k_01.lua` from the installed copy's `root.pfs.002` with GARbro into a scratch
  folder, change one message's Japanese text to a visibly different string (any text is fine for this check), and place
  the file at `<install>\scenario\01\01_k_01.lua`, making the folders.
- [ ] **Step 3:** Launch, start the game, advance to the first scene. The changed string shows → the install can be
  loose files, continue with Task 2. It does not → **stop and report**: the install needs a `.pfs` writer, and this
  plan is re-cut before any of it is built.
- [ ] **Step 4:** Delete the scratch file and confirm the game is Japanese again.

No commit. Record the answer in the spec's "Open question" section and in the master plan.

---

## Task 2: The reader

**Files:**
- Create: `backend/app/engines/artemis/lua_scenario.py`
- Create: `backend/tests/engines/artemis/test_lua_scenario.py`

**Interfaces:**
- Produces: `read_entries(data: bytes) -> list[dict] | None` — entries in file order, `{"name": str, "message": str}`
  or `{"message": str}`; `None` when the file is not a scenario this module fully understands.
- Produces: `is_scenario(rel: str, data: bytes) -> bool` — the entry-name test the extraction uses.

- [ ] **Step 1: Write the failing tests.** Invented text only. Cover, at minimum:
  - a file with one `scenario["a"] = { [1] = { ["text"] = {[[one]]}, }, }` block;
  - a block with `["tag"] = {… [3] = {[1] = "name", ["0"] = [[Ann]], ["1"] = [[v1]]} …}` → `{"name": "Ann", …}`;
  - two name tags in one block (a character-select scene) → the first one wins, the second is not a message;
  - `sel_text` and `charsel_text` tags → each `["text"]` is an entry of its own, in tag order, after the block's own
    message;
  - `["prev"]` present and absent;
  - a file holding two `scenario[...]` tables;
  - refusals (each `None`): a `[=[` string, an unclosed `[[`, a `["text"]` that is not a `{[[…]]}` table, a file with no
    `scenario[` at all, a block whose `["text"]` holds two strings;
  - `is_scenario` true for `scenario/01/a.lua`, false for `system/first.iet` and `system/csv.lua`.
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/engines/artemis/test_lua_scenario.py`. Expect
  collection failure / ImportError (RED).
- [ ] **Step 3: Implement `read_entries`.** A small hand-written scanner over the measured grammar: skip whitespace and
  `\r\n`, match `scenario["<name>"] = {`, then numbered blocks `[<n>] = { … }`, within a block the `["text"]` key and
  the `["tag"]` key, and within a tag table the numbered sub-tables with their `[1] = "<tag>"` name and their
  `["0"]`/`["text"]` attributes. Strings are `"…"` with backslash escapes or `[[…]]`; anything else is a refusal. No
  recursion into `["prev"]` beyond skipping it.
- [ ] **Step 4:** Run the tests. Expect GREEN.
- [ ] **Step 5:** Run the reader over the real game as an offline probe (no commit of the output): extract
  `scenario/*.lua` from `root.pfs.002`, run `read_entries` on all 303, and record in the commit message how many parsed,
  the entry total (32,084 messages + 72 choices expected), and any file that returned `None`. Any refusal on a real
  script is a bug in the reader, not in the game.
- [ ] **Step 6: Commit.** `git add backend/app/engines/artemis/lua_scenario.py backend/tests/engines/artemis/test_lua_scenario.py`
  then `git commit -m "feat: read Artemis scenario Lua into entries"`.

---

## Task 3: The writer

**Files:**
- Modify: `backend/app/engines/artemis/lua_scenario.py`
- Modify: `backend/tests/engines/artemis/test_lua_scenario.py`

**Interfaces:**
- Produces: `write_script(data: bytes, messages: list[str]) -> bytes` — the same file with the i-th entry's message
  string replaced by `messages[i]`, everything else byte-identical. Raises `ValueError` when the count does not match.

- [ ] **Step 1: Write the failing tests:**
  - a file read with no changes and written back with its own messages → **byte-identical** (including CRLF);
  - one message replaced → only that string differs, every other byte identical;
  - a replacement holding `]]` → written inside `[[…]]` only if it cannot close the string; a replacement that would
    break a long string (holds `]]` or ends in `]`) is refused with `ValueError`, naming the entry;
  - a replacement holding `"` or `\` → unaffected, they are literal inside `[[…]]`;
  - a count that is too short or too long → `ValueError`.
- [ ] **Step 2:** Run the tests. Expect RED.
- [ ] **Step 3: Implement `write_script`.** The reader does not keep byte spans (Task 2 shipped `read_entries`
  returning entries only), so the writer re-scans the same grammar and collects each message string's span itself. Both
  functions then walk one shared scanner, so the spans cannot drift from what `read_entries` reports. Splice the new
  text into the spans from the end backwards, so no offset shifts.
- [ ] **Step 4:** Run the tests. Expect GREEN.
- [ ] **Step 5:** Offline round trip on the real game: read + write all 303 scripts unchanged and compare hashes;
  every one must be identical. Record the result in the commit message.
- [ ] **Step 6: Commit.** `git commit -m "feat: write translated Artemis scenario Lua"`.

**Note for the implementer:** a replacement that ends in `]` would make `…]]` read as a closing bracket, so refuse it
as the brief says. `read_entries` and `write_script` must agree on what a message is: a `write_script` given the
entries of a file it cannot fully parse must raise rather than write a partial file.

---

## Task 4: Archive matching and the corrected message

**Files:**
- Modify: `backend/app/engines/artemis/adapter.py` (`pfs_archives`, `NO_TEXT`)
- Modify: `backend/tests/engines/artemis/test_adapter.py` (or the file holding the current `pfs_archives` tests)

- [ ] **Step 1: Write the failing tests:**
  - `root.pfs.002` with `pf6` magic is returned by `pfs_archives`; `root.pfs.000` too;
  - a `*.pfs.000` with `pf2` magic is not;
  - a file named `notes.pfs` with no magic is not;
  - the existing Aibeya 3 case (one `*.pfs`) is unchanged;
  - `NO_TEXT` no longer says "keeps its story text outside its scripts" and names the per-language layout instead.
- [ ] **Step 2:** Run them. Expect RED.
- [ ] **Step 3: Implement.** `pfs_archives` matches a name whose `.pfs` part appears as a suffix or is followed only by
  `.` and digits, and keeps `_has_magic`. Rewrite `NO_TEXT` to: `"no .ast script in a layout Tsumugi reads: this
  game's .ast files hold their text in per-language tables (text[N].ja), which VNTextPatch cannot read"`.
- [ ] **Step 4:** Run the whole Artemis test folder. Expect GREEN, and the existing `.ast` tests unchanged.
- [ ] **Step 5: Commit.** `git commit -m "fix: match Artemis pfs splits by magic, and say what an unreadable ast layout is"`.

---

## Task 5: The extraction job's Lua pass

**Files:**
- Modify: `backend/app/engines/artemis/extract.py`
- Modify: `backend/app/artemis_extract.py`
- Create: `backend/tests/test_artemis_extract_lua.py`

**Interfaces:**
- Consumes: `lua_scenario.read_entries`, `lua_scenario.is_scenario`.
- Produces: `Extracted.scripts` / `.entries` keys for `.lua` rels beside the `.ast` ones (same dicts, no new field).

- [ ] **Step 1: Write the failing tests** with the fake GARbro:
  - an archive listing `scenario/01/a.lua` and no `.ast` → the script is extracted, parsed, and its entries land in
    `Extracted.entries` under `scenario/01/a.lua`;
  - the same archive also listing `system/csv.lua` → that entry is **not** extracted (it is not under `scenario/`);
  - a `scenario/*.lua` the reader refuses → named in `unreadable`, the other scripts still staged;
  - an archive with neither `.ast` nor `scenario/*.lua` → logged as skipped, not a failure;
  - a game with both → both kinds staged.
- [ ] **Step 2:** Run them. Expect RED.
- [ ] **Step 3: Implement.** In `extract_scripts`, after the `.ast` list: `lua = [name for name in names if
  is_scenario(name)]`; extract them with the same GARbro batching; parse each with `read_entries`; stage the raw bytes
  and the entries. The `.lua` rels go through the same `taken`/`rels` later-archive-wins bookkeeping. In
  `artemis_extract._write_stage`, a `.lua` writes `<rel>` + `<rel>.json` exactly as an `.ast` does.
- [ ] **Step 4:** Run the tests plus the whole Artemis and extract test folders. Expect GREEN.
- [ ] **Step 5:** Offline probe over ssh on the real game: run `extract_scripts` against the installed folder and
  record the staged count (303 expected), the entry total (32,156 = 32,084 + 72), and anything unreadable.
- [ ] **Step 6: Commit.** `git commit -m "feat: extract Artemis scenario Lua in the extraction job"`.

---

## Task 6: Import, export, build and install

**Files:**
- Modify: `backend/app/engines/artemis/adapter.py`
- Create: `backend/tests/engines/artemis/test_lua_adapter.py`

- [ ] **Step 1: Write the failing tests:**
  - **import**: a `dump/` holding `scenario/01/a.lua` + `a.lua.json` imports its entries as lines, with `speaker_raw`
    set from `name` and empty for narration; a `.lua` with no sidecar is `unreadable`; a sidecar of `[]` is skipped;
    a folder holding only `.lua` does not raise `NeedsExtraction`.
  - **export**: given translated messages, the written script differs only in those strings; a translation holding
    `]]` fails the build naming the line; the read-back compares every entry.
  - **build**: a folder holding only `.lua` is a valid patch (currently `build_patch` globs `**/*.ast` and would raise).
  - **install/uninstall**: `scenario/01/a.lua` lands at that path, `scenario/` is recorded as made, uninstall removes
    it; a pre-existing `scenario/` is never removed; a file that is not ours is not overwritten.
- [ ] **Step 2:** Run them. Expect RED.
- [ ] **Step 3: Implement.** `import_scripts` accepts `.lua` rels beside `.ast` (via `is_scenario`/the sidecar suffix);
  `export_scripts` routes a `.lua` rel to `lua_scenario.write_script` instead of `_write_one`; `build_patch` globs
  `**/*.ast` and `**/*.lua` and raises only when both are empty; `install_patch`/`uninstall_patch` glob both suffixes.
  `is_sidecar` returns True for `.ast` and `.lua`.
- [ ] **Step 4:** Run the whole backend suite `-n auto`. Expect the known failures only (see AGENTS.md).
- [ ] **Step 5: Commit.** `git commit -m "feat: import, export and install Artemis scenario Lua"`.

---

## Task 7: The two UI strings

**Files:**
- Modify: `frontend/src/components/setup/GetScriptsPanel.tsx` (the Artemis intro copy) and any test asserting it

- [ ] **Step 1:** Find the Artemis copy and the "parser settings are Kirikiri's" card; extend the Artemis intro to say
  its scripts are either `.ast` scenes or `scenario/*.lua`, both through the same button.
- [ ] **Step 2:** Update the tests, run `npm test` and `npm run build`.
- [ ] **Step 3: Commit.** `git commit -m "docs: the Artemis intro covers scenario Lua"`.

---

## Task 8: Docs and the field-check list

**Files:**
- Modify: `docs/handoff-detail.md`, `docs/known-limits.md`, `docs/superpowers/plans/2026-10-23-master-plan.md`, `AGENTS.md`

- [ ] **Step 1:** Master plan: a new part section (this one) with the measurements and the decision that names stay
  Japanese, and the field-check list.
- [ ] **Step 2:** `known-limits.md`: the name plate is Japanese (and why), `.lua` scenes are not re-wrapped, a `.lua`
  the reader refuses is unreadable, Real Eroge Situation 2 stays unsupported and why.
- [ ] **Step 3:** `handoff-detail.md`: the new file's behaviour and the measured numbers.
- [ ] **Step 4:** `AGENTS.md`: the Artemis paragraph gains the Lua format, and project state gains the new project.
- [ ] **Step 5: Commit.** `git commit -m "docs: Artemis scenario Lua"`.

---

## Field check

On the installed `リアルエロゲシチュエーション！ H×3`, the owner's steps (the spec's list): detected and staged, one
script translated and showing in game with a Japanese name plate and English choices, uninstall clean, `root.pfs.002`
hash unchanged, Aibeya 3 unaffected, Real Eroge Situation 2 failing with the corrected message.
