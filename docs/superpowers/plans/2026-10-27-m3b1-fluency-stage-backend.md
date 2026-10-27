# M3b1 Fluency Stage (backend and API) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Every subagent runs on sonnet (owner rule, 2026-10-23).

**Goal:** Run pipeline gains an optional `fluency` stage (an English-only polish with a cultural guard) after review, a re-review of what fluency rewrote, a polish gate on acceptance, and the options and project setting the stage reads.

**Architecture:** `translation/fluency_guard.py` is a pure function; `translation/fluency.py` holds selection, the English-only request and the per-line save, mirroring `review.py`; `pipeline.py` runs the stage through the same chunk loop as review and auto-fix and reorders `run_pipeline`. The Run strip, the Settings row and the Run checkbox are M3b2.

**Tech Stack:** Python 3.12+, FastAPI, SQLAlchemy, SQLite, pytest.

**Spec:** `docs/superpowers/specs/2026-10-27-fluency-stage-design.md` (all of it, 2 to 5 and 8 most). Read it first, and the review plan `2026-10-27-m3a1-review-stage-backend.md` for the pattern this copies.

## Global Constraints

- Stored ids never change: `Line.status`, stage names, `stage_runners` keys, revision stages. Stage name is `fluency` everywhere (events, `AiResponse`, `Revision`, flags).
- `stage_runners["fluency"]` has no fallback to the draft runner; a project without one behaves exactly as today (`runner_for` already raises `LookupError` for it).
- A run never touches `reviewed`, `approved` or orphaned lines, and never replaces text a person changed while the call was out.
- Honorific suffixes: `san kun chan sama senpai sensei dono nee nii`. Bare words (the standalone check): `senpai sensei sama dono`.
- The standalone-honorific check is a project setting `fluency_guard_standalone_honorifics`, default on, never a constant.
- The guard compares masked text (`[[Tn]]` view), never unmasked text. The proposed text in a flag note is the masked view.
- A rewrite is applied only if QC finds no issue the current text did not already have. Flags and notes never carry a `Line.flags` entry for an `accepted` line (spec 4, option B).
- No fluency request contains a line's `source` text or any Japanese name or glossary key. The owner's style guide and speaking styles go as written.
- Tests first (RED, GREEN, refactor); each new rule or branch has a passing and a failing test. Commit messages `<type>: <description>`. Never commit `tools/VNTextPatch/names.xml`.
- Backend tests: `cd backend && .venv/bin/python -m pytest <path> -v`.

## Review Focus

1. An auto-fix halt, or a failed polish chunk, must never let `_finish_pipeline` accept an unpolished line (Task 7).
2. An `accepted` line under `fluency_accepted` is never pulled back by a guard trip, a model flag, or a rewrite that adds a QC issue (Task 5, Task 7).
3. Honorific edges: a stutter ("N-Nii-san"), U+2010/U+2011 hyphens, a repeated honorific collapsed to a pronoun, a swapped pair, "Aya-senpai" not double counted (Task 1).
4. A project with a fluency runner and no review runner works (no second pass, no crash) and a project with neither behaves as today (Task 7).
5. A fluency failure reads "Fluency failed", not "Invalid reply", and its chip counts it (Task 9).

## File Structure

- Create `backend/app/translation/fluency_guard.py`, `backend/app/translation/fluency.py`.
- Modify `backend/app/translation/prompt.py`, `backend/app/translation/pipeline.py`, `backend/app/queries.py`, `backend/app/needs_reasons.py`, `backend/app/db/models.py`, `backend/app/db/session.py`, `backend/app/api/jobs.py`, `backend/app/api/lines.py`, `backend/app/api/projects.py`.
- Tests: `backend/tests/translation/test_fluency_*.py`, `test_pipeline_fluency*.py`, `backend/tests/fakes.py`, plus the existing files named per task.

---

### Task 1: The cultural guard

**Files:** Create `backend/app/translation/fluency_guard.py`; Test `backend/tests/translation/test_fluency_guard.py`

