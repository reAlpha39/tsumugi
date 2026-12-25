# TyranoScript Part 1 (detection and import) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A TyranoScript game can be added as a project, and Import raw scripts brings in every message and choice with
its speaker, without changing the game folder.

**Architecture:** A new package `app/engines/tyranoscript/` reads `resources/app.asar` and its `.ks` scripts in Python,
with the engine's own line rules. The import runs as the streamed job that Hibiki, CatSystem2 and NScripter2 share.
Build, Install and Uninstall are Part 2; until then Build answers with a plain message.

**Tech Stack:** Python 3.12 (FastAPI, SQLAlchemy), React + TypeScript, pytest, vitest.

**Spec:** `docs/superpowers/specs/2026-12-25-tyranoscript-engine-design.md` (approved 2026-12-25; Part 1 only)

**Branch:** `feat/tyranoscript-import` from `main` (`41d8f94b` or later), in a worktree: other sessions commit in this
checkout. The spec and this plan are not committed. Copy both into the worktree and commit them with Task 6's docs; the
owner wants one docs commit per part.

## Global Constraints

- Engine name `tyranoscript`, label `TyranoScript`. `writes_cp932()`, `plain_text()` and `wraps_text()` False,
  `reads_speaker_names()` True, `is_sidecar()` True, `patch_filename()` `""`. In `ADAPTERS` it goes between
  `NScripter2Adapter` and `AdvhdAdapter`.
- No new dependency and no new bundled tool. No game file or script text goes into the repo; tests make their own.
- The game folder is only read.
- The table of line starts in the spec is exact.
- The starting box is the width inside the margins / (0.52 x font size) characters by the height inside the margins /
  (font size + line spacing) rows, both rounded.
- Build in Part 1 fails with `Build does not support TyranoScript games yet.` (a `RuntimeError`, which the route returns
  as 424).
- Run backend tests from `backend/` with `.venv/bin/python -m pytest`, frontend from `frontend/`.
- Run `/verify` right before every commit that holds code; not before a commit of only docs or tests.
- Commit messages `<type>: <description>`. Never commit `tools/VNTextPatch/names.xml`.

## Review Focus

- A game that waits for the click inside a macro of its own (`[macro name="lr"][l][r][endmacro]`): its messages still
  end there instead of running together (Task 2).
- `jname=あかね` without quotes, or with `'`: the name is read (Task 2).
- `#あかね` where the script could have written `#akane`: the same speaker, so one character (Task 3).
- One script saved as Shift-JIS among good ones: reported as unreadable, the others imported (Task 3).
- Our patch in the game folder with its backup deleted: the import stops and names the file, and never reads the English
  as Japanese (Task 1).

## File map

| File | Holds |
|---|---|
| `backend/app/engines/tyranoscript/asar.py` (new) | the archive's table and reading one file |
| `backend/app/engines/tyranoscript/game_files.py` (new) | detection, and which archive is the game's own |
| `backend/app/engines/tyranoscript/script.py` (new) | a script's tokens, attributes, macros and messages |
| `backend/app/engines/tyranoscript/layout.py` (new) | the text box, from `[position]` and `Config.tjs` |
| `backend/app/engines/tyranoscript/adapter.py` (new) | speakers, the import, its log and its record |
| `backend/tests/engines/tyranoscript/` (new) | `helpers.py` and one test file per module |

The game's own parser, for any doubt about a rule, is `.superpowers/tyrano-probe/pretty/kag.parser.js` in the main
checkout (git-ignored). It is a reference; do not copy it into the repo.

---

### Task 1: The archive, and which one is the game's

**Files:**
- Create: `backend/app/engines/tyranoscript/__init__.py` (empty), `asar.py`, `game_files.py`
- Test: `backend/tests/engines/tyranoscript/__init__.py`, `helpers.py`, `test_asar.py`, `test_game_files.py`

**Interfaces:**
- Consumes: `BACKUP_SUFFIX` from `app/engines/archive_swap.py`; `ImportFailed` from `base.py`.
- Produces, in `asar.py`: `AsarError(ValueError)`; `Entry` (frozen) with `offset: int | None` (None: the file is kept
  outside the archive) and `size: int`; `Archive` (frozen) with `path: Path`, `entries: Mapping[str, Entry]` (keys such as
  `data/scenario/first.ks`, letter case as stored) and `read(name: str) -> bytes`; `open_archive(path: Path) -> Archive`,
  which reads the table only.
- Produces, in `game_files.py`: `ARCHIVE = "resources/app.asar"`, `MARKER = "tsumugi.json"`;
  `is_game_folder(folder: Path) -> bool`, which never raises; `open_game(folder: Path) -> Archive`, raising `ImportFailed`.
  Part 2 will write `MARKER` into a patched archive as `{"project": "<folder name>", "original_sha256": "<hex>"}`.
