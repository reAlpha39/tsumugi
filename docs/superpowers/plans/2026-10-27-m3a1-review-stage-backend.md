# M3a1 Review Stage (backend and Settings row) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Every subagent runs on sonnet (owner rule, 2026-10-23).

**Goal:** Run pipeline gains an optional `review` stage (keep, rewrite or flag per line, with a note) after the draft, plus a second short review pass over the lines auto-fix repaired, and a Review runner row in Settings.

**Architecture:** `translation/review.py` holds selection, the request and the per-line save; `pipeline.py` runs the stage through the same chunk loop as auto-fix and reorders `run_pipeline`; the acceptance pass gains a "reviewed" gate. A failed review chunk surfaces in Needs you as `Review failed`. The strip, header, labels, flag icons and the Run checkbox are the M3a2 plan, written after this one lands.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, SQLite, pytest; React and vitest for the one Settings row.

**Spec:** `docs/superpowers/specs/2026-10-27-review-stage-design.md` (sections 2 to 5 and the Settings part of 5). Read it first.

## Global Constraints

- Stored ids never change: `Line.status` values, stage names, `stage_runners` keys, revision stages.
- `stage_runners["review"]` has **no fallback** to the draft runner. No review runner (unset or `""`) means no review stage and the run behaves exactly as today.
- A run never touches `reviewed`, `approved` or orphaned lines, and never replaces text a person changed while the call was out.
- A rewrite keeps `qc_ignored`. A new `draft` revision clears **review** flags only; a Spot-check flag (`stage == "spot-check"`) stays.
- Tests first (RED, GREEN, refactor); each new rule or branch has a passing and a failing test. Immutable updates, small files, errors handled explicitly.
- Commit messages `<type>: <description>`. Never commit `tools/VNTextPatch/names.xml`.
- UI (Task 9): IBM Plex Sans, no gradients, shadows, emoji or all-caps labels; reuse the Auto-fix row's markup.
- Backend tests: `cd backend && .venv/bin/python -m pytest <path> -v`. Frontend: `cd frontend && npm test -- <file>`.

## Review Focus

Failure modes the spec implies; each has a test in the named task.

1. A reply that is junk (not JSON, ids not in the chunk, entries of the wrong shape) must not crash the stage (Task 1).
2. A rewrite that drops a `[[Tn]]` placeholder leaves the line `drafted` with a QC error, never accepted (Task 4).
3. A Stop during review ends the job `cancelled`, skips auto-fix and acceptance (Task 6).
4. A project with no review runner behaves exactly as before: no review events, no `summary["review"]`, same acceptance (Task 6).
5. A source that stops parsing mid-run fails its chunk as "Re-import needed", as the draft and auto-fix stages do (Task 5).

## File Structure

- Modify `backend/app/translation/runners.py` (`_reply`), `prompt.py` (templates), `pipeline.py` (stage, order, gate), `backend/app/db/session.py` (seed), `backend/app/queries.py`, `backend/app/needs_reasons.py`, `backend/app/api/jobs.py`, `backend/app/api/lines.py`, `frontend/src/components/settings/PipelineStages.tsx`.
- Create `backend/app/translation/review.py` (selection, request, apply). Tests: `backend/tests/translation/test_review_*.py`, `test_pipeline_review*.py`; `FakeReviewRunner` in `backend/tests/fakes.py`.

---

### Task 1: Review reply parsing

**Files:** Modify `backend/app/translation/runners.py:86-96`; Test `backend/tests/translation/test_review_reply.py`

**Interfaces:** Produces: `ChunkRequest.review: bool = False` and `parse_reply(content, line_ids, *, review: bool = False)`. With `review=True` only a dict entry with a valid action counts, as `Reply(text, note, extra)` where `extra["action"]` is `"keep"`, `"rewrite"` or `"flag"` and `text` is `""` for a keep; a draft-shaped entry (no valid `"action"`) is dropped, so the missing-id retry applies. With `review=False` every entry parses exactly as before. `build_review_request` sets `review=True` and each runner passes `req.review`. (As first written this task keyed on the presence of an `"action"` key, so a draft-shaped review reply defaulted to `keep` and passed the gate unreviewed; the review found it.)

