# Artemis `.ast` in Python Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extraction, import and Build of an Artemis game read and write `.ast` scripts in our own Python, and every written script is checked against its source.

**Architecture:** `ast_script.py` parses the Lua table text into nodes that keep their offsets and lists the places that hold text. `ast_text.py` turns a translation into its final strings. `ast_write.py` splices those strings into the source text, and `ast_check.py` compares the result with the source node by node. The adapter and the extraction then use these four instead of VNTextPatch.

**Tech Stack:** Python 3.12, standard library only, pytest.

**Spec:** `docs/superpowers/specs/2026-12-26-artemis-ast-python-design.md`

## Global Constraints

- Line numbers and hashes stay the same as today: entries equal the JSON VNTextPatch writes, in the same order.
- The first name of a speaker must never change.
- `scenario/*.lua` keeps working: do not change `lua_scenario.py`, `_write_lua`, `_check_lua`, `to_plain` or `from_plain`.
- "Every other byte stays, including the last line break and the names, voices and commands of untranslated lines."
- In a quoted string only `\"` and `\\` are accepted when reading, and only those two are written.
- Invented text only in tests. Never copy a line from a game. The repo is public.
- Immutable values (frozen dataclasses, tuples), functions under 50 lines, lines up to 120 characters, comments only for what the code cannot say.
- No new dependency. Commit messages: `<type>: <description>`. Never push.
- Run tests from `backend/` with `/Users/spica/code/oss/game-translator/backend/.venv/bin/python -m pytest`.

## Review Focus

Each line has its test in the task named at its end.

- A translation whose rows are joined with a lone `\n` instead of `\r\n`: the same rows come out. (Task 2)
- `[T0]` and `[T1]` that wrapping put in different rows: both commands are written, each in its row. (Task 2)
- A `text.ja` with two tables, which is not read today: it stays unread and unchanged. (Tasks 1 and 2)
- A two-name line whose second name is already the wanted English: its name table is not touched. (Task 3)
- A script with `\n` line endings: read, and written back with `\n`. (Tasks 1 and 2)

---

### Task 1: Read an `.ast` script

**Files:**
- Create: `backend/app/engines/artemis/ast_script.py`
- Modify: `backend/tests/engines/artemis/helpers.py` (add `ast_bytes`; leave everything else)
- Test: `backend/tests/engines/artemis/test_ast_script.py`

**Interfaces produced:**

```python
class AstError(ValueError): ...            # takes the finished text; the reader raises f"line {n}: {reason}", n from 1

@dataclass(frozen=True)
class Node:
    kind: str                              # "string" | "number" | "word" | "table"
    value: "str | tuple[Item, ...]"        # decoded text of a string, source text of a number or word, items of a table
    start: int                             # offsets into Script.text, end exclusive
    end: int

@dataclass(frozen=True)
class Item:
    key: str | int                         # `name=` and `["name"]=` give str, `[3]=` gives 3, no key gives its position from 1
    keyed: bool                            # False for an item without a key
    value: Node

@dataclass(frozen=True)
class Place:                               # one entry
    kind: str                              # "choice" | "message"
    node: Node                             # the choice's string, or the message's table
    names: Node | None                     # the message's `name` table

@dataclass(frozen=True)
class Script:
    text: str
    items: tuple[Item, ...]                # the top-level assignments
    places: tuple[Place, ...]
    older_layout: bool                     # no `astver`
    def entries(self) -> list[dict]: ...

def parse(data: bytes) -> Script: ...      # raises AstError
def parse_table(text: str) -> Node: ...    # one table constructor and nothing else; Task 2 checks a copied command with it
def is_break(node: Node) -> bool: ...      # exactly {"rt2"}
def pieces(message: Node) -> tuple[Node, ...]: ...   # the items without a key
```

**Rules**