- Produces, in `helpers.py`: `make_asar(files: dict[str, bytes], unpacked: Sequence[str] = ()) -> bytes`;
  `write_game(folder: Path, files: dict[str, bytes]) -> Path`, which writes `resources/app.asar` with those files plus
  `data/scenario/first.ks` (`b"[s]\n"`) and `tyrano/plugins/kag/kag.js` (`b""`) unless given, and an empty `game.exe`.

The table: four little-endian uint32 (`4`, `hs`, `hs - 4`, `n`), then `n` bytes of UTF-8 JSON, then zeros up to a multiple
of 4. A file's bytes start at `8 + hs + offset`. The JSON nests folders as `{"files": {name: …}}`; a file is
`{"offset": "<decimal string>", "size": <int>}`, or has `"unpacked": true` and no offset.

- [x] **Step 1: Write the failing tests.**

```python
# test_asar.py
FILES = {"index.html": b"<html>", "data/scenario/序章.ks": "あ".encode(), "data/empty.txt": b""}

def test_every_file_reads_back(tmp_path):
    (tmp_path / "app.asar").write_bytes(make_asar(FILES))
    archive = open_archive(tmp_path / "app.asar")
    assert {name: archive.read(name) for name in archive.entries} == FILES

def test_a_file_kept_outside_the_archive_is_named(tmp_path):
    (tmp_path / "app.asar").write_bytes(make_asar({**FILES, "data/a.ks": b"x"}, unpacked=["data/a.ks"]))
    archive = open_archive(tmp_path / "app.asar")
    assert archive.read("index.html") == b"<html>"
    with pytest.raises(AsarError, match="data/a.ks is kept outside the archive"):
        archive.read("data/a.ks")

@pytest.mark.parametrize("data", [
    b"", b"\x04\x00\x00\x00", bytes(range(256)) * 16,
    make_asar(FILES)[:40],                                   # the table is cut off
    make_asar(FILES)[:-1],                                   # the last file runs past the end
    struct.pack("<IIII", 4, 0xFFFFFFF0, 0xFFFFFFEC, 9) + b"{}",
    make_asar(FILES).replace(b'"offset":"0"', b'"offset":"x"'),
    make_asar(FILES).replace(b'{"files"', b'["files"', 1),
])
def test_a_table_that_makes_no_sense_is_refused(tmp_path, data):
    (tmp_path / "app.asar").write_bytes(data)
    with pytest.raises(AsarError, match="cannot be read"):
        open_archive(tmp_path / "app.asar")

# test_game_files.py
def test_a_tyranoscript_folder_is_recognised(tmp_path):
    assert is_game_folder(write_game(tmp_path / "game", {}))

@pytest.mark.parametrize("files", [
    {"index.html": b""},                                                        # another Electron app
    {"data/scenario/first.ks": b""}, {"tyrano/plugins/kag/kag.js": b""},        # only one of the two
])
def test_another_electron_app_is_not(tmp_path, files):
    (tmp_path / "resources").mkdir()
    (tmp_path / "resources/app.asar").write_bytes(make_asar(files))
    assert not is_game_folder(tmp_path)

def test_a_folder_with_no_or_a_broken_archive_is_not(tmp_path):
    assert not is_game_folder(tmp_path) and not is_game_folder(tmp_path / "missing")
    (tmp_path / "resources").mkdir()
    (tmp_path / "resources/app.asar").write_bytes(b"junk")
    assert not is_game_folder(tmp_path)

def patched(game, backup: bytes | None):
    """Turns `game` into one our Part 2 patched: English with the marker, and `backup` beside it."""
    original = game / "resources/app.asar"
    sha = hashlib.sha256(original.read_bytes()).hexdigest()
    marker = json.dumps({"project": "p", "original_sha256": sha}).encode()
    if backup is not None:
        (game / "resources/app.asar.tsumugi-orig").write_bytes(backup)
    write_game(game, {"data/scenario/a.ks": b"english", MARKER: marker})

def test_the_games_own_archive_is_read_even_beside_a_stray_backup(tmp_path):
    game = write_game(tmp_path, {"data/scenario/a.ks": b"japanese"})
    (game / "resources/app.asar.tsumugi-orig").write_bytes(b"an older version")
    assert open_game(game).read("data/scenario/a.ks") == b"japanese"

def test_our_patch_is_never_read(tmp_path):
    game = write_game(tmp_path, {"data/scenario/a.ks": b"japanese"})
    patched(game, (game / "resources/app.asar").read_bytes())
    assert open_game(game).read("data/scenario/a.ks") == b"japanese"

@pytest.mark.parametrize("backup", [None, b"something else"])
def test_our_patch_without_its_original_stops_the_import(tmp_path, backup):
    game = write_game(tmp_path, {"data/scenario/a.ks": b"japanese"})
    patched(game, backup)
    with pytest.raises(ImportFailed, match="app.asar.tsumugi-orig is missing or is not the original"):
        open_game(game)
```

  Add one case where the marker is not valid JSON or has no `original_sha256`: the same `ImportFailed`.
