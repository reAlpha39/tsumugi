# Project Overview, backend (O1a) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Record which runner did what and what it cost, keep two facts the page needs (patch build time, assistant usage past a Clear), and serve the whole Overview page from one read route, `GET /api/projects/{slug}/overview`.

**Architecture:** Jobs gain `summary["runners"]` (stage to runner name and kind) and `summary["figures"]["by_stage"]` (calls, tokens, cost per stage), so figures survive event pruning. Two small modules of pure functions over a `Session` (`app/overview.py`, `app/overview_usage.py`) compute the sections; `app/api/overview.py` only wires the route. Jobs made before this change go into one "Earlier runs" row and are never credited to a runner configured today.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2, SQLite, pytest.

**Spec:** `docs/superpowers/specs/2026-10-31-project-overview-design.md`. The frontend half is `docs/superpowers/plans/2026-10-31-o1b-project-overview-frontend.md`; O1b needs this plan merged first.

**Precondition:** start from `main` after the rename commit (Setup to Reference, Run to Pipeline, Settings in the bottom nav block) is committed. Unrelated X3/X4 extract work is not part of this branch; do not touch it.

## Global Constraints

- **Cost is provider-reported only.** No prices anywhere. A row with no reported cost has `cost: null`; its label is `subscription` when its kind is `agy`, else `not_reported`.
- **No silent cost total.** `totals.cost_complete` is `false` when any row that has tokens has `cost: null`.
- **Old runs keep their numbers.** Totals read `Job.summary["figures"]` (stored) and fall back to the job's events only for a job with no stored figures; trimming events never shrinks a total.
- **Run time** is the sum of `finished_at - started_at` over finished jobs that are not extract jobs (`options.extract`), in seconds; a job with no `finished_at` or `started_at` adds nothing. **Runs** is the count of jobs with `options.pipeline` true.
- **Orphaned lines** are left out of every line count (as `progress.total` leaves them out).
- **A status change is not a translation change.** Only a new `Revision` makes the patch stale.
- Response shape of `GET /api/projects/{slug}/overview` (any session may read it; nothing is written):

```
{
  "progress": {"total", "done", "accepted", "approved", "edited", "triage", "drafted", "untranslated"},   // ints; done = accepted+approved+edited; the six segments add up to total
  "usage": {
    "totals": {"runs": int, "run_seconds": float, "tokens_in": int, "tokens_out": int, "cost": float|null, "cost_complete": bool},
    "rows": [{"id": str, "label": str, "detail": str|null, "kind": "api"|"agy"|null, "stages": [str],
              "calls": int|null, "tokens_in": int, "tokens_out": int, "cost": float|null,
              "cost_label": "subscription"|"not_reported"|null}]   // cost_label null exactly when cost is not null
  },
  "waiting": [{"kind": "triage"|"reference"|"spot_check"|"patch", "count": int|null, "reason": "not_built"|"stale"|null}],
  "last_run": {"id", "status", "created_at", "started_at", "finished_at", "lines": int, "tokens_in": int|null, "tokens_out": int|null} | null,
  "reference": {"characters": int, "auto_named": int, "glossary": int, "style_guide_chars": int},
  "files": [{"id": int, "path": str, "lines": int, "done": int, "triage": int}]   // files with triage > 0 first, then by path
}
```

- Row ids: `runner:<name>:<kind>`, `scan`, `naming`, `assistant`, `earlier`. Labels: the runner name; `Scan`; `Speaker naming`; `Assistant`; `Earlier runs (runner not recorded)`. Row order: runner rows by the first stage they ran (draft, autofix, review, fluency, escalate, fallback), then scan, naming, assistant, earlier; a row with no calls and no tokens is left out.
- `waiting` holds only items that have something waiting, in the order triage, reference, spot_check, patch. `count` is the lines (triage), pending proposals (reference) or lines still to check in the current sample (spot_check); `reason` is set for `patch` only. The patch item shows only when at least one line is translated.
- Every subprocess rule, host-gating rule and the assistant tool allowlist stay as they are: this part adds no tool and no host route, so `tests/core/test_security.py` and `tests/assistant/test_rights.py` are not edited.
- Rules (AGENTS.md): every subagent runs on sonnet; tests first; immutable updates (`job.summary = {**job.summary, ...}`); commit messages `<type>: <description>`; no push; `tools/VNTextPatch/names.xml` changes are never committed.