- The file is a list of assignments `name = value`. It must be UTF-8 without a byte-order mark. `astver` must be the number `2.0` when it is there. `ast` must be a table. A block is every item of `ast` that has a key and holds a table; one without `select` or `text`, such as `label`, simply gives no place.
- Values: `"…"` (no raw line break inside, `\"` and `\\` the only escapes), `'…'` is refused, `[[…]]` and `[=[…]=]` taken literally with one line break right after the opening dropped as Lua does, a number `-?\d+(\.\d+)?`, the words `true` `false` `nil`, a table. Items are separated by `,` or `;`, and a last separator is allowed. White space is space, tab, `\r`, `\n`.
- Refused with `AstError` and the line: a comment (`--`), any other escape, an unclosed string or table, the same key written twice in one table (`{"x",[1]="y"}` is allowed outside a message: real scripts of the older layout hold it), any other word or character, text after the last assignment that is not an assignment, a byte-order mark, bytes that are not UTF-8 (say line 1).
- Places, in file order over the blocks that are tables: first each string of `select.ja` without a key (`choice`), then the message when `text.ja` holds exactly one item, a table without a key (`message`). Anything else in `select` or `text` gives no place. `names` is the message's `name` item.
- Refused in a message, its `name`, `text.ja` and `select.ja`: a number as key. Refused inside a message: an item with a key after the first item without one ("a key after the text"), an item without a key that is neither a string nor a command, a command whose first item is not a string or whose other items are not `name=string` or `name=number`, a `name` that is not a table of strings, an empty name string.
- `entries()`: a choice is `{"message": text}`, not trimmed. A message is `{"name": a}` for one name, `{"names": [a, b, …]}` for more, neither for none, plus `"message"`: strings as they are, `{"rt2"}` as `\r\n`, any other command as `[cmd key="value" key=5]` with `"` in a value written `\"`, all joined and then `.strip()`. Key order inside the dict: name first, then message.
- `older_layout` is True when there is no `astver`. Such a script still has to parse, and it has no places.

- [ ] **Step 1: Add `ast_bytes(entries: list[dict], *, newline: str = "\r\n", end_break: bool = True) -> bytes` to `helpers.py`.** It renders sidecar entries in the real layout, one `block_%05d` per entry, so tests can say what they mean:

```python
def test_ast_bytes_is_the_real_layout():
    assert ast_bytes([{"name": "鈴芽", "message": "「もう帰るの？」\r\nまだ早いよ"}]).decode("utf-8") == (
        'astver = 2.0\r\nastname = "ast"\r\nast = {\r\n'
        'block_00000={\r\n{"text"},\r\ntext={\r\nja={\r\n{\r\n'
        'name={"鈴芽"},\r\n"「もう帰るの？」",\r\n{"rt2"},\r\n"まだ早いよ",\r\n{"rt2"},\r\n'
        '},\r\n},\r\n},\r\n},\r\n'
        'label = {\r\ntop={block="block_00000",label=1},\r\n},\r\n}\r\n'
    )
```

`[exfont size="f4"]`, `[exfont]`, `[txruby text="…"]` and `[txruby]` in a message become `{"exfont",size="f4"}`, `{"exfont"}` and so on, each on its own line. `end_break=False` leaves out the last `{"rt2"}`. `ast_bytes([])` is a stub: a block with only `{"text"},`.

- [ ] **Step 2: Write the failing tests** in `test_ast_script.py`. Names and what each asserts:

```python
def test_entries_round_trip(entries):                 # SCENE_A, SCENE_B and [] : parse(ast_bytes(e)).entries() == e
def test_newline_files_are_read():                    # ast_bytes(SCENE_A, newline="\n") gives SCENE_A
def test_a_message_is_trimmed_and_a_choice_is_not():
    # message pieces "　はい　", {"rt2"} -> "はい";  select={ja={" はい ","いいえ"}} -> [" はい ", "いいえ"]
def test_choices_come_before_the_message_of_their_block():
def test_a_command_is_written_as_a_tag():             # {"exfont",size="f\"4",n=5} -> '[exfont size="f\\"4" n=5]'
def test_long_strings_and_words():                    # [[say "hi"]] ; [=[a]]b]=] ; [[\r\nx]] == "x" ; hide=true, x=nil, y=false
def test_every_key_form():                            # a=1, ["b"]=2, [3]=4
def test_escapes():                                   # "a\"b\\c" -> a"b\c
def test_two_tables_in_ja_are_not_an_entry():
def test_the_older_layout_has_no_entries():           # no astver, text={ {ja={ {"x"} }} } -> older_layout, []
def test_offsets_give_the_source_text():              # for each place: script.text[node.start:node.end] parses to the same node
@pytest.mark.parametrize(...)
def test_refusals_name_the_line(source, reason):      # every refusal in Rules, `reason` in str(e), "line 3" for one on line 3
```

