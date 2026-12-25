# AdvHD `.ws2` in Python Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Import and Build of AdvHD games run in our own Python instead of VNTextPatch, with the same entries, and every
written script is checked against its source before Build finishes.

**Architecture:** A new `engines/advhd/ws2.py` reads a script instruction by instruction with an editable operand table,
writes it by copying every byte except changed strings and moved addresses, and checks the result. The import reads the
`.ws2` files itself and picks the game's reader. The extraction job only unpacks archives.

**Tech Stack:** Python 3.12 standard library, pytest. No frontend change.

**Spec:** `docs/superpowers/specs/2026-12-25-advhd-python-scripts-design.md` (approved by the owner 2026-12-25)

**Branch:** `feat/advhd-python-scripts` from `main` (`d7856b8b` or later), in a worktree: other sessions commit in this
checkout. Neither the spec nor this plan is committed yet, so the branch's first commit adds both
(`docs: AdvHD .ws2 in Python, spec and plan`).

## Global Constraints

- No new dependency. No script or text from a game goes into the repo; tests build their own `.ws2`.
- Entries must equal VNTextPatch's: same order, same name, same message. Otherwise stored translations lose their lines.
- `source_hash` stays `scn.entry_hash(name, message)` over the raw entry: message with CR LF breaks, before `markup.to_plain`.
- A `.ws2` in `dump/` and `source/` is the decoded payload (`arc.parse_arc`). Its last 8 bytes are stored plainly in the
  archive, so there they are scrambled; `arc.encrypt` turns them back.
- Bad data raises only `Ws2Error`, and never loops.
- The build route maps `StaleExport` to 409 and `RuntimeError` to 424. An export refusal starts with the script's name.
- Throwaway code that passed on all 639 real scripts is in `/Users/spica/code/oss/game-translator/.superpowers/ws2-check/`
  (git-ignored): `ws2x.py` (`decode`), `rt.py` (`slots`, `entries`, `write`), `compare.py` (`diff`), `six.py`,
  `engine_table.py` with `exe.py`, `tables.json`. Use its algorithms; write clean, typed code.
- Leave `yuris/adapter.py` alone: another session is changing it.
- Run backend tests from the worktree's `backend/` with
  `/Users/spica/code/oss/game-translator/backend/.venv/bin/python -m pytest`, written `pytest` below. The four Siglus
  `...differently_spelled_record` tests, and those that need `siglus-ssu`, fail on `main` too.
- Run `/verify` right before every commit that holds code; not before a commit of only docs or tests.
- Commit messages `<type>: <description>`. Never commit `tools/VNTextPatch/names.xml`. Ask the owner before pushing.

## Review Focus

- A project imported before this change, with old `.ws2.json` files in `source/`: Build works with no new import (Task 3).
- A build refused on its second script: nothing is left for Install to take (Task 3).
- A new game where every script holds an unknown opcode: the import's error names a script and the opcode (Task 3).
- A translation with `—` or `é`, in a cp932 game and in a UTF-16 game (Task 2).
- A translation that ends in `%` or in `%abc`, right before the script's own `%K%P` (Task 2).

## File map

| File | Holds |
|---|---|
| `backend/app/engines/advhd/ws2.py` (new) | reading, writing and checking one script |
| `backend/app/engines/advhd/opcodes_table.json` (new) | operand shapes for versions 1, 2 and 3 |
| `backend/app/engines/advhd/reader.py` | `READERS` and `choose_reader`; everything about VNTextPatch goes |
| `backend/app/engines/advhd/adapter.py` | import from the `.ws2` files; broken archives refused |
| `backend/app/engines/advhd/export.py` | writes and checks through `ws2.py` |
| `backend/app/engines/advhd/extract.py`, `backend/app/advhd_extract.py` | unpack archives, no tool call |
| `backend/tests/engines/advhd/helpers.py` | `build_ws2` beside `build_arc` |
| `backend/tests/engines/advhd/test_ws2.py` (new) | the format |
| `tools/ws2_opcodes.py` (new) | prints a game program's own table beside ours |
| Deleted | `tests/engines/advhd/{fake_tool,conftest,test_bundled_opcode}.py`, `tests/fake_advhd_vntextpatch.py`, `tests/fake_advhd_readers.py`, `tests/fixtures/advhd/` |

---

