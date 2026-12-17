# Reference self-healing, plan 1 of 2 (Parts A, B, C) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The style judge sees which sample lines are the character's own, walk-on, group and mask tags get no project-wide speaking style, and katakana names joined by `・` become glossary candidates.

**Architecture:** Part A renders the style judge's samples with a speaker label in its own path in `prepare.py`, leaving the glossary judge untouched. Part B adds one predicate, `wants_style`, in a new `app/translation/style_scope.py`, used by `find_speaker_candidates` and `merge_held_speakers` (and by plan 2). Part C adds a second katakana pattern in `candidates.py`.

**Tech Stack:** Python 3.12, SQLAlchemy, pytest (`backend/`).

**Spec:** `docs/superpowers/specs/2026-12-17-reference-self-healing-design.md` (Parts A, B, C). Plan 2 (`2026-12-17-reference-self-healing-2-heal.md`) builds Part D on this plan's `wants_style` and labels.

## Global Constraints

- Work on branch `feat/reference-self-healing` in a worktree (other sessions commit in the main checkout).
- Tests first: each task's new tests fail before its code and pass after.
- The glossary judge's request and the flag suggestion's request stay byte for byte as today.
- `MIN_SPEAKER_LINES` stays 20.
- Never run anything that calls `open_db` on a live project; tests use `project_ctx`/`db` fixtures only.
- Commit messages `<type>: <description>`; no push.
- Full backend run at the end: `cd backend && .venv/bin/python -m pytest -n auto`; the known failures are the nine Siglus ones and `test_xp3_brute_is_bundled_with_its_license_and_provenance`.

## Review Focus

- A sample line whose speaker tag is an alias of the character counts as its own (resolved through `Line.character_id`), not as context. Test in Task 1.
- A narration line among the samples reads `(context) [narration]`, never as the character's. Test in Task 1.
- A dotted name that is one person (`ニコラ・ケフェウス`, parts not character keys) still gets a style candidate. Test in Task 2.
- A held new-speaker proposal for a big holder still re-keys exactly as today. Test in Task 3.
- A joined katakana term does not take lines away from its parts. Test in Task 4.

---

### Task 1: Part A, labelled samples for the style judge

**Files:**
- Modify: `backend/app/translation/style_judge.py` (`JUDGE_STYLE_SYSTEM`, new `label_sample`)
- Modify: `backend/app/translation/prepare.py` (`_style_judge_parts`, new `_style_judge_samples` beside `_judge_samples`)
- Test: `backend/tests/translation/test_style_judge.py`

**Interfaces:**
- Produces: `label_sample(text: str, tag: str | None, own: bool) -> str` in `style_judge.py`; `_style_judge_samples(db: Session, props: Sequence[Proposal], config: ParserConfig) -> dict[int, list[Sample]]` in `prepare.py`. Plan 2's heal requests reuse `_style_judge_parts`, so they get the labels with no further change.

- [ ] **Step 1: Write the failing tests**

```python
def test_label_sample_marks_own_and_context_lines():
    assert label_sample("はい。", "有里栖", True) == "[有里栖] はい。"
    assert label_sample("うん。", "月子", False) == "(context) [月子] うん。"
    assert label_sample("風が吹く。", None, False) == "(context) [narration] 風が吹く。"

def test_style_samples_mark_other_speakers_as_context(project_ctx):
    # ARISU holds alias 有里栖; samples: one 有里栖 line, one 月子 line, one narration line
    ...
    [req] = style_requests(judge)
    assert "- [有里栖] " in req.user
    assert "- (context) [月子] " in req.user
    assert "- (context) [narration] " in req.user

def test_an_alias_line_is_the_characters_own(project_ctx):
    # sample line tagged with the alias 有里栖, resolved to ARISU
    assert "(context) [有里栖]" not in style_requests(judge)[0].user

def test_the_glossary_judge_request_has_no_speaker_labels(project_ctx):
    # same seed plus a pending glossary proposal whose samples include a tagged line
    assert all("(context)" not in r.user and "[narration]" not in r.user for r in glossary_requests)

def test_the_style_judge_prompt_explains_context_and_quoting():
    assert "(context)" in JUDGE_STYLE_SYSTEM
    assert "single quotes" in JUDGE_STYLE_SYSTEM
```

The fixtures build lines with speaker tags through `tests.prepare_helpers.add_speaker_lines` (or `add_lines` plus `speaker_raw`) and call `resolve_speakers`; the `seed` helper in this file grows a `sample_lines` argument for it.

