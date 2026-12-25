# Kirikiri `.scn` in Python Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Import and Build of `.scn` run in our own Python instead of VNTextPatch, with the same entries, and every
written script is checked against its source before Build finishes.

**Architecture:** A new `engines/kirikiri/psb.py` reads the PSB container on demand and writes it by rebuilding only the
lists and dictionaries on the way to a changed string. `scn.py` finds the messages, names and choices in it, applies the
quote rule and checks each result. The adapter, the extraction check and the scene-name lookup call these.

**Tech Stack:** Python 3.12 standard library, pytest. No frontend change.

**Spec:** `docs/superpowers/specs/2026-12-25-kirikiri-scn-python-design.md` (approved by the owner 2026-12-25, with curly
quotes and the row-start fix)

**Branch:** `feat/scn-python` from `main` (`80dcd6ac` or later), in a worktree: other sessions commit in this checkout.
Neither the spec nor this plan is committed yet, so the branch's first commit adds both
(`docs: Kirikiri .scn in Python, spec and plan`).

## Global Constraints

- No new dependency. No script or text from a game goes into the repo; tests build their own `.scn`.
- Entries must equal VNTextPatch's: same order, same name, same message, `\n` (two characters) shown as CR LF. Otherwise
  stored translations lose their lines.
- Only `PSB` and `mdf`, versions 2 and 3, sections in the order names, entries, string offsets, strings, resource
  offsets, resource lengths, resources. The output is always a plain `PSB`.
- `scn.py` keeps `run_tool`, `VNTEXTPATCH`, `insert`, `entry_hash`, `to_kag`, `from_kag` and `to_psb`: Artemis, Yu-ris,
  AdvHD and BGI import some of them.
- Never raise anything but `PsbError` for bad data, and never loop on it.
- The build route maps `StaleExport` to 409 and `RuntimeError` to 424.
- Throwaway code that passed on all 926 real scripts is in
  `/Users/spica/code/oss/game-translator/.superpowers/scn-check/` (git-ignored): `build_psb.py`, `psbx.py` (`uints`, name
  table, `slots`), `writer.py`, `fast.py` (reading on demand, `changed`), `port.py` (`quotes`). Use its algorithms; write
  clean, typed code.
- Run backend tests from the worktree's `backend/` with
  `/Users/spica/code/oss/game-translator/backend/.venv/bin/python -m pytest`, written `pytest` below. The four Siglus
  `...differently_spelled_record` tests, and those that need `siglus-ssu`, fail on `main` too.
- Run `/verify` right before every commit that holds code; not before a commit of only docs or tests.
- Commit messages `<type>: <description>`. Never commit `tools/VNTextPatch/names.xml`. Ask the owner before pushing.

## Review Focus

- A project imported before this change, with old `.scn.json` files in `source/`: Build works with no new import (Task 3).
- A build refused on its second script: nothing is left in `build/scripts/` for Install to take (Task 3).
- Stop pressed while the extracted scripts are checked, now that no tool runs there: the job ends `cancelled` and `dump/`
  is untouched (Task 3).
- A translation with `é`, `—` or an emoji: it is stored and read back as typed (Task 2).
- A line with an English speaker in a script that has no name there: the message is written and no name appears (Task 2).

## File map

| File | Holds |
|---|---|
| `backend/app/engines/kirikiri/psb.py` (new) | the PSB container: reading, writing, which values differ |
| `backend/app/engines/kirikiri/scn.py` | the entries of a `.scn`, the quote rule, writing with the check |
| `backend/app/engines/kirikiri/adapter.py` | import and export through `scn.py`, no tool call |
| `backend/app/script_check.py`, `cxdec_extract.py`, `extract_checks.py` | the extraction side, no tool call for `.scn` |
| `backend/app/engines/base.py`, `backend/app/api/projects.py` | an unreadable script with lines stops the import |
| `backend/tests/helpers/psb.py` (new) | `build_psb`, the test files |
| `backend/tests/engines/test_psb.py` (new) | the container |
| Deleted | `backend/tests/fake_vntextpatch.py`; `scn.extract` |

