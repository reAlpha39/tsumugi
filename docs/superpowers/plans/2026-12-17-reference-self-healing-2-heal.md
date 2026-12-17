# Reference self-healing, plan 2 of 2 (Part D, the heal pass) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Reference run asks the style judge again only when a flag's waited-for names are now known, or once when a judge decision was made on mixed samples, and declines machine-made styles for walk-on, group and mask tags without a model call.

**Architecture:** Verdict bookkeeping (`labeled`, `gate_name`, `waiting`, `is_known`) lives in `style_judge.py`, pure. Selection and the writes for the heal live in a new `app/translation/style_heal.py`. `prepare.py` gets thin wiring: a walk-on decline step before the judge phase and a heal step after `_judge_styles`, through `_judge_all` with a status list and an adding mode.

**Tech Stack:** Python 3.12, SQLAlchemy, pytest (`backend/`).

**Spec:** `docs/superpowers/specs/2026-12-17-reference-self-healing-design.md` (Part D). Builds on plan 1 (`2026-12-17-reference-self-healing-1-abc.md`): uses `style_scope.wants_style`, `speaker_line_counts`, `WALK_ON_NOTE` and the labelled `_style_judge_parts`.

## Global Constraints

- Same branch as plan 1 (`feat/reference-self-healing`), after plan 1's tasks.
- Never touch an owner decision: a proposal the owner accepted, edited or rejected, or a style in the character's `user_edited_fields`.
- The heal adds nothing to the glossary or characters, and guesses no nickname owner.
- Item 3 calls no model and runs with or without a Judge runner; items 1 and 2 need the Judge runner.
- Every write happens under `env.shared.lock` after re-reading the proposal and its character.
- Never run anything that calls `open_db` on a live project.
- Full backend run at the end: `cd backend && .venv/bin/python -m pytest -n auto`; only the known failures.

## Review Focus

- A flag again whose reason quotes only names already known writes `waiting: []` and is never asked again (no loop). Test in Task 1 and Task 4.
- A reason with an apostrophe (`Nana's style names 'Okura'`) gives exactly `["Okura"]`. Test in Task 1.
- The owner accepts or edits the proposal between selection and the write: nothing is written for it. Test in Task 4.
- A judge-accepted style the owner edited since: item 2 and item 3 leave it alone (rollback refused, logged). Test in Task 3 and Task 4.
- `job.summary["style_judge"]` keeps the first pass's counts after the heal. Test in Task 4.

---

### Task 1: Verdict bookkeeping in `style_judge.py`

**Files:**
- Modify: `backend/app/translation/style_judge.py`
- Modify: `backend/app/translation/prepare.py` (`_settle_style_batch` writes `judged_record`)
- Test: `backend/tests/translation/test_style_judge.py`

**Interfaces:**
- Produces:
  - `QUOTED_NAME = re.compile(r"(?<!\w)'([^']{1,40})'(?!\w)")`
  - `ADDRESS_SUFFIX = re.compile(r"-(?:kun|san|chan|sama|senpai|sensei|dono|tan)$", re.IGNORECASE)`
  - `is_known(name: str, characters: Sequence[Character], glossary: Sequence[GlossaryEntry]) -> bool`: `_plain(ADDRESS_SUFFIX.sub("", name.strip()))` equals `_plain` of a character's `name_en`, `given_en`, `family_en` or `speaker_en`, or of an entry's `target_term` (non-blank only). Whole-string equality, no prefix match.
  - `gate_name(gate: str) -> str`: the text after `f"{UNKNOWN_NAME}: "` when `gate` starts with it, else `""`.
  - `quoted_names(reason: str) -> list[str]`: `QUOTED_NAME` matches, stripped, in order, unique.
  - `judged_record(settled: Settled, runner: str, characters, glossary) -> dict`: `{"verdict", "reason", "runner", "labeled": True}`, plus `gate` and `gate_name` when the gate fired, plus on a flag `waiting`: the gate name and the quoted names that are not `is_known` now.
  - `style_verdict(prop: Proposal, reply: Reply | None, characters, glossary) -> Settled | None`: the body of `settle_style` after its guard (verdict parsing, edit, gate). `settle_style` keeps its guard and calls it.

- [ ] **Step 1: Write the failing tests**

