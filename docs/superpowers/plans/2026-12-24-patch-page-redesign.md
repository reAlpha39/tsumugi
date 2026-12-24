# Patch Page Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Patch page shows whether the patch is built, out of date and installed, in two cards, with one filled button for the next step and a clear box when an action fails.

**Architecture:** The server works out the state: Build saves a digest of what it exports in the build record, `app/patch_state.py` compares it, and `GET /patch/readiness` gains `ships`, `build` and `install`. Overview's patch item uses the same state function. The page keeps the actions in `PatchPage.tsx` and moves the cards, the error box and two pure helpers into `components/patch/`.

**Tech Stack:** FastAPI, SQLAlchemy, SQLite, pytest; React, React Router, Tailwind, Lucide, Vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-24-patch-page-redesign-design.md`, with the approved mockup in `docs/superpowers/specs/assets/2026-12-24-patch-page-mock.html`.

## Global Constraints

- Work only in this worktree, on `feat/patch-page`. Commit there; never push, merge or touch the main checkout.
- `open_db` must never be run on a real project from a script. Tests use their own temporary folders.
- No migration tool: a new nullable model column is added by `open_db`.
- UI: IBM Plex Sans only, no monospace, gradients, shadows, emoji or all-caps. No explanatory captions beyond the texts named here. Error text is normal weight.
- Copy is exact where this plan quotes it. Counts use `toLocaleString('en-US')`.
- Errors on this page stay inline, not toasts.
- Existing tests change only where a step says so.
- Commit messages: `<type>: <description>`, ending with the attribution lines the session gives.

## Review Focus

1. The owner deletes the build folder or the patch file by hand: "Not built", Install off, no crash (Task 1).
2. The build record is cut short or not JSON: "Out of date", Install off, Build still works (Task 1).
3. The server stops answering during an action: the box says "Could not reach the server.", the last known facts stay, the buttons work again (Task 5).
4. A project with no lines yet: "0 lines in English", no NaN in the bar, Build filled (Task 5).
5. A tool that fails without printing anything ("Xp3Pack.exe failed: "): the title alone, no empty "Show output" (Task 4).

## Files

| File | Holds |
|---|---|
| `backend/app/build_policy.py` | the build record: gains the digest and an "is building" test |
| `backend/app/patching.py` | `export_digest`, beside `collect_exports` whose inputs it covers; writes `installed_built_at` |
| `backend/app/patch_state.py` (new) | `build_state`, `ships`, `install_state`, `patch_facts`. Imports from `patching`, never the reverse |
| `backend/app/api/patch.py` | the reply and the error codes |
| `frontend/src/components/common/SegmentBar.tsx` (new) | bar and legend, shared with Overview's `ProgressCard` |
| `frontend/src/components/patch/failures.ts` (new) | an API error to `{title, detail, lines, output, fix}` |
| `frontend/src/components/patch/nextStep.ts` (new) | which button is filled |
| `frontend/src/components/patch/{FailureBox,BuildCard,GameCard,QcErrorsCard}.tsx` (new) | the page's parts |
| `frontend/src/pages/PatchPage.tsx` | loads the state, runs the actions, places the cards |

---

### Task 1: The build knows when it is out of date

**Files:**
- Modify: `backend/app/build_policy.py`, `backend/app/patching.py`, `backend/app/overview.py` (`_patch_item`), `backend/app/engines/base.py` (beside `wraps_text`), `backend/app/engines/artemis/adapter.py`
- Create: `backend/app/patch_state.py`, `backend/tests/test_patch_state.py`
- Test: also `backend/tests/test_build_policy.py`, `backend/tests/test_overview.py`, `backend/tests/test_patching.py`

**Interfaces, produced:**
- `build_policy.write_build_policy(..., export_digest: str | None = None)`: writes the key only when given.
- `build_policy.read_export_digest(build_dir: Path) -> str | None`, `build_policy.is_building(build_dir: Path) -> bool`
- `EngineAdapter.reads_speaker_names() -> bool` (classmethod, default `False`; Artemis `True`)
- `patching.export_digest(db: Session, project: Project) -> str` (sha256 hex)
- `patch_state.build_state(db: Session, patch_file: Path) -> Literal["not_built", "stale", "current"]`
- `patch_state.built_time(project: Project, patch_file: Path) -> datetime`: `patch_built_at`, else the file's mtime in UTC

- [ ] **Step 1: Set up and record the baseline.** `python3 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements-dev.txt && (cd frontend && npm ci)`, then `cd backend && .venv/bin/python -m pytest -n auto -q`. Write the failing test names in the task report. The known ones are listed in `AGENTS.md`; any other failure is reported before going on.

- [ ] **Step 2: Write the failing tests** in `backend/tests/test_patch_state.py`. Fixtures `db`, `project`, `imported_lines`, `tmp_path` come from `conftest.py`.

```python
T = datetime(2026, 1, 1, tzinfo=UTC)

