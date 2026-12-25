# Grouped Verify (Re-review Check) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The re-review check asks about up to eight disputed lines of a review request in one call, and any line a group does not settle is asked again alone.

**Architecture:** `rereview_check.py` gains a grouping rule and a request builder for two or more lines, on a new `rereview_check_group` template stage. `_check_restores` in `pipeline.py` works through a queue of groups instead of a list of lines; an unsettled line goes back on the queue as a group of one, which is today's request. Prompt Studio gains a "Verify (grouped)" tab.

**Tech Stack:** Python 3.12, SQLAlchemy and SQLite, FastAPI; React, Vite; pytest, vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-24-grouped-verify-design.md` (read it with this plan). **Reference implementation:** `grouped()` in `.superpowers/check-group/build.py`, in the main checkout (git-ignored, holds game text: never copy its data into tests, commits or reports).

## Global Constraints

- `CHECK_GROUP_MAX = 8`; `CHECK_GROUP_SPAN = 80` (ordinals from the group's first line).
- A group of one line sends today's request byte for byte, on the `rereview_check` template.
- The grouped default wording equals the measured text exactly (fixtures in Task 1).
- Events, `AiResponse` rows and `job.summary` stay under `rereview_check`. Nothing is recorded under `rereview_check_group`.
- Grouping applies to every runner. There is no new setting.
- UI copy: the tab is "Verify (grouped)". No helper text.
- Tests first. Commits are `<type>: <description>`. Never call `open_db` on a live project. No model calls anywhere in this plan.

## Setup

- [ ] Create a worktree on a new branch: `git worktree add .claude/worktrees/grouped-verify -b feat/grouped-verify` from `main`. Other sessions use the main checkout.
- [ ] Copy the spec, this plan and `docs/records/2026-12-24-grouped-check-results.md` from the main checkout into the worktree and commit them: `docs: spec and plan for the grouped re-review check`.
- [ ] In the worktree, `ln -s /Users/spica/code/oss/game-translator/backend/.venv backend/.venv` (the e2e setup starts its backend from that path) and run `npm ci` in `frontend/`. Backend tests run from `backend/` with `.venv/bin/python -m pytest`, written `pytest` below. Stage files by name, so the link is never committed.

## Review Focus

1. **Two disputed lines with identical Japanese** (a repeated 「うん」): each is marked with its own id, so an answer cannot land on the wrong one. Pinned in Task 2: `test_group_marks_identical_lines_by_id`.
2. **A disputed line at the very start or end of its file:** the scene is just shorter, with no `...` before the first line or after the last. Pinned in Task 2: `test_group_scene_at_the_file_edges_has_no_gap_mark`.
3. **The owner edits a line while its group call is out:** the owner's text stays and the other lines are settled. Pinned in Task 3: `test_an_owner_edit_during_a_group_call_is_kept`.
4. **An edited Verify prompt:** it governs one-line calls only, also when the same chunk sends a group. Pinned in Task 3: `test_each_call_uses_the_template_for_its_size`.
5. **A run that waits for quota during a group call:** the same group is sent again whole, once. Pinned in Task 3: `test_a_quota_wait_resends_the_group_unchanged`.

---

### Task 1: The `rereview_check_group` template stage

**Files:**
- Modify: `backend/app/translation/prompt.py` (`STAGE_VARIABLES` line 13, `grouped_escalate_templates` line 587, `DEFAULT_TEMPLATES` line 603)
- Modify: `backend/app/db/session.py:89` (seed after `rereview_check`)
- Create: `backend/tests/translation/fixtures/check-group-system.txt`, `check-group-user.txt`
- Test: `backend/tests/translation/test_check_group_template.py` (new)

**Interfaces:**
- Produces:
  - `_anchored(text: str, edits: tuple[tuple[str, str], ...]) -> str`: raises `ValueError("anchor not found exactly once: ...")`. `grouped_escalate_templates` uses it, with its behaviour unchanged.
  - `grouped_check_templates(system: str, user: str) -> tuple[str, str]`
  - `REREVIEW_CHECK_GROUP_SYSTEM`, `REREVIEW_CHECK_GROUP_USER`
  - `STAGE_VARIABLES["rereview_check_group"]`, the same set as `rereview_check`
  - `DEFAULT_TEMPLATES["rereview_check_group"] = ("Default re-review check (grouped)", ...)`

- [ ] **Step 1: Copy the measured wording.** From the main checkout, copy `.superpowers/check-group/group-system.txt` and `group-user.txt` to the two fixture paths. They hold template text only.
- [ ] **Step 2: Write the failing tests.**

```python
FIXTURES = Path(__file__).parent / "fixtures"