- [x] **Step 2:** `.venv/bin/python -m pytest tests/engines/tyranoscript` → FAIL (no module).
- [x] **Step 3: Implement.** Every size and offset from the table is checked against the file's size before it is used.
  `is_game_folder` needs `data/scenario/first.ks` and any entry under `tyrano/plugins/kag/`. The full reason in the last
  test is `this archive is a Tsumugi patch, and app.asar.tsumugi-orig is missing or is not the original; put the game's own
  app.asar back first`, with `relative_path` `ARCHIVE`. An `AsarError` or `OSError` becomes an `ImportFailed` too.
- [x] **Step 4:** the same command → PASS.
- [x] **Step 5: Commit** `feat: read a TyranoScript game's archive`.

---

### Task 2: The script

**Files:**
- Create: `backend/app/engines/tyranoscript/script.py`
- Test: `backend/tests/engines/tyranoscript/test_script.py`

**Interfaces:**
- Consumes: `decode_script`, `NotText` from `app/engines/kirikiri/ks_parser.py`.
- Produces:
  - `ScriptError(ValueError)`; `decode(data: bytes) -> tuple[str, str]`: the text without its byte order mark, and
    `"utf-8"`, `"utf-8-sig"` or `"utf-16"`.
  - `Token` (frozen): `kind: Literal["text", "tag", "name", "label", "code"]`, `value: str`, `start: int`, `end: int`
    (where the token stands in the decoded text, brackets, `#` or `@` included; Part 2 writes at these places).
    `value` is the text; the inside of a tag; the name on a `#` line without its `:face`; the label. `code` is text inside
    `[iscript]`.
  - `Attr` (frozen): `value: str`, `start: int`, `end: int` (the value without quotes, in the decoded text).
  - `read_tokens(text: str) -> list[Token]`; `tag_name(token: Token) -> str`; `tag_attrs(token: Token) -> dict[str, Attr]`.
  - `read_macros(tokens: Iterable[Token]) -> dict[str, frozenset[str]]`: each macro's name to the names of the tags in it.
  - `Message` (frozen): `kind: Literal["message", "choice"]`, `name: str` (as on the `#` line, `""` for nobody and for a
    choice), `raw: str`, `pieces: tuple[str, ...]` (the texts and `[tag]`s that make up `raw`), `font_size: int | None`,
    `line: int` (from 0), `first: int`, `last: int` (token numbers).
  - `read_messages(tokens: Sequence[Token], macros: Mapping[str, frozenset[str]]) -> list[Message]`.

- [x] **Step 1: Write the failing tests.**

