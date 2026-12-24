# NScripter2 Part 2 (text checks, build, install, uninstall) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A translated NScripter2 project can be checked, built, installed and uninstalled from the Patch page, and no
translated line can stop the game.

**Architecture:** One small module, `english.py`, turns a stored translation into the text the script gets; QC, the
Scripts preview and Build all call it, so they always agree. Build works in memory: it writes the changed lines into the
scripts the import staged, edits the game's own `system.lua`, reads everything back, and only then writes the patch
folder. Install and Uninstall first work out every file change, then apply them together and put everything back if one
fails.

**Tech Stack:** Python 3.12 (FastAPI, SQLAlchemy), pytest; React and vitest for one small change to the preview.

**Spec:** `docs/superpowers/specs/2026-12-24-nscripter2-engine-design.md` (Part 2)

**Branch:** `feat/nscripter2-build` from `main` (`0f8cb83f`), in the worktree `.claude/worktrees/nscripter2-import`. This
plan stays uncommitted until the part's one docs commit (Task 7).

**Checked before writing:** a prototype of Tasks 1, 2 and 4 wrote random English into every message of the five test
games (13,868) and drew them with each game's own edited `system.lua` in the simulator. Every row came out as it was
wrapped, none stopped the game, and every script read back. The `system.lua` edits give the same lines as the file the
owner played. The prototype is in `.superpowers/nscr2-probe/part2/` of the main checkout (git-ignored).

## Global Constraints

- No new dependency and no bundled tool. No game file or script text goes into the repo; tests use the made-up games in
  `backend/tests/engines/nscripter2/helpers.py`.
- Never add or remove a line in a script. Lines without a translation stay byte for byte the same.
- Never write over a file the game shipped without a backup beside it, named `<name>.tsumugi-orig`.
- An ASCII character is one cell, any other character two. A box of `w` full cells holds `w * 2 - 1` cells a row.
- Text is measured after the replacements, never before.
- Other engines keep their count, their severities and their export, byte for byte.
- `_build` runs `validate_encoding` before `export_scripts`, so a heart must already be `〓` (or gone) when
  `collect_exports` returns.
- The Build route answers `ValueError` with 409, `RuntimeError` with 424, `StaleExport` with 409 and its file, and the
  exact text `nothing to export` with `nothing_to_export`. `_host_action` answers `InstallConflict` with 409 and does not
  catch `ImportFailed`. The Patch page shows the first line of a message as the title and folds the rest; a reply with
  `lines` is always worded as a Shift-JIS problem, so do not use `UnencodableText` for a size problem.
- Run backend tests from `backend/` with `.venv/bin/python -m pytest`. Nine Siglus tests fail on `main` too (four
  `...differently_spelled_record`, five that need `siglus-ssu`).
- Run `/verify` right before every commit that holds code; not before a commit of only docs or tests.
- Commit messages `<type>: <description>`, no trailer. Never commit `tools/VNTextPatch/names.xml`.

## Review Focus

- The game is running and holds a file open during Install or Uninstall: the action says to close the game, and the
  folder is as it was, our older patch included (Task 6).
- A full row that ends in `_`: the wide `＿` makes it one cell too long, so the swap comes before the wrap. The prototype
  got this wrong, and it stopped the game (Task 2).
- A translation that leaves nothing to write (`《あ》`, an answer of only `♥`): the whole line stays Japanese, its speaker
  name included (Task 5).
- The game is updated and imported again between Build and Install: Install refuses, because the patch was made from the
  older files (Task 6).
- A loose game file whose name has capitals (`System.lua`): it is replaced, backed up and restored under its own name
  (Task 6).

## File map

| File | Holds |
|---|---|
| `backend/app/engines/nscripter2/script.py` | plus `write_texts`, `Text.label`, `Text.source_hash` |
| `backend/app/engines/nscripter2/english.py` (new) | cells, rows, and a translation as script text |
| `backend/app/engines/nscripter2/system_lua.py` (new) | the edits to the game's `system.lua` |
| `backend/app/engines/nscripter2/build.py` (new) | the patch's files, checked, in memory |
| `backend/app/engines/nscripter2/install.py` (new) | install, uninstall and the rollback |
| `backend/app/engines/nscripter2/game_files.py`, `adapter.py` | `META_FILE`, `game_state`, `past_our_install`; the adapter's calls |
| `backend/app/engines/base.py`, `backend/app/qc/rules.py`, `backend/app/api/lines.py`, `backend/app/patching.py` | the one per-engine switch and where it is read |
| `frontend/src/types.ts`, `components/lines/MessageWindow.tsx`, `LineCard.tsx` | the longest row, counted by the server |

---

### Task 1: Write texts back into a script

**Files:**
- Modify: `backend/app/engines/nscripter2/script.py`, `adapter.py` (`_message` uses `Text.source_hash`)
- Test: `backend/tests/engines/nscripter2/test_script.py`

**Interfaces:**
- Produces: `write_texts(data: bytes, texts: Iterable[Text]) -> bytes`, which puts each text on its own `line`;
  `Text.label: str | None = None`, a new last field: the label an answer jumps to, without `@`;
  `Text.source_hash -> str`, a property: today's sha256 of `tag\0raw`, moved from `adapter._message`.

