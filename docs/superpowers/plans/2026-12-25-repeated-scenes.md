# Repeated Scenes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A pipeline run translates a scene the game stores twice only once, and writes the first copy's final English into the other copies when the run ends.

**Architecture:** A new module, `repeats.py`, finds runs of 10 or more identical lines and says which `untranslated` lines are copies ("held" lines). Draft leaves the held lines out, so every later stage skips them with no change of its own. `_finish_pipeline` works the set out again and copies the English over. Nothing is stored.

**Tech Stack:** Python 3.12, SQLAlchemy and SQLite; React and TypeScript for one label; pytest, vitest.

**Spec:** `docs/superpowers/specs/2026-12-24-repeated-scenes-design.md` (read it with this plan).

## Global Constraints

- `MIN_RUN = 10` (lines in a repeated run) and `HELD_GAP = 10` (held lines between two selected lines that end a chunk).
- Only in a pipeline run (`job.options["pipeline"]`). `POST /jobs` works as today.
- With nothing held, every chunk and prompt is identical to today's.
- A copy is written with stage `tm`, author `rule`, action `copied`, note `Copied from #<first id>.` and the run's `job_id`. It never becomes `reviewed` or `approved`.
- No setting, no new column, no change to a prompt template, `select_lines` or the export.
- Tests first. Commits are `<type>: <description>`. Never call `open_db` on a live project. No model calls anywhere in this plan.

## Setup

- [ ] From `main`: `git worktree add .claude/worktrees/repeated-scenes -b feat/repeated-scenes`. Other sessions use the main checkout.
- [ ] Copy the spec and this plan into the worktree and commit them: `docs: spec and plan for repeated scenes`.
- [ ] `ln -s /Users/spica/code/oss/game-translator/backend/.venv backend/.venv`, and `npm ci` in `frontend/`. Backend tests run from `backend/` as `.venv/bin/python -m pytest`, written `pytest` below. Stage files by name, so the link is never committed.

## Review Focus

1. **Every line of the run is a copy** (the owner translated the other files first, then runs `main_36` alone): no runner call, the copies are filled, the run ends `done`. Pinned in Task 3: `test_a_run_of_only_copies_makes_no_call`.
2. **The owner corrects the first copy while the run is going:** the copy gets the corrected text. Pinned in Task 3: `test_an_owner_edit_during_the_run_is_kept`.
3. **The pipeline runs again after the copies are in place:** nothing is held, sent or copied a second time. Pinned in Task 3: `test_a_second_run_does_nothing`.
4. **A long stretch of identical lines in one file** (30 times 「…………」): one group, no crash, no line linked to a different text. Pinned in Task 1: `test_identical_lines_form_one_group`.
5. **A repeated line whose source no longer parses:** skipped as today, and never reported as "Not copied". Pinned in Task 1: `test_a_line_that_no_longer_parses_is_not_held`.

## Files

| File | Change |
|---|---|
| `backend/app/translation/repeats.py` | New: grouping, `held_lines`, `copy_repeats` |
| `backend/app/translation/pipeline.py` | `_start` holds the copies, `_finish_pipeline` copies them |
| `backend/app/translation/chunker.py` | `make_chunks` breaks at a held scene |
| `backend/app/queries.py` | `tm` in the review and polish filters |
| `backend/app/needs_reasons.py`, `backend/app/api/lines.py` | The "Not copied" Triage reason |
| `frontend/src/components/run/stages.ts` | The `tm` label |
| `backend/tests/repeat_helpers.py` | New: the scripts the tests repeat |

---

### Task 1: Find the copies

**Files:**
- Create: `backend/app/translation/repeats.py`, `backend/tests/repeat_helpers.py`
- Test: `backend/tests/translation/test_repeats.py` (new)

