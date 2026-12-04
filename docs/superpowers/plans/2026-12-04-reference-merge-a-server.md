# Reference merge, Part A (server data) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the server everything the merged Reference page reads:
- style guide versions with History and Restore;
- style additions stored as rule lines and placed under "Project rules" when accepted;
- rejected additions kept for History;
- line filters by character and by Japanese text;
- character line counts without orphans;
- the run step in `job.summary`;
- "Reference" in place of "Scan" in the server's user-facing text.

**Architecture:**
- Two new modules hold the guide logic: `app/style_guide_text.py` (pure text: blocks, labels, line changes, Project rules placement) and `app/style_guide_history.py` (the `style_guide_version` table: record, seed, list, restore).
- Every existing writer of `Project.style_guide` records a version: Accept, Roll back and the project PATCH.
- A new router `app/api/style_guide.py` serves History and Restore.
- The other items are small changes to existing routes and the prepare and audit jobs.
- No frontend change in this part.

**Tech Stack:** Python 3.12+, FastAPI, SQLAlchemy 2 (SQLite, migrations through `open_db`), pytest.

**Spec:** `docs/superpowers/specs/2026-12-04-reference-merge-design.md` (sections "Style guide tab", "Data the design needs", "Calls made without the owner"). Mockup: `docs/superpowers/specs/assets/2026-12-04-reference-merge-mockup-v2.html`.

**The whole merge is five parts.** This plan is Part A. Each later part gets its own plan once the part before it is merged, so it is written against the real routes:
- **B. Page frame and Glossary tab:** header, ⋯ menu, run line, tabs and counts, URL state, the Glossary list and detail, Show more in place, accept animation, unsaved-edit guard, the phone pattern.
- **C. Characters tab:** list, detail, the character form, unnamed tags, the VNDB empty state, the Rejected filter, the Scripts "Name this speaker" link.
- **D. Style guide and Audit tabs:** plain text, Edit, the addition box, the History timeline with Restore and rejected entries; the Audit list and detail.
- **E. Settings and links:** remove the moved Settings sections, add the redirects, change the frontend "Scan" text, update the e2e `PAGES`.

## Global Constraints

- Work in a git worktree on branch `feat/reference-merge-a` (other sessions commit in the main checkout). Set up with `python3 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements-dev.txt`.
- Tests first: each rule gets a failing test, then the code. Run from `backend/` with `.venv/bin/python -m pytest <path> -q`.
- Commit messages: `<type>: <description>` (feat, fix, refactor, test, docs). No Co-Authored-By trailer. Never push.
- No new dependency. Schema changes go through `open_db` (`app/db/session.py`): `create_all` adds the new table, and `_add_missing_columns` adds the new nullable column.
- Owner-facing strings, exactly:
  - "Saved before History", "Written from the base guide", "Project rules";
  - `Added "<rule>"`, `Added N rules to Project rules`, `Rejected "<rule>"`, `Rejected N rules`;
  - "Edited X", "Edited X and Y", "Edited N sections", "Edited the guide", "Removed X", "Reordered sections".
- Who, as History shows it: `owner` → `"you"`, `reference` → `"Reference"`, `assistant` → `"Assistant"`, no source → `None`.
- The style guide limit is `STYLE_GUIDE_CUT` (10,500, `app/translation/prepare_style.py`).
- Code ids stay: `prepare`, `/prepare`, `stage_runners["prepare"]`, the usage key `"scan"`.

## Review Focus

1. **The owner edits the guide after Reference proposes an addition.** Accepting the addition must keep the owner's edit and add the rule under Project rules, not refuse or overwrite. Task 5.
2. **A rejected addition is restored while another addition waits.** The restore must be refused, so the page never holds two waiting boxes. Task 6.
3. **A save that changes only trailing spaces** (an editor adds them) must add no History entry. Task 3.
4. **A client sends `style_guide_source: "reference"`** on the project PATCH. It must be refused, so only Reference's own code can sign a version as Reference. Task 3.
5. **A database from an older build is opened twice.** Its guide is seeded as one version, not two, and a waiting whole-text addition is converted once and still accepts. Tasks 2 and 5.

---

### Task 1: Guide text functions

**Files:**
- Create: `backend/app/style_guide_text.py`
- Test: `backend/tests/test_style_guide_text.py`

**Interfaces:**
- Produces:
  - `PROJECT_RULES = "Project rules"`;
  - `normalized(text: str) -> str`;
  - `blocks(text: str) -> list[str]`;
  - `block_name(block: str) -> str | None`;
  - `change_label(before: str, after: str) -> str`;
  - `line_changes(before: str, after: str) -> tuple[list[str], list[str]]` (removed, added);
  - `with_project_rules(guide: str, rules: Sequence[str]) -> str`.

- [ ] **Step 1: Write the failing tests**

