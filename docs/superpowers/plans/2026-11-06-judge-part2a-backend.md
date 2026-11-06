# The judge, part 2a: backend Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An optional Judge runner rules once per chunk on term questions from Review, Fluency and Escalate (picks the sentence to save and decides whether the glossary entry gains a form), and settles the Scan's glossary proposals, with the Judge Off behaving exactly as part 1.

**Architecture:** A new runner slot `judge` (Off by default, no fallback) travels from `jobs._start` into `run_pipeline` and the `_Run`. In `pipeline._chunk`, after a Review, Fluency or Escalate chunk is answered and before `_save`, the stage replies' `ask` fields become one judge request; the verdicts are applied inside `_save` under the chunk's write lock (entry writes first, then the stage reply is rewritten to the picked sentence or left as the baseline) before the stage's own apply function runs. The judge has its own `judge` prompt template; the stage templates gain a `{{term_rule}}` variable that code fills with the Judge On or Judge Off rule. The Scan judges glossary proposals with a prompt in code, as a last phase of `run_prepare`.

**Tech Stack:** FastAPI, SQLAlchemy, SQLite, pytest.

**Spec:** `docs/superpowers/specs/2026-11-05-reference-pipeline-loop-design.md` (sections "The judge", "Who may ask the judge", "Fixed or flexible", "Settings", "Builder check answers", "Owner's rulings"). Builds on part 1 (merged on `main`): `app/glossary_forms.py`, `GlossaryForm`, `TermNote`, `fluency_guard.check_rewrite(form_groups=)`, `qc_env` with forms.

## Global Constraints