**Interfaces:**
- Consumes: `chunker._parses(line, config) -> bool`, `app.projects.parser_config(project)`, `app.importer.ORPHANED`.
- Produces:
  - `MIN_RUN = 10`
  - `class SceneLine(NamedTuple)`: `id: int`, `file_id: int`, `key: tuple[str, str | None, str]` (`line_type`, `speaker_raw`, `source_raw`)
  - `class HeldLine(NamedTuple)`: `file_id: int`, `ordinal: int`, `first_id: int`
  - `repeat_groups(lines: Sequence[SceneLine]) -> list[list[int]]`: groups of two or more ids, each in the order given
  - `held_lines(db: Session, scope: dict) -> dict[int, HeldLine]`, keyed by the copy's id
  - test helpers `SCENE` and `add_script(db, path, sources, *, speaker=None, **fields) -> list[int]`

- [ ] **Step 1: Write the test helper** `backend/tests/repeat_helpers.py`:

```python
"""Scripts that repeat a scene, for the repeated-scene tests."""

from sqlalchemy.orm import Session

from app.db.models import Line, ScriptFile

SCENE = [f"場面{n}" for n in range(10)]


def add_script(db: Session, path: str, sources: list[str], *, speaker: str | None = None, **fields) -> list[int]:
    """One script whose lines hold `sources` in order; returns the line ids."""
    script = ScriptFile(relative_path=path, source_sha256="x")
    db.add(script)
    db.flush()
    lines = [
        Line(file_id=script.id, ordinal=n, line_type="dialogue" if speaker else "narration", speaker_raw=speaker,
             source_raw=text, source_hash=f"h{n}", **fields)
        for n, text in enumerate(sources)
    ]
    db.add_all(lines)
    db.commit()
    return [line.id for line in lines]
```

- [ ] **Step 2: Write the failing tests** in `test_repeats.py`:

```python
def scene(start, file, texts=SCENE, speaker=None):
    return [SceneLine(start + n, file, ("narration", speaker, text)) for n, text in enumerate(texts)]


def test_ten_matching_lines_in_another_file_link():
    assert repeat_groups(scene(0, 1) + scene(100, 2)) == [[n, 100 + n] for n in range(10)]


@pytest.mark.parametrize("second", [
    scene(100, 2, SCENE[:9]),  # nine lines
    scene(100, 2, speaker="愛"),  # another speaker
    scene(100, 2, [*SCENE[:5], "別", *SCENE[6:]]),  # another line in the middle
    scene(100, 2, SCENE[:5]) + scene(200, 3, SCENE[5:]),  # the run crosses a file end
])
def test_anything_less_than_ten_equal_lines_in_one_file_does_not_link(second):
    assert repeat_groups(scene(0, 1) + second) == []


def test_a_repeat_inside_one_file_links():
    assert repeat_groups(scene(0, 1) + scene(50, 1, ["間"]) + scene(100, 1)) == [[n, 100 + n] for n in range(10)]


def test_a_run_that_overlaps_itself_does_not_link():
    assert repeat_groups(scene(0, 1, ["あ", "い"] * 8)) == []


def test_identical_lines_form_one_group():
    assert repeat_groups(scene(0, 1, ["…………"] * 30)) == [list(range(30))]


def test_three_copies_form_groups_of_three():
    assert repeat_groups(scene(0, 1) + scene(100, 2) + scene(200, 3)) == [[n, 100 + n, 200 + n] for n in range(10)]


def firsts(held):
    return {copy: h.first_id for copy, h in held.items()}


def test_the_later_copy_is_held(db):
    first, copy = add_script(db, "a.ks", SCENE), add_script(db, "b.ks", SCENE)
    held = held_lines(db, {})
    assert firsts(held) == dict(zip(copy, first))
    assert held[copy[3]] == HeldLine(db.get(Line, copy[3]).file_id, 3, first[3])


@pytest.mark.parametrize("a, c, wins", [
    ("accepted", "approved", "c"), ("accepted", "reviewed", "c"), ("drafted", "accepted", "c"),
    ("accepted", "accepted", "a"), ("untranslated", "drafted", "c"), ("orphaned", "drafted", "c"),
])
def test_the_first_copy_is_the_best_line_with_english(db, a, c, wins):
    english = lambda status: {} if status == "untranslated" else {"translation": "E"}
    ids = {"a": add_script(db, "a.ks", SCENE, status=a, **english(a)), "b": add_script(db, "b.ks", SCENE),
           "c": add_script(db, "c.ks", SCENE, status=c, **english(c))}
    held = firsts(held_lines(db, {}))
    assert [held[i] for i in ids["b"]] == ids[wins]
    assert set(held) == set(ids["b"]) | (set(ids["a"]) if a == "untranslated" else set())


def test_a_first_copy_outside_the_scope_needs_english(db):
    outside, inside = add_script(db, "a.ks", SCENE), add_script(db, "b.ks", SCENE)
    scope = {"file_ids": [db.get(Line, inside[0]).file_id]}
    assert held_lines(db, scope) == {}
    db.query(Line).filter(Line.id.in_(outside)).update({"status": "accepted", "translation": "E"})
    assert firsts(held_lines(db, scope)) == dict(zip(inside, outside))


def test_a_line_that_no_longer_parses_is_not_held(db):
    texts = [*SCENE[:4], "い[voice", *SCENE[5:]]
    add_script(db, "a.ks", texts)
    copy = add_script(db, "b.ks", texts)
    assert set(held_lines(db, {})) == set(copy) - {copy[4]}
```