```python
def test_quoted_names_ignore_apostrophes():
    assert quoted_names("Nana's style names 'Okura' and 'Cleaning Fairy-san'.") == ["Okura", "Cleaning Fairy-san"]

def test_is_known_is_whole_name_only(db):
    chars = [add_character(db, "倉嶋 蘭", name_en="Ran Kurashima", given_en="Ran", family_en="Kurashima")]
    fairy = GlossaryEntry(source_term="フェアリー", target_term="Fairy")
    assert is_known("Ran-chan", chars, [fairy])
    assert not is_known("Cleaning Fairy-san", chars, [fairy])
    assert is_known("Cleaning Fairy-san", chars, [fairy, GlossaryEntry(source_term="クリーニング・フェアリー", target_term="Cleaning Fairy")])
    assert not is_known("Okura", chars, [fairy])

def test_a_flag_records_the_names_it_waits_for(project_ctx):
    # judge flags with text "Uses the unlisted nickname 'Okura'."
    assert judged["waiting"] == ["Okura"] and judged["labeled"] is True

def test_a_flag_quoting_only_known_names_waits_for_nothing(project_ctx):
    # 'Arisu' is ARISU's given_en
    assert judged["waiting"] == []

def test_a_gate_flag_records_its_name(project_ctx):
    # style "Calls him Kazuto-kun." accepted by the judge, turned into a flag by the gate
    assert judged["gate_name"] == "Kazuto-kun" and judged["waiting"] == ["Kazuto-kun"]

def test_an_accepted_style_is_labeled(project_ctx):
    assert judged["labeled"] is True and "waiting" not in judged
```

- [ ] **Step 2: Run and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_style_judge.py -v`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement** per Interfaces; `_settle_style_batch` replaces its inline `judged` dict with `judged_record(settled, judge.name, characters, glossary)`.

- [ ] **Step 4: Run** `tests/translation/test_style_judge.py`; expected PASS (existing assertions on `judged` keys still hold: the old keys are unchanged).

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/style_judge.py backend/app/translation/prepare.py backend/tests/translation/test_style_judge.py
git commit -m "feat: style verdicts record the names a flag waits for"
```

### Task 2: `_judge_all` takes statuses and can add to the counts

**Files:**
- Modify: `backend/app/translation/prepare.py` (`_judge_all`, `_judge_batch`, `_suggest_for_flags`)
- Test: `backend/tests/translation/test_prepare_judge.py`

**Interfaces:**
- Produces: `_judge_all(env, judge, ids, *, parts_for, settle_with, key="judge", statuses: tuple[str, ...] = ("pending",), reset: bool = True)` and `_judge_batch(..., statuses: tuple[str, ...] = ("pending",))`, filtering with `Proposal.status.in_(statuses)`. With `reset=False`, `_judge_all` leaves `job.summary[key]` as it is (the step is still written). `_suggest_for_flags` passes `statuses=("flagged",)`.

- [ ] **Step 1: Write the failing test**

```python
def test_judge_all_without_reset_adds_to_the_counts(project_ctx):
    # call _judge_all twice on one job with key="style_judge", the second with reset=False
    assert summary["style_judge"]["asked"] == first_asked + second_asked
```

- [ ] **Step 2: Run** `tests/translation/test_prepare_judge.py -k reset`; expected FAIL (unknown argument).

- [ ] **Step 3: Implement** per Interfaces; no other caller changes behaviour.