**Interfaces:**
- Produces:
  ```python
  HONORIFIC_SUFFIXES: tuple[str, ...]; STANDALONE_HONORIFICS: tuple[str, ...]
  @dataclass(frozen=True)
  class GuardResult:
      dropped: tuple[str, ...]   # readable, e.g. "placeholder [[T0]]", "glossary term Touko", "honorific Mika-san", "standalone honorific Senpai"
      @property
      def ok(self) -> bool
  def check_rewrite(draft: str, rewrite: str, glossary_targets: Iterable[str], *, standalone_honorifics: bool) -> GuardResult
  ```
  `draft` and `rewrite` are masked views.

- [ ] **Step 1: Failing tests**, one per case: a dropped `[[T0]]` fails and a moved one passes; a dropped glossary term fails; a capitalised term is case-sensitive (`"she ran off"` to `"she dashed off"` with target `"Ran"` passes); a lowercase term is case-insensitive; `"Mr."` is protected by the boundary rule; an empty target is skipped; a dropped `Mika-san` fails; `"Aya-san said Aya-san would come"` to `"... said she would come"` passes; `"Aya-san and Mika-chan"` to `"Aya-chan and Mika-san"` fails; `"N-Nii-san, wait"` to `"Nii-san, wait"` passes (a one-letter host is ignored) and `"Nii-san"` dropped fails; a U+2011 hyphen in the draft still matches a `-` in the rewrite; extra honorifics in the rewrite pass; case-only changes pass; a draft with nothing to protect passes. Standalone: `"Senpai, wait!"` to `"Hey, wait!"` fails on and passes off; `"Senpai! Senpai!"` to `"Senpai!"` passes; `"Aya-senpai, hi"` to `"Aya-senpai, hello"` passes with the check on, and to `"Aya, hello"` fails as the pair (aya, senpai).
- [ ] **Step 2: Run, expect FAIL** (`ModuleNotFoundError`).
- [ ] **Step 3: Implement.** Normalise U+2010 and U+2011 to `-` in the draft, rewrite and terms; lower-case for pairs. Pairs: split each `[\w'-]+` token on `-` and take `(parts[i-1], parts[i])` where `parts[i]` is a suffix and the host has two or more letters; the draft's pair set must be a subset of the rewrite's. Bare words are tokens equal to a standalone word, compared by presence. Placeholders compare as `Counter` (`[[T\d+]]`). Glossary: `(?<!\w)` + `re.escape(term)` + `(?!\w)`, flags `IGNORECASE` unless the term's first character is uppercase; a term counts only if the draft has it.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat: add the fluency cultural guard`

### Task 2: Template, seed and the project setting

**Files:** Modify `backend/app/translation/prompt.py` (`DEFAULT_TEMPLATES`, l.122), `backend/app/db/session.py:47`, `backend/app/db/models.py:64`, `backend/app/api/projects.py` (`ProjectPatch`, l.68); Test `backend/tests/translation/test_fluency_template.py`, `backend/tests/test_projects_store.py` (migration, pattern at l.126-155), `backend/tests/api/test_projects_api.py` (pattern l.135-150)

**Interfaces:**
- Produces: `FLUENCY_SYSTEM`, `FLUENCY_USER` and `DEFAULT_TEMPLATES["fluency"] = ("Default fluency", FLUENCY_SYSTEM, FLUENCY_USER)`; `Project.fluency_guard_standalone_honorifics: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())` (import `true` beside `false`); `ProjectPatch.fluency_guard_standalone_honorifics: bool | None = None`.

