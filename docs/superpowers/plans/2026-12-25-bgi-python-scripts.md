# BGI Scripts in Python Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Read and write BGI scripts in Python instead of VNTextPatch, so a build changes only the translated text and
the game's `FF 01` mark survives.

**Architecture:** A new `engines/bgi/script.py` walks the bytecode once and returns its events (names, messages, choices,
calls). Reading, the font sizes and the writer all use that walk. The writer keeps the original file, appends the new
strings and repoints their operands; every build is checked against the source before it is saved.

**Tech Stack:** Python 3.12, pytest. One text change in the React frontend (vitest).

**Spec:** `docs/superpowers/specs/2026-12-25-bgi-python-scripts-design.md`

**Branch:** `feat/bgi-python-scripts` from `main` (`015fe0d3` or later), in a worktree: other sessions commit in this
checkout. The spec and this plan are not committed yet, so the branch's first commit adds both
(`docs: BGI scripts in Python, spec and plan`).

## Global Constraints

- No new dependency. No script or text from a game goes into the repo beyond the two fixtures already in
  `backend/tests/fixtures/bgi/`.
- The entries read from a script must equal VNTextPatch's JSON (`{name?, names?, message}`), or stored translations are
  lost.
- The unknown-opcode text stays `Opcode 0x020D at 0x724 is not in the operand table`, the offset counted from the start
  of the code.
- Not changed: `encoding.py`'s 2,262-character limit, `markup.py`'s masking, `tools/VNTextPatch/` and its patches, the
  `.bgi` + `.bgi.json` files on disk, GARbro.
- `engines/artemis`, `yuris`, `siglus` and `advhd` import `subprocess_run`, `_list`, `_extract`, `_local` and `Run` from
  `engines/bgi/extract.py`, and a test imports `_decode`. Keep all six.
- The build route maps `StaleExport` to 409 with "Extract again", `ValueError` to 409 and `RuntimeError` to 424.
- Run backend tests from the worktree's `backend/` with
  `/Users/spica/code/oss/game-translator/backend/.venv/bin/python -m pytest`, written `pytest` below. The Siglus tests
  `...differently_spelled_record` (four) and those that need `siglus-ssu` fail on `main` too.
- Run `/verify` right before every commit that holds code; not before a commit of only docs or tests.
- Commit messages `<type>: <description>`. Never commit `tools/VNTextPatch/names.xml`. Ask the owner before pushing.

## Review Focus

- A damaged or cut-off script in an archive: it is named as unreadable and the other scripts still import (Task 1).
- Stop pressed while the scripts are being read, now that no tool runs there: the job ends `cancelled` and `dump/` is
  untouched (Task 5).
- A build refused on its second script: nothing is left in `build/scripts/` for Install to take (Task 4).
- A message whose text is also used elsewhere, as another message or a name: only the translated one changes (Task 3).
- A translation that ends up empty: the build goes through and the box is blank, instead of the check refusing it
  (Task 3).

## File map

| File | Holds |
|---|---|
| `backend/app/engines/bgi/script.py` (new) | the opcode table, the walk, reading, writing, the check of what was written |
| `backend/app/engines/bgi/fonts.py` | font sizes only, from the walk's events |
| `backend/app/engines/bgi/adapter.py` | `export_scripts` through `script.py`, no tool call |
| `backend/app/engines/bgi/extract.py`, `backend/app/bgi_extract.py` | GARbro unpacks, `script.py` reads |
| `tools/bgi_opcodes.py` | the walk report and `--solve`; no `--update` |
| `backend/tests/engines/bgi/test_script.py` (new) | reading, writing and the check |
| Deleted | `backend/tests/fake_bgi_vntextpatch.py`, `test_bundled_opcodes.py`, `test_bundled_fonts.py` in `tests/engines/bgi/` |

---

### Task 1: Read a script

**Files:**
- Create: `backend/app/engines/bgi/script.py`
- Test: `backend/tests/engines/bgi/test_script.py` (new)

**Interfaces:**
- Consumes: `opcodes_table.json`; `bgi_script`, `font_call`, `FIXTURES`, `SCENE_A` from `tests/engines/bgi/helpers.py`.
- Produces, all in `script.py`:

```python
MAGIC: bytes; TABLE: dict[int, str]; SPECIALIZED: dict[int, str]; SIZES: dict[str, int]   # moved from fonts.py

class ScriptError(ValueError): ...          # str(e) is the reason shown in the extraction log

class Op(NamedTuple):    code: int; operands: tuple[tuple[int, int], ...]   # (file offset, value), i/c/m operands only
class Text(NamedTuple):  operand: int; raw: bytes                           # file offset of the address, bytes without the NUL
class Event(NamedTuple): kind: str; text: Text; at: int                     # "name" | "message" | "choice" | "call"; index in ops
class Code(NamedTuple):  ops: tuple[Op, ...]; events: tuple[Event, ...]
class Entry(NamedTuple): names: tuple[Text, ...]; message: Text

def walk(data: bytes) -> Code
def read_script(data: bytes) -> list[Entry]
def as_json(entries: Sequence[Entry]) -> list[dict]
```

- [ ] **Step 1: Write the failing tests**

```python
CUE = b"\xff\x01"
SAY = (0x0140,)

def push(text): return (0x0003, text)

@pytest.mark.parametrize("name", ["scene_a", "scene_b"])
def test_real_scripts_read_as_vntextpatch_read_them(name):
    entries = as_json(read_script((FIXTURES / f"{name}.bgi").read_bytes()))
    assert entries == json.loads((FIXTURES / f"{name}.json").read_text("utf-8"))

def test_an_entry_knows_where_its_operands_are():
    [entry] = read_script(bgi_script(push("なな"), push("こんにちは"), SAY))
    assert [n.operand for n in entry.names] == [40]
    assert entry.message == (48, "こんにちは".encode("cp932"))

def test_the_opcodes_found_in_one_night_after_have_no_operands():
    data = bgi_script((0x017B,), (0x020D,), (0x04B8,), push("なな"), push("こんにちは"), SAY)
    assert as_json(read_script(data)) == [{"name": "なな", "message": "こんにちは"}]

def test_the_mark_is_read_as_the_import_stores_it():
    data = bgi_script(push("あ@@い"), SAY).replace(b"@@", CUE)
    assert as_json(read_script(data)) == [{"message": "あ\uf8f3\x01い"}]

def test_choices_come_from_select_ex_and_from_0x0160():
    by_call = bgi_script(push("はい"), push("いいえ"), push("_SelectEx"), (0x001C,))
    by_opcode = bgi_script(push("はい"), push("いいえ"), (0x0160,))
    assert as_json(read_script(by_call)) == as_json(read_script(by_opcode)) == [{"message": "はい"}, {"message": "いいえ"}]

def test_odd_code_follows_vntextpatch():
    say_hello = (push("こんにちは"), SAY)
    # a call with nothing pushed is skipped; a name before an empty message goes to the next message
    assert as_json(read_script(bgi_script((0x001C,), push("なな"), push(""), SAY, *say_hello))) == [
        {"name": "なな", "message": "こんにちは"}]
    assert as_json(read_script(bgi_script(push("なな"), push(""), SAY, push("リコ"), *say_hello))) == [
        {"names": ["なな", "リコ"], "message": "こんにちは"}]
    assert read_script(bgi_script(push("flag"), (0x00FE,))) == []  # a string nobody shows

@pytest.mark.parametrize("data, reason", [
    (bgi_script((0x0021,), (0x7FFF,)), "Opcode 0x7FFF at 0x4 is not in the operand table"),
    (bgi_script(SAY), "the message at 0x0 has no text"),
    (bgi_script((0x0003, 9999), SAY), "the string address at 0x4 points outside the script"),
    (b"BurikoCompiledScriptVer0.98\0" + bytes(16), "not a BurikoCompiledScriptVer1.00 script"),
    (MAGIC + struct.pack("<i", -99) + bytes(16), "the code starts outside the script"),
    (MAGIC, "the code is cut off at 0x1C"),
])
def test_a_script_that_cannot_be_read_says_why(data, reason):
    with pytest.raises(ScriptError) as error:
        read_script(data)
    assert str(error.value) == reason

def test_a_bad_address_nobody_reads_is_not_an_error():
    assert read_script(bgi_script((0x0003, 9999), (0x00FE,))) == []

def test_a_damaged_script_never_raises_anything_else():
    rng = random.Random(1)
    for length in range(0, len(SCENE_A), 101):
        data = bytearray(SCENE_A[:length])
        if length > 40:
            data[rng.randrange(28, length)] ^= 0xFF
        with suppress(ScriptError):
            read_script(bytes(data))
```