```python
from app.style_guide_text import change_label, line_changes, normalized, with_project_rules

GUIDE = "Context: A comedy.\n\nNarration\n- Present tense.\n\nNames and address\n- Family name first."


def test_an_edited_block_is_named_by_its_first_line():
    after = GUIDE.replace("- Family name first.", "- Family name first.\n- Mio is Mio.")
    assert change_label(GUIDE, after) == "Edited Names and address"


def test_the_context_block_is_named_by_the_text_before_its_colon():
    assert change_label(GUIDE, GUIDE.replace("A comedy.", "A drama.")) == "Edited Context"


def test_two_edited_blocks_are_joined_with_and():
    after = GUIDE.replace("Present tense.", "Past tense.").replace("first.", "last.")
    assert change_label(GUIDE, after) == "Edited Narration and Names and address"


def test_more_than_two_changed_blocks_are_counted():
    after = GUIDE.replace("A comedy.", "A drama.").replace("Present tense.", "Past tense.").replace("first.", "last.")
    assert change_label(GUIDE, after) == "Edited 3 sections"


def test_a_block_that_starts_with_a_rule_has_no_name():
    assert change_label("- One.\n\n- Two.", "- One.\n\n- Two, changed.") == "Edited the guide"


def test_a_first_line_over_40_characters_has_no_name():
    title = "A" * 41
    assert change_label(f"{title}\n- a", f"{title}\n- b") == "Edited the guide"


def test_one_removed_named_block_is_named():
    after = GUIDE.replace("\n\nNarration\n- Present tense.", "")
    assert change_label(GUIDE, after) == "Removed Narration"


def test_the_same_blocks_in_a_new_order_are_reordered():
    a, b, c = GUIDE.split("\n\n")
    assert change_label(GUIDE, "\n\n".join([a, c, b])) == "Reordered sections"


def test_line_changes_lists_removed_then_added_and_skips_blank_lines():
    before = "Narration\n- Present tense.\n\nLength\n- Fit the box."
    after = "Narration\n- Past tense.\n\nLength\n- Fit the box.\n\n"
    assert line_changes(before, after) == (["- Present tense."], ["- Past tense."])


def test_normalized_drops_trailing_spaces_of_each_line_and_of_the_text():
    assert normalized("Narration  \n- Present tense.\t\n\n") == "Narration\n- Present tense."


def test_project_rules_is_added_at_the_end_the_first_time():
    assert with_project_rules(GUIDE, ["- Ria says nya."]) == GUIDE + "\n\nProject rules\n- Ria says nya."


def test_rules_go_to_the_end_of_an_existing_project_rules_block():
    guide = "Context: A.\n\nProject rules\n- One.\n\nLength\n- Fit."
    assert with_project_rules(guide, ["- Two."]) == "Context: A.\n\nProject rules\n- One.\n- Two.\n\nLength\n- Fit."


def test_a_rule_the_guide_already_holds_is_not_added_twice():
    guide = GUIDE + "\n\nProject rules\n- Ria says nya."
    assert with_project_rules(guide, ["- Ria says nya.", "- New."]) == guide + "\n- New."


def test_an_empty_guide_gets_only_the_block():
    assert with_project_rules("", ["- A."]) == "Project rules\n- A."
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/python -m pytest tests/test_style_guide_text.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.style_guide_text'`

- [ ] **Step 3: Implement `app/style_guide_text.py`**

The rules, from the spec and the mockup's `changeLabel`:
- **Blocks:** `blocks` splits at lines holding only whitespace (`re.split(r"\n\s*\n", text)`), strips each block and drops empty ones.
- **Names:** `block_name` takes the block's first line, cut at the first `:`. It returns `None` when that line starts with `- ` or the cut text is longer than 40 characters.
- **Labels:** `change_label` computes `changed` (new blocks not in the old list) and `removed` (old blocks not in the new list), then:
  - only removed: `"Removed X"` for one named block, else `"Edited the guide"`;
  - nothing changed: `"Reordered sections"`;
  - more than 2 changed: `"Edited N sections"`;
  - otherwise `"Edited " + " and ".join(names)` when every changed block has a name, else `"Edited the guide"`.
- **Line changes:** `line_changes` keeps non-blank lines of `before` missing from `after` (removed) and non-blank lines of `after` missing from `before` (added), in text order.
- **Project rules:** `with_project_rules` works on `guide.rstrip()`. It skips any rule whose stripped text equals a stripped line of the guide. It appends the rest to the block whose first line is exactly `PROJECT_RULES`, or adds that block at the end (`"\n\n"` before it unless the guide is empty).

- [ ] **Step 4: Run the tests to see them pass**

Run: `.venv/bin/python -m pytest tests/test_style_guide_text.py -q`
Expected: 14 passed

- [ ] **Step 5: Commit**

```bash
git add backend/app/style_guide_text.py backend/tests/test_style_guide_text.py
git commit -m "feat: style guide text labels, line changes and Project rules placement"
```

---

### Task 2: Style guide versions store

**Files:**
- Modify: `backend/app/db/models.py` (add `StyleGuideVersion` after `Proposal`)
- Create: `backend/app/style_guide_history.py`
- Modify: `backend/app/db/session.py` (call a new `_migrate_style_guide(maker)` after `_migrate_character_names(maker)` in `_open_db`)
- Test: `backend/tests/test_style_guide_history.py`

**Interfaces:**
- Consumes: Task 1 `normalized`, `change_label`, `line_changes`.
- Produces:
  - Model `StyleGuideVersion` (table `style_guide_version`, `sqlite_autoincrement`), with columns `id`, `text: Text`, `event: String` (`seed | edit | addition | base | restore`), `source: String | None` (`owner | reference | assistant`), `restored_from: Integer | None`, `created_at: UTCDateTime` (default `_now`).
  - `record_version(db: Session, text: str, *, event: str, source: str | None, restored_from: int | None = None) -> StyleGuideVersion | None`. It returns `None` and adds nothing when `normalized(text)` equals the newest version's normalized text.
  - `seed_versions(db: Session) -> None`. It adds one `seed` version holding the project's guide when the guide is not blank and no version exists.
  - `restore_version(db: Session, version_id: int) -> StyleGuideVersion | None`. It writes the version's text to `Project.style_guide` and records `event="restore", source="owner", restored_from=version_id`. It raises `LookupError` for an unknown id.
  - `history_items(db: Session) -> list[dict]`, newest first. A version item:
    - fields `{"type": "version", "id", "event", "label", "who", "at", "added", "removed", "current", "restored_from_at"}`;
    - `at` and `restored_from_at` are ISO strings (`datetime.isoformat()`);
    - `current` is True only on the newest version;
    - `restored_from_at` is None unless `event == "restore"`.
  - Labels:
    - `seed` → "Saved before History";
    - `base` → "Written from the base guide";
    - `addition` → `Added "<rule>"` for one added `- ` line, else `Added N rules to Project rules`;
    - `restore` → `""` (the page builds "Restored the <local date> version" from `restored_from_at`);
    - `edit` → `change_label(previous text or "", text)`.
  - Lines: `added`/`removed` are `line_changes(previous or "", text)`, and both are empty for the oldest version.