def _translated(db, line):
    db.add(Character(name_jp="凛", aliases=["リン"], given_en="Rin")); db.flush()
    line.character_id = db.query(Character).one().id
    line.translation, line.status = "Wait.", "drafted"
    db.flush()

def _built(db, project, tmp_path, **record) -> Path:
    """A patch file whose record matches the project as it is now."""
    patch = tmp_path / "build" / "patch.xp3"
    patch.parent.mkdir(exist_ok=True)
    patch.write_bytes(b"x")
    project.patch_built_at = T
    db.flush()
    mapping, context = project_policy(project)
    write_build_policy(patch.parent, engine=project.engine, mapping=mapping, masking_context=context, built_at=T,
                       **({"errors_left_out": 0, "font_lowered": 0, "export_digest": export_digest(db, project)} | record))
    return patch

STALE = {
    "edit": lambda db, project, line: setattr(line, "translation", "Hold on."),
    "qc error": lambda db, project, line: setattr(line, "qc_status", "error"),
    "renamed character": lambda db, project, line: setattr(db.query(Character).one(), "given_en", "Lynn"),
    "box width": lambda db, project, line: setattr(project, "chars_per_line", 40),
    "font size": lambda db, project, line: setattr(line, "font_size", 45),
    "changed source": lambda db, project, line: setattr(db.get(ScriptFile, line.file_id), "source_sha256", "other"),
}

@pytest.mark.parametrize("change", STALE.values(), ids=STALE.keys())
def test_what_the_export_takes_makes_the_build_stale(change, ...):
    # _translated, _built: "current"; change + flush: "stale"

def test_what_the_export_does_not_take_leaves_the_build_current(...):
    # after _built: line.status = "accepted"; a Revision newer than T with the same text; a new GlossaryEntry
    # each on its own flush: still "current"

def test_a_glossary_term_makes_an_artemis_build_stale(...):   # project.engine = "artemis" before _built

def test_a_record_without_a_digest_follows_the_revisions(...):
    # _built(..., export_digest=None): "current"; add Revision(created_at=T + 1s): "stale"

def test_no_patch_file_is_not_built(...):          # patch.unlink() after _built: "not_built"
def test_a_broken_record_is_stale(...):            # POLICY_FILE written as "{": "stale"
def test_an_unfinished_build_is_not_built(...):    # a patch folder exists, invalidate_build_policy(build_dir): "not_built"
def test_a_new_project_is_not_built(...):          # no translation, no patch: "not_built"
```

In `test_patching.py`, following `test_build_records_policy_and_failed_rebuild_removes_record`:

```python
def test_a_failed_loose_script_build_is_not_built(tmp_path, monkeypatch):
    # engine "bgi"; BgiAdapter.export_scripts makes out_dir, then raises RuntimeError("VNTextPatch failed: x")
    # build raises; patch_path(...).exists() is True; build_state(db, patch_path(...)) == "not_built"

def test_an_edit_made_during_the_build_leaves_it_stale(tmp_path, monkeypatch):
    # engine "hibiki" with one translated line; the faked export commits another translation in its own session
    # build succeeds; build_state(...) == "stale"; without the edit it is "current"
