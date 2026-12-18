# Kinship addresses and shortened-name nicknames Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Reference scan proposes kana kinship addresses such as 月ねえ, and a shortened given name plus a suffix belongs to its character, so it shows under that character's Nicknames.

**Architecture:** `candidates.py` gains a `KINSHIP` tuple and a second address regex whose matches join the existing `address` kind. `person_names.py` strips the kinship suffixes and gains `nickname_owners` (a one-owner, given-name-prefix rule) and `all_owners`; only `owners_of` and the scan proposal's `category` read `all_owners`, while `name_kind` and `name_term_filter` keep reading `owners`.

**Tech Stack:** Python 3.12+, pytest, SQLAlchemy models (`Character`, `GlossaryEntry`, `Proposal`).

**Spec:** `docs/superpowers/specs/2026-12-18-kinship-nicknames-design.md`

## Global Constraints

- Run backend tests from the worktree's `backend/` with the main checkout's venv: `/Users/spica/code/oss/game-translator/backend/.venv/bin/python -m pytest ...` (the worktree has no venv).
- `KINSHIP` is exactly, in this order: `("ねえちゃん", "ねぇちゃん", "ねーちゃん", "ねえさん", "ねぇさん", "ねーさん", "ねえさま", "ねぇさま", "にいちゃん", "にぃちゃん", "にーちゃん", "にいさん", "にぃさん", "にーさん", "にいさま", "にぃさま", "ねえ", "ねぇ", "ねー")`. No bare にい, にぃ, にー.
- Kinship prefix: kanji `[一-鿿々]{1,4}` or katakana `[ァ-ヴー]{2,6}`; never hiragana; no lookahead.
- `owners()`, `name_kind`, `name_term_filter`, `tag_person_rows`, `family_detect`, `family_names`, `name_part`, `expected_english` and the frontend do not change.
- Never open a live project database (`open_db`) from a script; tests use their fixtures only.
- Commit messages `<type>: <description>`. Do not push.

## Review Focus

1. **Everyday word plus honorific landing on a character** (神様 with 神崎 真, 姉さん with 姉崎 雪): expect no owner, because the stem must prefix a given name. Pinned in Task 2.
2. **Two characters sharing a stem** (月子 and 月美): expect no owner rather than both. Pinned in Task 2.
3. **Group speaker holding the given name** (ナナ・月子 beside 深山 ナナ and 久保寺 月子): expect 月子 alone to own 月ねえ. Pinned in Task 2.
4. **に + verb of い after a kanji** (別にいい, 中にいっぱい, 海にいく, 中にいた): expect no candidate. Pinned in Task 1.
5. **A full given name plus a kinship suffix** (月子ねえ): expect `owners` to find it as an address and `name_term_filter` to drop it, so the scan proposes nothing new for it. Pinned in Task 2.

---

### Task 1: The scan finds kinship addresses

**Files:**
- Modify: `backend/app/translation/candidates.py` (constants near `HONORIFICS`, `_ADDRESS`; `_collect_terms`)
- Test: `backend/tests/translation/test_candidates.py`

**Interfaces:**
- Produces: `KINSHIP: tuple[str, ...]` in `app.translation.candidates` (Task 2 imports it).

- [ ] **Step 1: Write the failing tests** (append to `test_candidates.py`; `add_lines`, `SAMPLE_CONFIG`, `NO_NAMES` are already imported there)