- [ ] **Step 1: Write the failing tests**

```python
import pytest

from app.db.models import Project, StyleGuideVersion
from app.db.session import close_db, open_db
from app.style_guide_history import history_items, record_version, restore_version, seed_versions


def test_a_version_is_recorded_once_per_real_change(db):
    assert record_version(db, "Narration\n- A.", event="edit", source="owner") is not None
    assert record_version(db, "Narration\n- A.  \n", event="edit", source="owner") is None
    assert db.query(StyleGuideVersion).count() == 1


def test_history_is_newest_first_with_label_who_and_changes(db):
    record_version(db, "Narration\n- A.", event="base", source="reference")
    record_version(db, "Narration\n- B.", event="edit", source="owner")
    items = history_items(db)
    assert [(i["label"], i["who"], i["current"]) for i in items] == [
        ("Edited Narration", "you", True), ("Written from the base guide", "Reference", False)]
    assert (items[0]["removed"], items[0]["added"]) == (["- A."], ["- B."])
    assert (items[1]["removed"], items[1]["added"]) == ([], [])


def test_an_addition_is_labelled_by_its_rule(db):
    record_version(db, "Narration\n- A.", event="base", source="reference")
    record_version(db, "Narration\n- A.\n\nProject rules\n- Ria says nya.", event="addition", source="reference")
    assert history_items(db)[0]["label"] == 'Added "- Ria says nya."'


def test_two_rules_in_one_addition_are_counted(db):
    record_version(db, "Narration\n- A.", event="base", source="reference")
    record_version(db, "Narration\n- A.\n\nProject rules\n- One.\n- Two.", event="addition", source="reference")
    assert history_items(db)[0]["label"] == "Added 2 rules to Project rules"


def test_the_assistant_is_named(db):
    record_version(db, "Narration\n- A.", event="edit", source="assistant")
    assert history_items(db)[0]["who"] == "Assistant"


def test_seed_records_a_guide_saved_before_history_once(db, project):
    project.style_guide = "Narration\n- A."
    seed_versions(db)
    seed_versions(db)
    assert [(i["label"], i["who"], i["event"]) for i in history_items(db)] == [("Saved before History", None, "seed")]


def test_seed_records_nothing_for_an_empty_guide(db):
    seed_versions(db)
    assert history_items(db) == []


def test_restore_writes_the_old_text_as_a_new_current_version(db, project):
    first = record_version(db, "Narration\n- A.", event="base", source="reference")
    project.style_guide = "Narration\n- B."
    record_version(db, project.style_guide, event="edit", source="owner")
    restore_version(db, first.id)
    assert project.style_guide == "Narration\n- A."
    top = history_items(db)[0]
    assert (top["event"], top["who"], top["current"], top["label"]) == ("restore", "you", True, "")
    assert top["restored_from_at"] == first.created_at.isoformat()
    assert db.query(StyleGuideVersion).count() == 3


def test_restore_of_an_unknown_version_raises_lookup_error(db):
    with pytest.raises(LookupError):
        restore_version(db, 999)


def test_open_db_seeds_a_guide_an_older_build_saved(project_ctx):
    with project_ctx.Session() as db:
        db.query(Project).one().style_guide = "Narration\n- A."
        db.commit()
    path = project_ctx.dir / "project.db"
    close_db(path)
    open_db(path)
    close_db(path)
    with open_db(path)() as db:
        assert [i["event"] for i in history_items(db)] == ["seed"]
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/python -m pytest tests/test_style_guide_history.py -q`
Expected: FAIL with `ImportError` (no `StyleGuideVersion`)

- [ ] **Step 3: Add the model, `app/style_guide_history.py` and the open hook**

- **The model:** in `app/db/models.py`, as the Interfaces list says.
- **The module:** ordering is by `StyleGuideVersion.id`; the who mapping is in Global Constraints.
- **The open hook:** `_migrate_style_guide(maker)` in `app/db/session.py` opens a session, calls `seed_versions(db)` and commits. Task 5 adds a second call to it.

- [ ] **Step 4: Run the tests to see them pass**

Run: `.venv/bin/python -m pytest tests/test_style_guide_history.py tests/test_open_db_race.py -q`
Expected: all passed

- [ ] **Step 5: Commit**

```bash
git add backend/app/db/models.py backend/app/db/session.py backend/app/style_guide_history.py backend/tests/test_style_guide_history.py
git commit -m "feat: style guide versions with labels, seed and restore"
```

---

### Task 3: Every guide write records a version

**Files:**
- Modify: `backend/app/api/projects.py`
  - add `style_guide_source: Literal["owner", "assistant"] | None = None` to `ProjectPatch`;
  - in `update`, pop it from `changes` before the `setattr` loop;
  - record a version when `"style_guide"` is in the changes.
- Modify: `backend/app/assistant/tools/setup_names.py` (`_edit_style_guide` passes `style_guide_source="assistant"`)
- Modify: `backend/app/proposals.py` (`_rollback_style_guide` records `event="edit", source="owner"` after writing the guide)
- Test: `backend/tests/api/test_style_guide_writes.py`