## Review Focus

1. **The six progress segments must add up to `total`** for a project with orphaned lines, failed untranslated lines that sit in Triage, and drafted lines in Triage. Expected: sum equals total and no line is counted twice. Test in Task 4.
2. **A cost total must not hide an unreported runner.** Mixed OpenRouter (reported) and agy (none) runs: `totals.cost` is the reported sum, `cost_complete` is false, the agy row says `subscription`. Test in Task 5.
3. **A job made before this change** (no `summary["runners"]`, figures without `by_stage`, possibly trimmed) must land in the Earlier row with its stored tokens, and must not be credited to the project's current runner. Test in Task 5.
4. **Clearing the assistant chat must not shrink Usage.** Expected: tokens and cost before and after `DELETE .../assistant` are equal. Test in Task 3 and Task 5.
5. **A stale patch.** A line accepted or sent back by QC after the build does not make the patch stale; a revision created after the build started does, including one created while the build ran. Test in Task 3 and Task 4.

---

### Task 1: Record per-stage usage and the runners of a job

**Files:**
- Modify: `backend/app/translation/events.py` (`stage_figures`, `figures_with_stages`, `runner_record`; `prune_old_runs` uses `figures_with_stages`)
- Modify: `backend/app/translation/pipeline.py` (`_finish_job` near line 1290 uses `figures_with_stages`; `_record_reply` adds `fallback: True` to the event data when `result.fallback` is set)
- Modify: `backend/app/api/jobs.py` (`_start`: `Job(..., summary={"runners": ...})`; `_stats` leaves `by_stage` out of its answer)
- Modify: `backend/app/api/setup.py` (`start_prepare`, `start_name_speakers`: `summary={"runners": ...}`)
- Test: `backend/tests/translation/test_events.py`, `backend/tests/api/test_jobs_api.py`, `backend/tests/api/test_setup_api.py`, `backend/tests/translation/test_pipeline_fallback.py`

**Interfaces:**
- Produces: `stage_figures(db: Session, job_id: int) -> dict[str, dict]`. Key is the reply event's `stage`, except `"fallback"` when `data.fallback` is true and `"names"` when `data.naming` is true. Value is `{"calls": int, "tokens_in": int | None, "tokens_out": int | None, "cost": float | None}`: `calls` counts `reply` events; tokens sum over them; `cost` is the sum of reply costs plus costs of `batch_done` events with `data.counted` true (the rule `event_figures` already uses), `None` when none reports. A stage with no reply and no counted cost is absent.
- Produces: `figures_with_stages(db: Session, job_id: int) -> dict` = `{**event_figures(db, job_id), "by_stage": stage_figures(db, job_id)}`. `event_figures` itself does not change (its tests compare whole dicts).
- Produces: `runner_record(runner: Runner) -> dict` = `{"name": runner.name, "kind": runner.author.split(":", 1)[0]}` (`"api"` or `"agy"`).
- Produces: `Job.summary["runners"]: dict[str, {"name", "kind"}]`. A pipeline job holds one key per runner it has among `draft`, `autofix`, `review`, `fluency`, `escalate`, `fallback`, plus `names` (the draft runner, which names speakers). A direct draft job (`pipeline=False`) holds `draft`. A prepare job holds `prepare`; a name-speakers job holds `names`.

- [ ] **Step 1: Write the failing tests**