```

In `test_build_policy.py`: `test_the_record_keeps_the_export_digest_and_still_matches`, `test_an_old_record_has_no_export_digest` (same shape as the `font_lowered` pair). In `test_overview.py`: `test_the_patch_item_notices_a_renamed_character` (a record with a digest, then a rename: reason `stale`). In `test_patching.py`: `test_only_artemis_reads_the_speaker_name_map` (`[c for c in ADAPTERS if c.reads_speaker_names()] == [ArtemisAdapter]`).

- [ ] **Step 3: Run them.** `cd backend && .venv/bin/python -m pytest tests/test_patch_state.py tests/test_build_policy.py -q`. Expected: import errors for `app.patch_state` and `export_digest`.

- [ ] **Step 4: Implement the record and the digest.**
  - `build_policy`: one constant `_BUILD_FACTS = ("errors_left_out", "font_lowered", "export_digest")` that `build_policy_matches` drops before comparing. `is_building` is true for a record whose `state` is `building`.
  - `patching`: pull two things out of `collect_exports` so both functions share them: the three `where` conditions (`_EXPORTED`) and the `character id -> English speaker` dict (`_line_speakers(db)`).
  - `export_digest` hashes, as JSON with `ensure_ascii=False`: first `[engine, chars_per_line, lines_per_box, parser_config]` with sorted keys; then, only when `adapter_for(project.engine).reads_speaker_names()`, `speaker_names(db)` with sorted keys; then one row per exported line, ordered by path and ordinal: `[relative_path, source_sha256, ordinal, line_type, source_hash, translation, font_size, English speaker or null]`. Select columns, not `Line` objects.
  - `_build` calls it just before `collect_exports` and passes it to `write_build_policy`.

- [ ] **Step 5: Implement `build_state`.** In order: no file, or `is_building` → `not_built`; `build_policy_matches` false → `stale`; a digest in the record → `current` when it equals `export_digest(db, project)`, else `stale`; no digest → `stale` when the newest `Revision.created_at` is after `built_time(...)`, else `current`. `overview._patch_item` keeps its "nothing is translated" return, then maps `not_built` and `stale` to the item and `current` to `None`.

- [ ] **Step 6: Run** `.venv/bin/python -m pytest tests/test_patch_state.py tests/test_build_policy.py tests/test_overview.py tests/test_patching.py tests/engines/test_adapter_signatures.py -q`. Expected: all pass, with no existing test edited.

- [ ] **Step 7: Commit.** `git commit -m "feat: a build records what it exported, so out of date is known"`

---

### Task 2: Readiness says what ships, what is built and what is installed

**Files:**
- Modify: `backend/app/patch_state.py`, `backend/app/patching.py` (`_build`, `_install`, `uninstall`), `backend/app/db/models.py` (`Project`), `backend/app/api/projects.py` (`_HIDDEN_COLUMNS`), `backend/app/api/patch.py`, `backend/app/assistant/tools/read.py`, `backend/app/assistant/tools/run_control.py`
- Test: `backend/tests/test_patch_state.py`, `backend/tests/api/test_patch_api.py`, `backend/tests/test_projects_store.py`, `backend/tests/assistant/test_run_control_tools.py`

**Interfaces:**
- Consumes: Task 1's `build_state`, `built_time`, `build_policy_matches`, `read_errors_left_out`, `read_font_lowered`.
- Produces: `Project.installed_built_at: datetime | None`; `patch_state.ships(db) -> dict[str, int]`; `patch_state.install_state(project) -> Literal["none", "installed", "older"]`; `patch_state.patch_facts(db, build_dir: Path, settings: Settings) -> dict`; `read.without_paths(readiness: dict) -> dict`.
- `GET /patch/readiness` and the Build reply's `readiness`:

```python
{**patching.readiness(db),   # unchanged
 "ships": {"english", "accepted", "approved", "edited", "triage", "drafted", "errors", "untranslated"},   # ints
 "build": {"state": "not_built|stale|current", "installable": bool, "built_at": str | None, "changed_lines": int,
           "file": str | None, "errors_left_out": int | None, "font_lowered": int | None},
 "install": {"state": "none|installed|older", "name": str | None, "removable": bool, "folder": str, "exe": str | None}}
