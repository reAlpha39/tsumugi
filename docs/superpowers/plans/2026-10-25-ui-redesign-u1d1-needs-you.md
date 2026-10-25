# UI redesign U1d1: Needs you Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Needs you filters its queue by reason (chips with counts over the whole queue), and its queue and detail are two cards that scroll separately, with an editor beside the message window and a pinned Approve bar.

**Architecture:** The backend groups the reason labels `_reasons` already produces into seven groups, serves their counts on a new read-only route, and lets `GET /lines?needs_you=true` take a `reason` group. A new shared `FilterChips` row drives the page: the page keeps one picked chip, asks for the list by group, reads the counts again whenever a line leaves, and falls back to All when the picked group empties. `NeedsDetail` becomes a `Card` with a fixed header, a `ScrollRegion` body and a pinned bar; its editor is always visible, and Ctrl+Enter and Alt+R work on it.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; React 19, TypeScript, Tailwind 4, Vitest, Testing Library, Playwright. No new dependency.

**Spec:** `docs/superpowers/specs/2026-10-25-ui-redesign-design.md`, section 2.5 (read the whole document first; it wins over `2026-10-25-ui-redesign-mock.html`, whose Needs you screen and `.fc`, `.qi`, `.ndetail` CSS are the visual reference). This plan is **U1d1**, the first half of part U1d. The part was too big for one plan (about 12 tasks), so **U1d2 (History, git style: section 2.6, the history entry `id`) has its own plan, `docs/superpowers/plans/2026-10-25-ui-redesign-u1d2-history-git-style.md`, run after this one**. This plan leaves `LineHistory` as it is.

**Relies on U1a and U1b** (public contracts only): `Card`, `Pill`, `ScrollRegion` (components/common), the token utilities of spec 2.1 (`bg-indigo-solid`, `border-indigo-line`, `bg-why`, `bg-need-why`, `bg-bad-why`, `bg-input`, `rounded-control`, `rounded-card`), and `MessageWindow({ speaker, preview, size?: 'pane' | 'wide' })`. U1a restyled the files below, so read each file as it stands and keep its tokens; the tasks say what changes.

## Global Constraints