```python
def test_stage_figures_group_replies_by_stage_fallback_and_naming(db, make_job):
    # events on one job: two draft replies (100/20, cost 0.01 each), one review reply (50/10, no cost),
    # a draft reply with data {"fallback": True} (7/3), a draft reply with data {"naming": True} (5/2),
    # a batch_done with data {"counted": True, "cost": 0.5} on stage draft
    assert stage_figures(db, j.id) == {
        "draft": {"calls": 2, "tokens_in": 200, "tokens_out": 40, "cost": pytest.approx(0.52)},
        "review": {"calls": 1, "tokens_in": 50, "tokens_out": 10, "cost": None},
        "fallback": {"calls": 1, "tokens_in": 7, "tokens_out": 3, "cost": None},
        "names": {"calls": 1, "tokens_in": 5, "tokens_out": 2, "cost": None},
    }

def test_stage_figures_of_a_job_with_no_replies_is_empty(db, make_job): ...   # == {}
def test_pruning_saves_by_stage_with_the_figures(db, make_job): ...   # prune a job past `keep`; summary["figures"]["by_stage"] kept, "trimmed" True
def test_a_finished_pipeline_run_records_its_runners_and_by_stage(client, project_slug, monkeypatch):
    # FakeRunner via app.api.jobs.runner_for, as test_pipeline_stream_and_stats does
    assert job["summary"]["runners"] == {"draft": {"name": "fake", "kind": "api"}, "names": {"name": "fake", "kind": "api"}}
    assert job["summary"]["figures"]["by_stage"]["draft"]["calls"] >= 1
def test_job_stats_do_not_carry_by_stage(client, project_slug, monkeypatch): ...   # "by_stage" not in job["stats"]
def test_a_fallback_answer_is_recorded_as_fallback(...)   # test_pipeline_fallback.py style: the fallback's reply event has data["fallback"] is True, the stage runner's has no such key
def test_prepare_and_name_jobs_record_their_runner(client, project_slug, monkeypatch): ...   # summary["runners"] == {"prepare": {...}} and {"names": {...}}
```

- [ ] **Step 2: Run them, expect FAIL**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_events.py tests/api/test_jobs_api.py tests/api/test_setup_api.py tests/translation/test_pipeline_fallback.py -q`
Expected: the new tests fail (`stage_figures` not defined, no `runners` key).

- [ ] **Step 3: Implement the three helpers in `events.py` and wire them**

`stage_figures` is one grouped query; build the group key with `sqlalchemy.case` on `JobEvent.data["fallback"].as_boolean()` and `JobEvent.data["naming"].as_boolean()`, then the stage column. `_start` builds `runners` from the runners it already resolved (`runner`, `autofix_runner`, ...), skipping `None`. `_stats` returns `{k: v for k, v in figures.items() if k != "by_stage"}` merged in place of `**figures`.

- [ ] **Step 4: Run the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all pass (2 skipped). A test that compares a whole `job.summary` or `summary["figures"]` gains the new keys: update those expectations only.

- [ ] **Step 5: Commit**

```bash
git add backend/app backend/tests
git commit -m "feat: record each job's runners and per-stage usage"
```

---

### Task 2: Speaker naming and prepare replies carry their usage

**Files:**
- Modify: `backend/app/translation/speakers.py` (`Naming.cost`)
- Modify: `backend/app/translation/events.py` (`record_naming_reply`)
- Modify: `backend/app/translation/pipeline.py` (`_name_speakers`), `backend/app/translation/name_job.py` (`_name`), `backend/app/translation/prepare.py` (`_record_reply_event`)
- Test: `backend/tests/translation/test_speakers.py`, `backend/tests/translation/test_name_job.py`, `backend/tests/translation/test_pipeline.py`, `backend/tests/translation/test_prepare_job.py`

**Interfaces:**
- Consumes: `stage_figures` keys `names` and `prepare` (Task 1).
- Produces: `Naming.cost: float | None = None` (last field, default keeps `Naming(..., 5)` valid), set from `result.cost` in `name_speakers`.
- Produces: `record_naming_reply(db: Session, job_id: int, stage: str, naming: Naming) -> None` in `events.py` (annotate `naming` under `TYPE_CHECKING`): records a `reply` event on `stage` with message `Reply in {latency_ms / 1000:.1f} s: speaker names` and data `{"tokens_in", "tokens_out", "latency_ms", "naming": True}` plus `"cost"` when not `None`. Called once for every `name_speakers` call that returned a `Naming` (also when no name was usable), never for a `RunnerError`.
- Prepare replies: `_record_reply_event` adds `"cost": res.cost` to its data when `res.cost` is not `None`.

- [ ] **Step 1: Write the failing tests**

```python
def test_name_speakers_carries_the_reply_cost(...)      # a runner result with cost 0.002 -> naming.cost == 0.002
def test_naming_in_a_run_records_a_naming_reply(project_ctx):
    # run_pipeline with FakeRunner(names={1: "Girl"}): one reply event with data["naming"] is True and tokens 100/20;
    # stage_figures(...)["names"]["calls"] == 1