- [ ] **Step 3: Run them.** `pytest tests/translation/test_repeats.py`. Expected: an import error for `app.translation.repeats`.
- [ ] **Step 4: Implement `repeat_groups`.** Slide a window of `MIN_RUN` lines over each file. Keep the earliest position of every window, and link a later equal window line by line when it is in another file, or in the same file and at least `MIN_RUN` lines further on. Linked lines merge with union-find. This is the measured rule (it gave the spec's 659 lines), so keep its shape:

```python
    first: dict[tuple, int] = {}
    for i in range(len(lines) - MIN_RUN + 1):
        if lines[i].file_id != lines[i + MIN_RUN - 1].file_id:
            continue
        j = first.setdefault(tuple(line.key for line in lines[i : i + MIN_RUN]), i)
        if j != i and (lines[j].file_id != lines[i].file_id or j + MIN_RUN <= i):
            for n in range(MIN_RUN):
                link(i + n, j + n)  # the lower index becomes the root
```

- [ ] **Step 5: Implement `held_lines`.** Read the columns it needs (not `Line` objects) for every line that is not orphaned, ordered by `file_id`, then `ordinal`. In each group:
  - A line has English when its `translation` is neither `None` nor `""`.
  - The first copy is the line with English of the best status (`approved` and `reviewed` equal, then `accepted`, then `drafted`), and the earliest within it. With none, it is the earliest `untranslated` line in scope. With neither, the group holds nothing.
  - Every other `untranslated` line in scope is held, unless `_parses` refuses it. Load a `Line` only for that check.
- [ ] **Step 6: Run the tests again.** Expected: all pass.
- [ ] **Step 7: Commit.** `feat: find the scenes a game stores twice`

---

### Task 2: Copy the English when a run ends

This comes before the hold, so the branch never has a state that leaves lines Japanese.

**Files:**
- Modify: `backend/app/translation/repeats.py`
- Modify: `backend/app/translation/pipeline.py:2357` (`_finish_pipeline`)
- Modify: `backend/app/queries.py:103` (`needs_review_filter`), `:145` (`needs_polish_filter`), with their docstrings
- Modify: `backend/app/needs_reasons.py:10` (`REASON_GROUPS`), `backend/app/api/lines.py:39` (`_FAILURE_LABELS`)
- Modify: the action comment on `AiResponse.action` in `backend/app/db/models.py` (add `copied`)
- Test: `backend/tests/translation/test_repeats.py`, `test_review_select.py`, `test_fluency_select.py`, `backend/tests/test_needs_reasons.py`

**Interfaces:**
- Consumes: Task 1.
- Produces:
  - `class Copied(NamedTuple)`: `line_ids: list[int]`, `accepted: int`, `missing: list[int]` (copies whose first copy has no English)
  - `copy_repeats(db: Session, job_id: int, held: Mapping[int, HeldLine]) -> Copied`: writes the lines, revisions and responses. It does not touch the job and does not commit.
  - `pipeline._held(db: Session, job: Job) -> dict[int, HeldLine]`: `{}` unless `job.options.get("pipeline")`, else `held_lines(db, job.scope or {})`
  - The Triage reason `("not-copied", "Not copied")`, placed after `("runner-error", "Runner error")`

- [ ] **Step 1: Write the failing tests** in `test_repeats.py`. `pair(db, first, copy)` adds `a.ks` and `b.ks` with `SCENE`, sets the given fields on the first line of each, runs `apply_qc` on the first copy and restores its given status, and returns the two `Line` rows. `FLAG = {"stage": "review", "author": "api:x", "note": "who speaks?"}` and `LONG = "word " * 60` (too long for the 60 x 3 box).

```python
def copied(db, make_job):
    job = make_job(stage="draft", options={"pipeline": True})
    return job, copy_repeats(db, job.id, held_lines(db, {}))


@pytest.mark.parametrize("status, expected", [
    ("approved", "accepted"), ("reviewed", "accepted"), ("accepted", "accepted"), ("drafted", "drafted"),
])
def test_a_copy_takes_the_text_and_is_at_most_accepted(db, make_job, status, expected):
    first, copy = pair(db, {"status": status, "translation": "English."}, {})
    job, result = copied(db, make_job)
    assert (copy.translation, copy.status, copy.qc_status) == ("English.", expected, "clean")
    assert result.line_ids == [copy.id] and result.accepted == (expected == "accepted")
    revision = db.query(Revision).filter_by(line_id=copy.id).one()
    assert (revision.stage, revision.author, revision.job_id, revision.text) == ("tm", "rule", job.id, "English.")
    response = db.query(AiResponse).filter_by(line_id=copy.id).one()
    assert (response.stage, response.author, response.action, response.note) == (
        "tm", "rule", "copied", f"Copied from #{first.id}.")
    assert (response.job_id, response.revision_id) == (job.id, revision.id)


def test_a_flag_goes_with_a_draft(db, make_job):
    first, copy = pair(db, {"status": "drafted", "translation": "English.", "flags": [FLAG]}, {})
    copied(db, make_job)
    assert (copy.status, copy.flags) == ("drafted", [FLAG])
    assert copy.flags is not first.flags


@pytest.mark.parametrize("size, status, issues", [(None, "accepted", []), (60, "drafted", ["BOX_OVERFLOW"])])
def test_a_dismissed_warning_counts_only_at_the_same_font_size(db, make_job, size, status, issues):
    _, copy = pair(db, {"status": "accepted", "translation": LONG, "qc_ignored": ["BOX_OVERFLOW"]}, {"font_size": size})
    copied(db, make_job)
    assert (copy.status, [i["rule"] for i in copy.qc_issues]) == (status, issues)
```

In `test_a_copy_takes_the_text...` the other nine lines of the two scripts are untranslated pairs, so `result.missing` holds the nine other copies: assert that too.

For `_finish_pipeline`, called directly with a pipeline job whose log is empty:

```python
def test_the_end_of_a_run_copies_counts_and_reports(db, make_job):
    first, copy = pair(db, {"status": "accepted", "translation": "English."}, {})
    job = make_job(stage="draft", options={"pipeline": True})
    _finish_pipeline(db, job, "done")
    assert job.status == "done_with_errors"  # nine copies have no first copy in English
    assert job.summary["accepted"] == 1 and job.summary["files"] == {"b.ks": 1}
    messages = [e.message for e in db.query(JobEvent).filter_by(job_id=job.id)]
    assert "Copied 1 line of repeated scenes, 1 accepted" in messages
    assert "9 lines not copied: their first copy has no translation" in messages
    missing = [copy.id + n for n in range(1, 10)]
    assert job.log == [{"line_ids": missing, "error": "Not copied: the first copy has no translation"}]
    labels = queue_reasons(db)  # app.api.lines
    assert labels[copy.id + 1] == ["Not copied"] and copy.id not in labels


def test_a_failed_run_copies_nothing(db, make_job):
    _, copy = pair(db, {"status": "accepted", "translation": "English."}, {})
    _finish_pipeline(db, make_job(stage="draft", options={"pipeline": True}), "failed")
    assert copy.status == "untranslated"
```

And one case in each filter's test file: a drafted line with a `review` (or `fluency`) answer at `t0` and a `tm` revision at `t1` needs review (or polish) again. Add `"not-copied"` after `"runner-error"` in `test_reason_groups_order_and_labels`.

- [ ] **Step 2: Run them.** `pytest tests/translation/test_repeats.py tests/translation/test_review_select.py tests/translation/test_fluency_select.py tests/test_needs_reasons.py`. Expected: the new cases fail, the rest pass.
- [ ] **Step 3: Implement `copy_repeats`.** Build `qc_env(db)` and the parser config once. For each held line whose first copy has English, in the order of `held`:
  1. Set `translation`, `status = "drafted"`, `flags` (a new list of the first copy's when it is `drafted`, else `[]`) and `qc_ignored` (a new list of the first copy's when `font_size` is equal, else `[]`).
  2. Call `apply_qc(line, config, env)`, which finds the line's address itself.
  3. Set `accepted` when the first copy is `accepted`, `reviewed` or `approved` and `qc_status` is `clean`.
  4. Add the `Revision`, flush for its id, then add the `AiResponse`.
- [ ] **Step 4: Wire it into `_finish_pipeline`,** right after `accept_clean` and before the "awaiting" counts, only when `outcome != "failed"`:
  - Add the copies accepted to `summary["accepted"]`. The message `Accepted N lines` keeps `accept_clean`'s own count.
  - Add the copies per file to `summary["files"]`, by `ScriptFile.relative_path`.
  - After the `Accepted` event, record `Copied N lines of repeated scenes, M accepted` when there are any, and `N lines not copied: their first copy has no translation` when any are missing (one line: `Copied 1 line of repeated scenes, …`, `1 line not copied: its first copy has no translation`).
  - Add one `job.log` entry for all missing copies together, and turn an outcome of `done` into `done_with_errors`. One entry, because `failed_chunks` (`api/jobs.py:156`) and the Logs page count entries.
- [ ] **Step 5: Add `tm`** to both filters' stage lists, the reason group, and `"Not copied"` to `_FAILURE_LABELS`.
- [ ] **Step 6: Run the tests again, then `pytest tests/translation tests/api tests/test_needs_reasons.py -n auto`.** Expected: only the failures `AGENTS.md` lists as known.
- [ ] **Step 7: Commit.** `feat: a run ends by copying a repeated scene's English`

---

### Task 3: Hold the copies back

**Files:**
- Modify: `backend/app/translation/chunker.py:79` (`make_chunks`)
- Modify: `backend/app/translation/pipeline.py:1922` (`_start`: the draft, review and fluency branches)
- Test: `backend/tests/translation/test_prompt_chunker.py`, `backend/tests/translation/test_pipeline_repeats.py` (new), `backend/tests/api/test_continue_run.py`

**Interfaces:**
- Consumes: Tasks 1 and 2.
- Produces: `HELD_GAP = 10` and `make_chunks(lines: list[Line], size: int = CHUNK_SIZE, held: Collection[tuple[int, int]] = ()) -> list[list[Line]]`, where `held` is `(file_id, ordinal)` pairs.

- [ ] **Step 1: Write the failing chunk tests** in `test_prompt_chunker.py`:

```python
def _without(lines, held):
    return [line for line in lines if (line.file_id, line.ordinal) not in held]


@pytest.mark.parametrize("count, sizes", [(9, [21]), (10, [5, 15])])
def test_ten_held_lines_end_a_chunk(many_lines, count, sizes):
    held = {(many_lines[0].file_id, n) for n in range(5, 5 + count)}
    assert [len(c) for c in make_chunks(_without(many_lines[:30], held), 30, held)] == sizes


def test_a_chunk_after_a_held_scene_fills_up_again(many_lines):
    held = {(many_lines[0].file_id, n) for n in range(10, 20)}
    chunks = make_chunks(_without(many_lines, held), 30, held)
    assert [(c[0].ordinal, c[-1].ordinal) for c in chunks] == [(0, 9), (20, 49), (50, 74)]


def test_held_lines_of_another_file_do_not_count(many_lines):
    held = {(many_lines[0].file_id + 1, n) for n in range(75)}
    assert make_chunks(many_lines, 30, held) == make_chunks(many_lines, 30)
```

- [ ] **Step 2: Write the failing pipeline tests** in `test_pipeline_repeats.py`. The `ctx` fixture is `project_ctx` with `SAMPLE_CONFIG` as its parser config. `scripts(ctx, **paths)` calls `add_script` for each. `sent(runner)` is every line id the runner was asked about. `run(ctx, make_job_ctx, draft=..., **runners)` runs a job with `options={"pipeline": True}` and returns its id; it takes `scope` too.

| Test | Setup | Assertions |
|---|---|---|
| `test_a_copy_is_never_sent_and_gets_the_final_text` | `a.ks` and `b.ks` hold `SCENE`; Review keeps; Fluency rewrites `a[0]` to `Polished.` | `set(sent(r)) == set(a)` for Draft, Review and Fluency; `b`'s translations equal `a`'s, `b[0]` is `Polished.`; all 20 `accepted`; job `done`; `summary["files"] == {"a.ks": 10, "b.ks": 10}`; `summary["accepted"] == 20`; events hold `Held 10 lines of repeated scenes; they get the first copy's English when the run ends` and `Copied 10 lines of repeated scenes, 10 accepted` |
| `test_a_held_scene_splits_the_chunks_of_every_stage` | `a.ks` = `SCENE`; `b.ks` = 3 other lines, `SCENE`, 3 other lines; Review and Fluency on | 3 requests on each of the three runners; events hold `Draft: 16 lines, 3 chunks of up to 30 lines`, the same for `Review`, and `Fluency: 16 lines, 3 chunks of up to 10 lines` |
| `test_a_flagged_first_copy_gives_a_flagged_draft` | Review flags `a[2]` | `b[2]` is `drafted` with `a[2]`'s flags; both are in `needs_you_filter`; the other nine of `b` are `accepted` |
| `test_a_first_copy_that_failed_leaves_its_copy_in_triage` | Draft is `FakeRunner(drop=[a[4]])` | `a[4]` and `b[4]` stay `untranslated`; the last `job.log` entry holds only `b[4]`; both are in `needs_you_filter`; job `done_with_errors` |
| `test_an_owner_edit_during_the_run_is_kept` | The Fluency fake, on its first call, saves `a[0]` as `reviewed` "Owner A" and `b[1]` as `reviewed` "Owner B" | `b[0]` is `accepted` "Owner A"; `b[1]` is `reviewed` "Owner B" with no `tm` revision |
| `test_a_run_of_only_copies_makes_no_call` | `a.ks` is `accepted`; scope is `b.ks` alone; Review, Fluency and Escalate on | No request on any runner; `b` all `accepted`; job `done`; `summary["files"] == {"b.ks": 10}` |
| `test_a_second_run_does_nothing` | The first test's setup, run twice | The second run's runners get no request; `b` has 10 `tm` revisions in all |
| `test_a_halt_in_escalate_copies_nothing` | Review flags `a[0]` and `a[1]`; `Halting` and `FAILED_LIMIT = 2` as in `test_pipeline_escalate_order.py:379` | Job `failed`; all of `b` `untranslated` |
| `test_without_a_repeat_nothing_changes` | One script of 35 different lines | Requests hold 30 and 5 lines; no event starts with `Held` or `Copied` |
| `test_a_single_stage_job_holds_nothing` | `run_job` with `options={}` | `set(sent(draft)) == set(a + b)` |

For every finished run above, also assert that no file of `job_out(db, job)["files"]` has `processed` above `total`.

- [ ] **Step 3: Write the failing Resume test** in `test_continue_run.py`: `test_a_resumed_run_copies_the_repeated_scene`. Add `a.ks` and `b.ks` to the project through `run.ctx`, start a run whose Fluency stops after its first call, and assert that all of `b` is `untranslated`. Resume it, and assert that all of `b` is `accepted` with `a`'s text and that no runner of either half was asked about a line of `b`.
- [ ] **Step 4: Run the three files.** Expected: the new tests fail. `test_without_a_repeat...` and `test_a_single_stage...` may pass already.
- [ ] **Step 5: Implement the break in `make_chunks`.** Within a file, start a new chunk when the current one is full, or when at least `HELD_GAP` held ordinals of that file lie between the last line taken and the next one.
- [ ] **Step 6: Hold the lines in `_start`:**
  - **Draft:** after `_left_to_do`, take `_held(db, job)`, drop those ids from `lines`, and give the held spots to `make_chunks`. When any are held, record the `Held …` message (one line: `Held 1 line of repeated scenes; it gets the first copy's English when the run ends`). After `_left_to_do`, not before, so that a held line's failure from the first half leaves the job's log.
  - **First Review and Fluency:** pass `chunks=make_chunks(lines, chunk_size, spots)` to `_start_queued_stage`. The re-review (`repairs_only`) passes no `chunks`, as today.
- [ ] **Step 7: Run the three files again, then the whole backend suite with `-n auto`.** Expected: only the failures `AGENTS.md` lists as known. Rerun any other failure alone before blaming the change. If an older test fails because its fixture repeats 10 or more lines, make the fixture's lines different; don't loosen the rule.
- [ ] **Step 8: Commit.** `feat: translate a repeated scene once`

---

### Task 4: The label, a check on real data, and the docs

**Files:**
- Modify: `frontend/src/components/run/stages.ts:5`
- Test: `frontend/src/components/run/stages.test.ts`, `frontend/src/components/lines/historyModel.test.ts`
- Modify: `docs/known-limits.md`, `AGENTS.md`, `docs/superpowers/plans/2026-10-23-master-plan.md`

- [ ] **Step 1: Write the failing test:** `stageOf('tm')` equals `{ label: 'Repeated scene', text: 'text-indigo', bar: 'border-indigo' }`. In `historyModel.test.ts`, pin `entryTitle('copied')` as `Copied` (it passes already).
- [ ] **Step 2: Add the `tm` entry to `STAGES`,** then run `npm test`, `npm run build` and `npm run lint`. Then run `npm run e2e`. Expected: all pass, and only the three existing lint warnings.
- [ ] **Step 3: Check the rule on the real game.** On the Windows box, copy the live `tengoku-no-vinea` and `niizumalc` databases with Python's `sqlite3` `backup()` from a `mode=ro` connection into `%TEMP%`, copy those to the scratch folder here, and delete them on Windows. Run `held_lines(db, {})` on the copies through a plain SQLAlchemy session, not `open_db`. They hold game text: never commit them, and delete them afterwards.
  - `tengoku-no-vinea`: 659 held lines, by file `main_36` 377, `main_37` 175, `main_23` 51, `vin_05` 46, `ain_00` 10. If the project was run after 2026-12-24 the numbers are lower; then set every line of the copy that isn't orphaned to `untranslated`, and compare with a second count made by an independent brute-force script.
  - `niizumalc` (53,898 lines, the largest): `held_lines` takes under 2 seconds. It runs while `_finish_pipeline` holds the write lock.
- [ ] **Step 4: Write the docs.** A "Repeated scenes" section in `docs/known-limits.md` with the points of the spec's "Accepted" part. A status entry in `AGENTS.md` (what it does, the test counts, the field check still to do). In the master plan, a note under M2g that the part inside one project is built and the rest stays parked.
- [ ] **Step 5: Commit** the label as `feat: History names a copied line's stage`, and the docs as one `docs:` commit.

## After the last task

- [ ] A whole-branch review, then merge to local `main`. Pushing and deploying wait for the owner.
- [ ] The field check is in the spec. It needs a deploy and either Resume of job 6 or a run on the four files.
