# Spot-check (M2c) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The owner draws a random sample of 50 accepted lines, judges each with Looks good or Send back, can change a verdict, and sees sent-back lines in Needs you under "Sent back".

**Architecture:** Two new tables hold the persisted sample and each line's verdict. `app/spot_check.py` holds the rules (draw, line state, judge); `app/api/spot_check.py` is a thin router. A verdict reuses existing statuses and flags: Looks good makes the line `approved`, Send back makes it `drafted` with a flag whose `stage` is `"spot-check"`, which the existing Needs you filter already treats as a queue line. Each verdict also writes a response-only `AiResponse` row, which M2b's history already renders. The page composes the existing Needs you leaf components.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, SQLite, pytest; React, TypeScript, Vite, Tailwind, vitest.

**Spec:** `docs/superpowers/specs/2026-10-26-spot-check-design.md`

## Global Constraints

- Sample size is 50 (`SAMPLE_SIZE`). Statuses: `accepted` is the pool, Looks good makes `approved`, Send back makes `drafted` plus a flag; no other status is written.
- Tests first (RED, GREEN, refactor). Each new rule or branch gets a passing and a failing test.
- Immutable updates, small files, errors handled explicitly. Commit messages `<type>: <description>` (feat, fix, refactor, docs, test, chore).
- A runner must never overwrite a line a human reviewed or approved. No new subprocess. Never store the access token or API keys.
- UI: no gradients or shadows, no emoji, no all-caps labels, IBM Plex Sans, monospace only in tag chips, the message window and revision ids. Flat cards (10px radius, 1px rule), controls 6px, pills, Light and Dark theme via the existing tokens.
- Every subagent runs on sonnet (owner rule, 2026-10-23).

## Review Focus

The spec implies these; each has a test in the named task.

1. Two verdict requests for one line (a double key press, a retry): the second must change nothing and write no second history row. Task 3, Task 7.
2. A line changes under the sample (an import orphans it, the owner edits it elsewhere, a run re-drafts it): the verdict is refused with 409 and the line vanishes from the sample and the tally. Tasks 2, 3, 4.
3. Pool of 0, pool smaller than 50, and a sample whose lines have all dropped out: no crash, no empty draw, a sensible screen. Tasks 2, 4, 7.
4. Server restart mid-sample: the same sample and verdicts come back. Task 2.
5. G and S typed into the reason box, or pressed while a verdict is in flight, must not fire a verdict. A reason of only whitespace, a newline, or over 300 characters must not be stored raw. Tasks 4, 7.

---

### Task 1: The "Sent back" reason group

**Files:**
- Modify: `backend/app/needs_reasons.py` (REASON_GROUPS), `backend/app/api/lines.py:83-91` (`_reasons`)
- Test: `backend/tests/test_needs_reasons.py`, `backend/tests/api/test_lines_api.py`

**Interfaces:**
- Produces: `SENT_BACK_STAGE = "spot-check"` in `needs_reasons.py`. A flag dict whose `"stage"` equals it is labelled `"Sent back"` in `_reasons` (kind stays `"flag"`); group key `"sent-back"`, label `"Sent back"`, placed right after `"flag"` in `REASON_GROUPS`. Tasks 2 and 3 import the constant; Task 3 writes such flags.

- [ ] **Step 1: Write the failing tests.** In `test_needs_reasons.py` add `("Sent back", "sent-back")` to the `test_reason_group` parametrization. In `test_lines_api.py` add `test_sent_back_flag_is_its_own_reason`: set line 0 to `status="drafted"`, `translation="x"`, `flags=[{"stage": "spot-check", "author": "human", "note": "wrong name", "created_at": "2026-10-26T00:00:00Z"}]` and line 1 likewise with `"stage": "review"`; assert `GET /lines?needs_you=true` gives `reasons == ["Sent back"]` for line 0 and `["Flag"]` for line 1, `GET /needs-you/counts` has groups `[{"key": "flag", ...count 1}, {"key": "sent-back", "label": "Sent back", "count": 1}]` (tie broken by group order), and `GET /lines?needs_you=true&reason=sent-back` returns total 1.
- [ ] **Step 2: Run to verify they fail.** `cd backend && .venv/bin/python -m pytest tests/test_needs_reasons.py tests/api/test_lines_api.py -v` fails on the new cases.
- [ ] **Step 3: Implement.** Add `SENT_BACK_STAGE` and `("sent-back", "Sent back")` to `needs_reasons.py`; in `_reasons` use `"Sent back" if f.get("stage") == SENT_BACK_STAGE else "Flag"` for the flag label.
- [ ] **Step 4: Run to verify they pass.** Same command; also run the whole backend suite (`.venv/bin/python -m pytest`), since group order is asserted elsewhere.
- [ ] **Step 5: Commit.** `git add backend && git commit -m "feat: add Sent back reason group to Needs you"`

