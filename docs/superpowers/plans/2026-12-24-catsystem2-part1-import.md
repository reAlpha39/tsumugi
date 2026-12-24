# CatSystem2 Part 1 (detection, key and import) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A CatSystem2 game can be added as a project, and Import raw scripts brings in every line and choice, ready to
translate, without changing the game folder.

**Architecture:** A new package `app/engines/catsystem2/` reads the game's `.int` archives and `.cst` scripts in Python,
with the key taken from the game's exe. The import runs as the streamed job Hibiki already uses, which is renamed and
shared. Build, Install and Uninstall are Part 2; until then Build answers with a plain message.

**Tech Stack:** Python 3.12 (FastAPI, SQLAlchemy), React + TypeScript, pytest, vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-24-catsystem2-engine-design.md` (approved 2026-12-24; Part 1 only)

**Branch:** `feat/catsystem2-import` from `main` (`7e36d1ef` or later), in a worktree: other sessions commit in this
checkout. The spec and this plan are not committed yet, so the branch's first commit adds both
(`docs: CatSystem2 spec and Part 1 plan`); without it the worktree does not hold them.

## Global Constraints

- Engine name `catsystem2`, label `CatSystem2`. `writes_cp932()` True, `plain_text()` True, `wraps_text()` False. In
  `ADAPTERS` it goes between `HibikiAdapter` and `AdvhdAdapter`.
- No new dependency and no new bundled tool. No game file, script text or key from a game goes into the repo; tests make
  their own archives, scripts and exes.
- The game folder is only read.
- Our own archives are marked by the seed `0x54534D47` in their `__key__.dat` entry (`OUR_KEY_SEED`).
- Message, choice, code and speaker rules are the spec's tables, exactly.
- Starting box for a new project: 80 characters, 2 lines, `cs2_normal_chars` 68.
- Build in Part 1 fails with `Build does not support CatSystem2 games yet.` (a `RuntimeError`, which the route returns
  as 424).
- Run backend tests from `backend/` with `.venv/bin/python -m pytest`, frontend from `frontend/`.
- Run `/verify` right before every commit that holds code; not before a commit of only docs or tests.
- Commit messages `<type>: <description>`. Never commit `tools/VNTextPatch/names.xml`.

## Review Focus

- A script text with full-width digits after a code (`$str20２人`): only ASCII digits belong to the code (Task 3).
- A re-import while a Tsumugi archive from a deleted project sits in the folder: skipped with a log line (Task 4).
- An update archive that cannot be opened: the import fails naming it, and does not quietly use the older script (Task 4).
- One damaged script among many: reported as unreadable, all others imported (Task 4).
- An owner who clears "Characters at normal size": the setting is removed and small text is never used (Task 6).

## File map

| File | Holds |
|---|---|
| `backend/app/engines/pe.py` (new) | reading resources out of an exe, embedded exes included; shared with Hibiki |
| `backend/app/engines/catsystem2/blowfish.py` (new) | the cipher |
| `backend/app/engines/catsystem2/kif.py` (new) | the `.int` archive: open, read, build, and the key search |
| `backend/app/engines/catsystem2/cst.py` (new) | the `.cst` script: strings, messages, choices, speakers |
| `backend/app/engines/catsystem2/markup.py` (new) | codes to the source text the pipeline sees |
| `backend/app/engines/catsystem2/adapter.py` (new) | detection and import |
| `backend/app/engines/import_log.py` (new) | `EventLog` and `ImportCancelled`, moved out of Hibiki's adapter |
| `backend/app/stream_import.py` (renamed from `hibiki_extract.py`) | the import job for both engines |
| `backend/tests/engines/catsystem2/` (new) | `helpers.py` and one test file per module |

---

### Task 1: Exe resources, shared

**Files:**
- Create: `backend/app/engines/pe.py`, `backend/tests/engines/test_pe.py`
- Modify: `backend/app/engines/hibiki/dat.py:141-262`

**Interfaces:**
- Produces: `pe_info`, `rva_to_offset`, `section_bytes` (today's `_pe_info`, `_rva_to_offset`, `_section_bytes`, moved
  unchanged), `read_resource(exe: bytes, type_name: str, name: str | None = None) -> bytes | None`,
  `embedded_images(exe: bytes) -> Iterator[bytes]`.

- [ ] **Step 1: Write the failing tests** in `test_pe.py`, with a local `make_pe(resources: dict[tuple[str, str], bytes]) -> bytes`
  that writes one `.rsrc` section (type, name, language 1041, data), after `hibiki/helpers.py` `_build_rsrc`.

```python
def test_a_named_resource_is_read():
    exe = make_pe({("KEY_CODE", "KEY"): b"abc", ("V_CODE2", "DATA"): b"defgh"})
    assert read_resource(exe, "V_CODE2", "DATA") == b"defgh"
    assert read_resource(exe, "V_CODE2") == b"defgh"  # no name: the type's first one
    assert read_resource(exe, "MISSING") is None