- [ ] **Step 1: Failing tests:** opening a database seeds one active `fluency` template, and a second open does not add another; an existing database with no active `fluency` row gains one and an existing active row is kept; `validate` passes for both prompts and neither uses `{{box}}`; the system prompt says the editor sees only the English; the user prompt holds `{{style_guide}} {{characters}} {{glossary}} {{history}} {{lines}} {{preview}}` and the keep/rewrite/flag reply instruction. Migration: an old `project` table without the column (`_create_old_table(..., without="fluency_guard_standalone_honorifics")` and a raw `INSERT`) opens with the value `True`. API: a new project has `True` in `GET /api/projects/{slug}`; `PATCH {"fluency_guard_standalone_honorifics": false}` saves and returns it (`exclude_none` keeps `False`).
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** `FLUENCY_SYSTEM` and `FLUENCY_USER` are the `[system]` and `[user]` blocks of the v1 default fluency template, copied verbatim from `docs/superpowers/specs/2026-10-21-game-translator-design.md:527-562`. Add `_seed_template(maker, "fluency")` after review in `_open_db`. `_add_missing_columns` adds the column on its own (a `server_default` makes it addable).
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat: add the fluency template and the standalone-honorific project setting`

### Task 3: Which lines need polish

**Files:** Modify `backend/app/queries.py` (`needs_review_filter`, l.72); Create `backend/app/translation/fluency.py` (selection part); Test `backend/tests/translation/test_fluency_select.py`, `backend/tests/translation/test_review_select.py`

**Interfaces:**
- Produces:
  ```python
  def needs_polish_filter() -> ColumnElement[bool]   # queries.py: no AiResponse(stage="fluency") newer than the newest Revision(stage="draft")
  def select_fluency_lines(db: Session, scope: dict, options: dict) -> tuple[list[Line], int]   # fluency.py: (lines, skipped_unparseable)
  ```
- Changes: `needs_review_filter` counts revisions with stage in `("draft", "autofix", "fluency")`.

- [ ] **Step 1: Failing tests:** fresh `drafted` line is selected; a line with a newer `fluency` response is not; a newer `draft` revision (Re-translate) selects it again; an `autofix` revision does not; a `review` revision does not; a flagged line, an untranslated line, `reviewed`, `approved` and orphaned lines are skipped; `accepted` is selected only with `options["fluency_accepted"]`; `fluency_again` ignores earlier results but still skips flags; `scope["file_ids"]` limits; an unparseable source is counted in `skipped`. In `test_review_select.py`: a `fluency` revision newer than a review response makes `needs_review_filter` true again.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement**, copying `select_review_lines` and `needs_review_filter`'s shape (reuse `chunker._parses` and `parser_config`).
- [ ] **Step 4: Run both files plus `tests/translation/test_review_select.py`, expect PASS.**
- [ ] **Step 5: Commit** `feat: select the lines that need polish`

### Task 4: The English-only request

**Files:** Modify `backend/app/translation/fluency.py`; Test `backend/tests/translation/test_fluency_request.py`

**Interfaces:**
- Consumes: `build_context`, `with_history`, `ContextLine` (`chunker.py`), `render`, `PromptTemplate`, `Character` (`name_en`, `gender`, `personality_prompt`), `GlossaryEntry.target_term`.
- Produces: `build_fluency_request(db: Session, project: Project, chunk: list[Line], config: ParserConfig, *, history_lines: int | None = None, characters: bool = True) -> ChunkRequest` with `review=True`.

- [ ] **Step 1: Failing tests** on a project whose lines, characters and glossary hold Japanese: the rendered `system` and `user` contain no line's `source` text, no `Character.name_jp`, no `GlossaryEntry.source_term`; `lines` JSON items are `{"id", "text"}` plus `"speaker"` only when the character has a `name_en`; `text` is the masked current translation; history and preview hold English translations only and leave out untranslated neighbours; the characters block lists `name_en`, gender and `Speaks like: ...` for the speakers of the chunk and history, and `(none)` when `characters=False`; the glossary block lists target terms (no notes) that occur in the chunk's English, and `(none)` when none; `history_lines=0` empties history; a custom template without `{{preview}}` still renders; the style guide goes as written, even with Japanese in it.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** with its own English builders (`format_context`, `characters_block` and `glossary_block` carry Japanese, so do not call them). How they share helpers with `names.py` (`MAX_CHARACTERS`, `_speakers`, `_flat`, `_sentence`) is the builder's call.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat: build the English-only fluency request`

### Task 5: Applying a fluency reply

**Files:** Modify `backend/app/translation/fluency.py`; Test `backend/tests/translation/test_fluency_apply.py`

