# Address candidates led by the word before: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The glossary scan stops proposing hiragana address terms that are the end of the word before glued onto a term the project also uses on its own (でもおにいさん, はおじさん).

**Architecture:** `_collect_terms` in `candidates.py` records, per `_ADDRESS` variant, the lines where it starts a word, and after `_unshadowed` drops a term whose hiragana head can be cut off to leave a tail that starts a word often enough. One file of code, one of tests, one docs section.

**Tech Stack:** Python 3.12, pytest.

**Spec:** `docs/superpowers/specs/2026-12-22-address-context-heads-design.md`

## Global Constraints

- "Hiragana" is `[ぁ-ゖー]`.
- A variant starts a word when it is at the start of the line or the character before it is not hiragana; a line counts once per variant.
- Drop `v` when it splits into a non-empty head `h` and a tail `w` with: `h[-1]` and `w[0]` hiragana; `h[-1]` not お or ご; `w` in the address terms `_unshadowed` returned; `w` starts a word in at least `max(MIN_LINES, len(lines of v))` lines. One pass, every decision against the `_unshadowed` set.
- Only the address kind changes; `find_candidates`'s signature and every other filter stay as they are.
- Run tests from `backend/` with `.venv/bin/python -m pytest` (in a worktree without a venv, the main checkout's `backend/.venv/bin/python`).
- Never open a live project database.

## Review Focus

- A term both a `_KINSHIP_ADDRESS` match and an `_ADDRESS` variant (none today; kinship prefixes are kanji or katakana): the rule must not crash or drop it, since `w[0]` is not hiragana.
- A line where the same variant occurs twice, once at a word start and once inside a run: counted once in both sets.
- An address term whose ids came from both `_ADDRESS` and `_KINSHIP_ADDRESS` in the same dict: lines of `v` are the dict's list, as today.
- An empty project or one with no address terms: no error.

---

### Task 1: Drop address terms led by the word before

**Files:**
- Modify: `backend/app/translation/candidates.py` (`_collect_terms`, new helper beside `_unshadowed`)
- Test: `backend/tests/translation/test_candidates.py`
- Modify: `docs/known-limits.md` (new section after "Kinship addresses and shortened names")

**Interfaces:**
- Consumes: `_ADDRESS`, `MIN_LINES`, `_unshadowed`; in tests, `add_lines`, `SAMPLE_CONFIG`, `NO_NAMES` (as `_kin` uses them).
- Produces: `_without_word_heads(lines_by_variant: Mapping[str, list[int]], word_starts: Mapping[str, set[int]]) -> dict[str, list[int]]` in `candidates.py`; `_collect_terms` returns the same shape as today.

- [ ] **Step 1: Write the failing tests**

In `test_candidates.py`, add a helper beside `_kin`:

```python
def _terms_of(db, texts):
    lines = add_lines(db, [("a.ks", text, None) for text, n in texts for _ in range(n)])
    return {c.term for c in find_candidates(lines, SAMPLE_CONFIG, NO_NAMES, set(), cap=None)[0]}
```

Tests:

```python
def test_a_particle_head_on_a_frequent_address_is_no_candidate(db):
    terms = _terms_of(db, [("「おにいさん、待って」", 10), ("「でもおにいさん、待って」", 3), ("「ってもおにいさん、待って」", 3)])
    assert "おにいさん" in terms
    assert "もおにいさん" not in terms

def test_the_head_is_dropped_at_the_boundary(db):
    terms = _terms_of(db, [("「おにいさん」", 10), ("「はおにいさん」", 5)])
    assert "はおにいさん" not in terms

def test_no_cut_right_after_o(db):
    assert "おじいちゃん" in _terms_of(db, [("「じいちゃん」", 10), ("「おじいちゃん」", 5)])

def test_a_kanji_tail_is_never_cut(db):
    assert "お兄さん" in _terms_of(db, [("「兄さん」", 10), ("「お兄さん」", 5)])

def test_a_long_vowel_mark_counts_as_hiragana(db):
    assert "あーおじさん" not in _terms_of(db, [("「おじさん」", 10), ("「あーおじさん」", 5)])

def test_a_tail_that_starts_fewer_words_keeps_the_head(db):
    assert "はのぶくん" in _terms_of(db, [("「のぶくん」", 6), ("「はのぶくん」", 10)])
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/python -m pytest tests/translation/test_candidates.py -k "head or cut or long_vowel or tail" -v`
Expected: the first two and `test_a_long_vowel_mark_counts_as_hiragana` FAIL (the terms are still candidates); the other three PASS (guards).

- [ ] **Step 3: Implement**

In `_collect_terms`, beside the `in_line` sets, keep `word_starts: dict[str, set[int]]`: for each `_ADDRESS` match, the variant with the whole prefix (`i == 0`) starts a word when `match.start(1) == 0` or `text[match.start(1) - 1]` is not hiragana; add the line id. After `by_kind["address"] = _unshadowed(...)`, set `by_kind["address"] = _without_word_heads(by_kind["address"], word_starts)`.

`_without_word_heads` keeps a term unless some split `j` in `1..len(v)-1` meets every condition in Global Constraints, checked against the mapping it was given. Docstring: one sentence on what it drops and why (the 5-hiragana prefix takes the end of the word before).

- [ ] **Step 4: Run the tests to see them pass**

Run: `.venv/bin/python -m pytest tests/translation -k "candidate or audit or context or prepare" -q`
Expected: all pass.

- [ ] **Step 5: Known limits**

Add a section "Address candidates led by the word before (2026-12-22)" after "Kinship addresses and shortened names" in `docs/known-limits.md`, one bullet per item of the spec's "Accepted" list, in the file's plain style.

- [ ] **Step 6: Full suite**

Run: `.venv/bin/python -m pytest -n auto -q`
Expected: only the known failures (the nine Siglus tests, `test_xp3_brute_is_bundled_with_its_license_and_provenance`; the flakes `test_post_routes_honour_after` and `test_a_crash_ends_a_worker_waiting_out_a_pause` pass alone).

- [ ] **Step 7: Commit**

```bash
git add backend/app/translation/candidates.py backend/tests/translation/test_candidates.py docs/known-limits.md
git commit -m "fix: the glossary scan drops address terms led by the end of the word before"
```
