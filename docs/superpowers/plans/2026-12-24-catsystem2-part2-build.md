# CatSystem2 Part 2 (build, install, uninstall) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A translated CatSystem2 project can be built, installed and uninstalled from the Patch page, as one added
`updateNN.int` that replaces no file the game shipped.

**Architecture:** `cst.py` gains a writer that changes chosen strings and nothing else. A new `english.py` turns a
translation into the game's own codes and says which strings change. The adapter writes the changed scripts and packs them
with `kif.build_archive`; a new `install.py` picks the archive's number and removes it again.

**Tech Stack:** Python 3.12 (FastAPI, SQLAlchemy), pytest. No frontend change: the Patch page already shows everything
this needs.

**Spec:** `docs/superpowers/specs/2026-12-24-catsystem2-engine-design.md` (Part 2, with the in-game results of 2026-12-24)

**Branch:** `feat/catsystem2-build` from `main` (`9d56efc6` or later), in a worktree: other sessions commit in this
checkout. The spec's changes and this plan are not committed yet, so the branch's first commit adds both
(`docs: CatSystem2 Part 2 plan and in-game results`); without it the worktree does not hold them.

## Global Constraints

- No new dependency and no bundled tool. No game file, script text or key from a game goes into the repo; tests use the
  made-up games in `tests/engines/catsystem2/helpers.py`.
- Never write over, rename or delete a file the game shipped, `updateNN.int` archives included.
- The archive carries `OUR_KEY_SEED` (the default of `build_archive`); the import skips an archive that has it.
- `'` and `"` are written as they are. Only `/ [ ] \ $` are written by number, as `\$47;`.
- `\@` stays at the end of each piece that has it and is never added.
- Translations are cp932. `collect_exports` hands the adapter a body with `[[` already turned into `[`, and tokens as
  `[T0]`.
- The route maps `ValueError` to 409 on Build and 422 on Install, `RuntimeError` to 424, `InstallConflict` to 409, and
  the exact text `nothing to export` to `nothing_to_export`.
- Run tests from `backend/` with `.venv/bin/python -m pytest`. Four Siglus `...differently_spelled_record` tests fail on
  `main` too.
- Run `/verify` right before every commit that holds code; not before a commit of only docs or tests.
- Commit messages `<type>: <description>`. Never commit `tools/VNTextPatch/names.xml`.

## Review Focus

- A translation with no text (a line whose source is only an ideographic space): the message keeps its own strings, and
  its speaker is still written in English (Task 2).
- A shown name (`identity＠shown`) whose English has a character cp932 cannot store: Build refuses and names the line, as
  it does for any other text (Task 2).
- A build after lines were discarded: a script that no longer has a translation is not in the new archive (Task 3).
- A second project of the same game, or a deleted project's patch still in the folder: Install goes above it and leaves
  it alone (Task 4).
- The game was patched by its maker between the import and Install: Install refuses instead of hiding the newer script
  (Task 4).

## File map

| File | Holds |
|---|---|
| `backend/app/engines/catsystem2/cst.py` | plus `write_strings` and `Message.speaker_index` |
| `backend/app/engines/catsystem2/english.py` (new) | a translation as the game's own text, and the strings it changes |
| `backend/app/engines/catsystem2/install.py` (new) | the archive's number, the copy and the removal |
| `backend/app/engines/catsystem2/kif.py` | plus `key_seed_of` |
| `backend/app/engines/catsystem2/adapter.py` | `export_scripts`, `build_patch`, and calls into `install.py` |
| `backend/app/engines/base.py`, `backend/app/patching.py` | `ExportMessage.small` and where it is decided |
| `backend/tests/engines/catsystem2/` | `test_english.py`, `test_build.py`, `test_install.py` (new), and the files already there |

---

### Task 1: Write a script back

**Files:**
- Modify: `backend/app/engines/catsystem2/cst.py`
- Test: `backend/tests/engines/catsystem2/test_cst.py`

**Interfaces:**
- Consumes: `_body`, `read_strings`, `read_messages`, `CstError` (all in `cst.py`).
- Produces: `write_strings(data: bytes, changes: Mapping[int, str]) -> bytes`;
  `Message.speaker_index: int | None = None`, a new last field: the index of the `0x21` string that named the speaker.