- [ ] **Step 2: Run them to see them fail**

Run: `pytest tests/engines/bgi/test_script.py -q`
Expected: collection error, `No module named 'app.engines.bgi.script'`

- [ ] **Step 3: Implement `script.py`**

Move `MAGIC`, `TABLE`, `SPECIALIZED` and `SIZES` here; until Task 2, `fonts.py` imports them from here. The rules the
tests do not fully show, from VNTextPatch's `EthornellV1Disassembler`:

- The code starts at `len(MAGIC)` plus the i32 after the magic. String addresses count from there.
- A template is read as `h` 2 bytes, `i`/`c`/`m` 4 bytes, `z` an inline string up to its NUL. `SPECIALIZED` wins over
  `TABLE`.
- The walk ends after `0x001B` or `0x00F4` when the largest `c` value so far is below the current position, counted from
  the start of the code.
- `0x0003` pushes its operand. `0x001C` pops one string and gives a `call` event; if it is `_SelectEx`, every string
  still pushed becomes a `choice`, in push order. `0x0160` does the same without a call.
- `0x0140` and `0x0143` pop the message, then a name if one is left. The `name` event comes before the `message` event.
  An empty name or message gives no event; an empty choice does.
- `0x007E`, `0x007F` and `0x00FE` drop what is pushed.
- A string is looked up only when it becomes an event or is tested for being empty, so other bad addresses do no harm.
- `as_json` decodes with `cp932`, `errors="replace"`: one name is `name`, several are `names`, none has neither key.

- [ ] **Step 4: Run the tests**

Run: `pytest tests/engines/bgi -q`
Expected: PASS (two or three skipped: the real tool and `BGI_REAL_SCRIPTS`)

- [ ] **Step 5: Commit** (`feat: read BGI scripts in Python`)

---

### Task 2: Font sizes from the same walk

**Files:**
- Modify: `backend/app/engines/bgi/fonts.py`
- Test: `backend/tests/engines/bgi/test_fonts.py`

**Interfaces:**
- Consumes: `walk`, `Code`, `Event`, `ScriptError` from Task 1.
- Produces: `read_fonts(data, entry_count, name="")`, `script_fonts(workdir, rel)`, `ScriptFonts`, `FontCall`, `fit_size`
  and `drawn_sizes`, all with today's signatures and results.

- [ ] **Step 1: Write the failing test**

```python
def test_a_bad_address_nobody_reads_does_not_cost_the_sizes():
    data = bgi_script((0x0003, 9999), (0x00FE,), *font_call(45), *MESSAGE)
    assert read_fonts(data, 1).sizes == (45,)
```

- [ ] **Step 2: Run it to see it fail**

Run: `pytest tests/engines/bgi/test_fonts.py -q`
Expected: 1 failed, `'NoneType' object has no attribute 'sizes'`

- [ ] **Step 3: Rebuild `read_fonts` on `walk`**

Delete `_instructions`, `_string` and `_walk`. Go through `walk(data).events`: a `call` whose raw text is `b"_Font"` sets
the current call from the six ops before `event.at` (the check in `_font_call` stays as it is), a `message` takes the
current size, a `choice` takes `None`, a `name` is skipped. On `ScriptError` log
`BGI font sizes skipped for <name>: <reason>` and return None; the message-count mismatch keeps its own log text.

- [ ] **Step 4: Run the tests**

Run: `pytest tests/engines/bgi tests/test_patching.py -q`
Expected: PASS

- [ ] **Step 5: Commit** (`refactor: BGI font sizes use the shared script walk`)

---

### Task 3: Write a script and check it