### Task 1: Read a script, and pick the game's reader

**Files:**
- Create: `backend/app/engines/advhd/ws2.py`, `backend/app/engines/advhd/opcodes_table.json`
- Modify: `backend/app/engines/advhd/reader.py` (add `choose_reader`; the old functions stay until Task 4),
  `backend/tests/engines/advhd/helpers.py`
- Test: `backend/tests/engines/advhd/test_ws2.py` (new), `backend/tests/engines/advhd/test_reader.py`

**Interfaces:**
- Produces, in `ws2.py`:

```python
CHOICE = -1                                  # the code of one choice inside a choice screen (0x0F)
class Ws2Error(ValueError): ...              # str(e) is the reason shown to the owner
class Operand(NamedTuple): kind: str; at: int; value: int | bytes      # bytes for "s" (without its end) and "f"
class Op(NamedTuple): at: int; code: int; operands: tuple[Operand, ...]
class Text(NamedTuple): op: int; operand: int; before: str; shown: str; after: str
class Entry(NamedTuple): name: Text | None; message: Text
class Script(NamedTuple): data: bytes; reader: str; ops: tuple[Op, ...]; entries: tuple[Entry, ...]
def read(data: bytes, reader: str) -> Script
```

- Produces, in `reader.py`: `choose_reader(scripts: Mapping[str, bytes], stored: str | None) -> str`. The best key wins:
  scripts read that have an entry, then `reader == stored`, then scripts read at all, then the order of `READERS`. It
  always returns a name; `scripts` is never empty.
- Produces, in `helpers.py`: `build_ws2(*items, reader="cp932-3", counts=None) -> bytes`, the decoded form `dump/` holds.
  Items: `name("%LC少女")`, `message("「お」%K%P")`, `choices(("はい", to("a")), ("いいえ", to("b")))`, `op(0x02, to("a"))`,
  `label("a")`. `to("end")` is the end of the code. `counts` replaces the two numbers at the end.

**The table.** `{"1": {"00": "…"}, "2": …, "3": …}`, keys two upper-case hex digits, from `tables.json`. Letters: `b` u8,
`h` u16, `i` u32 number, `a` u32 address, `f` float, `s` string, `x*` a u8 count and that many `x`. Changes, version 3
only: `E6` is `aa`; `8C`, `8D`, `8E` go; add `6D` `sffbbb`, `89` `sff`, `8A` `ssbbb`, `91` empty, `A0` `ffff`, `A1` empty,
`AA` `hbbfffffhf`, `AB` `hbb`, `AC` empty, `B4` `ssbb`, `B6` `sf`, `B7` `sf`.

**Where text sits.** `14` operand 2 (message), `15` operand 0 (name), a choice's operand 1. A choice is `hsbh` followed by
one whole instruction, its jump, which is an `Op` of its own.

- [ ] **Step 1: Write the failing tests**

```python
STORY = (name("%LC少女"), message("「おはよう」\\n朝%K%P"), name(""), message("地の文%K"), label("a"), op(0x02, to("a")), op(0xFF))

def shown(data, reader="cp932-3"):   # [(name or None, message)] of read(data, reader).entries

@pytest.mark.parametrize("reader", READERS)
def test_reads_names_and_messages(reader):
    assert shown(build_ws2(*STORY, reader=reader), reader) == [("少女", "「おはよう」\r\n朝"), (None, "地の文")]

def test_what_the_import_hides_is_kept_beside_the_text():
    entry = read(build_ws2(*STORY), "cp932-3").entries[0]
    assert (entry.name.before, entry.name.after) == ("%LC", "") and (entry.message.before, entry.message.after) == ("", "%K%P")

def test_reads_a_choice_screen(): ...                    # each choice is an entry; its jump is the next Op
def test_a_code_inside_a_text_stays():                   # "あ%XS20い%K" shows "あ%XS20い"
def test_a_name_goes_past_a_message_with_only_codes():   # name A, message "%P", message "b" -> [("A", "b")]
def test_a_name_left_over_at_the_end_is_no_entry():      # name A, message "%P" -> []
def test_two_names_before_a_message_give_no_speaker():   # -> [(None, "b")]
def test_a_games_own_heart_is_read_in_both_encodings():  # "\ue63e"

def test_the_archive_stores_the_counts_plainly():
    data = build_ws2(*STORY, message("%P"))              # a message with only codes counts too
    raw = build_arc({"a.ws2": data})
    assert raw[-8:] == struct.pack("<II", 3, 0)
    assert shown(parse_arc(raw, "x")[0].data) == shown(data)

@pytest.mark.parametrize("data, reason", [
    (build_ws2(op_raw(0x8D)), "Opcode 0x8D at 0x0 is not in the operand table"),
    (build_ws2(*STORY)[:-9], ...), (b"", ...),           # "the script ends inside an instruction"
    (address_into_the_middle, "the address at 0x… does not point at an instruction"),
    (build_ws2(*STORY, counts=(1, 0)), "the counts at its end do not fit its messages and choices"),
    (bad_bytes, "the text at 0x… is not cp932"),         # and "is not UTF-16" for a lone surrogate
])
def test_says_why_a_script_cannot_be_read(data, reason): ...

def test_addresses_of_0_and_of_the_end_are_fine(): ...
def test_a_cut_or_damaged_script_gives_a_ws2_error_or_entries_and_never_hangs(): ...  # every length, every byte flipped
```

  In `test_reader.py`: the right reader for a set of scripts in each encoding; a tie at the same count goes to the stored
  one; a tie with none stored goes to the one that reads more scripts, then to the first in order; no script readable
  still gives a name.