def test_bytes_that_are_not_an_exe_have_no_resource():
    assert read_resource(b"MZ" + bytes(100), "KEY_CODE") is None
    assert read_resource(make_pe({("KEY_CODE", "KEY"): b"abc"})[:300], "KEY_CODE") is None

def test_an_exe_inside_an_exe_is_found_after_the_outer_one():
    inner = make_pe({("KEY_CODE", "KEY"): b"abc"})
    outer = make_pe({("ICON", "A"): b"x"}) + b"MZ not an exe" + bytes(64) + inner
    images = list(embedded_images(outer))
    assert images[0] == outer and images[1] == inner and len(images) == 2
```

- [ ] **Step 2:** `.venv/bin/python -m pytest tests/engines/test_pe.py` → FAIL, no module `app.engines.pe`.
- [ ] **Step 3: Implement.** `read_resource` is `extract_rsrc_idi_arc`'s walk with the two names as parameters, compared
  without case. `embedded_images` yields `exe[pos:]` for each `MZ` whose header offset (uint32 at `pos + 0x3C`) points at
  `PE\0\0` inside the file; check that before slicing. In `dat.py`, `extract_rsrc_idi_arc(b)` becomes
  `read_resource(b, "ARC", "IDI_ARC")` and the three helpers are imported.
- [ ] **Step 4:** `.venv/bin/python -m pytest tests/engines/test_pe.py tests/engines/hibiki` → PASS.
- [ ] **Step 5: Commit** `refactor: share the exe resource reader between engines`.

---

### Task 2: The archive and its key

**Files:**
- Create: `backend/app/engines/catsystem2/__init__.py` (empty), `blowfish.py`, `kif.py`
- Test: `backend/tests/engines/catsystem2/__init__.py`, `helpers.py`, `test_kif.py`

**Interfaces:**
- Consumes: `read_resource`, `embedded_images` (Task 1).
- Produces, in `blowfish.py`: `Blowfish(key: bytes)` with `encrypt(data: bytes) -> bytes` and `decrypt(data: bytes) -> bytes`.
- Produces, in `kif.py`: `KifError(ValueError)`; `OUR_KEY_SEED = 0x54534D47`; `KEY_ENTRY = "__key__.dat"`;
  `Entry(name: str, offset: int, length: int)`; `Archive` with `path: Path`, `key_seed: int`, `entries: tuple[Entry, ...]`
  (without `__key__.dat`) and `read(entry: Entry) -> bytes`; `toc_seed(passphrase: bytes) -> int`;
  `open_archive(path: Path, seed: int) -> Archive`;
  `build_archive(files: Sequence[tuple[str, bytes]], seed: int, key_seed: int = OUR_KEY_SEED) -> bytes`;
  `find_seed(game_path: Path, scene: Path) -> tuple[int, str]` (the seed and the exe's name).
- Produces, in `helpers.py`: `REFERENCE` (below), `PASSPHRASE = b"TEST-1234567"`, `make_exe(passphrase=PASSPHRASE) -> bytes`,
  `write_archive(path, files: dict[str, bytes], *, passphrase=PASSPHRASE, key_seed=1) -> None`.

The formulas (all proven on four games; `M = 0xFFFFFFFF`):

```python
def toc_seed(passphrase):                 # over the decrypted V_CODE2 string
    s = M
    for c in passphrase:
        s ^= c << 24
        for _ in range(8):
            s = ((s << 1) ^ 0x04C11DB7 if s >> 31 else s << 1) & M
        s = ~s & M
    return s

def _first_mt(seed):                      # the 1998 generator: 69069 seeding, first output only
    x = []; seed &= M
    for _ in range(398):
        high = seed & 0xFFFF0000; seed = (69069 * seed + 1) & M
        x.append(high | seed >> 16); seed = (69069 * seed + 1) & M
    y = (x[0] & 0x80000000) | (x[1] & 0x7FFFFFFF)
    y = x[397] ^ (y >> 1) ^ (0x9908B0DF if y & 1 else 0)
    y ^= y >> 11; y ^= y << 7 & 0x9D2C5680; y ^= y << 15 & 0xEFC60000
    return (y ^ y >> 18) & M

