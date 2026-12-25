# Yu-ris Scripts in Python Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Import and Build of a Yu-ris game run in our own Python instead of VNTextPatch, with the same entries, and every
written script is checked against its source before Build finishes.

**Architecture:** One new module, `engines/yuris/script.py`, reads a `.ybn` (its sections, its entries and the places
their text is stored), rebuilds it with new texts, and checks the result. The extraction, the import and the export
call it. The archive code, Install and Uninstall do not change.

**Tech Stack:** Python 3.12 standard library, pytest. One text in the frontend.

**Spec:** `docs/superpowers/specs/2026-12-25-yuris-python-scripts-design.md` (approved by the owner 2026-12-25). Letters
A to G below are its decisions.

**Branch:** `feat/yuris-python-scripts`, in the worktree `.claude/worktrees/yuris-python`. Another session works on AdvHD
at the same time, in its own worktree.

## Global Constraints

- No new dependency. No script or text from a game goes into the repo; tests build their own `.ybn`.
- Entries must equal VNTextPatch's: same order, same `name`, same `message`. Otherwise stored translations lose their
  lines. The hash (`_hash(name, message)`) keeps using the entry's own name, never the cleaned speaker.
- These stay importable from where they are, because AdvHD, Artemis, Siglus and others use them: `_nowrap_settings`,
  `_inside`, `_copy_in_place`, `_sha256`, `_is_ours`, `_folder_files`, `_hash`, `NOTHING_TO_EXTRACT` in
  `yuris/adapter.py`; `_copy_tree` in `yuris_extract.py`. Grep `app` and `tests` before you remove any other name.
- `script.py` raises only `ScriptError` for bad data, and never loops on it.
- The build route maps `StaleExport` to 409 and `RuntimeError` to 424.
- Working throwaway code, which passed on all 745 real scripts, is in
  `/Users/spica/code/oss/game-translator/.superpowers/ybn-check/` (git-ignored): `ybnx.py` (sections), `read_py.py`
  (entries), `writer.py` (rebuild), `self.py` (slots, `raw`, `cut`, `put`), `verify.py` (settings rule, jump rule). Use
  its algorithms; write clean, typed code in files under 400 lines.
- Backend tests: from the worktree's `backend/`, `/Users/spica/code/oss/game-translator/backend/.venv/bin/python -m
  pytest`, written `pytest` below. The four Siglus `...differently_spelled_record` tests, and those that need
  `siglus-ssu`, fail on `main` too.
- Run `/verify` right before every commit that holds code; not before a commit of only docs or tests.
- Commit messages `<type>: <description>`. Never commit `tools/VNTextPatch/names.xml`. Do not push.

## Review Focus

- A game whose speaker tags have no `【】` (`脩平「…」`, no name list): the tag stays in the written line and is still the
  speaker (Tasks 1, 2).
- A line whose speaker is the variable and whose sentence holds it too: the tag stays, only the sentence is replaced
  (Task 2).
- A project imported before this change, with VNTextPatch's JSON in `source/`: Build works with no new import (Task 4).
- A build refused on its second script leaves nothing in `build/scripts/` for Install (Task 4).
- Stop pressed while the scripts are read, now that no tool runs there: the job ends `cancelled`, `dump/` is untouched
  (Task 3).

## File map

| File | Holds |
|---|---|
| `backend/app/engines/yuris/script.py` (new) | reading, entries, writing, the check |
| `backend/tests/helpers/ybn.py` (new) | `build_ysc`, `build_ybn`, `story` |
| `backend/tests/engines/yuris/test_script.py`, `test_script_write.py` (new) | the module |
| `backend/app/engines/yuris/extract.py`, `backend/app/yuris_extract.py` | extraction without a tool |
| `backend/app/engines/yuris/adapter.py` | import (speakers) and export through `script.py` |
| `backend/app/patching.py` | the digest, and the voice code taken off before wrapping |
| `backend/app/translation/speakers.py` | the empty tag is never named |
| Deleted (Task 4) | `yuris/ystb.py`, `test_ystb.py`, `tests/fake_yuris_vntextpatch.py`, the Yu-ris half of `fakes.py` |

---

### Task 1: Read a script

**Files:** Create `backend/app/engines/yuris/script.py`, `backend/tests/helpers/ybn.py`,
`backend/tests/engines/yuris/test_script.py`

**Interfaces — produces, in `script.py`:**

```python
class ScriptError(ValueError): ...              # str(e) is the reason shown to the owner