def test_grouped_default_equals_the_measured_wording():
    assert REREVIEW_CHECK_GROUP_SYSTEM == (FIXTURES / "check-group-system.txt").read_text(encoding="utf-8")
    assert REREVIEW_CHECK_GROUP_USER == (FIXTURES / "check-group-user.txt").read_text(encoding="utf-8")

def test_a_missing_anchor_raises():
    with pytest.raises(ValueError, match="anchor"):
        grouped_check_templates("no anchors", REREVIEW_CHECK_USER)

def test_the_grouped_stage_takes_the_one_line_variables():
    assert STAGE_VARIABLES["rereview_check_group"] == STAGE_VARIABLES["rereview_check"]
    check_template("rereview_check_group", REREVIEW_CHECK_GROUP_SYSTEM, REREVIEW_CHECK_GROUP_USER)

def test_open_db_seeds_it_once_and_leaves_an_edited_one_line_template(tmp_path):
    # open a fresh db; set the active rereview_check system_prompt to "mine"; delete the rereview_check_group row;
    # commit; open_db.cache_clear(); open again
    assert [r.system_prompt for r in active("rereview_check_group")] == [REREVIEW_CHECK_GROUP_SYSTEM]
    assert [r.system_prompt for r in active("rereview_check")] == ["mine"]