def test_a_failed_naming_call_records_no_reply(project_ctx): ...      # RunnerError -> no event with data["naming"]
def test_a_name_job_records_a_names_reply(project_ctx): ...           # stage "names", kind "reply"
def test_a_prepare_reply_carries_cost_when_reported(...): ...         # fake runner result cost 0.01 -> event data["cost"] == 0.01
```

- [ ] **Step 2: Run them, expect FAIL**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_speakers.py tests/translation/test_name_job.py tests/translation/test_pipeline.py tests/translation/test_prepare_job.py -q`

- [ ] **Step 3: Implement**

In `_name_speakers` and `_name`, call `record_naming_reply` right after `name_speakers` returns a `Naming`, in the same transaction as the existing info event. Pipeline-internal naming keeps the job's own stage (`job.stage`), so no new stage reaches the Run screen; the `naming` flag is what separates it.

- [ ] **Step 4: Run the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all pass. Tests that list a naming job's or a run's events in full (`test_job_ends_done_and_logs_named_event_with_figures`, the naming-order tests in `test_pipeline.py`) gain the new reply event: update only those lists.

- [ ] **Step 5: Commit**

```bash
git add backend/app backend/tests
git commit -m "feat: speaker naming and prepare replies carry tokens and cost"
```

---

### Task 3: Patch build time and assistant usage that survives Clear

**Files:**
- Modify: `backend/app/db/models.py` (`Project.patch_built_at`, `Project.assistant_usage`)
- Modify: `backend/app/patching.py` (`build`)
- Modify: `backend/app/api/projects.py` (`_HIDDEN_COLUMNS` gains `assistant_usage`)
- Create: `backend/app/assistant/usage.py`
- Modify: `backend/app/assistant/store.py` (`clear`)
- Test: `backend/tests/api/test_patch_api.py`, create `backend/tests/assistant/test_usage.py`, `backend/tests/api/test_projects_api.py`

**Interfaces:**
- Produces: `Project.patch_built_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)` and `Project.assistant_usage: Mapped[dict | None] = mapped_column(JsonObject, default=None)` (both nullable, so `_add_missing_columns` adds them to an older database). `patch_built_at` is the time the last successful build started.
- Produces: `assistant_usage(db: Session) -> dict` in `app/assistant/usage.py` = `{"calls": int, "tokens_in": int, "tokens_out": int, "cost": float | None, "models": list[str]}`: the archive in `Project.assistant_usage` plus the live `AssistantMessage` rows with `role == "assistant"` and `tokens_in` not null (`calls` counts those rows; `cost` is `None` when neither the archive nor a live row reports one; `models` is the distinct non-null models, sorted).
- Changes: `store.clear(db)` first folds the live rows into `Project.assistant_usage` (same shape, so a second Clear adds up), then deletes. Its return value (rows deleted) is unchanged.

- [ ] **Step 1: Write the failing tests**

