# TyranoScript Part 2 (build, install, uninstall) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** A translated TyranoScript project can be built, installed and uninstalled from the Patch page, speaker names
included, and a save made before the install still loads at the right place.

**Architecture:** `english.py` turns a stored translation into pieces of script text. `build.py` puts those pieces in the
place of the Japanese tokens Part 1's reader found, changes the names, and reads every script again before anything is
written. Install writes a second `app.asar` (new table, the original's bytes, the changed scripts at the end), reads it
back, and swaps it in with two renames.

**Tech Stack:** Python 3.12 (FastAPI, SQLAlchemy), pytest. No frontend change.

**Spec:** `docs/superpowers/specs/2026-12-25-tyranoscript-engine-design.md` (Part 2)

**Branch:** `feat/tyranoscript-build` from `main`, in the worktree `.claude/worktrees/tyranoscript-build`. This plan stays
uncommitted until the part's one docs commit (Task 6).

**Checked before writing:** a prototype of Tasks 1 to 3 wrote awkward random English into all 2,625 lines of 魔蟲ノ檻, and
into a made-up script for what that game lacks (choices, macros, a message over two lines). The game's own
`kag.parser.js` then read every script of the game with the same number of tags, the same line numbers and no other tag
changed, and the made-up one with only the differences meant. The test code below passes on it, through the real import. It got two things wrong at first: a line of only `/*` opens a comment, and a shown
name used by two ids went to the wrong one. It is in `.superpowers/tyrano-probe/part2/` of the main checkout
(git-ignored): a reference, not code to copy in.

## Changes to the spec

1. **The import keeps every script it can read, not only those with lines or names.** Macros decide where a message
   ends, and all 11 of the test game's macros are in scripts the import does not keep today, so Build could not find the
   same messages. A project imported before this change still builds when its messages come out the same, as the owner's
   does; any other says "Import again".
2. **`build/scripts/` holds the scripts under their project names** (`sub_a.ks`), and Install looks up the path in the
   record. The paths come from the game's table, where `..` or a `:` could reach another folder.
3. **The new archive is written as `app.asar.tsumugi-new`,** not `app.asar.new`, so a leftover is surely ours to delete.
4. **An English name that is also another character's id gets an invisible U+200B at its end.** The engine looks a `#`
   name up among shown names before ids, so `#Orc` would otherwise become whoever is now called "Orc".
5. **A message that starts with `/` gets the `_` too.**
6. **"This project's patch" also means its files lie where our own Install put them.** The game applies a maker's
   `.tpatch` by packing the archive again, and our `tsumugi.json` stays in it. Going by that file alone, as the spec
   does, the next Install would silently drop the maker's update. It is refused instead. Comparing with the recorded
   hash would not do: an Install that was cut off leaves a patch whose hash nobody recorded.

## Global Constraints

- No new dependency and no bundled tool. No game file or script text goes into the repo; tests use the made-up games in
  `backend/tests/engines/tyranoscript/helpers.py`.
- Never add or remove a physical line or a `#` line. A script nothing changes in stays out of the patch.
- A message never ends up with fewer tags and pieces of text than the Japanese one: `[eval exp="0"]` fills the gap.
- The game must always have its own archive or a complete patched one. A backup is never written over.
- Other engines keep their export and their build digest, byte for byte.
- The Build route answers `ValueError` with 409, `RuntimeError` with 424, `StaleExport` with 409 and its file, and the
  exact text `nothing to export` with `nothing_to_export`. `_host_action` answers `InstallConflict` with 409 and does not
  catch `ImportFailed` or `RuntimeError`. The Patch page shows the first line of a message as the title and folds the
  rest.
- `AsarError` and `ScriptError` are `ValueError`s. A regular expression over script text must stay linear on 1 MB of
  junk. Give long parametrized values an id: Windows refuses a test id that is too long.
- Run backend tests from `backend/` with `.venv/bin/python -m pytest`. Nine Siglus tests fail on `main` too (four
  `...differently_spelled_record`, five that need `siglus-ssu`).
- Run `/verify` right before every commit that holds code; not before a commit of only docs or tests.
- Commit messages `<type>: <description>`, no trailer. Never commit `tools/VNTextPatch/names.xml`.

## Review Focus

- A translation that starts with a mimetic in asterisks (`*thud*`): the style guide asks for those, and both the engine
  and the shared tag code read a `*` at a line's start as a label. The text must reach the game whole (Tasks 1 and 2).
- The game is running during Install or Uninstall: the message says to close it, and the folder is as it was (Task 5).
- An Install that ran out of disk space or was cut off left a 1 GB file: the next Install deletes it before it measures
  the free space (Task 5).
- Two ids share one Japanese name, and the English name is spelled like one of the ids (`Akane` and `Akane2`): each
  line keeps its own speaker (Task 3).
- The game was updated between the import and Install, by a `.tpatch` on top of our patch too, or a second project's
  patch is in place: refused, and nothing changes (Task 5).

## File map

| File | Holds |
|---|---|
| `backend/app/engines/tyranoscript/english.py` (new) | a translation, a choice and a name as script text |
| `backend/app/engines/tyranoscript/build.py` (new) | the changed scripts, read back, in memory |
| `backend/app/engines/tyranoscript/install.py` (new) | install, repair, uninstall |
| `backend/app/engines/tyranoscript/asar.py` | plus `rewrite` |
| `backend/app/engines/tyranoscript/script.py`, `names.py`, `game_files.py` | `Message.source_hash`; `shared_names`; `META_FILE`, `read_marker` |
| `backend/app/engines/tyranoscript/adapter.py` | every script staged; the adapter's calls |
| `backend/app/patching.py` | choices handed over as stored; the import record in the digest |

---

### Task 1: A translation as script text

**Files:**
- Create: `backend/app/engines/tyranoscript/english.py`
- Modify: `backend/app/patching.py` (`collect_exports`)
- Test: `backend/tests/engines/tyranoscript/test_english.py`, `backend/tests/test_patching.py`

**Interfaces:**
- Produces, the first two taking the stored translation, where a literal `[` is `[[` and a tag stands as `[tag …]`:
  - `Piece = tuple[Literal["text", "tag"], str]`; a tag's value is without its brackets, as in `Token.value`
  - `message(stored: str) -> tuple[Piece, ...]`, empty when there is no text to write
  - `choice(stored: str) -> str`: a `[glink]` value, `""` when blank
  - `name(english: str) -> str`: a `jname` value; plain text, not escaped
- `collect_exports` gives a TyranoScript choice's body as stored, `[[` included.

- [x] **Step 1: Write the failing tests** in `test_english.py`

```python
NB = "\u00a0"


@pytest.mark.parametrize(("stored", "pieces"), [
    ("*thud* It's [[one] & two", [("text", "*thud* It's ［one］ & two")]),
    ('A [emb exp="f.a[0]"], B', [("text", "A "), ("tag", 'emb exp="f.a[0]"'), ("text", ", B")]),
    ("C:\\d <b>", [("text", "C:＼d ＜b>")]),
    ("&amp; &lt R&D &copy", [("text", "＆amp; ＆lt R&D ＆copy")]),  # a browser reads some without the `;`
    ("50% & up", [("text", "50% & up")]),
    ("%50", [("text", "％50")]),
    ("& so", [("text", "＆ so")]),
    ("[l]%50[l]& so", [("tag", "l"), ("text", "％50"), ("tag", "l"), ("text", "＆ so")]),
    ("; no\r\nbreak\t// x ", [("text", "; no break // x")]),
    ("「あ」 é ♥", [("text", "「あ」 é ♥")]),
    (" \u3000\n", []),
    ("[l]", []),
])
def test_a_message(stored, pieces):
    assert message(stored) == tuple(pieces)


@pytest.mark.parametrize(("stored", "expected"), [
    ('He said "go", #2 [[x]', "He&Tab;said&Tab;”go”,&Tab;＃2&Tab;［x］"),
    ("don't = <i>&amp;", "don't&Tab;=&Tab;＜i>＆amp;"),
    ("%5", "％5"), ("&5", "＆5"), (" Yes\nno ", "Yes&Tab;no"), ("\u3000", ""),
])
def test_a_choice(stored, expected):
    assert choice(stored) == expected


@pytest.mark.parametrize(("english", "expected"), [
    ("Young Knight", f"Young{NB}Knight"), ('Al "A" [#2]', f"Al{NB}”A”{NB}［＃2］"),
    ("O'Neil & Co", f"O'Neil{NB}&{NB}Co"), ("%Bug", "％Bug"), (" ", ""),
])
def test_a_name(english, expected):
    assert name(english) == expected
```

- [x] **Step 2: Write the failing test** in `test_patching.py`, after `test_collect_exports_makes_nscripter2_script_text`
  and with the same setup: `project.engine = "tyranoscript"`, the adapter `TyranoScriptAdapter`, one line `a.ks`. For
  `line_type` `dialogue` and `choice` alike, the translation `[[note] go [wait time=1]on` comes out as the body unchanged.

- [x] **Step 3: Run them and see them fail**

Run: `.venv/bin/python -m pytest tests/engines/tyranoscript/test_english.py tests/test_patching.py -q`
Expected: no module `english`; the choice's body is `[note] go …`.

- [x] **Step 4: Implement**
  - Split the stored text with the shared `tokenize(body, ParserConfig(), at_line_start=False)`. Without that argument
    `*thud*` is read as a label and disappears. Line breaks and tabs become one space first; trim with `script._SPACE`.
  - In every text piece: `[ ] \ <` become `［ ］ ＼ ＜`; an `&` becomes `＆` where `html.unescape` changes the stretch from
    it to the next `&`; then a leading `&` or `%` becomes `＆` or `％`.
  - `choice` undoes `[[` first. `choice` and `name` also turn `"` into `”` and `#` into `＃`; spaces last, as `&Tab;` or
    U+00A0.
  - In `collect_exports`, a sidecar choice is `attr` only when `plain or adapter.wraps_text()`. TyranoScript is the one
    engine with neither: a `[link]` choice may hold tags, and once `[[` is undone a literal `[note]` looks like one.

- [x] **Step 5: Run the tests and see them pass** (the command of Step 3)

- [x] **Step 6: Commit** (`feat: TyranoScript text rules for English`)

---

### Task 2: Write messages and choices back

**Files:**
- Create: `backend/app/engines/tyranoscript/build.py`
- Modify: `script.py` (`Message.source_hash`), `game_files.py` (`META_FILE` moves here from `adapter.py`), `adapter.py`
  (every script staged; `_message` uses `source_hash`)
- Test: `backend/tests/engines/tyranoscript/test_build.py` (new), `test_adapter.py`

**Interfaces:**
- Consumes: `message`, `choice`, `Piece` from Task 1; `decode`, `read_tokens`, `read_macros`, `read_messages`.
- Produces: `patch_files(source: Path, messages: Mapping[str, Sequence[ExportMessage]]) -> dict[str, bytes]`: the changed
  scripts by project name, or `{}` when no line changes. Task 3 adds a third parameter, `names`.
  `Message.source_hash -> str`, a property: today's sha256 of `name\0raw`, moved from `adapter._message`.

- [x] **Step 1: Change the import's tests** in `test_adapter.py`: `test_the_import` stages and records `first.ks` and
  `menu.ks` too, byte for byte, and still has two files and five lines. An unreadable script is in neither.

- [x] **Step 2: Write the failing tests** in `test_build.py`

`write(tmp_path, scripts, english)` is a helper: import a made-up game of only these scripts (`make_game` with None for
each default one, `run`, `promote_source`), turn `english`, `{(script, ordinal): stored text}`, into `ExportMessage`s with
the imported hashes, call `patch_files` and return `{name: decoded text}`.

```python
PAD = '[eval exp="0"]'


@pytest.mark.parametrize(("before", "english", "after"), [
    ("あ[l]\n", ["Hi"], "Hi[l]\n"),
    ("#zi\n「あ」[r]\u3000い\n[l][cm]\n", ["Hi there"], f"#zi\nHi there{PAD}{PAD}\n[l][cm]\n"),
    ("\u3000あ\n; 注\n\u3000い[l]\n", ["Hi"], f"\u3000Hi{PAD}\n; 注\n\u3000[l]\n"),
    ("あ[l]\nい[l]\n", ["*thud*", "[[a]"], "_*thud*[l]\n［a］[l]\n"),
    ("_#あ[l]\n[font size=30]い[l]\n", ["#1", "@2"], "_#1[l]\n[font size=30]@2[l]\n"),
    ('あ[emb exp="f.a[0]"]い[wait time=1]う[l]\n', ['A [wait time=1]B[emb exp="f.a[0]"]'],
     f'A [wait time=1]B[emb exp="f.a[0]"]{PAD}[l]\n'),
    ('@emb exp="f.n"\nです[l]\n', ['*It* is [emb exp="f.n"]'], '_*It* is [emb exp="f.n"]\n[l]\n'),
    ('[ruby text="か"]漢字[l]\n漢[ruby text="じ"]字[l]\n', ["Kanji", "Kanji"], f"Kanji{PAD}[l]\nKanji{PAD}{PAD}[l]\n"),
    ('[emb exp="f.n"]は[l]\n', ['Hey, [emb exp="f.n"]!'], 'Hey, [emb exp="f.n"]![l]\n'),
    ("[link target=*a]はい[r]そう[endlink]\n[link target=*b]いや[endlink][s]\n", ["[[Yes]", "No"],
     f"[link target=*a]［Yes］{PAD}{PAD}[endlink]\n[link target=*b]No[endlink][s]\n"),
    ("[glink text=はい x=1][glink x=1 text='いや'][glink text=\"多分\"]\n@glink text=\"また\" x=1\n",
     ["a b", "don't", "=", "&"],
     "[glink text=\"a&Tab;b\" x=1][glink x=1 text=\"don't\"][glink text=\"=\"]\n@glink text=\"＆\" x=1\n"),
    ("あ[l]\nい[l]\n", [" ", "B"], "あ[l]\nB[l]\n"),
])
def test_lines_are_written_where_they_were(tmp_path, before, english, after):
    lines = {("a.ks", n): text for n, text in enumerate(english)}
    assert write(tmp_path, {"a.ks": before}, lines) == {"a.ks": after}


@pytest.mark.parametrize("sign", ";#*@_/")
def test_a_sign_at_the_start_of_a_line_is_protected(tmp_path, sign):
    assert write(tmp_path, {"a.ks": "あ[l]\n"}, {("a.ks", 0): sign}) == {"a.ks": f"_{sign}[l]\n"}


def test_a_macro_of_another_script_ends_a_message(tmp_path):
    scripts = {"a.ks": "あ[click]い[l]\n", "m.ks": "[macro name=click]\n[l][cm]\n[endmacro]\n"}
    assert write(tmp_path, scripts, {("a.ks", 1): "B"}) == {"a.ks": "あ[click]B[l]\n"}
```

  Then, each its own test:
  - UTF-8 without and with a byte order mark, and UTF-16, each with CRLF: only the bytes of the changed text differ.
  - No line, or only blank ones: `{}`. A script with no changed line is not in the result.
  - A wrong hash, an ordinal past the end and an unknown script each raise `StaleExport` with the script's name.
  - A missing record, one that is not JSON and one without `scripts` raise `RuntimeError` with
    `the import record is missing; import the game again`.
  - With `english.message` replaced by one that returns `(("text", "a[b"),)`, `RuntimeError` with
    `a.ks: the written script does not read back`.

- [x] **Step 3: Run them and see them fail**

Run: `.venv/bin/python -m pytest tests/engines/tyranoscript -q`

- [x] **Step 4: Implement**
  - `_script_files` hands back every script for staging, and the record lists them all. Its other results do not change.
  - One function does every edit: `_rewrite(text, edits, script) -> str`, where `edits` maps a token's number to its new
    source and the tokens that source must read back as. It splices, reads the new text with `read_tokens`, and raises
    unless kind, value and physical line of every token are the ones meant.
  - A message puts its pieces and its fill at its first token and empties its other tokens, so line breaks, comments and
    the tags after it stay. A message holds as many tokens as `last - first + 1`.
  - The `_` goes in front when the first piece is text that starts with one of `;#*@_/` and only blanks stand before the
    token on its line. A `_` that is already there counts as something, so none is added.
  - A `[glink]` value is always written in double quotes, in place of whatever quotes it had. A `[glink]` choice is the
    message whose first token is a `glink` tag; a `[link]` choice is written like a message.

- [x] **Step 5: Run the tests and see them pass** (Step 3's command, then `tests/api/test_tyranoscript_import_api.py`)

- [x] **Step 6: Commit** (`feat: TyranoScript scripts can be written back`)

---

### Task 3: Names, and Build

*Built differently in one point: an id can have several shown names, and the engine keeps them all, so `build.py` turns
each one around itself and `shared_names` was not needed.*

**Files:**
- Modify: `build.py`, `names.py` (`shared_names`), `adapter.py` (`export_scripts`, `build_patch`), `patching.py`
  (`_IMPORT_RECORDS`)
- Test: `test_build.py`, `test_adapter.py`, `backend/tests/test_patch_state.py`,
  `backend/tests/api/test_tyranoscript_import_api.py`

**Interfaces:**
- Consumes: `name` from Task 1; `_rewrite` from Task 2; `declarations`.
- Produces: `patch_files(source, messages, names: Mapping[str, str])`, Japanese name to English;
  `shared_names(declared: Sequence[tuple[set[str], dict[str, str]]]) -> dict[str, str]` in `names.py`, moved out of
  `_script_files`: id to shown name over all scripts, the first script's word counting;
  `build/scripts/<project name>` and `build/tyranoscript-import.json`.

- [x] **Step 1: Write the failing tests** in `test_build.py`; `write` takes `names`, default `{}`

```python
NB, ZW = "\u00a0", "\u200b"
DECLARED = ("[chara_new name=\"zi\" jname=\"ジク\"]\n@chara_new name='boss' jname='大 将' x=1\n"
            "[chara_new name=t jname=\"  \"]\n")


def test_names_change_in_every_script(tmp_path):
    scripts = {"a.ks": "#zi\nあ[l]\n#ジク:happy\nい[l]\n# 大将\nう[l]\n#村人\nえ[l]\n#\nお[l]\n",
               "names.ks": DECLARED, "z.ks": "#ジク\n……[l]\n"}
    names = {"ジク": "Young Knight", "大 将": 'Big "B"', "村人": "Villager"}
    assert write(tmp_path, scripts, {("a.ks", 0): "A"}, names) == {
        "a.ks": "#zi\nA[l]\n#zi:happy\nい[l]\n# boss\nう[l]\n#村人\nえ[l]\n#\nお[l]\n",
        "names.ks": (f"[chara_new name=\"zi\" jname=\"Young{NB}Knight\"]\n@chara_new name='boss' jname=\"Big{NB}”B”\" "
                     "x=1\n[chara_new name=t jname=\"  \"]\n"),
        "z.ks": "#zi\n……[l]\n",
    }


def test_a_name_without_english_stays_and_names_alone_are_no_patch(tmp_path):
    scripts = {"a.ks": "#ジク\nあ[l]\n", "names.ks": DECLARED}
    assert write(tmp_path / "1", scripts, {("a.ks", 0): "A"}) == {"a.ks": "#ジク\nA[l]\n"}
    assert write(tmp_path / "2", scripts, {("a.ks", 0): " "}, {"ジク": "Jikrid"}) == {}


def test_an_english_name_never_takes_the_place_of_another_id(tmp_path):
    a = '[chara_new name="Orc" jname="オーク"]\n[chara_new name="orc2" jname="オーク"]\n#Orc\nあ[l]\n'
    assert write(tmp_path, {"a.ks": a}, {("a.ks", 0): "A"}, {"オーク": "Orc"}) == {
        "a.ks": f'[chara_new name="Orc" jname="Orc"]\n[chara_new name="orc2" jname="Orc{ZW}"]\n#Orc\nA[l]\n'}


def test_a_shown_name_of_two_ids_goes_to_the_scripts_own(tmp_path):
    scripts = {"a.ks": '[chara_new name="z1" jname="ジク"]\n#ジク\nあ[l]\n',
               "b.ks": '[chara_new name="z2" jname="ジク"]\n#ジク\nい[l]\n', "c.ks": "#ジク\nう[l]\n"}
    written = write(tmp_path, scripts, {("a.ks", 0): "A"}, {"ジク": "J"})
    assert [text.split("#")[1].split("\n")[0] for _, text in sorted(written.items())] == ["z1", "z2", "z1"]


def test_a_declaration_inside_a_message(tmp_path):
    a = {"a.ks": 'あ[chara_new name=zi jname="ジク"]い[l]\n'}
    english = {("a.ks", 0): 'A [chara_new name=zi jname="ジク"]B'}
    assert write(tmp_path, a, english, {"ジク": "J"}) == {"a.ks": 'A [chara_new name=zi jname="J"]B[l]\n'}
```

- [x] **Step 2: Write the failing adapter and route tests**
  - `test_adapter.py`: `test_part_one_does_not_build` keeps only its Install and Uninstall checks. A new test builds the
    game of `FILES` with one English line of `sub_a.ks` and `names={"ジク": "Jikrid"}`: `build_patch` returns
    `build/scripts`, which holds exactly `sub_a.ks` and `title.ks` as `patch_files` gives them; the record beside it
    equals the one in `source/`; a second build with no line raises `ValueError("nothing to export")`. After that, and
    after every refusal of Task 2, there is no `build/scripts`.
  - `test_patch_state.py`, `test_a_build_follows_only_its_engines_import_record`: add
    `("tyranoscript", "tyranoscript-import.json", True)` and `("nscripter2", "tyranoscript-import.json", False)`.
  - `test_tyranoscript_import_api.py`: `test_build_says_it_is_not_there_yet` becomes `test_build_writes_the_patch_folder`:
    the same accepted line and a character ジク with the English name Jikrid, answer 200, readiness `current`, and
    `build/scripts/title.ks` holds `jname="Jikrid"`. With no translated line the answer is `nothing_to_export`.

- [x] **Step 3: Run them and see them fail**

Run: `.venv/bin/python -m pytest tests/engines/tyranoscript tests/api/test_tyranoscript_import_api.py tests/test_patch_state.py -q`

- [x] **Step 4: Implement**
  - Names are a second pass of `_rewrite`, over the text with the messages already in it, so a `[chara_new]` inside a
    message is changed once and in its new place.
  - Look a name up by its shown name, trimmed. The engine drops the spaces in a quoted value, so a `#` line is matched
    against the shown name without spaces, and gets the id without them.
  - For the `#` lines of a script, turn `shared_names` around first and the script's own declarations second, as two
    steps. One merged dictionary gives the wrong id when a name has two.
  - `export_scripts` clears `out_dir` and writes only when it has every file, as NScripter2's does. `build_patch` copies
    the record.

- [x] **Step 5: Run the tests and see them pass** (Step 3's command, then `tests/test_patching.py` and `tests/engines`)

- [x] **Step 6: Commit** (`feat: Build for TyranoScript games`)

---

### Task 4: Write a second archive

**Files:**
- Modify: `backend/app/engines/tyranoscript/asar.py`
- Test: `backend/tests/engines/tyranoscript/test_asar.py`

**Interfaces:**
- Produces:
  - `rewrite(source: Path, files: Mapping[str, bytes], target: Path) -> str`: `target` becomes `source` with each of
    `files` in place of the entry of that name, or as a new one at the top level; the answer is `target`'s sha256
  - `Archive.start: int`, a new last field: where the files' bytes start
  - `is_rewrite_of(patched: Archive, original: Archive) -> bool`: every entry of `original` is in `patched`, either as
    far from `start` as it was and as big, or past the end of the original's bytes; one kept outside stays outside

- [x] **Step 1: Write the failing tests**
  - A game of three files with one replaced by longer text, one by `b""`, and `tsumugi.json` added: every file reads
    back, the untouched one too; the new file ends with the original's file bytes followed by the new ones; the answer is
    the file's sha256; `source` is unchanged.
  - A table with `"executable": true` on one file, an unpacked file, a link and a Japanese file name keeps all of them,
    apart from the changed entries' `offset` and `size`.
  - A file to replace that is marked `unpacked`, has `integrity`, or is a link:
    `AsarError("data/a.ks is stored in a way Tsumugi cannot patch (integrity)")`, with the mark's name, and no `target`.
    The same marks on another file do not matter.
  - `is_rewrite_of` is true for a rewritten archive and its source, and false for the same files packed again with
    `make_asar` and for an archive that lacks one of the source's files.
  - With `asar.os.fsync` replaced by one that overwrites the target's last byte, `AsarError("… does not read back")`.

- [x] **Step 2: Run them and see them fail**

Run: `.venv/bin/python -m pytest tests/engines/tyranoscript/test_asar.py -q`

- [x] **Step 3: Implement.** Change the JSON the table was read from, not `entries`, which drops what it does not know.
  Work the new table out before `target` is opened. Copy in pieces, hash what is written, and `fsync`. Then read `target`
  once for its hash and open it: it is a rewrite of `source`, and `files` read back. The caller removes a `target` that
  failed.

- [x] **Step 4: Run the tests and see them pass** (Step 2's command)

- [x] **Step 5: Commit** (`feat: TyranoScript archives can be rewritten`)

---

### Task 5: Install and uninstall

**Files:**
- Create: `backend/app/engines/tyranoscript/install.py`
- Modify: `game_files.py` (`read_marker`), `adapter.py` (calls into `install.py`; `NOT_BUILT` goes)
- Test: `backend/tests/engines/tyranoscript/test_install.py` (new), `test_adapter.py` (what is left of
  `test_part_one_does_not_build` goes), `backend/tests/api/test_tyranoscript_import_api.py`

**Interfaces:**
- Consumes: `rewrite` from Task 4; `build/scripts/` and the record beside it; `backup_of`, `require_backup`,
  `check_uninstall` and `finish_uninstall` from `archive_swap.py`; `_is_ours` from `yuris/adapter.py`.
- Produces: `install(patch: Path, game_path: Path) -> InstallResult` with name `app.asar`, the new archive's sha256 and
  `files` `{"app.asar.tsumugi-orig": <the original's sha256>}`;
  `uninstall(game_path: Path, installed_sha: str | None, installed: Mapping[str, str]) -> None`;
  `read_marker(archive: Archive) -> dict` in `game_files.py`, `{}` when it cannot be read; `open_game` uses it too.
- The marker holds `project`, the project's folder name (`patch.parents[1].name`), and `original_sha256`.

- [x] **Step 1: Write the failing tests.** A small `Game` class as in NScripter2's `test_install.py`: import, build with
  one English line, `listing()` of name to hash over `resources/`, `install()`, `uninstall()`. "Unchanged" means
  `listing()` is the same as before the call.

  How Install starts, one test per row:

  | `app.asar` | `app.asar.tsumugi-orig` | Expected |
  |---|---|---|
  | the recorded original | none | patched; the backup is the original |
  | the recorded original | the same original | the same |
  | the recorded original | something else | refused, naming the backup and "move it out first"; unchanged |
  | missing | the recorded original | the same as the first row |
  | missing | none, or something else | refused, "put the game's own app.asar back first"; unchanged |
  | this project's patch | the recorded original | patched anew from the original; the backup is untouched |
  | this project's patch | missing, or something else | refused, "put the game's own app.asar back first"; unchanged |
  | this project's patch, packed again by the game with one more changed file | the recorded original | refused, `app.asar was changed after Tsumugi patched it; put the game's own app.asar back first`; unchanged |
  | another project's patch | any | `this game has the patch of the project "other"; uninstall it in that project first`; unchanged |
  | an updated game, or a file that is not an archive | any | `the game's archive changed; import the game again, then build`; unchanged |

  Then, each its own test:
  - The patched archive reads as the original with the scripts of `build/scripts` at their paths in the game
    (`data/scenario/sub/a.ks`, not `sub_a.ks`) and the marker; an import of the patched game gives the Japanese.
  - `shutil.disk_usage` with 10 bytes free, where the original and the changed scripts need more: refused with
    `the game's drive has 0 MB free and the patch needs 1 MB` (free rounded down, needed rounded up, thousands with a
    comma); unchanged. A leftover `app.asar.tsumugi-new` is gone before `disk_usage` is asked.
  - A changed script marked `integrity`: Task 4's text as `InstallConflict`; unchanged, no `app.asar.tsumugi-new`.
  - `os.replace` raises `PermissionError` for the first rename, for the second, for the only one of a second install, and
    for Uninstall's: `could not change app.asar: close the game and try again` and the system's text on the next line;
    unchanged. When the way back fails too, the text says `app.asar is now called app.asar.tsumugi-orig` and that Install
    puts it right, and the next Install does.
  - Cut off after the first rename (no `app.asar`, the backup, a complete `app.asar.tsumugi-new`), after the second (our
    patch, the backup, nothing recorded), and after the only rename of a second install (the new patch, the first one's
    hash recorded): the next Install works, and Uninstall after it gives the original back.
  - Uninstall gives `resources/` back as it was shipped, a leftover `app.asar.tsumugi-new` included. With the original
    already back, the backup goes. After an update of the game: refused, unchanged. With nothing recorded: nothing
    happens.
  - No record in `build/`: `ValueError("build the patch again")`.

- [x] **Step 2: Write the failing API test** `test_build_install_reimport_and_uninstall`, following NScripter2's: Build,
  Install (200, name `app.asar`), import again (`kept` 5, `orphaned` 0, readiness `current`), Uninstall (204), the
  archive's hash as shipped and no other file in `resources/`. Then a changed archive makes Install answer 409.

- [x] **Step 3: Run them and see them fail**

Run: `.venv/bin/python -m pytest tests/engines/tyranoscript tests/api/test_tyranoscript_import_api.py -q`

- [x] **Step 4: Implement.** The order: read the record; settle the start (the only write here is putting back the
  original when `app.asar` is missing); delete a leftover; check the space; `rewrite` from wherever the original is;
  rename the original only when it is not in the backup yet; rename the new file. Any failure deletes
  `app.asar.tsumugi-new`. An `app.asar` that cannot be read as an archive, or whose marker cannot be read, counts as
  changed. `AsarError` from `rewrite` and every `OSError`, Uninstall's included, become `InstallConflict`.

- [x] **Step 5: Run the tests and see them pass** (Step 3's command, then `tests/engines` and `tests/api`)

- [x] **Step 6: Commit** (`feat: Install and Uninstall for TyranoScript games`)

---

### Task 6: Real game, full checks and docs

**Files:**
- Modify: `backend/tests/engines/tyranoscript/test_real_game.py`
- Modify: the spec (status, and "Changes to the spec" above), this plan, `README.md`, `docs/known-limits.md`,
  `AGENTS.md`, `docs/superpowers/plans/2026-10-23-master-plan.md`, `docs/handoff-detail.md`

- [x] **Step 1: Add `test_every_line_builds_and_installs`** for each game in `TYRANOSCRIPT_REAL_GAME`, on a copy of its
  `resources/app.asar` in a temporary folder. Copy, never link: the original must not change.
  - Import and promote. Every message gets `*It's* [[one] & two… ♥` followed by the message's own tags, every choice
    `Go "now" #1`, every shown name `Head Knight`.
  - Export, build, install, import again (the same hashes in the same order), uninstall, and compare the archive's hash
    with the one before.
  - Print the number of messages, changed scripts and bytes added. A failure names a script and ordinal, never text.

- [x] **Step 2: Run it** with `TYRANOSCRIPT_REAL_GAME` set to `.superpowers/tyrano-probe/games/dc01` of the main checkout.
  Expected: 2,625 messages, 0 choices.

- [x] **Step 3: Commit the test** (`test: build and install a TyranoScript game on a copy`)

- [x] **Step 4 (controller): The game's own parser.** Point `.superpowers/tyrano-probe/part2/all.py` and `made.py` at the
  product's `patch_files` and run `check.js` on both. Expected for the real scripts: `bad 0`, and `odd 1`, which is a
  Japanese code comment in `replay.ks`, not a message. Expected for the made-up one, 11 differences: two pieces moved up to their
  message's first line, two `#` lines now hold the id, three places in two messages where a tag moved or a fill stands,
  and the four `[glink]` texts. Then play the first scene of a built patch in `sim.mjs`: names, text and rows
  shown, no page error.

- [x] **Step 5 (controller): Full checks.** Backend with `-n 8`, and beside it the frontend's `npm test`, `npm run build`
  and `npm run lint`; then `npm run e2e`. Only the nine known Siglus tests may fail.

- [x] **Step 6 (controller): Windows.** From a temporary folder on `E:` there, with `GT_CONFIG_DIR` and `GT_WORKSPACE` in
  it, run the engine's tests with the unpacked game in `E:\tl_project\tyrano-check\game` as `TYRANOSCRIPT_REAL_GAME`. It
  needs about 3 GB free. Note how long Install takes on the 1 GB archive, compare the game folder's listing before and
  after, then delete the temporary folder.

- [x] **Step 7 (controller): One docs commit** (`docs: TyranoScript build, install and its limits`) after the final review.
  - README: the engine's row says `repacked app.asar`.
  - `known-limits.md`: "TyranoScript (import)" becomes "TyranoScript"; its first line goes, and the spec's "Limits to
    record" come in, with the free space the second copy needs.
  - `AGENTS.md`, the master plan and `docs/handoff-detail.md`: the Part 2 entry with the spec's field check, whose step 5
    (Install while the game runs) is the only one that shows whether Windows refuses the rename.
