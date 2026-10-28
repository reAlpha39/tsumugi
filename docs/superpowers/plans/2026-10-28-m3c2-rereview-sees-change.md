# Re-review sees the change (M3c2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A review of a line that Fluency or auto-fix changed since its last check sees the earlier text and can restore it.

**Architecture:** A new `earlier.py` finds a line's earlier text from its revisions and its latest review answer. The review request adds `earlier` and `changed_by` to the lines that have one. The review parser accepts a new `restore` action, and `apply_review` writes a restore as a `review` revision. The default review template is updated, and existing databases still holding the M3a text are migrated on open. Selection, gates, Needs you and the Run screen do not change.

**Tech Stack:** Python 3.12, SQLAlchemy, SQLite, pytest (backend); React and TypeScript, vitest (one label in the frontend).

**Spec:** `docs/superpowers/specs/2026-10-28-rereview-sees-change-design.md` (read it first, sections 2 to 7)

## Global Constraints

- Every subagent runs on sonnet.
- Tests first (RED, GREEN). Each new rule or branch gets a passing and a failing test.
- Tests set `created_at` explicitly on every `Revision` and `AiResponse` they compare. Never rely on the clock: Windows ticks about every 15 ms.
- A runner never overwrites a line a human reviewed or approved, or text that changed while the call was out.
- Commit messages are `<type>: <description>`. Do not commit `tools/VNTextPatch/names.xml`.
- Backend: `cd backend && .venv/bin/python -m pytest`. Frontend: `cd frontend && npm test`, `npm run build` and `npm run lint`.

## Review Focus