```python
def test_build_saves_the_time_the_build_started(client, project_slug, monkeypatch):
    # patch Xp3Pack like test_patch_api.py does; translate a line; POST /patch/build; Project.patch_built_at is set,
    # is not later than "now" and is earlier than the Revision created after the build (create one, compare)
def test_a_failed_build_keeps_the_old_build_time(...): ...             # StaleExport or RuntimeError: patch_built_at unchanged
def test_assistant_usage_adds_live_rows_to_the_archive(db): ...        # 2 rows (100/20 cost .01, 50/10 no cost, models a, b) -> calls 2, tokens 150/30, cost .01, models [a, b]
def test_clear_folds_usage_into_the_project_and_total_is_unchanged(db): ...   # usage before == usage after store.clear(db); a second clear adds up
def test_assistant_usage_with_no_cost_anywhere_is_none(db): ...
def test_project_out_hides_assistant_usage(client, project_slug): ...  # "assistant_usage" not in GET /api/projects/{slug}
```

- [ ] **Step 2: Run them, expect FAIL**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_patch_api.py tests/assistant/test_usage.py tests/api/test_projects_api.py -q`

- [ ] **Step 3: Implement**

In `patching.build`: `started = datetime.now(UTC)` before `collect_exports`; after `adapter.build_patch` returns, open a session and set `patch_built_at = started` (a revision made during the build is then newer than the build and shows as stale). The assistant's `build_patch` tool goes through the same function, so it needs no change. `assistant_usage` needs only plain sums over `AssistantMessage`.

- [ ] **Step 4: Run the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all pass. A test that lists `GET /api/projects/{slug}` keys exactly gains `patch_built_at`: update it.

- [ ] **Step 5: Commit**

```bash
git add backend/app backend/tests
git commit -m "feat: save the patch build time and keep assistant usage past Clear"
```

---

### Task 4: Progress, waiting, last run, reference and files

**Files:**
- Create: `backend/app/overview.py`
- Test: create `backend/tests/test_overview.py`

**Interfaces:**
- Consumes: `needs_you_filter`, `pending_proposal_count`, `latest_pipeline_job` (`app/queries.py`), `current_sample`, `live_items`, `tally` (`app/spot_check.py`), `event_figures` (`app/translation/events.py`), `Project.patch_built_at` (Task 3), `ORPHANED` (`app/importer.py`).
- Produces, all in `app/overview.py`, all returning the shapes in Global Constraints:
  - `progress_segments(db: Session) -> dict[str, int]`: counts over live lines. `triage` = live lines matching `needs_you_filter(db)`; `accepted`, `approved`, `edited` (`status == "reviewed"`) are their statuses; `drafted` = live `drafted` lines not in triage; `untranslated` = live `untranslated` lines not in triage; `done = accepted + approved + edited`; one `select` with `func.count().filter(...)` columns.
  - `waiting(db: Session, patch_file: Path) -> list[dict]`.
  - `last_run(db: Session) -> dict | None`: `lines` is the sum of `summary["files"].values()`; tokens come from `summary["figures"]` when stored, else `event_figures`.
  - `reference(db: Session) -> dict`: `style_guide_chars` is `len(project.style_guide)`.
  - `file_rows(db: Session) -> list[dict]`: one grouped query over `ScriptFile` outer-joined to `Line`; `lines` counts live lines, `done` counts accepted, approved and reviewed, `triage` counts the triage filter; sorted `(triage == 0, path)`.
- Patch item rule in `waiting`: none when no line has a translation; `not_built` when `patch_file` is not a file; else built-at is `Project.patch_built_at`, or the file's mtime (UTC) when that is `None` (a build older than this change); `stale` when the newest `Revision` (read as `select(Revision.created_at).order_by(Revision.id.desc()).limit(1)`, not a table scan) is later than built-at.

- [ ] **Step 1: Write the failing tests** (use the `db`, `project`, `imported_lines`, `make_job` fixtures)

```python
def test_segments_add_up_to_total_with_orphans_triage_and_failures(db, imported_lines):
    # set statuses: accepted, approved, reviewed, a drafted line with a QC error (triage), a drafted clean line,
    # an untranslated line named in the latest job's log (triage), an orphaned line with a translation
    s = progress_segments(db)
    assert s["total"] == 7 - 1                      # the orphan is left out
    assert s["accepted"] + s["approved"] + s["edited"] + s["triage"] + s["drafted"] + s["untranslated"] == s["total"]
    assert s["done"] == s["accepted"] + s["approved"] + s["edited"]