- [ ] **Step 4: Run** `tests/translation/test_prepare_judge.py tests/translation/test_style_judge.py`; expected PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/prepare.py backend/tests/translation/test_prepare_judge.py
git commit -m "refactor: judge passes take a status list and can add to their counts"
```

### Task 3: Item 3, decline walk-on styles before the judge

**Files:**
- Create: `backend/app/translation/style_heal.py`
- Modify: `backend/app/translation/prepare.py` (new `_decline_walk_on_styles(env)`, called in the run before the judge block)
- Test: `backend/tests/translation/test_style_heal.py`

**Interfaces:**
- Consumes: `wants_style`, `speaker_line_counts`, `WALK_ON_NOTE` (plan 1); `proposals.rollback`, `ProposalConflict`; `speaker_merge._FLAG_REASON`.
- Produces: `decline_walk_on_styles(db: Session) -> list[tuple[Proposal, str]]` in `style_heal.py`, each with its outcome: `"declined"`, `"rolled back and declined"` or `"refused: <message>"`. It acts on character proposals that are not `is_new` and whose character (by `name_jp == key`) exists and fails `wants_style(name_jp, counts.get(id, 0), characters)`:
  - pending or flagged: declined, note `_FLAG_REASON` stripped then `f" ({WALK_ON_NOTE})"` appended;
  - accepted, only when the character's `personality_prompt` equals `payload["style"]` and `"personality_prompt"` is not in its `user_edited_fields`: `rollback()` then declined as above; a `ProposalConflict` leaves it accepted and returns `"refused: ..."`.
- `_decline_walk_on_styles(env)`: under `env.shared.lock`, logs one line per result (`Declined the style of "<key>": no speaking style for a walk-on, group or mask tag`, with "rolled back and" when so; a refusal as a `warning`), sets `job.summary["walk_on_declined"]` to the declined count, commits. Called when the run is not stopped and has not hit the failed limit, before `if judge is not None ...`, with or without a judge.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_flagged_style_for_a_small_character_is_declined_without_a_model_call(project_ctx): ...
def test_a_judge_accepted_style_for_a_small_character_is_rolled_back_and_declined(project_ctx):
    # character style empty afterwards, proposal declined, note ends with WALK_ON_NOTE
def test_an_owner_accepted_style_for_a_small_character_is_untouched(project_ctx):
    # personality_prompt in user_edited_fields
def test_an_edited_style_refuses_the_rollback(project_ctx):
    # personality_prompt differs from payload style: stays accepted, a warning logged
def test_a_pending_style_for_a_small_character_never_reaches_the_judge(project_ctx):
    assert style_requests(judge) == []
def test_a_big_characters_proposals_are_untouched(project_ctx): ...
def test_walk_on_declines_run_without_a_judge_runner(project_ctx): ...
def test_walk_on_declines_are_counted(project_ctx):
    assert summary["walk_on_declined"] == 2
```

- [ ] **Step 2: Run** `tests/translation/test_style_heal.py`; expected FAIL (module missing).

- [ ] **Step 3: Implement** per Interfaces. Existing style judge tests seed characters with no lines: give `seed` in `test_style_judge.py` 20 lines for the character so item 3 does not decline them.