- [ ] **Step 1: Write the failing tests**

```python
def test_an_unchanged_script_writes_back_to_the_same_body():
    assert cst._body(write_strings(SCRIPT, {})) == cst._body(SCRIPT)


def test_only_the_chosen_strings_change():
    before = read_strings(SCRIPT)
    after = read_strings(write_strings(SCRIPT, {1: "A much longer line than before."}))
    assert [s.type for s in after] == [s.type for s in before]
    assert [i for i, (a, b) in enumerate(zip(before, after)) if a != b] == [1]
    assert after[1].text == "A much longer line than before."


@pytest.mark.parametrize("changes", [{999: "x"}, {-1: "x"}, {1: "a\0b"}, {1: "é"}])
def test_a_change_the_script_cannot_hold_is_refused(changes):
    with pytest.raises(CstError):
        write_strings(SCRIPT, changes)


def test_a_message_knows_its_speaker_string():
    data = make_cst([(0x21, "りんか"), (0x20, "あ"), (0x02, ""), (0x20, "い"), (0x02, "")])
    assert [m.speaker_index for m in read_messages(data)] == [0, None]
```

`SCRIPT` is a `make_cst(...)` with a speaker, a message and a choice, so string 1 is message text. Add a second case of
the first test with `compress=False`.

- [ ] **Step 2: Run them and see them fail**

Run: `.venv/bin/python -m pytest tests/engines/catsystem2/test_cst.py -q`
Expected: FAIL, `cannot import name 'write_strings'`

- [ ] **Step 3: Implement `write_strings` and `Message.speaker_index` in `cst.py`**

Keep the body's bytes up to the offset table as they are (the block table counts strings, and none is added or removed).
Rebuild the offsets and the string area, then set the first header field to `len(body) - 16`. Always compress. `source_hash` must
not include `speaker_index`: every stored line's hash would change.

- [ ] **Step 4: Run the tests and see them pass**

Run: `.venv/bin/python -m pytest tests/engines/catsystem2 -q`
Expected: PASS

- [ ] **Step 5: Commit** (`feat: CatSystem2 scripts can be written back`)

---

### Task 2: A translation as the game's own text

**Files:**
- Create: `backend/app/engines/catsystem2/english.py`
- Test: `backend/tests/engines/catsystem2/test_english.py`

**Interfaces:**
- Consumes: Task 1's `Message.speaker_index`; `to_plain(raw) -> (view, tokens)` from `markup.py`;
  `ExportMessage(ordinal, source_hash, speaker, body)`, `StaleExport(rel)` from `engines/base.py`; `exportable`,
  `unstorable`, `UnencodableText([(rel, ordinal)])` from `engines/bgi/encoding.py`.
- Produces:
  - `to_script(text: str, tokens: tuple[str, ...], *, small: bool = False) -> str`
  - `to_choice(text: str, tokens: tuple[str, ...]) -> str`
  - `sets_size(tokens: tuple[str, ...]) -> bool`: true when a token is a `\f…` code
  - `changes_for(rel: str, data: bytes, exports: Sequence[ExportMessage], names: Mapping[str, str]) -> dict[int, str]`
  - `ExportMessage.small: bool = False`, a new last field in `engines/base.py`

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize(("text", "tokens", "written"), [
    ('"It\'s fine."', (), '["It\'s] [fine."]'),
    ("A/B [note] C\\D $5", (), r"[A\$47;B] [\$91;note\$93;] [C\$92;D] [\$36;5]"),
    ("[T0]-san, hi", ("$str20",), "[$str20-san,] [hi]"),
    ("[T0]5 [T0]'s", ("$str20",), r"[$str20\$53;] [$str20's]"),
    ("Wait[T0]what[T1]!", (r"\fl", r"\fn"), r"[Wait]\fl[what]\fn[!]"),
    ('"Go!"[T0]"No!"', (r"\n\w0;",), r'["Go!"]\n\w0;["No!"]'),
    ("Nagisa《なぎさ》 ran", (), "[Nagisa] [ran]"),
    ("two  spaces\nand a row", (), "[two] [spaces] [and] [a] [row]"),
    ("[T9]", (), r"[\$91;T9\$93;]"),
])
def test_words_become_groups_and_codes_come_back(text, tokens, written):
    assert to_script(text, tokens) == written