def test_an_empty_project_is_all_zero(db): ...           # no lines: every segment 0, files [], last_run None, waiting []
def test_waiting_lists_only_what_has_something_waiting(db, imported_lines): ...   # triage count, pending proposals, spot-check lines to check
def test_waiting_patch_states(db, imported_lines, tmp_path):
    # no translation -> no patch item; translation, no file -> not_built;
    # file + patch_built_at, no newer revision -> no item; a Revision after built-at -> stale;
    # accepting a line (status only) after the build -> still no item;
    # patch_built_at None with a file older than the newest revision -> stale (mtime fallback)
def test_last_run_is_the_latest_pipeline_job_with_its_tokens(db, make_job): ...   # stored figures win; a live job reads events
def test_reference_counts_characters_auto_named_glossary_and_guide_length(db): ...
def test_file_rows_put_triage_files_first_then_path_order(db): ...
```

- [ ] **Step 2: Run them, expect FAIL**

Run: `cd backend && .venv/bin/python -m pytest tests/test_overview.py -q`
Expected: FAIL, `app.overview` does not exist.

- [ ] **Step 3: Implement the five functions in `backend/app/overview.py`**

Keep the file under 200 lines; no function over 50 lines.

- [ ] **Step 4: Run the new tests, then the whole suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_overview.py -q && .venv/bin/python -m pytest -q`
Expected: PASS, all pass.

- [ ] **Step 5: Commit**

```bash
git add backend/app/overview.py backend/tests/test_overview.py
git commit -m "feat: overview progress, waiting, last run, reference and files"
```

---

### Task 5: Usage, `build_overview` and the route

**Files:**
- Create: `backend/app/overview_usage.py`
- Modify: `backend/app/overview.py` (`build_overview`)
- Create: `backend/app/api/overview.py`
- Modify: `backend/app/main_app.py` (include the router with `Depends(require_session)`, beside the others)
- Test: create `backend/tests/test_overview_usage.py`, `backend/tests/api/test_overview_api.py`

**Interfaces:**
- Consumes: `stage_figures`, `figures_with_stages`, `event_figures` (Task 1), `assistant_usage` (Task 3), the Task 4 functions.
- Produces: `usage(db: Session) -> dict` in `overview_usage.py` (the `usage` object of the response). `build_overview(db: Session, patch_file: Path) -> dict` in `overview.py` (the whole response). Route `GET /api/projects/{slug}/overview` in `api/overview.py`, `patch_file = ctx.dir / "build" / "patch.xp3"`, 404 for an unknown project through `project_ctx`.

Grouping rules `usage` applies (these are the decisions the tests pin):

1. Consider every job except `options.extract`. Per job: `figures` is `summary["figures"]` when stored, else `figures_with_stages(db, job.id)` (a live or unfinished job). `by_stage` is `figures["by_stage"]` when present; else `stage_figures(db, job.id)` when the job is not `summary["trimmed"]`; else `None`.
2. `by_stage` present: each stage becomes a part. Stage `prepare` goes to row `scan`; stage `names` to `naming`; a stage named in `summary["runners"]` (including `fallback`) goes to row `runner:<name>:<kind>` of that record; any other stage goes to `earlier`.
3. `by_stage` is `None` (trimmed before this change): one part with the job's stored totals and `calls: None`, to `scan` or `naming` when the job's options say `prepare` or `name_speakers`, else `earlier`.
4. A row's `calls` is the sum of its parts' calls, `None` when no part knows its calls; `tokens_*` sum with `None` counted as 0; `cost` is the sum of non-null part costs, `None` when none; `stages` is the union of runner stages (empty for the special rows); `kind` is the one kind all the row's records share, else `null`; `detail` is the sorted runner names for `scan` and `naming` (from `summary["runners"]`, else `job.runner["name"]`), the models for `assistant`, else `null`.
5. `assistant` row from `assistant_usage(db)` when its `calls > 0`; `cost_label` and `cost_complete` follow Global Constraints. `totals.tokens_*` and `cost` sum over all rows.

