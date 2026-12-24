# NScripter2 Part 1 (detection and import) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An NScripter2 game can be added as a project, and Import raw scripts brings in every message and choice, scene by
scene, without changing the game folder.

**Architecture:** A new package `app/engines/nscripter2/` reads the game's `.ns2` archives and `.txt` scripts in Python,
deciding for each file whether the loose copy, the archive copy or our own backup is the game's. The import runs as the
streamed job that Hibiki and CatSystem2 share. Build, Install and Uninstall are Part 2; until then Build answers with a
plain message.

**Tech Stack:** Python 3.12 (FastAPI, SQLAlchemy), React + TypeScript, pytest, vitest.

**Spec:** `docs/superpowers/specs/2026-12-24-nscripter2-engine-design.md` (approved 2026-12-24; Part 1 only)

**Branch:** `feat/nscripter2-import` from `main` (`ebc14b35` or later), in a worktree: other sessions commit in this
checkout. The spec and this plan are not committed. Copy both into the worktree and commit them with Task 6's docs; the
owner wants one docs commit per part.

## Global Constraints

- Engine name `nscripter2`, label `NScripter2`. `writes_cp932()`, `plain_text()` and `wraps_text()` True,
  `is_sidecar()` True, `patch_filename()` `""`. In `ADAPTERS` it goes between `CatSystem2Adapter` and `AdvhdAdapter`.
- No new dependency and no new bundled tool. No game file or script text goes into the repo; tests make their own.
- The game folder is only read.
- The line table and the `source_raw` table in the spec are exact.
- A new project's box is `w` x 2 - 1 characters by `h` rows from the game's `00.txt`, else 49 by 5.
- Build in Part 1 fails with `Build does not support NScripter2 games yet.` (a `RuntimeError`, which the route returns as
  424).
- Run backend tests from `backend/` with `.venv/bin/python -m pytest`, frontend from `frontend/`.
- Run `/verify` right before every commit that holds code; not before a commit of only docs or tests.
- Commit messages `<type>: <description>`. Never commit `tools/VNTextPatch/names.xml`.

## Review Focus

- An installed English script that somebody edited by hand: the import names it and stops, and never reads it as Japanese
  (Task 1).
- A Windows game copied with different letter case (`SYSTEM.LUA`, `02.TXT`, `00.NS2`): read as usual (Task 1).
- One script that is not valid Shift-JIS among good ones: reported as unreadable, the others imported (Task 3).
- Two labels that differ only in case: both scenes keep their lines instead of merging (Task 2).
- A game folder that cannot be read while the project is being created: the project is still created, with the 49 by 5 box
  (Task 4).

## File map

| File | Holds |
|---|---|
| `backend/app/engines/nscripter2/archive.py` (new) | the `.ns2` table and reading one file |
| `backend/app/engines/nscripter2/game_files.py` (new) | which copy of each file is the game's own |
| `backend/app/engines/nscripter2/script.py` (new) | lines, tags, choices, scenes and the box size of a script |
| `backend/app/engines/nscripter2/markup.py` (new) | script text to the source text the pipeline sees |
| `backend/app/engines/nscripter2/adapter.py` (new) | detection and import |
| `backend/tests/engines/nscripter2/` (new) | `helpers.py` and one test file per module |

---

### Task 1: The archive, and which files are the game's

**Files:**
- Create: `backend/app/engines/nscripter2/__init__.py` (empty), `archive.py`, `game_files.py`
- Test: `backend/tests/engines/nscripter2/__init__.py`, `helpers.py`, `test_archive.py`, `test_game_files.py`

**Interfaces:**
- Consumes: `BACKUP_SUFFIX`, `original_for_read` from `app/engines/archive_swap.py`; `ImportFailed` from `base.py`.
- Produces, in `archive.py`: `Ns2Error(ValueError)`; `Archive` (frozen) with `path: Path`,
  `entries: Mapping[str, tuple[int, int]]` (lower-case name to offset and size) and `read(name: str) -> bytes`;
  `open_archive(path: Path) -> Archive`, which reads the table only.