```python
def _terms(db, text, n=5, is_name=NO_NAMES):
    lines = add_lines(db, [("a.ks", text, None)] * n)
    return {c.term: c for c in find_candidates(lines, SAMPLE_CONFIG, is_name, set())[0]}


def test_a_kanji_stem_with_a_kinship_suffix_is_an_address(db):
    found = _terms(db, "「月ねえ、待って」")
    assert "address" in found["月ねえ"].kinds and found["月ねえ"].count == 5


def test_a_kinship_address_before_a_particle_is_found(db):
    assert "月ねえ" in _terms(db, "月ねえに聞く")


def test_a_long_kinship_form_is_found_whole(db):
    found = _terms(db, "「月ねえちゃん」")
    assert "月ねえちゃん" in found and "ねえちゃん" not in found


def test_a_katakana_stem_takes_a_kinship_suffix(db):
    assert "ツキねえ" in _terms(db, "「ツキねえ！」")


def test_a_hiragana_stem_never_takes_a_kinship_suffix(db):
    assert not any(t.endswith("ねえ") for t in _terms(db, "知らねえよ"))


@pytest.mark.parametrize("text", ["家の中にいる", "別にいい", "中にいっぱい", "海にいく", "兄ちゃん、中にいた"])
def test_ni_before_a_verb_of_i_is_no_address(db, text):
    assert not any("にい" in t for t in _terms(db, text))


def test_ni_chan_kinship_is_found(db):
    assert "麦にーちゃん" in _terms(db, "「麦にーちゃん」")


def test_a_noun_before_negative_nee_is_kept_for_the_runner(db):
    assert "関係ねえ" in _terms(db, "関係ねえよ")  # accepted (spec section 1): the runner declines it


def test_is_name_drops_a_covered_kinship_address(db):
    assert "月ねえ" not in _terms(db, "「月ねえ」", is_name=lambda t: t == "月ねえ")
```

Add `import pytest` at the top if the file lacks it.

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && /Users/spica/code/oss/game-translator/backend/.venv/bin/python -m pytest tests/translation/test_candidates.py -k "kinship or hiragana_stem or ni_ or negative_nee" -v`
Expected: the `月ねえ`, `ツキねえ`, `月ねえちゃん`, `麦にーちゃん` and `関係ねえ` tests FAIL (KeyError or assertion); the hiragana, にい-verb and `is_name` tests may already pass.

- [ ] **Step 3: Implement in `candidates.py`**

- `KINSHIP` as in Global Constraints, defined beside `HONORIFICS`.
- `_KINSHIP_ADDRESS = re.compile(rf"(?:[ァ-ヴー]{{2,6}}|[一-鿿々]{{1,4}})(?:{'|'.join(map(re.escape, KINSHIP))})")` (alternation order is `KINSHIP`'s, longest first).
- In `_collect_terms`, the `"address"` set becomes `{v for m in _ADDRESS.finditer(text) for v in _address_variants(m)} | {m[0] for m in _KINSHIP_ADDRESS.finditer(text)}`. No other change: the kind stays `address`.

- [ ] **Step 4: Run the file**

Run: `cd backend && /Users/spica/code/oss/game-translator/backend/.venv/bin/python -m pytest tests/translation/test_candidates.py -v`
Expected: all PASS, including every test that was there before.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/candidates.py backend/tests/translation/test_candidates.py
git commit -m "feat: the glossary scan finds kana kinship addresses such as 月ねえ"
```

---

### Task 2: A shortened given name finds its owner

**Files:**
- Modify: `backend/app/person_names.py` (`MATCH_HONORIFICS`, new `nickname_owners`, new `all_owners`, `owners_of`)
- Test: `backend/tests/test_person_names.py`

**Interfaces:**
- Consumes: `KINSHIP` from `app.translation.candidates` (Task 1).
- Produces: `nickname_owners(term: str, characters: Sequence[Character]) -> list[Character]` and `all_owners(term: str, characters: Sequence[Character]) -> list[Character]` in `app.person_names` (Task 3 imports `all_owners`).

- [ ] **Step 1: Write the failing tests** (append to `test_person_names.py`; `_char`, `_entry` exist there; extend the import line with `all_owners, nickname_owners, strip_honorifics` and `rename_updates` if not imported)