### Task 2: Sample tables, drawing, and line state

**Files:**
- Modify: `backend/app/db/models.py` (add after `Revision`)
- Create: `backend/app/spot_check.py`, `backend/tests/helpers/spot.py`, `backend/tests/test_spot_check.py`

**Interfaces:**
- Produces, in `models.py`: `SpotCheckSample(id, created_at)` and `SpotCheckItem(id, sample_id FK spot_check_sample.id indexed, line_id FK line.id, verdict: str | None, reason: str | None, judged_at: UTCDateTime | None)` with `UniqueConstraint("sample_id", "line_id")`. `create_all` makes the tables; no migration.
- Produces, in `spot_check.py`: `SAMPLE_SIZE = 50`; `class EmptyPool(Exception)`; `pool_size(db: Session) -> int`; `draw_sample(db: Session) -> SpotCheckSample` (flushes, caller commits; raises `EmptyPool`); `current_sample(db: Session) -> SpotCheckSample | None` (highest id); `line_state(line: Line) -> str | None` returning `"to_check"` for `accepted`, `"good"` for `approved`, `"back"` for `drafted` with a flag whose stage is `SENT_BACK_STAGE` (imported from `app.needs_reasons`), else `None`; `live_items(db: Session, sample: SpotCheckSample) -> list[tuple[SpotCheckItem, Line]]` in file path then ordinal order, keeping only items whose `line_state` matches the item (`verdict None` is `"to_check"`, `"good"` is `"good"`, `"back"` is `"back"`); `tally(items: list[tuple[SpotCheckItem, Line]]) -> dict[str, int]` with keys `to_check`, `good`, `back`.
- Produces, in `tests/helpers/spot.py`: `accept_all(db: Session) -> list[Line]` setting every line to `status="accepted"`, `translation=f"T{ordinal}"` and committing.

- [ ] **Step 1: Write the failing tests** in `tests/test_spot_check.py` (fixtures `db`, `imported_lines` give 7 untranslated lines):
  - `test_draw_takes_sample_size_of_accepted`: `accept_all`, `monkeypatch.setattr("app.spot_check.SAMPLE_SIZE", 3)`, draw; the sample has 3 distinct items, all lines `accepted`.
  - `test_draw_takes_every_line_when_pool_is_smaller`: size 50, 7 accepted; 7 items.
  - `test_draw_ignores_lines_that_are_not_accepted`: two lines made `approved` and `drafted`; `pool_size == 5`, the draw has 5 items.
  - `test_draw_with_empty_pool_raises`: no accepted lines; `pytest.raises(EmptyPool)` and no sample row.
  - `test_new_sample_replaces_current`: draw twice; `current_sample(db).id` is the second's.
  - `test_sample_survives_reopen`: draw and commit; a second session from `project_ctx.Session()` reads the same `current_sample` id and item count.
  - `test_line_state`: parametrized over accepted, approved, drafted with `{"stage": "spot-check"}` flag, drafted with `{"stage": "review"}` flag, drafted without a flag, orphaned: `"to_check"`, `"good"`, `"back"`, `None`, `None`, `None`.
  - `test_live_items_drop_lines_that_changed`: draw all 7, set one line to `reviewed` and one to orphaned; `live_items` has 5 entries, `tally == {"to_check": 5, "good": 0, "back": 0}`.
  - `test_live_items_are_in_ordinal_order`.
- [ ] **Step 2: Run to verify they fail.** `cd backend && .venv/bin/python -m pytest tests/test_spot_check.py -v` fails on import.
- [ ] **Step 3: Implement** the models and `spot_check.py` per the Interfaces block. Draw with `random.sample` over the accepted line ids, then insert the items.
- [ ] **Step 4: Run to verify they pass.** Same command.
- [ ] **Step 5: Commit.** `git commit -m "feat: persist a spot-check sample of accepted lines"`

### Task 3: Verdicts