---

### Task 1: The PSB container

**Files:**
- Create: `backend/app/engines/kirikiri/psb.py`, `backend/tests/helpers/psb.py`
- Modify: `backend/app/extract_checks.py` (`_psb_array`, `psb_scene_name`)
- Test: `backend/tests/engines/test_psb.py` (new), `backend/tests/test_extract_checks.py`

**Interfaces:**
- Produces, in `psb.py`:

```python
MAGICS = (b"PSB\0", b"mdf\0")
Path = tuple[str | int, ...]                # ("scenes", 0, "texts", 3, 1)

class PsbError(ValueError): ...             # str(e) is the reason shown to the owner

class Node(NamedTuple): at: int; end: int   # a value's first byte, and where the next value may start

class Psb:
    data: bytes; version: int; root: Node   # `data` is the plain PSB; an mdf is unpacked
    def __init__(self, data: bytes) -> None
    def items(self, node: Node) -> list[Node] | None         # a list's values; None for any other type
    def fields(self, node: Node) -> dict[str, Node] | None   # a dictionary's values; None for any other type
    def text(self, node: Node) -> str | None                 # None for any other type
    def write(self, edits: Mapping[Path, str]) -> bytes
    def changed_paths(self, other: "Psb") -> set[Path]
```

- Produces, in `tests/helpers/psb.py`: `build_psb(root, version=3, resources=(), mdf=False) -> bytes`, from
  `.superpowers/scn-check/build_psb.py` with type hints. `root` is made of dict, list, str, int, None, and bytes for a
  resource that is also in `resources`.

- [ ] **Step 1: Copy the helper and write the failing tests**

```python
SCENE = {"name": "a.ks", "scenes": [{"title": "t", "texts": [["創眞", None, "あ\\nい"], [None, None, "地"], ["創眞", None, "地"]]}]}
FIRST = ("scenes", 0, "texts", 0)

def value(psb, path):            # the node at a path, through items and fields
def everything(psb, node=None):  # nested Python lists, dicts and strings; None for every other type

@pytest.mark.parametrize("version", [2, 3])
@pytest.mark.parametrize("mdf", [False, True])
def test_reads_both_versions_plain_and_compressed(version, mdf):
    psb = Psb(build_psb(SCENE, version, mdf=mdf))
    assert everything(psb) == SCENE and psb.version == version and psb.data.startswith(b"PSB\0")

@pytest.mark.parametrize("data, reason", [
    (b"", "not a PSB file"), (b"garbage", "not a PSB file"),
    (b"mdf\0\x10\0\0\0nonsense", "the compressed data is damaged"),
    (version_4, "PSB version 4 is not supported"),        # a built file with its version bytes set to 4
    (scrambled, "its header does not fit the file"),      # a built file with bytes 8 to 40 XORed with 0x5A
])
def test_says_why_a_file_cannot_be_read(data, reason): ...

@pytest.mark.parametrize("mdf", [False, True])
def test_a_file_cut_short_is_never_read(mdf):
    data = build_psb(SCENE, mdf=mdf)
    for size in range(len(data)):
        with pytest.raises(PsbError):
            Psb(data[:size])

def test_a_damaged_byte_gives_a_psb_error_or_a_value_and_never_hangs():
    data = build_psb(SCENE)
    for at in range(8, len(data)):
        for flip in (0x01, 0xFF):
            broken = bytearray(data); broken[at] ^= flip
            with contextlib.suppress(PsbError):
                everything(Psb(bytes(broken)))

@pytest.mark.parametrize("version", [2, 3])
def test_writing_nothing_gives_the_same_bytes(version):   # and an mdf comes back as its plain PSB
    assert Psb(build_psb(SCENE, version)).write({}) == build_psb(SCENE, version)
    assert Psb(build_psb(SCENE, version, mdf=True)).write({}) == build_psb(SCENE, version)

def test_a_value_written_with_its_own_text_gives_the_same_bytes(): ...   # edits = {FIRST + (2,): "あ\\nい"}

def test_writes_a_text_and_fills_an_empty_place():
    old = Psb(build_psb(SCENE)); new = Psb(old.write({FIRST + (1,): "Souma", FIRST + (2,): "A"}))
    assert everything(new)["scenes"][0]["texts"] == [["創眞", "Souma", "A"], [None, None, "地"], ["創眞", None, "地"]]
    assert old.changed_paths(new) == {FIRST + (1,), FIRST + (2,)}

def test_only_the_asked_value_changes_when_two_share_a_text(): ...       # texts 1 and 2 both hold 地; write one
def test_equal_children_that_share_their_bytes_part_when_one_changes(): ...  # two equal lists in one list

@pytest.mark.parametrize("count", [255, 256, 65_536])
def test_a_string_number_grows_when_it_must(count):   # a list of `count` different strings, then one new one
    ...  # the new one reads back and every other string is unchanged

def test_the_version_3_header_checksum_is_right():
    data = Psb(build_psb(SCENE)).write({FIRST + (2,): "A"})
    assert zlib.adler32(data[8:40]) == int.from_bytes(data[40:44], "little")

def test_resources_keep_their_bytes_and_alignment():
    source = build_psb({**SCENE, "res": b"RES1"}, resources=(b"RES1",)); new = Psb(source).write({FIRST + (2,): "ABC"})
    old_at, new_at = (int.from_bytes(d[32:36], "little") for d in (source, new))
    assert (new_at - old_at) % 16 == 0 and new[new_at:] == b"RES1"

@pytest.mark.parametrize("path", [("scenes",), ("nope",), FIRST + (9,)])
def test_refuses_to_write_where_no_text_can_go(path): ...                # PsbError

def test_changed_paths_refuses_other_names_old_strings_or_resources(): ...   # one file per case, PsbError each
```

  In `test_extract_checks.py`, build the first file of `test_name_unnamed_scenes_reads_psb_and_mdf_root_dict` with
  `build_psb({"name": "s01_オープニング.txt"}, mdf=True)`; its assertions stay.