**Interfaces:**
- Consumes: Task 2 `record_version`, `history_items`.
- Produces: `PATCH /api/projects/{slug}` accepts `style_guide_source` (`"owner"` default, or `"assistant"`; any other value is 422).

- [ ] **Step 1: Write the failing tests**

```python
from app.assistant.tools import setup_names
from app.db.models import Project, Proposal
from app.proposals import rollback
from app.style_guide_history import history_items


def _history(db_for, slug):
    with db_for(slug) as db:
        return history_items(db)


def test_a_guide_patch_records_a_version_by_you(client, project_slug, db_for):
    client.patch(f"/api/projects/{project_slug}", json={"style_guide": "Narration\n- A."})
    assert [(i["event"], i["who"]) for i in _history(db_for, project_slug)] == [("edit", "you")]


def test_a_patch_that_only_adds_trailing_spaces_records_nothing_more(client, project_slug, db_for):
    url = f"/api/projects/{project_slug}"
    client.patch(url, json={"style_guide": "Narration\n- A."})
    client.patch(url, json={"style_guide": "Narration  \n- A.\n"})
    assert len(_history(db_for, project_slug)) == 1


def test_a_patch_without_the_guide_records_nothing(client, project_slug, db_for):
    client.patch(f"/api/projects/{project_slug}", json={"chars_per_line": 50})
    assert _history(db_for, project_slug) == []


def test_the_source_reference_is_refused(client, project_slug):
    res = client.patch(f"/api/projects/{project_slug}", json={"style_guide": "x", "style_guide_source": "reference"})
    assert res.status_code == 422


def test_the_assistant_edit_is_signed_by_the_assistant(monkeypatch):
    seen = {}
    monkeypatch.setattr(setup_names, "call_route", lambda route, body, ctx: seen.setdefault("body", body))
    setup_names._edit_style_guide(type("Env", (), {"ctx": None})(), {"text": "Narration\n- A."})
    assert seen["body"].style_guide_source == "assistant"


def test_rolling_back_an_accepted_guide_records_a_version_by_you(db, project):
    project.style_guide = "Narration\n- New."
    record_version(db, project.style_guide, event="edit", source="owner")
    prop = Proposal(kind="style_guide", key="style_guide", status="accepted",
                    payload={"text": "Narration\n- New.", "based_on": "Narration\n- Old."})
    db.add(prop)
    db.flush()
    rollback(db, prop)
    top = history_items(db)[0]
    assert (project.style_guide, top["who"], top["removed"], top["added"]) == (
        "Narration\n- Old.", "you", ["- New."], ["- Old."])
```

Add `record_version` to the test's imports from `app.style_guide_history`.

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/python -m pytest tests/api/test_style_guide_writes.py -q`
Expected: FAIL (no versions recorded; `style_guide_source` unknown is ignored, so the 422 test fails too)

- [ ] **Step 3: Implement the three writers**

- **PATCH:** `update` records `record_version(db, project.style_guide, event="edit", source=source or "owner")` after the `setattr` loop. Add `model_config = ConfigDict(extra="forbid")` only if the 422 test still passes without it; `Literal` already refuses `"reference"`.
- **Assistant:** the tool passes `projects.ProjectPatch(style_guide=text, style_guide_source="assistant")`.
- **Rollback:** after `project.style_guide = payload.get("based_on", "")` in `_rollback_style_guide`.

- [ ] **Step 4: Run the tests to see them pass, then the neighbours**

Run: `.venv/bin/python -m pytest tests/api/test_style_guide_writes.py tests/api/test_projects_api.py tests/test_proposals_rollback.py tests/assistant -q`
Expected: all passed

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/projects.py backend/app/assistant/tools/setup_names.py backend/app/proposals.py backend/tests/api/test_style_guide_writes.py
git commit -m "feat: guide saves, rollbacks and assistant edits record a version"
```

---

### Task 4: History and Restore routes

**Files:**
- Create: `backend/app/api/style_guide.py` (`router = APIRouter(prefix="/api/projects/{slug}")`, `project_ctx` from `app.api.projects`)
- Modify: `backend/app/main_app.py` (include the router with `dependencies=[Depends(require_session)]`, beside `setup.router`)
- Test: `backend/tests/api/test_style_guide_api.py`

**Interfaces:**
- Consumes: Task 2 `history_items`, `restore_version`.
- Produces:
  - `GET /api/projects/{slug}/style-guide/history` → `{"items": history_items(db)}`;
  - `POST /api/projects/{slug}/style-guide/versions/{version_id}/restore` → `{"style_guide": <text now>, "items": [...]}`; 404 `"version not found"` for an unknown id.

- [ ] **Step 1: Write the failing tests**

```python
def test_history_lists_the_saves_newest_first(client, project_slug):
    url = f"/api/projects/{project_slug}"
    client.patch(url, json={"style_guide": "Narration\n- A."})
    client.patch(url, json={"style_guide": "Narration\n- B."})
    items = client.get(f"{url}/style-guide/history").json()["items"]
    assert [(i["label"], i["current"]) for i in items] == [("Edited Narration", True), ("Edited Narration", False)]


def test_restore_puts_the_old_text_back_as_the_current_version(client, project_slug):
    url = f"/api/projects/{project_slug}"
    client.patch(url, json={"style_guide": "Narration\n- A."})
    client.patch(url, json={"style_guide": "Narration\n- B."})
    oldest = client.get(f"{url}/style-guide/history").json()["items"][-1]
    res = client.post(f"{url}/style-guide/versions/{oldest['id']}/restore")
    assert res.status_code == 200 and res.json()["style_guide"] == "Narration\n- A."
    assert res.json()["items"][0]["event"] == "restore"
    assert client.get(url).json()["style_guide"] == "Narration\n- A."


def test_restore_of_an_unknown_version_is_404(client, project_slug):
    res = client.post(f"/api/projects/{project_slug}/style-guide/versions/999/restore")
    assert (res.status_code, res.json()["detail"]) == (404, "version not found")
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/python -m pytest tests/api/test_style_guide_api.py -q`
Expected: FAIL with 404 on the history route