class Attr(NamedTuple):
    id: int; type: int; size: int; offset: int
    value: bytes | None                          # None for a number: a jump or a RETURNCODE

class Command(NamedTuple):
    name: str; attrs: range                      # indexes into Script.attrs

class Script(NamedTuple):
    blob: bytes; key: bytes; commands: tuple[Command, ...]; attrs: tuple[Attr, ...]

class Entry(NamedTuple):
    kind: str                                    # "text", "choice", "name" (a name-list call) or "string"
    slots: tuple[int, ...]                       # the attributes that hold it, in order
    name: str | None; message: str               # as VNTextPatch's JSON

def command_names(ysc: bytes) -> tuple[str, ...]
def read(blob: bytes, names: Sequence[str]) -> Script
def entries(script: Script) -> tuple[Entry, ...]
def as_json(found: Iterable[Entry]) -> list[dict]        # {"name", "message"}; no "name" key when None
def listed_names(scripts: Iterable[Script]) -> frozenset[str]   # first argument of every ES.CHAR.NAME call
def speaker(name: str | None, listed: Collection[str]) -> str | None
CODE: re.Pattern                                 # a voice code: r"[A-Za-z0-9]+_[A-Za-z0-9]+_\d+_\d\d"
```

**And in `tests/helpers/ybn.py`:**

```python
NAMES = ("WORD", "_", "RETURNCODE", "GOSUB", "LET", "IF", "ELSE", "IFEND", "LOOP", "CG", "RETURN")
def build_ysc(names=NAMES) -> bytes
def text(s) -> bytes          # a WORD value: cp932, "\r\n" stored as EF F0
def const(s) -> tuple         # a string constant: 4D, u16 length, quoted, `\` escaped
def var(n=1) -> tuple         # `$v<n>`, a type 3 value that is no string constant
def rowbreak() -> tuple       # ($v[239]+$v[240]), the game's own break expression (33 bytes; see read_py.chars)
def jump(target) -> object    # IF/ELSE/LOOP number: size = target command, offset = its value position
def build_ybn(commands: list[tuple[str, list]], key=b"\x60\x5e\x41\x4a", names=NAMES) -> bytes
def story(entries: list[dict]) -> bytes   # one WORD + RETURNCODE per entry, `name「message」` when it has a name
```

Rules the tests pin:

- Layout: header `<4s7I`: magic `YSTB`, version, command count, commands size (count x 4), descriptors size (x 12),
  values size, line-numbers size, 0. Then the four sections, each XORed with the 4-byte key, whose phase starts again
  in each section. The key is bytes 8 to 12 of the descriptor section. A command is `id, attr count, 0, 0`; a descriptor
  `<HHII` id, type, size, offset.
- Numbers: every attribute of `RETURNCODE`; attributes after the first of `IF`, `ELSE`, `LOOP`.
- `read` checks only that every size and offset lies inside the file. Values that are not in order are read like any
  others: VNTextPatch reads such scripts (42 of 6,277 on the box), and refusing them would orphan their lines. Task 2
  refuses to write them.
- No descriptors: no entries, and `read` does not look up a command name (its commands cannot be decoded without a key).
- Entries as in `read_py.groups` and `read_py.entries`. `self.py`'s `slots` shows which attributes belong to one.
- `speaker`: the name without its voice code. With a name list in the game, a name that is neither `【…】` nor in the list
  is no speaker (`None`); with no name list, every name is one. `None` stays `None`.

- [x] **Step 1: Write the failing tests** in `test_script.py`. Each builds its script with the helper:
  - `test_a_story_line_gives_its_name_and_message`: `WORD 【脩平】「おはよう」` gives
    `[{"name": "【脩平】", "message": "おはよう"}]`; `『…』` the same; `【脩平】（……）` gives message `（……）`.
  - `test_a_line_in_several_pieces_is_one_entry`: `WORD 一`, `_ rowbreak()`, `WORD 二`, `RETURNCODE` gives one entry
    `一\r\n二` with three slots.
  - `test_a_variable_speaker_gives_an_empty_tag`: `WORD 【`, `_ var()`, `WORD 】「うん」` gives name `【】`.
  - `test_choices_names_and_strings_each_give_entries`: `GOSUB "ES.SEL.SET"` with two texts and `""` gives two `choice`;
    `GOSUB "es.CHAR.NAME", "【脩平】", "【脩平】", ""` gives two `name`; `LET var(), "確認"` gives one `string`;
    `LET var(), "abc"` none; another `GOSUB` none.
  - `test_a_constant_is_unescaped`: `"a\\\\b\\n「"` in the file gives `a\b\r\n「`.
  - `test_a_script_with_no_values_has_no_entries`: commands with zero attributes, `names=()`.
  - `test_what_cannot_be_read_says_so`, parametrized: not `YSTB`; cut in the middle of each section; a command id past
    the names; more attributes than descriptors; a value outside its section; `b""`. Each raises `ScriptError`.
  - `test_values_out_of_order_are_still_read`: two values swapped in the section, both entries right.
  - `test_command_names_reads_the_list` and one for a cut list (`ScriptError`).
  - `test_speaker`, parametrized: `KOH_strt_010000000100_00【こはる】` gives `【こはる】`; `よちよち` with list
    `{"【こはる】"}` gives `None`; `脩平` with an empty list gives `脩平`; `【】` gives `【】`.
- [x] **Step 2:** `pytest tests/engines/yuris/test_script.py`. Expected: FAIL, no module `script`.
- [x] **Step 3:** Implement. Check every offset and size against the bytes present before slicing.
- [x] **Step 4:** The same command. Expected: PASS.
- [x] **Step 5:** `/verify`, then commit `feat: read Yu-ris scripts in Python`.

---

### Task 2: Write a script and check it

**Files:** Modify `backend/app/engines/yuris/script.py` (or put the writing half in `script_write.py` when the file
would pass 400 lines); create `backend/tests/engines/yuris/test_script_write.py`

**Interfaces — consumes Task 1's; produces:**

```python
class Written(NamedTuple):
    blob: bytes
    skipped: tuple[int, ...]     # indexes of entries with a text that were left as they are: blank ones and settings
    unnamed: tuple[str, ...]     # name-list names left in Japanese
    dropped: tuple[int, ...]     # entries whose variable inside the sentence was dropped (D)