- [ ] **Step 2: Run them, see them fail** — `pytest tests/engines/advhd/test_ws2.py tests/engines/advhd/test_reader.py -q`:
  no module named `ws2`.
- [ ] **Step 3: Write `opcodes_table.json`, `ws2.read` and `choose_reader`**

  The trailing codes are exactly `(?:%\w+)+$`; the name codes are `%LC`, `%LF`, `%LR`, removed anywhere in the name as
  VNTextPatch does, while `before` is the one it starts with. "Blank" is `not text.strip()`.
- [ ] **Step 4: Run them, see them pass**
- [ ] **Step 5: Check against the real scripts, not committed**

  A scratch script over `/private/tmp/claude-503/s/565221331952/scratchpad/data` (or fresh copies, Task 6): all 639 scripts
  read with their game's reader, the entries equal the stored `.ws2.json` (55,359), and `choose_reader` gives `utf16-3`,
  `cp932-3`, `utf16-3`, `cp932-3` for tengoku, torikoifshirabe, toriko, eromanga.
- [ ] **Step 6: `/verify`, then commit** — `feat: read AdvHD scripts in Python`

---

### Task 2: Write a script, and check it

**Files:**
- Modify: `backend/app/engines/advhd/ws2.py`
- Test: `backend/tests/engines/advhd/test_ws2.py`

**Interfaces:**
- Consumes: `read`, `Script` and the test builders from Task 1.
- Produces:

```python
Edits = Mapping[int, tuple[str | None, str]]      # entry index -> (new name or None to leave it, new message)
def write(script: Script, edits: Edits) -> bytes
def check(source: Script, written: bytes, edits: Edits) -> None      # Ws2Error saying what differs
```

- [ ] **Step 1: Write the failing tests**

```python
def test_writes_a_name_and_a_message():
    source = read(build_ws2(*STORY), "cp932-3"); out = write(source, {0: ("Girl", "Morning.\r\nHi.")})
    assert out == build_ws2(name("%LCGirl"), message("Morning. \\nHi.%K%P"), *STORY[2:])   # the space before the break stays

@pytest.mark.parametrize("reader", READERS)
def test_writing_nothing_gives_the_same_bytes(reader): ...
def test_an_untranslated_break_and_heart_are_not_touched(): ...          # no space added, bytes F8 9F kept

@pytest.mark.parametrize("text", ["x", "a much longer line than before"])
@pytest.mark.parametrize("code, operands", JUMPS)                         # 01 (two), 02, 06, E6 (two)
def test_every_address_follows_its_instruction(text, code, operands):
    ...  # targets before, right at and after the changed text; compare with build_ws2 of the new text

def test_an_address_of_0_stays_0(): ...
def test_a_choice_and_its_jump(): ...
def test_a_name_for_a_line_without_one_is_left_out(): ...                 # the message is written, no name appears
def test_a_dash_and_an_accent_in_utf16(): ...                             # "—é" reads back as typed
def test_a_character_cp932_lacks_is_refused():                            # Ws2Error naming "é"
def test_a_percent_at_the_end_reads_back():                               # "100%" before %K%P

def test_check_passes_what_write_made(): ...

@pytest.mark.parametrize("damage", [...])
def test_check_refuses(damage):
    """Each built with build_ws2, so the check meets a well-formed file: one address on another instruction, one number
    changed, one untranslated text changed, one instruction more, %K%P lost, %LF lost, a real CR LF in the text, a
    translation that is not the asked one."""

def test_check_refuses_a_text_that_runs_into_the_games_codes(): ...       # a message ending in "%abc"
```