- Branch `feat/glossary-judge` in its own worktree off `main`. Every subagent on sonnet. Do not push or merge.
- Tests first (RED, then GREEN); each new rule or branch gets a passing and a failing test.
- The Judge slot is `stage_runners["judge"]`: Off (empty) by default, **no fallback**; with it Off every behaviour of part 1 is unchanged (existing tests must pass untouched apart from template text).
- "One verdict, no second round": exactly one judge call per chunk that asks; never a retry loop with the judge.
- A line is never held or blocked on the judge: a failed, empty or unparsable judge call saves the baseline, changes no entry and records a note.
- `pick` other than the baseline only together with an entry write `add` or `make_flexible` (Builder check 1); a refused write saves the baseline.
- At most 4 forms per entry (`FORM_CAP`, main form included). A fixed entry that is a known character's name (`name_jp` or alias) never becomes flexible by the judge.
- Entry writes happen inside `_save` after its `chunks_done` UPDATE (SQLite's write lock), so cap and duplicate checks see the entry as it is at that moment.
- A runner must never overwrite a line a human reviewed or approved (`_writable` stays the gate).
- Every subprocess an argument list; prompts to agy inline; check the judge request against `over_budget` / the 30,000-character agy limit like Escalate.
- Old default templates upgrade; a template the owner edited is never changed (keep `*_PRE_JUDGE` constants, as part 1 kept `*_PRE_NOTES`).

## Claude's calls in this plan (not in the spec)

1. **One question per line.** A stage may ask about one entry per line (the first valid `ask`); two terms needing the judge in one line are rare and two picks could name different sentences.
2. **Suggestions and entry flags are `GlossaryForm` rows** with status `suggested` or `flagged` (origin `judge`). `forms_of`, `form_count`, QC and the guard already count only `listed` and `pending`, so neither leaks into the entry's forms.
3. **The verdict rides in `Reply`:** the judge answers per line id `{"text": "<one short reason>", "verdict": {...}}`, so `parse_reply` and both runner kinds need no change.
4. **The Scan's judge runs as a last phase** over every pending glossary proposal (new ones and old ones, Builder check 3), after the batches and before `_finish`. Accepted proposals are never judged again (Settled 1).
5. **The code gate for name readings:** a proposal whose term is a character key is flagged when its English differs (casefold) from that character's non-empty `name_en`; any other proposal the judge edited is flagged when the edited English appears in none of its translated sample lines.

## Review Focus

1. The judge call raises, times out, is blocked or returns garbage: every asking line saves its baseline, no entry changes, one note per line, the run goes on. (Task 4.)
2. Two chunks of different files rule on the same entry: the second sees the first's form; the cap holds; a form already added is not added twice and its pick still saves. (Task 4.)
3. The judge picks an option but the write is refused (cap reached, a character's name asked to become flexible, the entry deleted meanwhile): the baseline is saved and the entry gets a `flagged` row with the reason and the line. (Tasks 1 and 4.)
4. A stage reply with a malformed `ask` (more than 2 options, an option whose form is not in its own text, a Review option that is not a listed form, an unknown entry): the ask is dropped and the line is saved exactly as with the Judge Off. (Task 3.)
5. Judge On with a stage template the owner edited (no `{{term_rule}}`): the stage never asks, nothing breaks, the judge is never called. (Task 5.)

---

### Task 1: Entry writes the judge may make

**Files:**
- Modify: `backend/app/glossary_forms.py`
- Test: `backend/tests/test_glossary_forms.py`

**Interfaces:**
- Consumes: part 1's `GlossaryForm`, `forms_of`, `form_count`, `FORM_CAP`, `KIND_FIXED`, `KIND_FLEXIBLE`; `characters.character_keys(character)`.
- Produces:
  - `ENTRY_ACTIONS = ("add", "make_flexible", "suggest", "none")`.
  - `@dataclass(frozen=True) JudgeWrite(ok: bool, reason: str)` (`reason` empty when ok).
  - `judge_write(db, line: Line, entry_id: int, action: str, form: str, when_note: str, reason: str) -> JudgeWrite`.
  - `entry_hints(db, entry: GlossaryEntry) -> tuple[str, ...]` (the `suggested` texts, oldest first).

- [ ] **Step 1: Write the failing tests** in `test_glossary_forms.py`:
  - `test_judge_add_lists_the_form_with_its_when_note` — flexible entry, `add` "the great me" when "boasting" → `JudgeWrite(True, "")`; a `GlossaryForm(status="listed", origin="judge", when_note="boasting", reason=<reason>, line_id=line.id)`.
  - `test_judge_add_of_a_form_already_there_is_ok_and_writes_nothing` (casefold, listed or pending).
  - `test_judge_make_flexible_switches_a_fixed_entry_and_adds_the_form`.
  - `test_judge_make_flexible_on_a_characters_name_is_refused_and_flagged` — entry source equals a character's `name_jp` (and one for an alias) → `ok False`, reason `"a character's name stays fixed"`, the entry still fixed, one `GlossaryForm(status="flagged", origin="judge", text=form, reason=<that reason>, line_id=line.id)`.
  - `test_judge_add_at_the_cap_is_refused_and_flagged` — main + 3 listed → reason `"entry already has 4 forms"`, a `flagged` row.
  - `test_judge_suggest_stores_a_hint_that_is_not_a_form` — `forms_of` and `form_count` unchanged; `entry_hints` returns it.
  - `test_judge_write_on_a_missing_entry_is_refused` — reason `"entry {id} does not exist"`, no row.
  - `test_add_on_a_fixed_entry_is_refused` — `add` (not `make_flexible`) on a fixed entry → reason `"entry {id} is fixed"`, no flag.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/test_glossary_forms.py -v` — Expected: FAIL (names missing).
- [ ] **Step 3: Implement** `judge_write` and `entry_hints`. Order of checks: entry exists; `none` → ok, nothing written; `suggest` → add a `suggested` row unless the same text (casefold) is already suggested or a form; `add` on a fixed entry refused; `make_flexible` on a character key refused and flagged; form already a form → ok; cap → refused and flagged; then write (`make_flexible` sets `kind="flexible"` first). Empty `form` for add/make_flexible → reason `"the form is empty"`.
- [ ] **Step 4: Run** the same command — Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat: add the glossary writes a judge may make"`

### Task 2: The judge prompt template and its evidence

**Files:**
- Modify: `backend/app/translation/prompt.py` (`VARIABLES`, `_VARIABLE_ORDER`, `STAGE_VARIABLES["judge"]`, `JUDGE_SYSTEM`, `JUDGE_USER`, `DEFAULT_TEMPLATES["judge"]`)
- Modify: `backend/app/db/session.py` (`_seed_template(maker, "judge")` in `_open_db`)
- Create: `backend/app/translation/judge_evidence.py`
- Modify: `backend/app/translation/names.py` (`_glossary_line` shows hints)
- Test: `backend/tests/translation/test_judge_evidence.py`, `backend/tests/translation/test_notes_templates.py`, `backend/tests/translation/test_names.py`

**Interfaces:**
- Consumes: Task 1's `entry_hints`.
- Produces:
  - `VARIABLES` gains `"evidence"`; `STAGE_VARIABLES["judge"] = {"source_lang", "target_lang", "characters", "glossary", "evidence", "history", "preview", "lines"}`.
  - `judge_evidence(db, entries: Sequence[GlossaryEntry], exclude_line_ids: Collection[int]) -> str`.
  - `_glossary_line` appends ` (hint: <a>; <b>)` for an entry with hints, after the forms and before the `[entry N, …]` tag; `fluency._fluency_glossary_block` appends the same English-only hint to a flexible entry's line (hints are never forms: QC and the guard ignore them).

- [ ] **Step 1: Write the failing tests:**
  - `test_judge_default_template_checks` — `check_template("judge", *DEFAULT_TEMPLATES["judge"][1:])` passes; the system text contains `"never write a new sentence"`, `"keep the baseline unless"`, `"weigh the evidence"` and the user text contains `{{evidence}}` and `{{lines}}`.
  - `test_a_new_database_seeds_the_judge_template`.
  - `test_evidence_counts_each_form_and_shows_three_lines_from_different_scenes` — 5 accepted lines using "Atashi-chan-sama" in 2 files and 1 using "the great me" → `"Atashi-chan-sama: 5 accepted lines"`, at most 3 sample lines for it, from different files first; `"the great me: 1 accepted line"`.
  - `test_evidence_leaves_out_the_lines_being_judged` and `test_evidence_on_a_new_term_says_it_is_thin` (`"no accepted lines yet"`).
  - `test_a_flexible_entry_shows_its_hints` (names.py).
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/translation/test_judge_evidence.py tests/translation/test_notes_templates.py tests/translation/test_names.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement.** Evidence per entry: one line `<source> (entry N, <kind>)`, then per form `<form>: N accepted lines`, then up to 3 samples `- #<id> <Japanese> → <English>` (each side cut at 150 characters), one per file before a second from the same file; usage = accepted lines whose plain source contains the term and whose translation contains the form (casefold). The default judge template must say, in plain words: you rule like a judge; pick only among the given sentences and never write a new sentence; keep the baseline unless an option is clearly better for this line; add a form only when its context differs from every existing when-note; the asking stage always prefers its own option, so weigh the evidence, not the asker's confidence; give one short reason; and the reply shape `{"<line id>": {"text": "<one short reason>", "verdict": {"entry": <entry id>, "pick": 0, "action": "add"|"make_flexible"|"suggest"|"none", "when_note": "...", "suggestion": "..."}}}`, where pick 0 is the baseline and 1 or 2 an option, and a pick other than 0 needs `add` or `make_flexible`.
- [ ] **Step 4: Run** the same command — Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat: add the judge prompt template and its evidence"`

### Task 3: Questions, the judge request and verdicts

**Files:**
- Create: `backend/app/translation/judge.py`
- Test: `backend/tests/translation/test_judge.py`

**Interfaces:**
- Consumes: Task 2's template and `judge_evidence`; `prompt.active_template`, `render`; `chunker.build_context`; `names.glossary_block`, `characters_block`; `glossary_forms.forms_of`, `notes_for_lines`.
- Produces:
  - `@dataclass(frozen=True) Option(text: str, form: str, reason: str, make_flexible: bool = False)`.
  - `@dataclass(frozen=True) Ask(line_id: int, entry_id: int, baseline: str, options: tuple[Option, ...])`.
  - `@dataclass(frozen=True) Verdict(line_id: int, entry_id: int, pick: int, action: str, when_note: str, suggestion: str, reason: str)`.
  - `parse_ask(db, line: Line, reply: Reply, *, stage: str, baseline: str) -> Ask | None` — reads `reply.extra["ask"]` = `{"entry": int, "options": [{"text", "form", "reason", "make_flexible"?}]}`.
  - `build_judge_request(db, project: Project, lines: Sequence[Line], asks: Sequence[Ask], config: ParserConfig) -> ChunkRequest` (`line_ids` = the asking lines' ids).
  - `parse_verdict(ask: Ask, reply: Reply | None) -> Verdict` — never raises; anything unusable gives `pick=0, action="none"` and a reason starting `"Judge answer unusable"`.

- [ ] **Step 1: Write the failing tests:**
  - `parse_ask`: a valid Fluency ask (1 option) and a valid one with 2; refused shapes give None: 3 options; an option whose `form` is not in its `text` (casefold); empty `reason`; unknown entry; `make_flexible` on a flexible entry; Review with an option whose form is not a listed form of the entry, and Review with 2 options; an option text equal to the baseline.
  - `build_judge_request`: the user text holds each asking line's Japanese, speaker, baseline, options with letters A/B and reasons, and Draft's notes for that entry and line; `{{evidence}}` covers only the asked entries; the request has `line_ids` of the asking lines only; a chunk asking about 3 lines and 2 entries stays under 30,000 characters with long evidence (cut applied).
  - `parse_verdict`: pick 1 with `add` → kept; pick 1 with `suggest` → pick forced to 0 (Builder check 1); pick 3 when only 2 options → unusable; `None` reply → unusable; action not in `ENTRY_ACTIONS` → unusable; `add` with an empty `when_note` → unusable.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/translation/test_judge.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement.** The judge request renders the `judge` template with `history`/`preview` from `build_context(..., history_lines=3, preview_lines=2)`, the characters block of the asking lines' speakers, the glossary block of the asked entries, and `lines` as a JSON list of `{"id", "speaker", "text", "baseline", "options": [{"letter", "text", "form", "reason", "make_flexible"}], "entry", "draft_notes"}`.
- [ ] **Step 4: Run** the same command — Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat: build judge questions and read its verdicts"`

### Task 4: The judge in the pipeline

**Files:**
- Modify: `backend/app/api/jobs.py` (`_start`: resolve `judge` like `review`, 409 `"no judge runner"`, `options["judge"]`, `summary["runners"]["judge"]`)
- Modify: `backend/app/translation/pipeline.py` (`run_pipeline(..., judge_runner=None)`, `_Run.judge`, `_Run.judge_gate`, `_chunk`, `_save`, `_save_review`, `_save_fluency`, `_save_escalate`)
- Modify: `backend/app/translation/events.py` (`DECISION_KINDS` gains `"judged"`)
- Modify: `backend/app/overview_usage.py` (`STAGE_ORDER` gains `"judge"`), `backend/app/assistant/tools/run_control.py` (`OPTIONAL_STAGES` gains `"judge"`)
- Test: new `backend/tests/translation/test_pipeline_judge.py`; `backend/tests/api/test_jobs_api.py`

**Interfaces:**
- Consumes: Tasks 1–3.
- Produces: `summary["judge"] = {"asked", "picked", "added", "made_flexible", "suggested", "flagged", "baseline", "failed"}`; one `AiResponse(stage="judge", action="picked"|"baseline"|"failed", note=…)` per ask; one `JobEvent(kind="judged")` per chunk that asked; the judge reply recorded as a `reply` event with `stage="judge"` (so usage figures count it).

- [ ] **Step 1: Write the failing tests** in `test_pipeline_judge.py`, with a `FakeJudgeRunner(verdicts: dict[int, dict] | Callable)` that answers `Reply(text=reason, note=None, extra={"verdict": …})`, and `FakeFluencyRunner` actions carrying `ask`:
  - `test_a_picked_option_is_saved_and_its_form_listed` — flexible entry, Fluency rewrite baseline with the main form plus option A "the great me"; judge picks 1 `add` when "boasting" → the line holds option A's text, the form is `listed` with origin `judge`, QC clean, `summary["judge"]["picked"] == 1`, an `AiResponse(stage="judge", action="picked")` whose note holds the reason and both sentences.
  - `test_baseline_when_the_judge_keeps_it` — pick 0 `suggest` → the baseline is saved, a `suggested` row exists.
  - `test_a_failing_judge_saves_the_baseline_and_changes_nothing` — the judge raises `RunnerError` (and, separately, returns no entry for the line) → baseline saved, no form row, `AiResponse(action="failed")`, the run ends `done`.
  - `test_a_refused_write_saves_the_baseline_and_flags_the_entry` — cap reached.
  - `test_two_files_rule_on_the_same_entry` — two files, both pick "the great me" `add` → one form row, both lines hold option A.
  - `test_judge_off_ignores_asks` — no judge runner, a reply with `ask` → exactly part 1's outcome, the judge never called.
  - `test_with_the_judge_on_new_form_is_ignored` — a Fluency reply carrying `new_form` and no `ask` with the judge set → no pending form (the judge path replaces Draft-note backing).
  - `test_review_asks_within_listed_forms` — Review keep with an ask whose option uses a listed form; pick 1 → the line is rewritten to the option; `add` of an already-listed form writes nothing.
  - `test_escalate_asks_for_its_line`.
  - `test_a_human_approved_line_is_never_written_by_a_verdict` (approved between ask and save).
  - In `test_jobs_api.py`: `test_start_resolves_the_judge_runner_or_answers_409` and `test_judge_runner_is_off_when_unset`.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/translation/test_pipeline_judge.py tests/api/test_jobs_api.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement.**
  - `_chunk`: after `_translate`, when `run.judge` is set and `run.stage in ("review", "fluency", "escalate")`, collect `parse_ask` per reply (baseline = the reply's text for a rewrite, the line's current translation for a keep), and if any, call the judge once under `run.judge_gate` (a `Semaphore(judge.max_concurrency)` built once per run) with `_retry_hook(db, job_id, "judge", judge)`; check `over_budget` first (too long → treat as a failed call). Pass the asks and the judge `RunnerResult | Exception` into `_save` (new keyword `judged`).
  - `_save`: after the `chunks_done` UPDATE and `_record_reply`, for each ask: `parse_verdict`; if `pick > 0` call `judge_write`; on `ok` replace that line's stage reply with the option (`text=option.text`, `extra["action"]="rewrite"`, note `"<stage note> Judge: <reason>"`); otherwise keep the baseline reply; `suggest` writes its hint whatever the pick; write the `AiResponse` and count into `summary["judge"]`. Then the stage save runs as today. Fluency and Escalate drop `new_form` from replies while `run.judge` is set.
  - `jobs._start` and `run_pipeline`: thread the runner through every `run_job` the three asking stages use (and the re-review), nowhere else.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/translation tests/api/test_jobs_api.py tests/assistant -n auto -q` — Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat: let review, fluency and escalate ask the judge once per chunk"`

### Task 5: Stage templates ask the judge when it is on

**Files:**
- Modify: `backend/app/translation/prompt.py` (`STAGE_VARIABLES` review/fluency/escalate gain `"term_rule"`; new defaults; old ones kept as `REVIEW_SYSTEM_PRE_JUDGE`/`REVIEW_USER_PRE_JUDGE`, `FLUENCY_*_PRE_JUDGE`, `ESCALATE_*_PRE_JUDGE`)
- Modify: `backend/app/translation/review.py`, `fluency.py`, `escalate.py` (each request builder fills `term_rule`)
- Modify: `backend/app/db/session.py` (`_upgrade_judge_templates(maker)` after `_upgrade_notes_templates`)
- Test: `backend/tests/translation/test_notes_templates.py` (+ `historical_notes_templates.json` frozen with the part 1 defaults before editing), `test_fluency_request.py`, `test_review_request.py` (or the existing review request test file), `test_escalate_request.py`

**Interfaces:**
- Produces: `term_rule_text(stage: str, judge_on: bool) -> str` in `prompt.py`. The request builders take `judge_on: bool = False` (the pipeline passes `bool(run.judge)` through `_build_*_request` partials; Prompt Studio passes the project's slot).

- [ ] **Step 1: Write the failing tests:**
  - `test_term_rule_judge_off_is_part_ones_rule` — Fluency/Escalate Off text is exactly part 1's `new_form` instruction; Review Off text is `""`.
  - `test_term_rule_judge_on_asks` — On text for Fluency/Escalate describes `"ask": {"entry": <id>, "options": [...]}` with up to 2 options and a full sentence each, and says not to send `new_form`; Review On text says to ask which listed form fits, one option, listed forms only.
  - `test_part_one_defaults_upgrade_and_edited_stay` (frozen part 1 texts from the JSON fixture → current defaults; an edited one unchanged; a pre-emphasis part 1 default chains through).
  - `test_an_edited_template_without_term_rule_renders_and_never_asks` — render with `judge_on=True` succeeds and the text has no `"ask"`.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/translation/test_notes_templates.py tests/translation/test_fluency_request.py tests/translation/test_escalate_request.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement.** Move part 1's `new_form` sentences out of the Fluency and Escalate defaults into `term_rule_text(stage, False)` and put `{{term_rule}}` where they were; Review gains `{{term_rule}}` before its reply instruction. Chain the upgrade the way part 1 did (`_add_ruby_emphasis_rule` pre-emphasis map → `*_PRE_NOTES` → `*_PRE_JUDGE` → current).
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -n auto -q` — Expected: PASS apart from the known failures in AGENTS.md.
- [ ] **Step 5: Commit** — `git commit -m "feat: stage templates ask the judge when it is on"`

### Task 6: The judge settles Scan proposals

**Files:**
- Modify: `backend/app/translation/prepare.py` (`run_prepare(..., judge: Runner | None = None)`, `JUDGE_SCAN_SYSTEM`, `_judge_proposals(env, judge)`)
- Modify: `backend/app/api/setup.py` (`start_prepare` resolves `stage_runners["judge"]`, 409 `"no judge runner"`; `NON_DECLINED_STATUSES` gains `"flagged"`; counts and `pending_by_kind` count `flagged` with pending)
- Modify: `backend/app/proposals.py` (`accept`, `reject` and `restore` also take a `flagged` proposal; `flag(db, proposal, reason)`)
- Modify: `backend/app/queries.py` (`pending_proposal_count` counts `flagged`)
- Test: `backend/tests/translation/test_prepare_judge.py`, `backend/tests/test_proposals.py`, `backend/tests/api/test_setup_api.py`

**Interfaces:**
- Produces: proposal status `"flagged"`; `proposal.payload["judged"] = {"verdict", "reason", "runner"}`; Scan job `summary["judge"] = {"asked", "accepted", "edited", "flagged", "failed"}`.

- [ ] **Step 1: Write the failing tests:**
  - `test_the_judge_accepts_a_proposal` — accept → status `accepted`, a `GlossaryEntry` with the proposal's English and kind, the note ends `"(Accepted by the judge: <reason>)"`.
  - `test_the_judge_edits_then_accepts` — edit English and kind; the gate passes because a sample line's translation holds the edited English.
  - `test_an_unbacked_name_reading_is_flagged` — term is a character's `name_jp`, `name_en` "Menoa", judge accepts English "Menowa" → `flagged` with reason `"name reading does not match the character's English name"`; an edited English found in no sample → flagged `"edited English appears in no translated sample"`.
  - `test_the_judge_flags_a_proposal` and `test_a_failed_judge_call_leaves_proposals_pending`.
  - `test_old_pending_proposals_are_judged_and_accepted_ones_never_again`.
  - `test_without_a_judge_nothing_changes`.
  - `test_proposals.py`: a flagged proposal can be accepted, edited, rejected and restored like a pending one; rollback after a judge's accept works (Builder check 4).
  - `test_setup_api.py`: flagged proposals are listed, counted with `flagged` in `counts`, and `start_prepare` answers 409 `"no judge runner"` for an unknown name.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/translation/test_prepare_judge.py tests/test_proposals.py tests/api/test_setup_api.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement.** After `_run_batches` and before `_finish`, when a judge is set and the job was not stopped: pending glossary proposals in batches of 10, one `judge.translate` per batch with `JUDGE_SCAN_SYSTEM` (a code constant beside `SYSTEM`: rule like a judge; accept, edit or flag; keep a character name fixed; reply per number `{"text": "<one short reason>", "verdict": "accept"|"edit"|"flag", "english", "kind", "entry_note"}`); each verdict goes through the gate, then `proposals.accept(db, p, edits)` or `flag`. A failed batch leaves its proposals pending and logs a `warning` event. Store per batch under `shared.lock` like `_store_batch`.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -n auto -q` — Expected: PASS apart from the known failures.
- [ ] **Step 5: Commit** — `git commit -m "feat: let the judge settle glossary proposals from the scan"`