**Interfaces:**
- Consumes: `check_rewrite` (Task 1), `run_qc`, `qc_env`, `apply_qc`, `autofix.issue_ids`, `mask`, `unmask`, `mask_translation`, `Reply`, `ORPHANED`.
- Produces:
  ```python
  @dataclass(frozen=True)
  class FluencyOutcome:
      action: Literal["kept", "rewrote", "flagged"]   # "flagged" means a Decisions event is due; see the accepted-line cases
      note: str | None
      before: str
      after: str
  def apply_fluency(db: Session, line: Line, reply: Reply, *, selected: str, author: str, job_id: int | None, config: ParserConfig, include_accepted: bool, glossary_targets: Sequence[str], standalone_honorifics: bool) -> FluencyOutcome | None
  ```
  Returns `None` when the line changed, is not receivable, or the reply has no valid action.

- [ ] **Step 1: Failing tests:** keep writes an `AiResponse` (`kept`) and no revision; a rewrite equal to the text is a keep; a rewrite that passes the guard writes a `Revision(stage="fluency")`, sets the translation, status `drafted` (an `accepted` line goes back), keeps `qc_ignored`, writes `AiResponse` `rewrote` with `revision_id`. A guard trip on a `drafted` line applies nothing, adds one `flags` entry (`stage="fluency"`, author, note naming what dropped plus the masked proposed text, `created_at`) and `AiResponse` `flagged`; the same trip on an `accepted` line adds no flag, keeps status `accepted`, writes `AiResponse` `kept` carrying the same note, and returns `action="flagged"`. A model `flag` follows the same split. A rewrite that adds a QC issue (a clean accepted line made too long for the box) applies nothing and writes `AiResponse` `kept` whose note names the issue (outcome `kept`); one that only keeps an old issue is applied. A flag note holds `[[T0]]`, not the unmasked tag. A line edited while the call was out, `reviewed`, `approved`, orphaned, an `accepted` line without `include_accepted`, and an unknown or textless action all return `None` and write nothing.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** after `apply_review` (same guards and flag dict). Order for a rewrite: equal-text check, guard, QC subset (`issue_ids(new) <= issue_ids(old)` over `asdict(issue)` for `run_qc(line.source_raw, text, config, line.qc_ignored, env=qc_env(db))` against `line.qc_issues`), then apply. Do not call `apply_qc` until the rewrite is accepted, since it mutates the line.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat: apply a fluency reply with the guard and a QC check`

### Task 6: The fluency stage in the chunk loop

**Files:** Modify `backend/app/translation/pipeline.py` (`_build_*_request` l.104-140, `save_translation` l.152, `_announce`, `_record_failures` l.458, `_save_*`/`_save` l.575-657, `_chunk` l.664, `_start` l.745, `_run` l.923); Modify `backend/tests/fakes.py`; Test `backend/tests/translation/test_pipeline_fluency.py`

**Interfaces:**
- Consumes: `select_fluency_lines`, `build_fluency_request`, `apply_fluency` (Tasks 3 to 5), `_prepare_pipeline_stage`, `_Run.start_ai_id`.
- Produces: `run_job(ctx, job_id, runner, stage="fluency")` works on its own; `_build_fluency_request(db, project, piece, config, history_lines, characters) -> ChunkRequest`; `_save_fluency(db, run, job, chunk, config, results) -> None`; `FakeFluencyRunner(FakeReviewRunner)` in `tests/fakes.py` (name `fake-fluency`, model `fake-fluency-model`).

- [ ] **Step 1: Failing tests** (style: `test_pipeline_review.py:23-104`): a run over four drafted lines (keep, rewrite, a guard trip, a model flag) writes the rows, a `rewrote` event with `data["diff"]` and note, a `flagged` event with the note, and `summary["fluency"] == {"selected": 4, "kept": 1, "rewrote": 1, "flagged": 2}`, with the info event "Fluency: 4 lines, 1 kept, 1 rewritten, 2 flagged"; `summary["stage"] == "fluency"`; a stage that selects nothing writes `{"selected": 0}`; the queued event reads "Fluency: N lines, K chunks"; a line edited while its chunk is out is untouched; a failed chunk logs `Fluency failed: ...` in `Job.log` (a re-import error keeps its own text); `save_translation` clears `fluency` flags and keeps a `spot-check` one; a Stop mid-stage returns `cancelled`; an unknown stage no longer falls through to draft (a `fluency` job never calls `select_lines`); `_announce` for fluency prints real context counts.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** explicit `fluency` branches in `_start`, `_chunk` (build context like review), `_save` and `_record_failures` (a `{"review": "Review failed", "fluency": "Fluency failed"}` prefix map), and widen `save_translation`'s flag clearing to both stages. `_save_fluency` reads `job.options.get("fluency_accepted")`, the project's `fluency_guard_standalone_honorifics`, and the glossary targets once per chunk, then loops like `_save_review`. Extract the end-of-stage summary in `_run` into one helper used by review and fluency (counts from `AiResponse` rows of the stage with `id > run.start_ai_id`, so guard trips on accepted lines count as kept).
- [ ] **Step 4: Run the new file plus `test_pipeline_review.py` and `test_pipeline.py`, expect PASS.**
- [ ] **Step 5: Commit** `feat: run the fluency stage through the chunk loop`

### Task 7: Pipeline order, the re-review of rewrites and the polish gate

**Files:** Modify `backend/app/translation/pipeline.py` (`accept_clean` l.982, `_finish_pipeline` l.996, `run_pipeline` l.1070-1241), `backend/app/translation/review.py` (`select_review_lines` second-pass filter); Test `backend/tests/translation/test_pipeline_fluency_order.py`, `backend/tests/translation/test_pipeline_review_order.py`

**Interfaces:**
- Produces:
  ```python
  def run_pipeline(ctx, job_id, runner, *, autofix_runner=None, review_runner=None, fluency_runner: Runner | None = None, chunk_size=CHUNK_SIZE, sleep=time.sleep) -> None
  def accept_clean(db, scope, *, require_reviewed: bool = False, require_polished: bool = False) -> int
  def _finish_pipeline(db, job, outcome, *, require_reviewed: bool = False, require_polished: bool = False) -> None
  def _settle_stage(ctx: ProjectContext, job_id: int, stage_outcome: Outcome, outcome: Outcome) -> tuple[bool, Outcome]
  ```
  `_settle_stage` returns `(True, _)` when a Stop or a halt finished the job (the caller returns), else `(False, outcome)` with `done_with_errors` carried over. It replaces the three repeated cancelled/failed/done_with_errors blocks (review, fluency, re-review); the auto-fix block keeps its own halt handling.

- [ ] **Step 1: Failing tests:** event order is draft, review, fluency, auto-fix, with the second pass last; no fluency runner is today's behavior (copy `test_no_review_runner_equals_today_behavior`, `test_pipeline_review_order.py:142-170`); the second pass runs when only fluency rewrote (no auto-fix repair) and takes just the lines fluency rewrote or auto-fix fixed in this job; with no review runner there is no second pass and no crash; a fluency chunk that failed leaves its line unpolished and `accept_clean(require_polished=True)` skips it, and the end event reads "N lines awaiting polish" with `summary["unpolished"]`; the auto-fix halt path (`_finish_pipeline` at the halt) also withholds the unpolished line; a Stop during fluency ends `cancelled` with nothing accepted; a halt inside fluency ends `failed` with nothing accepted; under `fluency_accepted` a rewritten accepted line goes `drafted`, is re-reviewed (with a review runner) and accepted again at the end, while a guard-tripped accepted line stays `accepted` throughout; a re-draft or Re-translate makes a polished line unpolished again.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** Insert the stage after review, before the auto-fix selection. Widen `select_review_lines`' `repaired_in_job` subquery to `(stage == "autofix" and action == "fixed") or (stage == "fluency" and action == "rewrote")`. The second pass runs when `summary["autofix"]["fixed"] > 0` or `summary["fluency"]["rewrote"] > 0`, reading both keys with `.get`. Pass `require_polished=fluency_runner is not None` at both `_finish_pipeline` call sites (l.1187 and l.1241) and add the awaiting-polish count beside the unreviewed one.
- [ ] **Step 4: Run the new file, `test_pipeline_review_order.py`, `test_pipeline_autofix.py`, `test_pipeline.py`, expect PASS.**
- [ ] **Step 5: Commit** `feat: order the fluency stage, re-review its rewrites and gate acceptance on polish`

### Task 8: API options and the fluency runner

**Files:** Modify `backend/app/api/jobs.py` (`Options` l.45, `_start` l.153-208); Test `backend/tests/api/test_jobs_api.py` (review pattern l.755-890; kwargs assertions at l.738, 822, 851)

**Interfaces:**
- Produces: `Options.fluency_accepted: bool = False`, `Options.fluency_again: bool = False`; `_start` resolves `runner_for(settings, project, "fluency")` only when `stage_runners["fluency"]` is set, passes `fluency_runner=` to `run_pipeline`, and stores `"fluency": fluency_runner is not None` in the job's `options`.

- [ ] **Step 1: Failing tests:** a project with a fluency runner starts `run_pipeline` with `fluency_runner` set and `options["fluency"] is True`; without one, `fluency_runner` is `None` and `options["fluency"] is False`; a set but unknown runner gives 409 `no fluency runner` before a job exists; a bad agy path gives 409; `fluency_accepted` and `fluency_again` are stored in `options`; the non-pipeline `/jobs` route never resolves fluency. Update the three existing kwargs assertions to include `"fluency_runner": None`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** beside the review block, same error handling.
- [ ] **Step 4: Run `tests/api/test_jobs_api.py`, expect PASS.**
- [ ] **Step 5: Commit** `feat: start the fluency stage from the pipeline API`

### Task 9: "Fluency failed" in Needs you

**Files:** Modify `backend/app/needs_reasons.py` (`REASON_GROUPS`), `backend/app/api/lines.py:34` (`_FAILURE_LABELS`), `backend/app/queries.py` (`review_failed_line_ids` l.38, `needs_you_filter` l.58); Test `backend/tests/test_needs_reasons.py` (`expected_keys` l.56-70 and the label list), `backend/tests/api/test_lines_api.py` (pattern `test_review_failed_lines_appear_in_needs_you`, l.621)

**Interfaces:**
- Produces: `("fluency-failed", "Fluency failed")` after `review-failed` in `REASON_GROUPS`; `"Fluency failed"` in `_FAILURE_LABELS`; `fluency_failed_line_ids(db: Session) -> set[int]` (share a prefix helper with `review_failed_line_ids`); a third clause in `needs_you_filter`: `drafted` and in that set and `needs_polish_filter()`.

- [ ] **Step 1: Failing tests:** a `drafted` line whose latest-run chunk failed with `Fluency failed:` is in Needs you under group `fluency-failed` with the error as message, the group chip counts it, and `?reason=fluency-failed` returns it (not "Invalid reply"); once the line is polished it leaves; an `accepted` line with the same failure is not listed; Approve as is accepts it.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run both test files and `tests/test_queries*.py` if present, expect PASS; then the whole backend suite (`cd backend && .venv/bin/python -m pytest`). Known flake: `test_a_crash_ends_a_worker_waiting_out_a_pause`.**
- [ ] **Step 5: Commit** `feat: show failed polish chunks in Needs you`

---

## Self-review (done at writing time)

- Spec coverage: guard (T1), template, seed, setting (T2), needs-polish and `fluency_accepted`/`fluency_again` (T3, T8), English-only request (T4), the keep/rewrite/flag split, QC rule and masked note (T5), stage plumbing, `Fluency failed:` prefix, flag clearing, `summary["fluency"]` (T6), order, re-review, both acceptance sites, extraction (T7), 409 and options (T8), failure reason (T9). The strip, Settings row, checkbox, history labels and the field check are M3b2 (`2026-10-27-m3b2-fluency-run-screen.md`).
- Names used across tasks: `check_rewrite`, `GuardResult`, `needs_polish_filter`, `select_fluency_lines`, `build_fluency_request`, `apply_fluency`, `FluencyOutcome`, `_save_fluency`, `_settle_stage`, `require_polished`, `fluency_runner`, `fluency_failed_line_ids`.