```python
def kinds(text): return [(t.kind, t.value) for t in read_tokens(text)]
def raws(text, macros=None): return [(m.kind, m.name, m.raw) for m in read_messages(read_tokens(text), macros or {})]

@pytest.mark.parametrize("line, expected", [
    ("; comment", []), ("", []), ("　", []),
    ("#zi", [("name", "zi")]), ("#zi:angry", [("name", "zi")]), ("#", [("name", "")]), ("# zi ", [("name", "zi")]),
    ("*start|タイトル", [("label", "start")]),
    ("@wait time=10", [("tag", "wait time=10")]),
    ("　あ[r]い ", [("text", "あ"), ("tag", "r"), ("text", "い")]),
    ("_#あ", [("text", "#あ")]), ("__あ", [("text", "_あ")]), ("// あ", [("text", "// あ")]),
    ('[eval exp="f.a[0]"]あ', [("tag", 'eval exp="f.a[0]"'), ("text", "あ")]),
    ("あ[r", [("text", "あ")]),                                   # the engine drops a tag that is never closed
    ("い[[x]]う", [("text", "い"), ("tag", "[x]"), ("text", "う")]),
    ("い[[x]う[l]", [("text", "い")]),                            # brackets count, so this one is never closed either
])
def test_each_kind_of_line(line, expected):
    assert kinds(line) == expected

def test_comments_and_code_are_not_text():
    text = "/*\nあ\n*/ い\n*/\nう\n[iscript]\nf.a = 'え[0]'\n[endscript]\nお"
    assert kinds(text) == [("text", "う"), ("tag", "iscript"), ("code", "f.a = 'え[0]'"), ("tag", "endscript"), ("text", "お")]

def test_tokens_say_where_they_stand():
    text = "#zi\r\n\tあ[r]い\r\n@wait time=1\r\n"
    assert [text[t.start:t.end] for t in read_tokens(text)] == ["#zi", "あ", "[r]", "い", "@wait time=1"]

@pytest.mark.parametrize("tag, expected", [
    ('[chara_new name="akane" jname="あかね"]', {"name": "akane", "jname": "あかね"}),
    ("[chara_new  name = akane  jname='あ か' ]", {"name": "akane", "jname": "あ か"}),
    ('[x a="" b=1]', {"a": "", "b": "1"}), ("[l]", {}),
])
def test_attributes(tag, expected):  # "あ か" on purpose: the value as written, though the engine drops the space
    token, = read_tokens(tag)
    attrs = tag_attrs(token)
    assert {key: attr.value for key, attr in attrs.items()} == expected
    assert all(tag[attr.start:attr.end] == attr.value for attr in attrs.values())

def test_a_message_runs_to_the_click():
    assert raws("#zi\nあ[r]\nい\n[l][cm]\nう[p]\n#\nえ[l]お[s]") == [
        ("message", "zi", "あ[r]い"), ("message", "zi", "う"), ("message", "", "え"), ("message", "", "お")]

def test_tags_around_a_message_are_not_part_of_it():
    assert raws("[font size=30]あ[emb exp=\"f.n\"]い[r][wait time=1][l]") == [("message", "", 'あ[emb exp="f.n"]い')]
    assert raws("[quake][ruby text=\"かん\"]漢字[l]") == [("message", "", '[ruby text="かん"]漢字')]
    assert raws("あ\n@wait time=1\nい[l]") == [("message", "", "あ[wait time=1]い")]

def test_a_macro_that_waits_ends_a_message():
    macros = read_macros(read_tokens('[macro name="lr"][l][r][endmacro][macro name="both"][lr][cm][endmacro][macro name="red"][font color=red][endmacro]'))
    assert macros == {"lr": {"l", "r"}, "both": {"l", "r", "lr", "cm"}, "red": {"font"}}
    assert [raw for _, _, raw in raws("あ[lr]い[both]う[red]え[l]", macros)] == ["あ", "い", "う[red]え"]

def test_choices():
    text = '#zi\nどれ？[l]\n[glink text="はい" target="*a"][glink target=*b text=いいえ][s]\n[link target=*c]【１】うん[endlink][r]\n[glink text=""]'
    assert raws(text) == [("message", "zi", "どれ？"), ("choice", "", "はい"), ("choice", "", "いいえ"), ("choice", "", "【１】うん")]

def test_text_in_macros_and_html_is_not_a_message():
    assert raws('[macro name="a"]あ[l][endmacro][html]い[endhtml]う[l]') == [("message", "", "う")]

def test_the_font_size_lasts_until_the_box_is_cleared():
    text = "[font size=30]あ[l]い[cm]う[font size=\"45\" bold=true]え[l][resetfont]お[font color=red]か[l]"
    assert [(m.raw, m.font_size) for m in read_messages(read_tokens(text), {})] == [
        ("あ", 30), ("い", 30), ('う[font size="45" bold=true]え', None), ("お[font color=red]か", None)]

@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16"])
def test_the_encodings_the_game_reads(encoding):
    data = b"\xff\xfe" + "あ\r\n".encode("utf-16-le") if encoding == "utf-16" else "あ\r\n".encode(encoding)
    assert decode(data) == ("あ\r\n", encoding)

@pytest.mark.parametrize("data", ["あいう".encode("cp932"), b"\x00\x01\x02"])
def test_other_encodings_are_refused(data):
    with pytest.raises(ScriptError, match="neither UTF-8 nor UTF-16"):
        decode(data)
```