- [ ] **Step 2: Run them, see them fail** — `ImportError: cannot import name 'write'`.
- [ ] **Step 3: Write `write` and `check`**

  `write` joins source slices and new strings, then moves each `a` operand by the growth of all changed strings that end at
  or before its target (`bisect`, as in `rt.py`). A message is `before + text + after` with CR LF turned into ` \n`.
  `check` reads `written` with `read`, compares op by op, and then the entries: same number; an edited one's name and
  message (with ` \r\n` taken as `\r\n` on both sides) equal the edit; every other equals the source; `before` and `after`
  equal the source's; no edited raw string holds CR or LF. It never sees the strings `write` built.
- [ ] **Step 4: Run them, see them pass**
- [ ] **Step 5: `/verify`, then commit** — `feat: write AdvHD scripts in Python and check them`

---

### Task 3: Import and Build use it

**Files:**
- Modify: `backend/app/engines/advhd/adapter.py` (`import_scripts`, `_stage`, `_messages`; `_read_entries` goes),
  `backend/app/engines/advhd/export.py`, `backend/app/engines/base.py` (the comment "Only Kirikiri fills it")
- Test: `backend/tests/engines/advhd/test_import.py`, `test_export.py`, `backend/tests/api/test_patch_api.py`

**Interfaces:**
- Consumes: `ws2.read/write/check`, `reader.choose_reader`.
- Produces: `ImportResult(parser_keys={"advhd_reader": reader}, unreadable_reasons=…)`, with a `parser_note`
  `The game's script reader is cp932-3.` only when the reader differs from `config.get("advhd_reader")`.
- Produces: `export.export_scripts(workdir, messages, out_dir, reader) -> list[Path]` (no `settings`).

- [ ] **Step 1: Rewrite the import tests**

  The existing tests keep their meaning with `build_ws2` files instead of fixtures and JSON. New or changed:

```python
def test_an_old_json_beside_a_script_is_ignored(tmp_path): ...            # it says something else; the script wins
def test_no_json_is_staged(tmp_path): ...
def test_the_import_picks_the_reader_and_hands_it_back(tmp_path): ...     # parser_keys and parser_note; no note when stored
def test_unreadable_scripts_are_listed_with_their_reasons(tmp_path):
    ...  # damaged, unknown markup, outside an archive folder: unreadable == sorted(unreadable_reasons)
def test_a_game_whose_every_script_has_an_unknown_opcode_says_so(tmp_path):
    ...  # ImportFailed: "none of the 2 scripts gave any text. Scn/a.ws2: Opcode 0x8D at 0x0 is not in the operand table"
```

  Through the API (`test_patch_api.py`, beside the AdvHD tests):

```python
def test_an_advhd_script_that_became_unreadable_stops_the_import(...):
    ...  # 422 naming the script; lines, translations, source/ and parser_config are as before
def test_a_new_unreadable_advhd_script_is_listed_and_the_rest_imports(...): ...
```

- [ ] **Step 2: Rewrite the export tests**

```python
def test_writes_each_translated_script_and_no_other(...): ...
def test_a_project_imported_before_needs_no_new_import(...):              # old .ws2.json in source/, hash from entry_hash
def test_ruby_is_dropped_and_a_code_comes_back(...): ...                  # %XS20 through markup.from_plain
def test_a_macro_name_stays(...): ...                                     # <@FIRNAME>, speaker None
def test_a_changed_source_is_stale(...): ...                              # StaleExport
def test_a_script_that_fails_its_check_is_refused_by_name(monkeypatch):   # RuntimeError "Rio1/a.ws2: …"
def test_a_build_refused_on_its_second_script_leaves_nothing_to_install(...):  # no advhd-build.json, no arc/
def test_no_reader_says_import_again(reader in (None, "", "cp932-9")): ...  # RuntimeError, nothing written
def test_nothing_translated_is_nothing_to_export(...): ...                # ValueError("nothing to export")
```

  The two AdvHD tests in `test_patch_api.py` use `build_ws2`, no fake tool, and no line that sets `advhd_reader`: the
  import stores it. The one without a reader clears it first and expects 424 with "import the game again".