- [ ] **Step 3: Run them.** `… -m pytest tests/engines/artemis/test_ast_script.py -q`. Expected: import error for `ast_script`.
- [ ] **Step 4: Implement `ast_script.py`.** A recursive-descent scanner over the text with compiled patterns. Count the line only when raising.
- [ ] **Step 5: Run the same command.** Expected: all pass. Then `… -m pytest tests/engines/artemis -q`: all pass, nothing else changed.
- [ ] **Step 6: Commit** `feat: read artemis .ast scripts in python`.

---

### Task 2: Write an `.ast` script and check it

**Files:**
- Create: `backend/app/engines/artemis/ast_text.py`, `backend/app/engines/artemis/ast_write.py`, `backend/app/engines/artemis/ast_check.py`
- Test: `backend/tests/engines/artemis/test_ast_text.py`, `test_ast_write.py`, `test_ast_check.py`

**Interfaces**

- Consumes: Task 1's `Script`, `Node`, `Place`, `AstError`, `parse`, `parse_table`, `is_break`, `pieces`.
- Produces:

```python
# ast_text.py
class TextError(ValueError): ...           # a character the game cannot show; str(e) names it as U+XXXX

@dataclass(frozen=True)
class Tag:
    source: str                            # a command copied from the source, e.g. '{"exfont",size="f4"}'

Row = tuple[str | Tag, ...]

def final(text: str) -> str: ...
def message_rows(body: str, tags: Sequence[str]) -> tuple[Row, ...]: ...   # () when no text is left
def choice_row(body: str) -> tuple[Row, ...]: ...                          # () when no text is left

@dataclass(frozen=True)
class Wanted:
    rows: tuple[Row, ...]
    second_name: str | None = None         # already through `final`; None leaves the name table alone

# ast_write.py
def font_tags(script: Script, index: int) -> tuple[str, ...]: ...          # source text of each `exfont` command of entry `index`
def write(script: Script, wanted: Mapping[int, Wanted]) -> bytes: ...

# ast_check.py
def check(source: Script, data: bytes, wanted: Mapping[int, Wanted]) -> None: ...   # raises AstError
```

**Rules**

- `final`, in this order: drop characters of Unicode category `Cf`; tab becomes a space; any other character of category `Cc` raises `TextError`; a string that starts with `$` gets one space in front.
- `message_rows`: drop every `《…》` (the pattern of `from_plain`), split rows at `\r\n`, `\r` or `\n`, split each row at `[Tn]`. `n` inside `tags` gives `Tag(tags[n])`; any other `[…]` stays text. Join neighbouring strings, pass each string through `final`, and only then drop the empty ones, because `final` can empty a string. A row with no tag and nothing but white space is left out. If no string holds anything but white space, the result is `()`.
- `choice_row`: drop `《…》`, join the rows with one space, `final`, one row with one string, or `()` when that is blank.
- `font_tags` gives `()` for a choice.
- `write`: for a message, the text from its first piece to the closing `}` is replaced by the new pieces, each followed by `,` and the script's own line ending (`\r\n` if the text holds one, else `\n`), with `{"rt2"}` between rows and after the last row only if the source's last piece is `{"rt2"}`. A choice replaces its string. `second_name` replaces the second string of the name table, or is put as `,"…"` right after the first. Strings are written `"…"` with `\"` and `\\`. Nothing else changes. Encode as UTF-8.
- `check` parses `data` and compares the two scripts as nested values (kind, key, value; not offsets). For an entry in `wanted` the expected message is the source's items with a key, with the second name put in, then the expected pieces, built from `wanted` and the source. `ast_check` does not import `ast_write`. Raise `AstError` with `entry {i + 1}: …` for the first entry that differs, and a general text for a difference outside all entries. Also raise when the first name differs from the source, and when any string in `wanted` starts with `$`.

- [ ] **Step 1: Write the failing tests for `ast_text`:**