- [x] **Step 1: Write the failing tests**

```python
SCRIPT = script("@s00", "　朝だ。", "[鮎/10000]「おはよう」", "wait 10", 'select "行く",@go,"やめる" , @stop ;"注",@x')


def texts(data):
    return [text for scene in read_scenes("02", data) for text in scene.texts]


def test_an_answer_knows_its_label():
    assert [t.label for t in texts(SCRIPT)] == [None, None, "go", "stop", "x"]


@pytest.mark.parametrize("data", [SCRIPT, SCRIPT.replace(b"\r\n", b"\n"), SCRIPT.removesuffix(b"\r\n")])
def test_unchanged_texts_write_the_same_bytes(data):
    assert write_texts(data, []) == write_texts(data, texts(data)) == data


def test_a_changed_text_changes_only_its_own_line():
    narration, speech, go, stop, note = texts(SCRIPT)
    new = [replace(narration, raw="　Morning."), replace(speech, tag="Ayu/10000", raw='"Hi."'), replace(stop, raw="No, stop")]
    assert write_texts(SCRIPT, new) == script(
        "@s00", "　Morning.", '[Ayu/10000]"Hi."', "wait 10", 'select "行く",@go,"No, stop" , @stop ;"注",@x')
```

`test_each_kind_of_line` compares whole `Text` values; add the labels there.

- [x] **Step 2: Run them and see them fail**

Run: `.venv/bin/python -m pytest tests/engines/nscripter2/test_script.py -q`
Expected: FAIL, `cannot import name 'write_texts'`.

- [x] **Step 3: Implement**

Split on `b"\n"` as `read_scenes` does and touch only the rows named by a text. A row keeps its `\r` when it has one. An
answer is replaced inside its own `_ANSWER` match, counted with the same iteration `_texts` uses. Never split on commas.

- [x] **Step 4: Run the engine's tests and see them pass**

Run: `.venv/bin/python -m pytest tests/engines/nscripter2 -q`
Expected: PASS. The source hashes in `test_adapter.py` must not change.

- [x] **Step 5: Commit** (`feat: NScripter2 scripts can be written back`)

---

### Task 2: A translation as script text

**Files:**
- Create: `backend/app/engines/nscripter2/english.py`
- Test: `backend/tests/engines/nscripter2/test_english.py`

**Interfaces:**
- Consumes: `exportable` from `app.engines.bgi.encoding`.
- Produces, all taking the stored translation, where a literal `[` is `[[`:
  - `cells(text: str) -> int`
  - `rows(text: str, width: int) -> list[str]`: the rows as a player sees them, hearts as `♥`; a word wider than `width`
    is a row of its own
  - `message(text: str, width: int) -> str`: the rows as the script gets them, joined with the two characters `\n`,
    hearts as `〓`
  - `answer(text: str) -> str`
  - `name(text: str) -> str`: a speaker name, which is plain text, not escaped

- [x] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize(("stored", "shown", "written"), [
    ("Yes♥\ufe0f no❤ so♡", ["Yes♥ no♥ so♥"], "Yes〓 no〓 so〓"),
    ("Q&A {x} C:\\d", ["Q＆A ｛x｝ C:＼d"], "Q＆A ｛x｝ C:＼d"),
    ("wait_ ", ["wait＿"], "wait＿"),
    ("she_ said", ["she_ said"], "she_ said"),
    ("a《b》c", ["ac"], "ac"),
    ("[[note] x", ["[note] x"], "[note] x"),
    ("café – x", ["cafe - x"], "cafe - x"),
    ("line\nbreak　x", ["line break x"], "line break x"),
    ("  ", [], ""),
    ("《あ》", [], ""),
])
def test_a_message(stored, shown, written):
    assert (rows(stored, 59), message(stored, 59)) == (shown, written)


@pytest.mark.parametrize(("stored", "width", "expected"), [
    ("aaaa bbbb", 9, ["aaaa bbbb"]),
    ("aaaa bbbb_", 9, ["aaaa", "bbbb＿"]),  # the wide mark no longer fits, and an overfull row stops the game
    ("[[note] abcd", 9, ["[note]", "abcd"]),  # text in brackets counts in full
    ("Q&A abc", 7, ["Q＆A", "abc"]),
    ("…… ab", 7, ["…… ab"]),
    ("…… ab", 6, ["……", "ab"]),
    ("♥♥ ab", 6, ["♥♥", "ab"]),
    ("an extraordinarily", 9, ["an", "extraordinarily"]),
])
def test_rows_are_wrapped_in_cells_after_the_replacements(stored, width, expected):
    assert rows(stored, width) == expected


def test_message_rows_are_joined_with_the_games_own_break():
    assert message("aaaa bbbb", 5) == "aaaa\\nbbbb"


@pytest.mark.parametrize(("stored", "expected"), [
    ('He said "go"; A/B & C\\D♥', "He said ”go”； A／B ＆ C＼D"),
    ("Yes\nno", "Yes no"), ("♥\ufe0f", ""), ("[[a] b", "[a] b"),
])
def test_an_answer(stored, expected):
    assert answer(stored) == expected


