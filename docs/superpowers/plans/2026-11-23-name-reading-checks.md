# Name reading checks Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stop the Scan and the judge from accepting a name reading another reading in the project contradicts, and from flagging correct part names and word-order edits.

**Architecture:** A pure helper gives the English a key must have when it names a character (`app/characters.py`). The Scan fills that English into a character-key glossary proposal; the judge gate uses it. A new pure module (`app/translation/name_conflicts.py`) compares readings whose keys contain each other and the Scan flags the pending side of each conflict before the judge runs. The Characters tab shows a flagged character proposal.

**Tech Stack:** Python 3.12, SQLAlchemy, pytest; React, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-23-name-reading-checks-design.md`

## Global Constraints

- Never change an owner-approved character or an accepted glossary entry; a check may only flag a pending proposal.
- No extra model call and no judge prompt change.
- Gate reason for a conflict, exact: `name reading conflicts with <key> = <English>` (constant prefix `name reading conflicts with`).
- A name-check flag's note reads `(Flagged by the name check: <reason>)`; the judge's stays `(Flagged by the judge: <reason>)`.
- Conflict rule: A's key at least 2 characters, contained in B's key and not equal to it, A's English starts with an uppercase letter, and A's English (casefolded) does not occur in B's English (casefolded) at a word start.
- Tests first; each rule has a passing and a failing test. Commit messages `<type>: <description>`.
- Run backend tests from `backend/` with `.venv/bin/python -m pytest` (create the venv per AGENTS.md "Run and test" if the worktree has none).

## Review Focus

1. Re-running the Scan over proposals already flagged: no second flag, no `ProposalConflict` raised (Task 4 test `test_a_second_scan_does_not_flag_again`).
2. A character whose English is empty (a fresh VNDB import, a speaker not named yet): no reading, no crash, no forced empty English (Task 1 test `test_no_english_gives_none`, Task 2 test `test_a_character_without_english_keeps_the_model_english`).
3. A `name_jp` split by a full-width space `鷺澤　有里咲` (U+3000) behaves like an ASCII space (Task 1 test `test_a_full_width_space_splits_the_name`).
4. Conflicts between two pieces of owner data (a character against an accepted entry) change nothing (Task 4 test `test_owner_data_is_never_flagged`).
5. Judge Off: the conflict pass still runs (Task 4 test `test_a_new_character_name_conflicting_with_a_full_name_proposal_is_flagged` runs with `judge=None`).

---

### Task 1: The English a key must have for a character

**Files:**
- Modify: `backend/app/characters.py` (beside `character_keys`)
- Test: `backend/tests/test_name_parts.py` (create)

**Interfaces:**
- Produces: `name_part_english(character: Character, key: str) -> str | None`

- [ ] **Step 1: Write the failing tests** (build `Character` objects in memory, no DB)

```python
def arisa():
    return Character(name_jp="鷺澤 有里咲", family_en="Sagisawa", given_en="Arisa", name_en="Sagisawa Arisa",
                     aliases=["有里咲", "鷺澤有里咲", "ありさっち"])

def test_the_given_part_expects_the_given_name():
    assert name_part_english(arisa(), "有里咲") == "Arisa"

def test_the_family_part_expects_the_family_name():
    assert name_part_english(arisa(), "鷺澤") == "Sagisawa"

def test_the_whole_name_with_or_without_the_space_expects_the_full_name():
    assert name_part_english(arisa(), "鷺澤有里咲") == "Sagisawa Arisa"
    assert name_part_english(arisa(), "鷺澤 有里咲") == "Sagisawa Arisa"

def test_a_nickname_alias_is_not_name_checked():
    assert name_part_english(arisa(), "ありさっち") is None

def test_a_key_that_is_not_this_character_gives_none():
    assert name_part_english(arisa(), "二乃") is None

def test_a_one_part_name_expects_its_english():
    assert name_part_english(Character(name_jp="一登", name_en="Ichito", aliases=[]), "一登") == "Ichito"

def test_a_full_width_space_splits_the_name():
    c = Character(name_jp="鷺澤　有里咲", family_en="Sagisawa", given_en="Arisa", name_en="Sagisawa Arisa", aliases=[])
    assert name_part_english(c, "有里咲") == "Arisa"

def test_no_english_gives_none():
    assert name_part_english(Character(name_jp="鷺澤 有里咲", name_en="", family_en="", given_en="", aliases=[]), "有里咲") is None
```

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/test_name_parts.py -q`. Expected: FAIL, `ImportError: cannot import name 'name_part_english'`.

- [ ] **Step 3: Implement `name_part_english`.** Split `name_jp` with `str.split()` (handles U+3000). Two parts: family key → `family_en`, given key → `given_en`, the joined name with or without a space → `name_en`. One part: equal key → `name_en`. Anything else → None. Strip the result; empty → None. The reversed order is handled by the gate (Task 3), not here.