- [ ] **Step 2: Run them and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_style_judge.py -v`
Expected: the new tests FAIL (`label_sample` undefined, no labels in the request).

- [ ] **Step 3: Implement**

- `label_sample`: own lines `[<tag>] <text>`; others `(context) [<tag or narration>] <text>`. The tag is `speaker_raw` trimmed of `" \t　"` (as `speakers.unnamed_tags` trims).
- `_style_judge_samples`: same reading as `_judge_samples` (current text through `plain_text`, current translation), then `label_sample`. A line is own when `line.character_id` is the id of the proposal's character (looked up by `name_jp == proposal.key`). The style judge only reads proposals whose character exists (`_judge_styles` requires it), so no other case arises.
- `_style_judge_parts` uses `_style_judge_samples`; `_judge_samples` and its other two callers stay as they are.
- `JUDGE_STYLE_SYSTEM`, after the line on naming others, add exactly:
  `Each sample line starts with its speaker tag in brackets. Lines marked (context) are other speakers around the character's lines: judge the voice only from the unmarked ones.`
  and, in the flag bullet's sentence about unlisted names, end with: ` When you flag for such a name, quote it in single quotes in "text".`

- [ ] **Step 4: Run the file and the judge tests**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_style_judge.py tests/translation/test_prepare_judge.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/style_judge.py backend/app/translation/prepare.py backend/tests/translation/test_style_judge.py
git commit -m "fix: style judge samples name their speaker"
```

### Task 2: Part B, `wants_style` and speaker candidates

**Files:**
- Create: `backend/app/translation/style_scope.py`
- Modify: `backend/app/translation/prepare_characters.py` (`MIN_SPEAKER_LINES` moves to `style_scope` and is re-exported; `find_speaker_candidates`)
- Test: `backend/tests/translation/test_style_scope.py`, `backend/tests/translation/test_prepare_characters.py`

**Interfaces:**
- Produces (used by Task 3 and plan 2):
  - `MIN_SPEAKER_LINES = 20`
  - `WALK_ON_NOTE = "No speaking style for a walk-on, group or mask tag"`
  - `is_mask_tag(tag: str) -> bool`: the whole tag matches `[？?！!・…\s\u3000]+`.
  - `wants_style(tag: str, line_count: int, characters: Sequence[Character]) -> bool`: `line_count >= MIN_SPEAKER_LINES`, not a mask tag, and not `person_names.is_group(Character(name_jp=tag), characters)` (an unsaved `Character` lets one test serve tags and characters; `is_group` already leaves out the character whose `name_jp` equals the tag).
  - `speaker_line_counts(db: Session) -> dict[int, int]`: per `character_id`, the lines `find_speaker_candidates` counts (not orphaned, not `choice`, not `narration`, a non-blank speaker tag).

- [ ] **Step 1: Write the failing tests**

`test_style_scope.py`:
```python
def test_a_mask_tag():
    assert is_mask_tag("？？？") and is_mask_tag("…") and not is_mask_tag("ＡＢＣ？")

def test_wants_style_needs_twenty_lines(db):
    assert not wants_style("女の子", 19, []) and wants_style("女の子", 20, [])

def test_a_group_of_known_characters_wants_no_style(db):
    chars = [add_character(db, "ちゃみ"), add_character(db, "リンダ")]
    assert not wants_style("ちゃみ・リンダ", 50, chars)

def test_a_dotted_name_of_one_person_wants_a_style(db):
    assert wants_style("ニコラ・ケフェウス", 50, [add_character(db, "ニコラ・ケフェウス")])

def test_a_mask_tag_never_wants_a_style():
    assert not wants_style("？？？", 500, [])

def test_speaker_line_counts_skip_narration_choices_and_orphans(db): ...
```

`test_prepare_characters.py`: replace `test_a_tag_with_no_character_is_a_candidate_at_any_line_count` with:
```python
def test_a_tag_with_no_character_needs_twenty_lines(db):
    add_speaker_lines(db, "少女", 19); add_speaker_lines(db, "少年", 20); resolve_speakers(db)
    assert [c.term for c in candidates(db)] == ["少年"]

def test_group_and_mask_tags_are_not_candidates(db):
    add_character(db, "ちゃみ"); add_character(db, "リンダ")
    for tag in ("ちゃみ・リンダ", "？？？"): add_speaker_lines(db, tag, 30)
    resolve_speakers(db)
    assert candidates(db) == []
```
Any other test here that relies on a small unnamed tag being a candidate gets 20 lines.

- [ ] **Step 2: Run and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_style_scope.py tests/translation/test_prepare_characters.py -v`
Expected: FAIL (module missing; small tag still a candidate).