**Files:**
- Modify: `backend/app/engines/bgi/script.py`
- Test: `backend/tests/engines/bgi/test_script.py`

**Interfaces:**
- Consumes: Task 1.
- Produces:

```python
def write_script(data: bytes, texts: Mapping[int, bytes], numbers: Mapping[int, int] | None = None) -> bytes
def check_script(data: bytes, written: bytes, texts: Mapping[int, bytes], numbers: Mapping[int, int] | None = None) -> None
```

`texts` maps a `Text.operand` to its new bytes, `numbers` a `FontCall.offset` to its new size. `check_script` raises
`ScriptError`.

- [ ] **Step 1: Write the failing tests**

```python
def test_only_the_translated_text_changes_and_the_marks_stay():
    data = bgi_script(push("なな"), push("あ@@"), SAY, push("い@@"), SAY).replace(b"@@", CUE)
    first, _ = read_script(data)
    texts = {first.names[0].operand: b"Nana", first.message.operand: b"Ah" + CUE}
    written = write_script(data, texts)
    check_script(data, written, texts)
    assert as_json(read_script(written)) == [{"name": "Nana", "message": "Ah\uf8f3\x01"}, {"message": "い\uf8f3\x01"}]
    assert written[len(data):] == b"Nana\0Ah" + CUE + b"\0"

def test_nothing_translated_gives_the_same_file():
    assert write_script(SCENE_A, {}) == SCENE_A

def test_a_string_two_messages_share_changes_only_where_it_is_translated():
    data = bytearray(bgi_script(push("やあ"), SAY, push("やあ"), SAY))
    data[52:56] = data[40:44]  # both messages now point at the first string
    data = bytes(data)
    assert as_json(read_script(write_script(data, {40: b"Hi"}))) == [{"message": "Hi"}, {"message": "やあ"}]
    both = write_script(data, {40: b"Hi", 52: b"Hi"})
    assert both[len(data):] == b"Hi\0"  # one new string, used twice

def test_a_file_without_a_final_zero_byte_gets_one_first():
    data = bgi_script(push("やあ"), SAY) + b"X"
    written = write_script(data, {40: b"Hi"})
    assert written[len(data):] == b"\0Hi\0"
    check_script(data, written, {40: b"Hi"})

def test_an_empty_translation_is_written_and_passes_the_check():
    data = bgi_script(push("やあ"), SAY)
    written = write_script(data, {40: b""})
    check_script(data, written, {40: b""})
    assert read_script(written) == []

def test_the_check_refuses_what_was_not_asked_for():
    data = bgi_script(*font_call(65), push("やあ"), SAY, push("うん"), SAY)
    first, second = read_script(data)
    texts, sizes = {first.message.operand: b"Hi"}, {40: 54}
    written = write_script(data, texts, sizes)
    check_script(data, written, texts, sizes)
    assert struct.unpack_from("<i", written, 40) == (54,)
    for wrong, why in (
        (written[:36] + b"\x01" + written[37:], "changed bytes outside"),
        (write_script(data, {**texts, second.message.operand: b"No"}, sizes), "changed bytes outside"),
        (write_script(data, {first.message.operand: b"Ho"}, sizes), "not the intended"),
        (write_script(data, texts), "font size 54"),
    ):
        with pytest.raises(ScriptError, match=why):
            check_script(data, wrong, texts, sizes)

@pytest.mark.skipif(not os.environ.get("BGI_REAL_SCRIPTS"), reason="BGI_REAL_SCRIPTS is not set in local.env")
def test_every_real_script_reads_as_stored_and_can_be_rewritten():
    scripts = sorted(Path(os.environ["BGI_REAL_SCRIPTS"]).glob("*.bgi"))
    assert scripts
    for path in scripts:
        data = path.read_bytes()
        entries = read_script(data)
        assert as_json(entries) == json.loads(path.with_name(path.name + ".json").read_text("utf-8-sig")), path.name
        texts = {e.message.operand: f"Line {i}.".encode() for i, e in enumerate(entries)}
        check_script(data, write_script(data, texts), texts)
```

- [ ] **Step 2: Run them to see them fail**