```python
TSUKIKO = _char(11, "久保寺 月子", "Kubodera", "Tsukiko", ["久保寺", "月子", "久保寺月子"])
NANA = _char(12, "深山 ナナ", "Miyama", "Nana")
NANA_TSUKIKO = _char(13, "ナナ・月子")
TSUKIKO_MOTHER = Character(id=14, name_jp="月子の母", given_en="Tsukiko's Mother", name_en="Tsukiko's Mother",
                           aliases=[], auto_named=True, user_edited_fields=[], family_en="")
CAST = [TSUKIKO, NANA, NANA_TSUKIKO, TSUKIKO_MOTHER]


def _described(id: int, name_jp: str) -> Character:
    return Character(id=id, name_jp=name_jp, given_en=name_jp, name_en=name_jp, aliases=[], auto_named=True,
                     user_edited_fields=[], family_en="")


def test_kinship_suffixes_strip():
    assert strip_honorifics("月ねえ") == ("月", "ねえ")
    assert strip_honorifics("月ねえちゃん") == ("月", "ねえちゃん")
    assert strip_honorifics("雪姉ちゃん") == ("雪", "姉ちゃん")
    assert strip_honorifics("麦にーちゃん") == ("麦", "にーちゃん")


def test_a_shortened_given_name_has_its_one_owner():
    assert nickname_owners("月ねえ", CAST) == [TSUKIKO]
    assert owners("月ねえ", CAST) == []
    assert all_owners("月ねえ", CAST) == [TSUKIKO]


def test_a_stem_two_given_names_share_has_no_owner():
    assert nickname_owners("月ねえ", [*CAST, _char(15, "久保寺 月美", "Kubodera", "Tsukimi")]) == []


@pytest.mark.parametrize("term", ["月", "つきねえ", "月子ねえ", "久ねえ"])
def test_no_nickname_owner_without_suffix_kanji_stem_shorter_given_name(term):
    assert nickname_owners(term, CAST) == []


def test_everyday_words_with_an_honorific_own_nothing():
    cast = [_char(21, "神崎 真", "Kanzaki", "Makoto"), _described(22, "主人公"), _described(23, "母親")]
    assert [nickname_owners(t, cast) for t in ("神様", "主君", "母さん")] == [[], [], []]


def test_owners_of_links_an_unlinked_nickname_row():
    assert owners_of(_entry("月ねえ"), CAST) == [TSUKIKO]


def test_a_shortened_name_row_is_a_nickname_and_stays_a_scan_candidate():
    assert name_kind(_entry("月ねえ"), CAST) == "nickname"
    drop = name_term_filter(CAST)
    assert not drop("月ねえ") and drop("月子ねえ")
    assert name_kind(_entry("月子ねえ"), CAST) == "address"


def test_a_renamed_character_leaves_its_nickname_row_alone(db):
    from app.db.models import GlossaryEntry
    tsukiko = Character(name_jp="久保寺 月子", family_en="Kubodera", given_en="Tsukiko", name_en="Kubodera Tsukiko")
    db.add_all([tsukiko, GlossaryEntry(source_term="月ねえ", target_term="Tsuki-nee", category="person")])
    db.flush()
    assert rename_updates(db, tsukiko, "Kubodera", "Tsukino") == []
```

Add `import pytest` at the top if the file lacks it.

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && /Users/spica/code/oss/game-translator/backend/.venv/bin/python -m pytest tests/test_person_names.py -v`
Expected: ImportError for `nickname_owners`/`all_owners`, so the whole file fails to collect.

- [ ] **Step 3: Implement in `person_names.py`**

- `MATCH_HONORIFICS = (*HONORIFICS, *KINSHIP, "姉", "兄", "殿", "嬢")`, importing `KINSHIP` beside `HONORIFICS`.
- `nickname_owners(term, characters) -> list[Character]`: `stem, suffixes = strip_honorifics(term)`; `[]` unless `suffixes` and `_ALL_KANJI.fullmatch(stem)` (move `_ALL_KANJI` above it). A character qualifies when it is not `is_group(c, characters)`, not `is_description(c)` (from `app.translation.name_conflicts`; import inside the function if a cycle appears), and some `part` of `_parts(c.name_jp)` has `name_part(c, part) == "given"`, `_ALL_KANJI.fullmatch(part)`, `part.startswith(stem)` and `len(part) > len(stem)`. Return `[the one]` when exactly one qualifies, else `[]`.
- `all_owners(term, characters)`: `owners(term, characters) or nickname_owners(term, characters)`.
- `owners_of`: its fallback becomes `all_owners(entry.source_term, characters)`.

- [ ] **Step 4: Run the person-name tests and the callers' tests**

Run: `cd backend && /Users/spica/code/oss/game-translator/backend/.venv/bin/python -m pytest tests/test_person_names.py tests/test_open_db_person_tagging.py tests/api -k "person or glossary or character" -q`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/person_names.py backend/tests/test_person_names.py
git commit -m "feat: a shortened given name plus a suffix belongs to its character"
```