- [ ] **Step 3: Implement** `style_scope.py` as in Interfaces; in `find_speaker_candidates` both loops skip when `not wants_style(name, count, characters)` (the character's `name_jp` for existing characters, the tag for unnamed tags), replacing the existing `< MIN_SPEAKER_LINES` check. `prepare_characters` imports `MIN_SPEAKER_LINES` from `style_scope` so existing imports keep working.

- [ ] **Step 4: Run** the two files plus `tests/translation/test_prepare*.py`; expected PASS (update fixtures that relied on small tags).

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/style_scope.py backend/app/translation/prepare_characters.py backend/tests/translation/test_style_scope.py backend/tests/translation/test_prepare_characters.py
git commit -m "feat: no speaking style for walk-on, group or mask tags"
```

### Task 3: Part B, `merge_held_speakers` declines walk-on holders

**Files:**
- Modify: `backend/app/translation/speaker_merge.py`
- Test: `backend/tests/translation/test_speaker_merge.py`

**Interfaces:**
- Consumes: `wants_style`, `speaker_line_counts`, `WALK_ON_NOTE` (Task 2).
- Produces: a third action `WALK_ON = "walk_on"` in the returned tuples; `merge_message(old_key, WALK_ON, holder)` returns `f'"{old_key}": {WALK_ON_NOTE.lower()} ({holder})'`.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_held_proposal_for_a_walk_on_holder_is_declined(db):
    small = add_character(db, "女の子", aliases=["少女"]); add_speaker_lines(db, "女の子", 2); resolve_speakers(db)
    p = character_proposal(db, "少女", is_new=True)
    [(prop, action, name, old)] = merge_held_speakers(db)
    assert (action, name, old) == (WALK_ON, "女の子", "少女")
    assert prop.status == "declined" and WALK_ON_NOTE in prop.note

def test_a_held_proposal_for_a_big_holder_rekeys_as_before(db): ...
```

Update `holder()` in this file to give the holder 20 lines (`add_speaker_lines(db, KEY, 20)` then `resolve_speakers(db)`) so the existing re-key and merge tests keep their meaning.

- [ ] **Step 2: Run and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_speaker_merge.py -v`
Expected: the new test FAILS.

- [ ] **Step 3: Implement**: before the existing merge or re-key branch, if `not wants_style(holder.name_jp, counts.get(holder.id, 0), characters)`, set `status = "declined"`, append `f" ({WALK_ON_NOTE})"` to the note (after stripping a flag part with `_FLAG_REASON`), and append `(prop, WALK_ON, name, prop.key)`. `counts = speaker_line_counts(db)` once per call.

- [ ] **Step 4: Run** `tests/translation/test_speaker_merge.py` and `tests/translation/test_prepare*.py`; expected PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/speaker_merge.py backend/tests/translation/test_speaker_merge.py
git commit -m "feat: decline held speaker proposals for walk-on holders"
```

### Task 4: Part C, katakana names joined by `・`

**Files:**
- Modify: `backend/app/translation/candidates.py` (`_collect_terms`, the all-`ー` guard in `find_candidates`)
- Test: `backend/tests/translation/test_candidates.py`, `backend/tests/translation/test_audit_candidates.py`, `backend/tests/translation/test_context_evidence.py`

**Interfaces:**
- Produces: `_JOINED_KATAKANA = re.compile(r"(?:[ァ-ヴー]{2,}・)+[ァ-ヴー]{2,}")`; `_collect_terms`' `katakana` set is today's `_KATAKANA` matches plus the joined matches not made only of `ー` and `・`.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_joined_katakana_name_is_one_candidate(...):
    # 6 lines with クリーニング・フェアリー, 10 more with フェアリー alone
    by_term = {c.term: c.count for c in find(...)}
    assert by_term["クリーニング・フェアリー"] == 6
    assert by_term["フェアリー"] == 16

def test_long_mark_and_short_joins_are_not_terms(...):
    # lines holding ー・ー, ア・イ, ーー・ーー five times each
    assert not {"ー・ー", "ア・イ", "ーー・ーー"} & {c.term for c in find(...)}

def test_a_joined_name_a_character_holds_is_not_a_candidate(...):
    # character ニコラ・セフェウス; the name in 5 lines
    assert "ニコラ・セフェウス" not in {c.term for c in find(...)}
```
In `test_audit_candidates.py`, one case: a joined term holding an existing glossary entry (`フェアリー`) is skipped as covered. In `test_context_evidence.py`, one case that a joined term reaches the facts as the whole term.

- [ ] **Step 2: Run and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_candidates.py tests/translation/test_audit_candidates.py tests/translation/test_context_evidence.py -v`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement** per Interfaces; the `find_candidates` guard becomes `all(ch in "ー・" for ch in term)`.

- [ ] **Step 4: Run** the three files and `tests/translation -k "candidate or audit or context or person"`; expected PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/candidates.py backend/tests/translation/test_candidates.py backend/tests/translation/test_audit_candidates.py backend/tests/translation/test_context_evidence.py
git commit -m "feat: katakana names joined by a middle dot are one glossary candidate"
```

### Finish

- [ ] Full backend run: `cd backend && .venv/bin/python -m pytest -n auto`; only the known failures listed above.
- [ ] Hand the branch to plan 2 (same branch), or merge A to C first if the owner wants them deployed alone.