```python
@pytest.mark.parametrize("text, want", [
    ("plain", "plain"), ("$500", " $500"), ("costs $5", "costs $5"), ("a\tb", "a b"),
    ("\u200b$5", " $5"), ("a\u2060b\ufeff", "ab"), ("\t$5", " $5"), ('"Hi" \\ [world]', '"Hi" \\ [world]'),
])
def test_final(text, want): assert final(text) == want

def test_a_control_character_is_refused():            # final("a\x07b") raises TextError, "U+0007" in str(e)
def test_rows_split_at_every_line_break():            # "a\r\nb\nc" -> (("a",), ("b",), ("c",))
def test_font_tags_come_back():
    assert message_rows("[T0]BIG[T1] end", ['{"exfont",size="f4"}', '{"exfont"}']) == (
        (Tag('{"exfont",size="f4"}'), "BIG", Tag('{"exfont"}'), " end"),)
def test_font_tags_in_two_rows():                     # "[T0]a\r\nb[T1]" -> ((Tag, "a"), ("b", Tag))
def test_a_bracket_that_is_no_tag_stays_text():       # "[world] [T5]" with one tag -> (("[world] [T5]",),)
def test_a_dollar_after_a_tag():                      # "[T0]$5" -> (Tag, " $5")
def test_readings_are_dropped_and_empty_rows_left_out():   # "a《x》\r\n《y》\r\nb" -> (("a",), ("b",))
def test_nothing_left_is_no_rows():                   # "《x》", "《x》\r\n " and "\u200b" -> (); also choice_row("\u200b")
def test_a_row_of_invisible_characters_is_left_out(): # "a\r\n\u200b\r\nb" -> (("a",), ("b",))
def test_choice_row():                                # "one\r\ntwo" -> (("one two",),) ; "$5" -> ((" $5",),) ; "《x》" -> ()
```

- [ ] **Step 2: Write the failing tests for `write`,** each comparing exact bytes with `ast_bytes(...)` or a literal:

```python
def test_nothing_wanted_gives_the_same_bytes():       # SCENE_A with "\r\n" and with "\n"
def test_one_message_changes_only_its_own_pieces():   # write(...) == source bytes with one literal piece replaced
def test_the_last_break_is_kept_and_never_added():    # end_break True and False
def test_strings_are_escaped():                       # 'say "hi" C:\\new\\' -> b'"say \\"hi\\" C:\\\\new\\\\"'
def test_a_bracket_word_is_text():                    # "[world]" -> b'"[world]"'
def test_a_second_name_is_added():                    # name={"鈴芽"}, -> name={"鈴芽","Suzume \\"Ace\\""},
def test_a_second_name_is_replaced():                 # name={"鈴芽","少女"}, -> name={"鈴芽","Girl"}, spacing kept
def test_a_font_tag_is_copied_from_the_source():
def test_a_choice():
def test_a_newline_script_keeps_its_line_ending():
def test_two_tables_in_ja_stay_as_they_are():
```

- [ ] **Step 3: Write the failing tests for `check`:** `check(source, write(source, wanted), wanted)` passes for a wanted message with two rows, a tag, a second name and a choice. Then each of these raises, made by editing the written bytes: another entry's text; a command in place of a text; a changed first name; a first and second name swapped; a wrong choice; the last break missing; a changed voice file; a removed block; a reordered item; a script that does not parse. And `Wanted((("$5",),))` raises even though the bytes match it.
- [ ] **Step 4: Run the three files.** Expected: import errors.
- [ ] **Step 5: Implement the three modules.** Sort the edits and build the text once from left to right.
- [ ] **Step 6: Run `… -m pytest tests/engines/artemis -q`.** Expected: all pass.
- [ ] **Step 7: Commit** `feat: write artemis .ast scripts in python and check each one`.

---

### Task 3: Extraction and export use the new code

**Files:**
- Modify: `backend/app/engines/artemis/adapter.py`, `extract.py`, `names.py`, `backend/app/artemis_extract.py`
- Modify tests: `tests/engines/artemis/{conftest,helpers,test_export,test_extract,test_extract_job,test_names,test_import,test_lua_adapter,test_plumbing}.py`, `tests/test_artemis_extract_lua.py`, `tests/api/test_artemis_extract_job_api.py`
- Delete: `backend/tests/fake_artemis_vntextpatch.py`

**Interfaces**