---

### Task 3: Scan proposals of shortened names are `person`; docs

**Files:**
- Modify: `backend/app/translation/prepare.py` (import and `_glossary_proposal`'s `category`)
- Modify: `docs/known-limits.md` (new section after "Person names on Characters (part 1)")
- Test: `backend/tests/translation/test_prepare_job.py`

**Interfaces:**
- Consumes: `all_owners` from `app.person_names` (Task 2).

- [ ] **Step 1: Write the failing test** (append to `test_prepare_job.py`, beside `test_a_shared_surname_is_proposed_as_person`; it reuses `_answer_other`, `run_prepare_job`, `PrepareRunner`, `proposals`)

```python
def _tsukiko_setup(db):
    db.add(Character(name_jp="久保寺 月子", family_en="Kubodera", given_en="Tsukiko", name_en="Kubodera Tsukiko"))


def test_a_shortened_given_name_is_proposed_as_person(project_ctx):
    rows = [("file1.ks", "「月ねえ、待って」", None)] * 5
    run_prepare_job(project_ctx, rows, PrepareRunner(_answer_other), setup=_tsukiko_setup)
    assert proposals(project_ctx, "glossary")["月ねえ"].payload["category"] == "person"
```

- [ ] **Step 2: Run it to see it fail**

Run: `cd backend && /Users/spica/code/oss/game-translator/backend/.venv/bin/python -m pytest tests/translation/test_prepare_job.py -k shortened -v`
Expected: FAIL, `category` is `"other"`.

- [ ] **Step 3: Implement**

In `prepare.py`, import `all_owners` instead of `owners` (if `owners` has no other use there) and set `"category": "person" if all_owners(cand.term, characters) else parsed.category`.

In `docs/known-limits.md`, add a section "Kinship addresses and shortened names" listing the spec's accepted limits in plain sentences: noun + ねえ reaches the runner (仕方ねぇ on toriko; the gate is the fix if more appear); the greedy kanji prefix makes one-off terms such as 流石月ねえ; no bare にい; only kanji or katakana stems (つきねえ, つっきー are not found); a shortened name has an owner only through a given name of a character that is not an auto-named description, and none when two given names share the stem; 創君 on dc5, dc5fl and dc5fl-test stays `other` until moved by hand.

- [ ] **Step 4: Run the full backend suite**

Run: `cd backend && /Users/spica/code/oss/game-translator/backend/.venv/bin/python -m pytest -n auto -q`
Expected: pass except the known failures listed in AGENTS.md (the nine Siglus failures, `test_xp3_brute_is_bundled_with_its_license_and_provenance`, and the `test_post_routes_honour_after` flake, which passes alone).

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/prepare.py backend/tests/translation/test_prepare_job.py docs/known-limits.md
git commit -m "feat: scan proposals of shortened given names are person rows"
```

---

## After the tasks

Whole-branch review, then merge to local `main` only with the owner's OK, and record the part in AGENTS.md "Where the plan stands" (merged, not pushed or deployed, test counts, the spec's field check). Field check is the spec's "Field check" section.