- [ ] **Step 4: Run** `tests/translation/test_style_heal.py tests/translation/test_style_judge.py tests/translation/test_speaker_merge.py`; expected PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/style_heal.py backend/app/translation/prepare.py backend/tests/translation/test_style_heal.py backend/tests/translation/test_style_judge.py
git commit -m "feat: decline machine-made styles for walk-on, group and mask tags"
```

### Task 4: Items 1 and 2, the heal after the style judge

**Files:**
- Modify: `backend/app/translation/style_heal.py`
- Modify: `backend/app/translation/prepare.py` (new `_heal_styles(env, judge)` and `_settle_heal_batch`, called after `_judge_styles`)
- Test: `backend/tests/translation/test_style_heal.py`

**Interfaces:**
- Consumes: Task 1 (`is_known`, `quoted_names`, `gate_name`, `judged_record`, `style_verdict`), Task 2 (`statuses`, `reset`), plan 1 (`wants_style`, `speaker_line_counts`, labelled `_style_judge_parts`).
- Produces in `style_heal.py`:
  - `waited_names(judged: Mapping) -> list[str]`: `judged["waiting"]` when the key exists, else `[gate_name(judged.get("gate", "")), *quoted_names(judged.get("reason", ""))]` without blanks.
  - `heal_reason(prop, holder: Character | None, characters, glossary, counts: Mapping[int, int], sample_lines: Mapping[int, Line]) -> str | None`: `"names"`, `"samples"` or `None`, by the spec's items 1 and 2. Always `None` when `prop.kind != "character"`, `payload["is_new"]`, `holder is None`, `not wants_style(...)`, or `judged` missing or `judged["runner"]` in (`""`, `"name check"`). Flagged and holder has no style: `"names"` when `waited_names` is non-empty and all `is_known`; else `"samples"` when not `labeled` and a sample line's `character_id != holder.id`. Accepted with `judged["verdict"]` in (`accept`, `edit`), not `labeled`, holder style equals `payload["style"]` and not owner-edited, and a sample line from another character: `"samples"`.
  - `apply_heal(db, prop, holder, settled: Settled, runner: str, characters, glossary) -> str`: outcome `"accepted"`, `"edited"`, `"flagged"` or `"failed: <message>"`, per the spec's "What the reply does" (flagged: strip `_FLAG_REASON`, then `accept(..., mark_owner=False)` and the "(Accepted by the judge: ...)" note, or a direct re-flag with one fresh `(Flagged by the judge: ...)` part; accepted: `judged` only, or style written to `personality_prompt` and `payload["style"]` together, or `rollback()` then `flag()`). Always writes `payload["judged"] = judged_record(...)` on success.
- `_heal_styles(env, judge)`: selects ids with `heal_reason` (reading characters, glossary, counts and sample lines once), then `_judge_all(env, judge, ids, parts_for=_style_judge_parts, settle_with=_settle_heal_batch, key="style_judge", statuses=("flagged", "accepted"), reset=False)`.
- `_settle_heal_batch`: under the lock (as `_judge_batch` already holds it), re-reads each proposal and its holder, skips it when `heal_reason` is now `None`, runs `style_verdict` then `apply_heal`, tallies and logs `Judge re-checked the style of "<key>" (<'X' is now known | its samples now name their speakers>): <outcome>`.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_flag_waiting_for_okura_is_asked_once_okura_is_known(project_ctx):
    # flagged with judged {"reason": "Uses the unlisted nickname 'Okura'.", "runner": "judge"}; glossary オクラ = Okura accepted
    assert len(heal_requests) == 1 and prop.status == "accepted"
    # second run on the same project:
    assert heal_requests_second_run == []

def test_a_flag_waiting_for_an_unknown_name_is_not_asked(project_ctx): ...
def test_a_flag_that_waits_for_nothing_and_is_labeled_is_never_asked(project_ctx): ...
def test_a_flag_again_quoting_only_known_names_is_not_asked_again(project_ctx):
    # heal reply flags with text "Two voices; 'Okura' is fine." -> waiting []
def test_cleaning_fairy_waits_for_the_whole_name(project_ctx):
    # only フェアリー = Fairy: not asked; add クリーニング・フェアリー = Cleaning Fairy: asked
def test_an_old_gate_flag_is_asked_once_the_name_is_known(project_ctx):
    # judged {"gate": f"{UNKNOWN_NAME}: Kazuto-kun"}; character given_en Kazuto
def test_a_judge_accepted_style_with_a_neighbour_line_is_asked_once(project_ctx): ...
def test_a_judge_accepted_style_with_only_its_own_lines_is_not_asked(project_ctx): ...
def test_a_flag_reply_rolls_back_a_judge_accepted_style(project_ctx):
    assert character_style == "" and prop.status == "flagged"
def test_an_edit_reply_updates_style_and_payload_and_roll_back_still_works(project_ctx): ...
def test_heal_accept_leaves_no_flag_part_in_the_note(project_ctx): ...
def test_a_flag_to_flag_answer_leaves_one_flag_part(project_ctx):
    assert prop.note.count("(Flagged by") == 1
def test_owner_decisions_are_never_asked(project_ctx):
    # owner-accepted, owner-edited style, rejected, is_new
def test_a_proposal_the_owner_accepted_mid_run_is_not_written(project_ctx):
    # fake judge's answer() accepts the proposal through the API session before replying
def test_heal_counts_add_to_the_first_pass(project_ctx):
    assert summary["style_judge"]["asked"] == first + healed
def test_the_heal_request_carries_the_speaker_labels(project_ctx):
    assert "(context) [" in heal_requests[0].user
def test_no_heal_without_a_judge_runner(project_ctx): ...
```

- [ ] **Step 2: Run** `tests/translation/test_style_heal.py`; expected the new tests FAIL.

- [ ] **Step 3: Implement** per Interfaces. In the run, after `_judge_styles(judge_env, judge)`: `if not _is_stopped(env): _heal_styles(judge_env, judge)`.

- [ ] **Step 4: Run** `tests/translation/test_style_heal.py tests/translation/test_style_judge.py tests/translation/test_prepare_judge.py tests/translation/test_speaker_merge.py`; expected PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/style_heal.py backend/app/translation/prepare.py backend/tests/translation/test_style_heal.py
git commit -m "feat: re-ask the style judge when a flag's names become known or its samples were mixed"
```

### Finish

- [ ] Full backend run: `cd backend && .venv/bin/python -m pytest -n auto`; only the known failures.
- [ ] Whole-branch review (plans 1 and 2 together).
- [ ] After merge: AGENTS.md status entry, `docs/known-limits.md` ("Reference self-healing": a flag with no quoted name is never re-asked; one tag naming several people still shares one character), and the spec's field check on `one-night-after` after deploy.