- [ ] **Step 1: Write the failing tests**

```python
def test_usage_groups_stages_by_the_runner_that_ran_them(db, make_job):
    # job with summary runners {"draft": a (api), "review": b (agy), "autofix": a} and by_stage for those three
    # -> rows [runner:a:api (stages draft, autofix), runner:b:agy (stage review)]; tokens add up per row
def test_a_mixed_cost_run_reports_what_it_can_and_says_so(db, make_job):
    # api row cost 0.40, agy row none -> totals.cost == 0.40, cost_complete False, agy row cost_label "subscription"
def test_a_job_from_before_this_change_lands_in_earlier_runs(db, make_job):
    # no summary["runners"], figures {"tokens_in": 900, "tokens_out": 100} with no by_stage, trimmed True
    # -> one row id "earlier", calls None, tokens 900/100, and no runner row, whatever project.stage_runners says
def test_an_untrimmed_old_job_counts_its_calls_from_events(db, make_job): ...   # events present, no by_stage -> earlier row with calls
def test_scan_and_naming_jobs_and_in_run_naming_have_their_own_rows(db, make_job): ...
def test_a_fallback_stage_is_its_own_runner_row(db, make_job): ...
def test_assistant_row_counts_archived_and_live_usage(db): ...          # cleared + live; Review Focus 4
def test_run_time_and_runs(db, make_job): ...   # pipeline jobs counted in runs; extract jobs excluded; a job without finished_at adds no seconds
def test_a_live_job_is_counted_from_its_events(db, make_job): ...       # no stored figures yet
# tests/api/test_overview_api.py
def test_overview_has_the_documented_shape(client, project_slug, monkeypatch): ...    # run a pipeline with FakeRunner first; every key of Global Constraints present
def test_overview_of_a_project_with_no_jobs(client, project_slug): ...                 # usage.rows == [], totals zero, last_run None
def test_overview_is_readable_from_the_lan_and_needs_a_session(lan_client, client, project_slug): ...
def test_overview_of_an_unknown_project_is_404(client): ...
def test_overview_usage_is_unchanged_by_clearing_the_assistant(client, project_slug): ...
```

- [ ] **Step 2: Run them, expect FAIL**

Run: `cd backend && .venv/bin/python -m pytest tests/test_overview_usage.py tests/api/test_overview_api.py -q`

- [ ] **Step 3: Implement `usage`, `build_overview`, the router and its registration**

`overview_usage.py` stays under 200 lines; split a `_Row` accumulator out of `usage` so no function exceeds 50 lines. The route body is one `with ctx.Session() as db:` returning `build_overview(db, ...)`.

- [ ] **Step 4: Run the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all pass (2 skipped), including `tests/core/test_security.py` and `tests/assistant/test_rights.py` unedited.

- [ ] **Step 5: Commit**

```bash
git add backend/app backend/tests
git commit -m "feat: serve the project overview from one read route"
```

---

## After the tasks

- Final whole-branch review (sonnet), then merge O1a before starting O1b. A field check on D.C.5 happens once the frontend exists (O1b Task 4): open `/p/dc5/overview`, compare Progress with Patch's readiness, and check that jobs run before this change read as Earlier runs.
- On merge of both halves: add O1 to `docs/superpowers/plans/2026-10-23-master-plan.md` and to Done in `AGENTS.md` with the test counts; add these limits there: jobs finished before this change are one row with no call count; speaker naming inside a run before this change left no reply event, so its tokens are not counted; extract jobs (including the API agent extract) are not counted; Prompt Studio tries are not counted.