```

- [ ] **Step 3: Run it.** `pytest tests/translation/test_check_group_template.py -q`. Expected: FAIL (ImportError).
- [ ] **Step 4: Implement.** The five edits, each anchored on text that must occur exactly once:

| Part | Old | New |
|---|---|---|
| system | `A Fluency editor rewrote one line of the English. You decide whether the rewrite stays.` | `A Fluency editor rewrote several lines of the English. You decide for each of them, on its own, whether the rewrite stays.` |
| system | `You see the whole scene in Japanese, … when the scene alone does not say.` (the whole second line) | the second line of `check-group-system.txt` |
| user | `share words with the line under review (` | `share words with the lines under review (` |
| user | `Scene (Japanese, with the current English of the other lines; ">>" marks the line under review):` | `Scenes (Japanese, with the current English of the other lines; ">> [#id]" marks a line under review, "..." marks lines left out):` |
| user | `Reply with only a JSON object mapping the line id to` | `Reply with only a JSON object mapping each line id under review to` |

- [ ] **Step 5: Run it again** with `tests/translation/test_escalate_template.py tests/test_projects_store.py`. Expected: all pass.
- [ ] **Step 6: Commit.** `feat: rereview_check_group template stage with the measured wording`

### Task 2: Grouping rule and grouped request

**Files:**
- Modify: `backend/app/translation/rereview_check.py`
- Create: `backend/tests/translation/fixtures/check-one-line-golden.json`
- Test: `backend/tests/translation/test_check_group_request.py` (new; reuse `_lines` from `test_rereview_check_request.py`)

**Interfaces:**
- Consumes: Task 1's template through `active_template(db, CHECK_GROUP_STAGE)`.
- Produces:
  - `CHECK_GROUP_STAGE = "rereview_check_group"`, `CHECK_GROUP_MAX = 8`, `CHECK_GROUP_SPAN = 80`
  - `group_cases(cases: list[CheckCase], by_id: dict[int, Line]) -> list[list[CheckCase]]`; it reads the two constants when called
  - `build_check_group_request(db: Session, project: Project, lines: list[Line], cases: list[CheckCase], hidden: frozenset[int], template: TemplateText) -> ChunkRequest`; `lines` and `cases` are parallel and in story order, and `hidden` is every disputed line of the chunk
  - `_recall_lines(db, line) -> list[Line]`: the selection half of `recall_block`, in story order. `recall_block` keeps its output.

- [ ] **Step 1: Record today's one-line request, before touching `rereview_check.py`.** Follow `test_escalate_request.py:392`. In a 40-line `_lines` file with target 20, lines 2 and 4 share a rare word with the target, and 19 and 4 are in `hidden`. Write `system` and `user` of the unchanged `build_check_request` to `check-one-line-golden.json`, then add:

```python
def test_a_one_line_request_is_unchanged():      # the recall holds lines 2 and 4, and line 4 reads (English not shown)
    assert {"system": req.system, "user": req.user} == json.loads(GOLDEN.read_text(encoding="utf-8"))
```

  It passes now and must pass after Step 5.
- [ ] **Step 2: Write the failing grouping tests.** Lines are `types.SimpleNamespace(id=n, ordinal=n)`; `ords(groups)` maps groups to ordinals.

```python
def test_at_most_eight_lines_per_group():
    assert ords(group(range(1, 10))) == [[1, 2, 3, 4, 5, 6, 7, 8], [9]]

def test_a_line_past_the_span_starts_a_group():
    assert ords(group([1, 81, 82])) == [[1, 81], [82]]     # 81 - 1 = 80 is inside, 82 - 1 = 81 is not

def test_groups_come_in_story_order():
    assert ords(group([5, 1, 3])) == [[1, 3, 5]]

def test_no_cases_make_no_group():
    assert group([]) == []
```

- [ ] **Step 3: Write the failing request tests.** Each builds a file with `_lines(db, n)`, takes cases for the named ordinals, and reads the scene as the text between `left out):\n` and `\n\nLine under review`.

```python
def test_far_apart_lines_show_both_scenes_with_a_gap_mark():          # 100 lines, targets 20 and 70
    assert scene.count("\n...\n") == 1
    assert "行34\n" in scene and "行35\n" not in scene and "行54\n" not in scene and "行55\n" in scene

def test_overlapping_scenes_show_each_line_once():                    # 60 lines, targets 20 and 30
    assert "..." not in scene and scene.count("行25\n") == 1

def test_an_orphan_between_two_scenes_is_no_gap():                    # targets 20 and 51: the scenes end at 34 and start at 36; line 35 is status "orphaned"
    assert "..." not in scene

def test_group_scene_at_the_file_edges_has_no_gap_mark():             # 20 lines, targets 0 and 19
    assert not scene.startswith("...") and not scene.endswith("...")

def test_group_marks_identical_lines_by_id():                         # targets 20 and 22, both source "「うん」"
    assert f">> [#{a.id}] 「うん」\n      EN: (line under review)" in scene
    assert f">> [#{b.id}] 「うん」\n      EN: (line under review)" in scene

def test_a_disputed_line_of_another_group_is_hidden_but_not_marked(): # hidden also holds line 25
    assert "   行25\n      EN: (English not shown)" in scene and f"[#{lines[25].id}]" not in scene

def test_recall_holds_a_line_once_and_none_the_scene_shows():         # 100 lines, targets 40 and 75 both hold 噛みついた; so do line 2 (昔の話) and line 45 (今の話, inside the first scene only)
    assert recall.count("噛みついた昔の話") == 1 and "噛みついた今の話" not in recall

def test_an_empty_recall_reads_none():                                # 20 lines, targets 5 and 7: nothing comes before the scene
    assert "callbacks and referents):\n(none)\n" in req.user

def test_ids_and_schema_match_the_group():
    assert req.line_ids == (a.id, b.id) and req.review and req.restore
    assert set(json.loads(req.response_schema)["properties"]) == {str(a.id), str(b.id)}
    assert f"Line under review, id {a.id}:" in req.user and f"Line under review, id {b.id}:" in req.user
    assert "{{" not in req.system + req.user
```

- [ ] **Step 4: Run it.** `pytest tests/translation/test_check_group_request.py -q`. Expected: FAIL (ImportError).
- [ ] **Step 5: Implement** in `rereview_check.py`.
  - **Scene:** the union of `_scene_lines(db, line)` over the group, ordered by ordinal. `...` goes between two shown lines when the file has a live line between them. Read the file's live ordinals once, not once per line.
  - **Recall:** `_recall_lines` for each line in group order, skipping ids already taken and ids the scene shows, rendered as `recall_block` renders them; `(none)` when empty.
  - **Rest:** `build_context(db, lines, ...)`, `characters_block` and `glossary_block` as in `build_check_request`; `_line_block` per line, joined by a blank line; the same `typed(..., review_item(restore=True, judge_on=False))`.
- [ ] **Step 6: Run it again** with `tests/translation/test_rereview_check_request.py tests/translation/test_rereview_check_context.py`. Expected: all pass, the golden file and the two existing files unedited.
- [ ] **Step 7: Commit.** `feat: grouping rule and grouped request for the re-review check`

### Task 3: The pipeline asks groups

**Files:**
- Modify: `backend/app/translation/pipeline.py` (`_check_restores`, lines 1462-1514; import line 97)
- Test: `backend/tests/translation/test_pipeline_check_groups.py` (new)
- Modify: `backend/tests/translation/test_pipeline_rereview_check.py:290` (one test rewritten), `backend/tests/translation/test_batch_review_fluency.py` (one test added)

**Interfaces:**
- Consumes: `group_cases`, `build_check_group_request`, `CHECK_GROUP_STAGE` from Task 2.
- Produces: no signature change. `_check_restores` still returns `(results, checks)`.

- [ ] **Step 1: Write the failing tests.** Import `EARLIER, FLUENCY, FakeCheckRunner, _cancel, _fluent` from `test_pipeline_rereview_check`. `disputed(ctx, lines, job_id, n)` sets `lines[2:]` to accepted as `_setup` does, calls `_fluent` for `lines[1:n + 1]` on `job_id`, and returns the `n` ids and a `FakeReviewRunner` that restores them all. The fixture has six usable lines, all in one file and one review chunk, so tests that need two groups set `monkeypatch.setattr(rereview_check, "CHECK_GROUP_MAX", 2)`.

  Helpers the assertions use:
  - `sizes(check)`: `[len(r.line_ids) for r in check.requests]`
  - `events(kind)`: how many `JobEvent` rows of that kind have stage `rereview_check` (the review writes its own `reply`); `info_messages`: the messages of the `info` ones
  - `texts`: each line's `translation` afterwards, in the order of `ids`; `summary`: the job's `summary`
  - Unless a test says otherwise, the job is `make_job_ctx(ctx, stage="draft", options={"pipeline": True})` and the run is `run_job(ctx, job_id, review, stage="review", repairs_only=True, check=check)`.

```python
class GroupLoses(FakeCheckRunner):
    """Leaves `lost` out of a grouped reply only."""
    lost: frozenset[int] = frozenset()
    def translate(self, req, on_retry=None):
        self.drop = set(self.lost) if len(req.line_ids) > 1 else set()
        return super().translate(req, on_retry)

def test_four_disputed_lines_make_one_call():                    # answers: restore, keep, restore, keep
    assert sizes(check) == [4]
    assert texts == [EARLIER, FLUENCY, EARLIER, FLUENCY]
    assert summary["rereview_check"] == {"asked": 4, "confirmed": 2, "kept_fluency": 2}
    assert events("settled") == 4 and events("reply") == 1

def test_two_groups_settle_every_line_once():                    # CHECK_GROUP_MAX 2, three lines
    assert sizes(check) == [2, 1] and summary["rereview_check"]["asked"] == 3

@pytest.mark.parametrize("reason", ["failed", "timeout", "blocked", "too_long"])
def test_a_failed_group_is_asked_line_by_line(reason):           # check.fail = lambda req, n: reason if len(req.line_ids) > 1 else None
    assert sizes(check) == [3, 1, 1, 1] and summary["rereview_check"]["asked"] == 3
    assert info_messages == ["Verify could not settle 3 of 3 lines together: boom 1. Asking them one at a time."]
    assert events("fallback") == 0

def test_a_line_left_out_is_asked_again_alone():                 # GroupLoses, lost = {ids[1]}
    assert [r.line_ids for r in check.requests] == [tuple(ids), (ids[1],)]
    assert "1 of 3 lines together: no valid answer for these lines." in info_messages[0]

def test_an_empty_group_answer_is_asked_line_by_line():          # GroupLoses, lost = all ids
    assert sizes(check) == [3, 1, 1, 1]

def test_a_line_that_also_fails_alone_takes_the_reviews_answer(): # FakeCheckRunner(raises=RunnerError("boom"))
    assert texts == [EARLIER] * 2 and events("fallback") == 2 and summary["rereview_check"] == {"asked": 2, "failed": 2}

def test_stop_killing_a_group_call_restores_nothing():           # cancels, then raises RunnerError
    assert sizes(check) == [3] and texts == [FLUENCY] * 3 and "rereview_check" not in summary

def test_a_group_that_completes_after_stop_is_applied():         # answers restore, cancels, returns
    assert texts == [EARLIER] * 2 and summary["rereview_check"] == {"asked": 2, "confirmed": 2}

def test_no_quota_for_a_group_makes_no_single_calls():           # check.fail returns "quota"; called with quota=None
    assert sizes(check) == [3] and texts == [FLUENCY] * 3
    assert "left for the next run" in info_messages[0]

def test_no_quota_on_the_retry_keeps_the_settled_lines():        # GroupLoses, lost = {ids[2]}; the one-line call raises quota; ids[0] and ids[1] answer restore
    assert texts == [EARLIER, EARLIER, FLUENCY] and summary["rereview_check"] == {"asked": 2, "confirmed": 2}

def test_a_quota_wait_resends_the_group_unchanged():             # three lines on `w.job_id` of a `World` from test_pipeline_quota.py; the fake raises quota with reset_s=60 once; w.run(review, stage="review", repairs_only=True, check=check)
    assert check.requests[0] == check.requests[1] and sizes(check) == [3, 3]

def test_each_call_uses_the_template_for_its_size():             # active rereview_check system "ONE", rereview_check_group system "MANY"; CHECK_GROUP_MAX 2, three lines
    assert [r.system for r in check.requests] == ["MANY", "ONE"]

def test_an_owner_edit_during_a_group_call_is_kept():            # the fake sets ids[0] to status "approved", text "Owner." in its own session
    assert texts == ["Owner.", EARLIER]
```

  - In `test_pipeline_rereview_check.py`, rewrite `test_stop_between_checks_leaves_the_chunk_unrestored`: the fake leaves `second` out of the group reply and sets Stop, so the queued one-line call is never made. Its assertions stay: one check request, both lines untouched and unrecorded.
  - In `test_batch_review_fluency.py`, add `test_a_batch_review_asks_two_restores_in_one_check_call`, extending `_fluent_batch` to make both lines of the chunk Fluency lines: `[len(r.line_ids) for r in check.check_requests()] == [2]`.
- [ ] **Step 2: Run it.** `pytest tests/translation/test_pipeline_check_groups.py -q`. Expected: FAIL, with one call per line where a group is asserted.
- [ ] **Step 3: Implement.** Replace `for case in cases:` with a queue. The Stop check, the gate, `_check_call`, `_record_reply` and the three exits stay as they are, once per queue item; `waiting = asked - checks.keys()` already covers every unsettled line.

```python
queue = deque(group_cases(cases, by_id))
while queue:
    group = queue.popleft()
    ...                                   # Stop check, gate, _check_call, _record_reply as today
    lost = []
    for case in group:
        decision, note = check_decision(result, case.line_id)
        if decision is None and len(group) > 1:
            lost.append(case)
            continue
        ...                               # checks[...] and the fallback or settled event, as today
    if lost:
        ...                               # the info event of spec section 5, line_ids = the lost ids
        queue.extendleft([case] for case in reversed(lost))
    db.commit()
```

  - `_check_request(db, project, by_id, group, hidden, templates) -> ChunkRequest` is a new helper beside it. It uses `build_check_request` for one case and `build_check_group_request` otherwise. Both active templates are read once, before the loop.
  - The reason in the event is the runner's error, cut to 200 characters with a trailing full stop removed, else `no valid answer for these lines`.
  - Correct the docstring: one call per group, and a line a group does not settle is asked again alone.
  - Replace the `ponytail:` comment's "one call at a time per chunk" with "one group at a time per chunk".
- [ ] **Step 4: Run it again** with `tests/translation/test_pipeline_rereview_check.py tests/translation/test_batch_review_fluency.py`. Expected: all pass.
- [ ] **Step 5: Commit.** `feat: Verify asks about a review request's disputed lines in one call`

### Task 4: Prompt Studio and the assistant's try tool

**Files:**
- Modify: `backend/app/translation/studio.py`, `backend/app/assistant/tools/try_prompt.py:41`
- Modify: `frontend/src/types.ts:871-875`, `frontend/src/pages/settings/PromptsPage.tsx:148-154`
- Test: `backend/tests/translation/test_studio.py`, `backend/tests/api/test_prompts_api.py`, `backend/tests/translation/test_person_prompt_pin.py`, `backend/tests/assistant/test_spot_try_tools.py`, `frontend/src/pages/settings/PromptsPage.test.tsx`

**Interfaces:**
- Consumes: `CHECK_GROUP_STAGE`, `CHECK_GROUP_SPAN`, `build_check_group_request` from Task 2.
- Produces: `STUDIO_STAGES` with `"rereview_check_group"` last; `check_sample(db: Session, line: Line) -> list[Line]`; `CHECK_GROUP_NOT_RENDERABLE = f"No other line Fluency changed within {CHECK_GROUP_SPAN} lines."`

- [ ] **Step 1: Write the failing backend tests.** In `test_studio.py`, reuse `_fluency_changed`; `_file(db, n)` makes one file of `n` translated lines.

```python
def test_grouped_verify_renders_the_nearest_three():        # Fluency changed 10, 20, 30, 40, 90; chosen 30
    assert request.line_ids == ids(10, 20, 30, 40)

def test_grouped_verify_takes_the_earlier_line_on_a_tie():  # changed 10, 20, 30, 40, 50; chosen 30: 20 and 40, then 10 before 50
    assert request.line_ids == ids(10, 20, 30, 40)

def test_grouped_verify_renders_two_when_one_neighbour_exists():
    assert len(request.line_ids) == 2

def test_grouped_verify_refuses_a_lone_line():              # changed 10 and 91
    with pytest.raises(NotRenderable, match="No other line Fluency changed within 80 lines."): ...

def test_grouped_verify_refuses_a_line_fluency_did_not_change():
    with pytest.raises(NeedsFluencyChange): ...

def test_grouped_verify_random_pool_holds_only_lines_that_render():  # one file with a pair, one with a lone line, one whose only neighbour is orphaned
    assert set(random_line_ids(db, "rereview_check_group", count=20)) == {pair[0].id, pair[1].id}
```

  - `test_prompts_api.py:8`: add `"rereview_check_group"` to the expected set. Add a render test like `test_studio_lists_and_renders_rereview_check` with two Fluency-changed lines, asserting both `Earlier English:` texts.
  - `test_spot_try_tools.py`: with `stage_runners = {"escalate": "esc"}`, `_runner_name` gives `"esc"` for `rereview_check` and `rereview_check_group`.
  - `test_studio.py:17` and `test_person_prompt_pin.py:7`: leave out both Verify stages by name, not by position.
- [ ] **Step 2: Run it.** `pytest tests/translation/test_studio.py tests/api/test_prompts_api.py tests/translation/test_person_prompt_pin.py tests/assistant/test_spot_try_tools.py -q`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement the backend.** Add `rereview_check_group` to `_BUILDERS`, and make `_runner_name` look up `escalate` for `escalate_group`, `rereview_check` and `rereview_check_group`. `check_sample` reads the live lines of the file within `CHECK_GROUP_SPAN` of the chosen line, keeps those `_fluency_earlier` accepts, takes the three nearest by `(distance, ordinal)`, and returns them with the chosen line in story order. The builder raises `NeedsFluencyChange` as the Verify tab does, then `NotRenderable(CHECK_GROUP_NOT_RENDERABLE)` for a sample of one, and passes the sample's ids as `hidden`. In `random_line_ids`, the existing `_fluency_earlier` filter covers both stages. For the grouped one, keep a live line when another live line of the pool is in the same file within the span; make no second `_fluency_earlier` pass.
- [ ] **Step 4: Run it again.** Expected: all pass.
- [ ] **Step 5: Write the failing frontend tests** in `PromptsPage.test.tsx`: the tab list becomes `[..., 'Escalate (grouped)', 'Verify', 'Verify (grouped)', 'Judge']`. `test.each(['Verify', 'Verify (grouped)'])` copies "the grouped Escalate tab defaults to the Escalate runner". Every `getPrompts` mock gains `rereview_check_group: entry` (`tryEntry` where that is used).
- [ ] **Step 6: Run it.** `npx vitest run src/pages/settings/PromptsPage.test.tsx`. Expected: the new tests FAIL.
- [ ] **Step 7: Implement the frontend.** `PromptStage` and `PROMPT_STAGES` gain `'rereview_check_group'` after `'rereview_check'`, with the label `'Verify (grouped)'`. `runnerFor` falls back to `stage_runners.escalate` for `escalate_group`, `rereview_check` and `rereview_check_group`.
- [ ] **Step 8: Run it again,** then `npm run build` and `npm run lint`. Expected: tests pass, the build is clean, lint shows only the three existing warnings.
- [ ] **Step 9: Commit.** `feat: Verify (grouped) tab, and both Verify tabs start on the Escalate runner`

### Task 5: Compare with the test, documents, full suites

**Files:**
- Create: `.superpowers/check-group/compare.py` in the main checkout (git-ignored; never committed)
- Modify: `docs/known-limits.md` ("Re-review check"), `AGENTS.md` ("Where the plan stands"), the spec's status line

- [ ] **Step 1: Write `compare.py`.** It takes the worktree's `backend` path as its argument and puts it on `sys.path`. It opens the saved copy `.superpowers/rereview-real/db/project.db` the way `build.py` does, with `GT_CONFIG_DIR` and `GT_WORKSPACE` inside that folder. For the 39 grouped requests of two or more lines in `requests.json`, it builds cases with `check_cases` as `build.py` does and calls `build_check_group_request` with the default grouped template and `hidden` set to the group's ids. It checks `group_cases` returns one group for each, then compares `system` and `user`. It prints keys and counts only, no game text.
- [ ] **Step 2: Run it.** Expected: `identical 33, differ 6`. The six are `g-6-1`, `g-11-0`, `g-51-0`, `g-53-281`, `g-64-2` and `g-67-307`, each one earlier-lines entry shorter with everything else equal. It also rebuilds the 40 one-line requests (keys `s-<line id>`) with `build_check_request`, `hidden` holding every disputed line of the request as in `build.py`: all 40 must be identical. Any other result: stop and find out why before going on.
- [ ] **Step 3: Update the documents.** In `known-limits.md`, add the spec's limits and reword the three entries it names. In `AGENTS.md`, add an entry at the top of "Where the plan stands" with what changed, the test counts and the spec's field check. The main checkout has uncommitted `AGENTS.md` edits from another session: edit only the worktree's copy. Set the spec's status to built.
- [ ] **Step 4: Run the full suites, at the same time:** `pytest -n auto -q` in `backend/`, and `npm test` in `frontend/`. Then `npm run e2e`. Expected backend failures are only the known ones listed in `AGENTS.md` (nine Siglus cases, `test_xp3_brute_is_bundled_with_its_license_and_provenance`, and the listed flakes, which pass alone). Report the real counts.
- [ ] **Step 5: Commit.** `docs: grouped re-review check, limits and field check`
- [ ] **Step 6: Whole-branch review** against the spec, then stop. Merging, pushing and deploying each need the owner's word. Git will refuse the merge while the main checkout has its own copies: the three untracked documents, to be moved aside, and the uncommitted `AGENTS.md` edits of another session, which the owner must commit or set aside first. Never discard them.