@pytest.mark.parametrize(("english", "expected"), [
    ('Nurse/"A" [B]\\&', "Nurse／”A” ［B］＼＆"), ("  Hospital  Nurse ", "Hospital Nurse"), (" ", ""),
])
def test_a_name(english, expected):
    assert name(english) == expected


def test_everything_written_can_be_stored():
    text = "".join(map(chr, range(32, 127))) + "♥❤♡"
    assert unstorable(message(text, 59) + answer(text) + name("".join(map(chr, range(32, 127))))) == []
```

- [x] **Step 2: Run them and see them fail**

Run: `.venv/bin/python -m pytest tests/engines/nscripter2/test_english.py -q`
Expected: FAIL, no module `english`.

- [x] **Step 3: Implement `english.py`**

The order for a message: drop `《…》`, `[[` to `[`, `exportable`, hearts with an optional U+FE0F to `♥`, `& { } \` to
`＆ ｛ ｝ ＼`, strip, a final `_` to `＿`, then split on white space and wrap greedily. In names and answers `"` becomes `”`:
the full-width quote `＂` cannot be stored.

- [x] **Step 4: Run the tests and see them pass** (the command of Step 2)

- [x] **Step 5: Commit** (`feat: NScripter2 text rules for English`)

---

### Task 3: QC and the preview count in cells

**Files:**
- Modify: `backend/app/engines/base.py`, `backend/app/engines/nscripter2/adapter.py`, `backend/app/qc/rules.py`,
  `backend/app/api/lines.py`
- Modify: `frontend/src/types.ts`, `frontend/src/components/lines/MessageWindow.tsx`,
  `frontend/src/components/lines/LineCard.tsx`, and the `Preview` fixtures (`src/test/factories.ts`,
  `NeedsYou.test.tsx`, `MessageWindow.test.tsx`, `frontend/e2e/layout.spec.ts`)
- Test: `backend/tests/test_qc.py`, `backend/tests/api/test_line_preview.py`, `MessageWindow.test.tsx`,
  `LineCard.test.tsx`

**Interfaces:**
- Consumes: `cells`, `rows`, `message`, `answer` from Task 2.
- Produces: `EngineAdapter.overflow_stops_game(cls) -> bool`, default `False`, `True` for NScripter2;
  `QcEnv.overflow_stops_game: bool = False`, filled by `qc_env`;
  the preview reply's new `longest_row: int` (cells for this engine, characters for the others).

- [x] **Step 1: Write the failing QC tests** in `test_qc.py`

```python
def _box_issues(text, *, width=9, rows=1, strict=True, line_type="narration"):
    env = QcEnv(chars_per_line=width, lines_per_box=rows, cp932=True, overflow_stops_game=strict)
    return [(i.rule, i.severity, i.message) for i in run_qc("あ", text, SAMPLE_CONFIG, [], env, line_type=line_type)]


@pytest.mark.parametrize(("text", "message"), [
    ("aaaa bbbb_", "Wraps to 2 lines, the box holds 1"),
    ("[[note] abcd", "Wraps to 2 lines, the box holds 1"),
    ("extraordinarily", "A word is 15 wide, a row holds 9"),
])
def test_text_that_would_stop_the_game_is_an_error(text, message):
    assert _box_issues(text) == [("BOX_OVERFLOW", "error", message)]


def test_text_that_fits_the_games_box_has_no_issue():
    assert _box_issues("aaaa bbbb") == _box_issues("Yes♥\ufe0f") == []


def test_the_width_of_an_answer_is_not_checked():
    assert _box_issues("aaaa bbbb cccc♥", line_type="choice") == []


def test_other_engines_keep_their_count_and_their_warning():
    assert _box_issues("aaaa bbbb_", width=10, strict=False) == []
    assert _box_issues("aaaa bbbb cccc", strict=False) == [("BOX_OVERFLOW", "warning", "Wraps to 2 lines, the box holds 1")]
    assert _box_issues("extraordinarily", strict=False) == []
    assert [rule for rule, *_ in _box_issues("Yes♥", strict=False)] == ["ENCODING"]


def test_the_environment_takes_the_switch_from_the_engine(db, project):
    assert qc_env(db).overflow_stops_game is False
    project.engine = "nscripter2"
    assert qc_env(db).overflow_stops_game is True
```

- [x] **Step 2: Write the failing preview tests** in `test_line_preview.py`, with `project.engine = "nscripter2"` and a
  box of 9 x 1, through `POST .../preview`:

| line type | typed | `lines` | `fits` | `longest_row` |
|---|---|---|---|---|
| narration | `Q&A ♥` | `["Q＆A ♥"]` | true | 7 |
| narration | `extraordinarily` | `["extraordinarily"]` | false | 15 |
| choice | `aaaa bbbb "cccc"` | `['aaaa bbbb ”cccc”']` | true | 18 |

  And for the Kirikiri project the file already uses: `[note] é` typed in a box of 46 x 3 gives `["[note] é"]`, true, 8.

- [x] **Step 3: Write the failing frontend tests**
  - `MessageWindow.test.tsx`: with `lines: ['Q＆A ♥']`, `longest_row: 7` and 59 x 5, the caption reads
    `Fits in 1 of 5 lines, longest row 7 of 59`. Drop the astral-character test: the server counts now.
  - `LineCard.test.tsx`: with `fits: false`, one row, `longest_row: 70` and 59 x 5, the text reads
    `Too long for the game window: a word is 70 wide, a row holds 59`. The existing text for too many rows stays.

- [x] **Step 4: Run them and see them fail**

Run: `.venv/bin/python -m pytest tests/test_qc.py tests/api/test_line_preview.py -q` and, in `frontend/`,
`npx vitest run src/components/lines`

- [x] **Step 5: Implement**

In `run_qc`, with the switch on, `ENCODING` checks `message(translation, width)` instead of the translation, and
`BOX_OVERFLOW` is skipped for a choice. `_preview` takes the line's type; a choice is one row, `answer(text)` (no row when
that is empty), and always fits. `longest_row` is a required field of `Preview`, and `MessageWindow` uses it for the
caption and the text size.

- [x] **Step 6: Run the tests and see them pass**: Step 4's commands, then `npm test`, `npm run build` and
  `npx playwright test e2e/layout.spec.ts`.

- [x] **Step 7: Commit** (`feat: QC and the preview measure NScripter2 text as the game draws it`)

---

### Task 4: The edits to `system.lua`

**Files:**
- Create: `backend/app/engines/nscripter2/system_lua.py`
- Modify: `backend/tests/engines/nscripter2/helpers.py`
- Test: `backend/tests/engines/nscripter2/test_system_lua.py`

**Interfaces:**
- Consumes: `MARKER` from `game_files.py`.
- Produces: `patch(data: bytes) -> bytes`;
  `UNKNOWN = "this game's system.lua is a version Tsumugi does not know"`, raised as `RuntimeError`.
- Helpers: `SYSTEM` grows from one line to the excerpt below, and `OLD_SYSTEM` is the same for the older version.

- [x] **Step 1: Write the excerpts** in `helpers.py`

```python
def system_lua(code="code", ptr="ptr", put="putflag", target="target", opt="opt") -> bytes:
    """The lines of `system.lua` that the edits look for. Not a working program."""
    return "\r\n".join([
        "local DIVISION=32",
        "\tlocal logtbl={tag=stag,text=stext}",
        "\t\tlocal fnt=font.create(opt.fp)",
        "\t\t\tFONT_PUT_CODE(tex,fnt,v,textx,opt.y,opt)",
        "\t\t\ttextx=textx+opt.px",
        "\t\ttextf=font.create(opt.fp)",
        f"\t\t\t\tFONT_PUT_CODE({target},textf,c,textx,texty,{opt})",
        f"\t\t\t\ttextx=textx+{opt}.px",
        "\t\t\t\tlocal kinsokunum=0",
        f"\t\t\t\t\t\tif {put} and h=={code}[{ptr}+kinsokunum] then flag=true end",
        f"\t\t\t\tif textx+kinsokunum*{opt}.px>={opt}.x+{opt}.w*{opt}.px then",
        "",
    ]).encode()


SYSTEM = system_lua()
OLD_SYSTEM = system_lua("textcode", "textptr", "textputflag", "texttarget", "textopt")
```

- [x] **Step 2: Write the failing tests**

```python
@pytest.mark.parametrize(("data", "code", "put", "target", "opt"), [
    (SYSTEM, "code[ptr+k]", "putflag", "target", "opt"),
    (OLD_SYSTEM, "textcode[textptr+k]", "textputflag", "texttarget", "textopt"),
])
def test_the_edits_fit_both_versions(data, code, put, target, opt):
    before, after = data.decode().split("\r\n"), patch(data).decode().split("\r\n")
    assert after[0] == MARKER
    assert [line for line in before if line not in after] == [
        "\t\t\tFONT_PUT_CODE(tex,fnt,v,textx,opt.y,opt)",
        "\t\t\ttextx=textx+opt.px",
        f"\t\t\t\tFONT_PUT_CODE({target},textf,c,textx,texty,{opt})",
        f"\t\t\t\ttextx=textx+{opt}.px",
        f"\t\t\t\tif textx+kinsokunum*{opt}.px>={opt}.x+{opt}.w*{opt}.px then",
    ]
    for line in (
        "\t\tlocal fnthalf=TSU_FONT(opt.fp)",
        "\t\t\tFONT_PUT_CODE(tex,TSU_IS(v,opt.fp) and fnthalf or fnt,v,textx,opt.y,opt)",
        "\t\t\ttextx=textx+TSU_PX(v,opt.px,opt.fp)",
        "\t\tTSU_F2=TSU_FONT(opt.fp)",
        f"\t\tif not {put} then",
        f"\t\t\t\tFONT_PUT_CODE({target},TSU_IS(c,{opt}.fp) and TSU_F2 or textf,c,textx,texty,{opt})",
        f"\t\t\t\ttextx=textx+TSU_PX(c,{opt}.px,{opt}.fp)",
        f"\t\t\t\tfor k=0,kinsokunum-1 do kinsokuw=kinsokuw+TSU_PX({code},{opt}.px,{opt}.fp) end",
        f"\t\t\t\tif textx+kinsokuw>={opt}.x+{opt}.w*{opt}.px then",
    ):
        assert after.count(line) == 1, line


@pytest.mark.parametrize("cut", range(11))
@pytest.mark.parametrize("data", [SYSTEM, OLD_SYSTEM])
def test_a_missing_line_is_refused(data, cut):
    lines = data.split(b"\r\n")
    del lines[cut]
    with pytest.raises(RuntimeError, match=UNKNOWN):
        patch(b"\r\n".join(lines))


@pytest.mark.parametrize("data", [SYSTEM + SYSTEM, SYSTEM + OLD_SYSTEM, b"\xff\xfe", b""])
def test_anything_else_is_refused(data):
    with pytest.raises(RuntimeError, match=UNKNOWN):
        patch(data)
```

- [x] **Step 3: Run them and see them fail**

Run: `.venv/bin/python -m pytest tests/engines/nscripter2/test_system_lua.py -q`

- [x] **Step 4: Implement `system_lua.py`** with this table. It was checked against all five games, so copy it as it is.
  Decode as UTF-8, take the first version whose `code[ptr+kinsokunum]` is in the text, apply each edit with `re.M`, and
  refuse unless each matches exactly once. The result is `MARKER`, a line end and the text.

```python
_VERSIONS = (("code", "ptr", "putflag"), ("textcode", "textptr", "textputflag"))
_NL = "\r\n"
_HELPERS = _NL.join([
    "TSU_HALF={}",
    'for i,v in ipairs(encoding.utf8_to_utf16(" !\\"#$%&\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\\\]^_`abcdefghijklmnopqrstuvwxyz{|}~")) do TSU_HALF[v]=true end',
    # Only a font with square letters is halved: the save screen's is narrow already.
    "function TSU_IS(c,fp) return TSU_HALF[c] and fp.width*4>fp.height*3 end",
    "function TSU_PX(c,px,fp) if TSU_IS(c,fp) then return px/2 end return px end",
    "function TSU_FONT(fp) local t={} for k,v in pairs(fp) do t[k]=v end t.width=fp.width/2 return font.create(t) end",
    ""])