**Files:**
- Modify: `backend/app/spot_check.py`
- Test: `backend/tests/test_spot_check.py`

**Interfaces:**
- Consumes: Task 2's models, `line_state`, `live_items`.
- Produces: `REASON_MAX = 300`; `SENT_BACK_NOTE = "Sent back from spot-check."`; `class LineNotInSample(Exception)`; `class LineChanged(Exception)`; `clean_reason(text: str | None) -> str | None` (joins `text.split()` with single spaces, `None` if nothing is left); `judge(db: Session, line: Line, verdict: Literal["good", "back"], reason: str | None) -> SpotCheckItem`. `judge` expects the caller to hold the line lock (Task 4) and to commit; it flushes.

- [ ] **Step 1: Write the failing tests** (same file; `accept_all`, then `draw_sample`):
  - `test_good_approves_and_records_history`: after `judge(db, line, "good", None)`: `line.status == "approved"`, `line.flags == []`, the item has `verdict == "good"` and a `judged_at`; one `AiResponse` with `stage == "spot-check"`, `author == "human"`, `action == "approved"`, `revision_id is None`, `note is None`; `build_history(db, line, lambda t: t)[0]` has that stage and action and `text is None`.
  - `test_back_flags_the_line`: with reason `"wrong name"`: `status == "drafted"`, `flags` has one entry whose `stage == "spot-check"`, `author == "human"`, `note == "wrong name"`; `AiResponse.action == "sent_back"`, `note == "wrong name"`; `line_state(line) == "back"`.
  - `test_back_without_reason_uses_the_fixed_note`: flag note is `SENT_BACK_NOTE`, the `AiResponse.note is None`.
  - `test_verdict_can_change_both_ways`: good, then back, then good; final `status == "approved"`, `flags == []`, three `AiResponse` rows in order approved, sent_back, approved, `tally` counts the line once under `good`.
  - `test_same_verdict_twice_changes_nothing`: judge good twice; one `AiResponse` row.
  - `test_line_outside_the_sample_is_refused`: a line not drawn raises `LineNotInSample`.
  - `test_line_changed_since_the_draw_is_refused`: after the draw set the line to `reviewed`; `LineChanged`. Same for an orphaned line and for an `approved` line judged after an outside edit to `drafted`.
  - `test_clean_reason`: `"  a\nb  "` is `"a b"`, `"   "` and `None` are `None`.
- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement `judge`.** Find the item in `current_sample`, raise `LineNotInSample` if absent; compute the expected state from `item.verdict` (`None` means `"to_check"`) and raise `LineChanged` unless `line_state(line)` equals it; return the item untouched if `verdict == item.verdict`; otherwise apply the change (`good`: status `approved`, `flags = []`; `back`: status `drafted`, `flags = [flag]` with `created_at` as `%Y-%m-%dT%H:%M:%SZ` UTC), write the `AiResponse`, set `item.verdict`, `item.reason`, `item.judged_at`.
- [ ] **Step 4: Run to verify they pass**, then the whole backend suite.
- [ ] **Step 5: Commit.** `git commit -m "feat: judge a sampled line, with its history entry"`

### Task 4: The spot-check API

**Files:**
- Create: `backend/app/api/spot_check.py`, `backend/tests/api/test_spot_check_api.py`
- Modify: `backend/app/main_app.py:34` (include the router with `dependencies=[Depends(require_session)]`, like `lines.router`)

**Interfaces:**
- Consumes: Tasks 2 and 3; `line_outs` and `_locked_line` from `app.api.lines`; `_project`, `project_ctx` from `app.api.projects`.
- Produces, under `/api/projects/{slug}/spot-check`:
  - `GET ""` returns `{"pool": int, "sample": null | {"id": int, "created_at": str, "counts": {"to_check": int, "good": int, "back": int}, "items": [{"verdict": "good" | "back" | null, "reason": str | null, "line": LineOut}]}}`, items in `live_items` order.
  - `POST "/sample"` draws and returns the same shape; 409 with detail `"no accepted lines to sample"` when the pool is empty.
  - `POST "/lines/{line_id}/verdict"` with body `{"verdict": "good" | "back", "reason": str | null}` (`reason` at most `REASON_MAX` characters, 422 beyond; stored through `clean_reason`) returns one item `{"verdict", "reason", "line"}`. 404 `"line is not in the sample"`, 409 `"the line changed since the sample was drawn"`, 422 for any other verdict.