Run: `pytest tests/engines/bgi/test_script.py -q`
Expected: collection error, `cannot import name 'write_script'`

- [ ] **Step 3: Implement both functions**

`write_script` copies `data`, writes the `numbers`, appends a zero byte if there are `texts` and the file does not end in
one, then appends each distinct string once with its NUL and writes its address, counted from the start of the code, into
the operand. `check_script` compares the first `len(data)` bytes with the operands in `texts` and `numbers` blanked on
both sides (`the written script changed bytes outside its translated text`), then each number
(`the written script does not hold font size 54 at offset 40`), then, for every name and message of
`read_script(data)`, the string its operand now points at against `texts` or else the original bytes
(`the written text at offset 40 is not the intended one`). It looks strings up by operand, not by entry order, so an
empty translation does not shift the rest.

- [ ] **Step 4: Run the tests**

Run: `pytest tests/engines/bgi -q`
Expected: PASS

- [ ] **Step 5: Commit** (`feat: write BGI scripts in Python and check the result`)

---

### Task 4: Build without VNTextPatch

**Files:**
- Modify: `backend/app/engines/bgi/adapter.py` (`export_scripts`, `_sidecar_entries`, `_operand`, `_lower_fonts`,
  `_check_fonts`), `backend/app/engines/bgi/markup.py` (docstring)
- Test: `backend/tests/engines/bgi/test_export.py`

**Interfaces:**
- Consumes: `read_script`, `as_json`, `write_script`, `check_script`, `ScriptError`; `read_fonts`.
- Produces: `BgiAdapter.export_scripts` with today's signature and return value.

- [ ] **Step 1: Move the tests onto real scripts**

Drop `bgi_vntextpatch`, `FAKE_MAGIC`, `font_insertlocal` and `test_without_vntextpatch_output_is_a_runtime_error`.
`entries(path)` becomes `as_json(read_script(path.read_bytes()))`. Two tests change their setup:

- `test_an_existing_newline_in_a_message_survives_a_round_trip` stages its own script
  `bgi_script(push("一行目\n二行目"), SAY, push("うん"), SAY)` with the matching sidecar, since a sidecar that differs from
  the script is now stale.
- `test_a_staged_copy_whose_operand_is_not_the_calls_size_refuses_the_build` goes: there is no staged copy.
  `test_an_operand_that_is_not_the_calls_size_refuses_the_build` stays and covers the case.

Then add, with a `stage(tmp_path, **scripts)` helper that writes each `<name>.bgi` and the sidecar made from
`as_json(read_script(data))` into `w/source/`:

```python
def test_a_build_keeps_the_mark_in_translated_and_untranslated_lines(tmp_path):
    data = bgi_script(push("あ@@"), SAY, push("い@@"), SAY).replace(b"@@", b"\xff\x01")
    work, out = stage(tmp_path, scene=data), tmp_path / "patch"
    export(work, out, {"scene.bgi": [ExportMessage(0, entry_hash(None, "あ" + CUE), None, "Ah [T0]")]})
    assert entries(out / "scene.bgi") == [{"message": "Ah " + CUE}, {"message": "い" + CUE}]

def test_a_speaker_is_written_only_where_the_script_has_one_name(tmp_path):
    say = (push("やあ"), SAY)
    data = bgi_script(push("なな"), *say, *say, push("なな"), push(""), SAY, push("リコ"), *say)
    work, out = stage(tmp_path, scene=data), tmp_path / "patch"
    export(work, out, {"scene.bgi": [
        ExportMessage(0, entry_hash("なな", "やあ"), "Nana", "Hi"),
        ExportMessage(1, entry_hash(None, "やあ"), "Nana", "Hi"),
        ExportMessage(2, entry_hash(None, "やあ"), "Nana", "Hi"),
    ]})
    assert entries(out / "scene.bgi") == [
        {"name": "Nana", "message": "Hi"}, {"message": "Hi"}, {"names": ["なな", "リコ"], "message": "Hi"}]

def test_a_sidecar_that_differs_from_the_script_is_stale(tmp_path):
    work = stage(tmp_path, scene=bgi_script(push("やあ"), SAY))
    (work / "source/scene.bgi.json").write_text('[{"message": "うん"}]', "utf-8")
    with pytest.raises(StaleExport):
        export(work, tmp_path / "patch", {"scene.bgi": [ExportMessage(0, entry_hash(None, "うん"), None, "Hi")]})

def test_a_refused_build_leaves_no_script_behind(tmp_path):
    data = bgi_script(push("やあ"), SAY)
    work, out = stage(tmp_path, a=data, b=data), tmp_path / "patch"
    good = ExportMessage(0, entry_hash(None, "やあ"), None, "Hi")
    with pytest.raises(StaleExport):
        export(work, out, {"a.bgi": [good], "b.bgi": [replace(good, source_hash="0" * 40)]})
    assert list(out.iterdir()) == []

def test_a_script_that_fails_the_check_refuses_the_build(tmp_path, font_workdir, monkeypatch):
    monkeypatch.setattr("app.engines.bgi.adapter.write_script", lambda data, texts, numbers=None: data)
    with pytest.raises(RuntimeError, match="font.bgi: the written"):
        export(font_workdir, tmp_path / "patch", {"font.bgi": [font_message(font_size=54, font_from=65)]})
```