# "\227\128\128" is the full-width space that keeps English narration from being read as a command.
_MESSAGE = _NL.join([
    '\tif stext and stext:sub(1,3)=="\\227\\128\\128" and (stext:byte(4) or 255)<128 then stext=stext:sub(4) end',
    '\tif stext then stext=stext:gsub("〓","❤") end',
    ""])
_BACKLOG = _NL.join([
    "\t\tTSU_F2=TSU_FONT(opt.fp)",
    "\t\tif not {put} then",
    "\t\t\tlocal tw,th=target:getsize()",
    "\t\t\tif opt.h>1 and opt.y+(opt.h-1)*opt.py+opt.fh+2>th then opt.py=math.floor((th-opt.y-opt.fh-2)/(opt.h-1)) end",
    "\t\tend",
    ""])
# Each edit: what it looks for, and what stands there afterwards (m: the match, v: the version's names).
_EDITS = (
    (r"^(local DIVISION=32)", lambda m, v: _HELPERS + m[1]),
    (r"^\tlocal logtbl=", lambda m, v: _MESSAGE + m[0]),
    (r"^\t\tlocal fnt=font\.create\(opt\.fp\)\r\n", lambda m, v: f"{m[0]}\t\tlocal fnthalf=TSU_FONT(opt.fp){_NL}"),
    (r"FONT_PUT_CODE\(tex,fnt,v,textx,opt\.y,opt\)\r\n(\t+)textx=textx\+opt\.px",
     lambda m, v: f"FONT_PUT_CODE(tex,TSU_IS(v,opt.fp) and fnthalf or fnt,v,textx,opt.y,opt){_NL}"
                  f"{m[1]}textx=textx+TSU_PX(v,opt.px,opt.fp)"),
    (r"^\t\ttextf=font\.create\(opt\.fp\)\r\n", lambda m, v: m[0] + _BACKLOG.replace("{put}", v[2])),
    (r"FONT_PUT_CODE\((target|texttarget),textf,c,textx,texty,(opt|textopt)\)",
     lambda m, v: f"FONT_PUT_CODE({m[1]},TSU_IS(c,{m[2]}.fp) and TSU_F2 or textf,c,textx,texty,{m[2]})"),
    (r"textx=textx\+(opt|textopt)\.px(\r\n\t+local kinsokunum=0)",
     lambda m, v: f"textx=textx+TSU_PX(c,{m[1]}.px,{m[1]}.fp){m[2]}"),
    (r"(\t+)if textx\+kinsokunum\*(opt|textopt)\.px>=",
     lambda m, v: f"{m[1]}local kinsokuw=0{_NL}"
                  f"{m[1]}for k=0,kinsokunum-1 do kinsokuw=kinsokuw+TSU_PX({v[0]}[{v[1]}+k],{m[2]}.px,{m[2]}.fp) end{_NL}"
                  f"{m[1]}if textx+kinsokuw>="),
)
```

- [x] **Step 5: Run the engine's tests and see them pass** (`tests/engines/nscripter2`)

- [x] **Step 6: Commit** (`feat: the system.lua edits that make NScripter2 draw English`)

---

### Task 5: Build

**Files:**
- Create: `backend/app/engines/nscripter2/build.py`
- Modify: `backend/app/engines/nscripter2/adapter.py` (`export_scripts`, `build_patch`), `game_files.py` (takes
  `META_FILE` from the adapter), `backend/app/patching.py` (`collect_exports`, `export_digest`)
- Test: `backend/tests/engines/nscripter2/test_build.py` (new), `backend/tests/test_patching.py`,
  `backend/tests/test_patch_state.py`, and the two tests that say Build is not there yet: `test_adapter.py`,
  `backend/tests/api/test_nscripter2_import_api.py`

**Interfaces:**
- Consumes: Task 1's `write_texts`, `Text.label`, `Text.source_hash`; Task 2's `cells`, `message`, `answer`, `name`;
  Task 3's `overflow_stops_game`; Task 4's `patch`.
- Produces: `patch_files(source: Path, messages: Mapping[str, list[ExportMessage]]) -> dict[str, bytes]`: every
  changed `NN.txt` and `system.lua` by file name, or `{}` when no line changes. `build/scripts/` holds exactly these, and
  `build/nscripter2-import.json` is a copy of the import record made at Build time.

- [x] **Step 1: Write the failing `collect_exports` tests** in `test_patching.py`, on an `nscripter2` project with a box
  of 9 x 5 and one accepted line each:

| line type | translation | exported body |
|---|---|---|
| dialogue | `aaaa bbbb♥` | `aaaa\nbbbb〓` (backslash and `n`) |
| choice | `Go "now"♥` | `Go ”now”` |
| narration | `《あ》` | empty |

  And `build` on a project with a `♥` line does not raise `UnencodableText`.

- [x] **Step 2: Extend the digest test** in `test_patch_state.py`: parametrize the record's file name too, so a change to
  `catsystem2-meta.json` counts for `catsystem2` only, and one to `nscripter2-import.json` for `nscripter2` only.

- [x] **Step 3: Write the failing adapter tests** in `test_build.py`. Import `make_game`'s game, `promote_source`, then
  call `export_scripts` and `build_patch` as `_build` does. Exports carry finished script text, as `collect_exports` makes
  it.

```python
# exports by (scene, ordinal): body, speaker
ENGLISH = {("02_s00", 0): ("Morning.", None), ("02_s00", 1): ('"Good\\nmorning."', "Nurse/A"),
           ("02_s01", 0): ("Go", None), ("02_s01", 1): ("Stop", None), ("02_s01", 3): ("…Night.", None)}