```

- [ ] **Step 1: Write the failing tests** in `test_patch_state.py`:

```python
def test_every_live_line_ships_once(db, imported_lines):
    # 7 lines: accepted; accepted + qc error; drafted + qc error; drafted with flags (Triage); reviewed;
    # approved; drafted without a translation. Then one of them orphaned in a second assertion.
    s = ships(db)
    assert s == {"accepted": 1, "approved": 1, "edited": 1, "triage": 1, "drafted": 0, "errors": 2, "untranslated": 1, "english": 4}

def test_english_is_what_the_export_takes(db, project, imported_lines):
    # same lines: ships(db)["english"] == sum(len(m) for m in collect_exports(db, project, KIRIKIRI).values())

def test_install_states(project):
    # (installed_patch_name, installed_built_at, patch_built_at) -> state
    # (None, None, T): none; ("patch.xp3", T, T): installed; ("patch.xp3", T, T2): older; ("patch.xp3", None, T): installed

@pytest.mark.parametrize("name, files, shown", [
    ("patch2.xp3", {}, "patch2.xp3"),
    ("12 files", {"a.bgi": "x"}, "12 files"),
    ("krkrpatch", {"patch.xp3": "x"}, "patch.xp3 (KrkrPatch)"),
    ("advhd", {"Rio2.arc": "x", "Rio1.arc": "x", "Rio1.arc.tsumugi-orig": "x"}, "Rio1.arc, Rio2.arc"),
])
def test_the_installed_name(...): ...

def test_only_a_dll_is_removable(...):                     # installed_dll True, no name: state none, removable True
def test_changed_lines_counts_each_live_line_once(...):    # two newer revisions on one line, one on another, one on an orphan: 2
def test_a_current_build_counts_no_changed_lines(...):     # a newer revision with the same text: state current, 0
def test_a_missing_patch_has_no_facts(...):                # after a failed build: file, built_at, both counts None; installable False
```

In `test_patch_api.py`:

```python
def test_readiness_follows_build_edit_install_and_uninstall(client, project_slug, db_for, sample_game, monkeypatch, fake_tools):
    # states as (build.state, build.installable, install.state, install.removable):
    # start ("not_built", False, "none", False); build ("current", True, "none", False);
    # install ("current", True, "installed", True); edit a line ("stale", True, "installed", True), changed_lines 1;
    # build ("current", True, "older", True); install -> "installed"; uninstall -> "none", removable False

def test_an_install_from_before_the_column_turns_older_after_a_build(...):
    # build, install, set installed_built_at = None: "installed"; build again: "older"