- [ ] **Step 1: Write the failing tests** (fixtures `client`, `project_slug`, `db_for`; helper `accept_all`; patch `app.spot_check.SAMPLE_SIZE` to 3 where the size matters):
  - `test_get_without_a_sample`: `{"pool": 7, "sample": None}` once lines are accepted, `pool` 0 before.
  - `test_start_sample_returns_three_items_in_order`: counts `{"to_check": 3, "good": 0, "back": 0}`, items sorted by ordinal, each with a `line` carrying `translation`.
  - `test_start_sample_with_empty_pool_is_409`.
  - `test_good_verdict`: item verdict `"good"`, `line.status == "approved"`, a follow-up GET shows `good == 1`.
  - `test_back_verdict_lands_in_needs_you`: with reason `"wrong name"`: `line.flags[0]["note"] == "wrong name"`, `/needs-you/counts` contains `{"key": "sent-back", "label": "Sent back", "count": 1}`, `/lines?needs_you=true&reason=sent-back` has total 1 with `reasons == ["Sent back"]`.
  - `test_verdict_changes_back`: back then good; the line leaves Needs you.
  - `test_unknown_line_is_404_and_changed_line_is_409`: a line outside the sample, then a sampled line edited with `PATCH /lines/{id}` before the verdict.
  - `test_dropped_line_leaves_the_sample`: edit a sampled line; GET shows one item fewer and counts follow.
  - `test_reason_is_cleaned`: `"  a\nb "` stored as `"a b"`; `"   "` stored as `null`; 301 characters is 422; verdict `"maybe"` is 422.
- [ ] **Step 2: Run to verify they fail.** `cd backend && .venv/bin/python -m pytest tests/api/test_spot_check_api.py -v`.
- [ ] **Step 3: Implement the router.** Take the line lock with `_locked_line` before calling `judge`; map `LineNotInSample` to 404 and `LineChanged` to 409; commit after `judge`.
- [ ] **Step 4: Run to verify they pass**, then the whole backend suite.
- [ ] **Step 5: Commit.** `git commit -m "feat: add the spot-check API"`

### Task 5: Frontend plumbing

**Files:**
- Modify: `frontend/src/types.ts`, `frontend/src/services/api.ts`, `frontend/src/test/factories.ts`, `frontend/src/components/needs/reasons.ts`, `frontend/src/components/lines/historyModel.ts`
- Test: `frontend/src/services/api.test.ts`, `frontend/src/components/needs/reasons.test.ts`, `frontend/src/components/lines/historyModel.test.ts`

**Interfaces:**
- Produces, in `types.ts`: `type SpotVerdict = 'good' | 'back'`; `interface SpotItem { verdict: SpotVerdict | null; reason: string | null; line: LineOut }`; `interface SpotCounts { to_check: number; good: number; back: number }`; `interface SpotSample { id: number; created_at: string; counts: SpotCounts; items: SpotItem[] }`; `interface SpotCheck { pool: number; sample: SpotSample | null }`.
- Produces, in `api.ts`: `getSpotCheck(slug: string): Promise<SpotCheck>`; `startSpotSample(slug: string): Promise<SpotCheck>`; `judgeLine(slug: string, lineId: number, verdict: SpotVerdict, reason: string | null): Promise<SpotItem>`.
- Produces, in `factories.ts`: `spotItem(id: number, verdict: SpotVerdict | null = null, overrides: Partial<SpotItem> = {}): SpotItem` (a `line(id, { status: 'accepted', translation: 'Hi' })` item) and `spotCheck(items: SpotItem[], pool = items.length): SpotCheck` whose counts are computed from the items.

