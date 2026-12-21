# Address terms as "you" in glossary QC: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Glossary QC stops warning when a person entry's term is correctly rendered as "you" in speech its owner is part of, and when a hyphenated target appears without its hyphen.

**Architecture:** `run_qc` stays pure and takes a new `address` keyword describing who speaks on and around the line. `app/qc/address.py` builds it from the database and is the only way callers run QC on a stored line. `qc_env` records each person entry's single owner (the holder). Speaker or link changes re-check the held terms' lines.

**Tech Stack:** Python 3.12, SQLAlchemy, FastAPI, pytest.

**Spec:** `docs/superpowers/specs/2026-12-21-address-you-qc-design.md`

## Global Constraints

- `ADDRESS_WINDOW = 6` lines before and after, same file.
- Second-person words: `you`, `your`, `yours`, `yourself`, `yourselves`, whole word, case-insensitive. `you're` counts.
- A holder exists only for category `person` entries with exactly one owner by `person_names.owners_of`.
- Only the glossary QC rule uses `hyphen_optional=True`. The term audit keeps strict matching.
- Every `run_qc` call passes `font_size=` (existing guard `tests/test_run_qc_callers.py`) and, after Task 5, `address=`.
- No prompt, Fluency guard, `qc_ignored` or Dismiss behaviour changes.
- Work on branch `feat/address-you-qc` in a worktree. Commit messages `<type>: <description>`. Never push.

## Review Focus

1. **A cleared line becomes wrong after a later change** (holder unlinked, holder character deleted, speaker tag re-resolved). It must return to `drafted` with the warning. Tests in Task 6.
2. **A dialogue line with an unresolved speaker** (`character_id` None) must keep the warning. Test in Task 4.
3. **A thought line by someone other than the holder** (`（おにいさんの…）`) must keep the warning even with the holder nearby. Test in Task 4.
4. **A group speaker** (`主人公（名）・ナナ`) counts as the holder for presence, and as the holder for "not the holder speaking". Tests in Tasks 3 and 4.
5. **Re-check preview and the Re-check agree with a pipeline save** for the same line. Test in Task 5.

---

### Task 1: Hyphen-optional target matching

**Files:**
- Modify: `backend/app/glossary_matching.py` (`target_mentioned`, `_target_regex`)
- Modify: `backend/app/qc/rules.py` (the glossary loop in `run_qc`)
- Test: `backend/tests/test_glossary_matching.py`, `backend/tests/test_qc.py`

**Interfaces:**
- Produces: `target_mentioned(text: str, target: str, *, hyphen_optional: bool = False) -> bool`

- [ ] **Step 1: Write the failing tests** in `tests/test_glossary_matching.py`:

```python
def test_a_hyphenated_target_matches_its_joined_spelling_when_asked():
    assert target_mentioned("tsukiko-oneesan said so", "Onee-san", hyphen_optional=True)
    assert target_mentioned("thanks, oneesan", "Onee-san", hyphen_optional=True)
    assert target_mentioned("thanks, onee-san", "Onee-san", hyphen_optional=True)

def test_the_joined_spelling_takes_no_plural_or_derived_form():
    for text in ("oneessan", "oneedsan", "onee"):
        assert not target_mentioned(text, "Onee-san", hyphen_optional=True)

def test_matching_stays_strict_by_default():
    assert not target_mentioned("tsukiko-oneesan", "Onee-san")
    assert target_mentioned("the cats", "cat", hyphen_optional=True) == target_mentioned("the cats", "cat")
```

And in `tests/test_qc.py`:

```python
def test_glossary_qc_accepts_a_target_without_its_hyphen():
    env = QcEnv(glossary=(GlossaryTerm("おねえさん", "Onee-san"),))
    assert run_qc("「月子おねえさん」", '"Tsukiko-oneesan"', SAMPLE_CONFIG, [], env=env, font_size=None) == []
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_glossary_matching.py tests/test_qc.py -k "hyphen or joined or strict" -v`
Expected: FAIL (`hyphen_optional` is an unexpected keyword).

- [ ] **Step 3: Implement**

`_target_regex(target, hyphen_optional)` stays `lru_cache`d. When `hyphen_optional` is true and `"-" in target`, the body is `(?:<today's body>|<re.escape(target.casefold().replace("-", ""))>)` inside the same `(?<!\w)…(?!\w)`. In `run_qc` the glossary loop calls `target_mentioned(vis_lower, form, hyphen_optional=True)`. `audit.py` is not touched.

- [ ] **Step 4: Run the tests, then the audit tests**