def test_small_text_starts_with_its_code_unless_the_line_sets_a_size():
    assert to_script("Hi there", (), small=True) == r"\fs[Hi] [there]"
    assert to_script("[T0]Hi", (r"\fl",), small=True) == r"\fl[Hi]"


def test_a_choice_uses_full_width_forms_and_no_groups():
    assert to_choice("It's [a] $5 \\ and/or", ()) == "It's　［a］　＄5　＼　and/or"


def changes(strings, body, *, speaker=None, names={}, ordinal=0, small=False):
    data = make_cst(strings)
    message = read_messages(data)[ordinal]
    return changes_for("a.cst", data, [ExportMessage(ordinal, message.source_hash, speaker, body, small=small)], names)


def test_the_english_goes_in_the_first_piece_and_the_others_are_emptied():
    strings = [(0x20, "あ\\@"), (0x30, "wait"), (0x20, "\\nい\\@"), (0x20, "\\nう"), (0x20, ""), (0x02, "")]
    assert changes(strings, "Hi there") == {0: "[Hi] [there]\\@", 2: "\\@", 3: ""}


def test_text_with_no_words_leaves_the_pieces_and_still_names_the_speaker():
    assert changes([(0x21, "涼太"), (0x20, "　"), (0x02, "")], "　", speaker="Ryouta") == {0: "Ryouta"}


@pytest.mark.parametrize(("raw", "written"), [
    ("涼太", "Ryouta"),
    ("りんか＠巫女", "りんか＠Shrine Maiden"),
    ("りんか＠？？？", None),       # no English for the shown name, so the string is not touched
    ("$str20", None),
])
def test_speaker_names(raw, written):
    got = changes([(0x21, raw), (0x20, "あ"), (0x02, "")], "Hi", speaker="Ryouta", names={"巫女": "Shrine Maiden"})
    assert got == {1: "[Hi]"} | ({0: written} if written else {})


def test_a_shown_name_the_encoding_cannot_store_names_the_line():
    with pytest.raises(UnencodableText) as error:
        changes([(0x21, "りんか＠巫女"), (0x20, "あ"), (0x02, "")], "Hi", names={"巫女": "ø"})
    assert error.value.lines == [("a.cst", 0)]


def test_a_choice_keeps_its_number_and_target():
    assert changes([(0x30, "fselect"), (0x30, "0 00_08_1 見に行く")], "Go and see") == {1: "0 00_08_1 Go　and　see"}


@pytest.mark.parametrize("export", [ExportMessage(0, "other", None, "Hi"), ExportMessage(7, "x", None, "Hi")])
def test_a_line_from_another_import_is_refused(export):
    with pytest.raises(StaleExport):
        changes_for("a.cst", make_cst([(0x20, "あ"), (0x02, "")]), [export], {})
