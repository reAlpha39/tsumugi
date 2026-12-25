# Overflow and Glossary QC, Part B: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** When a line's current text is a re-review restore of an Auto-fix candidate, tell Escalate and a later Auto-fix the rejected candidate and the re-review's note, so they do not repeat the loss; ship only if a measured check on copies passes.

**Architecture:** One revision walk in `app/translation/earlier.py` finds the restores that put the current text in place (the walk `autofix._was_restored` uses today) and renders one appended block. `build_autofix_request` and `build_escalate_request` append the block after the rendered template, as the bounded overflow retry appends its feedback. No template, default or upgrade changes.

**Tech Stack:** Python 3.12+, SQLAlchemy, pytest; the measured check runs on the owner's Windows box over SSH against copies.

**Spec:** `docs/superpowers/specs/2026-11-12-overflow-and-glossary-qc-design.md` (decision 3, Part B, "Measured checks" B).

## Global Constraints

- No new setting, table, stage, template change, default-template upgrade or extra model call per line (spec anti-goals).
- No weakening of the strict-progress guard, the restored-candidate guard (`_was_restored` keeps refusing the exact rejected candidate) or re-review.
- The block goes after the rendered template, so edited templates get it too.
- "Current text is a restore" uses the `_was_restored` walk: newest revision first, only through `review`, `fluency` and `autofix` revisions; a human edit, fresh draft, TM or Escalate revision ends it. A restore counts only while `rejected_autofix["source"] == line.source_raw` and the restore revision's text equals `line.translation`.
- The candidate is sent masked (`mask_translation(candidate, mask(line.source_raw, config))`), like the bounded retry's `rejected_candidate`.
- Tests first, small diffs, `<type>: <description>` commits, work in a git worktree, stage by name, do not edit `AGENTS.md`.
- Merge only after Task 3's check passes; if it fails, the branch stays unmerged and the result is recorded.

## Review Focus

1. A line restored, then changed again by a later Fluency rewrite: its current text is no longer the restore, so no block.
2. A line restored twice with two different candidates: both candidates and notes appear, newest first.
3. A restore whose note is empty or `None`: the block still carries the candidate, with `"review_note": ""`.
4. An Escalate request near the prompt budget: the block counts toward the budget before context is trimmed (it is part of the request `render_request([], [])` measures).
5. A Fluency-only restore (no `rejected_autofix`) gives no block.

---

### Task 1: Restore lookup and block in `earlier.py`

**Files:**
- Modify: `backend/app/translation/earlier.py`
- Modify: `backend/app/translation/autofix.py:170-179` (`_was_restored` uses the new lookup)
- Test: `backend/tests/translation/test_earlier.py`

**Interfaces:**
- Produces, in `app/translation/earlier.py`:
  - `@dataclass(frozen=True) class Restore: candidate: str; note: str` (candidate unmasked as stored in `Revision.rejected_autofix["candidate"]`; note from the `AiResponse` whose `revision_id` is the restoring revision, stage `review`, `""` when missing or `None`).
  - `restores(db: Session, line: Line) -> list[Restore]`: every restore in the walk above whose text is the current text and whose source matches, newest first.
  - `restore_block(db: Session, lines: Sequence[Line], config: ParserConfig) -> str`: `""` when no line has a restore; otherwise exactly
    `RESTORE_BLOCK_INTRO + json.dumps(entries, ensure_ascii=False)` with
    `RESTORE_BLOCK_INTRO = "\n\nEarlier shortenings of these lines were rejected by review because they lost meaning. Do not repeat them: keep what each review note says was lost, and fit the box another way.\n"`
    and `entries` one dict per restore, in line order then newest first: `{"id": str(line.id), "rejected_candidate": <masked>, "review_note": <note>}`.
- `autofix._was_restored(db, line, candidate)` becomes `any(r.candidate == candidate for r in restores(db, line))`, same behaviour.

- [ ] **Step 1: Write the failing tests**

Reuse the `restored_line` helper pattern of `tests/translation/test_rejected_autofix.py` (import it or copy it; it restores `CANDIDATE` to `BASELINE` with note "Use the descriptive noun.").