Run: `cd backend && .venv/bin/python -m pytest tests/test_glossary_matching.py tests/test_qc.py tests/translation -k "audit or hyphen or joined or strict or glossary" -q`
Expected: PASS.

- [ ] **Step 5: Commit**: `fix: glossary QC accepts a hyphenated target written without its hyphen`

---

### Task 2: The holder of a person entry in `qc_env`

**Files:**
- Modify: `backend/app/qc/rules.py` (`GlossaryTerm`, `QcEnv`, `qc_env`)
- Test: `backend/tests/test_qc.py`

**Interfaces:**
- Produces:
  - `GlossaryTerm.holder: int | None = None`
  - `QcEnv.holder_groups: tuple[tuple[int, frozenset[int]], ...] = ()`: each group speaker's character id with the holder ids it includes. A tuple, so `QcEnv` stays hashable.
  - `QcEnv.holders` (property) `-> frozenset[int]`: every non-None `term.holder`.

- [ ] **Step 1: Write the failing tests** (`tests/test_qc.py`, with the `db` fixture):

```python
def _character(db, name_jp, aliases=()):
    c = Character(name_jp=name_jp, name_en="", aliases=list(aliases)); db.add(c); db.flush(); return c

def test_a_linked_person_row_has_its_character_as_holder(db):
    hero = _character(db, "主人公（名）")
    db.add(GlossaryEntry(source_term="おにいさん", target_term="Onii-san", category="person", character_id=hero.id)); db.flush()
    (term,) = qc_env(db).glossary
    assert term.holder == hero.id

def test_a_nickname_owner_is_a_holder(db):
    tsukiko = _character(db, "久保寺 月子")
    db.add(GlossaryEntry(source_term="月ねえ", target_term="Tsuki-nee", category="person")); db.flush()
    assert qc_env(db).glossary[0].holder == tsukiko.id

def test_no_holder_for_an_other_row_or_a_shared_term(db):
    _character(db, "常坂 一登"); _character(db, "常坂 二乃")
    db.add_all([GlossaryEntry(source_term="おにいさん", target_term="Onii-san", category="other"),
                GlossaryEntry(source_term="常坂", target_term="Tokisaka", category="person")]); db.flush()
    assert [t.holder for t in qc_env(db).glossary] == [None, None]

def test_a_group_speaker_maps_to_the_holder_it_includes(db):
    hero = _character(db, "主人公（名）"); nana = _character(db, "深山 ナナ", aliases=["ナナ"])
    group = _character(db, "主人公（名）・ナナ")
    db.add(GlossaryEntry(source_term="おにいさん", target_term="Onii-san", category="person", character_id=hero.id)); db.flush()
    env = qc_env(db)
    assert dict(env.holder_groups) == {group.id: frozenset({hero.id})} and env.holders == {hero.id}
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_qc.py -k "holder" -v`
Expected: FAIL (`GlossaryTerm` has no `holder`).

- [ ] **Step 3: Implement in `qc_env`**

- Read the characters once.
- `holder` is `owners_of(entry, characters)[0].id` when `entry.category == "person"` and exactly one owner comes back; otherwise None.
- `holder_groups`: compute the group characters once (`is_group`). For each, list the holder ids whose `person_names._name_keys(holder)` hold one of its `_GROUP_SPLIT` parts. Keep only groups that include a holder.
- Skip all of this when no entry is `person` (no extra queries for most projects).
- Add `# ponytail: owners_of runs is_group per character per term (O(T*C^2)); pass a precomputed group set into person_names if a project with many person rows gets slow` beside the `owners_of` call.

- [ ] **Step 4: Run the tests and the existing QC tests**

Run: `cd backend && .venv/bin/python -m pytest tests/test_qc.py tests/test_person_names.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**: `feat: qc_env records the single owner of a person glossary entry`

---

### Task 3: `app/qc/address.py`, who speaks on and around a line

**Files:**
- Modify: `backend/app/qc/rules.py` (add the `Address` dataclass, so `run_qc` can type it without an import cycle)
- Create: `backend/app/qc/address.py`
- Test: `backend/tests/test_qc_address.py`

**Interfaces:**
- Consumes: `QcEnv.holders` and `QcEnv.holder_groups` (Task 2).
- Produces:
  - In `rules.py`: `@dataclass(frozen=True) class Address: speaker: frozenset[int]; present: frozenset[int]`, and `ADDRESS_WINDOW = 6`.
  - In `address.py`:
    - `address_of(db: Session, line: Line, env: QcEnv) -> Address | None`
    - `addresses_of(db: Session, lines: Sequence[Line], env: QcEnv) -> dict[int, Address]` (empty when `env.holders` is empty)
- Expansion: a character id `c` expands to `{c} | groups.get(c, frozenset())`. A None `character_id` expands to nothing.
  - `speaker`: the line's own expansion.
  - `present`: the union over the other lines with `file_id == line.file_id` and `0 < |ordinal - line.ordinal| <= ADDRESS_WINDOW`.
  - The importer parks orphans at a negative ordinal (−id), which a live line near the start of a file could otherwise reach, so the window's low end is clamped to ordinal 0.

- [ ] **Step 1: Write the failing tests.** A helper `_scene(db, speakers: list[Character | None]) -> list[Line]` makes one `ScriptFile` and one `dialogue` line per item at ordinals 1, 2, …

```python
def test_none_without_a_holder(db):            # env with no held term
    lines = _scene(db, [nana, hero]); assert address_of(db, lines[0], QcEnv()) is None

