# Person Names Part 2b: the Reference Run Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Reference run proposes shared surnames (常坂) and family compounds (常坂家) instead of dropping them, marks name proposals `person` by code, offers `person` as a category to the model, and keeps the header's Accept all and Reject remaining off person proposals.

**Architecture:** A new predicate `person_names.name_term_filter(characters)` replaces the substring name rule inside `find_candidates` (passed in by the callers, so `candidates.py` never imports `person_names.py`, which imports it). The Reference proposal builder sets `category` to `person` when the term has an owner by name. The four Reference prompts list `person`. `accept_all`, `reject_remaining` and the header counts skip open `glossary` proposals whose category is `person`.

**Tech Stack:** Python 3.12, SQLAlchemy, pytest. No frontend change.

**Spec:** `docs/superpowers/specs/2026-12-07-person-names-on-characters-design.md`, section "Reference run (new projects)" as amended 2026-12-10 (owner rulings after the design review). Part 2a (family name from a full name) is built; this plan is the rest of part 2.

## Global Constraints

- No model-named owner: proposals carry no owner field, accept writes no `character_id`. Rows match owners by name (`owners_of`); nicknames get their owner from Belongs to on the Characters tab.
- Filter: a bare term held by 2 or more characters is kept (shared surname); a kanji-only term that starts with a character's family part or full name and is longer than it is kept (常坂家); an address form of any known name (honorific suffix and at least one owner) is dropped; a bare term held by exactly one character is dropped; any other term containing a name key is dropped, as today.
- `find_candidates` is shared by the Reference scan and the term audit; both get the new filter.
- The judge may settle `person` proposals like any other glossary proposal (its name gates stay as they are).
- Accept all and Reject remaining leave open `glossary` proposals with `payload["category"] == "person"` alone; `family_name` proposals keep today's behaviour (not in Accept all, rejected by Reject remaining).
- Pipeline stage prompts (Draft, Review, Fluency, Auto-fix, Escalate, Judge) stay byte-identical; only the Reference scan, the Reference judge, the judge suggestion and the audit prompts change.
- The `person` line in every prompt reads exactly: `"person" is a person's name, name part, name with an honorific, or nickname; never a role or title such as 師匠 or 当主様.`
- Commit messages `<type>: <description>`; tests first; no push.

## Review Focus

1. A shared surname with an honorific (常坂さん, two Tokisakas) must be dropped, not proposed: covered in Task 1 tests.
2. A group speaker (`一登・二乃・愛乃亜`) must not make its parts count as two owners of 一登: covered in Task 1 (`owners` already skips groups; test pins it).
3. A Rescan of a project where part 1 already made 常坂 a `person` row must not re-propose it (`_skipped_terms` skips entry terms): covered in Task 2.
4. A `character` or `style_guide` proposal (no `category` key) must still be in Accept all and Reject remaining: covered in Task 3.
5. An everyday compound containing a 2-character given name (一登達) stays dropped: covered in Task 1.

---

### Task 1: Name filter

**Files:**
- Modify: `backend/app/person_names.py` (new `name_term_filter`)
- Modify: `backend/app/translation/candidates.py` (`find_candidates` takes `is_name` instead of `names`; `name_keys` stays, `person_names` uses it)
- Modify: `backend/app/translation/prepare.py` (`_plan`: pass the filter), `backend/app/translation/audit.py` (`audit_candidates`: `names` becomes `is_name`), `backend/app/translation/audit_job.py:64`
- Test: `backend/tests/test_person_names.py`, `backend/tests/translation/test_candidates.py`, `backend/tests/translation/test_audit_candidates.py`

**Interfaces:**
- Produces: `person_names.name_term_filter(characters: Sequence[Character]) -> Callable[[str], bool]` (True means drop the term as a name). `find_candidates(lines, config, is_name: Callable[[str], bool], skip, *, cap=CAP, min_lines_for=None, skip_if=None)`. `audit_candidates(lines, config, is_name, entries, skip)`.

- [ ] **Step 1: Write the failing tests** in `tests/test_person_names.py`, characters `常坂 二乃`, `常坂 一登`, `八坂 愛乃亜`, `一登・二乃・愛乃亜` (group), `由岐子`:

```python
def test_name_term_filter_keeps_shared_surnames_and_family_compounds(db):
    drop = name_term_filter(characters(db))
    assert not drop("常坂")          # two Tokisakas: shared
    assert not drop("常坂家")        # starts with a family part
    assert not drop("八坂家")        # one Yasaka, still a family compound
    assert drop("八坂")              # one owner: covered
    assert drop("常坂さん")          # address form of a shared surname
    assert drop("一登くん")          # address form
    assert drop("常坂一登")          # full name, one owner
    assert drop("一登達")            # contains a given name, not a family start
    assert drop("由岐子")            # one owner
    assert not drop("学園")          # no name

def test_name_term_filter_ignores_group_speakers(db):
    drop = name_term_filter(characters(db))
    assert drop("一登")              # one owner: 常坂 一登; the group speaker is not a second owner
```

Rewrite `tests/translation/test_candidates.py` and `test_audit_candidates.py` callers: `set()` in the names position becomes `NO_NAMES` (`def NO_NAMES(_term: str) -> bool: return False` at module top), and the `{"愛乃亜"}` case becomes `lambda t: "愛乃亜" in t`.

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/test_person_names.py tests/translation/test_candidates.py tests/translation/test_audit_candidates.py -q`. Expected: FAIL (`name_term_filter` not defined; `find_candidates` given a function where a set is used).

- [ ] **Step 3: Implement.** `name_term_filter` precomputes once: `keys = candidates.name_keys(characters)`; `starts` = for each non-group character with two name parts, its family part and its joined full name. The returned function:
  1. `found = owners(term, characters)`; if `found`: drop when `strip_honorifics(term)[1]` (a suffix) or `len(found) == 1`, else keep.
  2. If no key in `keys` is a substring of `term`: keep.
  3. Keep when `term` is all kanji (`[一-鿿々]+`, the scan's kanji class) and starts with an entry of `starts` and is longer than it; otherwise drop.

  In `find_candidates`, replace the `clean_names` substring check with `if is_name(term): continue`. Callers: `_plan` passes `name_term_filter(characters)`; `audit_job.py` passes `name_term_filter(characters)` to `audit_candidates`, which forwards it.

- [ ] **Step 4: Run** the Step 2 command, then `.venv/bin/python -m pytest tests/translation -q`. Expected: PASS.

- [ ] **Step 5: Commit** `feat: keep shared surnames and family compounds as Reference candidates`.

- [ ] **Step 6 (controller, not the implementer): dry run on a copy.** Copy `project.db` of `dc5t4lm-pn` from the Windows box to the session scratchpad (scp; never the live file in place). With `GT_CONFIG_DIR` and `GT_WORKSPACE` in the scratchpad, run a throwaway script (scratchpad only, not committed) that calls `find_candidates(lines, config, old_rule, skip, cap=None)` and the same with `name_term_filter(characters)`, and prints: terms newly kept with their line counts, and terms that fall below rank `CAP` (200). Report both lists to the owner before Task 2. Stop if more than 20 real terms fall out of the top 200.

### Task 2: `person` in the Reference run

**Files:**
- Modify: `backend/app/translation/prepare.py` (`SYSTEM` category line; `_glossary_proposal` category)
- Modify: `backend/app/translation/prepare_judge.py` (`JUDGE_SCAN_SYSTEM`, `JUDGE_SUGGEST_SYSTEM` category lists)
- Modify: `backend/app/translation/audit.py` (`AUDIT_SYSTEM` category line; no tagging in `audit_proposal`)
- Test: `backend/tests/translation/test_prepare_job.py`, `backend/tests/translation/test_prepare_judge.py`, `backend/tests/translation/test_audit_request.py`, and part 1's pin `backend/tests/translation/test_person_prompt_pin.py`

**Interfaces:**
- Consumes: `person_names.owners(term, characters) -> list[Character]` (part 1).

- [ ] **Step 1: Write the failing tests.**
  - `test_a_shared_surname_is_proposed_as_person` (test_prepare_job): characters `常坂 二乃` and `常坂 一登` with `family_en="Tokisaka"`; five lines with 常坂; a fake runner answering category `"other"` for every candidate. The stored proposal for 常坂 has `payload["category"] == "person"`; a proposal for a non-name term keeps `"other"`.
  - `test_a_person_row_from_part_one_is_not_proposed_again`: same setup plus a `GlossaryEntry(source_term="常坂", target_term="Tokisaka", category="person")`; no proposal with key 常坂.
  - One test per prompt constant (`SYSTEM`, `JUDGE_SCAN_SYSTEM`, `JUDGE_SUGGEST_SYSTEM`, `AUDIT_SYSTEM`) asserting the person line from Global Constraints is in it and `"person"` is in its category list.
  - Part 1's `tests/translation/test_person_prompt_pin.py` must still pass unchanged (pipeline prompts byte-identical); add nothing to it.

- [ ] **Step 2: Run** the new tests. Expected: FAIL.

- [ ] **Step 3: Implement.**
  - Category lines: scan and audit `- "category": one of "location", "item", "concept", "other", "person".` followed by a new line with the person line from Global Constraints; judge prompts `("location", "item", "concept", "other" or "person")`, and the person line once in each judge prompt.
  - `_glossary_proposal`: `"category": "person" if owners(cand.term, characters) else parsed.category`.

- [ ] **Step 4: Run** `.venv/bin/python -m pytest tests/translation tests/test_person_names.py -q`. Expected: PASS.

- [ ] **Step 5: Commit** `feat: Reference run proposes person names`.

### Task 3: Bulk actions leave person proposals alone

**Files:**
- Modify: `backend/app/proposals.py` (`accept_all`, `reject_remaining`)
- Modify: `backend/app/reference_counts.py` (`accept_all`, `reject_all` counts)
- Test: `backend/tests/test_proposals.py`, `backend/tests/test_reference_counts.py`, `backend/tests/api/test_setup_api.py`

**Interfaces:**
- Produces: `proposals.is_person_proposal(p: Proposal) -> bool` (`p.kind == "glossary" and (p.payload or {}).get("category") == "person"`), used by both bulk functions.

- [ ] **Step 1: Write the failing tests.**
  - `test_accept_all_leaves_person_proposals_pending`: pending glossary 学園 (`other`), pending glossary 常坂 (`person`), pending character proposal. After `accept_all`: 学園 and the character accepted, 常坂 still `pending`; returns `(2, 0)`.
  - `test_reject_remaining_leaves_person_proposals_open`: open 学園, flagged 常坂 (`person`), pending style guide, pending family_name. After `reject_remaining`: all rejected except 常坂 (still `flagged`); returns 3.
  - In `test_reference_counts.py`: with the same rows, `accept_all` counts 2 and `reject_all` counts exclude the person one; `characters` still includes it.

- [ ] **Step 2: Run** them. Expected: FAIL.

- [ ] **Step 3: Implement.** Filter in Python after each query (`[p for p in props if not is_person_proposal(p)]`): a SQL `json_extract(...) != 'person'` is NULL for payloads without `category` and would drop character and style proposals. In `reference_counts`, add `person_pending` (same query as `person`, status `pending`) and subtract: `accept_all = total("glossary", ("pending",)) - person_pending + total("character", ("pending",))`, `reject_all = ... - person`.

- [ ] **Step 4: Run** `.venv/bin/python -m pytest tests/test_proposals.py tests/test_reference_counts.py tests/api/test_setup_api.py tests/assistant -q`. Expected: PASS.

- [ ] **Step 5: Commit** `fix: Accept all and Reject remaining leave person names to the Characters tab`.

### Task 4: Docs

**Files:**
- Modify: `docs/known-limits.md` (section "Person names on Characters (part 1)")

- [ ] **Step 1:** Add bullets: no owner is guessed (nicknames wait under People without a character); the family-name proposal for a surname the scan finds appears one Reference run after that surname is accepted; accepting a shared surname makes Re-check QC send back accepted lines whose English lacks it; the audit gets the same name filter, and its category for a name is the model's (no code tagging).
- [ ] **Step 2: Commit** `docs: person names part 2b limits`.

## Field check (after deploy, on a fresh copy of `dc5t4lm`)

- Before the run, note the Re-check QC preview count.
- Run Reference: 常坂 (and 八坂, 鷺澤 if two characters hold them) appear on the Characters tab as person proposals, 常坂家 on the Glossary tab; no 常坂さん-style proposal. The header Accept all count leaves the person ones out.
- Accept 常坂 (or let the judge): it shows under each Tokisaka as Shared; record how many lines Re-check QC sent back.
- A second Reference run proposes nothing new for these terms.
- Light and Dark at 896 and 1440 px and on a phone (no new screens; check the person proposal detail).