- [x] **Step 2:** `.venv/bin/python -m pytest tests/engines/tyranoscript/test_script.py` → FAIL.
- [x] **Step 3: Implement** with these rules:
  - Lines split at `\n` only. Each is trimmed as JavaScript's `\s` plus U+FEFF and U+00A0 do, so U+3000 goes too.
  - Order of the checks on a trimmed line, as in the engine: a line holding `endscript` ends `[iscript]`; inside a
    comment, a line that is exactly `*/` ends it; a line that is exactly `/*` starts one; then the table in the spec.
  - Brackets nest by counting `[` and `]`, quotes do not matter (the test game's version). Inside `[iscript]` brackets are
    plain code.
  - A message ends at a tag named, or a macro holding, `l p cm er ct s jump call return`, at a label, at a `#` line, at
    `glink`, `link`, `endlink`, `button`, and at the edges of `[iscript]`, `[html]` and `[macro]`.
  - A message is kept only if its text pieces hold something besides whitespace.
  - The font size is the last `[font size=<digits>]`; `cm er ct resetfont`, or a macro holding one, clears it. A message
    has the size in force at its first text.
  - `read_macros` puts the content of a macro used inside another into both. A macro that contains itself must not loop.
- [x] **Step 4:** the same command → PASS.
- [x] **Step 5: Commit** `feat: read TyranoScript scripts`.

---

### Task 3: Detection, speakers, the box and the import

**Files:**
- Create: `backend/app/engines/tyranoscript/layout.py`, `adapter.py`
- Modify: `backend/app/engines/__init__.py:1-20`, `local.env.example`, `tools/README.md:31`
- Test: `backend/tests/engines/tyranoscript/test_layout.py`, `test_adapter.py`, `test_real_game.py`;
  `backend/tests/test_patching.py`

**Interfaces:**
- Consumes: everything Tasks 1 and 2 produce; `EventLog`, `ImportCancelled` from `import_log.py`; `_stage_script` from
  `hibiki/adapter.py`; `tokenize`, `ParserConfig`, `ParseError` from `ks_parser.py`.
- Produces, in `layout.py`: `Box(NamedTuple)` with `chars: int`, `rows: int`, `font_size: int`;
  `read_box(scripts: Iterable[Sequence[Token]], config: str) -> Box | None`, `config` being the text of
  `data/system/Config.tjs`.
- Produces, in `adapter.py`: `TyranoScriptAdapter(EngineAdapter)`, `META_FILE = "tyranoscript-import.json"`, `NOT_BUILT`,
  `NOTHING_TO_EXTRACT`. `source/` holds each staged script byte for byte under its project name, and `META_FILE`:
  `{"size": int, "sha256": str, "font_size": int | None, "scripts": {"<project name>": "<path in the archive>"}}`.
- Produces, in `test_adapter.py`: `make_game(folder: Path, change: Mapping[str, bytes | None] = {}) -> Path`, used by
  Task 4. Its files, with lines joined by `\n`:

```python
CONFIG = ";defaultFontSize=24 // size\n;defaultLineSpacing=8\n".encode()
CHARAS = '[chara_new name="zi" jname="ジク"]\n[chara_new name="t" jname="  "]\n'
FILES = {
    "data/system/Config.tjs": CONFIG,
    "data/scenario/title.ks": (CHARAS + '[position layer="message0" left=20 top=500 width=1240 height=200]\n'
                               '[position layer=message0 margint="45" marginl="50" marginr="70" marginb="60"]\n').encode(),
    "data/scenario/a.ks": b"\xff\xfe" + '#zi\r\n「やあ」[r]　ねえ\r\n[l][cm]\r\n#t\r\n朝だ。\r\n[l][cm]\r\n'.encode("utf-16-le"),
    "data/scenario/sub/a.ks": '#ジク\nどれ？[l]\n[glink text="はい" target=*x][s]\n#村人\n……[l]\n'.encode(),
    "data/scenario/menu.ks": b"stray\n[s]\n",
}
```

- [x] **Step 1: Write the failing tests.**

```python
# test_layout.py: tokens from read_tokens, config text as in CONFIG
def test_the_box_comes_from_the_games_own_settings(): ...   # the two [position] tags above → Box(90, 3, 24)
def test_only_the_message_layer_counts(): ...               # a [position layer="message1" width=100 height=50 …] first → the same Box
@pytest.mark.parametrize(...)                               # → None
def test_a_box_that_cannot_be_read(): ...
    # no [position]; width="abc"; margins wider than the box; config without defaultFontSize; defaultFontSize=0

# test_adapter.py
def test_the_import(tmp_path): ...
    # files, sorted by name: "a.ks" [("dialogue","ジク","「やあ」[r]　ねえ"), ("narration",None,"朝だ。")],
    #   "sub_a.ks" [("dialogue","ジク","どれ？"), ("choice",None,"はい"), ("dialogue","村人","……")]
    # menu.ks and title.ks are no files; unreadable == []; needs_unencrypted_dll is False
    # source.new holds a.ks, sub_a.ks and title.ks byte for byte and META_FILE; its "scripts" maps
    #   "sub_a.ks" to "data/scenario/sub/a.ks"; sha256 and size are those of the archive
    #   that was read; font_size 24
    # events: first "reading resources/app.asar"; one info event ending "村人" (names with no [chara_new]);
    #   last "imported 2 script(s), 5 line(s)" with decision True

def test_two_scripts_that_would_share_a_name(tmp_path): ...
    # plus "data/scenario/SUB_A.ks" holding "い[l]" → names "SUB_A.ks" and "sub_a_2.ks", both with their own lines

def test_the_scripts_own_declaration_of_a_name_wins(tmp_path): ...
    # plus "data/scenario/z.ks" holding '[chara_new name="zi" jname="ジク改"]\n#zi\nう[l]' → its speaker is "ジク改",
    # and the "#zi" line of a.ks, which declares nothing, keeps "ジク" from title.ks

def test_one_bad_script_does_not_stop_the_rest(tmp_path): ...
    # "data/scenario/b.ks" in cp932 → unreadable == ["b.ks"], a guard event names it, the other files are imported

def test_a_line_the_tag_code_would_misread_is_left_out(tmp_path): ...
    # a.ks "_;あ[l]い[[x]]う[l]え[l]" → one message "え" with ordinal 2; a guard event names "a.ks line 1" twice

def test_text_that_is_not_imported_is_counted(tmp_path): ...
    # [ptext text="題名"], [mtext text="章"] and a macro holding "あ" → an info event starting "3 piece(s) of Japanese"

def test_a_reimport_gives_the_same_hashes_and_a_change_does_not(tmp_path): ...
    # the hash changes with the text and with the "#" line, and not with the jname

def test_a_game_without_a_box_says_so(tmp_path): ...
    # no [position]: starting_values == {}, a guard event
    # "the game does not say how big its text box is; check Settings > Text box", META_FILE font_size None

def test_starting_values(tmp_path): ...
    # {"chars_per_line": 90, "lines_per_box": 3, "parser_config": {"bgi_default_font_size": 24}};
    # an archive that cannot be read → {}

@pytest.mark.parametrize("change, reason", [
    ({name: None for name in ("data/scenario/a.ks", "data/scenario/sub/a.ks")}, "no script with any Japanese text found"),
    (…the patched folder of test_game_files.py without its backup…, "is a Tsumugi patch"),
])
def test_an_import_that_cannot_work_says_why(tmp_path, change, reason): ...
    # ImportFailed with that text, e.events ends with one "failed" event, source.new is gone and source/ is untouched

def test_a_macro_defined_in_another_script_ends_a_message(tmp_path): ...
    # title.ks also defines [macro name="lr"][l][r][endmacro]; a.ks "あ[lr]い[lr]" → two messages, "あ" and "い"

def test_text_the_engine_runs_as_code_is_left_out(tmp_path): ...
    # a.ks '&f.x[l]あ[r]%y[l][glink text="&f.あ"]い[l]' → one message "い" with ordinal 3; a guard event names three lines

def test_stop_leaves_nothing(tmp_path): ...       # cancelled=lambda: True → ImportCancelled, no source.new
def test_detection(tmp_path): ...                 # detect(settings, make_game(...)) is a TyranoScriptAdapter
def test_part_one_does_not_build(tmp_path): ...
    # export_scripts, build_patch and install_patch raise RuntimeError(NOT_BUILT); uninstall_patch returns None, because
    # the Uninstall route calls it with nothing recorded and does not catch a RuntimeError
```

  In `test_patching.py`, add `TyranoScriptAdapter` wherever the adapters are listed by `writes_cp932`, `plain_text`,
  `wraps_text` or `reads_speaker_names`.
- [x] **Step 2:** `.venv/bin/python -m pytest tests/engines/tyranoscript tests/test_patching.py` → FAIL.
- [x] **Step 3: Implement.**
  - Scripts are the `.ks` entries under `data/scenario/`, any letter case of the suffix, in name order. The project name is
    the path below that folder with `_` for `/`; a name already taken in any letter case gets `_2`, `_3`.
  - A script becomes a file only if one of its messages or choices holds kana or kanji. A script is staged if it becomes a
    file or holds a `[chara_new]` with a `jname`.
  - Speaker: the `#` text's `jname` from this script's `[chara_new]`, else from the first script by name that declares it,
    else the `#` text itself. Blank means None. The names logged are those that are neither an id nor any `jname`.
  - `source_raw` is `Message.raw`. `source_hash` is the sha256 of `name + "\0" + raw` in UTF-8, `name` being the `#`
    text; `source_sha256` is the whole script's.
  - Macros are global to the game and often stand in a file of their own: read the tokens of every script first, call
    `read_macros` once over all of them, then `read_messages` for each script.
  - Left out: a text piece or a choice starts with `&` or `%`, `[raw[t.start:t.end] for t in tokenize(raw, ParserConfig())]` differs from `Message.pieces`, or `tokenize`
    raises `ParseError`. The ordinal counts left-out lines. The log names `<file> line <n>`, at most 20, as NScripter2's
    `_report` does.
  - `font_size` is `Message.font_size`; for a choice, None.
  - `read_box` takes the first `width` and `height`, and the first of each margin (0 when absent), from `[position]` tags
    whose layer is `message0`, which is also the layer of a tag that names none. `Config.tjs` settings stand on lines that start with `;`, end at `//`, and may hold `"`. A box
    outside 10 to 200 characters or 1 to 20 rows, or a font size outside 8 to 200, is None.
  - `starting_values` reads the scripts itself and never raises. A script it cannot decode is skipped.
  - Poll `cancelled` at the start, before each script and before the record is written. The whole archive is hashed once.
  - `nothing_to_extract` is `Dump by playing and Let an agent extract are Kirikiri's; a TyranoScript game's scripts are read
    directly from its app.asar`.
- [x] **Step 4:** the same command, then `.venv/bin/python -m pytest tests/engines` → PASS.
- [x] **Step 5: Commit** `feat: detect and import TyranoScript games`.
- [x] **Step 6: Write the real-game test,** once per folder in `TYRANOSCRIPT_REAL_GAME` (split by `;`), skipped when
  unset, with writes only in `tmp_path`: `detect` gives `TyranoScriptAdapter`; `unreadable == []` and no left-out line; for
  every source text, `tags.mask(source, ParserConfig()).view` holds the same characters as the source without its tags and
  without the U+3000 after an `[r]`; the listing of the game folder with sizes and modification times is the same after. It
  prints scripts, dialogue, narration, choices, lines with a font size, and the box. Add the variable to
  `local.env.example` and `tools/README.md` beside `NSCRIPTER2_REAL_GAME`.
- [x] **Step 7: Run it on the owner's Mac.** `/Users/spica/code/oss/game-translator/.superpowers/tyrano-probe/src/` holds
  the game's real text files (git-ignored; never copy them into the repo). Pack that folder with `make_asar` into
  `.superpowers/tyrano-probe/games/dc01/resources/app.asar`, leaving out `_asar_header.json`, and point the variable at
  `…/games/dc01`. Expected, exactly: 33 scripts, 1,278 dialogue, 1,347 narration, 0 choices, 140 lines with a font size (77
  at 30, 49 at 45, 14 at 60), box 90 x 3 at 24.
- [x] **Step 8: Commit** `test: check TyranoScript import against a real game`.

---

### Task 4: The import job and the starting box

**Files:**
- Modify: `backend/app/api/projects.py:25,386,459,558-560`, `backend/app/api/extract.py:101-104`,
  `backend/app/stream_import.py:1-2`
- Test: `backend/tests/api/test_tyranoscript_import_api.py`, `backend/tests/api/test_import_font_size_recheck.py`

**Interfaces:**
- Consumes: `TyranoScriptAdapter` from `app.engines`; `make_game` from Task 3's `test_adapter.py`.

- [x] **Step 1: Write the failing tests,** after `test_nscripter2_import_api.py`, with its `create`, `import_once` and
  stubbed thread:

```python
def test_a_new_project_starts_with_the_games_own_box(...): ...        # (90, 3, {"bgi_default_font_size": 24})
def test_a_game_whose_box_is_unknown_still_makes_a_project(...): ...  # no [position] → the column defaults and {}
def test_the_job_imports_the_lines_and_a_second_run_keeps_them(...): ...
    # done, new 5; a translated line; second run kept 5, new 0, orphaned 0, the translation still there
def test_a_reimport_while_a_patch_is_installed_reads_the_japanese(...): ...
    # app.asar replaced by an English archive with MARKER, the original beside it as app.asar.tsumugi-orig → kept 5,
    # and META_FILE in source/ holds the original's sha256 and size, not the patch's
def test_stop_keeps_the_lines_that_were_there(...): ...               # cancelled before the first script → status cancelled
def test_a_larger_line_gets_a_smaller_box(...): ...
    # a line behind [font size=48] has Line.font_size 48, and its preview (GET /lines) holds 45 characters and 1 row
def test_build_says_it_is_not_there_yet(...): ...
    # translate and accept one line, POST /patch/build → 424, "Build does not support TyranoScript games yet."
```

  In `test_import_font_size_recheck.py`, run the first test for `tyranoscript` as well as `bgi`: with
  `bgi_default_font_size` set, a translated line whose font size changed in a re-import is checked again.
- [x] **Step 2:** `.venv/bin/python -m pytest tests/api/test_tyranoscript_import_api.py tests/api/test_import_font_size_recheck.py`
  → FAIL.
- [x] **Step 3: Implement:** add the adapter to the `isinstance` tuple and the engine to the route's tuple, and name it in
  the two comments and the docstring. In `_apply`, `sized` asks for the engine `bgi` as well as the key; drop the engine,
  because QC goes by the key alone, and correct the comment above it. If the preview test expects other numbers, the source of truth is
  `wrap.box_for(90, 3, 24, 48)`.
- [x] **Step 4:** the same command, then `.venv/bin/python -m pytest tests/api -n auto` → PASS.
- [x] **Step 5: Commit** `feat: import TyranoScript games as a streamed job`.

---

### Task 5: The engine's name in the app

**Files:**
- Modify: `frontend/src/context.ts:10-24`, `frontend/src/components/projects/projectList.ts:26-36`,
  `frontend/src/components/projects/GetScriptsPanel.tsx:363-366`, `frontend/src/pages/settings/TextBoxPage.tsx:182-184`
- Test: `context.test.ts`, `projectList.test.ts`, `GetScriptsPanel.test.tsx`, `TextBoxPage.test.tsx`,
  `engineCopy.test.tsx`, `components/patch/failures.test.ts`

**Interfaces:**
- Consumes: `importsDirectly(engine: string): boolean`, which becomes true for `tyranoscript` too.

- [x] **Step 1: Write the failing tests,** beside each `nscripter2` case: `extractsByJob('tyranoscript')` and
  `importsDirectly('tyranoscript')` are true; `ENGINE_LABELS.tyranoscript` is `TyranoScript`; `GetScriptsPanel` shows the
  button `Import raw scripts` and exactly
  `Reads the game's app.asar directly and imports each .ks script, without running or changing the game.`; the Raw scripts
  folder help reads `Not used for TyranoScript: scripts are read directly from the game folder.`; the Text box page shows
  the two size fields, no third field and no Parser card, and saving a new width sends no `parser_config`, so the font size
  stays; a stale build links to `Import again`.
- [x] **Step 2:** `npx vitest run src/context.test.ts src/components/projects src/components/patch src/pages/settings` →
  FAIL on the new cases.
- [x] **Step 3: Implement.** With three engines and no Parser card, use a `Set` instead of a longer condition.
- [x] **Step 4:** the same command → PASS; `npm run build` and `npm run lint` → clean apart from the existing warnings.
- [x] **Step 5: Commit** `feat: name TyranoScript in the app`.

---

### Task 6: Docs and the full check

**Files:**
- Modify: `README.md:20-29`, `USAGE.md:19`, `docs/known-limits.md`
- Add: the spec and this plan

- [x] **Step 1: Docs.** README row: TyranoScript, `` `.ks` in `app.asar` ``, `import only so far`. `USAGE.md`: add the name
  to the Import raw scripts line. `known-limits.md` section "TyranoScript (import)":
  - Build and Install are not there yet.
  - Only games packed as `resources/app.asar` are recognised, not a loose `resources/app` folder, NW.js or a single exe.
  - Text in `[ptext]`, `[mtext]`, `[html]`, `[iscript]`, macros and images is not imported; the log counts the first two
    and macros.
  - A name written on a `#` line without a `[chara_new]` will stay Japanese in the name box.
  - The width of a row is an estimate (0.52 of the font size per letter).
  - A `]` inside a quoted value ends the tag, as in the test game's version. Newer versions of the engine allow it.
  - One game was tested.
- [x] **Step 2: Full checks,** started together: `.venv/bin/python -m pytest -n auto`, `npm test`, then `npm run build`,
  `npm run lint`, `npm run e2e`. Expected: only failures `main` has too; name each one.
- [x] **Step 3: The real archive on the Windows box,** with the branch in its own temp folder there, never in the owner's
  running checkout, and `GT_CONFIG_DIR` and `GT_WORKSPACE` in a temp folder. `E:\tl_project\tyrano-check\game` holds the
  test patch, so make `E:\tl_project\tyrano-check\orig\resources\app.asar` a hard link (`mklink /H`) to its
  `resources\app.asar.orig` and run Task 3's real-game test on `…\orig`. Expected: Task 3's counts, and how long the import
  takes with a 1 GB archive.
- [x] **Step 4: Commit** `docs: TyranoScript spec, import and its limits`.

## After the plan

A whole-branch review, then a field check, which needs the branch deployed: create a project on
`E:\tl_project\tyrano-check\orig` (it needs `DC01.exe` beside it for the exe field), check the box (90 x 3), run Import raw
scripts, compare the counts above, import again and see every line kept, and look at Settings > Text box and Game in Light
and Dark at 896 and 1440 px. A pipeline run is possible before Part 2: on `0102` and `0102_re` it should say it holds 87
lines. Merge, push and deploy only with the owner's OK. Before the merge, check that the untracked spec and plan in the main
checkout match the branch's copies or are older, and remove them, or git refuses the merge; from the branch's start on, edit
only the worktree's copies. At merge, update AGENTS.md, the master plan and `docs/handoff-detail.md`. Part 2 gets its own
plan.

## Changed while building

The task reviews and the Windows run changed these points of the plan:

- **Left-out lines:** the check also compares what kind each piece is, since the shared tag code returns a `;` line whole, as
  a comment. Text pieces that follow each other are joined first: a message over several lines has one piece per line, and
  the plan's rule would have left out every such message. A message with a single piece is text, however it reads, so
  `[glink text="[はい]"]` is left out and named.
- **Names of scripts:** they live in `names.py`, with the `[chara_new]` names. A script keeps the name the last import gave it.
- **Blank text** (only spaces) is neither the first nor the last text of a message, so a stray space cannot hide the font
  size behind it. A font size counts when it is 1 to 4 digits.
- **The archive:** a symlink entry does not stop it from opening, and a backup that is itself our patch is refused.
- **`Token`** has a last field, `line`.
- **A damaged file:** an attribute name is at most 64 characters, and the setting pattern cannot split a run of spaces in two
  ways, so neither regex takes quadratic time.
- **`[emb]` at the edge of a message** belongs to it, since it draws a value such as the player's name. So does a macro that
  holds an `emb` and no message ender. A message still needs a text piece that is not blank.