- [ ] **Step 1: Write the failing tests.** `api.test.ts`, following the existing fetch-mock style: `getSpotCheck('s')` GETs `/api/projects/s/spot-check`; `startSpotSample('s')` POSTs `/api/projects/s/spot-check/sample`; `judgeLine('s', 4, 'back', 'wrong name')` POSTs `/api/projects/s/spot-check/lines/4/verdict` with body `{"verdict":"back","reason":"wrong name"}`. `reasons.test.ts`: `reasonTone('Sent back') === 'ochre'`. `historyModel.test.ts`: `entryTitle('approved') === 'Approved'`, `entryTitle('sent_back') === 'Sent back'`, and `describeHistory` of an entry with `stage: 'spot-check'`, `author: 'human'`, `text: null` has `tone === 'human'`.
- [ ] **Step 2: Run to verify they fail.** `cd frontend && npx vitest run src/services/api.test.ts src/components/needs/reasons.test.ts src/components/lines/historyModel.test.ts`.
- [ ] **Step 3: Implement** the types, the three functions, the factories, `reasonTone` (`'Sent back'` is ochre, like `'Flag'`), the two `ACTION_TITLES` entries, and the tone rule `entry.stage === 'human' || entry.author === 'human'` for `'human'`.
- [ ] **Step 4: Run to verify they pass**, then `npm test` and `npm run build`.
- [ ] **Step 5: Commit.** `git commit -m "feat: spot-check types, API calls and history titles"`

### Task 6: A reusable queue list and the spot-check detail

**Files:**
- Modify: `frontend/src/components/needs/NeedsList.tsx`, `frontend/src/pages/NeedsYouPage.tsx` (imports the shared `isTyping`)
- Create: `frontend/src/components/spot/SpotCheckDetail.tsx`, `frontend/src/components/spot/SpotCheckDetail.test.tsx`, `frontend/src/components/common/isTyping.ts`
- Test: `frontend/src/components/needs/NeedsList.test.tsx`

**Interfaces:**
- Produces: `NeedsListProps` gains optional `badge?: (line: LineOut) => { label: string; tone: PillTone } | null` (default: the first reason with `reasonTone`; when `badge` is given and returns `null` the row shows no pill), `footer?: ReactNode` (default: the current "N waiting" and J / K hint) and `filterLabel?: string` (default `'Filter by reason'`). Existing behaviour and tests do not change.
- Produces: `SpotCheckDetail({ slug, item, busy, error, onVerdict }: { slug: string; item: SpotItem; busy: boolean; error: string | null; onVerdict: (verdict: SpotVerdict, reason: string | null) => void })`. It loads `getLineDetail(slug, item.line.id)` for the context, renders the header (title `file_path, line N`, speaker subtitle, a pill: To check / Looks good / Sent back), `ContextGrid`, `MessageWindow`, History (`LineHistory`, re-read when `item.verdict` changes), a text input labelled `Reason for sending back (optional)` starting at `item.reason ?? ''` and reset when the line changes, and buttons `Looks good` (primary, disabled when `item.verdict === 'good'` or `busy`) and `Send back` (danger, disabled when `item.verdict === 'back'` or `busy`). It owns the keys: `g` calls `onVerdict('good', null)`, `s` calls `onVerdict('back', reason)` with the trimmed reason or `null`; both are ignored while typing in a field, with ctrl/meta/alt held, or while `busy`. It shows `error` in a `role="alert"` line.

- [ ] **Step 1: Write the failing tests.** `NeedsList.test.tsx`: a `badge` prop replaces the pill text; a `footer` replaces "N waiting"; `filterLabel` names the chip group. `SpotCheckDetail.test.tsx` (mock `getLineDetail` and `getLineHistory`): clicking `Looks good` calls `onVerdict('good', null)`; typing `wrong name` then clicking `Send back` calls `onVerdict('back', 'wrong name')`; typing `g` and `s` into the reason input calls nothing; pressing `g` with no focus calls it once; pressing `g` while `busy` calls nothing; for `item.verdict === 'good'` the `Looks good` button is disabled and `Send back` is enabled; an `error` string is shown in an alert.
- [ ] **Step 2: Run to verify they fail.** `cd frontend && npx vitest run src/components/needs/NeedsList.test.tsx src/components/spot`.
- [ ] **Step 3: Implement** the `NeedsList` props and `SpotCheckDetail`. Reuse `Card`, `ScrollRegion`, `Pill`, `primaryButton`, `dangerButton`, `isTyping`-style guard as in `NeedsYouPage.tsx` (move that guard to `components/common/isTyping.ts` and import it from both pages rather than copying it).
- [ ] **Step 4: Run to verify they pass**, then `npm test`, `npm run lint`, `npm run build`.
- [ ] **Step 5: Commit.** `git commit -m "feat: spot-check detail pane and a reusable queue list"`

### Task 7: The Spot-check page, route and navigation item