1. **A restore whose earlier text has a QC issue** (auto-fix's case). The line must end `drafted` with that QC issue and must not be accepted. Pinned in Task 4.
2. **A line edited, approved or re-translated while the restore call was out.** No revision and no `AiResponse` may be written. Pinned in Task 4.
3. **A chunk that mixes lines with and without an earlier text.** Only the changed lines carry the fields, and a `restore` for a line without one changes nothing. Pinned in Tasks 2 and 4.
4. **An accepted line restored under `review_accepted` and `review_again`.** It goes to `drafted` and the run's acceptance pass accepts it again. Pinned in Task 5.
5. **A review template that differs from the M3a default** by even one character. The migration must leave it alone. Pinned in Task 3.

---

### Task 1: Find the earlier text

**Files:**
- Create: `backend/app/translation/earlier.py`
- Test: `backend/tests/translation/test_earlier.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Earlier: text: str; changed_by: str`
  - `earlier_text(db: Session, line: Line, *, ignore_reviews: bool = False) -> Earlier | None`

The rule is spec section 2.

- Load the line's revisions newest first, ordered by `created_at` and then `id`.
- `latest_answer` is the newest `created_at` among the line's `AiResponse` rows that count as a review answer:
  - stage `review`, any action;
  - stage `escalate` with action `kept` or `rewrote`.
- With `ignore_reviews`, `latest_answer` is `None`.
- Walk past a revision while its stage is `fluency` or `autofix` and either `latest_answer` is `None` or the revision is strictly newer than `latest_answer`.
- Return `None` in any of these cases:
  - the walk passed nothing;
  - the walk ran out of revisions;
  - the stopping revision's text equals `line.translation`.
- `changed_by` lists the stages walked past, oldest first, without repeats: `fluency` reads "Fluency", `autofix` reads "Auto-fix", and several are joined with ", then " with the later names lower-cased. So `["fluency", "autofix"]` gives "Fluency, then auto-fix".

- [ ] **Step 1: Write the failing tests.** Build each line's history with explicit, increasing `created_at` values (t1 < t2 < …):
  - `test_a_fluency_change_after_the_draft_gives_the_draft`: draft "A" at t1, fluency "B" at t2, translation "B", no answers. Expect `Earlier("A", "Fluency")`.
  - `test_a_review_answer_newer_than_the_change_gives_none`: as above, plus a review `kept` at t3. Expect `None`.
  - `test_the_walk_stops_at_the_text_the_last_review_passed`: draft "A" t1, fluency "B" t2, review `kept` t3, autofix "C" t4, translation "C". Expect `Earlier("B", "Auto-fix")`.
  - `test_ignore_reviews_walks_past_a_review_keep`: the same history with `ignore_reviews=True`. Expect `Earlier("A", "Fluency, then auto-fix")`.
  - `test_a_human_edit_stops_the_walk`:
    - draft "A", fluency "B", human "H", autofix "C". Expect `Earlier("H", "Auto-fix")`.
    - draft "A", fluency "B", human "H" (newest). Expect `None`.
  - `test_an_escalate_keep_counts_as_a_review_answer_and_a_flag_does_not`:
    - draft "A" t1, fluency "B" t2, escalate `kept` t3. Expect `None`.
    - The same with escalate `flagged`. Expect `Earlier("A", "Fluency")`.
  - `test_an_earlier_text_equal_to_the_current_gives_none`: draft "A", fluency "B", autofix "A", translation "A". Expect `None`.
  - `test_a_change_with_no_revision_before_it_gives_none`: only fluency "B". Expect `None`.

- [ ] **Step 2: Run them.** `cd backend && .venv/bin/python -m pytest tests/translation/test_earlier.py -v`. Expect a FAIL with `ModuleNotFoundError: app.translation.earlier`.
- [ ] **Step 3: Implement `earlier_text` and `Earlier`** in `backend/app/translation/earlier.py`. One revision query and one `AiResponse` max query per line is fine: chunks are 30 lines or fewer.
- [ ] **Step 4: Run them again.** Same command. Expect PASS.
- [ ] **Step 5: Commit.** `git add backend/app/translation/earlier.py backend/tests/translation/test_earlier.py && git commit -m "feat: find the text a line had before Fluency or auto-fix changed it"`

### Task 2: Send the earlier text and accept a restore reply

**Files:**
- Modify:
  - `backend/app/translation/runners.py` (`ChunkRequest`, `_review_reply`, `parse_reply`, and the `parse_reply` call in `ApiRunner`)
  - `backend/app/translation/agy_runner.py:134`
  - `backend/app/translation/review.py` (`build_review_request`)
  - `backend/app/translation/pipeline.py` (`_build_review_request` and the review branch of the stage start, about line 977)
- Test:
  - `backend/tests/translation/test_review_reply.py`
  - `backend/tests/translation/test_review_earlier_request.py` (new)
  - the fake runners in `backend/tests/fakes.py`, if they call `parse_reply`

**Interfaces:**
- Consumes: `earlier_text`, `Earlier` (Task 1).
- Produces:
  - `ChunkRequest.restore: bool = False`. True only on review-stage requests: `restore` is then a valid action.
  - `parse_reply(content, line_ids, *, review=False, note_optional=False, restore=False)`.
  - `build_review_request(db, project, chunk, config, *, history_lines=None, characters=True, ignore_reviews=False) -> ChunkRequest`, always with `restore=True`.
  - `_build_review_request(db, project, piece, config, history_lines, characters, *, ignore_reviews=False)`. The review stage start passes `functools.partial(_build_review_request, ignore_reviews=bool(job.options.get("review_again")))` as `build_request`.

The new reply action:
- `restore` is valid only when `restore=True`.
- It needs a note, unless `note_optional`. Without one it is dropped like a note-less flag, so the existing missing-entry retry applies.
- The returned `Reply` always has text `""` and `extra["action"] == "restore"`.
- With `restore=False` it is an unknown action and is dropped, as today. Fluency and escalate requests leave the flag `False`.

The new request fields:
- For each chunk line whose `earlier_text(db, line, ignore_reviews=...)` is not `None`, the `lines` JSON entry gains:
  - `"earlier"`: masked with `mask_translation(earlier.text, mask(line.source_raw, config))`, as `chunker.context_line` masks the draft;
  - `"changed_by"`: `earlier.changed_by`.
- Other lines get neither key.

- [ ] **Step 1: Write the failing tests.**
  - In `test_review_reply.py`:
    - `test_restore_is_accepted_only_when_the_request_allows_it`: `{"1": {"action": "restore", "note": "Dropped the hedge"}}` with `review=True, restore=True` gives a `Reply("", "Dropped the hedge", {"action": "restore"})`. With `restore=False` it gives `{}`.
    - `test_a_restore_without_a_note_is_dropped`.
    - `test_text_sent_with_a_restore_is_ignored` (the reply text is `""`).
  - In `test_review_earlier_request.py`:
    - `test_only_a_changed_line_carries_earlier_and_changed_by`: a two-line chunk. One line has draft then fluency revisions, the other a draft only. Parse `json.loads` of the `lines` value from the rendered user prompt. Only the first entry has `earlier == "A"` and `changed_by == "Fluency"`.
    - `test_the_earlier_text_is_masked_like_the_draft`: the source carries an engine tag, the earlier text holds the tag's English form, and `earlier` shows `[[T0]]`. Copy the setup from an existing masking test in `test_prompt_chunker.py`.
    - `test_review_again_reaches_the_walk`: `ignore_reviews=True` with a review `kept` newer than the fluency revision still sends `earlier`.
    - `test_the_review_request_allows_restore`: `req.restore is True`. The fluency request's `restore` is `False`.
- [ ] **Step 2: Run them.** `cd backend && .venv/bin/python -m pytest tests/translation/test_review_reply.py tests/translation/test_review_earlier_request.py -v`. Expect FAIL.
- [ ] **Step 3: Implement** the interfaces above. Pass `restore=req.restore` wherever a runner calls `parse_reply`.
- [ ] **Step 4: Run the full backend suite.** `cd backend && .venv/bin/python -m pytest`. Expect everything to pass.
- [ ] **Step 5: Commit.** Message: `feat: send the earlier text to review and accept a restore reply`

### Task 3: The review template and its migration

**Files:**
- Modify:
  - `backend/app/translation/prompt.py` (`REVIEW_SYSTEM`, `REVIEW_USER`, and new `REVIEW_SYSTEM_M3A`, `REVIEW_USER_M3A`)
  - `backend/app/db/session.py` (new `_update_review_template`, called in `open_db` after `_seed_template(maker, "review")`)
- Test: `backend/tests/translation/test_review_template.py`

**Interfaces:**
- Produces: `_update_review_template(maker: sessionmaker[Session]) -> None`. It updates the `system_prompt` and `user_prompt_template` of every active `review` row whose two texts equal `REVIEW_SYSTEM_M3A` and `REVIEW_USER_M3A` exactly. Like `_seed_template`, it reads first, so a database that is already current is never write-locked.

Template content (spec section 3; the exact words are yours):
- Move today's `REVIEW_SYSTEM` and `REVIEW_USER` verbatim into the two `_M3A` constants.
- Add the `"earlier"` and `"changed_by"` field descriptions.
- Add the `"restore"` action to the reply line.
- A line with `"earlier"`: never rewrite it; answer keep, restore or flag.
- When `changed_by` does not name auto-fix, use the Fluency bar: restore whenever the current English lost, changed or added anything the earlier English said, even if it reads better. A dropped hedge, a swapped subject, a flipped yes or no, "he" turned "she", or a new name or nickname all count.
- When `changed_by` names auto-fix, use the auto-fix bar: lost filler and tighter phrasing are fine. Restore only when a fact, a name, who does what to whom, a yes or no, or a number changed, was dropped or was invented.
- Flag only when the earlier English is wrong as well. The note is required on a restore.
- Lines without `"earlier"` keep today's keep, rewrite and flag rules.

- [ ] **Step 1: Write the failing tests.**
  - Extend `test_the_prompt_defines_every_field_of_a_line` so `"earlier"`, `"changed_by"` and `"restore"` all appear in `REVIEW_USER`.
  - Add `test_the_default_review_template_still_validates`, using `validate` on both texts.
  - `test_open_db_moves_an_m3a_review_template_to_the_new_default`: insert an active review row holding the `_M3A` texts, run `open_db`, and expect the new texts on the same row id.
  - `test_open_db_leaves_a_changed_review_template_alone`: the `_M3A` user text plus one trailing space stays untouched.
  - `test_a_fresh_database_gets_the_new_review_template`.
- [ ] **Step 2: Run them.** `cd backend && .venv/bin/python -m pytest tests/translation/test_review_template.py -v`. Expect FAIL.
- [ ] **Step 3: Implement** the template texts and `_update_review_template`.
- [ ] **Step 4: Run them again.** Same command, then the full backend suite. Expect PASS.
- [ ] **Step 5: Commit.** Message: `feat: teach the review template to restore a changed line`

### Task 4: Save a restore

**Files:**
- Modify:
  - `backend/app/translation/review.py` (`ReviewOutcome`, `apply_review`)
  - `backend/app/translation/pipeline.py` (`_save_review`)
- Test: `backend/tests/translation/test_review_apply.py`

**Interfaces:**
- Consumes: `earlier_text` (Task 1); `Reply.extra["action"] == "restore"` (Task 2).
- Produces:
  - `ReviewOutcome.action: Literal["kept", "rewrote", "flagged", "restored"]`.
  - A new field `ReviewOutcome.changed_by: str | None = None`, set only on `restored`.
  - `apply_review(..., include_accepted: bool, ignore_reviews: bool = False) -> ReviewOutcome | None`.
  - `_save_review` passes `ignore_reviews=bool(job.options.get("review_again"))`.

The save rules (spec section 5). They run after the existing status and stale-text checks. `earlier = earlier_text(db, line, ignore_reviews=ignore_reviews)` is computed at save time and matches what was sent, because the text is unchanged.

- **`restore` with `earlier`:**
  - Write `Revision(stage="review", author, job_id, text=earlier.text)`.
  - Set the translation to `earlier.text`, the status to `drafted`, and run `apply_qc(line, config, env=qc_env(db))`.
  - Write `AiResponse(stage="review", action="restored", note, revision_id)`.
  - Return `ReviewOutcome("restored", note, before=selected, after=earlier.text, changed_by=earlier.changed_by)`.
- **`restore` without `earlier`:** return `None` and write nothing.
- **`rewrite` with `earlier`:** apply no text. Append a `review` flag (the same dict shape as today's flag branch). Its note is `f"{reply.note or 'Rewrote a changed line instead of keeping or restoring it.'} Proposed: {reply.text}"`. Set the status to `drafted`, write `AiResponse(action="flagged")`, and return `flagged`.
- **`keep`, `flag`, and `rewrite` without `earlier`:** unchanged.

- [ ] **Step 1: Write the failing tests.** Each builds its history with explicit `created_at` values.
  - `test_a_restore_writes_a_review_revision_and_puts_the_earlier_text_back`: check the revision's stage, the translation, the `AiResponse` action and `revision_id`, and the outcome's `changed_by == "Fluency"`.
  - `test_a_restore_brings_back_the_qc_issue_of_the_earlier_text`: the earlier text overflows the box. The line ends `drafted` with `qc_status != "clean"`.
  - `test_a_restore_keeps_qc_ignored`.
  - `test_a_restore_on_a_line_with_no_earlier_text_writes_nothing`: returns `None`, with no revision and no `AiResponse`.
  - `test_a_restore_on_a_line_edited_meanwhile_writes_nothing`: `selected` differs from the translation.
  - `test_a_rewrite_on_a_changed_line_becomes_a_flag_with_the_proposed_text`: the translation is unchanged, the flag's stage is `review`, and its note ends with `Proposed: <text>`.
  - `test_a_rewrite_on_an_unchanged_line_still_applies` (a regression check).
- [ ] **Step 2: Run them.** `cd backend && .venv/bin/python -m pytest tests/translation/test_review_apply.py -v`. Expect FAIL.
- [ ] **Step 3: Implement** in `apply_review`, then thread `ignore_reviews` through `_save_review`.
- [ ] **Step 4: Run them again.** Same command, then the full backend suite. Expect PASS.
- [ ] **Step 5: Commit.** Message: `feat: restore the earlier text when a review objects to a change`

### Task 5: Log, count and show a restore

**Files:**
- Modify:
  - `backend/app/translation/pipeline.py` (`_record_outcome`, `_record_stage_summary`)
  - `backend/app/translation/events.py` (`DECISION_KINDS`)
  - `frontend/src/components/lines/historyModel.ts` (`ACTION_TITLES`)
- Test:
  - `backend/tests/translation/test_pipeline_review.py`
  - `backend/tests/translation/test_events.py`
  - the `historyModel` test next to `historyModel.ts`

**Interfaces:**
- Consumes: `ReviewOutcome` with `restored` and `changed_by` (Task 4).
- Produces:
  - Event kind `restored`, added to `DECISION_KINDS`. It carries `data = {"diff": {"before", "after"}, "note"}` and the message `f"Restored #{line.id} to the text from before {changed_by}"`, with `changed_by` kept in its own case: "Restored #3411 to the text from before Fluency".
  - For the review stage only, the summary dict gains `"restored"`, and the info message becomes `"{label}: {n lines}, {kept} kept, {rewrote} rewritten, {restored} restored, {flagged} flagged"`. The fluency and escalate messages stay as they are.
  - `ACTION_TITLES.restored = 'Restored'`.

- [ ] **Step 1: Write the failing tests.**
  - `test_a_fluency_change_the_rereview_restores_is_accepted`, in `test_pipeline_review.py`. Use the fake runners the M3b pipeline tests use:
    - `run_pipeline` with a review runner that keeps in the first pass and replies `restore` with a note in the second, and a fluency runner that rewrites one line.
    - The line ends `accepted` with its pre-Fluency text.
    - One `restored` event with the diff and the note.
    - `summary["rereview"]["restored"] == 1`.
    - The re-review info line reads `"..., 0 rewritten, 1 restored, 0 flagged"`.
  - `test_a_restored_accepted_line_is_accepted_again`: the same flow over an `accepted` line with `fluency_accepted`, `review_accepted` and `review_again`.
  - `test_restored_is_a_decision_kind`, in `test_events.py`.
  - The `historyModel` test: `entryTitle('restored') === 'Restored'`.
- [ ] **Step 2: Run them.** `cd backend && .venv/bin/python -m pytest tests/translation/test_pipeline_review.py tests/translation/test_events.py -v`. Expect FAIL. The frontend title test passes even before the change, because of the capitalising fallback; keep it as a guard anyway.
- [ ] **Step 3: Implement** the interfaces above.
- [ ] **Step 4: Run every check.** `cd backend && .venv/bin/python -m pytest`, then `cd frontend && npm test && npm run build && npm run lint`. Expect everything to pass. `NeedsYou.test.tsx` "a group that empties…" is a known flake: rerun before blaming the change.
- [ ] **Step 5: Commit.** Message: `feat: log and count review restores`

---

After the final whole-branch review: merge to `main` locally (ask before pushing). Then run the D.C.5 field check in spec section 8, and update the master plan entry and AGENTS.md (Done, Next = M4b, the test counts, and any new known limit).