def test_present_stops_at_six_lines(db):
    lines = _scene(db, [nana, *[None]*6, hero])            # hero 7 lines after
    assert hero.id not in address_of(db, lines[0], env).present
    lines2 = _scene(db, [nana, *[None]*5, hero])           # 6 lines after, new file
    assert hero.id in address_of(db, lines2[0], env).present

def test_present_stays_in_its_file(db): ...    # hero in another file at ordinal 2 is not present

def test_a_group_speaker_expands_to_the_holder(db):
    lines = _scene(db, [nana, group])
    a = address_of(db, lines[0], env)
    assert hero.id in a.present and address_of(db, lines[1], env).speaker >= {group.id, hero.id}

def test_unresolved_speaker_is_nobody(db):
    lines = _scene(db, [None, hero]); assert address_of(db, lines[0], env).speaker == frozenset()

def test_addresses_of_agrees_with_address_of(db):
    lines = _scene(db, [nana, None, hero, nana, group])
    assert addresses_of(db, lines, env) == {l.id: address_of(db, l, env) for l in lines}
```

Fixtures: `hero`, `nana` and `group` characters as in Task 2, plus a held おにいさん entry. `env = qc_env(db)`.

- [ ] **Step 2: Run them and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_qc_address.py -v`
Expected: FAIL (module missing).

- [ ] **Step 3: Implement**

- `address_of`: one query for `(Line.ordinal, Line.character_id)`, filtered by the line's `file_id` and an ordinal between `ordinal - 6` and `ordinal + 6`.
- `addresses_of`: one query per distinct `file_id` among `lines`, then the same window logic in memory.

- [ ] **Step 4: Run the tests**