- Consumes: from `ast_script` `parse`, `AstError`, `Script`; from `ast_text` `message_rows`, `choice_row`, `final`, `TextError`, `Wanted`; from `ast_write` `font_tags`, `write`; from `ast_check` `check`.
- Produces: `extract_scripts(settings, game_path, work, log, run) -> Extracted` and `ArtemisAdapter.export_scripts(...)` with the same signatures as today. `shown_names` stays. `set_names`, `NAME_LINE`, `read_one`, `TOTAL_LINES`, `_write_one`, `_wanted`, `_check_written` and `_message` are gone.

**Rules for the export** (`_write_ast(workdir, rel, msgs, out_dir, names)` in `adapter.py`)

- Read the sidecar as today. Parse `source/<rel>`; an `AstError` is `RuntimeError(f"{rel}: {e}")`. When `script.entries() != sidecar`, raise `StaleExport(rel)`. The ordinal and hash check per message stays as today, also `StaleExport`.
- `to_plain` numbers the font tags, so when `len(font_tags(script, i))` differs from its number of tokens for that entry, raise `RuntimeError(f"{rel} line {i}: a font tag in the text itself")`: `[T0]` could not be put back.
- Rows come from `message_rows(body, font_tags(script, i))` or, for a choice, `choice_row(body)`. No rows: the line is not written, neither text nor name, and `logger.warning("%s line %d: nothing left of the translation; kept in Japanese", rel, i)`.
- The name comes from `shown_names` with its warning as today. `second_name` is `final(...)` of the second slot when the slots differ from the source's, else None. A name that is blank after `final` counts as no English: None, with the same warning.
- A `TextError` is `RuntimeError(f"{rel} line {i}: {e}")`. An `AstError` from `check` is `RuntimeError(f"{rel}: {e}")`. The file is written only after the check passed.
- `_entries_for` stays for `_write_lua` only; correct its docstring.

**Rules for the extraction**

- An `.ast` goes through `parse(...)`; an `AstError` puts the rel in `unreadable` and logs `f"Could not read {rel}: {e}"`. The `.lua` branch and its log text stay as they are.
- Scripts in the older layout are kept with `[]`, and one line is logged for all of them: `f"{n} scripts are in an older layout without astver, which Tsumugi does not read: {named(rels)}"`.
- `start_artemis_extract` asks only for GARbro.
- `NO_TEXT` becomes: `"no script in a layout Tsumugi reads: this game's .ast files hold their text in an older layout (text[N].ja), and its .lua scripts hold no message"`.
- No docstring or comment in these files mentions VNTextPatch, `insertlocal` or `extractlocal` afterwards, unless it says why something is the way it is today.

- [ ] **Step 1: Move the tests to the real layout.** Replace `render` with `ast_bytes` everywhere, delete `render`, `render_written`, `parse`, `_names`, `ASTVER`, `_NAME_LINE`, `FAKE_VNTEXTPATCH` from `helpers.py`, and read results back with `ast_script.parse(...).entries()`. In `conftest.py` the `tools` fixture fakes GARbro only and loses `calls`.
- [ ] **Step 2: Change what the tests expect.**
  - `test_export.py`: keep the name, stale, markup, untouched-entry, three-slot, `out_dir` and missing-sidecar tests. Drop the ones about the tool (empty write, no file, partial write, short write, failing tool, one script per call). Add:

```python
def test_a_changed_source_refuses(...):               # source/<rel> edited after the import -> StaleExport
def test_a_name_with_a_quote_and_a_backslash_is_written(...):   # 'Su"zu\\me' reads back the same
def test_a_reading_only_translation_keeps_the_japanese_and_its_name(..., caplog):
def test_an_invisible_second_name_keeps_the_japanese(..., caplog):   # speaker "\u200b"
def test_a_second_name_that_is_already_there_is_not_touched(...):   # the name line's bytes equal the source's
def test_a_font_tag_written_as_text_refuses(...):     # a source string that holds "[exfont]" literally
def test_a_control_character_names_the_line(...):     # "script/scene_a.ast line 1: " in the message, no file written
def test_a_failed_check_writes_no_file(..., monkeypatch):   # adapter.check raising AstError
def test_a_stored_font_tag_reaches_the_script(...):   # a DB-style project line "[T0]…[T1]" through collect_exports
def test_every_other_byte_stays(...):                 # the written bytes with the edited pieces put back equal the source
```

  - `test_extract.py`: drop the `read_one` and fake-tool tests; keep the rest. Add a script with `hide=true` (read), one with a comment (unreadable, reason with its line in the log), and an older-layout script (kept as `[]`, the log line above).
  - `test_extract_job.py`: drop `test_stop_during_vntextpatch`; the missing-tool test keeps GARbro only. Same in the API test.
  - `test_names.py`: keep the `shown_names` tests, drop the `set_names` ones.
  - `test_artemis_extract_lua.py:42,109` and `test_lua_adapter.py:180`: what they say about the tool goes, what they say about `.lua` stays.