```python
def test_restores_finds_the_restore_that_put_the_current_text_in_place(ctx_with_lines):
    # restored_line(...) → restores(db, line) == [Restore(CANDIDATE, "Use the descriptive noun.")]

def test_a_later_change_ends_the_restore(ctx_with_lines):
    # after restored_line, add Revision(stage="fluency", text="My aunt arrived.") and set line.translation to it
    # → restores(db, line) == []

@pytest.mark.parametrize("stage", ["draft", "human", "escalate"])
def test_a_newer_draft_human_or_escalate_revision_stops_the_walk(ctx_with_lines, stage):
    # after restored_line, add Revision(stage=stage, text=BASELINE) (same text) → restores == []

def test_a_changed_source_drops_the_restore(ctx_with_lines):
    # after restored_line, line.source_raw = "叔母さんだよ" → restores == []

def test_a_fluency_only_restore_has_no_entry(ctx_with_lines):
    # restored_line(db, lid, stage="fluency") → restores == []

def test_two_restores_come_newest_first(ctx_with_lines):
    # restore CANDIDATE, then apply_fix with "Oba-san came." (fixed), then apply_review restore with note "Keep the noun."
    # → [r.candidate for r in restores] == ["Oba-san came.", CANDIDATE]

def test_an_empty_review_note_becomes_an_empty_string(ctx_with_lines):
    # restore with Reply("", note=None, extra={"action": "restore"}) → restores(...)[0].note == ""

def test_restore_block_is_empty_without_restores(ctx_with_lines):
    # a plain drafted line → restore_block(db, [line], SAMPLE_CONFIG) == ""

def test_restore_block_lists_each_restore_with_its_masked_candidate(ctx_with_lines):
    block = restore_block(db, [line], SAMPLE_CONFIG)
    assert block.startswith(RESTORE_BLOCK_INTRO)
    assert json.loads(block[len(RESTORE_BLOCK_INTRO):]) == [
        {"id": str(line.id), "rejected_candidate": CANDIDATE, "review_note": "Use the descriptive noun."}
    ]
```

Add one masking case: a source holding a tag (use the tag form `SAMPLE_CONFIG` masks in existing autofix tests) whose candidate shows the masked placeholder in `rejected_candidate`, not the raw tag.

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_earlier.py -v`
Expected: the new tests FAIL with ImportError on `Restore`/`restores`/`restore_block`.

- [ ] **Step 3: Implement `Restore`, `restores`, `restore_block`, `RESTORE_BLOCK_INTRO`; point `_was_restored` at `restores`**

Keep the import direction one way: `autofix.py` imports from `earlier.py`, never the reverse.

- [ ] **Step 4: Run the covering tests**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_earlier.py tests/translation/test_rejected_autofix.py tests/translation/test_autofix.py tests/translation/test_autofix_overflow_retry.py tests/translation/test_review_earlier_request.py -q`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/earlier.py backend/app/translation/autofix.py backend/tests/translation/test_earlier.py
git commit -m "feat: find the re-review restores behind a line's current text"
```

### Task 2: Append the block to Auto-fix and Escalate requests

**Files:**
- Modify: `backend/app/translation/autofix.py` (`build_autofix_request`)
- Modify: `backend/app/translation/escalate.py` (`build_escalate_request`)
- Test: `backend/tests/translation/test_autofix.py` (or `test_autofix_template.py`, whichever holds request-building tests), `backend/tests/translation/test_escalate_request.py`

**Interfaces:**
- Consumes: `restore_block(db, lines, config) -> str` and `RESTORE_BLOCK_INTRO` from Task 1.
- Produces: no new names. `build_autofix_request(...).user` = rendered template user text + `restore_block(db, chunk, config)` + the existing overflow-retry feedback text when `feedback` is given (restore block first). `build_escalate_request(...).user` = rendered template user text + `restore_block(db, [target], config)`, inside `render_request`, so the budget measurement `render_request([], [])` includes it. `system` is unchanged in both.

- [ ] **Step 1: Write the failing tests**

```python
def test_autofix_request_carries_the_restore_block_only_for_restored_lines(ctx_with_lines):
    # chunk = [restored line, plain overflowing line]
    # request.user ends with restore_block(db, chunk, SAMPLE_CONFIG); the block's JSON names only the restored id

def test_autofix_request_without_restores_is_unchanged(ctx_with_lines):
    # no restore → RESTORE_BLOCK_INTRO not in request.user

def test_autofix_retry_feedback_follows_the_restore_block(ctx_with_lines):
    # with feedback={line.id: {...}} → user.index(RESTORE_BLOCK_INTRO) < user.index("One retry after a rejected shortening attempt")

def test_an_edited_autofix_template_still_gets_the_block(ctx_with_lines):
    # pass template=TemplateText(system="S", user="U {{lines}}") → RESTORE_BLOCK_INTRO in request.user

def test_escalate_request_carries_the_restore_block(ctx_with_lines):
    # restored line → RESTORE_BLOCK_INTRO in request.user, its JSON names the line and the masked candidate

def test_escalate_request_without_a_restore_is_unchanged(ctx_with_lines):
    # plain flagged line → RESTORE_BLOCK_INTRO not in request.user