- Every subagent runs on sonnet (owner rule, 2026-10-23). No new dependency.
- Tests first (RED, GREEN, refactor); every new branch has a passing and a failing test. Immutable updates, small files, errors handled explicitly. Commit messages `<type>: <description>`. Do not commit `tools/VNTextPatch/names.xml`. Do not push.
- Commands: `cd backend && .venv/bin/python -m pytest`; `cd frontend && npm test`, `npm run lint`, `npm run build`, `npm run e2e`.
- Look (spec 2.1): IBM Plex Sans, sentence case, no all-caps, no shadows, no gradients, 1px `rule` borders, Lucide icons. Monospace only in tag chips and the message window. Colours only through the token utilities, never a hex in a component. Radii: `rounded-control` 6px, `rounded-card` 10px, `rounded-window` 8px, pills full; nothing above 12px. Every text and background pair at least 4.5:1 in both themes (use the token pairs of spec 2.1).
- Needs you values (spec 2.5): queue card 380px; chips are "All n" and then one per reason group present, in order of count, a chip hidden at 0, All never hidden, one active at a time, All the default; a line with several reasons counts under each group; counts cover the whole queue, not the loaded window; the footer reads "n waiting"; the page header reads "n lines the agents could not settle." (then, from Task 6, "Ctrl+Enter approves and moves on, Alt+R re-translates."); the message window and the editor sit side by side and stack under a 560px container width; the queue and the detail are separate `ScrollRegion`s that keep their scroll position when the other changes.
- The page itself does not scroll. A `ScrollRegion` is never remounted by a reload, a save or a selection change (its DOM node is its scroll position).
- The queue rule stays `needs_you_filter` in `backend/app/queries.py`; the counts route's `total` equals `progress.needs_you`.
- An approved line with QC errors would ship as the original Japanese, so Approve stays refused for it (as in the grid and today's detail).
- J and K keep moving the selection; they are plain letters in a text box.

## Review Focus

Failure modes the spec implies but its test list does not name, most likely first. Each has its test in the task named.

1. A chip clicked twice quickly: the slower first reply must not replace the second one's list (Task 3).
2. The last line of the picked group leaves (approved or edited): the chip vanishes and the page falls back to All, not to a blank list or to "Nothing needs you"; and the chip must not jump back on its own if that group reappears later (Task 3).
3. The counts request fails: the queue still works with the All chip only, and says so (Task 3).
4. A line with several reasons, or several issues of one group (two `Missing tag` issues): counted once per group, and listed under every group it is in; thousands of failed lines in a group do not hit SQLite's bound-variable limit (Task 1).
5. Ctrl+Enter pressed twice, or while a save or re-translate is in flight: one request; on an orphaned line, a blank editor or an unedited QC-error line nothing happens (Task 6).

Also pinned: an edit that still has QC errors is saved but not approved and the line stays with the alert (Task 5).

## File structure

- Create `backend/app/needs_reasons.py` (the groups, pure) and `backend/tests/test_needs_reasons.py`.
- Modify `backend/app/queries.py` (`line_id_in`), `backend/app/api/lines.py` (`queue_reasons`, the counts route, the `reason` parameter), `backend/tests/api/test_lines_api.py`.
- Create `frontend/src/components/common/FilterChips.tsx` and `FilterChips.test.tsx`.
- Create `frontend/src/components/needs/reasons.ts` and `reasons.test.ts`, `ContextGrid.tsx` and `ContextGrid.test.tsx`, `NeedsList.test.tsx`.
- Modify `NeedsList.tsx`, `NeedsDetail.tsx`, `NeedsYou.test.tsx` (same folder), `frontend/src/pages/NeedsYouPage.tsx`, `services/api.ts`, `types.ts`, `test/factories.ts`, `frontend/e2e/smoke.spec.ts`.
- Docs: the spec, the master plan, `AGENTS.md`.

---

### Task 1: Reason groups, counts and the reason filter (backend)

**Files:**
- Create: `backend/app/needs_reasons.py`, `backend/tests/test_needs_reasons.py`
- Modify: `backend/app/queries.py` (add `line_id_in`; `needs_you_filter` uses it), `backend/app/api/lines.py` (import; `queue_reasons` and the `GET /needs-you/counts` route after `window`, about line 187; a `reason` parameter on `window`, line 155)
- Test: `backend/tests/api/test_lines_api.py`

**Interfaces:**
- Produces in `needs_reasons.py`: `REASON_GROUPS: tuple[tuple[str, str], ...]` (key, label) in the spec's order: `flag` Flag, `invalid-reply` Invalid reply, `runner-error` Runner error, `tag-problem` Tag problem, `empty-translation` Empty translation, `orphaned` Orphaned, `reimport-needed` Re-import needed; `GROUP_LABELS: dict[str, str]` (`dict(REASON_GROUPS)`); `reason_group(label: str) -> str | None`; `line_groups(labels: Iterable[str]) -> set[str]`; `group_counts(labels_by_line: Mapping[int, Iterable[str]]) -> list[dict]`, items `{"key": str, "label": str, "count": int}`, only counts above 0, highest count first, ties in `REASON_GROUPS` order.
- Produces in `queries.py`: `line_id_in(ids: Iterable[int], name: str) -> ColumnElement[bool]`, `Line.id IN ids` rendered as literals (a long list would pass SQLite's bound-variable limit; `needs_you_filter` already does this for failed ids).
- Produces in `lines.py`: `queue_reasons(db: Session) -> dict[int, list[str]]` (the reason labels `_reasons` gives every line of the Needs you queue, per line id); `GET /api/projects/{slug}/needs-you/counts` returning `{"total": int, "groups": [{"key", "label", "count"}]}`; `GET /api/projects/{slug}/lines` takes `reason: str | None` (a group key), valid only with `needs_you=true`; an unknown key or a `reason` without `needs_you` is a 422 with `detail` `unknown reason` / `reason needs needs_you`.

- [ ] **Step 1: Write the failing unit tests** in `backend/tests/test_needs_reasons.py`:
  - `reason_group` (parametrised, `label -> key`): `Flag -> flag`, `Invalid reply -> invalid-reply`, `Runner error -> runner-error`, `Missing voice tag`, `Extra l tag`, `Unknown placeholder`, `Malformed tag -> tag-problem`, `Empty translation -> empty-translation`, `Orphaned -> orphaned`, `Re-import needed -> reimport-needed`; and `None` for `Translation is empty`, `Missing tag` (no tag name) and `""`.
  - `line_groups(["Missing voice tag", "Extra l tag", "Flag"]) == {"tag-problem", "flag"}`; `line_groups(["???"]) == set()`.
  - `group_counts({1: ["Flag"], 2: ["Flag", "Orphaned"], 3: ["Orphaned"], 4: ["Missing a tag", "Extra b tag"]})` equals `[{"key": "flag", "label": "Flag", "count": 2}, {"key": "orphaned", "label": "Orphaned", "count": 2}, {"key": "tag-problem", "label": "Tag problem", "count": 1}]` (a tie keeps the spec order; two tag labels on one line count once); `group_counts({})` is `[]`.

- [ ] **Step 2: Write the failing API tests** in `test_lines_api.py` (uses `client`, `project_slug`, `db_for`; add `from app.queries import line_id_in` if the test below needs it). A helper `seed_queue(client, slug, db_for) -> list[int]` puts the fixture's 7 lines (in `/lines` order, L0 to L6) into the queue and returns their ids:

  | Line | Setup | Reasons |
  |---|---|---|
  | L0 | `drafted`, translation `x`, `qc_status` `error`, issues `Missing tag [voice storage="s01"]` and `Extra tag [l]` (rule `TAG_PRESERVATION`) | Missing voice tag, Extra l tag |
  | L1 | `drafted`, `x`, `error`, issue `Malformed tag: unclosed tag`, one entry in `flags` (shaped as in `test_needs_you_filter`) | Malformed tag, Flag |
  | L2 | untranslated, in the latest pipeline job's `log` with `Runner error: HTTP 401: bad key` | Runner error |
  | L3 | untranslated, in the log with `Invalid reply: no line 2` | Invalid reply |
  | L4 | untranslated, in the log with `reimport_message("unclosed ruby block")` | Re-import needed |
  | L5 | `status` `orphaned`, `ordinal` `-id`, translation `Old` | Orphaned |
  | L6 | `drafted`, `x`, `error`, issue `EMPTY_TRANSLATION` / `Translation is empty` | Empty translation |

  The job is `Job(stage="draft", status="done_with_errors", runner={}, scope={}, options={"pipeline": True}, log=[...])` as `test_detail_has_context_and_reasons` builds it. Tests:
  - `test_needs_you_counts_count_each_group_once_per_line`: `GET /api/projects/{slug}/needs-you/counts` is `{"total": 7, "groups": [Tag problem 2, then Flag, Invalid reply, Runner error, Empty translation, Orphaned, Re-import needed with 1 each]}` (each as `{"key", "label", "count"}`; keys as in Interfaces). L0 counts once under Tag problem; L1 counts under Tag problem and Flag.
  - `test_reason_filter_lists_a_line_under_every_group_it_is_in`: for each key, `GET /lines?needs_you=true&reason=<key>` returns exactly these ids: `tag-problem` L0 L1, `flag` L1, `invalid-reply` L3, `runner-error` L2, `empty-translation` L6, `orphaned` L5, `reimport-needed` L4, and `total` equals the number returned; L1's item has `reasons == ["Malformed tag", "Flag"]`.
  - `test_counts_agree_with_the_filter_and_the_project_progress`: for every group in the counts response, the filtered `total` equals its `count`; `counts["total"]` equals the unfiltered `needs_you=true` total and `progress["needs_you"]` of `GET /api/projects/{slug}`.
  - `test_counts_of_an_empty_queue`: before seeding, the counts are `{"total": 0, "groups": []}` and `reason=flag` gives `{"total": 0, "items": []}`.
  - `test_reason_is_validated`: `reason=nope` with `needs_you=true` is 422 `unknown reason`; `reason=flag` without `needs_you` is 422 `reason needs needs_you`.
  - `test_line_id_in_survives_more_ids_than_sqlite_binds(db)` (the `db` fixture): `db.query(Line.id).filter(line_id_in(range(300_000), "ids")).all() == []` (300,000 is above the 250,000 some distributions set as SQLite's variable limit) and the same with `[]`.

- [ ] **Step 3: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_needs_reasons.py tests/api/test_lines_api.py -k "reason or counts or line_id_in" -v`
Expected: FAIL (ImportError for `app.needs_reasons`; 404 for the counts route).

- [ ] **Step 4: Implement `needs_reasons.py`** as under Produces. `reason_group` matches the labels `_reasons` produces: an exact label of `REASON_GROUPS`, or the tag labels `_qc_label` builds, `^(Missing|Extra) \S+ tag$`, `Unknown placeholder` and `Malformed tag`, all `tag-problem`; anything else is `None`. `group_counts` counts `line_groups` per line and sorts by count descending with the stable `REASON_GROUPS` order for ties.

- [ ] **Step 5: Implement `line_id_in`** in `queries.py` (an expanding `bindparam` with `type_=Integer`, `literal_execute=True`, over `sorted(ids)`), and make `needs_you_filter` use `line_id_in(ids, "failed_line_ids")` for its third clause instead of its own `bindparam`. The Needs you tests in `test_lines_api.py`, `test_projects_api.py` and `tests/translation/test_pipeline.py` must still pass.

- [ ] **Step 6: Implement the route and the parameter** in `lines.py`: `queue_reasons` loads `db.query(Line).filter(needs_you_filter(db))` and maps `line.id` to `[r["label"] for r in _reasons(line, failures)]`, with `failures = _failures(db)` read once; `needs_you_counts(ctx)` returns `{"total": len(by_line), "groups": group_counts(by_line)}`; `window` validates `reason` first (the two 422s), then, inside the `needs_you` branch, adds `line_id_in([id for id, labels in queue_reasons(db).items() if reason in line_groups(labels)], "reason_line_ids")`.

- [ ] **Step 7: Run the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest`
Expected: PASS.

- [ ] **Step 8: Commit**

```bash
git add backend/app/needs_reasons.py backend/app/queries.py backend/app/api/lines.py backend/tests/test_needs_reasons.py backend/tests/api/test_lines_api.py
git commit -m "feat: Needs you reason groups, counts route and reason filter"
```

---

### Task 2: FilterChips

**Files:**
- Create: `frontend/src/components/common/FilterChips.tsx`
- Test: `frontend/src/components/common/FilterChips.test.tsx`

**Interfaces:**
- Produces (published for U1e's Logs run list): `export interface Chip { key: string; label: string; count: number }` and `export function FilterChips(props: { chips: Chip[]; active: string; onChange: (key: string) => void; label: string }): JSX.Element`. A `div role="group"` with `aria-label={label}` holding one `button type="button"` per chip with `aria-pressed={chip.key === active}`. It renders every chip it is given (hiding a chip at 0 is the caller's job) and calls `onChange(chip.key)` on every click, also on the active chip.

- [ ] **Step 1: Write the failing tests** with `chips = [{ key: 'all', label: 'All', count: 24 }, { key: 'flag', label: 'Flag', count: 9 }, { key: 'empty', label: 'Empty translation', count: 0 }]`, `active="flag"`, `label="Filter by reason"`:
  - one button per chip inside `getByRole('group', { name: 'Filter by reason' })`, named `All 24`, `Flag 9` and `Empty translation 0` (a zero chip is not hidden here).
  - `aria-pressed` is `true` on `Flag 9` and `false` on the others; the pressed one has classes `bg-indigo-tint` and `text-indigo`, the others `text-muted` and not `bg-indigo-tint`.
  - the count is its own element with class `font-semibold`; `count: 3580` shows `3,580`.
  - clicking `All 24` calls `onChange('all')`; clicking the active `Flag 9` calls `onChange('flag')`.
  - focusing `All 24` and pressing Enter, then Space, calls `onChange('all')` twice.

- [ ] **Step 2: Run to verify it fails**

Run: `cd frontend && npx vitest run src/components/common/FilterChips.test.tsx`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement `FilterChips`.** Look from the mock's `.fc`: group `flex flex-wrap gap-1.5`; chip `inline-flex h-[26px] items-center gap-1.5 rounded-full border px-2.5 text-meta`; inactive `border-rule text-muted hover:bg-paper` with the count `font-semibold text-ink`; active `border-indigo-line bg-indigo-tint font-medium text-indigo` with the count `font-semibold text-indigo`. Counts use `toLocaleString('en-US')`. Put a literal `{' '}` text space between the label and the count: jsdom has no CSS, so two inline spans give the accessible name `All24`, and the tests (and U1e2's run list) look for `All 24`.

- [ ] **Step 4: Run to verify it passes, then lint**

Run: `cd frontend && npx vitest run src/components/common/FilterChips.test.tsx && npm run lint`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/common/FilterChips.tsx frontend/src/components/common/FilterChips.test.tsx
git commit -m "feat: FilterChips toggle row"
```

---

### Task 3: The queue card, the chips and the counts

**Files:**
- Create: `frontend/src/components/needs/reasons.ts`, `reasons.test.ts`, `NeedsList.test.tsx`
- Modify: `frontend/src/components/needs/NeedsList.tsx`, `frontend/src/pages/NeedsYouPage.tsx`, `frontend/src/services/api.ts`, `frontend/src/types.ts`, `frontend/src/test/factories.ts`, `frontend/src/components/needs/NeedsYou.test.tsx`

**Interfaces:**
- Consumes: `FilterChips`, `Chip` (Task 2); `Card`, `Pill`, `PillTone`, `ScrollRegion` (U1a); the Task 1 routes.
- Produces in `types.ts`: `export interface NeedsGroup { key: string; label: string; count: number }`, `export interface NeedsCounts { total: number; groups: NeedsGroup[] }`, and `reason?: string` on `LinesParams`. In `api.ts`: `export const getNeedsCounts = (slug: string) => request<NeedsCounts>('GET', \`${base(slug)}/needs-you/counts\`)`. In `factories.ts`: `export function needsCounts(total: number, groups: NeedsGroup[] = []): NeedsCounts`.
- Produces in `reasons.ts`: `export type ReasonTone = 'ochre' | 'crimson' | 'neutral'` and `export function reasonTone(label: string): ReasonTone` (today's rule: `Flag` is ochre, `Orphaned` neutral, every other reason crimson).
- Produces: `NeedsList(props: { items: LineOut[]; total: number; selectedId: number | null; onSelect: (id: number) => void; chips: Chip[]; filter: string; onFilter: (key: string) => void; chipsNote?: string }): JSX.Element`, a `Card` holding the chips (`FilterChips label="Filter by reason"`), `chipsNote` as a muted line when given, the rows in a `ScrollRegion label="Queue"`, and a footer. `total` is the lines in the active filter.
- Page behaviour: one picked chip key (`'all'` at first); `getLines(slug, picked === 'all' ? { needs_you: true } : { needs_you: true, reason: picked })`; `getNeedsCounts(slug)` on mount and after every line leaves or is re-translated.

- [ ] **Step 1: Write the failing tests.**
  - `reasons.test.ts`: `reasonTone('Flag')` is `ochre`, `reasonTone('Orphaned')` `neutral`, `reasonTone('Missing voice tag')` and `reasonTone('Invalid reply')` `crimson`.
  - `NeedsList.test.tsx` (props only, no network; `line()` from factories). Rows: the pill shows `reasons[0]` (inside the `li`); `file_path, line n` is shown, an orphan shows the file only; the Japanese and the draft each have class `truncate`; a line with no translation shows `Not translated yet`; a draft containing `[[T0]]` shows it as a `font-mono` chip. Selection: the selected row's button has `aria-current="true"` and its `li` has `bg-indigo-tint` and `border-l-indigo-solid`, another row has `border-l-transparent`; clicking a row calls `onSelect(id)`. Card: `getByRole('region', { name: 'Queue' })` has `tabindex="0"`, contains the rows and not the chips or the footer; the footer reads `3 waiting` (from `total`) and `J / K next, previous`; `chipsNote` is shown only when given; the chips group is there with the chip passed as pressed.
  - `NeedsYou.test.tsx`: add `needsCounts` to the imports and `beforeEach(() => { vi.spyOn(api, 'getNeedsCounts').mockResolvedValue(needsCounts(2)) })`; add `const queue = () => screen.getByRole('region', { name: 'Queue' })`. Update: in `approve as is removes the line and selects the next` use `within(queue()).getAllByRole('listitem')[0]` and finish on `getByText('1 waiting')`; in `actions that finish out of order leave neither line in the queue` use `within(queue()).getAllByRole('listitem')` and `getByText('1 waiting')`; in `placeholders in the source show as chips` use `within(queue()).getAllByRole('listitem')[0]`. New tests, with `counts = needsCounts(24, [{ key: 'flag', label: 'Flag', count: 9 }, { key: 'tag-problem', label: 'Tag problem', count: 5 }, { key: 'empty-translation', label: 'Empty translation', count: 0 }])`:
    - `shows All and a chip per group present, hiding a group at 0`: buttons `All 24`, `Flag 9`, `Tag problem 5`, no `Empty translation 0`; `All 24` is pressed.
    - `a chip asks for its reason only`: clicking `Flag 9` calls `getLines` last with `('s', { needs_you: true, reason: 'flag' })` and `Flag 9` is pressed; clicking `All 24` calls it with `('s', { needs_you: true })`.
    - `a chip change keeps the selected line when it is still listed` (load lines 1 to 3, press `j` so line 2 is selected, `Flag` returns lines 2 and 3: `getLineDetail` is not asked for line 1 or 3 and the row of line 2 has `aria-current`) and `selects the first line when it is not` (select line 3 with `j` twice, `Flag` returns line 1: `getLineDetail` last called with 1).
    - `Approve moves to the next line of the filtered list`: with `Flag` picked and lines 2 and 3 listed, approving line 2 loads line 3's detail and the footer says `1 waiting`.
    - `the counts are read again after a line leaves`: `getNeedsCounts` is called twice after an approve and the second answer (`Flag` 8) shows as `Flag 8`; the same after a re-translate.
    - `a group that empties falls back to All, and stays there` (Review Focus 2): `Flag` picked, its last line approved, the second counts answer has no Flag chip: `getLines` is called with `{ needs_you: true }` again, `All` is pressed, the rows of the All answer show and `Nothing needs you` does not; a third counts answer that has `Flag` again leaves `All` pressed.
    - `the slower reply of an earlier chip does not replace the later one` (Review Focus 1): click `Flag`, then `Tag problem`, resolve the second request first and the first last (deferred promises); only the second's rows are shown.
    - `counts that fail leave All only and say so` (Review Focus 3): `getNeedsCounts` rejects; the buttons are `All 2` only (from the list total), `Could not load the reason counts.` is shown, and a row can still be selected.
    - `the header counts the whole queue while a chip filters`: with `Flag 9` picked and a list of 9, the header reads `24 lines the agents could not settle.` and the footer `9 waiting`; with `needsCounts(1)` it reads `1 line the agents could not settle.`
    - `a reload keeps the queue's scroll region`: `getByRole('region', { name: 'Queue' })` is the same element (`toBe`) before and after a re-translate reloads the list.

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/needs src/components/common`
Expected: the new tests FAIL (missing exports and props); the old ones that were not edited pass.

- [ ] **Step 3: Add the types, `getNeedsCounts` and `needsCounts`** exactly as under Produces.

- [ ] **Step 4: Implement `reasons.ts` and rewrite `NeedsList.tsx`.** Rows keep the existing structure (a `li` with a `button`, scrolled into view when selected via `scrollIntoView?.({ block: 'nearest' })`) and the 3px left bar: selected `border-l-[3px] border-l-indigo-solid bg-indigo-tint`, else `border-l-transparent`. Row content, top to bottom: a line with the `Pill` (`tone={reasonTone(reason)}`, only when the line has a reason) and `where` on the right (`ml-auto truncate text-meta text-muted`); the Japanese (`lang="ja"`, `MaskedText`, `truncate text-body`); the draft (`truncate text-meta text-muted`, `MaskedText` of `translation`, or `Not translated yet`). The card is `Card` with `flex min-h-0 flex-col overflow-hidden`; chips sit in a `border-b border-rule p-3` block, the footer is `flex justify-between border-t border-rule px-4 py-2.5 text-meta text-muted` with `{total} waiting` and `J / K next, previous`. The title and count line leave this component (the page owns the header now).

- [ ] **Step 5: Wire `NeedsYouPage.tsx`.** Keep `Queue`, `loaded`, `moved`, `without`, the J and K handler and the `needsMore` and accepted effects as they are. Add: state `picked: string`, `counts: NeedsCounts | null`, `countsFailed: boolean`, `countReads: number`; the list effect now depends on `[slug, reads, picked]` and passes the reason; a second effect on `[slug, countReads]` reads the counts with a `current` flag, stores them and, in the same step, resets `picked` to `'all'` when it is not `'all'` and no group of the answer has that key with a count above 0 (so a group that reappears later does not reactivate); on failure it sets `countsFailed` and keeps the old counts. `leaveQueue` and `retranslated` also bump `countReads`. `empty` is now `picked === 'all' && queue.total === 0`. Chips: `{ key: 'all', label: 'All', count: counts?.total ?? queue.total }` followed by the answer's groups with `count > 0`; `chipsNote` is `Could not load the reason counts.` when `countsFailed` and nothing has loaded. Layout: a root `flex h-full min-h-0 flex-col gap-3.5 p-5` (the root U1b gives the Run page; the shell's `main` does not pad), the header (`h2` `Needs you` in `text-page font-semibold` and a `text-body text-muted` line `{n} {line|lines} the agents could not settle.` with `n = counts?.total ?? queue.total`, grouped with `toLocaleString('en-US')`), then `grid min-h-0 flex-1 grid-cols-[380px_1fr] gap-3.5` holding `NeedsList` and the existing detail in a `min-w-0 min-h-0 overflow-auto` wrapper (Task 4 replaces the wrapper). Keep the empty-queue message and the Go to Run link as they are.

- [ ] **Step 6: Run to verify they pass**

Run: `cd frontend && npm test && npm run lint && npm run build`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add frontend/src
git commit -m "feat: Needs you queue card with reason chips and counts"
```

---

### Task 4: The detail card: fixed header, scrolling body, pinned bar

**Files:**
- Create: `frontend/src/components/needs/ContextGrid.tsx`, `frontend/src/components/needs/ContextGrid.test.tsx`
- Modify: `frontend/src/components/needs/NeedsDetail.tsx`, `frontend/src/components/needs/reasons.ts` (add `REASON_BAR`), `reasons.test.ts`, `NeedsYou.test.tsx`, `frontend/src/pages/NeedsYouPage.tsx` (the detail wrapper), `frontend/e2e/smoke.spec.ts`

A re-layout: the buttons and their behaviour stay as they are (Approve as is, Edit with its textarea, Re-translate); Task 5 replaces them.

**Interfaces:**
- Consumes: `Card`, `Pill`, `ScrollRegion` (U1a); `MessageWindow` with `size="wide"` (U1b); `reasonTone` (Task 3).
- Produces: `export const REASON_BAR: Record<ReasonTone, string>` in `reasons.ts`: `ochre` `border-ochre bg-need-why`, `crimson` `border-crimson bg-bad-why`, `neutral` `border-rule bg-why`. `ContextGrid(props: { before: LineContext[]; line: LineOut; after: LineContext[] }): JSX.Element`, a `role="group"` named `Context`; each line is a row `grid grid-cols-[64px_1fr_1fr] gap-3` of speaker (muted), Japanese (`lang="ja"`, `MaskedText`) and English (`MaskedText`, empty when there is none); the row of `line` has `aria-current="true"`, `bg-indigo-tint` and `border-l-[3px] border-l-indigo-solid` (the others `border-l-transparent`). `NeedsDetail` keeps its props `{ slug, lineId, onDone, onRetranslated? }` and the root `section` named `Line detail`.
- Layout of `NeedsDetail`: root `Card as="section" aria-label="Line detail"` with `flex min-h-0 flex-col overflow-hidden`; a header (`border-b border-rule px-5 py-3.5`): an `h3` with `file_path, line n` (an orphan: `file_path` only) and under it a `text-meta text-muted` line with the capitalised `line_type` and, when there is one, `, speaker_raw` (`Dialogue, 愛乃亜`), and on the right a `Pill` with the first reason of `data.reasons` (`tone={reasonTone(label)}`; none when there is no reason); a body `ScrollRegion label="Detail body"` with classes `@container flex-1 px-5 py-4` holding, in order, Why it's here (each reason an `li` `rounded-r-control border-l-[3px] px-2.5 py-1.5` plus `REASON_BAR[reasonTone(label)]`, text `label: message` as today), Context (`ContextGrid`), the `MessageWindow` (not for an orphan), History (`LineHistory`, unchanged), and the edit textarea block when editing; a footer bar (`border-t border-rule bg-surface px-5 py-3`) holding the `role="alert"` error line and the buttons row. The `J / K next, previous` paragraph is deleted (the queue footer carries it).

- [ ] **Step 1: Write the failing tests.**
  - `reasons.test.ts`: `REASON_BAR` has the three classes above, one per tone.
  - `ContextGrid.test.tsx`: it shows two lines before, the current and one after in order, each with Japanese and English; only the current row has `aria-current="true"`, `bg-indigo-tint` and `border-l-indigo-solid`; a `[[T0]]` in a source is a `font-mono` chip; a line without translation has an empty English cell and no text `Not translated yet`.
  - `NeedsYou.test.tsx`, a new `describe('the detail card')` (stubs as in the file's other tests): the `Line detail` section has a heading `scenario/first.ks, line 1` and the text `Narration`; with `line_type: 'dialogue'` and `speaker_raw: '愛乃亜'` it shows `Dialogue, 愛乃亜`; the header shows a pill with the first reason (`Flag`) and none when `reasons` is empty; an orphan's heading is the file only. The `Detail body` region has `tabindex="0"` and class `@container`, contains the `Why it's here` heading, the `Context` group, the `History` heading and its content (`No history yet` with the file's default stub), and does **not** contain the `Approve as is` button or the `Re-translate` button; after a failed Re-translate the `alert` is inside the footer bar, not inside the body. A reload (re-translate) keeps the same body element (`toBe`). A reason's `li` in the body has `border-crimson` for `Missing voice tag` and `border-ochre` for `Flag`.
  - Existing tests keep passing; where they use `getByText('Not translated yet')` or `getAllByRole('listitem')` and now find two elements, scope them with `within(...)` on the `Line detail` region or the `Queue` region.

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/needs`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement** `REASON_BAR`, `ContextGrid` and the new layout of `NeedsDetail` as under Interfaces; pass `size="wide"` to `MessageWindow`. In `NeedsYouPage.tsx`, the right column is now just `NeedsDetail` (a grid child; delete the `min-w-0 min-h-0 overflow-auto` wrapper) and renders nothing there when no line is selected.

- [ ] **Step 4: Update the e2e step** in `frontend/e2e/smoke.spec.ts`: the Needs you check becomes `page.getByRole('region', { name: 'Line detail' }).getByText(/Missing voice tag: /)` (the header pill would otherwise match twice).

- [ ] **Step 5: Run to verify they pass**

Run: `cd frontend && npm test && npm run lint && npm run build && npm run e2e`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add frontend
git commit -m "refactor: Needs you detail card with a fixed header, scrolling body and pinned bar"
```

---

### Task 5: The editor beside the message window, and Approve and next

**Files:**
- Modify: `frontend/src/components/needs/NeedsDetail.tsx`, `frontend/src/pages/NeedsYouPage.tsx`, `frontend/src/components/needs/NeedsYou.test.tsx`, `frontend/e2e/smoke.spec.ts`

**Interfaces:**
- Consumes: Task 4's card; `editLine`, `approveLine`, `retranslateLine`, `primaryButton`, `secondaryButton`.
- Produces: in the body, one row `grid grid-cols-1 items-start gap-4 @min-[560px]:grid-cols-2` holding the `MessageWindow` (`size="wide"`, not for an orphan) and the editor: a `label` `Translation` (`mb-1 block text-meta text-muted`) tied by `htmlFor` and `useId` to a `textarea` (`rows={4}`, `w-full rounded-control border border-rule bg-input p-2 text-body`), so `getByRole('textbox', { name: 'Translation' })` finds it. No editor for an orphan. The bar holds `Approve and next` (primary), `Re-translate` (secondary), and the muted QC message; an orphan's bar holds `Discard translation` only. The `Edit`, `Save`, `Cancel` and `Approve as is` buttons are gone.
- State: the draft is kept per line by the page, so typed text survives picking another row, changing the chip, and coming back (spec 1.3: a panel must not lose unsaved edits). `NeedsYouPage` holds `drafts: Record<number, string>` (a line with no entry is "not edited") and gives `NeedsDetail` two new props next to its existing ones: `draft: string | null` (the page's entry for this line) and `onDraft: (text: string | null) => void` (`null` removes the entry). The editor shows `draft ?? line.translation ?? ''`; `edited` is `draft !== null && draft !== (line.translation ?? '')`; Approve and next is disabled while the shown text is blank (`trim()`), while `busy`, and while `line.qc_status === 'error' && !edited` (then the muted line `Fix the QC errors to approve: until then it ships as Japanese` shows). `act(name, failure, run)` stays as it is.
- Flow: **Approve and next** is one `act('approve', 'Could not approve the line.', ...)`: when `edited`, `editLine(slug, lineId, shownText)` first; if the saved line has `qc_status === 'error'` it stops there (not approved), bumps `reads` and sets the error `Saved, but QC still finds errors, so it ships as the original Japanese until fixed: ${issues}` as today (the draft stays in the editor); otherwise `approveLine(slug, lineId)`, then `onDraft(null)` and `onDone(lineId)`. **Re-translate** is as today and also calls `onDraft(null)` (what was typed is replaced by the new translation). **Discard translation** (orphan) is `editLine(slug, lineId, '')` then `onDraft(null)` and `onDone(lineId)`, failure text `Could not discard the translation.`.

- [ ] **Step 1: Rewrite the tests** in `NeedsYou.test.tsx` (the `Edit`, `Save` and `Approve as is` tests are replaced by these; keep the others, renaming `Approve as is` to `Approve and next` where they click it):
  - `the editor shows the saved translation beside the message window`: textbox `Translation` has value `Hi`; its row has class `@min-[560px]:grid-cols-2` and `grid-cols-1`; the message window text (`getByTestId('message-text')` when the preview has lines) is in the same row.
  - `Approve and next on an untouched line approves it and selects the next`: `approveLine` called with `('s', 1)`, `editLine` not called, `getLineDetail` last called with 2.
  - `Approve and next saves an edited translation first, then approves`: type `Hello there` (after clearing); `editLine` called with `('s', 1, 'Hello there')`, then `approveLine('s', 1)` (compare `mock.invocationCallOrder`), then line 2 is loaded.
  - `an edit that still has QC errors is saved but not approved`: `editLine` resolves with `qc_status: 'error'`; `approveLine` is not called, the `alert` contains `ships as the original Japanese until fixed: Missing tag [l]`, the detail is read again, the textbox still holds `Hello`, line 2 is not requested.
  - `Approve and next waits for the text to change on a QC-error line`: disabled with the QC message for an unedited error line; typing a character enables it.
  - `Approve and next is disabled while the editor is blank`: a line with no translation: disabled, `Not translated yet` is shown in the detail region; typing enables it.
  - `Re-translate replaces what was typed`: type `zzz`, click `Re-translate` (the next `getLineDetail` answer has translation `Fresh`): the textbox holds `Fresh`.
  - `an orphaned line has no editor, Approve or Re-translate, and its old translation stays visible`: only `Discard translation` is there; clicking it calls `editLine('s', 1, '')`; `Old words` is visible in the detail region.
  - `a typed edit survives picking another row and coming back`: type `Hello` in line 1's editor, select line 2 (its editor shows its own saved text), select line 1 again: the textbox holds `Hello` and `editLine` was never called.
  - `a typed edit survives a chip change that keeps the line`: type, click a chip whose list still contains the line: the textbox still holds the text.
  - `a draft is dropped after Approve and next, Re-translate and Discard translation`: after each, selecting the line again (re-translate: the same line) shows the server's text, not the old draft.
  - `J and K are plain letters while typing in the editor` (no click needed first): `getLineDetail` is called once after typing `jk`.
  - `a failed save inside Approve and next says why`: `editLine` rejects with `ApiError(409, { detail: 're-import needed: the source no longer parses with the parser settings' })`; the `alert` has `Could not approve the line.` and the detail; `approveLine` is not called.

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/needs`
Expected: FAIL.

- [ ] **Step 3: Implement** as under Interfaces. Delete the `editing` state, the `save` function and the old button branches; `issues(line)` stays.

- [ ] **Step 4: Update the e2e step.** The Needs you part of `smoke.spec.ts` becomes: `page.getByRole('textbox', { name: 'Translation' }).fill('[[T0]]EN fixed')`, then click `Approve and next`, then `Nothing needs you`. The Patch page now counts that line as approved by the owner: the last expectation becomes `1 approved by you` (was `1 edited by you`).

- [ ] **Step 5: Check the container query generates CSS** (a typo in an arbitrary variant yields no rule and no error)

Run: `cd frontend && npm run build && grep -l "560px" dist/assets/*.css`
Expected: one CSS file is listed.

- [ ] **Step 6: Run everything**

Run: `cd frontend && npm test && npm run lint && npm run build && npm run e2e`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add frontend
git commit -m "feat: Needs you editor beside the message window, Approve and next"
```

---

### Task 6: Ctrl+Enter and Alt+R in Needs you

The spec's header line and bar hint promise these two keys; Needs you had only J and K. This task makes the promise true.

**Files:**
- Modify: `frontend/src/components/needs/NeedsDetail.tsx`, `frontend/src/pages/NeedsYouPage.tsx` (the header line), `frontend/src/components/needs/NeedsYou.test.tsx`

**Interfaces:**
- Consumes: Task 5's `approveAndNext` and re-translate handlers.
- Produces: a `window` `keydown` listener registered by `NeedsDetail` (removed on unmount; handlers read the latest state): `Ctrl+Enter` (`e.ctrlKey && e.code === 'Enter'`) runs Approve and next; `Alt+R` (`e.altKey && e.code === 'KeyR'`) runs Re-translate; both call `preventDefault()`, work from the editor too, and do nothing while `busy`, for an orphan, or when the button they stand for is disabled. The bar's right end shows the muted hint `Ctrl+Enter approves, Alt+R re-translates` (not for an orphan); the page header line becomes `{n} {line|lines} the agents could not settle. Ctrl+Enter approves and moves on, Alt+R re-translates.`

- [ ] **Step 1: Write the failing tests** (`userEvent.keyboard('{Control>}{Enter}{/Control}')` and `'{Alt>}r{/Alt}'` as `LineGrid.test.tsx` does):
  - `Ctrl+Enter approves the selected line and moves on`: nothing focused; `approveLine('s', 1)`, then line 2's detail.
  - `Ctrl+Enter inside the editor saves the typed text, then approves`: type `Hello` in the editor, press it; `editLine('s', 1, 'Hello')` then `approveLine`.
  - `Alt+R re-translates the selected line`: `retranslateLine('s', 1)` called, the detail is read again.
  - `Ctrl+Enter pressed twice approves once` (Review Focus 5): `approveLine` resolves late (deferred); two presses in one `keyboard` call; `approveLine` has one call.
  - `the keys do nothing when the button is disabled, while busy, or for an orphan`: an unedited QC-error line and a line without translation: Ctrl+Enter makes no request; an orphan: neither key makes a request; while a re-translate is pending, Ctrl+Enter makes no request.
  - `the hint is in the bar and the header names the keys`: `Ctrl+Enter approves, Alt+R re-translates` is inside the footer bar and not inside the `Detail body` region; the page header contains `Ctrl+Enter approves and moves on, Alt+R re-translates.`; an orphan's bar has no hint.
  - `J and K still move the selection` (the existing test passes unchanged).

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/needs`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement** the listener in `NeedsDetail` (register in an effect, ignore events when no detail is loaded) and the two copy changes.

- [ ] **Step 4: Run everything**

Run: `cd frontend && npm test && npm run lint && npm run build && npm run e2e`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src
git commit -m "feat: Ctrl+Enter and Alt+R in Needs you"
```

---

### Task 7: Final checks and docs

**Files:**
- Modify: `docs/superpowers/specs/2026-10-25-ui-redesign-design.md` (section 2.5), `docs/superpowers/plans/2026-10-23-master-plan.md` (the U1 section), `AGENTS.md`

- [ ] **Step 1: Run every suite and note the counts**

Run: `cd backend && .venv/bin/python -m pytest`; `cd frontend && npm test && npm run lint && npm run build && npm run e2e`
Expected: all PASS.

- [ ] **Step 2: Update the spec.** In section 2.5, replace the **Backend** bullet with what was built: `GET /api/projects/{slug}/needs-you/counts` (`total`, `groups` of `key`, `label`, `count`), `reason` on `GET /lines` (keys `flag`, `invalid-reply`, `runner-error`, `tag-problem`, `empty-translation`, `orphaned`, `reimport-needed`, grouped from the labels in `backend/app/needs_reasons.py`), and add a line that Ctrl+Enter and Alt+R were added to Needs you in U1d1 (section 1.2 says they work "as they do today"; in Needs you they did not exist). Leave the Status line as it is (only U1e2, the last plan, changes it).

- [ ] **Step 3: Update the master plan.** In the U1 section (it already has separate **U1d1** and **U1d2** bullets) mark the **U1d1 Needs you** bullet done with the date and add a one-line "Built" (reason chips and counts with the backend, `FilterChips`, the card layout with separate scrolls, the editor and Approve and next, Ctrl+Enter and Alt+R), linking this plan. Leave the **U1d2 History, git style** bullet as the next part (its plan is `plans/2026-10-25-ui-redesign-u1d2-history-git-style.md`).

- [ ] **Step 4: Update `AGENTS.md`.** In "Where the plan stands": add U1d1 to the Done line and set Next to **U1d2** (History, git style, plan `docs/superpowers/plans/2026-10-25-ui-redesign-u1d2-history-git-style.md`), then U1e1, U1e2, then M2c (replace the line a previous part left); refresh the backend and frontend test counts with the numbers measured in Step 1 (do not invent numbers). In "Known limits" add: text typed in the Needs you editor is kept per line in the page until that line is approved, discarded or re-translated, or the page is left; it is never saved to the server, and Approve and next is the only save; the reason groups are found from the labels in `needs_reasons.reason_group`, so a new reason label in `_reasons` needs a line there or it counts only under All.

- [ ] **Step 5: Commit**

```bash
git add docs AGENTS.md
git commit -m "docs: U1d1 done (Needs you)"
```

---

## Self-review

- **Spec coverage (2.5):** header (Tasks 3, 6); chips, counts, groups, order, hide at 0, All never hidden, several reasons (Tasks 1, 3); queue rows and "n waiting" (Task 3); chip change keeps or resets the selection, Approve moves within the filtered list (Task 3); detail header, body sections, message window and editor side by side, the 560px container query (Tasks 4, 5); the pinned bar with Approve and next, Re-translate and the hint (Tasks 5, 6); separate scrolls that keep position (Tasks 3, 4: same-node tests); the backend filter and counts (Task 1). Section 6's Needs you test list: chips and counts for mixed reasons (Tasks 1, 3), a line counted twice (Task 1), hidden at 0 (Tasks 1, 3), pick filters and keeps or resets (Task 3), Approve moves within the list (Task 3), the bar outside the scroll body (Task 4). The History parts of 2.6 and the `id` are U1d2.
- **Type consistency:** `Chip`, `FilterChips` (Task 2) are used by Task 3 as written; `NeedsCounts`, `NeedsGroup`, `getNeedsCounts`, `needsCounts` (Task 3) match the Task 1 response; `reasonTone`, `ReasonTone` (Task 3) feed `REASON_BAR` (Task 4); `approveAndNext` (Task 5) is what Task 6 calls.
- **Proportion:** the plan is shorter than the code it describes; bodies appear only where the signature and tests leave a choice.