- [ ] **Step 3: Run `… -m pytest tests/engines/artemis tests/test_artemis_extract_lua.py tests/api/test_artemis_extract_job_api.py -q`.** Expected: failures from the old code.
- [ ] **Step 4: Change the four product files.**
- [ ] **Step 5: Run the same command, then `… -m pytest tests/test_patching.py tests/test_patch_state.py tests/test_dumping.py tests/engines -q -n 4`.** Expected: all pass except the known Siglus failures listed in `AGENTS.md`.
- [ ] **Step 6: Commit** `feat: artemis extraction and build no longer call VNTextPatch`.

---

### Task 4: Take out what nothing calls, and correct the docs

**Files:**
- Modify: `backend/app/engines/kirikiri/scn.py` (delete `insert`, `VNTEXTPATCH` and the import of `run_tool`), `backend/app/patching.py` (docstring of `validate_encoding`: no engine writes through VNTextPatch any more; keep the rule itself)
- Modify tests: `tests/engines/test_scn.py` (its two `insert` tests go), `tests/engines/test_kirikiri_patch.py:19`, `tests/engines/test_kirikiri_import.py:20` (the watch on `scn.run_tool` goes), `tests/engines/catsystem2/test_real_game.py` (its own `VNTEXTPATCH = "VNTextPatch/VNTextPatch.exe"` and `from app.core.tools import run_tool`)
- Modify docs: `docs/known-limits.md`, `docs/architecture.md`, `tools/README.md`, `AGENTS.md`

- [ ] **Step 1: Find every user:** `grep -rn "VNTEXTPATCH\|scn\.insert\|scn\.run_tool\|insertlocal\|extractlocal" backend --include='*.py'`. After this task, code that calls or watches the tool is left only in `tests/engines/catsystem2/test_real_game.py`, and its commands are named in `app/extracting.py`, `tests/test_extracting.py` and `tests/test_cxdec_extract.py`. BGI, AdvHD and Yu-ris files name the tool in comments and in texts about their own history: leave those engines alone.
- [ ] **Step 2: Make the code changes. Run `… -m pytest tests/engines -q -n 4`.** Expected: the known Siglus failures only.
- [ ] **Step 3: Correct `docs/known-limits.md`,** Artemis section: remove the limits that ended (a name with `"` or `\`, the build with no Stop because of the hung tool); reword Real Eroge Situation 2; add the ones under "Not in this part" of the spec, one line each: second names outside the name box, phone chat rows, `$` in `scenario/*.lua`, joined rows in the save lists, `{ }` outside the message box, row width with brackets and with `$`.
- [ ] **Step 4: Correct the others.** `docs/architecture.md`: Artemis reads and writes `.ast` with `ast_script`, `ast_text`, `ast_write`, `ast_check`. `tools/README.md`: say that the app itself no longer runs VNTextPatch and who still does. `AGENTS.md`: the line "VNTextPatch handles Artemis only", and the Artemis part of "Known limits". Do not add a status-log entry.
- [ ] **Step 5: Run `… -m pytest tests/test_agents_md.py -q`.** Expected: pass (the file stays under 32 KiB).
- [ ] **Step 6: Commit** `refactor: remove the VNTextPatch insert path, and correct the docs`.

---

### After the tasks (done by the controller, not by a subagent)

1. With the copies of the games on the Mac, right after Task 1: same JSON for every script VNTextPatch reads, 125 lines for `toshi_19`, no entry and no error for the 67 scripts of the older layout. Right after Task 2: each line's own Japanese and test text written, and decoded in real Lua exactly as meant.
2. The gate on Windows, on copies, as in the spec: temporary projects with their own config folder, stored `[T0]` lines, and `rearohx3-2` with old and new code.
3. Whole-branch review. Then the field check on Aibeya 3, with the owner's OK. Removing the tool is its own commit after that.