Run: `cd backend && .venv/bin/python -m pytest tests/test_qc_address.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**: `feat: qc address helper reads who speaks on and around a line`

---

### Task 4: The "you" rule in `run_qc`

**Files:**
- Modify: `backend/app/qc/rules.py` (`run_qc`)
- Test: `backend/tests/test_qc.py`

**Interfaces:**
- Consumes: `Address`, `GlossaryTerm.holder`.
- Produces: `run_qc(..., address: Address | None = None)`, keyword-only after `font_size`.
- `SECOND_PERSON = re.compile(r"(?<!\w)you(?:r|rs|rself|rselves)?(?!\w)")`, matched against `vis_lower`.

For a term with `holder = h`, the warning is skipped when all of these hold:
- `address` is not None;
- `line_type == "dialogue"`;
- `source_plain.lstrip()` does not start with `（` or `(`;
- `address.speaker` is non-empty and `h not in address.speaker`;
- `h in address.present`;
- `SECOND_PERSON.search(vis_lower)`.

- [ ] **Step 1: Write the failing tests.** Here `H` is a held term, `GlossaryTerm("おにいさん", "Onii-san", holder=1)`; `env = QcEnv(glossary=(H,))`; `ok = Address(speaker=frozenset({2}), present=frozenset({1, 2}))`.

```python
SRC = "「おにいさんの部屋で」"

def q(src=SRC, en='"In your room."', addr=ok, lt="dialogue", env=env):
    return run_qc(src, en, SAMPLE_CONFIG, [], env=env, line_type=lt, font_size=None, address=addr)

def test_held_term_as_you_in_speech_is_clean():
    assert q() == []

@pytest.mark.parametrize("kw", [
    dict(addr=None),                                                        # rule off
    dict(lt="narration"),                                                   # not speech
    dict(src="（おにいさんの匂い）", en="(His smell.)"),                       # thought line
    dict(src="（おにいさんの匂い）", en="(Your smell.)"),                      # thought, even with "your"
    dict(addr=Address(speaker=frozenset(), present=frozenset({1}))),        # unresolved speaker
    dict(addr=Address(speaker=frozenset({1}), present=frozenset({1}))),     # the holder speaking
    dict(addr=Address(speaker=frozenset({2}), present=frozenset({2}))),     # holder not nearby
    dict(en='"In his room."'),                                              # no second person
    dict(en='"In the young man\'s room."'),                                 # "young" is not "you"
])
def test_each_condition_failing_keeps_the_warning(kw):
    assert [i.rule for i in q(**kw)] == ["GLOSSARY_CONSISTENCY"]

def test_you_re_counts():
    assert q(en='"You\'re in your room."') == []

def test_a_term_with_no_holder_is_never_cleared():
    assert [i.rule for i in q(env=QcEnv(glossary=(GlossaryTerm("おにいさん", "Onii-san"),)))] == ["GLOSSARY_CONSISTENCY"]

def test_other_terms_on_the_line_still_warn():
    two = QcEnv(glossary=(H, GlossaryTerm("部屋", "chamber")))
    assert [i.key for i in q(env=two)] == ["部屋"]
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_qc.py -k "held or condition or you_re or no_holder or other_terms" -v`
Expected: FAIL (`address` is an unexpected keyword).

- [ ] **Step 3: Implement** the skip in the glossary loop of `run_qc`, after the `target_mentioned` check fails and before the `Issue` is appended. Keep the condition in one small helper, `_addressed(term, address, line_type, source_plain, vis_lower) -> bool`.

- [ ] **Step 4: Run all of `tests/test_qc.py`**

Run: `cd backend && .venv/bin/python -m pytest tests/test_qc.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**: `feat: glossary QC accepts "you" for a held term in speech its holder is part of`

---

### Task 5: Every stored line's QC gets its address

**Files:**
- Modify: `backend/app/qc/address.py` (add `line_issues`)
- Modify: `backend/app/qc/rules.py` (`apply_qc`)
- Modify: `backend/app/translation/autofix.py:214`, `:242`; `backend/app/translation/fluency.py:383`; `backend/app/translation/escalate_apply.py:153` (each `run_qc` becomes `line_issues`)
- Modify: `backend/app/qc/recheck.py` (`preview`, `recheck_lines`)
- Modify: `backend/tests/test_run_qc_callers.py`
- Test: `backend/tests/test_qc_address.py`, `backend/tests/test_qc_recheck.py`

**Interfaces:**
- Produces: `line_issues(db: Session, line: Line, text: str | None, config: ParserConfig, env: QcEnv) -> list[Issue]`. It is `run_qc(line.source_raw, text, config, line.qc_ignored, env=env, line_type=line.line_type, font_size=line.font_size, address=address_of(db, line, env))`.
- `apply_qc(line, config, env=None, address: Address | None | object = _UNSET)`. When not given, it computes `address_of(object_session(line), line, env)` when the line has a session. It imports `address_of` inside the function, the same cycle-avoiding import `qc_env` already uses.
- `recheck_lines` and `preview` compute `addresses_of(db, lines, env)` once, then pass each line's entry: to `apply_qc(line, config, env, address=…)` in `recheck_lines`, and to `run_qc(…, address=…)` in `preview`.

- [ ] **Step 1: Write the failing tests**
  - `tests/test_run_qc_callers.py`: `test_every_run_qc_call_passes_an_address`. Same scan as the font-size guard; asserts every call contains `address=`.
  - `tests/test_qc_address.py`: `test_line_issues_clears_a_held_you_line`. A scene of Nana, then the hero; line 1 has translation `"In your room."` and source `「おにいさんの部屋で」`. `line_issues(...) == []`.
  - `tests/test_qc_address.py`: `test_apply_qc_computes_the_address`. Same scene; `apply_qc(line, config)` leaves `line.qc_status == "clean"`.
  - `tests/test_qc_recheck.py`: `test_preview_and_recheck_agree_with_a_save_on_a_held_you_line`. Two held "you" lines, accepted and clean, plus one held line in narration. `preview(db).sent_back == 1`, and `recheck_lines` sends back exactly the narration line.
  - One test per converted caller: `test_autofix_accepts_a_held_you_line`, `test_fluency_candidate_held_you_line_is_clean` and `test_escalate_apply_held_you_line_is_clean`. Each goes in the caller's existing test file in `tests/translation/` and uses the same scene through that file's existing helpers. Assert the saved line's `qc_status == "clean"`.

- [ ] **Step 2: Run them and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_run_qc_callers.py tests/test_qc_address.py tests/test_qc_recheck.py tests/translation -k "address or held or agree" -v`
Expected: FAIL.

- [ ] **Step 3: Implement**, as the Interfaces block says.

- [ ] **Step 4: Run the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest -n auto -q`
Expected: PASS, apart from the known failures listed in AGENTS.md: the nine Siglus failures, `test_xp3_brute_is_bundled_with_its_license_and_provenance`, and the documented flakes, which pass alone.

- [ ] **Step 5: Commit**: `feat: every QC run on a stored line reads who speaks around it`

---

### Task 6: Re-check triggers, and the known limits

**Files:**
- Modify: `backend/app/qc/address.py` (add `recheck_address_terms`)
- Modify: `backend/app/characters.py` (`resolve_speakers`)
- Modify: `backend/app/api/characters.py` (`delete_character`)
- Modify: `backend/app/api/glossary.py` (the PATCH's link-only exemption, `create_entry_character`)
- Modify: `docs/known-limits.md`
- Test: `backend/tests/test_qc_address.py`, `backend/tests/api/test_glossary_api.py`, `backend/tests/api/test_characters_api.py`

**Interfaces:**
- Produces: `recheck_address_terms(db: Session, cause: str) -> None`.
  - It calls `recheck_terms(db, {source_term of every GlossaryEntry with category "person"}, cause)`, held or not, and returns at once when there is none. (Changed after the final review: the first version re-checked held terms plus `extra_terms`, and missed a term that lost its holder because another character was added or renamed. `resolve_speakers(db, recheck=False)` leaves it to the caller; Accept all uses that and re-checks once at its end.)
- Where it is called:
  - **`resolve_speakers`:** at its end, with cause `"Speakers"`. It imports `recheck_address_terms` inside the function, because `qc` → `characters` would cycle. One place covers every caller.
  - **`delete_character`:** `resolve_speakers(db, recheck=False)`, then `recheck_address_terms(db, "Character deleted")` (no `extra_terms`).
  - **Glossary PATCH:** keep the skip on a link-only change only when the row's category is not `person`. A `person` row's link change runs today's `recheck_terms(db, {old, new}, …)`.
  - **`create_entry_character`:** `recheck_terms(db, {entry.source_term}, "glossary entry")` before the commit.

- [ ] **Step 1: Write the failing tests**
  - `test_unlinking_the_holder_sends_a_cleared_line_back`. A held "you" line, accepted and clean; PATCH the entry with `character_id: None`; the line is `drafted` with a `GLOSSARY_CONSISTENCY` issue.
  - `test_linking_a_person_row_clears_its_you_lines`. Start with a drafted line warning for an unlinked `person` row. PATCH `character_id` to the hero; the line's `qc_status == "clean"`.
  - `test_deleting_the_holder_sends_a_cleared_line_back`. Same as the first, through `DELETE /characters/{hero}`.
  - `test_new_character_from_a_row_clears_its_you_lines`. Start with a drafted, warning "you" line for an unlinked `person` row, with the hero's lines nearby tagged `主人公（名）`. `POST /glossary/{id}/character` with `name_jp: "主人公（名）"`; the line's `qc_status == "clean"`.
  - `test_a_speaker_change_that_removes_the_holder_sends_the_line_back`. A held "you" line, accepted. Change the hero line's `speaker_raw` to an untagged one, call `resolve_speakers(db)`, then `db.flush()`. The line is `drafted` with the warning.
  - `test_resolve_speakers_with_no_held_term_rechecks_nothing`. With no person rows, `resolve_speakers` leaves `project.last_qc_recheck` unchanged.

- [ ] **Step 2: Run them and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_qc_address.py tests/api/test_glossary_api.py tests/api/test_characters_api.py -k "holder or person_row or speaker_change or rechecks_nothing or new_character_from_a_row" -v`
Expected: FAIL.

- [ ] **Step 3: Implement**, as the Interfaces block says.

- [ ] **Step 4: Add the known-limits section.** Add a section "Address terms as 'you'" to `docs/known-limits.md` with the spec's six Limits bullets, one line each:
  - "you" anywhere in the line;
  - nearby is not addressed;
  - the 6-line window;
  - the player-named protagonist needs a link;
  - the rename preview offers 正臣's English;
  - the hyphen fix works one way only.

  Add a seventh line: `resolve_speakers` now re-checks the held terms' lines on every call, about 1 to 2 s on a 30k-line project when a held term exists.

- [ ] **Step 5: Run the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest -n auto -q`
Expected: as in Task 5.

- [ ] **Step 6: Commit**: `feat: link and speaker changes re-check address terms`

---

## After the last task

- Run the whole-branch review (subagent-driven-development's final review).
- Update `AGENTS.md` "Where the plan stands" with a new entry: branch, what changed, test counts, and the spec's field check.
- Merge to local `main` only when the owner says so. Do not push.