def test_each_line_is_written_where_it_was(project):
    patch = project.build(ENGLISH)
    assert patch == project.workdir / "build" / "scripts"
    assert files(patch) == {"system.lua": system_lua.patch(SYSTEM), "02.txt": script(
        "@s00", "　Morning.", '[Nurse／A/10000]"Good\\nmorning."', "@s01", 'select "Go",@a,"Stop",@b', "あ\\nい", "…Night.")}
    assert (patch.parent / META_FILE).read_bytes() == (project.workdir / "source" / META_FILE).read_bytes()
```

  Then, each its own test:
  - An empty body leaves the whole line as it was, its Japanese speaker included, even when the export names one.
  - `speaker=None` keeps the Japanese speaker and writes the text.
  - With a second script `03.txt` in the game and no line of it exported, the patch has no `03.txt`.
  - A rebuild with fewer lines leaves no script of the build before in `build/scripts`.
  - No export, or only empty bodies: `build_patch` raises `ValueError("nothing to export")` and there is no `system.lua`.
  - A wrong hash, an unknown scene and an ordinal past the end each raise `StaleExport` with the scene's name.
  - A body of six rows, and one row of 60 cells, each raise `ValueError` with this text:
    `1 line does not fit the game's text box of 59 characters by 5 rows. Set that size in Settings > Text box.` and, on the
    next line, `02_s00:0`. Two lines: `2 lines do not fit …`. Five rows of 59 pass, and so does an answer of 80 cells.
  - 21 such lines name 20 and end with `and 1 more`.
  - A speaker name of 56 cells raises `ValueError`:
    `1 line has a speaker name wider than the 55 characters the game's backlog holds. Shorten the name on Reference > Characters.`
    and, on the next line, `02_s00:1`. 55 pass. The limit is `w * 2 - 5` of the game's box.
  - A record with `"box": null` raises `ValueError`:
    `the game's 00.txt does not say how big its text box is, so Build cannot tell whether a line is safe`.
  - An unknown `system.lua` raises `RuntimeError` with `UNKNOWN`; a missing or damaged record raises `RuntimeError`
    `the import record is missing; import the game again`.
  - With `write_texts` replaced by one that drops a line, changes an untouched line, or loses a voice name, Build raises
    `RuntimeError("02.txt: the written script does not read back")`.
  - After every refusal above, `build/scripts` does not exist.

  In `test_nscripter2_import_api.py`, `test_build_says_it_is_not_there_yet` becomes `test_build_writes_the_patch_folder`:
  the same translated line, 200, and `build/scripts` holds `02.txt` and `system.lua`. In `test_adapter.py`,
  `test_part_one_does_not_build` keeps only its check that Install is refused.