```

- [ ] **Step 2: Run them and see them fail**

Run: `.venv/bin/python -m pytest tests/engines/catsystem2/test_english.py -q`
Expected: FAIL, no module `english`

- [ ] **Step 3: Implement `english.py`, and add `small` to `ExportMessage`**

- A `[Tn]` in the text is a token only while `n < len(tokens)`; otherwise it is text.
- Within a word, a `$strNN` token stays inside the group; any other token closes the group before it and opens a new one
  after it.
- The first piece with text is the first one that is not blank once `\@` and `\n` are removed. Pieces before it stay as
  they are.
- `changes_for` applies `exportable` to a shown name from `names`. `speaker` and `body` already had it.
- A choice's new string is the old one with its text part replaced, so its spacing before the text does not change.

- [ ] **Step 4: Run the tests and see them pass**

Run: `.venv/bin/python -m pytest tests/engines/catsystem2 -q`
Expected: PASS

- [ ] **Step 5: Commit** (`feat: CatSystem2 text rules for English`)

---

### Task 3: Build

**Files:**
- Modify: `backend/app/engines/catsystem2/adapter.py`, `backend/app/patching.py`
- Test: `backend/tests/engines/catsystem2/test_build.py`, `backend/tests/test_patching.py`,
  `backend/tests/engines/catsystem2/test_adapter.py`, `backend/tests/api/test_catsystem2_import_api.py`

**Interfaces:**
- Consumes: `write_strings` (Task 1); `changes_for`, `to_plain`, `sets_size`, `ExportMessage.small` (Task 2);
  `build_archive(files, seed) -> bytes`, `open_archive(path, seed)` from `kif.py`; `wrap_lines(text, width)` from
  `app/wrap.py`; `META_FILE`, which holds `{"seed", "exe", "archives": [{"name", "size"}]}`.
- Produces: `CatSystem2Adapter.export_scripts` and `.build_patch`; the build folder holds `patch.int` and a copy of
  `META_FILE` from the import the patch was built from. `CatSystem2Adapter.reads_speaker_names()` returns True.

- [ ] **Step 1: Write the failing adapter tests** in `test_build.py`. Each imports a `write_game(...)` game of two
  scripts, promotes the source, and calls `export_scripts` and `build_patch`.

```python
def test_the_archive_holds_only_the_translated_script(built):
    archive = open_archive(built.patch, SEED)
    assert archive.key_seed == OUR_KEY_SEED
    assert [e.name for e in archive.entries] == ["a.cst"]


def test_only_the_translated_strings_differ_from_the_game(built):
    before, after = read_strings(built.original["a.cst"]), read_strings(built.read("a.cst"))
    assert {i: b.text for i, (a, b) in enumerate(zip(before, after)) if a != b} == {0: "Rinka", 1: "[Hi] [there]"}


def test_a_second_build_drops_a_script_with_no_translation_left(built): ...
    # translate a.cst, build, then export b.cst only: the archive holds ["b.cst"]


def test_a_build_with_nothing_translated_says_so(project):
    assert project.adapter.export_scripts(project.dir, {}, {}, project.scripts, names={}) == []
    with pytest.raises(ValueError, match="^nothing to export$"):
        project.adapter.build_patch(project.scripts, project.build, project.dir)


def test_the_build_keeps_the_import_record_it_was_made_from(built):
    assert (built.build / META_FILE).read_bytes() == (built.dir / "source" / META_FILE).read_bytes()


def test_a_project_with_no_import_record_is_told_to_import_again(project):
    # delete source/META_FILE, then export and build
    ...  # RuntimeError, match "import the game again"


def test_an_archive_that_does_not_read_back_leaves_no_patch(project, monkeypatch):
    # monkeypatch adapter.build_archive to return an archive with one script's bytes changed
    ...  # RuntimeError, and build/patch.int does not exist
```

Replace each `...` line with the code its comment describes.

- [ ] **Step 2: Write the failing small-text tests** in `test_patching.py`, on a `catsystem2` project with a box of
  80 x 2 and `cs2_normal_chars` 68, using that file's own project fixture:

```python
def test_text_that_needs_a_third_row_at_normal_size_is_marked_small(...): ...
    # 140 letters in words of 6: `small` is True; 100 letters: False
def test_no_line_is_small_while_the_normal_width_is_not_set(...): ...
def test_a_line_that_sets_its_own_size_is_never_marked_small(...): ...
    # source raw "\\fl「あ」\\fn", 140 letters
def test_a_choice_is_never_marked_small(...): ...
def test_the_build_counts_small_lines_as_drawn_at_a_smaller_font(...): ...
    # read_font_lowered(build) == 1