- [ ] **Step 1: Failing tests.** `test_keep_and_flag_entries_have_no_text`: `parse_reply('{"1": {"action": "keep"}, "2": {"action": "flag", "note": "who speaks?"}}', (1, 2)) == {1: Reply("", None, {"action": "keep"}), 2: Reply("", "who speaks?", {"action": "flag"})}`. `test_a_rewrite_carries_text_and_note`. Drop cases, each asserting the id is absent: unknown action `"merge"`, rewrite without text, flag without note (or blank note), a non-dict value with an `"action"`-less string still parses as a draft reply, an id outside `line_ids`, reply `"no json"` raises `InvalidReply` (unchanged).
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** In `_reply`, when `value` is a dict containing `"action"`: return `None` unless the action is one of the three and its rule holds (rewrite: non-blank `text`; flag: non-blank `note`); otherwise `Reply(text or "", note, extra)`.
- [ ] **Step 4: Run `tests/translation/test_review_reply.py` and `test_runners.py`, expect PASS.**
- [ ] **Step 5: Commit** `feat: parse keep, rewrite and flag review replies`

### Task 2: Review template and its seed

**Files:** Modify `backend/app/translation/prompt.py` (add `REVIEW_SYSTEM`, `REVIEW_USER`, `DEFAULT_TEMPLATES["review"] = ("Default review", ...)`), `backend/app/db/session.py:46,123-136`; Test `backend/tests/translation/test_review_template.py`

**Interfaces:** Produces: `_seed_template(maker, stage: str) -> None` replacing `_seed_autofix_template` (same read-then-atomic-insert logic, keyed on `DEFAULT_TEMPLATES[stage]`); `open_db` calls it for `"autofix"` and `"review"`.

- [ ] **Step 1: Failing tests**, copying `test_autofix_template.py`: the review entry validates with variables inside `{style_guide, characters, glossary, history, preview, lines, source_lang, target_lang}` and uses `lines`; `open_db` on a fresh path yields exactly one active `review` row named `"Default review"`; a database with the row deleted gets it back on reopen; the autofix tests still pass.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** The prompt follows spec section 3: compare meaning, names, speaker, tone, voice, honorifics, glossary and style guide with the Japanese; default **keep**; rewrite only to repair a real error (dropped or invented meaning, wrong subject or voice, glossary or style guide violation), keeping every `[[Tn]]`; flag what it cannot settle alone, with a note; accurate but stiff English is kept. Each line object has `id`, `speaker`, `text` (source), `draft`. Reply shape `{"<id>": {"action": "keep"|"rewrite"|"flag", "text": "...", "note": "..."}}`, note one short sentence, required on flag. Then refactor the seed function.
- [ ] **Step 4: Run `test_review_template.py`, `test_autofix_template.py`, `test_open_db_race.py`, expect PASS.**
- [ ] **Step 5: Commit** `feat: seed a default review template`

### Task 3: Which lines need review, and the request

**Files:** Modify `backend/app/queries.py`; Create `backend/app/translation/review.py`; Test `backend/tests/translation/test_review_select.py`

**Interfaces:**
- Produces in `queries.py`: `needs_review_filter() -> ColumnElement[bool]`: true when no `AiResponse(stage="review")` for the line has `created_at` later than the line's newest `Revision` with stage in (`draft`, `autofix`) (a line with no such revision counts any review response as newer).
- Produces in `review.py`: `select_review_lines(db: Session, scope: dict, options: dict, *, repaired_in_job: int | None = None) -> tuple[list[Line], int]` and `build_review_request(db, project, chunk: list[Line], config: ParserConfig, *, history_lines: int | None = None, characters: bool = True) -> ChunkRequest`.