- [ ] **Step 3: Run them, see them fail** — `pytest tests/engines/advhd tests/api/test_patch_api.py -q`.
- [ ] **Step 4: Rewrite the import and the export**

  Import: read every `.ws2` of the extracted folder, `choose_reader(scripts, config.get("advhd_reader"))`, then read each
  with it. A script without entries is not staged, as today. `Ws2Error`, `UnknownMarkup` and "outside an archive folder"
  each give a reason. Export: `read` the staged file, compare each line's hash, `write`, `check`, and only then write the
  file into `out_dir`. A `Ws2Error` becomes `RuntimeError(f"{rel}: {e}")`.
- [ ] **Step 5: Run them, see them pass**
- [ ] **Step 6: `/verify`, then commit** — `feat: import and build AdvHD games without VNTextPatch`

---

### Task 4: The extraction job only unpacks

**Files:**
- Modify: `backend/app/engines/advhd/extract.py`, `backend/app/advhd_extract.py`, `backend/app/engines/advhd/adapter.py`
  (`script_archives`), `backend/app/engines/advhd/reader.py`, `backend/app/dumping.py:148` (`.ws2` leaves the sidecar list)
- Delete: the files in the last row of the file map
- Test: `backend/tests/engines/advhd/test_extract.py`, `test_extract_job.py`, `test_detect.py`, `test_reader.py`

**Interfaces:**
- Produces, in `adapter.py`: `script_archives(game_path: Path, known: frozenset[str] = frozenset()) -> list[Path]`. It raises
  `ImportFailed(archive.name, 0, reason)` for an `.arc` whose header is ours and whose index cannot be read, and for a
  `known` one (path from the game folder, `/`, compared without case) that exists without a valid header.
- Produces, in `extract.py`: `extract_scripts(game_path, log, read_from=lambda p: p, known=frozenset()) -> Extracted`, with
  `Extracted(scripts, archives, originals)`. It raises the same error when an archive cannot be unpacked.
- `known` is every `rel` in the project's `source/archives.json`; no file, or one without `rel`, gives none.

- [ ] **Step 1: Rewrite the tests**

  Keep, without the tool: keys per archive, the same name in two archives, one stem twice, unsafe names, no script,
  `read_from`, an installed patch is not read, an unexplained backup, the game folder unchanged, a re-extraction leaves no
  old folder, a run already active, the archive copies and hashes. Drop every test about tool calls, the readers line, the
  pinned copy and reading again. New:

```python
def test_a_broken_index_fails_and_writes_nothing(...): ...                # job done_with_errors, dump/ as it was
def test_a_known_archive_with_a_broken_header_fails(...): ...
def test_an_arc_of_another_kind_is_ignored(...): ...                      # header not ours, not in archives.json
def test_an_archive_that_is_gone_does_not_fail(...): ...
def test_start_answers_409_naming_a_broken_archive(...): ...
def test_every_script_reaches_dump_and_no_json_does(...): ...             # a damaged script too: the import judges it
def test_a_stop_leaves_dump_and_the_stored_reader(...): ...
def test_it_runs_without_vntextpatch(...): ...                            # an empty tool folder
def test_a_re_extraction_keeps_translations(...): ...                     # through the import that follows
def test_a_refused_import_leaves_the_stored_reader(...): ...
```

- [ ] **Step 2: Run them, see them fail** — `pytest tests/engines/advhd tests/test_dumping.py -q`.
- [ ] **Step 3: Simplify `extract.py`, `advhd_extract.py` and `reader.py`**

  `start_advhd_extract` turns the `ImportFailed` into 409 `<archive>: <reason>` and drops the tool check. The job logs
  `<archive>: N scripts` as today, publishes with `_publish`, and imports with `_import_dump`; it stores no reader. Of
  `reader.py` only `READERS` and `choose_reader` stay (`ks_parser` imports `READERS`).
