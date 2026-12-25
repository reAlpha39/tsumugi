# Re-review Check Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** When the pipeline's re-review wants to restore or flag a line Fluency changed, ask the project's Escalate runner, with the whole scene and recalled earlier lines, whether Fluency's line has a material error. Keep Fluency's line when it says keep.

**Architecture:**
- **Module:** a new module, `app/translation/rereview_check.py`, holds the context builders, case selection, request building and reply decision.
- **Hook:** in `pipeline._chunk`, between `_translate` and `_save`, only on the re-review pass. It calls the check runner per line outside the write lock (the `_ask_judge` pattern) and hands the decisions to `_save`. There `_save_review` swaps a re-review restore or flag for a keep when the check said keep.
- **Settings:** a new `PromptTemplate` stage, `rereview_check`, and a project boolean, `check_rereview_restores` (default on).

**Tech Stack:** Python 3.12, SQLAlchemy, FastAPI, pytest; React and TypeScript with vitest.

**Spec:** `docs/superpowers/specs/2026-12-04-rereview-check-design.md`. Evidence: `docs/records/2026-12-04-rereview-cascade-2-{protocol,results}.md`. Reference prototype (tested on the owner's data): `.superpowers/rereview-cascade-2/{build.py,system.txt,user.txt}` (git-ignored; read it, don't import it).

## Global Constraints

- **Runner:** the project's **Escalate** runner (`runner_for(settings, project, "escalate")`). With Escalate Off there are no checks.
- **Option:** `Project.check_rereview_restores`, Boolean, `default=True, server_default=true()`. The UI label is exactly "Check re-review restores".
- **Scope of checks:** only the re-review pass (`run.stage == "review" and run.repairs_only`).
  - Only lines whose re-review reply action is `restore`, `flag` or `rewrite`, where `earlier_text(db, line)` exists, its `changed_by` contains "Fluency" (case-insensitive) and does not contain "auto-fix".
- **One call per line.** No batching, and the re-review note is never sent.
- **Scene and recall:** 15 lines before and 14 after, in the same file, skipping orphaned lines.
  - The recall block holds the top 4 lines from a pool of the 1,500 nearest earlier lines: the same file before the scene window, plus the whole previous `script_file` (by id).
  - The English of the line under review, and of every other line being checked in the chunk, is shown as "(line under review)" or "(English not shown)".