def test_the_first_build_time_unknown_still_turns_older(...):   # also patch_built_at = None before the second build
```

`test_readiness` keeps its nine keys as a subset check (`body.items() >= {...}.items()`) and adds `folder`, `exe` and the empty facts. In `test_projects_store.py`, extend `test_open_db_adds_build_time_and_usage_to_an_older_database` with `installed_built_at`. `test_project_out_shape_unchanged` must pass unedited. In `test_run_control_tools.py`: `test_patch_tools_leave_out_the_paths` (`file`, `folder` and `exe` are absent from the `patch_readiness` answer and from `build_patch`'s `readiness`, and both keep `build.state`).

- [ ] **Step 2: Run them.** Expected: import errors, then missing keys.

- [ ] **Step 3: Implement.**
  - `ships`: one `SELECT` with a filtered count per set, over live lines, in the spec's order: error; then no translation or a status outside `EXPORTED_STATUSES`; then `needs_you_filter(db)`, NULL-safe as in `overview._segments`; then `accepted`, `approved`, `reviewed` (as `edited`), `drafted`. `english` is the sum of the five that ship.
  - `patch_facts`: `installable` is `patch_file.exists()` and `build_policy_matches`. For `not_built`, `built_at`, `file` and both counts are `None`. `built_at` is an ISO string. `changed_lines` counts distinct live lines with a `Revision` after `built_time`, and is `0` unless the state is `stale`.
  - `installed_built_at` is a nullable `UTCDateTime`. `_install` sets it to `project.patch_built_at`, `uninstall` clears it. `_build`, on success and before it writes the new `patch_built_at`, fills it with the old `patch_built_at`, or 1970-01-01 UTC when that is `None`, if a patch is installed and it is `None`.
  - `api/patch.py`: one helper builds the reply for both routes. `get_readiness` gains `request: Request` for the settings, and `read.py` passes `AppRequest(e.app)` as `run_control.py` does.
  - `without_paths` returns new dicts; it never changes its argument.

- [ ] **Step 4: Run** `.venv/bin/python -m pytest tests/test_patch_state.py tests/api/test_patch_api.py tests/test_projects_store.py tests/assistant tests/test_overview.py -q`. Expected: all pass.

- [ ] **Step 5: Commit.** `git commit -m "feat: patch readiness carries build and install state"`

---

### Task 3: Build refusals the page can show

**Files:**
- Modify: `backend/app/api/patch.py` (`build`)
- Test: `backend/tests/api/test_patch_api.py`, `backend/tests/assistant/test_run_control_tools.py`

**Interfaces, produced:** Shift-JIS refusal: `422 {"detail": str, "lines": ["file:number", ...], "total": int}`. Nothing translated: `409 {"detail": "nothing_to_export"}` only for that case.

- [ ] **Step 1: Write the failing tests.**

```python
def test_a_shift_jis_refusal_lists_the_first_twenty_lines(client, project_slug, db_for, monkeypatch):
    # BgiAdapter.export_scripts raises UnencodableText([("a.bgi", n) for n in range(25)])
    # 422; body["lines"] == [f"a.bgi:{n}" for n in range(20)]; body["total"] == 25; "Shift-JIS" in body["detail"]

def test_a_macro_change_during_the_build_says_so(client, project_slug, monkeypatch):
    # monkeypatch app.patching.build to raise ValueError("build the patch again: macro policy changed")
    # (409, {"detail": "build the patch again: macro policy changed"})