- [ ] **Step 4: Run** the same command. Expected: 8 passed.

- [ ] **Step 5: Commit** `git add backend/app/characters.py backend/tests/test_name_parts.py && git commit -m "feat: the English a key must have when it names a character"`

### Task 2: A character key's proposal takes the character's English

**Files:**
- Modify: `backend/app/translation/prepare.py` `_glossary_proposal` (around line 371)
- Test: `backend/tests/translation/test_name_checks.py` (create)

**Interfaces:**
- Consumes: `name_part_english` (Task 1).

- [ ] **Step 1: Write the failing tests.** Use `run_prepare_job`, `add_character`, `add_lines`, `proposals` from `tests/prepare_helpers.py` and a Scan runner that answers a fixed English (copy `scan()` from `tests/translation/test_prepare_judge.py`).
  - `test_a_character_key_takes_the_character_english`: character `桜来 瑞花` (family Sakuragi, given Mizuha, name_en "Sakuragi Mizuha", aliases `["瑞花"]`), lines holding `瑞花` five times, Scan answers "Mizuka". Assert the `瑞花` proposal's `payload["english"] == "Mizuha"`, `payload["kind"] == "fixed"` and `"English from character 桜来 瑞花" in note`.
  - `test_a_character_without_english_keeps_the_model_english`: same character with empty English fields; assert `payload["english"] == "Mizuka"`.

- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/translation/test_name_checks.py -q`. Expected: the first test FAILS on `"Mizuka" == "Mizuha"`.

- [ ] **Step 3: Implement.** In `_glossary_proposal`, find the first character with `name_part_english(c, cand.term)` not None; when found, set `english` to it and append ` (English from character <name_jp>)` to the note. `form_evidence` is computed on the final English.

- [ ] **Step 4: Run** the file. Expected: 2 passed. Then `.venv/bin/python -m pytest tests/translation -k prepare -q -n auto`. Expected: no new failures.

- [ ] **Step 5: Commit** `git commit -m "feat: a character key's glossary proposal takes the character's English"`

### Task 3: Part-aware name gate and backed word-order edits

**Files:**
- Modify: `backend/app/translation/prepare_judge.py` `settle` (lines 129-161)
- Test: `backend/tests/translation/test_prepare_judge.py`

**Interfaces:**
- Consumes: `name_part_english` (Task 1).
- Produces: unchanged `settle(...)` signature in this task (Task 4 adds a parameter).

- [ ] **Step 1: Write the failing tests** in `test_prepare_judge.py`, following `seed_name` / `test_a_name_reading_that_matches_the_character_is_accepted`:
  - `test_a_given_name_key_matching_the_given_name_is_accepted`: character `鷺澤 有里咲` (given "Arisa", name_en "Sagisawa Arisa", aliases `["有里咲"]`), proposal `有里咲` english "Arisa", judge accepts. Assert status `accepted`.
  - `test_a_family_name_key_matching_the_family_name_is_accepted`: same with key `鷺澤`, english "Sagisawa".
  - `test_a_full_name_in_either_order_is_accepted`: key `鷺澤有里咲`, english "Arisa Sagisawa". Assert `accepted`.
  - `test_a_given_name_key_with_another_reading_is_still_flagged`: key `有里咲`, english "Arisu". Assert `flagged` and gate `NAME_MISMATCH`.
  - `test_a_nickname_alias_edit_takes_the_sample_check`: alias `ありさっち`, judge edits english to "Arisacchi", no translated sample holds it. Assert gate `UNBACKED_EDIT` (not `NAME_MISMATCH`).
  - `test_an_edit_that_only_reorders_the_words_is_backed`: no character, proposal `常坂一登` english "Ichito Tokisaka", judge `{"verdict": "edit", "english": "Tokisaka Ichito"}`, no translations. Assert `accepted` with english "Tokisaka Ichito".

- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/translation/test_prepare_judge.py -q`. Expected: the four accept tests and the nickname test FAIL; the "still flagged" test passes.

- [ ] **Step 3: Implement.** In `settle`, compute `expected = name_part_english(holder, proposal.key)` and flag `NAME_MISMATCH` only when `expected` is not None and `english.casefold()` is neither `expected.casefold()` nor the reversed word order of `expected`. When `expected` is None, take the `elif "english" in edits` path. Before the `UNBACKED_EDIT` search, treat the edit as backed when `sorted(english.casefold().split()) == sorted(payload["english"].casefold().split())`.

- [ ] **Step 4: Run** `.venv/bin/python -m pytest tests/translation/test_prepare_judge.py tests/translation/test_audit_judge.py -q`. Expected: all pass.