```

- [ ] **Step 3: Run them and see them fail**

Run: `.venv/bin/python -m pytest tests/engines/catsystem2/test_build.py tests/test_patching.py -q`
Expected: FAIL, `Build does not support CatSystem2 games yet.`

- [ ] **Step 4: Implement `export_scripts` and `build_patch`**

- `export_scripts` empties `out_dir` first, then writes `out_dir/<rel>` for each script in `messages` from
  `workdir/source/<rel>`. After writing, it reads the script back: the types must match the original's, and the texts may
  differ only as `changes_for` said. Otherwise `RuntimeError(f"{rel}: the written script does not read back")`.
- `build_patch` packs the scripts sorted by name with the seed from `META_FILE`, writes `out_dir/patch.int`, opens it
  again, and compares every name and payload. On a difference it deletes `patch.int` and raises
  `RuntimeError("patch.int does not read back")`.
- A missing or unreadable `META_FILE` is `RuntimeError("the import record is missing; import the game again")`.

- [ ] **Step 5: Decide small text in `patching.collect_exports`**

`small` is true for a message when `cs2_normal_chars` is set,
`len(wrap_lines(line.translation, cs2_normal_chars)) > lines_per_box` (the stored text, as QC counts it: in the export's
own text a literal `[note]` would count as nothing), and `sets_size` is false for the message's own tokens, read from the staged script. Do it per file after the loop, as
`_at_drawn_size` does for BGI. A script that cannot be read, or an ordinal it does not have, marks nothing: the export
refuses it a moment later. `font_lowered` counts a message that has `font_from` or `small`.

- [ ] **Step 6: Run the tests and see them pass**

Remove the Build half of the "not supported" test in `test_adapter.py`; Install's half stays until Task 4. In
`test_catsystem2_import_api.py` the Build that answered 424 now answers 200.
Run: `.venv/bin/python -m pytest tests/engines tests/api tests/test_patching.py -q -n auto`
Expected: PASS except the four known Siglus failures

- [ ] **Step 7: Commit** (`feat: Build for CatSystem2 games`)

---

### Task 4: Install and uninstall

**Files:**
- Create: `backend/app/engines/catsystem2/install.py`
- Modify: `backend/app/engines/catsystem2/kif.py`, `backend/app/engines/catsystem2/adapter.py`
- Test: `backend/tests/engines/catsystem2/test_install.py`, `backend/tests/api/test_catsystem2_import_api.py`,
  `backend/tests/engines/catsystem2/test_adapter.py`

**Interfaces:**
- Consumes: Task 3's build folder (`patch.int` beside `META_FILE`); `_copy_in_place(patch, target)`, `_is_ours(path,
  sha)`, `_sha256(path)` from `app.engines.yuris.adapter`, as AdvHD and Hibiki do; `InstallConflict`, `InstallResult`.
- Produces:
  - `kif.key_seed_of(path: Path) -> int | None`: the seed in the archive's `__key__.dat` row, without the game's key
  - `install.install(patch: Path, game_path: Path, installed_name: str | None, installed_sha: str | None) -> InstallResult`
  - `install.uninstall(game_path: Path, installed_name: str | None, installed_sha: str | None) -> None`

- [ ] **Step 1: Write the failing tests**

```python
CHANGED = "the game's archives changed; import the game again, then build"


@pytest.mark.parametrize(("shipped", "name"), [
    ([], "update01.int"),
    (["UPDATE01.INT", "UPDATE04.INT"], "update05.int"),   # above the highest, not the gap at 02
])
def test_the_patch_goes_above_the_games_highest_update(shipped, name): ...


def test_a_reinstall_reuses_our_archive_while_it_is_the_highest(): ...
    # install, install again: one update??.int of ours, same name


def test_a_reinstall_moves_above_a_stranger_and_removes_our_old_one(): ...
    # install as update01, add another project's archive as update02: now update03, update01 gone, update02 untouched


def test_an_archive_with_our_seed_that_we_did_not_record_is_left_alone(): ...
    # a deleted project's update01.int: we install update02.int, and update01.int keeps its bytes


@pytest.mark.parametrize("change", ["grow scene.int", "add UPDATE02.INT", "remove UPDATE01.INT"])
def test_an_archive_that_changed_since_the_import_stops_the_install(change): ...
    # InstallConflict with CHANGED, and the folder listing is as it was


def test_an_import_alone_does_not_lift_the_refusal_but_a_new_build_does(): ...
    # add UPDATE02.INT, import: still CHANGED, because the patch is the old one; build: installs as update03.int


def test_update99_leaves_no_number(): ...
    # InstallConflict "the game folder already has update99.int, so no higher number is left"


def test_a_folder_named_like_an_update_counts_as_taken(): ...
    # a directory update01.int: we install update02.int


def test_a_build_without_its_record_is_told_to_build_again(): ...
    # ValueError "build the patch again"