- [ ] **Step 3: Implement the router and include it**

Each route opens `ctx.Session()`, calls the history function, commits (restore) and returns the dict. `LookupError` becomes `HTTPException(404, "version not found")`.

- [ ] **Step 4: Run the tests to see them pass, then the assistant rights test**

Run: `.venv/bin/python -m pytest tests/api/test_style_guide_api.py tests/assistant/test_rights.py -q`
Expected: all passed (no tool uses the new routes)

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/style_guide.py backend/app/main_app.py backend/tests/api/test_style_guide_api.py
git commit -m "feat: style guide History and Restore routes"
```

---

### Task 5: Style additions are rule lines placed under Project rules

**Files:**
- Modify: `backend/app/translation/prepare_style.py`
  - `StyleReply` gains `rules: tuple[str, ...] = ()`;
  - for an existing guide, `parse_style_reply` returns `StyleReply(text=None, note=..., rules=<new lines>)`;
  - its limit check uses `len(with_project_rules(current, additions)) > STYLE_GUIDE_CUT`.
- Modify: `backend/app/translation/prepare.py` (`_collect_style_guide`):
  - a reply with rules stores `{"rules": [...], "sample_line_ids": [...]}`;
  - a first guide keeps `{"text", "based_on": "", "sample_line_ids"}`;
  - a reply with neither stores no row.
- Modify: `backend/app/proposals.py` (`_accept_style_guide` handles both shapes and records versions)
- Modify: `backend/app/api/setup.py` (`ProposalEditIn.rules: list[str] | None = None`)
- Modify: `backend/app/style_guide_history.py` (add `migrate_style_proposals(db)`; `_migrate_style_guide` in `session.py` calls it before `seed_versions`)
- Test: `backend/tests/test_style_guide_additions.py`, and update the existing style tests that assert an addition's `text`/`based_on` payload (find them with `grep -rn "based_on" backend/tests`)

**Interfaces:**
- Consumes: Task 1 `with_project_rules`; Task 2 `record_version`.
- Produces:
  - **Proposal payloads:** an addition is `{"rules": list[str], "sample_line_ids": list[int]}` while it waits. After Accept it also holds `"text"` (the guide as written) and `"based_on"` (the guide just before), so `_rollback_style_guide` and `_LiveReader.style_guide` work unchanged. A first guide is unchanged.
  - **Accept edits:** `{"rules": [...]}` on the accept route replaces the rules ("Edit, then add"). Each edited line is stripped, empty lines are dropped, and a line without `- ` gets it; no line left is `ProposalInvalid("the rule must not be empty")`.
  - **Accept refusal:** an accept whose result passes `STYLE_GUIDE_CUT` raises `ProposalConflict("the style guide would pass 10,500 characters")` and writes nothing.
  - **Versions written by Accept:**
    - an addition: `event="addition"`, source `"owner"` when `rules` were edited, else `"reference"`;
    - a first guide (`based_on == ""`): `event="base"`, source `"reference"`, or `"owner"` when `text` was edited;
    - an unconverted old whole-text addition: `event="edit"`, same sources.
  - **Conversion:** `migrate_style_proposals(db: Session) -> None` converts every `style_guide` proposal with status `pending`, `flagged` or `rejected`, no `"rules"`, a non-empty `based_on`, and a `text` that starts with `based_on` whose remaining non-blank lines all start with `- `. Those lines become `rules`; `text` and `based_on` are dropped and the other keys kept. Any other row is left alone.

- [ ] **Step 1: Write the failing tests**

```python
import pytest

from app.db.models import Proposal
from app.db.session import close_db, open_db
from app.proposals import ProposalConflict, ProposalInvalid, accept, rollback
from app.style_guide_history import history_items
from app.translation.prepare_style import STYLE_GUIDE_CUT, parse_style_reply
from app.translation.runners import Reply


def _addition(db, rules=("- Ria says nya.",)):
    prop = Proposal(kind="style_guide", key="style_guide", status="pending", payload={"rules": list(rules)})
    db.add(prop)
    db.flush()
    return prop


def test_an_addition_goes_under_project_rules_of_the_guide_as_it_is_now(db, project):
    project.style_guide = "Narration\n- A."
    prop = _addition(db)
    project.style_guide = "Narration\n- B."  # the owner edited the guide after Reference proposed
    accept(db, prop)
    assert project.style_guide == "Narration\n- B.\n\nProject rules\n- Ria says nya."
    assert prop.payload["based_on"] == "Narration\n- B."
    top = history_items(db)[0]
    assert (top["event"], top["who"], top["label"]) == ("addition", "Reference", 'Added "- Ria says nya."')


def test_edit_then_add_writes_the_owners_rule_by_you(db, project):
    project.style_guide = "Narration\n- A."
    accept(db, _addition(db), {"rules": ["Ria says nya only when excited."]})
    assert project.style_guide.endswith("Project rules\n- Ria says nya only when excited.")
    assert history_items(db)[0]["who"] == "you"


def test_an_empty_edited_rule_is_invalid(db, project):
    with pytest.raises(ProposalInvalid):
        accept(db, _addition(db), {"rules": ["  "]})