- Produces, in `game_files.py`:
  - `MARKER = "-- Patched by Tsumugi"`, the first line of every `system.lua` Part 2 will install.
  - `GameFile` (frozen): `name: str` (lower case), `data: bytes`, `origin: str` (`"loose"` or the archive's file name).
  - `GameFiles` (frozen): `files: Mapping[str, GameFile]`, `archives: tuple[Path, ...]`, `skipped: tuple[str, ...]`.
  - `is_game_folder(folder: Path) -> bool`.
  - `read_game_files(folder: Path, installed: Mapping[str, str]) -> GameFiles`, raising `ImportFailed`.
  - `installed` is `Project.installed_files`. Part 2 will write it as `{"02.txt": <sha256 of our file>}`, plus
    `{"02.txt.tsumugi-orig": <sha256 of the original>}` for a file of the game that it replaced.
- Produces, in `helpers.py`: `make_ns2(files: dict[str, bytes]) -> bytes`;
  `write_game(folder, archives: dict[str, dict[str, bytes]] | None = None, loose: dict[str, bytes] | None = None) -> Path`,
  which also writes an empty `game.exe`; `script(*lines: str) -> bytes` (cp932, CRLF after every line);
  `ROOT = b"basic.utf8_flag=0\r\n"`, `SYSTEM = b"local DIVISION=32\r\n"`,
  `UI = script('spputtext "window:text",0,%text,{font="text",wait=(7-_textspeed)*15,w=30,h=5},{font="rubytext"}')`.

The table: uint32 (little-endian) header size, which counts itself and the closing byte; then per file `"`, the name in
cp932, `"`, uint32 size; then the byte `e`. Payloads follow in table order.

- [x] **Step 1: Write the failing tests.**

```python
# test_archive.py
def test_every_file_reads_back(tmp_path):
    (tmp_path / "00.ns2").write_bytes(make_ns2({"00.txt": b"abc", "voice\\音.ogg": b"", "02.TXT": b"defg"}))
    archive = open_archive(tmp_path / "00.ns2")
    assert list(archive.entries) == ["00.txt", "voice\\音.ogg", "02.txt"]
    assert [archive.read(name) for name in archive.entries] == [b"abc", b"", b"defg"]

def test_an_odd_asset_name_does_not_stop_the_scripts(tmp_path):
    data = make_ns2({"bg0.png": b"xy", "02.txt": b"abc"}).replace(b"bg0.png", b"bg\x82.png")  # no valid cp932
    (tmp_path / "00.ns2").write_bytes(data)
    assert open_archive(tmp_path / "00.ns2").read("02.txt") == b"abc"

@pytest.mark.parametrize("data", [
    b"", b"\x05\x00", bytes(range(256)) * 16,  # fixed bytes: random ones break pytest -n
    make_ns2({"00.txt": b"abc"})[:9],            # the table is cut off
    make_ns2({"00.txt": b"abc"})[:-1],           # the last file runs past the end
    struct.pack("<I", 0xFFFFFFF0) + b'"a"',      # a table larger than the file
    make_ns2({"00.txt": b"abc"}).replace(b"e", b"x", 1),
])
def test_a_table_that_makes_no_sense_is_refused(tmp_path, data):
    (tmp_path / "00.ns2").write_bytes(data)
    with pytest.raises(Ns2Error, match="may be encrypted"):
        open_archive(tmp_path / "00.ns2")

# test_game_files.py
def read(folder, installed=None):
    result = read_game_files(folder, installed or {})
    return {name: (file.data, file.origin) for name, file in result.files.items()}

def test_the_highest_archive_wins_and_a_loose_file_beats_it(tmp_path):
    game = write_game(tmp_path, {"00.ns2": {"01.txt": b"a0", "02.txt": b"b0", "SYSTEM.LUA": b"s", "bg.png": b"x"},
                                 "01.NS2": {"01.txt": b"a1", "02.txt": b"b1"}}, {"02.TXT": b"loose"})
    assert read(game) == {"01.txt": (b"a1", "01.NS2"), "02.txt": (b"loose", "loose"), "system.lua": (b"s", "00.ns2")}
    assert [p.name for p in read_game_files(game, {}).archives] == ["00.ns2", "01.NS2"]

def test_an_unreadable_archive_stops_the_import_by_name(tmp_path):
    game = write_game(tmp_path, {"00.ns2": {"02.txt": b"b"}}, {"01.ns2": b"\xa1\xd6\x81#"})
    with pytest.raises(ImportFailed, match="01.ns2.*may be encrypted"):
        read_game_files(game, {})

def test_other_names_are_no_scripts(tmp_path):  # `._00.ns2` is what macOS leaves beside a copied file
    game = write_game(tmp_path, {"00.ns2": {"data\\02.txt": b"x", "002.txt": b"x"}}, {"._00.ns2": b"junk", "read me.txt": b"x"})
    assert read(game) == {}
```

  One parametrised test covers each row below, for `02.txt` with `OURS = b"english"`, `ORIG = b"japanese"` and an archive
  that also holds `02.txt` as `b"archive"`. "Backup" is a file `02.txt.tsumugi-orig`.

| `installed` holds | Loose `02.txt` | Backup | Result |
|---|---|---|---|
| nothing | `ORIG` | none, or `ORIG` | `ORIG`, `"loose"` |
| nothing | `OURS` | `ORIG` | `ImportFailed` (from `original_for_read`) |
| nothing | missing | `ORIG` | `ImportFailed` naming `02.txt.tsumugi-orig` |
| ours | `OURS` | none | the archive's copy; `skipped == ("02.txt",)` |
| ours | missing | none | the archive's copy |
| ours | `b"edited"` | none | `ImportFailed` naming `02.txt` |
| ours and original | `OURS` | `ORIG` | `ORIG`, `"loose"`; `skipped == ("02.txt",)` |
| ours and original | missing | `ORIG` | `ORIG`, `"loose"` |
| ours and original | `ORIG` | none, or `ORIG` | `ORIG`, `"loose"` |
| ours and original | `OURS` | missing, or `b"other"` | `ImportFailed` naming `02.txt.tsumugi-orig` |
| ours and original | `b"edited"` | `ORIG` | `ImportFailed` naming `02.txt` |

```python
def test_a_patch_of_another_project_stops_the_import(tmp_path):
    ours = MARKER.encode() + b"\r\n" + SYSTEM
    game = write_game(tmp_path, {"00.ns2": {"system.lua": SYSTEM}}, {"system.lua": ours, "02.txt": b"english"})
    with pytest.raises(ImportFailed, match="a Tsumugi patch that this project did not install"):
        read_game_files(game, {})

@pytest.mark.parametrize(("archives", "loose", "expected"), [
    ({"00.ns2": {}}, {}, True), ({}, {"07.NS2": b"encrypted"}, True), ({}, {"Root.lua": ROOT, "system.lua": SYSTEM}, True),
    ({}, {"system.lua": SYSTEM}, False), ({}, {"arc.ns2": b""}, False), ({}, {"nscript.dat": b""}, False),
])
def test_what_counts_as_an_nscripter2_folder(tmp_path, archives, loose, expected):
    assert is_game_folder(write_game(tmp_path, archives, loose)) is expected
```

- [x] **Step 2:** `.venv/bin/python -m pytest tests/engines/nscripter2` → FAIL, no module `app.engines.nscripter2`.
- [x] **Step 3: Implement.** Every `Ns2Error` reads `<what is wrong>; the archive may be encrypted`. `open_archive` checks
  the header size against the file size before it reads the table, and checks that every payload ends inside the file. Names are decoded with
  `errors="replace"`: only the ASCII names of the scripts matter, so an odd picture or voice name must not stop the import.
  `game_files.py` lists the folder once and matches names in lower case: archives `[0-9]{2}\.ns2`, files `root.lua`,
  `system.lua` and `[0-9]{2}\.txt`. `original_for_read` is
  called, with None as the hash, only for a loose file that `installed` does not hold: it refuses a missing file and
  does not check a backup's hash, so the recorded rows are decided in `game_files.py` itself. The marker is checked on a
  loose `system.lua` that `installed` does not hold. An
  `OSError` becomes an `ImportFailed` with its text. The two messages:
  - `this game folder holds a Tsumugi patch that this project did not install; uninstall it in that project first, or delete the loose files it added and restore any .tsumugi-orig file`
  - `Tsumugi installed this file and it has been changed since; put the game's own file back, or delete it if the game had none, then import again`
    (with `relative_path` the file's name).
- [x] **Step 4:** the same command → PASS.
- [x] **Step 5: Commit** `feat: read NScripter2 archives and loose scripts`.

---

### Task 2: The script and its text

**Files:**
- Create: `backend/app/engines/nscripter2/script.py`, `markup.py`
- Test: `backend/tests/engines/nscripter2/test_script.py`, `test_markup.py`

**Interfaces:**
- Produces, in `script.py`:
  - `ScriptError(ValueError)`.
  - `Text` (frozen): `line: int` (physical line, from 0), `kind: str` (`"message"` or `"choice"`), `tag: str | None` (what
    stands between the brackets), `raw: str`, `answer: int = 0` (its place in the `select`), and the property
    `speaker -> str | None` (the tag before `/`, None when empty).
  - `Scene` (frozen): `name: str`, `texts: tuple[Text, ...]`.
  - `read_scenes(stem: str, data: bytes) -> list[Scene]`, only scenes with text, in script order.
  - `read_box(ui: str) -> tuple[int, int] | None`, the `w` and `h` of the text window.
  - Part 2 writes a script back from `Text.line` and `Text.answer`, so both must be exact.
- Produces, in `markup.py`: `UnknownMarkup(ValueError)`; `to_plain(raw: str, hearts: bool) -> str`.

- [x] **Step 1: Write the failing tests.**

```python
# test_script.py
def flat(data, stem="02"):
    return [(s.name, t.line, t.kind, t.tag, t.raw, t.answer) for s in read_scenes(stem, data) for t in s.texts]

def test_each_kind_of_line():
    data = script("; メモ", "// メモ", "　はじめ。", "@Start", "bg \"背景.png\"", "[鮎/10000]「はい」", "[音声]「え」",
                  "ｱｱ。", "", 'SELECT "行く",@go,"やめる, 今は", @stop ; メモ', "if %a==1 then goto @go", "@empty", "wait 10")
    assert flat(data) == [
        ("02_top", 2, "message", None, "　はじめ。", 0),
        ("02_Start", 5, "message", "鮎/10000", "「はい」", 0),
        ("02_Start", 6, "message", "音声", "「え」", 0),
        ("02_Start", 7, "message", None, "ｱｱ。", 0),
        ("02_Start", 9, "choice", None, "行く", 0),
        ("02_Start", 9, "choice", None, "やめる, 今は", 1),
    ]

@pytest.mark.parametrize(("tag", "speaker"), [("鮎/10000", "鮎"), ("音声", "音声"), ("/10000", None), ("", None), (None, None)])
def test_the_speaker_is_the_tag_before_the_slash(tag, speaker):
    assert Text(0, "message", tag, "あ").speaker == speaker

def test_labels_that_differ_only_in_case_are_two_scenes():
    data = script("@s1", "あ", "@S1", "い", "@s1_2", "う", "@top", "え")
    assert [s.name for s in read_scenes("02", b"\x82\xa0\r\n" + data)] == ["02_top", "02_s1", "02_S1_2", "02_s1_2_2", "02_top_2"]

def test_a_line_end_of_lf_alone_reads_the_same():
    assert flat("@a\nあ\nい".encode("cp932")) == [("02_a", 1, "message", None, "あ", 0), ("02_a", 2, "message", None, "い", 0)]

def test_bytes_that_are_not_shift_jis_name_their_line():
    with pytest.raises(ScriptError, match="line 2 is not valid Shift-JIS"):
        read_scenes("02", b"@a\r\n\x82\r\n")

@pytest.mark.parametrize(("ui", "box"), [
    ('spputtext "window:text",0,%text,{font="text",w=30,h=5},{font="r"}', (30, 5)),
    ('  SPPUTTEXT "window:text",0,%text,{h=6,wait=1,w=25}', (25, 6)),
    ('spputtext "window:text",0,%text,{font="text",w=_w,h=5}', None),
    (';spputtext "window:text",0,%text,{w=30,h=5}', None),
    ('spputtext "window:text",0,%t,{w=30,h=5}\r\nspputtext "window:text",0,%t,{w=20,h=5}', None),  # two sizes: unknown
    ('spputtext "window:text",0,%t,{w=0,h=5}', None),
    ("", None),
])
def test_the_box_of_the_text_window(ui, box):
    assert read_box(ui) == box

# test_markup.py
@pytest.mark.parametrize(("raw", "plain"), [
    ("　朝だ。　 ", "朝だ。"), ("　　朝だ。", "　朝だ。"), ("{膣中/なか}と{犬/こ}", "膣中《なか》と犬《こ》"), ("{雨/}", "雨"),
    ("[注]だ", "[[注]だ"), ("a}b", "a}b"), ("　", "　"), ("", ""),
])
def test_the_text_the_pipeline_sees(raw, plain):
    assert to_plain(raw, hearts=False) == plain

def test_a_heart_only_where_the_game_makes_one():
    assert to_plain("好き〓", hearts=True) == "好き♥"
    assert to_plain("好き〓", hearts=False) == "好き〓"

@pytest.mark.parametrize("raw", ["あ\\nい", "《あ", "あ》", "{膣中", "{/なか}", "{あ/い/う}"])
def test_unknown_codes_are_refused(raw):
    with pytest.raises(UnknownMarkup):
        to_plain(raw, hearts=True)
```

- [x] **Step 2:** `.venv/bin/python -m pytest tests/engines/nscripter2/test_script.py tests/engines/nscripter2/test_markup.py`
  → FAIL, no such modules.
- [x] **Step 3: Implement.** Split the bytes on `b"\n"` (never a second byte in cp932) and decode line by line, dropping
  one trailing `\r`. In order: a label `@\w+` opens a scene; `\[([^\[\]]*)\](.*)` is speech; a first character above
  U+007F is narration; `select` followed by a space gives one choice per `"([^"]*)"\s*,\s*@\w+`; anything else is skipped.
  A scene name already used, compared in lower case, gets `_2`, `_3` and so on. `to_plain` returns a text of only spaces
  as it is; otherwise it refuses `\`, `《` and `》`, drops one leading full-width space and the trailing spaces, turns ruby
  into `base《reading》` (an empty reading leaves the base), refuses a `{` that is left, writes `[` as `[[`, and then the
  heart as `♥` (U+2665).
- [x] **Step 4:** the same command → PASS.
- [x] **Step 5: Commit** `feat: read NScripter2 scripts into scenes and lines`.

---

### Task 3: Detection and import

**Files:**
- Create: `backend/app/engines/nscripter2/adapter.py`, `backend/tests/engines/nscripter2/test_adapter.py`,
  `backend/tests/engines/nscripter2/test_real_game.py`
- Modify: `backend/app/engines/__init__.py`, `backend/tests/test_patching.py` (the `writes_cp932` and `plain_text` lists),
  `local.env.example`, `tools/README.md:28-31`

**Interfaces:**
- Consumes: Tasks 1 and 2; `EventLog`, `ImportCancelled` from `import_log.py`.
- Produces: `NScripter2Adapter`; `META_FILE = "nscripter2-import.json"`; `NOT_BUILT`. `import_scripts` takes the keyword
  arguments `on_event`, `cancelled` and `installed_files`, as `CatSystem2Adapter`'s does.
- Produces for Part 2, in `source/`: `system.lua` and every script with text, under their lower-case names, and
  `META_FILE`:
  `{"box": [30, 5] or null, "archives": [{"name": "00.ns2", "size": 123}], "loose": {"02.txt": "<sha256>"}, "origins": {"02.txt": "00.ns2", "system.lua": "loose"}}`.
  `loose` holds every loose file of the game that was read; `origins` only the staged files.

- [x] **Step 1: Write the failing tests** in `test_adapter.py`. `GAME` is one archive `00.ns2` with `root.lua` `ROOT`,
  `system.lua` `SYSTEM`, `00.txt` `UI` and

```python
SCENES = script("@s00", "　朝だ。", "[鮎/10000]「おはよう」", "@s01", 'select "行く",@a,"やめる",@b', "あ\\nい", "　夜だ。")
```

  as `02.txt`. `run(game, workdir, **kw)` calls `import_scripts` with the base arguments.

```python
def test_a_game_is_detected_after_catsystem2(tmp_path): ...
    # detect() gives NScripter2Adapter; ADAPTERS.index(NScripter2Adapter) == ADAPTERS.index(CatSystem2Adapter) + 1

def test_each_scene_is_a_file_with_its_lines(tmp_path):
    result = run(game, tmp_path)
    assert [(f.relative_path, [(m.ordinal, m.line_type, m.speaker_raw, m.source_raw) for m in f.messages]) for f in result.files] == [
        ("02_s00", [(0, "narration", None, "朝だ。"), (1, "dialogue", "鮎", "「おはよう」")]),
        ("02_s01", [(0, "choice", None, "行く"), (1, "choice", None, "やめる"), (3, "narration", None, "夜だ。")]),
    ]
```

  The left-out line keeps its number, so an ordinal is always the place in `Scene.texts`. Its log event has the kind
  `guard` and reads `left out 1 line(s), which stay Japanese: 02.txt line 6: unknown code in 'あ\\nい'` (at most 20 lines
  named in the message, then `and N more`; all of them in `data["left_out"]`), and `result.unreadable == []`.

```python
def test_the_hash_covers_the_tag_and_the_raw_text(tmp_path): ...
    # changing only the voice (10000 → 10001) changes that line's source_hash; adding a comment line above changes none

def test_the_import_stages_what_build_needs(tmp_path): ...
    # source.new holds exactly 02.txt, system.lua and META_FILE; the two are byte-identical to the game's; the record equals
    # the shape above with box [30, 5]; the game folder's files and bytes are as they were

def test_our_installed_files_are_not_read(tmp_path): ...
    # loose 02.txt = b"english" with its sha in installed_files: the Japanese lines come back, META "loose" has no 02.txt,
    # and the log holds "skipped 02.txt: it is our own patch"

def test_a_script_that_cannot_be_decoded_is_reported(tmp_path): ...
    # 03.txt = b"\x82\r\n" beside the good 02.txt: unreadable == ["03.txt"], 02's scenes are imported

def test_hearts_follow_root_lua(tmp_path): ...
    # root.lua with `str=str:replace("〓","❤")` (UTF-8): a 〓 line reads ♥; with `--str=str:replace("〓","❤")` it reads 〓

@pytest.mark.parametrize(("change", "reason"), [
    ({"system.lua": None}, "no system.lua"),
    ({"root.lua": b"basic.utf8_flag=1\r\n"}, "UTF-8"),
    ({"02.txt": script("wait 10")}, "no script with any text found"),
])
def test_an_import_that_cannot_work_says_why(tmp_path, change, reason): ...
    # ImportFailed with that text, e.events ends with one "failed" event, source.new is gone and source/ is untouched

def test_an_unknown_box_is_logged(tmp_path): ...
    # 00.txt without spputtext: record box null, a guard event
    # "Build will refuse: the game's 00.txt does not say how big its text box is"

def test_stop_leaves_nothing(tmp_path): ...            # cancelled=lambda: True → ImportCancelled, no source.new
def test_part_one_does_not_build(tmp_path): ...
    # export_scripts, build_patch and install_patch raise RuntimeError(NOT_BUILT); uninstall_patch returns None, because
    # the Uninstall route calls it with nothing recorded and does not catch a RuntimeError
```

  In `test_patching.py`, add `NScripter2Adapter` to the `writes_cp932` and `plain_text` lists.
- [x] **Step 2:** `.venv/bin/python -m pytest tests/engines/nscripter2 tests/test_patching.py` → FAIL.
- [x] **Step 3: Implement.** `identify` is `is_game_folder` and never raises. `source_hash` is the sha256 of
  `(tag or "") + "\0" + raw` in UTF-8; `source_sha256` is the whole script's. Hearts: a line of `root.lua` that is not a
  `--` comment holds `"〓"`, a comma, and `"❤"`, `"♥"` or `"♡"`. UTF-8: a line of `root.lua` starts with
  `basic.utf8_flag`, `=`, `1`. A missing `root.lua` means neither. `nothing_to_extract` is
  `Dump by playing and Let an agent extract are Kirikiri's; an NScripter2 game's scripts are read directly from its folder and archives`.
  Poll `cancelled` at the start, before each script and before the record is written. The first log event names what is
  read, `reading 00.ns2, 01.ns2 and 2 loose file(s)` (without the half that is empty), and the last is `imported 2 scene(s), 5 line(s)` with
  `decision=True`.
- [x] **Step 4:** the same command, then `.venv/bin/python -m pytest tests/engines` → PASS.
- [x] **Step 5: Commit** `feat: detect and import NScripter2 games`.
- [x] **Step 6: Write the real-game tests,** once per folder in `NSCRIPTER2_REAL_GAME` (split by `;`), skipped when it is
  unset, with writes only in `tmp_path`. For each game: `detect` gives `NScripter2Adapter`; `unreadable == []` and no
  left-out line; for every source text, `tags.mask(source, ParserConfig()).view` equals the text with `[[` as `[` (no text
  is lost to the Kirikiri rules); the folder listing with sizes and modification times is the same after; and the test
  prints the scenes, messages and choices. Add the variable to `local.env.example` and `tools/README.md` beside
  `CATSYSTEM2_REAL_GAME`.
- [x] **Step 7: Run them on the owner's Mac.** `/Users/spica/code/oss/game-translator/.superpowers/nscr2-probe/games/`
  holds the five games' real scripts packed the way each game has them (git-ignored; never copy them into the repo).
  `P=/Users/spica/code/oss/game-translator/.superpowers/nscr2-probe/games; NSCRIPTER2_REAL_GAME="$P/gakuen;$P/koujou;$P/byoutou;$P/byoutou2;$P/ndnl2" .venv/bin/python -m pytest tests/engines/nscripter2/test_real_game.py -s`
  → PASS, with exactly:

| Game | Scenes | Messages | Choices | Box |
|---|---|---|---|---|
| gakuen | 12 | 1,537 | 0 | 30 x 5 |
| koujou | 21 | 2,440 | 2 | 28 x 5 |
| byoutou | 30 | 2,798 | 0 | 30 x 5 |
| byoutou2 | 19 | 2,437 | 0 | 30 x 5 |
| ndnl2 | 30 | 4,656 | 6 | 25 x 6 |

- [x] **Step 8: Commit** `test: check NScripter2 import against real games`.

---

### Task 4: The import job and the starting box

**Files:**
- Modify: `backend/app/api/extract.py:101`, `backend/app/api/projects.py:25,386,459`, `backend/app/stream_import.py:1`
  (docstring), `backend/app/engines/base.py`, `backend/app/projects.py:16-21,82`,
  `backend/app/engines/catsystem2/adapter.py`, `backend/app/engines/nscripter2/adapter.py`
- Test: `backend/tests/api/test_nscripter2_import_api.py`, `backend/tests/engines/nscripter2/test_adapter.py`

**Interfaces:**
- Produces: `EngineAdapter.starting_values(self, game_path: Path) -> dict`, the `Project` columns a new project starts with
  when they differ from the defaults; `{}` in the base class. `_STARTING_VALUES` in `projects.py` goes away and
  CatSystem2's values move to its adapter unchanged.

- [x] **Step 1: Write the failing tests** in `test_nscripter2_import_api.py`, with the fixture of
  `test_catsystem2_import_api.py` on Task 3's `GAME`.

```python
def test_a_new_project_starts_with_the_games_own_box(...): ...        # (59, 5, {}); with w=25,h=6 in 00.txt: (49, 6, {})
def test_a_game_whose_box_is_unknown_still_makes_a_project(...): ...  # 00.ns2 = b"\xa1\xd6\x81#" → 201 and (49, 5, {})
def test_the_job_imports_the_lines_and_a_second_run_keeps_them(...): ...
    # run 1: done, 5 new; translate one line; run 2: kept 5, new 0, orphaned 0, the translation is there
def test_a_reimport_while_a_patch_is_installed_reads_the_japanese(...): ...
    # loose 02.txt = b"english" and Project.installed_files = {"02.txt": its sha256}: kept 5, orphaned 0
def test_a_lan_device_without_host_actions_may_start_it(...): ...     # 201
def test_stop_imports_nothing(...): ...                               # as the CatSystem2 test; 0 lines
def test_build_says_it_is_not_there_yet(...): ...
    # translate and accept one line, POST /patch/build → 424, "Build does not support NScripter2 games yet."
```

  `test_a_new_project_starts_with_the_small_size_box` in `test_catsystem2_import_api.py` must keep passing unchanged.
- [x] **Step 2:** `.venv/bin/python -m pytest tests/api/test_nscripter2_import_api.py` → FAIL (409, no job for the engine;
  box 60 by 3).
- [x] **Step 3: Implement.** Add `nscripter2` to the route's tuple and `NScripter2Adapter` to the `isinstance` tuple, and
  name it in the comments beside them. `create_project` spreads
  `BY_ENGINE.get(engine, KirikiriAdapter)(settings).starting_values(game_path)`. NScripter2's reads `00.txt` through
  `read_game_files(game_path, {})` and `read_box`; an `ImportFailed`, a missing or undecodable `00.txt` or no box gives
  25 x 5 cells, so 49 characters by 5 rows.
- [x] **Step 4:** `.venv/bin/python -m pytest tests/api tests/engines tests/test_projects_store.py -n auto` → PASS, apart
  from failures `main` already has (AGENTS.md lists them).
- [x] **Step 5: Commit** `feat: import NScripter2 games as a streamed job`.

---

### Task 5: The engine's name in the app

**Files:**
- Modify: `frontend/src/context.ts:10-24`, `frontend/src/components/projects/projectList.ts:26-35`,
  `frontend/src/components/projects/GetScriptsPanel.tsx:353,363-364`, `frontend/src/pages/settings/TextBoxPage.tsx:182-184`
- Test: `context.test.ts`, `projectList.test.ts`, `GetScriptsPanel.test.tsx`, `TextBoxPage.test.tsx`,
  `engineCopy.test.tsx`, `components/patch/failures.test.ts`

**Interfaces:**
- Consumes: `importsDirectly(engine: string): boolean`, which becomes true for `nscripter2` too.

- [x] **Step 1: Write the failing tests:** `extractsByJob('nscripter2')` and `importsDirectly('nscripter2')` are true;
  `ENGINE_LABELS.nscripter2` is `NScripter2`; `GetScriptsPanel` with `nscripter2` shows the button `Import raw scripts`
  and exactly
  `Reads the game's .ns2 archives and loose .txt scripts directly and imports each scene, without running or changing the game.`;
  the Raw scripts folder help reads `Not used for NScripter2: scripts are read directly from the game folder.`; the Text
  box page shows the two size fields, no third field and no Parser card; a stale build links to `Import again`, as the
  `catsystem2` row of `failures.test.ts` does.
- [x] **Step 2:** `npx vitest run src/context.test.ts src/components/projects src/components/patch src/pages/settings` →
  FAIL on the new cases.
- [x] **Step 3: Implement.** With three engines, pick the intro from a `Record<string, string>` keyed by engine instead of
  a longer condition.
- [x] **Step 4:** the same command → PASS; `npm run build` and `npm run lint` → clean apart from the three existing
  warnings.
- [x] **Step 5: Commit** `feat: name NScripter2 in the app`.

---

### Task 6: Docs and the full check

**Files:**
- Modify: `README.md:19-28`, `docs/known-limits.md`
- Add: the spec and this plan

- [x] **Step 1: Docs.** README row: NScripter2, `` `.txt` loose or in `.ns2` ``, `import only so far`. `known-limits.md`
  section "NScripter2 (import)":
  - Build and Install are not there yet. Until Part 2, QC counts characters instead of cells, treats a too-long line as a
    warning, and calls a `♥` an encoding error, so do not run a pipeline on these projects yet.
  - Old NScripter games (`nscript.dat`), encrypted archives and UTF-8 scripts cannot be read.
  - Menus, yes/no boxes, the window title and text in images are not imported.
  - Scenes are listed by name, not in story order, and the pipeline takes them in the same order.
  - A message with a `\` code, `《`, `》` or an unfinished `{` is left out and named in the import log. The five test games
    have none.
  - If somebody deletes only the `system.lua` of another project's patch, an import cannot tell that the scripts beside it
    are English.
- [x] **Step 2: Full checks,** started together: `.venv/bin/python -m pytest -n auto`, `npm test`, then `npm run build`,
  `npm run lint`, `npm run e2e`. Expected: only failures `main` has too; name each one.
- [x] **Step 3: The real games on the Windows box,** with the branch in its own temp folder there, never in the owner's
  running checkout, and `GT_CONFIG_DIR` and `GT_WORKSPACE` in a temp folder: Task 3's real-game tests with the five folders
  of the spec's table. Expected: Task 3's counts, and no change in any game folder. Add `E:\vmware\ttt\ndnl` by hand:
  detected, and the import fails naming `00.ns2` and `may be encrypted`.
- [x] **Step 4: Commit** `docs: NScripter2 spec, import and its limits`.

## After the plan

A whole-branch review, then the owner's field check, which needs the branch deployed: create a project on 絶頂病棟2 and on
絶頂学園, check the boxes (59 x 5), run Import raw scripts and compare the counts above, import again and see every line
kept, and look at Settings > Text box and Game in Light and Dark at 896 and 1440 px. Merge, push and deploy only with the
owner's OK. Before the merge, check that the untracked spec and plan in the main checkout match the branch's copies or are
older, and remove them, or git refuses the merge; from the branch's start on, edit only the worktree's copies. At merge, update AGENTS.md, the master plan and `docs/handoff-detail.md`. Part 2 gets its own plan; it changes
how `collect_exports` wraps this engine's text and how QC counts, so no pipeline run is worth doing before it.