- [ ] **Step 2: Run them to see them fail**

Run: `pytest tests/engines/test_psb.py tests/test_extract_checks.py -q`
Expected: `ModuleNotFoundError: app.engines.kirikiri.psb`

- [ ] **Step 3: Implement `psb.py`**

- `__init__` unpacks an `mdf` (the size field must match), then checks the magic, the version, and that the header length
  is 40 or 44, the names start right after it, and the sections come in order and end inside the file. Ignore the header's
  encryption flag and do not require a right checksum on read.
- Array counts and string places are checked against their section. The parent chain of a name is at most as long as the
  name table, or it is a loop.
- A child must start inside its parent. Its `end` is the next different child start, or the parent's end.
- `write`: a new text goes at the end of the strings unless the file holds it already. Equal children of one container
  share their bytes, as in the games' files. Zero bytes after the strings make the resources move by a multiple of 16; with
  no edits nothing moves.
- `changed_paths`: names, old strings, old string offsets and everything from the resource offsets on must be equal byte
  for byte, else `PsbError`. Then walk both trees and skip pairs whose bytes are equal.

- [ ] **Step 4: Use it in `extract_checks.py`**: `psb_scene_name(data: bytes) -> str | None` takes the first text among
  the root's fields that ends in `.ks`, `.txt` or `.scn`, as now. Delete `_psb_array`. It still answers None for anything
  it cannot use, an unsafe name (`ImportFailed`) included.

- [ ] **Step 5: Run the tests**: the command of step 2. Expected: all pass.

- [ ] **Step 6: Commit** (`feat: read and write PSB files in Python`)

---

### Task 2: The entries of a `.scn`

**Files:**
- Modify: `backend/app/engines/kirikiri/scn.py`
- Test: `backend/tests/engines/test_scn.py`