def test_an_addition_that_would_pass_the_limit_is_refused_and_changes_nothing(db, project):
    project.style_guide = "x" * (STYLE_GUIDE_CUT - 10)
    prop = _addition(db)
    with pytest.raises(ProposalConflict, match="10,500"):
        accept(db, prop)
    assert (prop.status, len(project.style_guide)) == ("pending", STYLE_GUIDE_CUT - 10)


def test_rolling_back_an_accepted_addition_puts_the_guide_back(db, project):
    project.style_guide = "Narration\n- A."
    prop = _addition(db)
    accept(db, prop)
    rollback(db, prop)
    assert project.style_guide == "Narration\n- A."


def test_a_reply_for_a_saved_guide_returns_its_new_lines_as_rules():
    parsed = parse_style_reply(Reply("- New rule.", "why"), current="Narration\n- A.")
    assert (parsed.text, parsed.rules) == (None, ("- New rule.",))


def test_open_db_converts_a_waiting_whole_text_addition_once(project_ctx):
    with project_ctx.Session() as db:
        db.add(Proposal(kind="style_guide", key="style_guide", status="pending",
                        payload={"text": "G\n\n- New.", "based_on": "G", "sample_line_ids": [3]}))
        db.add(Proposal(kind="style_guide", key="style_guide:9", status="pending",
                        payload={"text": "Other guide", "based_on": "G"}))
        db.commit()
    path = project_ctx.dir / "project.db"
    for _ in range(2):
        close_db(path)
        open_db(path)
    with open_db(path)() as db:
        rows = {p.key: p.payload for p in db.query(Proposal)}
    assert rows == {"style_guide": {"rules": ["- New."], "sample_line_ids": [3]},
                    "style_guide:9": {"text": "Other guide", "based_on": "G"}}
```

Also add one run-level test to `tests/translation/test_prepare_kinds.py`, modelled on its style tests:
- the project's guide is set with `set_style_guide(project_ctx, "Narration\n- A.")`;
- the run uses a style reply of `Reply("- A new rule.", "why", {})`, with `ask_style=True` (without it the helper seeds a style row and no style batch runs);
- the test asserts that the stored pending proposal's payload has `rules == ["- A new rule."]` and no `"text"` key.

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/python -m pytest tests/test_style_guide_additions.py tests/translation/test_prepare_kinds.py -q`
Expected: FAIL (no `rules` on `StyleReply`; accept reads `text`)

- [ ] **Step 3: Implement parse, collect, accept, the edit field and the conversion**

- **Parse:** `parse_style_reply` keeps today's validation of the reply lines (1 or 2 `- ` lines, dropped when the guide holds them).
- **Accept:** `_accept_style_guide` branches on `"rules" in payload`. Only the whole-text branch keeps the `based_on` check.
- **Imports:** `app/proposals.py` imports `STYLE_GUIDE_CUT` from `app.translation.prepare_style`, and `with_project_rules` from `app.style_guide_text`.

- [ ] **Step 4: Run the tests to see them pass, then every style and Reference test**

Run: `.venv/bin/python -m pytest tests/test_style_guide_additions.py tests/translation tests/api/test_setup_api.py tests/test_proposals.py tests/test_proposals_setup.py tests/test_proposals_rollback.py -q`
Expected: all passed

Existing tests that asserted an addition's whole `text` now assert its `rules`. A test that checks `based_on` for a guide written from the base stays as it is. Fix only those assertions; the behaviour they pin for first guides does not change.

- [ ] **Step 5: Commit**

```bash
git add backend/app backend/tests
git commit -m "feat: style additions are rule lines placed under Project rules on accept"
```

---

### Task 6: Rejected additions stay for History

**Files:**
- Modify: `backend/app/db/models.py` (`Proposal.decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)`)
- Modify: `backend/app/proposals.py`
  - `reject` sets `decided_at = datetime.now(UTC)`;
  - `restore` of a `style_guide` proposal raises `ProposalConflict("another style guide addition is waiting")` while another `style_guide` proposal is `pending` or `flagged`.
- Modify: `backend/app/translation/prepare.py` (`_without_stale_guide`):
  - delete only style rows that are neither `accepted` nor a `rejected` row holding `"rules"`;
  - after the delete, re-key the new guide to `f"{STYLE_GUIDE_KEY}:{guide.job_id}"` when any style row remains.
- Modify: `backend/app/style_guide_history.py` (`history_items` adds the rejected additions)
- Test: `backend/tests/test_style_guide_rejected.py`

**Interfaces:**
- Consumes: Task 2 `history_items`; Task 5 payload shape.
- Produces: `history_items` also returns, for each `style_guide` proposal with status `rejected` and `"rules"` in its payload:
  - the item `{"type": "rejected", "proposal_id", "label", "who": "you", "at", "rules"}`;
  - `at` is `decided_at`, or `created_at` when it is null;
  - `label` is `Rejected "<rule>"` for one rule, else `Rejected N rules`;
  - it is merged with the versions by `at`, newest first, and never `current`; on an equal `at` the rejected item comes first and versions keep their id order.
- The page restores one through the existing `POST /proposals/{id}/restore`.

- [ ] **Step 1: Write the failing tests**