- [ ] **Step 4: Delete the fakes and fixtures; nothing names VNTextPatch for AdvHD any more**

  `grep -rn "VNTEXTPATCH\|_nowrap_settings\|run_tool\|fake_advhd\|fixtures/advhd" backend/app/engines/advhd backend/app/advhd_extract.py backend/tests`
  finds nothing of AdvHD's.
- [ ] **Step 5: Run the whole backend suite** — `pytest -n auto -q`: only the known failures.
- [ ] **Step 6: `/verify`, then commit** — `feat: AdvHD extraction unpacks archives without a tool`

---

### Task 5: The opcode tool and the docs

**Files:**
- Create: `tools/ws2_opcodes.py`
- Modify: `tools/README.md`, `docs/known-limits.md` (section "AdvHD"), `AGENTS.md`

- [ ] **Step 1: Write the tool from `exe.py` and `engine_table.py`**

  `python tools/ws2_opcodes.py <game.exe>` prints, for version 3, each opcode where the program and our table differ or one
  lacks it: `8D  ours: -  program: ?ssbbhs`. A 32-bit number prints as `?`, because the program does not say whether it is
  an address; two shapes that differ only in `i`, `a` and `?` count as equal. No table found: `no operand table in <file>;
  is it packed?`, exit 1.
- [ ] **Step 2: Run it on the four programs** in `/private/tmp/claude-503/s/565221331952/scratchpad/exe/` (or fresh copies):
  the output agrees with `.superpowers/ws2-check/work/engine-*.json`.
- [ ] **Step 3: Docs**, as listed in the spec's "Docs to change with it". `tools/README.md` gains "Adding an AdvHD opcode":
  the log line, the tool, the letters of the table, "a `?` is an address only if it points at an instruction in every
  script that has it", restart, import again. `AGENTS.md` gets one status entry, the engine-layer paragraph and the
  data-model lines about `advhd_reader` and `.ws2.json`.
- [ ] **Step 4: Commit** — `docs: AdvHD scripts in Python`

---

### Task 6: The gate, on Windows, on copies

Not committed; scripts go to `.superpowers/ws2-check/`. Model: `.superpowers/scn-check/gate_side.py`, which runs import and
export from a checkout on database copies through its own engine. Everything lives in `%TEMP%\ws2-check`, with a temporary
`GT_CONFIG_DIR` and `GT_WORKSPACE`. Game folders and live projects are only read, `open_db` never touches a live project,
and no file of another session's folder (`ybn-check`) is touched. Remove the folder at the end.

- [ ] **Step 1: Copy** the four databases (`backup`), `source/`, and the game archives with `copy_data.py`; both checkouts
  (`git archive` of `main` and of the branch).
- [ ] **Step 2: Extraction and reading.** The new extraction on game-folder copies gives the same `.ws2` files as `source/`
  and `dump/`. The new import into copies of the databases: 0 new orphans, 0 new lines, every translation in place, the
  stored reader unchanged. Entries equal the old `.ws2.json` for all 639.
- [ ] **Step 3: Writing.** Both sides export all four games from the same copy; the old side calls `_write_one` per script.
  `compare.diff` finds only: spaces before breaks in untranslated text, `E6` addresses, `F8 9F` against `81 01`. New alone:
  `Scn/laf_00.ws2`.
- [ ] **Step 4: Outside check.** VNTextPatch reads every new file and gives the asked text, and `ws2x.decode` finds every
  address on the right instruction: with today's English, and with a marker in every text of all 639 scripts (`pyback.py`).
- [ ] **Step 5: Archives.** A full Build of `tengoku-no-vinea` on a copy: `Scn.arc` holds 87 changed scripts, every other
  entry as before.
- [ ] **Step 6: Write the figures into the `AGENTS.md` entry.** Any other difference stops here until it is explained.

---

### Task 7: Merge, deploy, field check

Needs the owner: ask before the merge is pushed and before anything on the live server.

- [ ] **Step 1:** Final whole-branch review and its fixes. Merge to `main`; if the Yu-ris branch is in already, remove
  `_nowrap_settings` when nothing uses it.
- [ ] **Step 2:** After the owner's pull and restart, the spec's "Field check", in its order. `tengoku-no-vinea` only when no
  job runs on it.
- [ ] **Step 3:** Record the result in `AGENTS.md`, `docs/known-limits.md` (saves) and the memory note.