- [x] **Step 4: Run them and see them fail**

Run: `.venv/bin/python -m pytest tests/engines/nscripter2 tests/api/test_nscripter2_import_api.py tests/test_patching.py tests/test_patch_state.py -q`

- [x] **Step 5: Implement**
  - `collect_exports`: with `adapter.overflow_stops_game()`, a message's body is `message(line.translation,
    chars_per_line)` and a choice's is `answer(line.translation)`.
  - `export_digest`: a small table of engine to record file name replaces the `catsystem2` test. CatSystem2's digest must
    not change.
  - `patch_files`: match scenes by name through `read_scenes` over every staged `NN.txt`; narration whose body starts
    with an ASCII character gets one full-width space in front; the name goes through `name()` and replaces only the part
    of the tag before `/`. Check sizes, write, read back (row count, untouched rows, and the texts equal to those meant,
    label included), and return. `export_scripts` clears `out_dir` and writes the files only when it has all of them.

- [x] **Step 6: Run the tests and see them pass** (the command of Step 4, then `tests/engines` and `tests/api`)

- [x] **Step 7: Commit** (`feat: Build for NScripter2 games`)

---

### Task 6: Install and uninstall

**Files:**
- Create: `backend/app/engines/nscripter2/install.py`
- Modify: `backend/app/engines/nscripter2/game_files.py`, `adapter.py` (calls into `install.py`; `NOT_BUILT` goes)
- Test: `backend/tests/engines/nscripter2/test_install.py` (new), `backend/tests/api/test_nscripter2_import_api.py`,
  `test_adapter.py` (what is left of `test_part_one_does_not_build` goes)

**Interfaces:**
- Consumes: `build/scripts/` and `build/nscripter2-import.json` from Task 5; `read_game_files`.
- Produces: `install(patch: Path, game_path: Path, installed: Mapping[str, str]) -> InstallResult` and
  `uninstall(game_path: Path, installed: Mapping[str, str]) -> None`;
  in `game_files.py`, `game_state(game: GameFiles) -> dict`, the record's `archives` and `loose` (the import writes its
  record with it), and `_past_our_install` made public as `past_our_install`.
- `InstallResult`: `name` is `"2 files"` (the number of patch files), `files` is what Part 1's import reads:
  `{name: hash of ours}`, plus `{name + ".tsumugi-orig": hash of the game's own}` where one was replaced. Names are lower
  case. `sha256` is `loose_install._manifest(files)`.

- [x] **Step 1: Write the failing tests.** A small `Game` class as in CatSystem2's `test_install.py`: import, build with
  one English line per script, `listing()` of name to hash, `install()`, `uninstall()`. "Unchanged" means `listing()` is
  the same as before the call.

  | Test | Expected |
  |---|---|
  | a game with everything in `00.ns2` | `02.txt` and `system.lua` added, nothing else changed; Uninstall gives the shipped folder back |
  | a loose game with `System.lua` and `02.txt` | both replaced under their own names, `System.lua.tsumugi-orig` and `02.txt.tsumugi-orig` hold the game's bytes and are in `files`; Uninstall gives the shipped folder back, names included |
  | a second install after a rebuild | ours replaced, the backups as they were, and Uninstall still restores |
  | a rebuild without `02.txt` (archived) and without `03.txt` (loose) | `02.txt` gone, `03.txt` the game's own again with no backup left, neither in `files` |
  | the archive grew; a new `01.ns2`; a new loose `05.txt`; a changed loose `root.lua` | `InstallConflict("the game's files changed; import the game again, then build")`, unchanged |
  | the game changed and was imported again after Build | the same refusal: the record in `build/` is the older one |
  | a loose `system.lua` with the marker and an empty record | `InstallConflict` naming `system.lua` and "did not install", unchanged |
  | a backup that is not the game's own file | `InstallConflict` naming it, unchanged |
  | an installed `02.txt` edited by hand | Install and Uninstall both raise `InstallConflict` naming `02.txt`, unchanged |
  | a backup deleted or edited while installed | Uninstall raises `InstallConflict` naming it, unchanged |
  | an added file already deleted, an original already put back | Uninstall finishes and gives the shipped folder back |
  | no `build/nscripter2-import.json` | `ValueError("build the patch again")` |

- [x] **Step 2: Write the failing rollback and order tests**

```python
@pytest.mark.parametrize("action", ["first install", "second install", "uninstall"])
def test_a_file_in_use_puts_everything_back(tmp_path, monkeypatch, action):
    game = Game(tmp_path, loose=LOOSE)
    if action != "first install":
        game.install()
        game.build("Changed.")
    before = game.listing()
    in_use(monkeypatch, "02.txt")  # os.replace raises PermissionError once for this target
    with pytest.raises(InstallConflict, match="could not change 02.txt: close the game and try again"):
        game.uninstall() if action == "uninstall" else game.install()
    assert game.listing() == before
```

  The same for a game with everything in `00.ns2`, where Uninstall only deletes: deleting `system.lua` raises
  `PermissionError` after `02.txt` is gone, the refusal names `system.lua`, and `02.txt` is back.

  English scripts must never stand without our `system.lua`, even if the computer stops halfway. Record the order of
  changes: Install changes `system.lua` before any script and removes dropped scripts last, and Uninstall changes
  `system.lua` last.

- [x] **Step 3: Write the failing API test** in `test_nscripter2_import_api.py`, following `test_build_install_reimport_and_uninstall` of CatSystem2: import,
  translate one message with a `♥` and one answer, Build (200), Install (200, name `2 files`), import again
  (`kept` 5, `orphaned` 0, readiness state `current`), Uninstall (204), folder as shipped. Then: a changed `root.lua` in
  the folder makes Install answer 409 with the text above, and a project box of 80 x 5 with a row of 70 letters makes
  Build answer 409 with a detail that starts with `1 line does not fit`.

- [x] **Step 4: Run them and see them fail**

Run: `.venv/bin/python -m pytest tests/engines/nscripter2 tests/api/test_nscripter2_import_api.py -q`

- [x] **Step 5: Implement `install.py`**
  - Everything is one list of `(path, new bytes or None to delete)`, worked out before any change. `_apply` keeps the
    bytes each path held before, writes beside the target and moves into place, and on any failure puts back what it
    changed, last first. An `OSError` becomes the "close the game" refusal.
  - Install reads the folder with `read_game_files(game_path, installed)`, turns `ImportFailed` into `InstallConflict`,
    and compares `game_state` with the record in `build/`. The backup's bytes are the ones `read_game_files` returned.
  - A script dropped from the patch and every file of an Uninstall go through one function that uses `past_our_install`.
    The two messages there end "then import"; end them "then try again", since Install and Uninstall now show them too.
  - Paths come from the folder's own listing when the file is there, so a name keeps its capitals. Only names that match
    `_SCRIPT_NAME` are ever touched.

- [x] **Step 6: Run the tests and see them pass** (Step 4's command, then `tests/test_patch_state.py` and `tests/api`)

- [x] **Step 7: Commit** (`feat: Install and Uninstall for NScripter2 games`)

---

### Task 7: Real games, full checks and docs

**Files:**
- Modify: `backend/tests/engines/nscripter2/test_real_game.py`
- Modify: the spec (status, and the `”` in names), this plan, `README.md`, `USAGE.md`, `docs/known-limits.md`,
  `AGENTS.md`, `docs/superpowers/plans/2026-10-23-master-plan.md`, `docs/handoff-detail.md`

- [x] **Step 1: Add `test_every_line_builds_and_installs`** for each game in `NSCRIPTER2_REAL_GAME`, on a copy of its
  root's `.ns2`, `.lua` and `.txt` files in a temporary folder. Copy, never link: the original must not change.
  - Import, `promote_source`, and give every message
    `It's [[one] & two… ♥ wait_` through `english.message` at the project's box, every answer `Go "now"; yes`
    through `english.answer`, and every speaker `Head Nurse`. A source of only spaces gets an empty body.
  - Export, build, install, import again (the same source hashes in the same order), uninstall, and compare the copy's
    listing with the one before.
  - Print the counts. A failure names a file and ordinal, never the game's text.

- [x] **Step 2: Run it on the five local games** (`.superpowers/nscr2-probe/games/`), one process per game at the same
  time. Expected counts, messages and answers: Gakuen 1,537 and 0, Koujou 2,440 and 2, Byoutou 2,798 and 0, Byoutou 2
  2,437 and 0, NDNL 2 4,656 and 6.

- [x] **Step 3: Commit the test** (`test: build and install NScripter2 games on a copy`)

- [x] **Step 4 (controller): Draw it.** Point `.superpowers/nscr2-probe/part2/games.py` at the product's `english`,
  `system_lua` and `write_texts`, and run it per game. First put the top-level loop of `patch_all.py` under a
  `__main__` guard: it rewrites files that parallel runs share. Expected for each: `read-back problems 0`, every row the same, `stopped 0`,
  `blank rows 0`.

- [x] **Step 5 (controller): Full checks.** Backend with `-n 8`, and beside it the frontend's `npm test`, `npm run build`
  and `npm run lint`; then `npm run e2e`. Only the nine known Siglus tests may fail.

- [x] **Step 6 (controller): Windows.** From a temporary folder there, with `GT_CONFIG_DIR` and `GT_WORKSPACE` in it, run
  the engine's tests with the five installed games in `NSCRIPTER2_REAL_GAME`. Compare each game folder's listing before
  and after, then delete the temporary folder.

- [x] **Step 7 (controller): One docs commit** (`docs: NScripter2 build, install and its limits`) after the final review.
  - README: the engine's row no longer says "import only so far".
  - `known-limits.md`: "NScripter2 (import)" becomes "NScripter2"; its first line goes, and the spec's "Limits to record"
    come in.
  - `AGENTS.md` and the master plan: the Part 2 entry with the spec's field check, and Part 1 corrected to pushed,
    deployed and field-checked on 2026-12-24.