In the font tests, `test_a_message_that_was_not_lowered_leaves_the_script_as_it_was` now asserts that the size at
`font_offset` is still 65 and the message reads `Hi`. `test_a_written_script_that_lost_the_new_size_refuses_the_build`
is replaced by the last test above.

- [ ] **Step 2: Run them to see them fail**

Run: `pytest tests/engines/bgi/test_export.py -q`
Expected: FAIL, the build still calls VNTextPatch

- [ ] **Step 3: Implement**

`export_scripts` keeps its first lines (drop files without messages, the `unencodable` check, a fresh `out_dir`). Then
for each script it reads `source/<rel>` once and works out, in memory:

- `_texts(data, sidecar, rel, msgs) -> dict[int, bytes]`: `StaleExport(rel)` when `read_script` raises, when
  `as_json(...)` differs from the sidecar (read as `utf-8-sig`), when an ordinal is out of range or when its
  `entry_hash` differs. A body goes through `from_plain` with the tokens of its own message; a speaker is used only when
  the entry has exactly one name. Both are encoded as `cp932`.
- `_lowered(data, rel, msgs) -> dict[int, int]`: `_lower_fonts` without the staged file, from
  `read_fonts(data, <entry count>, rel)`. Its refusals ("cannot lower the font size", "messages disagree", "ask for a
  smaller font") and its log line stay.
- `write_script`, then `check_script`; a `ScriptError` from either becomes `RuntimeError(f"{rel}: {reason}")`.

Only when every script has passed are the files written to `out_dir`. Remove `_operand`, `_check_fonts`,
`_sidecar_entries` and the imports that go with them (`subprocess`, `tempfile`, `struct`; `scn` stays for `entry_hash`).
Rewrite the docstring to match. In `markup.py`, the `FF 01` paragraph says it is a mark of the game's own, that the
translator must keep it, and that VNTextPatch wrote it back as `81 01 01`, which is one reason BGI no longer uses it.

- [ ] **Step 4: Run the tests**

Run: `pytest tests/engines/bgi tests/test_patching.py tests/api/test_patch_api.py -q`
Expected: PASS

- [ ] **Step 5: Commit** (`fix: BGI builds keep the game's FF 01 mark`)

---

### Task 5: Extract without VNTextPatch

**Files:**
- Modify: `backend/app/engines/bgi/extract.py`, `backend/app/bgi_extract.py`, `backend/app/engines/bgi/adapter.py`
  (import docstring), `frontend/src/components/projects/GetScriptsPanel.tsx:358`
- Test: `backend/tests/engines/bgi/{helpers,conftest,test_extract,test_extract_job}.py`,
  `backend/tests/api/test_bgi_extract_job_api.py`, `frontend/src/components/projects/GetScriptsPanel.test.tsx:35`
- Delete: `backend/tests/fake_bgi_vntextpatch.py`, `backend/tests/engines/bgi/test_bundled_opcodes.py`,
  `backend/tests/engines/bgi/test_bundled_fonts.py`

**Interfaces:**
- Consumes: `read_script`, `as_json`, `ScriptError`.
- Produces: `read_one(data: bytes) -> tuple[list[dict] | None, str]`: the entries and `""`, or None and the reason.
  `extract_scripts` keeps its signature; `run` is only GARbro's now.

- [ ] **Step 1: Change the tests**

- `helpers.py`: `EMPTY_SCRIPT = bgi_script()`, `BROKEN_SCRIPT = bgi_script((0x7FFF,))`; remove `BYTES`,
  `FAKE_VNTEXTPATCH` and `SCRIPT_MAGIC`. `conftest.py`: remove the `extractlocal` branch, `calls`, the
  `FAKE_VNTEXTPATCH_KNOWN` variable and the fake `VNTextPatch.exe`.
- `test_extract.py`: `test_system_archives_are_skipped_by_name` no longer looks at `tools.calls`; remove
  `test_each_script_is_read_in_its_own_vntextpatch_call` and
  `test_a_malformed_sidecar_does_not_end_the_extraction`. `read_one` takes only the bytes. The unreadable log line is
  `Could not read broken: Opcode 0x7FFF at 0x0 is not in the operand table`.
- `test_extract_job.py`: `faked_tools` runs only the fake GARbro (no `extract`, no `timeout_on`); remove
  `test_vntextpatch_is_called_once_per_script` and `test_a_timed_out_call_skips_that_script_and_the_job_continues`;
  `test_start_needs_both_bundled_tools` becomes `test_start_needs_garbro`. Add:

```python
def test_stop_while_the_scripts_are_read_leaves_dump_alone(make, queue_job, tools, monkeypatch):
    ctx, _ = make({ARCHIVE: {"scene_a": SCENE_A}})
    job_id = queue_job(ctx)
    real = bgi_read.read_one

    def stopping(data):
        set_status(ctx, job_id, "cancelled")
        return real(data)

    monkeypatch.setattr(bgi_read, "read_one", stopping)
    run_bgi_extract(ctx, tools.settings, job_id)
    job, _ = job_of(ctx, job_id)
    assert job.status == "cancelled"
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None
```

- `test_bgi_extract_job_api.py`: the fixture creates only GARbro.
- `GetScriptsPanel.test.tsx`: `BGI_INTRO` is `"Reads the game's archives with GARbro and saves each story script for
  import, without running the game. The game folder is not changed."` (one line in the file).

- [ ] **Step 2: Run them to see them fail**

Run: `pytest tests/engines/bgi tests/api/test_bgi_extract_job_api.py -q`, and in `frontend/`
`npx vitest run src/components/projects/GetScriptsPanel.test.tsx`
Expected: FAIL (`read_one` arguments, `ToolMissing` for VNTextPatch, the intro text)

- [ ] **Step 3: Implement**

`read_one` calls `read_script` and turns `ScriptError` into its reason. Remove `_message`, `TOTAL_LINES`, the VNTextPatch
imports and the per-script temp folder. `start_bgi_extract` checks only `GARBRO`. Update the module docstrings, the
adapter's import docstring and `BGI_INTRO`. Delete the three files.

- [ ] **Step 4: Run the tests**

Run: `pytest tests -q -n auto`, and in `frontend/` `npm test`, `npm run build`, `npm run lint`
Expected: PASS except the failures `main` has too; lint shows only the three existing warnings. Then
`grep -rn "VNTEXTPATCH\|extractlocal\|insertlocal" app/engines/bgi app/bgi_extract.py` prints nothing.

- [ ] **Step 5: Commit** (`feat: BGI extraction reads scripts without VNTextPatch`)

---

### Task 6: The opcode tool and the docs

**Files:**
- Modify: `tools/bgi_opcodes.py`, `local.env.example`, `tools/README.md`, `docs/known-limits.md`, `AGENTS.md`
- Test: `backend/tests/test_bgi_opcodes_tool.py`

**Interfaces:**
- Consumes: nothing from the other tasks; the tool keeps its own walk because `--solve` tries shapes.
- Produces: `tools/bgi_opcodes.py <script or folder> [--solve]`.

- [ ] **Step 1: Change the tests**

Remove `test_load_templates_reads_the_csharp_table`, the two `test_the_source_...` tests,
`test_update_without_any_source_is_refused`, `TABLE` and `_table`. The walk and solve tests use
`TEMPLATES = {0x0000: "i", 0x0020: "", 0x0003: "m", 0x00F4: ""}`. The test of the committed table stays; its docstring
says the table is what the server reads with.

- [ ] **Step 2: Cut the tool down**

Remove `--update`, `--source`, `load_templates`, `env_source`, `resolve`, `TABLE`, `DOTENV`, `SOURCE_KEY` and unused
imports. The docstring says that adding an opcode means editing `opcodes_table.json` and extracting the game again.

- [ ] **Step 3: Update the docs**

- `local.env.example`: remove `VNTRANSLATIONTOOLS_DIR`; add `BGI_REAL_SCRIPTS=` (a project's `dump` folder of a BGI game,
  for `test_script.py` and `test_fonts.py`; empty: those tests skip).
- `tools/README.md`: the same two changes under "Machine-local paths". Above the first BGI section, say that since this
  change the server reads and writes BGI itself, so these DLL changes are still in the build but unused. Replace the
  `--update` paragraphs and "rebuilding this DLL and re-extracting is the whole fix" with editing the JSON table and
  extracting again.
- `docs/known-limits.md`: the X6 line on Stop (Stop kills GARbro; reading takes seconds and has none of its own); the
  2,262-character line (the limit came from VNTextPatch, which BGI no longer uses, but QC and the other Shift-JIS engines
  share it); a new line that a built script keeps the Japanese strings and grows by the length of the English, that a
  message with several names keeps them in Japanese, and that three opcodes' operand shapes are inferred.
- `AGENTS.md`: the `engines/bgi/` part of "Engine layer" (`script.py` reads, writes and checks; no VNTextPatch call).

- [ ] **Step 4: Run the tests and commit**

Run: `pytest tests/test_bgi_opcodes_tool.py tests/engines/bgi -q`
Expected: PASS. Two commits: `refactor: the BGI opcode table is ours to edit`, then `docs: BGI scripts in Python`.

---

## Gate before the merge

On the owner's Windows box, from one temp folder, deleted afterwards. The game folders and the live projects are only
read, and nothing is installed. `old` is `git archive main`, `new` is `git archive feat/bgi-python-scripts`, each with
its own temporary `GT_CONFIG_DIR` and `GT_WORKSPACE`; both run on the live checkout's `.venv`.

- [ ] **Stored scripts.** In `new`, run `tests/engines/bgi/test_script.py` three times with `BGI_REAL_SCRIPTS` set to the
  `dump` folder of `one-night-after`, `3pairfd` and `hpywkd`, and `test_fonts.py` with the first. All pass.
- [ ] **Font sizes.** `read_fonts` gives the same result in `old` and `new` for all 299 stored scripts.
- [ ] **Reading from the archives.** Run `extract_scripts` in both on each game. The same script names, bytes and
  entries, the same scripts without text, the same unreadable names. `one-night-after` gives 160 scripts.
- [ ] **Writing.** Copy `one-night-after` for each side: `project.db` through SQLite's backup from a `mode=ro`
  connection, plus `source/`. Build in both with `patching.build`, then run `extractlocal` on both results.
  - `extractlocal` of the new build equals `as_json(read_script(...))` of the same files.
  - Every message and name equals the old build's, except in messages whose source holds `FF 01`.
  - In those, the new text holds the mark as often as the stored translation holds its token. List any that hold it less
    often than the Japanese does.
  - `read_fonts` finds the same sizes in both builds.
- [ ] Anything else that differs stops the merge until it is explained.

## Merge and field check

Fold the branch's docs commits into one, merge to `main`, add the status entry to `AGENTS.md`, and ask the owner before
pushing. After the deploy, the spec's "Field check" on `one-night-after`, then a new Build and Install for `3pairfd`.
Step 1 of the field check (the marked line with the current patch) must happen before the new Install.