- [ ] **Step 5: Commit** `git commit -m "fix: the judge's name gate checks the part of the name a key holds"`

### Task 4: Name reading conflicts

**Files:**
- Create: `backend/app/translation/name_conflicts.py`
- Modify: `backend/app/proposals.py` `flag` (line 236), `backend/app/translation/prepare.py` `run_prepare` and `_settle_batch`, `backend/app/translation/prepare_judge.py` `settle`
- Test: `backend/tests/translation/test_name_conflicts.py` (create, pure), `backend/tests/translation/test_name_checks.py`

**Interfaces:**
- Consumes: `name_part_english` (Task 1).
- Produces:
  - `@dataclass(frozen=True) class Reading: key: str; english: str; proposal_id: int | None` (None for owner data)
  - `CONFLICT = "name reading conflicts with"`; `conflict_reason(other: Reading) -> str` returns `f"{CONFLICT} {other.key} = {other.english}"`
  - `find_conflicts(readings: Sequence[Reading]) -> list[tuple[Reading, Reading]]` (pure)
  - `project_readings(db: Session) -> list[Reading]`
  - `flag_conflicts(db: Session) -> list[tuple[Proposal, str]]` (flags pending proposals, returns each with its reason)
  - `first_conflict(reading: Reading, readings: Sequence[Reading]) -> Reading | None`
  - `flag(db, proposal, reason, *, by: str = "the judge")` in `app/proposals.py`
  - `settle(..., readings: Sequence[Reading] = ())`

- [ ] **Step 1: Write the failing pure tests** in `test_name_conflicts.py`:

```python
R = lambda key, english, pid=None: Reading(key, english, pid)

def test_a_short_name_missing_from_the_longer_english_conflicts():
    assert find_conflicts([R("一登", "Kazuto", 1), R("常坂一登", "Ichito Tokisaka", 2)]) == [(R("一登", "Kazuto", 1), R("常坂一登", "Ichito Tokisaka", 2))]

def test_a_name_inside_a_word_is_not_a_word_start():
    assert len(find_conflicts([R("愛乃亜", "Anoa", 1), R("愛乃亜さん", "Menoa-san", 2)])) == 1

def test_a_name_with_an_honorific_does_not_conflict():
    assert find_conflicts([R("二乃", "Nino"), R("二乃ちゃん", "Nino-chan", 2)]) == []

def test_a_lowercase_english_is_not_compared():
    assert find_conflicts([R("魔法使", "mage", 1), R("大魔法使", "archmage", 2)]) == []

def test_a_one_character_key_is_not_compared():
    assert find_conflicts([R("元", "Gen"), R("地元", "hometown", 2)]) == []

def test_equal_keys_are_not_compared():
    assert find_conflicts([R("一登", "Kazuto", 1), R("一登", "Ichito")]) == []
```

- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/translation/test_name_conflicts.py -q`. Expected: FAIL, module not found.

- [ ] **Step 3: Implement `Reading`, `conflict_reason`, `find_conflicts`, `first_conflict`.** The rule (the only algorithm the tests do not fully pin):

```python
def _conflicts(a: Reading, b: Reading) -> bool:
    return (len(a.key) >= 2 and a.key != b.key and a.key in b.key and a.english[:1].isupper()
            and re.search(rf"(?<!\w){re.escape(a.english.casefold())}", b.english.casefold()) is None)