```python
import pytest

from app.db.models import Proposal
from app.proposals import ProposalConflict, reject, restore
from app.style_guide_history import history_items, record_version


def _addition(db, key="style_guide", status="pending", rules=("- Ria says nya.",)):
    prop = Proposal(kind="style_guide", key=key, status=status, payload={"rules": list(rules)})
    db.add(prop)
    db.flush()
    return prop


def test_a_rejected_addition_shows_in_history_after_the_version_before_it(db):
    record_version(db, "Narration\n- A.", event="base", source="reference")
    prop = _addition(db)
    reject(db, prop)
    items = history_items(db)
    assert [(i["type"], i["label"]) for i in items] == [
        ("rejected", 'Rejected "- Ria says nya."'), ("version", "Written from the base guide")]
    assert items[0]["proposal_id"] == prop.id and items[1]["current"] is True


def test_two_rejected_rules_are_counted(db):
    reject(db, _addition(db, rules=("- One.", "- Two.")))
    assert history_items(db)[0]["label"] == "Rejected 2 rules"


def test_a_restored_addition_leaves_history(db):
    prop = _addition(db)
    reject(db, prop)
    restore(db, prop)
    assert history_items(db) == []


def test_restoring_while_another_addition_waits_is_refused(db):
    old = _addition(db, key="style_guide:1")
    reject(db, old)
    _addition(db, key="style_guide:2")
    with pytest.raises(ProposalConflict, match="another style guide addition is waiting"):
        restore(db, old)
```

Also add to `tests/translation/test_prepare_kinds.py`:
- **The test:** `test_a_rejected_addition_survives_a_new_one`.
  - Setup: a project with a guide and one rejected addition row (payload with `rules`).
  - Run: a style reply of `Reply("- Another rule.", "why", {})`, with `ask_style=True`.
  - Assert: both rows exist, the old one still `rejected` under its key, the new one `pending` under `style_guide:<job id>`.
- **Unchanged:** the existing `test_an_older_rejected_proposal_is_replaced_by_the_new_accepted_guide` keeps passing; its rejected row is a first guide with no `rules`.

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/python -m pytest tests/test_style_guide_rejected.py tests/translation/test_prepare_kinds.py -q`
Expected: FAIL (no rejected items in History; the old row is deleted)

- [ ] **Step 3: Implement the column, reject, restore, the stale-guide rule and the history items**

`_without_stale_guide` loads the style rows and deletes in Python the ones it does not keep, because "holds rules" is a payload test. Its first check (a pending row restored during the run wins) stays as it is.

- [ ] **Step 4: Run the tests to see them pass, then the Reference suites**

Run: `.venv/bin/python -m pytest tests/test_style_guide_rejected.py tests/test_style_guide_history.py tests/translation tests/api/test_setup_api.py tests/test_proposals.py -q`
Expected: all passed

- [ ] **Step 5: Commit**

```bash
git add backend/app backend/tests
git commit -m "feat: rejected style additions stay in History and restore one at a time"
```

---

### Task 7: Line filters by character and by Japanese text; counts without orphans

**Files:**
- Modify: `backend/app/api/line_scope.py`
  - `scope_query` gains `character_id: int | None = None` (filters `Line.character_id == character_id`);
  - it also gains `source: str | None = None` (filters `Line.source_raw.icontains(source, autoescape=True)` only).
- Modify: `backend/app/api/lines.py` (`window` takes `character_id: int | None = None` and `source: str | None = None` and passes both to `scope_query` on both paths)
- Modify: `backend/app/api/characters.py` (`_line_counts` adds `.filter(Line.status != ORPHANED)`)
- Test: `backend/tests/api/test_line_scope.py`, `backend/tests/api/test_characters_api.py`

**Interfaces:**
- Produces:
  - `GET /api/projects/{slug}/lines?source=<term>&limit=5&offset=N` returns lines whose Japanese holds the term;
  - `GET /api/projects/{slug}/lines?character_id=<id>&limit=5&offset=N` returns the character's lines;
  - both answer `{"total", "items"}` as today, and Show more reads `total`;
  - `GET /characters` `lines` counts only lines that are not orphaned.

- [ ] **Step 1: Write the failing tests**

In `tests/api/test_line_scope.py`:

```python
def test_source_filter_matches_only_the_japanese(client, project_slug, db_for):
    url = f"/api/projects/{project_slug}/lines"
    ids = [item["id"] for item in client.get(url).json()["items"][:3]]
    with db_for(project_slug) as db:
        in_source, in_translation, in_speaker = [db.get(Line, i) for i in ids]
        in_source.source_raw = "「常連さんだ」"
        in_translation.translation = "常連さん"
        in_speaker.speaker_raw = "常連さん"
        db.commit()
    body = client.get(url, params={"source": "常連さん"}).json()
    assert (body["total"], [i["id"] for i in body["items"]]) == (1, [ids[0]])


def test_character_filter_returns_the_characters_lines_and_skips_orphans(client, project_slug, db_for):
    url = f"/api/projects/{project_slug}/lines"
    ids = [item["id"] for item in client.get(url).json()["items"][:3]]
    with db_for(project_slug) as db:
        mio = Character(name_jp="澪")
        db.add(mio)
        db.flush()
        for line_id in ids[:2]:
            db.get(Line, line_id).character_id = mio.id
        db.get(Line, ids[1]).status = "orphaned"
        db.commit()
        mio_id = mio.id
    body = client.get(url, params={"character_id": mio_id}).json()
    assert (body["total"], [i["id"] for i in body["items"]]) == (1, [ids[0]])
```

Foreign keys are on (`PRAGMA foreign_keys=ON`), so the character must exist. Import `Character` and `Line` from `app.db.models`. If the sample game's lines already carry a character, assert on that character's other lines instead of a total of 1. Check this with one `GET /lines?character_id=` before writing the assertion.

In `tests/api/test_characters_api.py`, a test named `test_a_characters_line_count_leaves_out_orphaned_lines`:
- create a character through the API;
- set two lines' `character_id` to it with `db_for`, one of them `status = "orphaned"`;
- assert `GET /characters` reports `lines == 1` for it.

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/python -m pytest tests/api/test_line_scope.py tests/api/test_characters_api.py -q`
Expected: FAIL (unknown query params are ignored, so totals differ; the count is 2)