def test_escalate_budget_counts_the_block(ctx_with_lines, monkeypatch):
    # monkeypatch escalate.ESCALATE_PROMPT_BUDGET so that the request without the block just fits all context
    # and with the block does not; with a restore present, fewer history lines are kept than without one,
    # and request.prompt_chars <= the patched budget
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_escalate_request.py tests/translation/test_autofix.py -k "restore_block or block" -v`
Expected: FAIL (no block in the requests).

- [ ] **Step 3: Implement the two appends**

Compute the escalate block once before `render_request`, then append it to `render(template.user, values)`.

- [ ] **Step 4: Run the covering tests**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_escalate_request.py tests/translation/test_escalate_template.py tests/translation/test_pipeline_escalate.py tests/translation/test_autofix.py tests/translation/test_autofix_template.py tests/translation/test_autofix_overflow_retry.py tests/translation/test_pipeline_autofix.py tests/translation/test_studio.py tests/translation/test_studio_try.py -q`
Then once: `cd backend && .venv/bin/python -m pytest -n auto -q`
Expected: all PASS except the known failures listed in `AGENTS.md` ("Last test counts"); rerun any other failure alone before blaming the change.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/autofix.py backend/app/translation/escalate.py backend/tests/translation/test_autofix.py backend/tests/translation/test_escalate_request.py
git commit -m "feat: tell Auto-fix and Escalate what a re-review restore said"
```

### Task 3: Measured check B on copies (controller-run, gates the merge)

Run by the controller, not an implementer subagent: it needs SSH to the owner's Windows box (`realpha39@rec39`, cmd login shell; run Python with `D:\Code\oss\game-translator\backend\.venv\Scripts\python.exe -X utf8`) and the configured API runner's key, which lives only in that box's keyring. Never print, store or copy the key or the access token. Every script is side-effect free on live data: copy `project.db` first, work only on the copy, keep writes under a `__main__` guard, never import one scratch script from another.

**Files:**
- Create: `docs/records/2026-11-12-restore-feedback-protocol.md` (before any call), `docs/records/2026-11-12-restore-feedback-results.md`, `docs/records/2026-11-12-restore-feedback-manifest.json` (line ids, revision ids, source and candidate SHA-256s, arm/repeat labels; no raw text).
- Raw replies and assessor packets stay in the session scratchpad, not the repo.

- [ ] **Step 1: Freeze the sample.** On a copy of `dc5fl`'s `project.db` (`%LOCALAPPDATA%\GameTranslator\workspace\dc5fl\project.db`), list the lines whose history in jobs 34 and 35 is Auto-fix `fixed`, then review `restored`, then Escalate. Expected from the run read: #1064, #8532, #8554, #8639, #27079 (job 34) and #994, #27079 (job 35), deduplicated to the state each first reached Escalate. For each, roll the copy back to that state: `line.translation` = the restoring revision's text, delete that line's revisions and AiResponses created after the restoring review's AiResponse, restore `flags` and `qc_issues` by re-running QC (`apply_qc`). Confirm `restores(db, line)` returns the candidate and note seen in the history. Write the protocol (sample, arms, runner, repeats, assessor brief, the stop rule below) before any model call.

- [ ] **Step 2: Run both arms.** Copy the branch's `backend/app` to a temp folder on the box and put it first on `PYTHONPATH`. For each line build the Escalate request with `build_escalate_request` twice: arm `current` with `earlier.restore_block` monkeypatched to return `""`, arm `block` unpatched. Send each through the project's configured Escalate runner (`vertex-gemini-3.8-flash`, built the way `pipeline.py` builds stage runners), serially, three repeats per arm per line. Save each reply's parsed text, note, tokens and latency; do not apply replies to any database.

- [ ] **Step 3: Assess blind.** Deduplicate candidates per line, shuffle, label anonymously. Two fresh assessors in isolated contexts, each given only: the Japanese source, five lines before and after, the restore note, and the anonymous candidates. Per candidate: keeps the fact the note names (yes/no); other meaning loss (none/minor/material); naturalness 1-5. QC fit is computed mechanically with `run_qc` on the copy's settings (44 x 3), not judged.

- [ ] **Step 4: Decide.** Proceed if the `block` arm keeps the named fact in more outcomes than `current` and adds no jointly material loss (both assessors say material). Otherwise stop: the branch stays unmerged. Either way, write the results doc (counts per arm, per line, agreement, QC fit, token and latency medians, the limits: tiny sample, direction check, one runner) and the manifest, and commit them on the branch:

```bash
git add docs/records/2026-11-12-restore-feedback-protocol.md docs/records/2026-11-12-restore-feedback-results.md docs/records/2026-11-12-restore-feedback-manifest.json
git commit -m "docs: record the restore feedback check"
```

- [ ] **Step 5: Clean up.** Delete the copy and the temp code folder on the box; confirm the live `dc5fl` `project.db` hash and the job list are unchanged from Step 1's record.

## After merge (if Task 3 passes)

Deploy and restart on Windows. On the next run with a restore that reaches Escalate, its rewrite should keep what the restore note named. Update `AGENTS.md`, the master plan and `docs/known-limits.md` (Escalate's meaning stays unchecked until Part E).