A = b"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"; R = A[::-1]
# name shift for table index i: k = _first_mt(seed + i); shift = sum of k's four bytes, & 255
# letter at position p, decode: A[(R.index(c) - shift - p) % 52]; encode: R[(A.index(c) + shift + p) % 52]
# other bytes are unchanged; work on bytes, then decode the name as cp932
```

- File: `KIF\0`, uint32 count, 72-byte entries (`name[64]`, uint32 offset, uint32 length), then payloads. Offsets count
  from the start of the file.
- The entry named `__key__.dat` is stored in plain text. Its length field is the key seed; its offset field means nothing
  (write 0). The payload cipher is `Blowfish(struct.pack("<I", _first_mt(key_seed)))`.
- Entry `i` (counting `__key__.dat`): `offset, length = decrypt(pack("<II", (offset + i) & M, length))`; to encode,
  encrypt the pair and subtract `i` from the first word. The name uses `seed + i`.
- Exe key: `KEY_CODE` bytes XOR `0xCD` are the Blowfish key; `V_CODE2` decrypted up to its first NUL is the passphrase.
- Blowfish works on **little-endian** uint32 pairs and leaves the last `len % 8` bytes as they are. The key itself is mixed
  in big-endian words, repeated to length, as the standard says. Its tables are the fraction of pi: 18 words, then four
  boxes of 256. Compute them once at import instead of pasting 1,042 constants:

```python
def _pi_words(count):                     # the first `count` 32-bit words after pi's binary point
    guard = 64; bits = count * 32 + guard; one = 1 << bits
    def atan_inverse(x):
        term = total = one // x; k = 1
        while term:
            term //= x * x; k += 2
            total += -(term // k) if (k // 2) % 2 else term // k
        return total
    fraction = ((16 * atan_inverse(5) - 4 * atan_inverse(239)) - 3 * one) >> guard
    return [fraction >> 32 * (count - 1 - i) & 0xFFFFFFFF for i in range(count)]   # [0] is 0x243F6A88
```

- [ ] **Step 1: Write the failing tests** in `test_kif.py`.

```python
@pytest.mark.parametrize("key, plain, cipher", [
    (bytes(8), (0, 0), (0x4EF99745, 0x6198DD78)),
    (b"\xff" * 8, (M, M), (0x51866FD5, 0xB85ECB8A)),
])
def test_blowfish_matches_the_published_vectors(key, plain, cipher):
    assert struct.unpack("<II", Blowfish(key).encrypt(struct.pack("<II", *plain))) == cipher
    assert struct.unpack("<II", Blowfish(key).decrypt(struct.pack("<II", *cipher))) == plain

def test_the_reference_values_proven_on_real_games():
    assert [_first_mt(s) for s in (0, 1, 4357)] == [0x1C75C7C9, 0xD3F6B9E5, 0xAAE64AC3]
    assert toc_seed(b"ABC-12345678") == 0x94055B60

def test_an_archive_reads_back_what_was_built(tmp_path):
    files = [("00_01.cst", b"12345678abc"), ("Name_Ａ.cst", b""), ("x.fes", bytes(range(256)))]
    path = tmp_path / "a.int"; path.write_bytes(build_archive(files, 0x94055B60))
    archive = open_archive(path, 0x94055B60)
    assert [(e.name, archive.read(e)) for e in archive.entries] == files
    assert archive.key_seed == OUR_KEY_SEED
```

  The builder and the reader are written together, so a shared misreading would pass the round trip. `REFERENCE` pins the
  format from outside: the prototype whose archive the game loaded built it (made-up text, key seed 42).

```python
REFERENCE = zlib.decompress(base64.b64decode(
    "eNrz9nRjYGZgYIiPz06tjI/XS0ksYSAXaAFxaHG8gaFeblgImWbU9jIKPi1aeCdRr7g4hYF8cG1S+zOXVJ0HrJUrHAra1SxdXKv9"
    "fx7ZyqhadIH/f/+bvjMrZC6ICn7MW8dz05IxSvOuU+xPOzv+jR+8S2cYHPYtuuD5NdOdRf7+UzeJ1xeeMCo6Tf9rO1FrYZXHjbcT"
    "Z5uUHH7Katw17brGK/+Cz19VKn0MJi9ITEoGAPXvRcQ="))

def test_the_reference_archive_reads(tmp_path):
    path = tmp_path / "r.int"; path.write_bytes(REFERENCE)
    archive = open_archive(path, toc_seed(b"TEST-1234567"))        # 0x1A6A3018
    assert (archive.key_seed, [e.name for e in archive.entries]) == (42, ["Ab_01.cst", "z.fes"])
    assert archive.read(archive.entries[0])[:8] == b"CatScene"
    assert archive.read(archive.entries[1]) == b"12345678abc"

def test_the_reference_exe_key():
    key = bytes(c ^ 0xCD for c in bytes.fromhex("a6a8b499889e99"))
    assert Blowfish(key).decrypt(bytes.fromhex("237c8a6f515a51fbf0dbc16f6e486bfd")).split(b"\0")[0] == b"TEST-1234567"
```

  Also, one test each, asserting `KifError` and the words in brackets: a file without `KIF\0` ("not a CatSystem2
  archive"); a count larger than the file holds ("table is cut off"); an entry whose range ends past the file ("outside
  the file"); an archive with no `__key__.dat` ("has no key entry").

  For `find_seed`: a key in the second exe of the folder is found and that exe is named; a key only in an exe embedded in
  another is found; an exe with another game's key is passed over for the right one; no key at all raises `KifError` with
  exactly `no exe in the game folder holds this game's archive key`; a file named `x.exe` that is not an exe is ignored.

- [ ] **Step 2:** `.venv/bin/python -m pytest tests/engines/catsystem2/test_kif.py` → FAIL, module missing.
- [ ] **Step 3: Implement.** `open_archive` reads only the table; `read` opens the file and seeks (an update archive can be
  366 MB). `find_seed` tries every root `.exe` by name order and every image in it, and accepts a seed when more than half
  of `scene.int`'s names end in `.cst` without case.
- [ ] **Step 4:** the same command → PASS.
- [ ] **Step 5: Commit** `feat: read and build CatSystem2 archives`.

---

### Task 3: The script

**Files:**
- Create: `backend/app/engines/catsystem2/cst.py`, `markup.py`
- Test: `backend/tests/engines/catsystem2/test_cst.py`, `test_markup.py`; add to `helpers.py`

**Interfaces:**
- Produces, in `markup.py`: `UnknownMarkup(ValueError)`, `to_plain(text: str) -> tuple[str, tuple[str, ...]]`.
- Produces, in `cst.py`: `CstError(ValueError)`; `String(type: int, text: str)`;
  `read_strings(data: bytes) -> list[String]`;
  `Message(kind: Literal["message", "choice"], speaker: str | None, pieces: tuple[tuple[int, str], ...])` where the int is
  the string's index, with properties `raw: str` (pieces joined), `source: str` (`to_plain(raw)[0]`) and
  `source_hash: str`; `read_messages(data: bytes) -> list[Message]`; `speaker_tag(speaker: str | None) -> str | None`;
  `shown_name(speaker: str | None) -> str | None`.
- Produces, in `helpers.py`: `make_cst(strings: list[tuple[int, str]], *, compress: bool = True) -> bytes`.

File layout: `CatScene`, uint32 compressed length, uint32 plain length, then the body (zlib; stored as it is when the
compressed length is 0). Body: uint32 `body length - 16`, block count, offset-table offset, string offset (both counted
from byte 16), the blocks, one uint32 per string counted from the start of the string area, then each string as a flag byte (`0x01`), a type byte, cp932 text, NUL.

- [ ] **Step 1: Write the failing tests.** In `test_markup.py`:

```python
@pytest.mark.parametrize("raw, view, tokens", [
    ("「はい。」\\@", "「はい。」", ()),
    ("前半。\\n後半", "前半。\n後半", ()),
    ("まだ\\@\\n", "まだ", ()),                                   # an outer break is dropped
    ("[渚沙/なぎさ]が来た", "渚沙《なぎさ》が来た", ()),
    ("[渚沙/]が来た", "渚沙が来た", ()),
    ("俺は$str10$str20です", "俺は[T0][T1]です", ("$str10", "$str20")),
    ("$str20２人", "[T0]２人", ("$str20",)),                       # full-width digits are text
    ("\\fll\\c0xff9875ef;忘れて！\\fn」", "[T0][T1]忘れて！[T2]」", ("\\fll", "\\c0xff9875ef;", "\\fn")),
    ("\\f35「み」", "[T0]「み」", ("\\f35",)),
    ("「Ａ」\\n\\w0;「Ｂ」", "「Ａ」[T0]「Ｂ」", ("\\n\\w0;",)),
    ("ください……♪]", "ください……♪]", ()),                         # a bracket with no partner is text
    ("あ[い", "あ[[い", ()),                                       # the app stores a literal [ as [[
])
def test_codes_become_the_source_text(raw, view, tokens):
    assert to_plain(raw) == (view, tokens)

@pytest.mark.parametrize("raw", ["\\x1;あ", "\\$39;あ", "[word]", "あ《い》"])
def test_unknown_markup_is_refused_with_the_text(raw):
    with pytest.raises(UnknownMarkup):
        to_plain(raw)
```

  In `test_cst.py`, first the script inside `REFERENCE`: its messages are `("りんか", "「なにが！？どう」")` and
  `(None, "雪だ。")` as `(speaker, source)`. Then (`T`, `N`, `W`, `C` are types `0x20`, `0x21`, `0x02`, `0x30`):

```python
def test_pieces_up_to_a_click_are_one_message():
    data = make_cst([(N, "聖"), (T, "「うん、おはよ。\\@"), (C, "wait 100"), (T, "今日も寒いねぇ……」"), (W, ""),
                     (T, "雪だ。"), (T, ""), (W, "")])
    a, b = read_messages(data)
    assert (a.kind, a.speaker, a.pieces) == ("message", "聖", ((1, "「うん、おはよ。\\@"), (3, "今日も寒いねぇ……」")))
    assert a.source == "「うん、おはよ。今日も寒いねぇ……」"
    assert (b.speaker, b.source) == (None, "雪だ。")               # the speaker does not carry over

def test_choices_follow_fselect_only():
    data = make_cst([(C, "fselect"), (C, "0 00_08_1 神宮の様子を見に行く"), (C, "1 00_08_2 Yes, go"), (C, "wait 1"),
                     (C, "0 00_08_1 これは選択肢ではない")])
    assert [(m.kind, m.source) for m in read_messages(data)] == [
        ("choice", "神宮の様子を見に行く"), ("choice", "Yes, go")]

def test_a_message_with_nothing_to_show_is_left_out():
    assert read_messages(make_cst([(T, "\\@"), (W, ""), (T, "\\n"), (W, "")])) == []

def test_the_hash_follows_the_speaker_and_the_pieces():
    def h(*s): return read_messages(make_cst(list(s)))[0].source_hash
    base = h((N, "聖"), (T, "ああ"), (W, ""))
    assert base == h((N, "聖"), (T, "ああ"), (W, ""))
    assert base != h((N, "渚沙"), (T, "ああ"), (W, ""))
    assert base != h((N, "聖"), (T, "あ"), (T, "あ"), (W, ""))

@pytest.mark.parametrize("raw, tag, shown", [
    ("りんか", "りんか", None), ("りんか＠？？？", "りんか", "？？？"), ("りんか＠巫女", "りんか", "巫女"),
    ("$str20", "主人公", None), (None, None, None), ("", None, None),
])
def test_speakers(raw, tag, shown):
    assert (speaker_tag(raw), shown_name(raw)) == (tag, shown)
```

  Also: `0x03` ends a message like `0x02`; text with no final click is still a message; an uncompressed script reads the
  same as a compressed one; and `CstError` for a wrong header, damaged zlib data, an offset outside the body, a string
  with no NUL, and bytes that are not cp932.

- [ ] **Step 2:** `.venv/bin/python -m pytest tests/engines/catsystem2` → FAIL on the new files.
- [ ] **Step 3: Implement.** Order inside `to_plain`: refuse `《》`; ruby `\[([^\[\]/]+)/([^\[\]/]*)\]`; refuse any
  remaining `[...]` pair; write a lone `[` as `[[`; codes
  `\\n\\w[0-9]+;|\\f(?:n|ss?|ll?|[0-9]+)|\\c0x[0-9A-Fa-f]{8};|\$str[0-9]+` to `[Tn]`; drop `\@`; `\n` to a line break and
  strip outer ones; refuse any `\` left. A choice is `([0-9]+) (\S+) (.+)` in the run of `0x30` strings right after
  `fselect`; its one piece is `(index, text)`. `source_hash` is `sha1` over
  `json.dumps([kind, speaker, [text of each piece]], ensure_ascii=False)`. A speaker containing `$str` gives `主人公`.
- [ ] **Step 4:** the same command → PASS.
- [ ] **Step 5: Commit** `feat: read CatSystem2 scripts`.

---

### Task 4: Detection and import

**Files:**
- Create: `backend/app/engines/catsystem2/adapter.py`, `backend/app/engines/import_log.py`
- Modify: `backend/app/engines/__init__.py`, `backend/app/engines/hibiki/adapter.py:71-100`,
  `backend/tests/test_patching.py:190-203,349-358`
- Test: `backend/tests/engines/catsystem2/test_adapter.py`, `test_real_game.py`; add to `helpers.py`;
  `CATSYSTEM2_REAL_GAME` in `local.env.example` and in `tools/README.md`'s `local.env` example

**Interfaces:**
- Consumes: Tasks 2 and 3.
- Produces: `CatSystem2Adapter`; `META_FILE = "catsystem2-meta.json"`; `import_log.EventLog(on_event=None)` with `.events`
  and `.add(kind, message, *, decision=False, data=None)`; `import_log.ImportCancelled`. `hibiki/adapter.py` imports both
  (`EventLog as _EventLog`), so its own tests keep passing unchanged.
- `import_scripts` takes Hibiki's keyword arguments `on_event`, `cancelled`, `installed_files` (the last one unused here).
- `source.new/` holds each imported script as the game has it, at its archive name, and `META_FILE`:
  `{"seed": int, "exe": str, "archives": [{"name": str, "size": int}, ...]}` with every archive read. Part 2 reads both.
- Produces, in `helpers.py`: `write_game(folder, scripts: dict[str, bytes], updates: dict[str, dict[str, bytes]] = {}) -> Path`
  (`scene.int`, the updates and `game.exe`).

- [ ] **Step 1: Write the failing tests** in `test_adapter.py`. `settings` is a fixture in this file, `load_settings()`; `line(text)`
  is a script with one message, `sources(result)` every `source_raw`.

```python
def test_a_folder_with_a_kif_scene_archive_is_catsystem2(tmp_path, settings):
    game = write_game(tmp_path / "g", {"a.cst": LINE})
    (game / "scene.int").rename(game / "SCENE.INT")
    assert isinstance(detect(settings, game), CatSystem2Adapter)
    (game / "game.exe").unlink()
    assert detect(settings, game).engine_name() == "catsystem2"   # a missing key is the import's to report
    (game / "SCENE.INT").write_bytes(b"other")
    assert detect(settings, game) is None

def test_lines_choices_and_the_record(tmp_path, settings):
    game = write_game(tmp_path / "g", {"a.cst": SCENE, "empty.cst": make_cst([(C, "wait 1")])})
    result = run_import(settings, game, tmp_path / "w")            # a local helper around import_scripts
    assert [f.relative_path for f in result.files] == ["a.cst"]
    assert [(m.ordinal, m.line_type, m.speaker_raw, m.source_raw) for m in result.files[0].messages] == [
        (0, "dialogue", "りんか", "「なにが！？」"), (1, "narration", None, "雪だ。"), (2, "choice", None, "行く")]
    assert (tmp_path / "w/source.new/a.cst").read_bytes() == SCENE
    meta = json.loads((tmp_path / "w/source.new" / META_FILE).read_text("utf-8"))
    assert meta == {"seed": toc_seed(PASSPHRASE), "exe": "game.exe",
                    "archives": [{"name": "scene.int", "size": (game / "scene.int").stat().st_size}]}

def test_a_later_update_replaces_a_script_of_the_same_name(tmp_path, settings):
    game = write_game(tmp_path / "g", {"a.cst": line("古い")},
                      {"UPDATE01.INT": {"A.cst": line("中")}, "update10.int": {"a.cst": line("新しい")}})
    assert sources(run_import(settings, game, tmp_path / "w")) == ["新しい"]

def test_our_own_archives_are_never_read_as_the_source(tmp_path, settings): ...
    # recorded: exclude_archives=frozenset({"update05.int"}) skips it, in any letter case
    # unrecorded: an update05.int built with OUR_KEY_SEED is skipped, and a log line holds "update05.int"
    # in both cases the Japanese is read and update05.int is not in the record's archives

def test_one_damaged_script_does_not_stop_the_rest(tmp_path, settings): ...
    # {"a.cst": line("あ"), "b.cst": b"CatScene broken", "c.cst": line("[word]")}
    # files == ["a.cst"], unreadable == ["b.cst", "c.cst"], and one "guard" event names both with their reasons
```

  Also: an update archive that is not a `KIF` file raises `ImportFailed` naming it; no key raises `ImportFailed` with the
  Task 2 message; a game with no line at all raises `ImportFailed("", 0, "no script with any text found")`; `りんか＠巫女`
  and `りんか＠？？？` give one info event that holds `巫女` and not `？？？`; a cancelled import raises `ImportCancelled` and leaves no
  `source.new`; importing twice gives equal ordinals and hashes;
  the event log holds `found game executable game.exe`; `export_scripts` raises
  `RuntimeError("Build does not support CatSystem2 games yet.")`.

  In `test_patching.py`: add `CatSystem2Adapter` to the `writes_cp932` test (True) and to the `plain_text` list (True), and
  make the `wraps_text` assertion exclude it beside Siglus.

- [ ] **Step 2:** `.venv/bin/python -m pytest tests/engines/catsystem2/test_adapter.py tests/test_patching.py` → FAIL.
- [ ] **Step 3: Implement.** `identify` finds `scene.int` without case and checks its first four bytes; it never raises.
  Updates match `(?i)update[0-9]{2}\.int`, in number order. `is_sidecar` True, `patch_filename` `"patch.int"`,
  `nothing_to_extract` `"Dump by playing and Let an agent extract are Kirikiri's; a CatSystem2 game's scripts are read
  directly from its archives"`. Refuse an unsafe entry name with Hibiki's `_stage_script` check. Every 50 scripts log
  `parsed N/M scripts` and poll `cancelled`. Once the key is found, log `found game executable <name>`. The shown-name event reads
  `Names shown instead of a speaker's own: 巫女. Add them to the glossary to translate them in the name box.`
  `build_patch` and `install_patch` raise the same `RuntimeError` as the export. `uninstall_patch` returns when nothing is
  recorded, because the Uninstall route calls it even then and does not catch a `RuntimeError`; test both.
- [ ] **Step 4:** the same command, then `.venv/bin/python -m pytest tests/engines` → PASS.
- [ ] **Step 5: Commit** `feat: detect and import CatSystem2 games`.
- [ ] **Step 6: Write the real-game tests**, run once per folder in `CATSYSTEM2_REAL_GAME` (several split by `;`), skipped
  when it is unset. For each game, with writes only in `tmp_path`: `detect` gives `CatSystem2Adapter`; the import has
  `unreadable == []`; `tags.mask(source, ParserConfig())` accepts every source text, with exactly its `[Tn]` tokens as
  tags; and for every script, the messages' and choices' `raw`, joined, equals the bundled VNTextPatch's `message` values
  joined, after removing `\@`, `\n`, CR and LF from both (its wrap width set to 1,000,000 in a copy of the tool folder).
  Skip the last one when VNTextPatch cannot run on this OS. Measured 2026-12-24 with these rules: 0 problems in 123,100
  texts, 0 of 2,846 scripts different.
- [ ] **Step 7: Real games on the Windows box,** with the branch in its own folder there, never in the owner's running
  checkout, and `GT_CONFIG_DIR` and `GT_WORKSPACE` in a temp folder. This comes before the tasks that build
  on the reader, so a wrong format rule stops here. Expected, from the measurement of 2026-12-24:

| Game | Scripts | Files with lines | Messages | Choices | Unreadable |
|---|---|---|---|---|---|
| 約束の夏、まほろばの夢 | 186 | 120 | 32,925 | 4 | 0 |
| アマカノ+ | 1,565 | 1,140 | 34,495 | 20 | 0 |
| アマカノ PerfectEdition | 1,017 | 322 | 43,131 | 0 | 0 |
| 黒獣外伝 | 78 | 76 | 12,525 | 0 | 0 |

- [ ] **Step 8: Commit** `test: check CatSystem2 import against real games`.

---

### Task 5: The import job

**Files:**
- Rename: `backend/app/hibiki_extract.py` → `backend/app/stream_import.py`
- Modify: `backend/app/api/extract.py:8,83-102`, `backend/app/api/projects.py:25,383-385,457-458`,
  `backend/tests/api/test_hibiki_extract_job_api.py`
- Test: `backend/tests/api/test_catsystem2_import_api.py`

**Interfaces:**
- Produces: `start_stream_import(ctx, settings) -> int` and `run_stream_import(ctx, settings, job_id) -> None`, today's two
  functions renamed, body unchanged. The job row (`stage="extract"`, method `cxdec`) stays as it is.

- [ ] **Step 1: Write the failing tests** in `test_catsystem2_import_api.py`, with a fixture like the Hibiki file's.

```python
def test_the_job_imports_the_lines_and_a_second_run_keeps_them(catsystem2, ctx_for, db_for, app): ...
    # after run 1: Job.status == "done"; summary["import"]["new"] == 3; the event log holds "found game executable game.exe"
    # set one line's translation, run again: summary["import"] has kept 3, new 0, orphaned 0, and the translation is there

def test_a_lan_device_without_host_actions_may_start_it(catsystem2, lan_client): ...   # 201
def test_stop_imports_nothing(catsystem2, ctx_for, db_for, app, monkeypatch): ...      # as the Hibiki test; 0 lines
def test_build_says_it_is_not_there_yet(catsystem2, client, ctx_for, db_for, app): ...
    # import, translate and accept one line, POST /patch/build → 424, "Build does not support CatSystem2 games yet."
```

- [ ] **Step 2:** `.venv/bin/python -m pytest tests/api/test_catsystem2_import_api.py` → FAIL (409, no job for the engine).
- [ ] **Step 3: Implement.** `git mv`, rename the two functions and their uses, `if engine in ('hibiki', 'catsystem2')` in
  the route, and `isinstance(adapter, (HibikiAdapter, CatSystem2Adapter))` for the hooks. Update the comments that say
  "hibiki import job".
- [ ] **Step 4:** `.venv/bin/python -m pytest tests/api tests/engines/hibiki -n auto` → PASS, apart from failures `main`
  already has (AGENTS.md lists them).
- [ ] **Step 5: Commit** `feat: import CatSystem2 games as a streamed job`.

---

### Task 6: The text box

**Files:**
- Modify: `backend/app/engines/kirikiri/ks_parser.py` (`_CHECKS`, `ParserConfig`, `to_dict`), `backend/app/projects.py:69-78`,
  `frontend/src/components/settings/parser/parserKeys.ts` (`EXTRACTION_KEYS`),
  `frontend/src/pages/settings/TextBoxPage.tsx`
- Test: `backend/tests/engines/test_parser_keys_schema.py`, `backend/tests/api/test_catsystem2_import_api.py`,
  `frontend/src/pages/settings/TextBoxPage.test.tsx`

**Interfaces:**
- Produces: `ParserConfig.cs2_normal_chars: int | None` (20 to 200, a bool refused, written only when set). Part 2 reads it.

- [ ] **Step 1: Write the failing tests.** Copy `test_bgi_default_font_size_is_checked_and_written_only_when_set` for
  `cs2_normal_chars` with good value 68 and bad values `0, 19, 201, "68", True`. In the API test: a new CatSystem2 project
  has `chars_per_line` 80, `lines_per_box` 2 and `parser_config` `{"cs2_normal_chars": 68}`; a new Hibiki project still has
  60, 3 and `{}`. In `TextBoxPage.test.tsx`, with engine `catsystem2`: the field `Characters at normal size` shows 68 and
  `Default font size` is absent; saving 70 sends `parser_config: { cs2_normal_chars: 70 }`; clearing it sends
  `parser_config: {}`; 10 shows `Characters at normal size must be a whole number from 20 to 200.` and sends nothing; no
  Parser card is shown.
- [ ] **Step 2:** run the three files → FAIL.
- [ ] **Step 3: Implement.** In `TextBoxSection`, replace `hasFontSize` with one optional field chosen by engine,
  `{ key, label, min, max, name }`: `bgi_default_font_size`, `Default font size`, 8 to 200, and `cs2_normal_chars`,
  `Characters at normal size`, 20 to 200. BGI's texts stay as they are. Let the row wrap (`flex-wrap`). In `projects.py`, a
  module constant maps `catsystem2` to its starting values and `create_project` spreads it into `Project(...)`.
- [ ] **Step 4:** run them again → PASS. Then `npx vitest run src/pages/settings` → PASS.
- [ ] **Step 5: Commit** `feat: text box settings for CatSystem2 games`.

---

### Task 7: The engine's name in the app

**Files:**
- Modify: `frontend/src/context.ts`, `frontend/src/components/projects/projectList.ts:26-34`,
  `frontend/src/components/projects/GetScriptsPanel.tsx:362,372`, `frontend/src/pages/PatchPage.tsx:26`,
  `frontend/src/pages/settings/GamePage.tsx:84`, `frontend/e2e/layout.spec.ts`
- Test: `context.test.ts`, `projectList.test.ts`, `GetScriptsPanel.test.tsx`, `PatchPage.test.tsx`, `engineCopy.test.tsx`

**Interfaces:**
- Produces: `importsDirectly(engine: string): boolean` in `context.ts`, true for `hibiki` and `catsystem2`. It replaces the
  `=== 'hibiki'` checks in `PatchPage`, `GamePage` and `GetScriptsPanel`.

- [ ] **Step 1: Write the failing tests:** `extractsByJob('catsystem2')` and `importsDirectly('catsystem2')` are true,
  `importsDirectly('bgi')` is false; `ENGINE_LABELS.catsystem2` is `CatSystem2`; `GetScriptsPanel` with `catsystem2` shows
  the button `Import raw scripts` and exactly
  `Reads the game's executable and .int archives directly and imports each .cst script, without running or changing the game.`;
  a stale build links to `Import again`; the Raw scripts folder help reads
  `Not used for CatSystem2: scripts are read directly from the game folder.` and Hibiki's stays as it is.
- [ ] **Step 2:** `npx vitest run src/context.test.ts src/components/projects src/pages` → FAIL on the new cases.
- [ ] **Step 3: Implement**, the help text from `ENGINE_LABELS[engine]`. In `layout.spec.ts`, add
  `the CatSystem2 text box fits`: the route override used by the parser-blocks test with `engine: 'catsystem2'` and
  `cs2_normal_chars: 68`, at 390, 896 and 1440 px in both themes, no sideways overflow and the third field visible.
- [ ] **Step 4:** the same command → PASS; `npm run build` and `npm run lint` → clean apart from the three existing
  warnings; `npx playwright test e2e/layout.spec.ts -g "text box"` → PASS.
- [ ] **Step 5: Commit** `feat: name CatSystem2 in the app`.

---

### Task 8: Docs and the full check

**Files:**
- Modify: `README.md:17-27`, `docs/known-limits.md`

**Interfaces:** consumes everything above.

- [ ] **Step 1: Docs.** README row: CatSystem2, `` `.cst` in `.int` ``, `import only so far`. `known-limits.md` section
  "CatSystem2 (import)": the player's name stays as typed in the game (default 須賀川 勇希 in both アマカノ games); the box
  check counts `$str` codes as no characters and ignores the row a second voice starts; `\fl` lines hold fewer characters;
  starting box values come from one game; scene titles and menu text are not imported; Build and Install are not there yet.
- [ ] **Step 2: Full checks,** started together: `.venv/bin/python -m pytest -n auto`, `npm test`, then `npm run build`,
  `npm run lint`, `npm run e2e`. Expected: only failures `main` has too; name each one. Then run
  Task 4's Step 7 once more on the finished branch.
- [ ] **Step 3: Commit** `docs: CatSystem2 import and its limits`.

## After the plan

A whole-branch review, then the owner's field check, which needs the branch deployed: create a project on 約束の夏 and on
アマカノ PerfectEdition, run Import raw scripts and compare the counts above, Stop one import, import again and see every
line kept, and look at Settings > Text box and Game in Light and Dark at 896 and 1440 px. Merge, push and deploy only with
the owner's OK. At merge, update AGENTS.md. Part 2 gets its own plan after the two in-game test patches.