**Interfaces:**
- Consumes: `Psb`, `PsbError`, `Path`, `build_psb` from Task 1.
- Produces, in `scn.py`:

```python
class Entry(NamedTuple):
    name: str | None               # as VNTextPatch gave it: None when the line has no name
    message: str                   # a `\n` of the script shown as CR LF
    name_at: Path | None           # where an English name goes
    message_at: tuple[Path, ...]   # the message, then its copy in `selectInfo` when it has one

def read(data: bytes) -> list[Entry]                                            # raises PsbError
def fancy_quotes(text: str) -> str
def write(data: bytes, texts: Mapping[int, tuple[str | None, str]]) -> bytes    # entry number: (speaker, message)
```

- [ ] **Step 1: Write the failing tests**

```python
def scn_file(texts=(), selects=(), info=()):   # one scene; `info` becomes selectInfo.select
    scene = {"texts": list(texts), "selects": list(selects), "selectInfo": {"select": list(info)}}
    return build_psb({"scenes": [scene]})

def shown(data): return [(e.name, e.message) for e in read(data)]

@pytest.mark.parametrize("text, expected, name_at", [
    (["創眞", [["ソーマ", "あ\\nい", 3, "あい", "あい"]], None], ("ソーマ", "あ\r\nい"), (1, 0, 0)),  # a language's own name
    (["創眞", [[None, "あ", 1, "あ", "あ"]], None], ("創眞", "あ"), (0,)),        # none there: the internal name
    ([None, [[None, "あ", 1, "あ", "あ"]], None], (None, "あ"), None),            # no name
    (["創眞", "ソーマ", "あ"], ("ソーマ", "あ"), (1,)),                           # no language list
    (["創眞", None, "あ"], ("創眞", "あ"), (1,)),                                 # its display name is empty
    (["＠", None, "あ"], ("＠", "あ"), (0,)),
    (["創眞", "ソーマ", [[None, "あ"]]], ("創眞", "あ"), (0,)),                   # the list in third place wins
])
def test_reads_a_line_as_vntextpatch_did(text, expected, name_at):
    (entry,) = read(scn_file([text]))
    assert (entry.name, entry.message) == expected
    assert entry.name_at == (name_at and ("scenes", 0, "texts", 0, *name_at))

def test_reads_the_lines_of_a_scene_before_its_choices():
    data = scn_file([[None, None, "あ"]], [{"text": "はい"}, {"text": "x", "language": [{"text": "いいえ"}]}, {"n": 1}])
    assert shown(data) == [(None, "あ"), (None, "はい"), (None, "いいえ")]

def test_a_line_without_a_message_is_left_out(): ...    # ["創眞", None, None] gives no entry
def test_a_file_without_scenes_has_no_entries(): ...    # build_psb({"name": "x"}) gives []
def test_a_line_shorter_than_it_must_be_is_unreadable(): ...   # ["創眞"] raises PsbError

@pytest.mark.parametrize("text, expected", [
    ('"It\'s \'fine\'."', "“It’s ‘fine’.”"),
    ("a simple\\n'I'm glad,'", "a simple\\n‘I’m glad,’"),   # the start of a row
    ('One,\\n"two."', "One,\\n“two.”"),
    ('%f"a";x "b"', '%f"a";x “b”'),                         # inside a control code
    ('["a"] "b"', '["a"] “b”'),                             # and inside brackets
    ('%r"a"', "%r”a”"), ('so--"a"', "so--”a”"),             # as VNTextPatch: not a start
    ("“a”", "“a”"),
])
def test_fancy_quotes(text, expected):
    assert fancy_quotes(text) == expected

def test_writes_message_and_name_where_each_goes():
    data = scn_file([["創眞", [[None, "あ", 1, "あ", "あ"]], None], ["創眞", None, "い"], ["創眞", None, "う"]])
    new = write(data, {0: ("Souma", 'A\r\n"b"'), 1: ("Souma", "B")})
    assert everything(Psb(new))["scenes"][0]["texts"] == [
        ["Souma", [[None, "A\\n“b”", None, "あ", "あ"]], None], ["創眞", "Souma", "B"], ["創眞", None, "う"]]

def test_no_speaker_leaves_the_name_alone(): ...                     # (None, "A"): the name slot stays null
def test_a_speaker_for_a_line_without_a_name_is_ignored(): ...       # message written, both name places still null
def test_a_name_keeps_its_straight_quote(): ...                      # "D'Arc" is written as typed
def test_any_character_is_stored_as_typed(): ...                     # "é — 😀 ♥"
def test_a_translation_equal_to_its_japanese_is_fine(): ...          # {0: (None, "あ")} gives the same bytes

def test_equal_choices_keep_their_own_text_and_the_copies_follow():
    data = scn_file(selects=[{"text": "はい"}, {"text": "はい"}, {"text": "他"}],
                    info=[{"text": "はい", "runLineStr": "はい"}, {"text": "はい"}, {"text": "別"}])
    scene = everything(Psb(write(data, {0: (None, "Yes"), 1: (None, "Sure"), 2: (None, "Other")})))["scenes"][0]
    assert [s["text"] for s in scene["selects"]] == ["Yes", "Sure", "Other"]
    assert scene["selectInfo"]["select"] == [{"text": "Yes", "runLineStr": "はい"}, {"text": "Sure"}, {"text": "別"}]

@pytest.mark.parametrize("wrong", [
    lambda edits: {**edits, ("scenes", 0, "texts", 1, 2): "x"},   # another line changed too
    lambda edits: {},                                             # the translation is missing
])
def test_refuses_a_file_that_is_not_what_was_asked(wrong, monkeypatch):
    real = Psb.write
    monkeypatch.setattr(Psb, "write", lambda self, edits: real(self, wrong(edits)))
    with pytest.raises(PsbError):
        write(scn_file([[None, None, "あ"], [None, None, "い"]]), {0: (None, "A")})
```

  `everything` moves to `tests/helpers/psb.py`, so both files share it.