def write(script: Script, texts: Mapping[int, str], shown: Mapping[str, str], listed: Collection[str]) -> Written
def check(source: Script, blob: bytes, changed: Mapping[int, bytes]) -> None   # raises ScriptError
```

`texts` maps an entry's index to its English, rows separated by `\r\n`. `shown` maps a Japanese name to the English to
show, without brackets. `write` calls `check` on its own result before it returns.

Rules:

- **Rebuild (B).** Values are joined in order; each value's offset is worked out again; the offset of an `IF`, `ELSE` or
  `LOOP` number moves with the value position it named (`writer.rebuild`). A `RETURNCODE` descriptor stays the same
  bytes: its size is a message number and its offset is 0. Only the values size changes in the header. First, a rebuild
  with nothing changed must equal `script.blob`, else `ScriptError("it cannot be written back unchanged")`. Values that
  do not follow each other from 0 to the end of the section give the same error.
- **The sentence (C, D).** Join the slots' shown text (a variable adds nothing) and find the sentence in it: between the
  opening and closing mark when the entry has a name, else after a leading voice code. The slots it touches are those
  that overlap it, and variables or empty slots at a position from its start to its end. Slots before and after stay the
  same bytes. The new text goes, with the bytes that stood before and after the sentence in the first and last touched
  slot, into the first touched slot if that holds text or a constant, else into the first touched slot that holds
  plain text, else the first constant. Every other touched slot becomes `b""`. Work in bytes, not decoded text
  (`self.cut`), so a broken byte pair outside the sentence is kept.
- **An expression takes an expression.** A type 3 slot gets a whole string constant (escaped, `\` doubled, a quote sign
  that does not occur in the text) or `b""`.
- A start that is no speaker (`speaker(name, listed)` is `None` though the entry has a name) belongs to the sentence.
- **Breaks:** `EF F0` in `text` entries and in strings with a voice code; a space in every other string and in choices.
- **Voice code:** the file part stays; its last two digits become `00` when the line is written.
- **Not written twice:** a leading voice code; one outer `（…）` or `(…)` when the source has `（…）`; one pair of
  straight or curly double quotes around the whole text of a `「」` or `『』` line, when no other such quote is inside.
- **Left as they are:** an entry with only spaces and breaks; every `name` entry in `texts`; a `string` entry with no
  kana or kanji, or that names a font (`ゴシック` or `明朝` in it), or whose text in `【】` is a listed name.
- **Names:** for each `ES.CHAR.NAME` call, look up its first argument in `shown`, then the same without its brackets.
  Found: the second argument becomes the constant `【English】` (its own brackets; none when it has none). Not found: the
  first argument goes into `unnamed`, unless it holds no kana or kanji.
- **Check (F):** read `blob` again with `read`'s sections (not the writer's map). Commands, line numbers, header (but for
  the values size), attribute ids, types and sizes of numbers equal the source; each value is `changed[i]` or the
  source's; each changed type 3 value is empty or one whole string constant; a `RETURNCODE` descriptor is the source's.
  For the numbers of `IF`, `ELSE` and `LOOP`, with `pos[c]` the value position where command `c` starts: three rules
  are possible for an offset, `pos[size]` (the command its size names), `pos[c + 1]` (after its own condition, not
  `pos[c]`) and 0. Several can hold at once, so at least one that held in the source must hold in `blob`.

- [x] **Step 1: Write the failing tests** in `test_script_write.py`:
  - `test_nothing_changed_gives_the_same_bytes` for a script with every command of the helper.
  - `test_only_the_sentence_changes`, parametrized over source line, English and shown text after writing (read back with
    `entries` and the raw first slot): `【脩平】『やだ』`; `【脩平】「「え」と言った」`; `【脩平】（……）` with `(Hmm.)`;
    `【脩平】「うん」` with `"Yes."`, and with `"A" and "B"` (kept); narration; `脩平「うん」` with no name list.
  - `test_two_rows_become_one_and_three`: a two-row line in three slots written with one row and with three.
  - `test_a_variable_speaker_keeps_its_tag`, also when the sentence holds the variable.
  - `test_a_variable_in_the_sentence_is_dropped`: at its start, in its middle, at its end; the first touched slot is the
    variable in the first case, and stays an empty expression.
  - `test_a_voice_code_keeps_its_file_and_loses_its_length`, with and without a speaker, two rows giving `EF F0`.
  - `test_a_choice_takes_a_space_for_a_break`.
  - `test_settings_are_not_written`: `《`, `ＭＳ ゴシック`, `ユイ` with `【ユイ】` listed; each index in `skipped`.
  - `test_a_blank_entry_is_not_written`: two variables with a break between them.
  - `test_the_shown_name_is_english`: second argument `【Shuhei】`, first unchanged, lookup with and without brackets,
    `【男の子】` without English in `unnamed`.
  - `test_the_first_value_can_be_translated`: a string constant as the very first value; the result reads back.
  - `test_jumps_follow_their_command`: `IF` / `ELSE` / `LOOP` around a line that grows; each jump still names its
    command's value position; one whose offset is its own position and one that is 0 keep their rule.
  - `test_a_message_number_past_the_last_command_is_kept`: `RETURNCODE` with number 9999 in a script of five commands.
  - `test_values_out_of_order_are_not_written`: `ScriptError`, "cannot be written back unchanged".
  - `test_a_backslash_and_quotes_survive_in_a_constant`.
  - `test_check_refuses`, parametrized: one changed byte in another value, in a command, in a line number; a jump off by
    one; plain text in an expression slot. Each raises `ScriptError`.
- [x] **Step 2:** `pytest tests/engines/yuris/test_script_write.py`. Expected: FAIL.
- [x] **Step 3:** Implement.
- [x] **Step 4:** Both test files. Expected: PASS.
- [x] **Step 5:** `/verify`, commit `feat: write Yu-ris scripts in Python, each checked against its source`.

---

### Task 3: Extraction and import

**Files:** Modify `backend/app/engines/yuris/extract.py`, `backend/app/yuris_extract.py`,
`backend/app/engines/yuris/adapter.py` (import half), `backend/app/translation/speakers.py`, `backend/tests/helpers/ypf.py`,
`frontend/src/components/projects/GetScriptsPanel.tsx:359`; tests `test_yuris_extract.py`, `test_yuris_extract_job.py`,
`test_yuris_import.py`, `tests/api/test_yuris_extract_job_api.py`, `tests/api/test_projects_api.py`, and the speaker
naming tests

**Interfaces:** `extract_scripts(game_path, exclude_archives, log) -> Extracted` (no settings, work folder or `run`).
`Extracted` keeps its fields. `_messages(raw, rel="", listed=frozenset())` in the adapter.

- `extract_scripts` reads each script with `script.read` and `entries`. A `ScriptError` puts it in `unreadable` with the
  log line `Could not read <rel>: <reason>`. A command list that cannot be read is an `ImportFailed` naming it.
- The job no longer needs `tool_path`, `job_runner` or a scratch folder. It looks for Stop before the copy into `dump/`,
  as today.
- The import still reads the JSON beside each script. It also reads the scripts, for the name list; one that raises
  `ScriptError` is `unreadable`, as one with no JSON. `speaker_raw = speaker(entry name, listed)`; `line_type` stays
  `dialogue` when the entry has a name; the hash uses the entry's own name.
- `unnamed_tags` leaves out a tag that is only empty brackets (`【】`), so no run asks about it. The Reference list, which
  uses `characters.unassigned_speakers`, still shows it.
- `YURIS_INTRO` becomes "Reads the game's .ypf archives directly and saves each story script for import, without running
  the game. The game folder is not changed."

- `test_yuris_export.py` still runs on the old export until Task 4. Keep what it needs of the old test helpers
  (`fake_ystb`, an import from a folder written by hand with its JSON) so the whole suite is green at this commit.

- [x] **Step 1: Tests first.** Move the existing ones onto `tests/helpers/ybn.py` (`story`, `build_ysc`), drop those that
  only describe the tool (one call per script, a failing tool, the 600 s timeout, the missing tool being 424), and add:
  - `test_a_script_with_no_values_is_read_and_empty`: not in `unreadable`, an empty sidecar.
  - `test_the_job_runs_no_program`: `subprocess.Popen` and `subprocess.run` raise; the job ends `done`.
  - `test_stop_before_the_copy_leaves_dump`: Stop set while the scripts are read; status `cancelled`, `dump/` as before.
  - `test_the_speaker_has_no_voice_code`, `test_ordinary_text_before_a_bracket_is_no_speaker`: the hash equals
    `_hash(entry name, message)`.
  - `test_the_empty_tag_is_never_asked_about` in the speaker naming tests, for `unnamed_tags` and one `name_speakers` run.
- [x] **Step 2:** Run them. Expected: FAIL.
- [x] **Step 3:** Implement.
- [x] **Step 4:** `pytest tests/engines/yuris tests/api/test_yuris_extract_job_api.py tests/api/test_projects_api.py
  tests/translation -n auto`, `npx vitest run src/components/projects` in `frontend/`. Expected: PASS.
- [x] **Step 5:** `/verify`, commit `feat: Yu-ris extraction and import without VNTextPatch`.

---

### Task 4: Build

**Files:** Modify `backend/app/engines/yuris/adapter.py`, `backend/app/patching.py`; tests `test_yuris_export.py`,
`tests/test_patching.py`; delete `yuris/ystb.py`, `test_ystb.py`, `tests/fake_yuris_vntextpatch.py`, and from
`tests/fakes.py` and `tests/helpers/ypf.py` what only Yu-ris used (AdvHD and Artemis have their own fakes; check)

**Export rules:**

- For each script with messages, and for each script with a name-list call when `names` gives one of its names English:
  read `source/<rel>` and its JSON. Entries that differ from the JSON, an ordinal outside them, or a hash that does not
  match raise `StaleExport(rel)`. A `ScriptError` becomes `RuntimeError(f"{rel}: {reason}")`.
- Body to text: `[r]` is a row break and `[[` a `[`, in one pass, so `[[r]` stays the text `[r]`.
- `shown` is `names` through `encoding.exportable`. A name that is used and still cannot be stored in cp932 refuses the
  build: `RuntimeError('the English name "Søren" for 【…】 has a letter Shift-JIS cannot store')`. `reads_speaker_names`
  returns `True`. `ExportMessage.speaker` is not used.
- All scripts are written and checked in memory first; then the files are saved. No text written in any script raises
  `RuntimeError("nothing to export")`, also when a name was.
- `logger.info` lines: the names left in Japanese, the translated strings left out, the lines whose variable was dropped,
  each with its script and ordinal.
- `_nowrap_settings` stays in the adapter for Artemis and AdvHD, with its docstring saying so; `_insert`,
  `_sidecar_entries`, `_check_written` and the module docstring's VNTextPatch paragraphs go.

**`patching.py`:** the digest of a `yuris` project also holds every `ScriptFile`'s path and `source_sha256` (the script
with the name list may have no translated line). In `collect_exports`, a `yuris` message loses its leading voice code
(`script.CODE`) before it is wrapped.

- [x] **Step 1: Tests first.** Rewrite `test_yuris_export.py` on the new helper. Keep the tests of `build_patch`,
  `validate_encoding` and the failed tool copy. Add:
  - `test_a_script_keeps_every_line_nobody_translated`: `『』`, a nested quote, a variable speaker and a path with
    backslashes beside one translated line; all other values are the same bytes.
  - `test_the_name_list_is_written_though_none_of_its_lines_is_translated`, `test_names_alone_are_no_patch`,
    `test_a_name_shift_jis_cannot_store_refuses_the_build`, `test_a_name_loses_its_accent` (`Yūka` shows `Yuka`).
  - `test_a_stale_json_is_refused` (the JSON has one other message).
  - `test_a_refused_build_leaves_no_script`: the second of two scripts is broken; the folder holds no `.ybn`.
  - `test_a_json_from_before_builds`: a `source/` with VNTextPatch's JSON formatting (indented, BOM).
  - `test_the_export_runs_no_program`.
  - in `test_patching.py`: a renamed character and a changed name-list script each change the digest; a line that starts
    with a voice code is wrapped without it.
- [x] **Step 2:** Run them. Expected: FAIL.
- [x] **Step 3:** Implement, then delete the old code and fakes. `grep -rn "ystb\|fake_ybn\|fake_yuris" backend` finds
  nothing.
- [x] **Step 4:** `pytest -n auto` (whole backend). Expected: only the failures `main` has.
- [x] **Step 5:** `/verify`, commit `feat: Yu-ris builds without VNTextPatch`.

---

### Task 5: Gate on Windows, then docs

Done in the main session, on copies in `%TEMP%\ybn-check`, never through `open_db` on a live project.

- [x] Old and new code give the same JSON for every script of both archives (32,914 entries).
- [x] An import of each project's copy keeps every line: 0 orphaned. The speakers change only as in decision E.
- [x] A build of each copy with a text in every line, and one with only amanee's 21 lines: every changed value read with
  `ybnx.py` holds the intended text, every other value is the source's, and `extractlocal` reads the typed story lines.
- [x] In the game copies, with the product's own patch: a story scene of each game, a system dialog of amanee, and a
  voice-code string of three rows through the game's own routine (`yst00162` commands 1767 to 1794, which cuts the
  string before it prints it). This one blocks the merge.
- [x] Clean up: the scheduled task `ybn-drive` (made again for the run from `ybn-drive.xml`) and both game copies.
- [x] `docs/known-limits.md` (round trip, re-wrap, unreadable script, row width; new: choices left of the middle, phone
  pictures, ruby marks, the dropped variable, amanee's two rows), `tools/README.md:46`, `AGENTS.md`.