- **Decisions:**
  - `keep`: re-review's reply becomes `keep`, with the note `Re-review check kept Fluency's rewrite: <check note>`.
  - `restore` or `flag`: re-review's reply is applied unchanged.
  - Any failure (RunnerError, blocked, quota failure, no entry, unparseable, Stop): re-review's reply is applied unchanged.
- **Records:**
  - `AiResponse(stage="rereview_check", author=f"check:{runner.name}", action in {"kept","confirmed","failed"})`;
  - `job.summary["rereview_check"] = {"asked", "kept_fluency", "confirmed", "failed"}` (Counter-merged per chunk);
  - Live log events under stage `"rereview_check"`: kind `"settled"` for kept, `"info"` for confirmed, `"fallback"` for failed, each with `line_ids=[id]`.
- **Default template:** the text of screen 2's `system.txt` and `user.txt`, converted to `{{name}}` variables: `characters`, `glossary`, `recall`, `scene`, `lines`.
  - `{{lines}}` holds the line-under-review block. `check_template` requires `{{lines}}` in user text.
- **Commits:** the commit format is `<type>: <description>`. No push.

## Review Focus

1. **A line Fluency rewrote and Auto-fix then changed** (`changed_by` "Fluency, then auto-fix"): never checked. Test in Task 2.
2. **A line in the first lines of the project's first file:** the scene is shorter, there is no previous file, and the recall is "(none)" or uses the same file only. No crash. Test in Task 1.
3. **The check runner answering without the line's id, or raising "blocked by agy's prompt filter":** re-review's restore stands, and one `fallback` event is logged. Test in Task 3.
4. **Stop pressed while the checks wait:** no further check calls, re-review's decisions apply, and the job stops as today. Test in Task 3.
5. **A project with Escalate Off or the option off:** zero check calls, re-review behaves byte-identically, and no `rereview_check` summary key is written. Test in Task 3.

---

### Task 1: Context builders

**Files:**
- Create: `backend/app/translation/rereview_check.py`
- Test: `backend/tests/translation/test_rereview_check_context.py`

**Interfaces:**
- Produces:
  - `SCENE_BEFORE = 15`, `SCENE_AFTER = 14`, `RECALL_TOP = 4`, `RECALL_POOL = 1500`
  - `bigrams(text: str) -> set[str]`: character bigrams of `text`, with `[...]` engine tags and `《...》` readings removed. Both characters are kana, kanji or katakana (`[぀-ヿ㐀-䶿一-鿿々ー]`), and at least one is kanji or katakana (`[゠-ヿ㐀-䶿一-鿿々]`).
  - `scene_block(db: Session, line: Line, hidden: frozenset[int]) -> str`
  - `recall_block(db: Session, line: Line, hidden: frozenset[int]) -> str`

- [ ] **Step 1: Write failing tests** (use `ctx_with_lines` / `make_job_ctx` from `tests/conftest.py`, with two `ScriptFile`s):
  - `test_bigrams_keep_kanji_katakana_pairs_only`:
    - `bigrams("あの噛みついた時か")` contains `"噛み"` and `"時か"`, and no pure-hiragana pair such as `"つい"`.
    - `bigrams("[r]女の手《て》")` contains `"女の"` and no pair crossing a stripped tag.
  - `test_scene_marks_target_and_hides_listed_english`:
    - in a 40-line file, `scene_block` for line 20 has exactly 30 entries;
    - the target entry starts with `">> "` and shows `EN: (line under review)`;
    - a line in `hidden` shows `EN: (English not shown)`;
    - other lines show their translation.
  - `test_scene_at_file_start_is_shorter`: line 2 gives 1 + 1 + 14 entries.
  - `test_recall_in_first_file_has_no_previous_pool`: in the project's first file, `recall_block` uses only that file's earlier lines and does not raise.
  - `test_recall_reaches_previous_file_and_ranks_rare_shared_words`: file 1 has a line `俺は女の手に噛みついた。` and many lines sharing only `時`. The target in file 2 is `あの噛みついた時か。`. `recall_block` lists the `噛み` line, at most 4 lines, in story order.
  - `test_recall_with_no_shared_words_says_none`: returns `"(none)"`.
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/translation/test_rereview_check_context.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement.**
  - The scene entry format (copy from the prototype `build.py` `scene()`): `f"{'>> ' if target else '   '}{speaker + ': ' if speaker else ''}{source_raw}\n      EN: {en}"`, joined with `"\n"`.
  - The recall entry format is the same without the marker.
  - Ranking: `score = sum(log(n / (1 + df[g])) for g in shared)`, where `n = len(pool) + 1` and `df` counts pool lines containing each target bigram. Take the top `RECALL_TOP` with `score > 0`, and sort them by `(file_id, ordinal)`.
- [ ] **Step 4:** Run the same command. Expected: PASS.
- [ ] **Step 5:** Commit: `git commit -m "feat: scene and recall context for the re-review check"`

### Task 2: Template, case selection, request and decision

**Files:**
- Modify: `backend/app/translation/prompt.py`:
  - add `"recall"` and `"scene"` to `VARIABLES` and `_VARIABLE_ORDER` (after `"glossary"`);
  - add `STAGE_VARIABLES["rereview_check"] = frozenset({"characters", "glossary", "recall", "scene", "lines"})`;
  - add `REREVIEW_CHECK_SYSTEM` and `REREVIEW_CHECK_USER`, and the `DEFAULT_TEMPLATES["rereview_check"]` entry (`"Default re-review check"`).
- Modify: `backend/app/db/session.py` `_open_db`: `_seed_template(maker, "rereview_check")`.
- Modify: `backend/app/translation/rereview_check.py`.
- Test: `backend/tests/translation/test_rereview_check_request.py`, `backend/tests/test_prompt.py` (or the existing template seeding test file).

**Interfaces:**
- Consumes: Task 1 builders. From `app.translation.earlier`: `earlier_text(db, line) -> Earlier | None` (`text`, `changed_by`). From `app.translation.review`: `characters_block` and `glossary_block`, used the way `build_review_request` uses them.
- Produces:
  - `CHECK_STAGE = "rereview_check"`
  - `@dataclass(frozen=True) class CheckCase: line_id: int; earlier: str; rewrite: str`
  - `check_cases(db: Session, chunk: list[Line], replies: dict[int, Reply]) -> list[CheckCase]`
  - `build_check_request(db: Session, project: Project, line: Line, case: CheckCase, hidden: frozenset[int], template: TemplateText) -> ChunkRequest`. It returns `review=True, restore=True, line_ids=(line.id,)`.
  - `check_decision(result: RunnerResult | None, line_id: int) -> tuple[str | None, str | None]`. It returns `("keep"|"restore"|"flag", note)`, or `(None, None)` for no or invalid entry.

- [ ] **Step 1: Write failing tests:**
  - `test_default_template_seeded_and_valid`:
    - after `open_db`, the active template for `"rereview_check"` exists;
    - `check_template("rereview_check", system, user)` raises nothing;
    - the system text contains "only when the rewrite has a material meaning error" and "a lost or added hedge, softener, tone or emphasis".
  - `test_cases_only_fluency_changed_restore_flag_rewrite`: replies `{a: restore, b: flag, c: rewrite, d: keep}` on Fluency-changed lines, plus `e: restore` on a line whose `changed_by` is `"Fluency, then auto-fix"`, plus `f: restore` with `changed_by` `"Auto-fix"`. Expected: cases for a, b, c only, with `earlier` and `rewrite` (the line's current translation).
  - `test_request_has_scene_recall_and_line_block_but_no_review_note`:
    - the rendered user text contains `"Earlier English: "` + earlier, `"Fluency rewrite: "` + rewrite, `">> "`, and the recall line;
    - it does not contain the re-review reply's note text;
    - `line_ids == (line.id,)`, `review` and `restore` are True.
  - `test_decision_parses_keep_restore_flag_and_rejects_missing`:
    - keep comes back with its note;
    - `restore` without a note gives `(None, None)` (the parser drops it);
    - a result without the id gives `(None, None)`;
    - `None` gives `(None, None)`.
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/translation/test_rereview_check_request.py tests/test_prompt.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - The template text comes from the prototype `system.txt` and `user.txt`. Replace `{chars}`/`{gloss}`/`{recall}`/`{scene}` with `{{characters}}`/`{{glossary}}`/`{{recall}}`/`{{scene}}`, and the per-line block plus the reply sentence with `{{lines}}`, followed by this generic reply sentence:

    `Reply with only a JSON object mapping the line id to {"action": "keep" | "restore" | "flag", "note": "..."}. For restore and flag, the note names the material error in one sentence.`

  - `{{lines}}` renders:

    `Line under review, id <id>:\nSpeaker: <speaker_raw or "(narration)">\nJapanese: <source_raw>\nEarlier English: <earlier>\nFluency rewrite: <rewrite>`
- [ ] **Step 4:** Run the same command. Expected: PASS. Then run `tests/test_prompt*.py tests/translation/test_prompt*.py` (whichever exist) to confirm `CHIP_VARIABLES` and the existing stages are unaffected.
- [ ] **Step 5:** Commit: `git commit -m "feat: re-review check template, cases and request"`

### Task 3: Pipeline wiring

**Files:**
- Modify: `backend/app/translation/pipeline.py`:
  - `_Run`: add `check: Runner | None = None`, `check_gate: threading.Semaphore | None = None`;
  - `run_pipeline`: pass `check=escalate_runner if project.check_rereview_restores else None` (and the gate) to the re-review `run_job` call only;
  - the `run_job` → `_run` → `_start` kwargs chain, attached in `_start`'s final `replace(run, ...)`;
  - `_chunk`: call `_check_rereview` after `_translate`, and pass the result to `_save`;
  - `_save` → `_save_review`: take the decisions.
- Test: `backend/tests/translation/test_pipeline_rereview_check.py`

**Interfaces:**
- Consumes: Task 2 `check_cases`, `build_check_request`, `check_decision`, `CHECK_STAGE`; `active_template(db, CHECK_STAGE)`; `_with_quota`, as `_judge_call` uses it; `record(db, job_id, stage, kind, message, *, line_ids, decision)` from `app.translation.events`.
- Produces:
  - `_check_rereview(db, run, job, project, chunk, config, results) -> dict[int, tuple[str | None, str | None]]`. The map is line id → (decision, note). It is empty when `run.check is None`, the pass is not re-review, or no case qualifies.
  - `_save_review(..., checks: dict[int, tuple[str | None, str | None]] | None = None)`.

- [ ] **Step 1: Write failing tests**, using `FakeReviewRunner` from `tests/fakes.py` for re-review and a `FakeCheckRunner(FakeReviewRunner)` that answers per line id. Set up a line with a Fluency revision, so `earlier_text` says Fluency, with re-review answering `restore` with a note:
  - `test_check_keep_keeps_fluency_text`: check answers keep.
    - The line's translation is still the Fluency text.
    - An `AiResponse(stage="review", action="kept")` note starts with "Re-review check kept Fluency's rewrite:".
    - An `AiResponse(stage="rereview_check", action="kept")` exists.
    - `job.summary["rereview_check"] == {"asked": 1, "kept_fluency": 1}`.
  - `test_check_restore_confirms_rereview`: check answers restore. The line goes back to the earlier text, and summary has `confirmed: 1`.
  - `test_check_failure_falls_back_to_rereview`: the check runner raises `RunnerError("blocked by agy's prompt filter")`.
    - The line is restored.
    - There is one event with `stage="rereview_check", kind="fallback"`.
    - Summary has `failed: 1`.
  - `test_check_missing_entry_falls_back`: the check answers `{}` for another id. Same as the failure case.
  - `test_no_check_when_option_off_or_no_escalate`: with `project.check_rereview_restores=False`, or `escalate_runner=None`, the check runner gets 0 requests and there is no `"rereview_check"` summary key.
  - `test_first_review_never_checks`: a first Review restore/flag on a drafted line makes 0 check requests.
  - `test_stop_skips_remaining_checks`: the job is set to stopping before the hook. 0 check requests, and re-review's decision applies.
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/translation/test_pipeline_rereview_check.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `_check_rereview` and the hand-off.**
  - Only when `run.check is not None and run.stage == "review" and run.repairs_only`.
  - Build `hidden = frozenset(c.line_id for c in cases)`.
  - Per case: `db.refresh(job)`, then stop or cancel check as `_ask_judge` does; build the request with `active_template(db, CHECK_STAGE)`; call through `_with_quota(db, run, job, run.check, None, request, lambda: run.check.translate(request, _retry_hook(db, run.job_id, CHECK_STAGE, run.check, run.chunk_index)))` inside `with run.check_gate:` (when set); `RunnerError` and quota failure give `(None, None)`; `_record_reply(db, run, result, CHECK_STAGE)`; `record(...)` the decision event; `db.commit()`.
  - In `_save_review`: when `checks[id][0] == "keep"` and the re-review reply action is restore, flag or rewrite, replace the reply with `Reply("", f"Re-review check kept Fluency's rewrite: {note}", {"action": "keep"})`.
  - Add the `rereview_check` AiResponse rows and the Counter-merged summary inside `_save`'s lock (the judge summary pattern at `pipeline.py` ~1331).
- [ ] **Step 4:** Run the new tests, then `cd backend && .venv/bin/python -m pytest tests/translation -k "review or judge or escalate or pipeline" -n auto`. Expected: all pass (existing re-review, judge and escalate tests unchanged).
- [ ] **Step 5:** Commit: `git commit -m "feat: re-review check in the pipeline"`

### Task 4: Project option, API and Settings checkbox

**Files:**
- Modify: `backend/app/db/models.py` (`Project.check_rereview_restores: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())`); `backend/app/api/projects.py` (`ProjectPatch.check_rereview_restores: bool | None = None`).
- Modify: `frontend/src/types.ts` (`Project`, `ProjectPatch`); `frontend/src/components/settings/PipelineStages.tsx` (a checkbox in the Re-review `StageRow`, labelled "Check re-review restores", with the description "Uses the Escalate runner to keep Fluency's line unless it has a material error."); `frontend/src/pages/settings/PipelinePage.tsx` (pass the prop); `frontend/src/test/factories.ts`.
- Test: `backend/tests/api/test_projects.py` (or the existing projects API test file); `frontend/src/components/settings/PipelineStages.test.tsx`.

**Interfaces:**
- Consumes: Task 3 reads `project.check_rereview_restores`.
- Produces: the API field `check_rereview_restores` on the project GET/PATCH.

- [ ] **Step 1: Write failing tests:**
  - backend `test_patch_check_rereview_restores_round_trips`: the default is `true` in GET; after PATCH `false`, GET shows `false`.
  - frontend `"re-review check checkbox saves the option"`: render `PipelineStages` with `checkRereviewRestores={true}`, untick "Check re-review restores", and expect `updateProject` to be called with `{ check_rereview_restores: false }`. The checkbox is disabled, with the hint "Set an Escalate runner to use this.", when there is no Escalate runner.
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/api -k check_rereview -v` and `cd frontend && npx vitest run src/components/settings/PipelineStages.test.tsx`. Expected: FAIL.
- [ ] **Step 3:** Implement, following `fluency_guard_standalone_honorifics` (`chooseHonorifics` pattern at `PipelineStages.tsx` ~148).
- [ ] **Step 4:** Run the same commands, then `cd frontend && npm run build && npm run lint`. Expected: pass, with lint showing only the three existing warnings.
- [ ] **Step 5:** Commit: `git commit -m "feat: project option to check re-review restores"`