- [ ] **Step 2: Run them to see them fail**

Run: `pytest tests/engines/test_scn.py -q`
Expected: `ImportError: cannot import name 'read'`

- [ ] **Step 3: Implement**

- `read` follows `slots` in `psbx.py`, which follows VNTextPatch's `GetPsbStrings`. A choice's copy is
  `scenes[i].selectInfo.select[n].text`, with the choice's own position `n`, and only when it holds the same Japanese.
- `fancy_quotes` is `quotes` in `port.py`, where the start also counts right after a `\n`. Its control codes are `_CODE`
  plus `\[.+?\]`.
- `write` turns each message into `fancy_quotes(to_psb(message))`, writes, opens the result again and raises unless
  `changed_paths` is within the asked paths and each asked path holds its text. Reasons: `the written script changed
  something else` and `the written script does not hold its translation`.

- [ ] **Step 4: Run the tests**: `pytest tests/engines/test_scn.py tests/engines/test_psb.py -q`. Expected: all pass.

- [ ] **Step 5: Commit** (`feat: read and write .scn scripts in Python and check the result`)

---

### Task 3: Import, Build and the extraction check without VNTextPatch

One task, because all of them read the same test files: once `fake_scn` is a real `.scn`, the fake tool cannot follow.

**Files:**
- Modify: `backend/app/engines/kirikiri/adapter.py` (`_import`, `_stage_scn_files`, `_export_scn`, `_scn_messages`,
  `_scn_entries`), `scn.py` (delete `extract`), `backend/app/script_check.py`, `backend/app/cxdec_extract.py:24,78`
- Test: `backend/tests/fakes.py`, `tests/engines/test_scn.py`, `test_kirikiri_import.py`, `test_kirikiri_patch.py`,
  `tests/test_script_check.py`, `test_cxdec_extract.py`, `test_extracting.py`, `tests/api/test_patch_api.py`,
  `test_dump_api.py`
- Delete: `backend/tests/fake_vntextpatch.py`