- [ ] **Step 1: Failing tests** (one each): selects a `drafted` line with a translation and no review result; skips a line once a later review `AiResponse` exists; selects it again after a newer `draft` revision, and after a newer `autofix` revision; skips a flagged line (also with `review_again`); skips `reviewed`, `approved`, orphaned and untranslated lines; excludes `accepted` unless `options["review_accepted"]`; `options["review_again"]` ignores earlier review results; `scope["file_ids"]` limits; a line whose source no longer parses is counted in the second value, not returned; `repaired_in_job=J` returns only lines with a `fixed` autofix `AiResponse` in job J that still need review. Request test: the user prompt holds the glossary entries of the chunk, the masked draft in each line's `draft` field, the history lines, and the active `review` template's text; `history_lines=0` and `characters=False` shorten it like the draft's ladder steps.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** Selection mirrors `select_autofix_lines` (order by file then ordinal, `_parses` filter) with `json_array_length(Line.flags) == 0`. The request reuses `build_context`, `with_history`, `characters_block`, `glossary_block`, `format_context`, `mask_translation`, and reads the oldest active `review` template as `build_autofix_request` does.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat: select lines that need review and build the review request`

### Task 4: Applying a review reply

**Files:** Modify `backend/app/translation/review.py`, `backend/app/translation/pipeline.py:130` (`save_translation`); Test `backend/tests/translation/test_review_apply.py`

**Interfaces:** Produces: `ReviewOutcome(action: Literal["kept","rewrote","flagged"], note: str | None, before: str, after: str)` (frozen dataclass) and `apply_review(db, line, reply: Reply, *, selected: str, author: str, job_id: int | None, config: ParserConfig, include_accepted: bool) -> ReviewOutcome | None`. `None` means not applied and no row written: status not `drafted` (or `accepted` when `include_accepted`), orphaned, or `line.translation != selected`.