### Task 5: Prompt Studio tab

**Files:**
- Modify: `backend/app/translation/studio.py` (`STUDIO_STAGES` gets `"rereview_check"`; a `build_studio_request` builder for it; `random_line_ids` keeps lines whose `earlier_text` exists with Fluency in `changed_by`).
- Modify: `frontend/src/types.ts` (`PromptStage`, `PROMPT_STAGES` after `'escalate'`, and `STAGE_LABELS.rereview_check = 'Re-review check'`).
- Test: `backend/tests/api/test_prompts.py` (or the existing Prompt Studio API tests); `frontend/src/pages/settings/PromptsPage.test.tsx` (if present).

**Interfaces:**
- Consumes: Task 2 `build_check_request`, `CheckCase`. The studio case is `CheckCase(line.id, earlier.text, line.translation)`, with `hidden = frozenset({line.id})`.
- Produces: `GET /api/projects/{slug}/prompts` includes `rereview_check`; `POST /prompts/rereview_check/render` returns the rendered system and user text for a chosen line.

- [ ] **Step 1: Write failing tests:**
  - backend `test_studio_lists_and_renders_rereview_check`: GET includes the stage with chip variables `characters, glossary, recall, scene, lines`. Render on a Fluency-changed line contains `"Fluency rewrite: "`. Render on a line with no earlier text returns 422 with a message naming the need for a Fluency-changed line.
  - frontend: the "Re-review check" tab renders.