**Interfaces:**
- Consumes: `scn.read`, `scn.write`, `psb.PsbError`, `psb.MAGICS`.
- Produces: `ImportResult.unreadable` filled with relative paths for `.scn`; `script_check.check_scripts` with its current
  signature; `fake_scn(entries) -> bytes`, now a real `.scn` with each entry as
  `[name, [[None, message, len, message, message]], None, 0, {}]`, CR LF as `\n`.

- [ ] **Step 1: Move the tests onto real files**

  In `fakes.py`: `fake_scn` as above, no `FAKE_SCN_MAGIC`, no `.scn` in `FAKE_SCRIPTS`. Drop the `vntextpatch` fixture from
  every Kirikiri, dump and extracting test (Yu-ris keeps it), the `PSB_MAGICS` and `vntextpatch_command` patches, and the
  tests of `scn.extract` and of the fake's `.scn` half. `scn_entries(path)` in `test_kirikiri_patch.py` becomes
  `[(e.name, e.message) for e in scn.read(path.read_bytes())]`. Changed and new tests:

```python
@pytest.fixture(autouse=True)          # in test_kirikiri_import.py and test_kirikiri_patch.py, for the .scn tests
def no_vntextpatch(monkeypatch):       # scn.run_tool fails the test when called

# test_kirikiri_import.py
def test_import_scn_from_folder(...)   # as now; the staging folder holds only "a.ks.scn", no sidecar
def test_an_unreadable_scn_is_named_and_the_others_are_imported(tmp_path, caplog):
    good = fake_scn(SCN_ENTRIES)       # a.ks.scn good, b.ks.scn good[:-20], c.ks.scn good
    assert [f.relative_path for f in res.files] == ["a.ks.scn", "c.ks.scn"] and res.unreadable == ["b.ks.scn"]
    assert "b.ks.scn: " in caplog.text and not (tmp_path / "w/source.new/b.ks.scn").exists()
def test_no_readable_scn_fails_the_import(...)   # match "none of the 2 .scn scripts gave any text"
def test_scn_scripts_without_any_text_fail_the_import(...)   # match "the .scn scripts hold no text"

# test_kirikiri_patch.py
def test_export_scn_replaces_only_translated_messages(...)   # entry 0 unchanged; entry 1 ("少女", "“Huh?”\r\nWho")
def test_scn_export_replaces_the_name_and_still_checks_the_original_hash(...)   # the source file changes, not a sidecar
def test_an_old_sidecar_is_ignored(...)          # source/a.ks.scn.json holding b"not json": the export works
def test_a_staged_scn_that_cannot_be_read_is_stale(...)      # StaleExport
def test_a_refused_scn_leaves_no_script_behind(tmp_path, scn_workdir, monkeypatch):
    # scn.write raises PsbError("x") on its second call: RuntimeError "scenario/b.ks.scn: x", and out_dir is empty

# test_script_check.py
def test_fails_when_no_scn_reads(...)            # only a PSB magic: reason starts "no text in the 1 .scn; a.scn: "
def test_fails_when_no_scn_has_text(...)         # Check(False, "no text in the 2 .scn")
def test_a_stopped_tool_call_ends_the_check(...) # with a scrambled .ks, the one tool call left

# test_cxdec_extract.py
def test_start_needs_every_bundled_tool(...)     # without VNTextPatch.exe
def test_start_works_without_vntextpatch(...)    # that file deleted: 201
def test_stop_during_the_check(...)              # replaces the VNTextPatch one: check_scripts sets the job cancelled, then
                                                 # passes; the job ends cancelled, dump/ and cxdec-work do not exist

# test_patch_api.py
def test_build_with_a_script_that_fails_its_check_is_424(...)   # scn.write raises PsbError("x"):
                                                                # {"detail": "a.ks.scn: x"}
```

- [ ] **Step 2: Run them to see them fail**

Run: `pytest tests/engines tests/test_script_check.py tests/test_cxdec_extract.py tests/test_extracting.py tests/api/test_patch_api.py tests/api/test_dump_api.py -q -n auto`
Expected: the changed `.scn` tests fail; every other engine's tests pass.