```

`find_conflicts` checks every ordered pair once. `first_conflict(r, readings)` returns the first `other` with `_conflicts(r, other)` or `_conflicts(other, r)`.

- [ ] **Step 4: Run** the pure file. Expected: 6 passed.

- [ ] **Step 5: Write the failing Scan tests** in `test_name_checks.py`:
  - `test_a_new_character_name_conflicting_with_a_full_name_proposal_is_flagged`: speaker lines for `一登` (use `add_speaker_lines` / `seed_speakers` as `test_prepare_characters.py` does) with the character reply naming him "Kazuto", and text lines holding `常坂一登` with the glossary reply "Ichito Tokisaka". No judge. Assert both proposals `flagged`; the character note ends with `(Flagged by the name check: name reading conflicts with 常坂一登 = Ichito Tokisaka)`; the glossary note names `一登 = Kazuto`.
  - `test_owner_data_is_never_flagged`: character `一登` name_en "Kazuto" and glossary entry `常坂一登` = "Ichito Tokisaka" (`add_glossary_entry`), no proposals for them. Assert no proposal changed and both rows unchanged.
  - `test_a_pending_proposal_against_owner_data_is_flagged`: character `一登` "Kazuto", Scan proposes `常坂一登` "Ichito Tokisaka". Assert that proposal `flagged` with reason naming `一登 = Kazuto`, and the character unchanged.
  - `test_the_judge_is_not_asked_about_a_name_flagged_proposal`: the first test's setup with `judge=judge_of()`; assert the judge request never holds `常坂一登` and both proposals stay `flagged`.
  - `test_a_second_scan_does_not_flag_again`: run the first test's Scan twice. Assert no error and one `(Flagged by the name check` in each note.
  - `test_a_judge_edit_that_conflicts_is_flagged`: pending proposals `二乃ちゃん` "Nino-chan" (accepted via `set_status`) and `二乃` "Nino"; judge edits `二乃` to "Nyno". Assert `flagged` with gate `name reading conflicts with 二乃ちゃん = Nino-chan`.

- [ ] **Step 6: Run** `.venv/bin/python -m pytest tests/translation/test_name_checks.py -q`. Expected: the new tests FAIL.

- [ ] **Step 7: Implement.**
  - `flag(db, proposal, reason, *, by="the judge")` writes `(Flagged by {by}: {reason})`.
  - `project_readings(db)`: characters (every key in `character_keys(c)` plus the space-joined name, English from `name_part_english`, skip None), glossary entries (`source_term`, `target_term`, owner data), glossary proposals with status pending, flagged or accepted (`payload["english"]`; owner data unless pending), and new character proposals with status pending (`payload["name"]`). Only a pending proposal carries its `proposal_id`.
  - `flag_conflicts(db)`: for each conflict pair, for each side with a `proposal_id` whose row is still `pending`, `flag(db, prop, conflict_reason(other), by="the name check")`, and store `payload["judged"] = {"verdict": "flag", "gate": reason, "runner": "name check"}` so the judge phase skips it.
  - In `run_prepare`, after `_run_batches(env, batches)` and before the judge, call `flag_conflicts` in one session and `record(db, env.job_id, PREPARE_STAGE, "judged", f'Flagged "{key}": {reason}')` per flag; commit.
  - In `_settle_batch`, pass `project_readings(db)` to `settle`. In `settle`, after the name gate and before returning an edit, build `Reading(proposal.key, english, proposal.id)` and when `first_conflict` finds one whose `proposal_id != proposal.id`, return `Settled("flag", reason, {}, conflict_reason(other), english)`.

- [ ] **Step 8: Run** `.venv/bin/python -m pytest tests/translation/test_name_checks.py tests/translation/test_name_conflicts.py tests/translation/test_prepare_judge.py tests/translation/test_audit_judge.py tests/test_proposals.py -q`. Expected: all pass.

- [ ] **Step 9: Commit** `git commit -m "feat: flag name readings a longer name in the project contradicts"`

### Task 5: Show a flagged character proposal

**Files:**
- Modify: `frontend/src/components/setup/ProposalList.tsx` `proposalListPill` (line 18)
- Test: `frontend/src/components/setup/ProposalList.test.tsx`

- [ ] **Step 1: Write the failing test** `it('marks a flagged character proposal as Flagged')`: render the list with a character proposal `{status: 'flagged', payload: {is_new: true, ...}}` from `test/factories.ts`; expect the text `Flagged`.

- [ ] **Step 2: Run** `cd frontend && npx vitest run src/components/setup/ProposalList.test.tsx`. Expected: FAIL (shows "New speaker").

- [ ] **Step 3: Implement.** In `proposalListPill`, return `{ label: 'Flagged', tone: 'ochre' }` for `item.status === 'flagged'` before the kind branches. Check in the detail pane (`ProposalDetail.tsx`) that the note, which holds the reason, is shown for a character proposal; if it is not, show it under the name the way the glossary detail shows its note.

- [ ] **Step 4: Run** the vitest file, then `npm test` and `npm run build`. Expected: pass; build clean.

- [ ] **Step 5: Commit** `git commit -m "feat: show a flagged character proposal on Reference"`

### Task 6: Full run and hand-off notes

**Files:**
- Modify: `AGENTS.md` (status summary), `docs/handoff-detail.md`

- [ ] **Step 1: Run** `cd backend && .venv/bin/python -m pytest -n auto -q`. Expected: only the known failures listed in AGENTS.md (nine Siglus ones on macOS). Run `cd frontend && npm test && npm run lint`. Expected: pass, the three existing lint warnings.
- [ ] **Step 2:** Add a status paragraph to AGENTS.md "Where the plan stands" (branch `feat/name-reading-checks`, not merged; test counts; field check: Rescan a copy of `dc5t4lm`, expect `常坂一登` and `愛乃亜` flagged by the name check, `瑞花` proposed as Mizuha, no name flag on `有里咲`) and the detail to `docs/handoff-detail.md`.
- [ ] **Step 3: Commit** `git commit -m "docs: name reading checks status"`