- [ ] **Step 1: Failing tests:** keep writes one `AiResponse(stage="review", action="kept")` and no `Revision`; rewrite writes `Revision(stage="review")`, sets the unmasked text, status `drafted`, runs QC, writes `AiResponse(action="rewrote", revision_id=...)`, and keeps `qc_ignored`; a rewrite equal to the current text is a keep; **a rewrite that drops `[[T0]]` leaves the line `drafted` with `qc_status == "error"`** (Review Focus 2); flag appends `{"stage": "review", "author", "note", "created_at"}` to `Line.flags` (same shape as Spot-check's, UTC `%Y-%m-%dT%H:%M:%SZ`) and writes `AiResponse(action="flagged")`; an `accepted` line with `include_accepted` goes to `drafted` on rewrite and on flag, and is not applied without it; an edited or approved line, or a changed translation, returns `None` and writes nothing. In `test_pipeline.py` style: `save_translation` removes a `review` flag and keeps a `spot-check` flag.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** `apply_review` on the model of `apply_fix` (unmask with `mask`/`unmask`, `apply_qc(line, config, env=qc_env(db))`, no strict-subset guard). In `save_translation` set `line.flags = [f for f in line.flags if f.get("stage") != "review"]`.
- [ ] **Step 4: Run, plus `test_pipeline.py` and `tests/api/test_lines_api.py`, expect PASS.**
- [ ] **Step 5: Commit** `feat: apply keep, rewrite and flag review results`

### Task 5: The review stage in the chunk loop

**Files:** Modify `backend/app/translation/pipeline.py` (`_start`, `_save`, `_record_failures`, `run_job`, `_run`), `backend/tests/fakes.py`; Test `backend/tests/translation/test_pipeline_review.py`

**Interfaces:**
- Consumes: Tasks 1 to 4.
- Produces: `run_job(ctx, job_id, runner, *, chunk_size=..., sleep=..., finish=True, stage="draft", repairs_only=False) -> Outcome`; `stage="review"` runs the review stage, `repairs_only=True` selects `repaired_in_job=job_id`. `FakeReviewRunner(actions: dict[int, dict] | None = None)` in `fakes.py`: answers `{"action": "keep"}` per id unless `actions[id]` gives `{"action", "text", "note"}`; records `requests`.

- [ ] **Step 1: Failing tests:** `review` events and rows for keep, rewrite (event kind `rewrote`, `data.diff == {"before", "after"}` and `data.note`) and flag (`flagged`, `data.note`); `summary["review"] == {"selected", "kept", "rewrote", "flagged"}` and an info event `"Review: 4 lines, 2 kept, 1 rewritten, 1 flagged"` (the spec's wording; the summary key stays `rewrote`); `repairs_only` writes `summary["rereview"]` and `"Re-review: ..."`; chunk numbers continue the job's; a line approved or edited while its chunk is out is untouched; a missing id is retried once, then a `failed` event whose error starts `"Review failed: "` and is stored in `job.log`; a runner error does the same; **a source that stops parsing before the chunk runs fails as "Re-import needed"** (Review Focus 5); nothing selected makes no call and no event.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** Add a `_build_review_request` `RequestBuilder` and `_save_review` dispatched from `_save` by `run.stage`. Extract what the autofix branch of `_start` shares with the new branch (chunk numbering, queued event, files summary) into one helper instead of copying it. In `_record_failures`, prefix `failure.error` with `"Review failed: "` when `run.stage == "review"`. Event stage is `review` for both passes. Selection is `select_review_lines(db, job.scope, job.options, repaired_in_job=job_id if repairs_only else None)`, and `apply_review` gets `include_accepted=bool(job.options.get("review_accepted"))`.
- [ ] **Step 4: Run `test_pipeline_review.py`, `test_pipeline.py`, `test_pipeline_autofix.py`, expect PASS.**
- [ ] **Step 5: Commit** `feat: run the review stage through the chunk loop`

### Task 6: Pipeline order, second pass and the acceptance gate

**Files:** Modify `backend/app/translation/pipeline.py` (`run_pipeline`, `accept_clean`); Test `backend/tests/translation/test_pipeline_review_order.py`

**Interfaces:** Produces: `run_pipeline(ctx, job_id, runner, *, autofix_runner=None, review_runner: Runner | None = None, chunk_size=..., sleep=...)`; `accept_clean(db, scope, *, require_reviewed: bool = False) -> int` (with it, a line `needs_review_filter()` selects is not accepted).

- [ ] **Step 1: Failing tests:** event stage order is draft, review, autofix, review; with no `review_runner` the events, `summary` keys and acceptance equal today's (Review Focus 4); the second pass requests only lines auto-fix repaired in the job; a Stop sent during review ends `cancelled`, no auto-fix event, nothing accepted (Review Focus 3); a halt in review ends `failed`, nothing accepted; a repaired line whose second review failed stays `drafted` and unaccepted, and `summary["unreviewed"]` plus an info event name the count; a clean, unflagged, reviewed line is accepted; a flagged line is not; an auto-fix halt still accepts the reviewed clean lines.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** After the draft job: review (when `review_runner`), then auto-fix as today, then `run_job(..., stage="review", repairs_only=True)` when auto-fix fixed at least one line, then acceptance with `require_reviewed=review_runner is not None`. Cancel and halt exits reuse the draft stage's messages. The three copies of the accept-and-finish tail collapse into one helper; behavior without a review runner must not change.
- [ ] **Step 4: Run all `tests/translation`, expect PASS.**
- [ ] **Step 5: Commit** `feat: review between draft and auto-fix, then re-review the repairs`

### Task 7: API options and the review runner

**Files:** Modify `backend/app/api/jobs.py:40-47,148-175`; Test `backend/tests/api/test_jobs_api.py`

**Interfaces:** Produces: `Options.review_accepted: bool = False`, `Options.review_again: bool = False` (stored in `Job.options`); `_start` passes `review_runner=` to `run_pipeline`.

- [ ] **Step 1: Failing tests:** `POST /pipeline` with `{"options": {"review_accepted": true}}` stores it in the job's options; with `stage_runners["review"]` set to a runner, `run_pipeline` receives it; unset or `""` passes `None` and the start is 201; a set but unknown runner gives 409 `"no review runner"`; a bad agy path gives 409 with the agy message; `POST /jobs` is unchanged.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** beside the autofix resolution, but only when `stage_runners.get("review")` is non-empty (no fallback).
- [ ] **Step 4: Run `tests/api`, expect PASS.**
- [ ] **Step 5: Commit** `feat: accept the review options and resolve the review runner`

### Task 8: "Review failed" in Needs you

**Files:** Modify `backend/app/queries.py` (`needs_you_filter`), `backend/app/needs_reasons.py:9-22`, `backend/app/api/lines.py:33`; Test `backend/tests/test_needs_reasons.py`, `backend/tests/api/test_lines_api.py`

**Interfaces:** Produces: `review_failed_line_ids(db) -> set[int]` (ids in the latest pipeline job's `log` entries whose error starts `"Review failed:"`); reason group `("review-failed", "Review failed")` placed after `invalid-reply`; `"Review failed"` added to `_FAILURE_LABELS`.

- [ ] **Step 1: Failing tests:** a `drafted`, clean, unflagged line named in a `"Review failed: ..."` log entry is in `needs_you_filter` and its reason is `{"kind": "failed", "label": "Review failed", "message": <the error>}`; the group counts as `review-failed`; the line leaves the queue once approved (status `approved`) or when a later pipeline job's log lacks it; a `drafted` clean line with a plain `Invalid reply` entry still does **not** appear (only review failures extend the filter); existing `needs_reasons` tests pass.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** Add `and_(Line.status == "drafted", line_id_in(review_failed_line_ids(db), "review_failed_line_ids"))` to `needs_you_filter`.
- [ ] **Step 4: Run both test files, expect PASS.**
- [ ] **Step 5: Commit** `feat: show lines whose review failed in Needs you`

### Task 9: The Review row in Settings

**Files:** Modify `frontend/src/components/settings/PipelineStages.tsx`; Test `frontend/src/components/settings/PipelineStages.test.tsx`

**Interfaces:** Consumes: `updateProject(slug, { stage_runners })` and the existing `choose(stage, name)`. A third table row, stage "Review", what it does "Checks each draft against the Japanese; keeps, rewrites or flags it", select `aria-label="Review runner"` whose first option is `<option value="">Off (skip review)</option>`, with the same "Missing runner" mark as the Auto-fix row. The Draft row's description becomes "Translates every line from the Japanese. Also the default for Auto-fix and Setup."

- [ ] **Step 1: Failing tests:** the row renders with "Off (skip review)" selected when `stageRunners.review` is absent; choosing a runner calls `updateProject` with `{ stage_runners: { draft, review: <name> } }`; choosing Off saves `review: ""`; a saved name no runner has shows "Missing runner"; the Draft description text is present.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** by following the Auto-fix row (factor the shared select into one small component if the copy would be near-identical).
- [ ] **Step 4: Run `npm test -- PipelineStages`, then `npm run lint` and `npm run build`, expect PASS.**
- [ ] **Step 5: Commit** `feat: add the Review runner row to Settings`

---

**Built 2026-10-27** by agy on branch `m3a1-review-stage`, then reviewed by two sonnet reviewers (backend, frontend) and fixed by two sonnet fixers; merged fast-forward into `main`. Backend 1,451 passed (2 skipped), frontend 1,063. agy's departures list was incomplete again (it missed the `keep` default, a restructured `run_pipeline` tail with a new final `cancelled` check, a new `review_queued` event kind, and a wider `FakeReviewRunner`). The review found and the fixers repaired: a draft-shaped review reply recorded as `keep` (parse hint added), a keep without a note hiding the draft's note in `line_outs`, a Review failed clause lacking the needs-review condition, the "rewrote" wording, five mutations the tests missed (now guarded), and on the frontend a missing preserve-other-stages test, a stale help sentence, and the Missing runner mark not tied to its select.

**Done when:** all nine tasks pass their tests, `cd backend && .venv/bin/python -m pytest` and `cd frontend && npm test` pass, and a run with a review runner set shows `review` events, a rewrite in the log with note and diff, a flag in Needs you with its note, and a run without one is unchanged. The D.C.5 field check waits for M3a2 (strip, labels, flag icons), because it reads the whole feature.