- [ ] **Step 3: Implement**

- `_stage_scn_files(stage, scripts) -> tuple[list[ExtractedFile], list[str]]`: read each script in memory. Stage the
  readable ones, those without text too, as now; an unreadable one is named and its reason logged
  (`logger.warning("Could not read %s: %s", rel, reason)`). With no file to import, raise
  `ImportFailed("", 0, "none of the 2 .scn scripts gave any text. <first name>: <reason>")` or
  `ImportFailed("", 0, "the .scn scripts hold no text")`. No sidecar.
- `_export_scn`: read the staged script (`PsbError` is `StaleExport(rel)`), compare each message's hash, then `scn.write`
  (`PsbError` is `RuntimeError(f"{rel}: {e}")`). Build every script in memory before the first is written to `out_dir`.
- `_check_scn(scns: list[Path]) -> Check | None`: None at the first script that gives an entry, else `no text in the N .scn` and, when
  one could not be read, `; <name>: <reason>` of the first. Delete
  `vntextpatch_command`; take `MAGICS` from `psb`.
- `cxdec_extract`: `VNTEXTPATCH` leaves the tool list and the imports.

- [ ] **Step 4: Run the tests**: the command of step 2. Expected: all pass but the known Siglus ones. Then
  `grep -rn "FAKE_SCN\|scn\.extract\|vntextpatch_command" app tests` prints nothing.

- [ ] **Step 5: Commit** (`feat: import and build .scn without VNTextPatch`)

---

### Task 4: An unreadable script never costs translations

**Files:**
- Modify: `backend/app/engines/base.py` (`ImportResult`), `backend/app/engines/kirikiri/adapter.py`,
  `backend/app/api/projects.py` (`_import`, the comment at `ImportFailed()` in `import_error_body`)
- Test: `backend/tests/api/test_scn_import_api.py` (new)

**Interfaces:**
- Consumes: `fake_scn`, `write_xp3`, the `client` and `db_for` fixtures, `_file_key` and `ORPHANED` from `app/importer.py`.
- Produces: `ImportResult.unreadable_reasons: dict[str, str]` (relative path to reason, empty by default). Only Kirikiri
  fills it, so no other engine's import changes.

- [ ] **Step 1: Write the failing tests**

```python
# A project whose data.xp3 holds a.ks.scn and scenario/b.ks.scn, imported, with one translated line in each.

def test_a_broken_script_with_lines_stops_the_import_and_changes_nothing(...):
    # data.xp3 rewritten: a.ks.scn with other text, b.ks.scn cut short
    r = client.post(f"/api/projects/{slug}/import", json={})
    assert r.status_code == 422 and r.json()["file"] == "scenario/b.ks.scn"
    assert "The project has lines from this script, so nothing was imported." in r.json()["reason"]
    # every line's id, status, ordinal and translation as before; source/ byte for byte as before; no source.new

def test_it_is_found_again_when_the_script_moved_to_another_folder(...)   # broken as other/B.ks.scn: still 422
def test_a_broken_script_that_is_new_is_only_listed(...)   # c.ks.scn cut short: 200, unreadable == ["c.ks.scn"], 0 orphaned
def test_a_broken_script_with_only_orphaned_lines_is_only_listed(...)     # 200
```

- [ ] **Step 2: Run them to see them fail**

Run: `pytest tests/api/test_scn_import_api.py -q`
Expected: the first two fail with 200 instead of 422.

- [ ] **Step 3: Implement**: a helper in `projects.py`, called in `_import` inside the `try` before `_apply`, that raises
  `ImportFailed(rel, 0, f"{reason}. The project has lines from this script, so nothing was imported.")` for the first
  script in `unreadable_reasons` with a line that is not orphaned. It matches files by `_file_key`, as `apply_import` does.

- [ ] **Step 4: Run the tests**: `pytest tests/api tests/engines -q -n auto`. Expected: all pass but the known Siglus ones.