```

  In `test_run_control_tools.py`: a build raising `UnencodableText([("a.bgi", 3)])` gives a tool error holding `422` and `a.bgi:3`.

- [ ] **Step 2: Run them.** Expected: `KeyError: 'lines'`, and `nothing_to_export` in place of the macro text.
- [ ] **Step 3: Implement.** `UnencodableText` answers with a `JSONResponse`, using `MAX_NAMED` from `bgi/encoding.py`. A `ValueError` whose text is exactly `nothing to export` keeps the code; any other becomes `HTTPException(409, str(e))`.
- [ ] **Step 4: Run** `.venv/bin/python -m pytest tests/api tests/assistant -n auto -q`. Expected: pass apart from the baseline failures.
- [ ] **Step 5: Commit.** `git commit -m "fix: a build refusal keeps its own reason"`

---

### Task 4: Page helpers

**Files:**
- Modify: `frontend/src/types.ts` (`Readiness`), `frontend/src/test/factories.ts`, `frontend/src/pages/PatchPage.test.tsx` (fixtures only), `frontend/src/components/overview/ProgressCard.tsx`, `frontend/src/components/common/buttons.ts`
- Create: `frontend/src/components/common/SegmentBar.tsx`, `frontend/src/components/patch/failures.ts`, `frontend/src/components/patch/nextStep.ts`, and a `.test` file beside each

**Interfaces, produced:**

```ts
// types.ts: Task 2's reply
export interface PatchShips { english: number; accepted: number; approved: number; edited: number; triage: number; drafted: number; errors: number; untranslated: number }
export interface PatchBuild { state: 'not_built' | 'stale' | 'current'; installable: boolean; built_at: string | null; changed_lines: number; file: string | null; errors_left_out: number | null; font_lowered: number | null }
export interface PatchInstall { state: 'none' | 'installed' | 'older'; name: string | null; removable: boolean; folder: string; exe: string | null }
export type Readiness = Progress & { error_lines: ErrorLine[]; ships: PatchShips; build: PatchBuild; install: PatchInstall }
// test/factories.ts; defaults: 7 lines (4 accepted, 1 edited, 1 approved, 1 untranslated), build current, install none, exe 'game.exe'
export function readiness(over?: { errors?: number; error_lines?: ErrorLine[]; ships?: Partial<PatchShips>; build?: Partial<PatchBuild>; install?: Partial<PatchInstall> }): Readiness
// common/SegmentBar.tsx: the bar and the legend; a segment with `to` has its label as a link
export interface Segment { key: string; label: string; color: string; count: number; to?: string }
export function SegmentBar(props: { segments: Segment[]; total: number }): JSX.Element
// patch/failures.ts
export interface PatchFailure { title: string; detail?: string; lines?: string[]; more?: number; output?: string; fix?: { label: string; to: string } }
export function buildFailure(err: unknown, slug: string, engine: string): PatchFailure
export function actionFailure(err: unknown, fallback: string): PatchFailure
// patch/nextStep.ts
export type Step = 'build' | 'install' | 'launch'
export function nextStep(build: PatchBuild, install: PatchInstall): Step
// common/buttons.ts
export const quietButton: string   // the shared base with a transparent border and background, muted text, ink on hover
```

- [ ] **Step 1: Write the failing tests.** `failures.test.ts`, one row per case:

| Error | Expected |
|---|---|
| 409 `stale`, file `scenario/first.ks`, kirikiri | title `Settings changed since import`, detail `Changed file: scenario/first.ks`, fix `Import again` → `/p/s/settings/game#reimport` |
| the same on `bgi` and `yuris` | fix `Extract again` → `/p/s/settings/game#get-scripts` |
| the same on `hibiki` | fix `Import again` → `/p/s/settings/game#get-scripts` |
| 409 `nothing_to_export` | title `Nothing is translated yet`, fix `Open Pipeline` → `/p/s/pipeline` |
| 422 with `lines` (20) and `total` 25 | title `25 lines hold text Shift-JIS cannot store`, the 20 lines, more 5 |
| the same with 1 line | title `1 line holds text Shift-JIS cannot store`, no `more` |
| 424 `Xp3Pack.exe failed: Unhandled exception.\n  at Main` | title `Xp3Pack.exe failed`, output `Unhandled exception.\n  at Main` |
| 424 `VNTextPatch failed on a/b.ast: bad` | title `VNTextPatch failed on a/b.ast`, output `bad` |
| 424 `Xp3Pack.exe failed: ` | title `Xp3Pack.exe failed`, no output |
| 409 `the project is busy with an import` | that title, no output |
| 422 `first\nsecond` | title `first`, output `second` |
| an `Error` that is not an `ApiError` | title `Could not reach the server.` |
| `actionFailure` of a 500 with no detail, fallback `The install failed.` | title `The install failed.` |

  `nextStep.test.ts`: `not_built` and `stale` give `build` whatever is installed; `current` gives `install` for `none` and `older`, `launch` for `installed`. `SegmentBar.test.tsx`: widths and legend text, a link for a segment with `to`, `0%` and no `NaN` for total 0. `ProgressCard.test.tsx` passes unedited.

- [ ] **Step 2: Run** `cd frontend && npx vitest run src/components/patch src/components/common/SegmentBar.test.tsx`. Expected: the modules are not found.
- [ ] **Step 3: Implement.** The split is `/^([^\n]*? failed(?: on [^\n:]+)?): ?([\s\S]*)$/`, then the first line; an output that trims to nothing is left out. Texts for server errors come through `detailMessage`; the build fallback is `The build failed.` `SegmentBar` is `ProgressCard`'s bar and legend moved as they are. In the old `PatchPage.test.tsx`, only the fixture objects change (spread over the `readiness()` factory), so the types still build; its assertions stay until Task 5.
- [ ] **Step 4: Run** `npx vitest run src/components/patch src/components/common src/components/overview src/pages/PatchPage.test.tsx && npm run build`. Expected: pass.
- [ ] **Step 5: Commit.** `git commit -m "feat: helpers for the Patch page's state and errors"`