- [ ] **Step 3: Implement the two filters and the count fix**

- [ ] **Step 4: Run the tests to see them pass, then the lines suites**

Run: `.venv/bin/python -m pytest tests/api/test_line_scope.py tests/api/test_characters_api.py tests/api/test_lines_api.py tests/api/test_line_counts.py -q`
Expected: all passed

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/line_scope.py backend/app/api/lines.py backend/app/api/characters.py backend/tests/api
git commit -m "feat: lines filter by character and by Japanese text; character counts skip orphans"
```

---

### Task 8: Run step in the job summary, and "Reference" in place of "Scan"

**Files:**
- Modify: `backend/app/translation/prepare.py`
  - add `STEP_KINDS = ("naming", "batches", "judge_terms", "judge_styles")`;
  - add `_put_step(job: Job, kind: str, runner: str, count: int | None = None) -> None`, which sets `job.summary = {**job.summary, "step": {"kind": kind, "runner": runner, "count": count}}`;
  - call it in `_name_speakers_first` (kind `naming`, `runner.name`, in the session that records "Naming …", before its commit);
  - call it in `_plan` (kind `batches`, `runner.name`, with the counts);
  - call it in `_judge_all` (kind `judge_styles` when `key == "style_judge"`, else `judge_terms`; `judge.name`; `count=len(ids)`; in the session that resets the tally). Call it only when `ids` is not empty: `_judge_proposals` calls `_judge_all` with no ids to zero the tally, and that must not overwrite the step;
  - the log line "Could not name … The Scan goes on." becomes "… The Reference run goes on.".
- Modify: `backend/app/translation/audit_job.py` (`_plan_audit` calls `_put_step(job, "batches", runner.name)` beside its counts; the audit judge already goes through `_judge_all`)
- Modify: `backend/app/overview_usage.py` (`SPECIAL["prepare"] = ("scan", "Reference")`)
- Modify: `backend/app/assistant/tools/run_control.py` (the `start_prepare` tool title becomes `'Run Reference'`)
- Test: `backend/tests/translation/test_prepare_kinds.py`, `backend/tests/translation/test_prepare_judge.py`, `backend/tests/translation/test_audit_job.py`, plus the existing assertions on the old text (`tests/test_overview_usage.py:97`, and any `grep -rn "Scan goes on\|'Scan'" backend/tests` finds)

**Interfaces:**
- Produces: `job.summary["step"] = {"kind": "naming" | "batches" | "judge_terms" | "judge_styles", "runner": str, "count": int | None}`, read by the page through the existing job output (`GET /proposals` `job.summary`, `GET /audit` `job.summary`). The page builds `Batch N of M` from `chunks_done`/`chunks_total` as today.

- [ ] **Step 1: Write the failing tests**

In `tests/translation/test_prepare_kinds.py`:

```python
def test_a_run_without_a_judge_ends_on_the_batches_step(project_ctx):
    runner = PrepareRunner(by_kind())
    job = run_prepare_job(project_ctx, rows_for(1), runner)
    assert job.summary["step"] == {"kind": "batches", "runner": runner.name, "count": None}
```

In `tests/translation/test_prepare_judge.py`, beside `test_the_judge_accepts_a_proposal` and built the same way:

```python
def test_the_judge_step_names_the_judge_and_its_count(project_ctx):
    judge = judge_of({term(0): {"text": "a setting term", "verdict": "accept"}})
    job = run(project_ctx, translated_rows(0, "The Hyouji story"), scan({term(0): ("Hyouji", "fixed")}), judge)
    assert job.summary["step"] == {"kind": "judge_terms", "runner": "judge", "count": 1}
```

In `tests/translation/test_audit_job.py`, a test named `test_an_audit_run_records_its_batches_step`. Build it like that file's first test that runs `run_audit` with no judge, and assert `job.summary["step"] == {"kind": "batches", "runner": <the runner's name>, "count": None}`.

Update `tests/test_overview_usage.py:97` to expect the label `"Reference"`.

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/python -m pytest tests/translation/test_prepare_kinds.py tests/translation/test_prepare_judge.py tests/translation/test_audit_job.py tests/test_overview_usage.py -q`
Expected: FAIL with `KeyError: 'step'` and the old label

- [ ] **Step 3: Implement `_put_step`, its four calls and the three strings**

- [ ] **Step 4: Run the tests to see them pass, then the whole backend**

Run: `.venv/bin/python -m pytest -n auto -q`
Expected: only the nine known Siglus failures (five extract-job tests that need `siglus-ssu`, and the four `...differently_spelled_record` cases); the known flakes `test_post_routes_honour_after` and `test_a_crash_ends_a_worker_waiting_out_a_pause` pass when rerun alone.

- [ ] **Step 5: Commit**

```bash
git add backend/app backend/tests
git commit -m "feat: Reference runs report their step; Scan reads Reference in server text"
```

---

## After the last task

- A fresh reviewer reads the whole branch against the spec's "Data the design needs" items 1 to 6 and this plan's Review Focus.
- Merge to local `main` (do not push).
- Update `AGENTS.md` "Where the plan stands" with Part A: merged, not deployed, no field check.
  - **Do not deploy Part A alone.** Today's Reference page (`proposalEdit.ts`) reads a waiting style proposal's `payload.text`. A waiting addition now holds `rules` instead, so the old page would show it empty. Deploy Part A together with Part D, which shows additions.
- Then write the Part B plan.
