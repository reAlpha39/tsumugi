# Scripts redesign, part A: server data — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Give the redesigned Scripts page the data it needs: per-scene progress, one counts request for chips and search matches, an Agent changes filter, each line's English speaker name and last change, and a preview for text being typed.

**Architecture:** All changes are in `backend/app/api/lines.py` (routes and `line_outs`) plus one small query helper module. The window's filter building is pulled into one function shared by `/lines` and the new `/lines/counts`, so the two can never disagree about what a scope holds. The English speaker name comes from `app.patching.speaker_names`, the export's own rule.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest.

**Spec:** `docs/superpowers/specs/2026-11-16-scripts-redesign-design.md` (section "Data the page needs from the server").

**Status (2026-11-16):** implemented and reviewed on `feat/scripts-redesign`, not merged, pushed or deployed. Verification: `docs/records/2026-11-16-scripts-redesign-a-verification.md`. Plans B and C await the owner's go-ahead.

## Global Constraints

- Search stays a case-insensitive substring match on speaker, source and translation, with `#id` as an id lookup (`HASH_ID`); no change to `window`'s existing behaviour or its tests.
- Orphaned lines stay out of every scope unless `status=orphaned` is asked for (as `window` does today).
- Agent change: a line whose latest `Revision.stage` is one of `review`, `fluency`, `escalate`, `autofix`.
- The English speaker name is `speaker_names(db).get(speaker_raw.strip())` from `app/patching.py`, never a second rule.
- Tests first (RED, GREEN, refactor); each new rule gets a passing and a failing case. Commit messages `<type>: <description>`.
- Run backend tests from `backend/` with `.venv/bin/python -m pytest`.

## Review Focus

- A line with no revisions at all (untranslated, never drafted): `last_stage` is `null` and it is not an agent change.
- A file whose every line is orphaned: it still appears in `/files` with zeros, not missing.
- A search whose text is `#<id>` of an orphaned line: counts and window agree (both empty unless `status=orphaned`).
- A speaker tag with surrounding spaces (`" 愛佳 "`): resolves to the same English name as `"愛佳"`.
- A glossary entry for the same Japanese name as a character: the glossary's English wins, exactly as in the export.

---

### Task 1: Shared scope query and the Agent changes filter

**Files:**
- Create: `backend/app/api/line_scope.py`
- Modify: `backend/app/api/lines.py` (`window`, lines 185-233)
- Test: `backend/tests/api/test_line_scope.py`