---

### Task 5: The two cards

**Files:**
- Create: `frontend/src/components/patch/FailureBox.tsx`, `BuildCard.tsx`, `GameCard.tsx`, `QcErrorsCard.tsx`
- Modify: `frontend/src/pages/PatchPage.tsx`, `frontend/src/types.ts` (`PatchBuilt` loses `font_lowered`), `frontend/src/services/api.ts` (`installPatch`'s type loses `errors_left_out`); the page reads both from `readiness.build`
- Test: `frontend/src/pages/PatchPage.test.tsx` (rewritten)

**Interfaces, consumed:** everything Task 4 produces; `formatStarted` (`components/logs/format.ts`), `ENGINE_LABELS` (`components/projects/projectList.ts`), `LAN_HINT`, `LAUNCH_HOST_ONLY`, `Card`, `Pill`, `BusyButton`.

Exact copy and look (the mockup is the reference for spacing):

| Part | Value |
|---|---|
| Left heading (`h3`, 18px/26px, 600) | `36,365 lines in English`, `1 line in English` |
| Build pill | failure of Build: crimson `Build failed`; else neutral `Not built`, ochre `Out of date`, moss `Up to date` |
| Legend | Accepted `bg-moss`, Approved `bg-indigo-solid`, Edited `bg-indigo-line`, In Triage `bg-ochre` linking to `/p/<slug>/triage`, Drafted `bg-step`, QC errors `bg-crimson`, Untranslated `bg-rule`; zero counts left out |
| Built | `Today 14:02` from `formatStarted`; when stale with a count, `, 41 lines changed since` or `, 1 line changed since`; `–` when not built |
| File | the full path, `–` when not built; breaks anywhere |
| Notes | today's `leftOutNote` and `fontLoweredNote` texts, from `readiness.build` |
| Right heading | `Game` |
| Game pill | failure of Install: crimson `Install failed`; else neutral `Not installed`, moss `Installed`, ochre `Older build` |
| Rows | Folder, Executable (last part after `/` or `\`; else a link `Not set` to `/p/<slug>/settings/game`), Engine, Installed as (`–` when none) |
| Notes | today's LAN sentences and per-engine install notes, `Patch removed from the game folder.`, `Game launched.` |
| Third card | heading `QC errors`; `#id` linking to `/p/<slug>/lines?line=<id>`, file, label; `and 5 more` |
| Error box | `role="alert"`, `border-bad-line bg-bad-bg`, `rounded-control`, crimson `CircleAlert`; title in ink, the rest muted, no bold; output in a closed `<details>` with summary `Show output`, wrapped, at most 140 px tall |

Button rules:
- Filled (`primaryButton`): with a build failure, only the fix link, or Build when there is no fix; otherwise `nextStep`, and only if that button is allowed. Busy does not change which one is filled.
- Build reads `Build again` when the failure has no fix, else `Build`. Install needs host actions and `installable`; Launch needs the host and an executable; Uninstall (`quietButton`) shows only when `removable`. Title `host only` only when the device is the reason.
- All are off while an action runs, and the state read after it is part of the action. If that read fails, the last state stays and no second error shows. A new action clears the last failure and note.

- [ ] **Step 1: Rewrite the page's tests.** Keep `renderPatch`. Mock `getReadiness` with the `readiness()` factory. Tests, each asserting role and text:
  - pills and the filled button (`toHaveClass('bg-indigo-solid')` on one button only) for: not built; stale; current and not installed; current and older; current and installed
  - `the counts are named and zero counts are left out`; `In Triage links to Triage`
  - `built row counts changed lines` (0, 1, 41); `a missing patch shows dashes`
  - `the notes come from the build record` (3, 1, 0 and null, for both notes)
  - `a failed build that left no patch replaces the rows`; `a busy project keeps the rows and Install`
  - `a stale import offers the fix as the filled button`; `nothing translated offers Pipeline`; `a tool failure folds its output` and `Build again` is filled
  - `a failed install shows in the Game card and Build stays quiet`; `a failed uninstall keeps the Installed pill`; the same for launch
  - `a server that stops answering keeps the last state and frees the buttons` (Build and the re-read both reject)
  - `a new action clears the last error`
  - `Uninstall shows only when something is installed`; `a DLL alone can be uninstalled`
  - `no executable: Launch is off, Not set links to Game settings, nothing is filled`; `the row shows only the file name` (`bin\\game.exe`)
  - the three LAN and host tests, kept, with an installed patch; on a plain LAN device nothing in the Game card is filled
  - the install notes for bgi, artemis, siglus, advhd and kirikiri, kept
  - `QC errors card lists the lines` and `says how many more there are`; `no QC errors card without errors`
  - `a project with no lines` (`0 lines in English`, no `NaN`, Build filled)
  - `the page title is outside the cards`, kept
- [ ] **Step 2: Run** `npx vitest run src/pages/PatchPage.test.tsx`. Expected: most fail on the old page.
- [ ] **Step 3: Implement.** The page frame stays (`flex min-h-full flex-col gap-3.5 bg-paper p-5 max-[720px]:p-4`, `h2` `text-page`). The cards sit in an `@container` wrapper: `grid grid-cols-1 gap-3.5 @min-[760px]:grid-cols-2`, each a flex column with its buttons at the bottom (`mt-auto`). Rows are a `dl` with a 110 px label column. The pills sit in `role="status"` elements. QC error rows are `#id`, file, label in three columns; under 760 px the label goes under the file.
- [ ] **Step 4: Run** `npm test && npm run build && npm run lint`. Expected: pass; lint shows only the three known `set-state-in-effect` warnings.
- [ ] **Step 5: Commit.** `git commit -m "feat: Patch page in two cards"`

---

### Task 6: Layout checks and notes

**Files:**
- Modify: `frontend/e2e/smoke.spec.ts` (the Patch block), `frontend/e2e/layout.spec.ts`, `docs/known-limits.md`

- [ ] **Step 1: Smoke test.** Replace the two sentence checks: the legend's `Accepted` item holds `5` and `Approved` holds `1`. The Windows-only Build check stays and also expects `Up to date`.
- [ ] **Step 2: Layout test** `the Patch page fits in every state`, at 390, 896 and 1440 px in both themes, with `**/api/projects/layout/patch/readiness` and `**/patch/build` faked: (a) installed and current; (b) 20 error lines with a 90-character path without spaces, `errors` 25; (c) after Build answers 424 with a 40-line output holding a 200-character unbroken path, `Show output` open. Check each time: page overflow at most 2 px (`pageOverflow`), every button inside its card (`insideBox`), the cards side by side at 896 and 1440 and stacked at 390, equal card heights when side by side.
- [ ] **Step 3: Run** `npm run e2e`. Expected: pass apart from failures that also happen on `main`; name them.
- [ ] **Step 4: Look at it.** Screenshot (a), (b) and (c) at 896 and 1440 px in Light and Dark, and at 390 px, and compare with the mockup. Put the files in the session scratchpad, not the repo.
- [ ] **Step 5: Record the limits** in `docs/known-limits.md` under "Patch page": the four points of the spec's "Accepted" part; a rebuild that changes nothing still reads "Older build" until it is installed; a build made before this change has no digest and follows revisions only.
- [ ] **Step 6: Run everything once.** `cd backend && .venv/bin/python -m pytest -n auto -q`, `cd ../frontend && npm test && npm run build && npm run lint`. Compare with Task 1's baseline.
- [ ] **Step 7: Commit.** `git commit -m "test: Patch page layout checks, and its limits"`

After the merge (owner's call): add the entry to `AGENTS.md` in the main checkout, with the test counts and the spec's field check. It is not in this branch because the main checkout has uncommitted edits to that file, and a merge touching it would be refused.