def test_uninstall_deletes_only_our_own_file(): ...
    # ours: gone. Changed after install: stays. A recorded name that is not updateNN.int ("scene.int", "../update01.int"): stays
```

Each test makes its game with `write_game`, imports and builds it as in Task 3, and compares the folder's names and hashes
of the shipped files before and after.

- [ ] **Step 2: Write the failing API test** in `test_catsystem2_import_api.py`, after Task 3's Build check:

```python
def test_build_install_reimport_and_uninstall(...): ...
```

It imports, translates one message and one choice, then checks in order: Build answers 200; Install answers
`{"name": "update01.int"}` and the archive's script holds the English; a second import keeps every line and both
translations, with 0 orphaned; Uninstall answers 204 and the folder's names and hashes are what they were at the start.

- [ ] **Step 3: Run them and see them fail**

Run: `.venv/bin/python -m pytest tests/engines/catsystem2/test_install.py tests/api/test_catsystem2_import_api.py -q`
Expected: FAIL, no module `install`

- [ ] **Step 4: Implement**

- The game's archives are `scene.int` and every `update[0-9]{2}.int` (any case) except ours: the recorded one while its
  hash matches, and any file whose `key_seed_of` is `OUR_KEY_SEED`. Their `{lower-cased name: size}` must equal the
  record's. A `KifError` while reading one means `CHANGED` too.
- The number is one above the highest `updateNN.int` name in the folder, our recorded one left out. When the recorded one
  is higher than all others, it keeps its name.
- Copy first, then delete our old archive if the name moved.
- `InstallResult(name, sha256, False)`. The adapter's methods only call these functions; delete `NOT_BUILT`.

- [ ] **Step 5: Run the tests and see them pass**

Run: `.venv/bin/python -m pytest -q -n auto`
Expected: PASS except the four known Siglus failures

- [ ] **Step 6: Commit** (`feat: Install and Uninstall for CatSystem2 games`)

---

### Task 5: Real games, and the docs

**Files:**
- Modify: `backend/tests/engines/catsystem2/test_real_game.py`, `docs/known-limits.md`, `README.md`,
  `backend/app/engines/catsystem2/adapter.py` (its module docstring)

**Interfaces:**
- Consumes: everything above. `CATSYSTEM2_REAL_GAME` in `local.env` names the games; unset, the tests skip.

- [ ] **Step 1: Add two real-game tests**, both read-only on the game folder

```python
@needs_game
def test_every_script_writes_back_unchanged(tmp_path, game): ...
    # for every `.cst` of `_winners`: cst._body(write_strings(data, {})) == cst._body(data)


@needs_game
def test_every_line_can_be_built_in_english(tmp_path, game): ...
    # export every line as '"Test line, isn\'t it?"' plus its tokens in order, build into tmp_path, and check that no
    # string outside `changes_for` differs and that no script is missing from the archive
```

- [ ] **Step 2: Run the file on the Mac**

Run: `.venv/bin/python -m pytest tests/engines/catsystem2 -q`
Expected: PASS, the real-game tests skipped

- [ ] **Step 3: Update the docs**

- `docs/known-limits.md`: rename the section "CatSystem2"; drop the "Build and Install are not there yet" and "nothing
  uses it until Build exists" items; add that a line with commands between its pieces shows whole before they run, that a
  choice over about 65 letters runs off its row unchecked, that a choice's letters are unevenly spaced, that `\` shows as
  a yen sign, and that Amakano PE's box is 58 x 3 with 50 at normal size.
- `README.md` engine table: `| CatSystem2 | .cst in .int | one added updateNN.int |`, in the table's own formatting.

- [ ] **Step 4: Commit** (`docs: CatSystem2 builds and installs`)

---

## Before the merge

On the owner's Windows box, from a temp folder and without touching the live server or any game folder: the two real-game
tests on 約束の夏, アマカノ+, アマカノ PE and 黒獣外伝. Delete the temp files afterwards.

Then fold the branch's docs commits into one, as the owner asked for Part 1.

## Field check after deploy

The spec's "Field check", steps 1, 2 and 4. The two round 2 test files must be out of the game folders first:
`update01.int` in 約束の夏 and `update05.int` in アマカノ PE.