**Interfaces:**
- Produces: `AGENT_STAGES: frozenset[str] = frozenset({"review", "fluency", "escalate", "autofix"})`
- Produces: `latest_stage_subquery(db: Session)` → a subquery with columns `line_id`, `stage` (the stage of each line's highest `Revision.id`)
- Produces: `scope_query(db: Session, *, file_id: int | None = None, speaker: str | None = None, status: str | None = None, qc: str | None = None, q: str | None = None, agent: bool = False)` → a `Query[Line]` joined to `ScriptFile`, applying exactly `window`'s current filters (orphan rule, file, speaker, status, qc, `#id`/text search) plus `agent`.
- `window` gains a query parameter `agent: bool = False` and builds its non-Triage query with `scope_query`. The `needs_you`/`reason` branch stays in `window`.

- [x] **Step 1: Write the failing tests**

```python
def test_agent_filter_keeps_lines_whose_latest_revision_is_an_agent_stage(client, project_slug, db_for):
    # lines[0]: draft then fluency -> agent; lines[1]: fluency then human -> not; lines[2]: no revision -> not
    ...
    body = client.get(f"/api/projects/{project_slug}/lines", params={"agent": "true"}).json()
    assert [item["id"] for item in body["items"]] == [ids[0]]

def test_agent_filter_combines_with_file_and_status(client, project_slug, db_for):
    ...
    assert client.get(url, params={"agent": "true", "status": "accepted"}).json()["total"] == 1

def test_scope_query_matches_window_for_every_existing_filter(client, project_slug, db_for):
    # for each of {}, {"q": "聖杯"}, {"speaker": "リン"}, {"status": "orphaned"}, {"q": "#<id>"}:
    # ids from scope_query equal ids from GET /lines
```

Seed revisions with `Revision(line_id=..., stage=..., author="t", text="x")`, increasing ids give the order.

- [x] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_line_scope.py -v`
Expected: FAIL (`agent` ignored; `app.api.line_scope` missing).

- [x] **Step 3: Implement `line_scope.py` and switch `window` to it**

Move the filter block from `window` verbatim into `scope_query`; `agent=True` adds a join to `latest_stage_subquery` with `stage.in_(AGENT_STAGES)`. `window` keeps its ordering, paging and `needs_you` branch.

- [x] **Step 4: Run the new tests and the whole lines API file**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_line_scope.py tests/api/test_lines_api.py -v`
Expected: all PASS (the existing window tests prove nothing moved).

- [x] **Step 5: Commit**

```bash
git add backend/app/api/line_scope.py backend/app/api/lines.py backend/tests/api/test_line_scope.py
git commit -m "feat: Agent changes filter on the lines window, through one shared scope query"
```

### Task 2: Per-scene progress on `/files`

**Files:**
- Modify: `backend/app/api/lines.py` (`files`, lines 172-182)
- Test: `backend/tests/api/test_lines_api.py` (adjust `test_window_and_filters`'s `/files` assertion) and `backend/tests/api/test_files_progress.py`

**Interfaces:**
- Produces: each `/files` item becomes `{"id": int, "relative_path": str, "lines": int, "by_status": {status: int}, "triage": int}`. `lines` keeps today's meaning (live lines, orphans excluded). `by_status` counts live lines per status and omits statuses with 0. `triage` counts the file's lines matching `needs_you_filter(db)` (orphans included, as Triage does).

- [x] **Step 1: Write the failing tests**

```python
def test_files_report_status_counts_and_triage_per_file(client, project_slug, db_for):
    # set 3 lines accepted, 2 drafted, 2 untranslated in first.ks; flag one drafted line so it is in Triage
    item = client.get(f"/api/projects/{project_slug}/files").json()[0]
    assert item["lines"] == 7
    assert item["by_status"] == {"accepted": 3, "drafted": 2, "untranslated": 2}
    assert item["triage"] == 1

def test_a_file_whose_lines_are_all_orphaned_is_listed_with_zeros(client, project_slug, db_for):
    item = ...  # second file, its one line status ORPHANED
    assert item["lines"] == 0 and item["by_status"] == {} and item["triage"] == 1
```

- [x] **Step 2: Run to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_files_progress.py -v`
Expected: FAIL with `KeyError: 'by_status'`.

- [x] **Step 3: Implement**

Two grouped queries (live lines by `file_id, status`; Triage lines by `file_id` through `needs_you_filter(db)`), merged onto the existing file list. Update the exact-equality assertion in `test_window_and_filters` to the new shape.

- [x] **Step 4: Run the lines API tests**

Run: `cd backend && .venv/bin/python -m pytest tests/api -k "files or window" -v`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add backend/app/api/lines.py backend/tests/api/test_files_progress.py backend/tests/api/test_lines_api.py
git commit -m "feat: per-scene status and Triage counts on /files"
```

### Task 3: `GET /lines/counts`

**Files:**
- Modify: `backend/app/api/lines.py` (new route next to `needs_you_counts`)
- Test: `backend/tests/api/test_line_counts.py`

**Interfaces:**
- Consumes: `scope_query`, `latest_stage_subquery`, `AGENT_STAGES` (Task 1).
- Produces: `GET /api/projects/{slug}/lines/counts?file_id=&q=` → `{"total": int, "status": {status: int}, "qc": {"clean"|"warning"|"error": int}, "agent": int, "files": {str(file_id): int}}`. The scope is `file_id` and `q` only (counts are taken before chip filtering). `status` includes `orphaned` (counted over the scope with `status=orphaned`), so the page can show the Orphaned chip only when it is non-zero; `total`, `qc` and `agent` count live lines only. `files` is filled only when `q` is given (matches per file, live lines); otherwise `{}`. Declare the route before `/lines/{line_id}/detail` style routes are irrelevant here, but it must not collide with `/lines/{line_id}`: register it above any `/lines/{line_id}` GET.

- [x] **Step 1: Write the failing tests**

```python
def test_counts_for_one_file(client, project_slug, db_for):
    body = client.get(url, params={"file_id": fid}).json()
    assert body["total"] == 7 and body["status"] == {...} and body["qc"] == {...} and body["files"] == {}

def test_counts_for_a_search_report_matches_per_file(client, project_slug, db_for):
    body = client.get(url, params={"q": "別の行"}).json()
    assert body["total"] == 1 and body["files"] == {str(second_file_id): 1}

def test_counts_include_orphaned_only_in_status(client, project_slug, db_for):
    assert body["status"]["orphaned"] == 1 and body["total"] == 6

def test_counts_agent_matches_the_agent_filter(client, project_slug, db_for):
    assert counts["agent"] == client.get(lines_url, params={"agent": "true", "file_id": fid}).json()["total"]

def test_counts_for_a_hash_id_of_an_orphan_are_empty(client, project_slug, db_for):
    assert body["total"] == 0 and body["files"] == {}
```

- [x] **Step 2: Run to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_line_counts.py -v`
Expected: FAIL (404 or 422).

- [x] **Step 3: Implement `line_counts(file_id: int | None = None, q: str | None = None, ctx=...) -> dict`**

Grouped counts over `scope_query(db, file_id=file_id, q=q)`; orphaned via `scope_query(..., status=ORPHANED).count()`.

- [x] **Step 4: Run**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_line_counts.py tests/api/test_line_scope.py -v`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add backend/app/api/lines.py backend/tests/api/test_line_counts.py
git commit -m "feat: one counts request for the Scripts chips and search matches"
```

### Task 4: English speaker name and last change on every line

**Files:**
- Modify: `backend/app/api/lines.py` (`line_outs`, lines 111-142)
- Test: `backend/tests/api/test_line_outs_speaker.py`

**Interfaces:**
- Consumes: `app.patching.speaker_names(db) -> dict[str, str]`; `latest_stage_subquery` (Task 1).
- Produces: two new keys on every `LineOut`: `"speaker_en": str | None` (`speaker_names(db).get(line.speaker_raw.strip())`, `None` for no speaker or no English) and `"last_stage": str | None` (stage of the line's latest revision, `None` without one). One `speaker_names` call and one revision query per `line_outs` call, not per line.

- [x] **Step 1: Write the failing tests**

```python
def test_speaker_en_uses_the_exports_rule(client, project_slug, db_for):
    # Character(name_jp="セイバー", speaker_en="Saber"); a line with speaker_raw " セイバー "
    assert item["speaker_en"] == "Saber"

def test_a_glossary_entry_wins_over_the_character_as_in_the_export(client, project_slug, db_for):
    assert item["speaker_en"] == "<glossary target>"

def test_a_speaker_without_english_has_no_speaker_en(client, project_slug):
    assert item["speaker_en"] is None

def test_last_stage_is_the_latest_revisions_stage(client, project_slug, db_for):
    assert item["last_stage"] == "fluency"

def test_a_line_without_revisions_has_no_last_stage(client, project_slug):
    assert item["last_stage"] is None
```

Read items through `GET /lines?file_id=` so the window, detail and Triage all get the keys through `line_outs`.

- [x] **Step 2: Run to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_line_outs_speaker.py -v`
Expected: FAIL with `KeyError: 'speaker_en'`.

- [x] **Step 3: Implement**

If importing `app.patching` into `app.api.lines` creates a cycle, move `speaker_names` (unchanged) into `app/characters.py` and re-export it from `app.patching`.

- [x] **Step 4: Run the lines API suite and the patching tests**

Run: `cd backend && .venv/bin/python -m pytest tests/api tests/test_patching.py -q`
Expected: PASS (the four known `...differently_spelled_record` macOS failures elsewhere are unrelated).

- [x] **Step 5: Commit**

```bash
git add backend/app/api/lines.py backend/tests/api/test_line_outs_speaker.py
git commit -m "feat: English speaker name and last change on every line"
```

### Task 5: Preview for text being typed

**Files:**
- Modify: `backend/app/api/lines.py` (new route beside `edit`)
- Test: `backend/tests/api/test_line_preview.py`

**Interfaces:**
- Produces: `POST /api/projects/{slug}/lines/{line_id}/preview` with body `{"translation": str}` (the masked view the owner types, as `PATCH /lines/{id}` takes) → the same dict `_preview` returns (`lines`, `fits`, `chars_per_line`, `lines_per_box`). It unmasks with the line's mask exactly as `edit_line_text` does, writes nothing, and answers 409 with `REIMPORT_DETAIL` when the source no longer parses. This keeps one wrap rule (`app.wrap.wrap_lines`, which counts tags as zero width) for the line card's live game window.

- [x] **Step 1: Write the failing tests**

```python
def test_preview_wraps_typed_text_without_saving(client, project_slug, db_for):
    # box 46 x 3 from the fixture project
    body = client.post(f"{url}/{line_id}/preview", json={"translation": "word " * 40}).json()
    assert body["fits"] is False and len(body["lines"]) > 3
    # the line's translation and revisions are unchanged

def test_preview_keeps_tags_out_of_the_width(client, project_slug, db_for):
    # a translation holding the line's [[T0]] token wraps like the same text without it

def test_preview_of_an_unparseable_source_is_409(client, project_slug, db_for):
    assert client.post(...).status_code == 409
```

- [x] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/api/test_line_preview.py -v` — Expected: FAIL (404/405).
- [x] **Step 3: Implement `preview_line(line_id: int, body: LineEdit, ctx=...) -> dict`** with `_masked`, `unmask`, `_preview`; read-only session.
- [x] **Step 4: Run** — Expected: PASS.
- [x] **Step 5: Commit** `git commit -m "feat: preview route for a translation being typed"`

### Task 6: Full backend run

- [x] **Step 1:** Run `cd backend && .venv/bin/python -m pytest -n auto -q`. Expected: only the failures already listed in AGENTS.md under "Last test counts" (the Siglus and `...differently_spelled_record` cases); no new failure. Record the counts for the branch summary.