**Files:**
- Create: `frontend/src/pages/SpotCheckPage.tsx`, `frontend/src/pages/SpotCheckPage.test.tsx`
- Modify: `frontend/src/App.tsx` (route `spot-check`), `frontend/src/components/layout/NavRail.tsx` (item `Spot-check` with lucide `ClipboardCheck`, between Needs you and All lines, no count), `frontend/src/components/layout/NavRail.test.tsx` (the line asserting there is no Spot-check item now asserts the link exists)

**Interfaces:**
- Consumes: `getSpotCheck`, `startSpotSample`, `judgeLine`, `SpotCheckDetail`, `NeedsList`, `useShellRefresh` from `../context`.
- Produces: `SpotCheckPage({ slug }: { slug: string })`. States: loading (renders nothing), load failure (`Could not load the spot-check.` in crimson), no sample with `pool > 0` (a `Start a sample` button and the pool size), no sample with `pool === 0` (`Nothing to spot-check yet.` and no button), a sample. With a sample: chips `To check`, `Looks good`, `Sent back` with counts (default `To check`), `NeedsList` of the filtered items with a badge per verdict and the footer `{to_check} left, J / K next, previous`, `SpotCheckDetail` for the selected item, and a `Next sample` button in the header. When `counts.to_check === 0` a banner reads `All {n} judged: {good} looks good, {sent back} sent back.` and `Next sample` becomes the primary button; the queue stays so verdicts can still change. A verdict calls `judgeLine`, replaces that item in state, refreshes the rail, then selects the next `to_check` item after it in queue order (or keeps the selection if none). A failed verdict shows the API's detail, refetches the sample, and keeps the selection when its line is still there. `J` and `K` move through the filtered items.

- [ ] **Step 1: Write the failing tests** (spy on `api` as `NeedsYou.test.tsx` does; `spotItem` and `spotCheck` factories):
  - `shows Start a sample when there is no sample`, and clicking it calls `startSpotSample` and shows the queue.
  - `says nothing to spot-check when the pool is empty` and has no Start button.
  - `lists only lines still to check by default`; the `Looks good` chip lists the judged ones.
  - `G judges the line good and moves to the next line still to check` (`judgeLine` called with `('s', 1, 'good', null)`, `getLineDetail` then called for line 2, chip counts change).
  - `S sends the typed reason`.
  - `G and S are plain letters in the reason box`.
  - `a second G while the first verdict is in flight is ignored` (a deferred promise from `test/deferred.ts`; `judgeLine` called once).
  - `a verdict can be changed`: open the `Looks good` chip, select a good line, press `S`, `judgeLine` called with `'back'`.
  - `a 409 shows the reason and refetches the sample`.
  - `shows the finished banner and Next sample when nothing is left to check`, and `Next sample` calls `startSpotSample`.
  - `J and K move the selection`.
  - In `NavRail.test.tsx`: the `Spot-check` link exists and sits after `Needs you`.
- [ ] **Step 2: Run to verify they fail.** `cd frontend && npx vitest run src/pages/SpotCheckPage.test.tsx src/components/layout/NavRail.test.tsx`.
- [ ] **Step 3: Implement** the page as one functional state value for the sample (as `NeedsYouPage` does for its queue, so overlapping updates do not overwrite each other), the route and the nav item.
- [ ] **Step 4: Run to verify they pass**, then `npm test`, `npm run lint`, `npm run build`, `npm run e2e` (the smoke must still pass).
- [ ] **Step 5: Commit.** `git commit -m "feat: add the Spot-check screen"`

### Task 8: Docs

**Files:**
- Modify: `docs/superpowers/plans/2026-10-23-master-plan.md` (M2c status and a one-line pointer to the spec and this plan), `docs/superpowers/specs/2026-10-26-spot-check-design.md` (Status), `AGENTS.md` (the repo's, "Where the plan stands" and "Known limits")

- [ ] **Step 1: Update the docs.** Master plan: M2c marked built, field check pending. Spec status: `Built (field check pending)`. `AGENTS.md`: move M2c to Done, set Next to M2d, refresh the backend and frontend test counts from the last full runs, and add these limits: a line the owner edits, approves or re-translates elsewhere drops out of its sample; `approve` outside Spot-check still writes no history row (only spot-check verdicts do); the Spot-check queue has no count on the nav item.
- [ ] **Step 2: Commit.** `git commit -m "docs: record M2c Spot-check as built"`
- [ ] **Step 3 (owner):** field-check on D.C.5 per the spec's "Done when", then merge to `main`.