- [ ] **Step 5: Commit** (`fix: an unreadable .scn no longer orphans its translated lines`)

---

### Task 5: The words and the docs

**Files:**
- Modify: `backend/app/extracting.py` (the tool table, step 3, C4, the VNTextPatch line), `docs/known-limits.md`,
  `tools/README.md`, `AGENTS.md`
- Test: `backend/tests/test_extracting.py`

- [ ] **Step 1: Agent instructions.** The table row reads `| VNTextPatch (bundled, 2.1) | .scn text extraction | To look at
  a .scn's text; the importer reads .scn itself. |` (with its backticks). The tool line drops "a scene that does not extract
  will not import". The rest may stay. In the test at line 199, also assert that `Used by the importer itself` is gone.
- [ ] **Step 2: `docs/known-limits.md`.** Correct the Kirikiri import sentence in the BGI (X6) entry: only a scrambled `.ks`
  runs a tool. Add a section "Kirikiri `.scn` scripts" with the spec's limits: versions 1 and 4, other section orders, the
  name slot, the text length and the speech and search copies, `runLineStr`, the quote marks that stay wrong, the Patch
  page not noticing a new writer, and that other engines can still orphan the lines of a script they cannot read.
- [ ] **Step 3: `tools/README.md` and `AGENTS.md`.** VNTextPatch now serves Yu-ris, Artemis and AdvHD. In `AGENTS.md`: a new
  status entry at the top of "Where the plan stands", "BGI scripts in our own Python" no longer lists `.scn` as a user of
  VNTextPatch, the standing rule reads "Own `.ks` and `.scn` readers in Python", and the engine layer paragraph names
  `psb.py`.
- [ ] **Step 4: Run the whole backend suite** (`pytest -n auto`) and note the counts in `AGENTS.md`. Then commit
  (`docs: .scn scripts in Python`), with the text change in `extracting.py` in its own commit before it
  (`docs: the extraction agent's note on VNTextPatch`).

---

## Gate before the merge

On the Windows box over SSH, on copies in `%TEMP%\scn-check` made by `copy_data.py`, always through `r.bat` (temporary
`GT_CONFIG_DIR` and `GT_WORKSPACE`). `old` is the checkout there (`main`), `new` the branch in its own temp folder. Copy
databases with SQLite's backup from a `mode=ro` connection. Never `open_db` a live project, open a game folder or touch a
running job. Run the games side by side, up to six at a time.

- [ ] **Unit tests on Windows:** `tests/engines/test_psb.py`, `test_scn.py`, `test_kirikiri_import.py`,
  `test_kirikiri_patch.py`, `tests/api/test_scn_import_api.py`.
- [ ] **Reading:** `scn.read` gives the stored JSON's entries for all 922 scripts with text and none for the other 4.
- [ ] **Import:** for each of the six games, `import_scripts` from the copied scripts and `apply_import` into the copied
  database: every line kept, 0 new, moved or orphaned.
- [ ] **Writing:** `dc5`, `dc5fl`, `dc5t4lm`, `doinaka` and `dracuriot`, exported by both sides from the same database copy.
  Decoded with `psbx.py`, the files differ only in quote marks at the start of a row.
- [ ] **`jktm` with a marker in every message and name slot:** only those places and the 119 copies differ, equal choices
  keep their own marker. With markers in every second entry, the name slots of the others stay empty.
- [ ] **Outside check:** VNTextPatch reads all the new files and gives the intended text.
- [ ] Time a whole import and a whole build of `dc5` on both sides and note them.
- [ ] Anything else that differs stops the merge until it is explained. Then delete the temp folder.

## Merge and field check

- [ ] Whole-branch review, then merge to local `main`. Ask the owner before pushing; they pull and restart on Windows.
- [ ] The spec's "Field check" with the owner: `dc5`, then `dc5t4lm`, `dc5fl` and a few test lines in `jktm`. Install and
  Uninstall only with their OK.
- [ ] Record the results in `AGENTS.md` and the spec's status line.