- [ ] **Step 2:** Run the backend and frontend commands. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the commands, then `cd frontend && npm run build`. Expected: PASS.
- [ ] **Step 5:** Commit: `git commit -m "feat: re-review check tab in Prompt Studio"`

### Task 6: Docs and the full suite

**Files:**
- Modify: `docs/known-limits.md`, which gets a "Re-review check" section with the four limits from the spec's "Known limits".
- Modify: `AGENTS.md`: a status entry for the part ("built, field check outstanding").

- [ ] **Step 1:** Write the docs.
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest -n auto` and `cd frontend && npm test && npm run build && npm run lint`. Expected: the backend shows only the known Siglus failures and documented flakes; the frontend passes, with lint showing the three existing warnings. Record the counts in AGENTS.md.
- [ ] **Step 3:** Commit: `git commit -m "docs: re-review check status and limits"`

## Field check (after merge, owner's Windows box)

Per the spec's "Field check":
1. Pipeline on one dracuriot or dc5fl file that has Fluency rewrites.
2. The log shows the checks, and the summary counts add up.
3. Each line the check kept is read against its Japanese (no material error).
4. A confirmed restore carries both notes.
5. The Prompt Studio tab in Light and Dark at 896 and 1440 px.
6. Codex `gpt-6-luna` checks every line the check kept on that run: two assessors plus adjudication, the whole 30-line scene and the material-only rule. Any confirmed material error stops rollout.
