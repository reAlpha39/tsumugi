# History and diff (M2b) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Any line can show its history (stage, author, time, action, note, diff) in an inspector pane on All lines and in Needs you, with the speaker's character card beside it on All lines.

**Architecture:** A new read-only route `GET /lines/{line_id}/history` merges `Revision` and `AiResponse` rows into one newest-first timeline of masked texts. The browser diffs each entry against the next older text. A `LineHistory` component renders the timeline and is used by `NeedsDetail` and by a new `LineInspector` pane that `AllLinesPage` docks beside `LineGrid`; the grid reports the active line and hides its Line column while the pane is open.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; React 19, TypeScript, Tailwind, Vitest, Testing Library, Playwright. No new dependency.

**Spec:** `docs/superpowers/specs/2026-10-25-history-and-diff-design.md` (read it first; section numbers below refer to it). Approved mockup: layout A of the visual companion, `inspector-layout.html`.

## Global Constraints

- No new dependency: the diff is hand-rolled (`frontend/package.json` has none).
- Every subagent runs on sonnet (owner rule, 2026-10-23).
- Tests first (RED, GREEN, refactor); every new branch has a passing and a failing test. Immutable updates, small files, errors handled explicitly. Commit messages `<type>: <description>`.
- UI: no cards, gradients or shadows; no emoji; sentence case; IBM Plex Sans, monospace only in tag chips and the message window. Removed words are `<del>` in `crimson` with strike-through, added words are `<ins>` in `moss` underlined, no coloured blocks. Newest history entry has an `indigo` left bar, older ones a grey `rule` bar.
- The pane is 340px wide, always docked next to the grid (no overlay mode), read-only, and takes no focus of its own. With it open the grid hides its Line column; text columns are at least 200px each (grid at least 770px wide); a narrower window scrolls the grid sideways, header and rows together.
- The history route only reads. `Revision.text` is stored raw; the history shows the masked view the grid shows, and the raw text when the source no longer parses.
- Do not commit the change VNTextPatch makes to `tools/VNTextPatch/names.xml`. Do not push; ask the owner first.
- Commands: `cd backend && .venv/bin/python -m pytest`; `cd frontend && npm test`; `npm run lint`; `npm run build`; `npm run e2e`.

## Review Focus

Failure modes the spec implies but its test list does not name, most likely first. Each has its test in the task named.

1. Moving quickly with Alt+Down, a slow history reply for the previous line arrives last and must not replace the current line's history (Task 3).
2. The history request fails: the pane says so and still shows the location, preview and card (Task 6).
3. A line with many revisions (60 re-drafts): every entry renders, and the diff of two long texts keeps every word (Tasks 2 and 3).
4. An orphaned line is activated by a click (it has no textarea) and shows its history without a line number or textbox preview (Task 6).
5. A save of row A finishing after row B became active must not change the pane's copy (Task 6).

## File structure

- Create `backend/app/line_history.py`: the merge, no web or API imports.
- Modify `backend/app/api/lines.py`: the route, `character_id` on lines, `responses` leaves `detail`.
- Create `frontend/src/components/lines/diffWords.ts`, `LineHistory.tsx`, `LineInspector.tsx`, `CharacterCard.tsx`, each with a `.test` file (the inspector's tests live in `AllLinesPage.test.tsx`).
- Create `frontend/src/components/common/relativeTime.ts` (moved out of `NeedsDetail.tsx`).
- Modify `LineGrid.tsx`, `AllLinesPage.tsx`, `NeedsDetail.tsx`, `services/api.ts`, `types.ts`, `test/factories.ts`, `NeedsYou.test.tsx`.

---

### Task 1: The history route

**Files:**
- Create: `backend/app/line_history.py`
- Modify: `backend/app/api/lines.py` (add the route after `detail`, about line 210)
- Test: `backend/tests/api/test_lines_api.py`

**Interfaces:**
- Produces: `build_history(db: Session, line: Line, view: Callable[[str], str]) -> list[dict]` in `line_history.py`; each dict is `{"stage": str, "author": str, "action": str, "note": str | None, "text": str | None, "created_at": datetime}`.
- Produces: `GET /api/projects/{slug}/lines/{line_id}/history` returning `{"entries": [...]}`, 404 `line not found` for a missing line.

- [ ] **Step 1: Check the spec and this plan are committed**

Run: `git log --oneline -1 -- docs/superpowers/plans/2026-10-25-history-and-diff.md docs/superpowers/specs/2026-10-25-history-and-diff-design.md`
Expected: one commit, `docs: M2b spec and plan`. If there is none, commit both files with that message.

- [ ] **Step 2: Write the failing tests** in `test_lines_api.py`, using `client`, `project_slug`, `db_for`; the fixture's first line has source `[[T0]]「シロウ、下がって！」` and raw translation `[voice storage="s01"]"Get back!"` masks to `[[T0]]"Get back!"`. Add `from datetime import UTC, datetime`. Each test starts from `url = f"/api/projects/{project_slug}/lines/{id}/history"`.
  - `test_history_merges_a_response_with_its_revision`: add a `Revision(stage="draft", author="api:m", text='[voice storage="s01"]"Get back!"')`, flush, add an `AiResponse(action="translated", note="Kept the tag.", revision_id=rev.id)`. Entries equal exactly one `{stage: "draft", author: "api:m", action: "translated", note: "Kept the tag.", text: '[[T0]]"Get back!"'}` (compare those five keys), and `created_at` is present.
  - `test_history_response_without_revision_has_null_text`: an `AiResponse(action="kept", note="Fine.")` on line 0 gives `text is None`; the history of line 1 is `[]` (other lines' rows are not mixed in).
  - `test_history_human_edit_is_edited_and_discard_is_cleared`: PATCH line 0 with `[[T0]]"Back!"` then with `" \n[r] "`. Entries are `[cleared, edited]`: stage and author `human`, notes None, texts `""` and `[[T0]]"Back!"`.
  - `test_history_is_newest_first_and_a_response_beats_a_revision_at_the_same_time`: insert out of id order rows with explicit `created_at` (`datetime(2026, 10, 22, h, tzinfo=UTC)`); assert the order. Then a revision-only row and a response at the same `created_at`: the response entry comes first.
  - `test_history_text_is_raw_when_the_source_no_longer_parses`: add the draft revision from the first test, then `client.patch(f"/api/projects/{project_slug}", json={"parser_config": {**config, "skip_blocks": [["voice", "endvoice"]]}})` as `test_source_that_no_longer_parses_shows_raw_and_refuses_edit` does; the entry's `text` is the raw `[voice storage="s01"]"Get back!"`.
  - `test_history_of_a_missing_line_is_404` (`/lines/999999/history`).
  - `test_history_reads_only`: row counts of `Revision` and `AiResponse` and the line's `translation` and `status` are the same before and after a GET.

- [ ] **Step 3: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_lines_api.py -k history -v`
Expected: FAIL (404 or missing route for every case except the missing-line one, which passes by accident; keep it).

- [ ] **Step 4: Implement `build_history`** in `backend/app/line_history.py`: one entry per `AiResponse` of the line (its `text` from the revision named by `revision_id`, else None); one entry per `Revision` of the line that no response points at (action `edited`, or `cleared` when its text is empty, for stage `human`; `wrote` for any other stage; note None). `text` goes through `view`, except an empty text stays `""`. Sort newest first by `(created_at, 1 if from a response else 0, id)` descending.

- [ ] **Step 5: Implement the route** in `lines.py`: `history(line_id, ctx)` opens the session as `detail` does, loads the line with `_line`, builds `masked = _masked(line, parser_config(project))` and `view = (lambda t: t) if masked is None else (lambda t: mask_translation(t, masked))`, and returns `{"entries": build_history(db, line, view)}`.

- [ ] **Step 6: Run the tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_lines_api.py -v`
Expected: PASS, including the existing tests.

- [ ] **Step 7: Commit**

```bash
git add backend/app/line_history.py backend/app/api/lines.py backend/tests/api/test_lines_api.py
git commit -m "feat: per-line history route merging revisions and AI responses"
```

---

### Task 2: The word diff

**Files:**
- Create: `frontend/src/components/lines/diffWords.ts`
- Test: `frontend/src/components/lines/diffWords.test.ts`

**Interfaces:**
- Produces: `export type DiffPart = { kind: 'same' | 'del' | 'ins'; text: string }` and `export function diffWords(before: string, after: string): DiffPart[]`.

- [ ] **Step 1: Write the failing tests** (`diffWords(before, after)`; `join(parts, kinds)` below means concatenating the `text` of parts whose kind is in `kinds`):
  - identical text: `[{ kind: 'same', text: 'Senpai, late again?' }]`.
  - insert: `diffWords('late again?', "you're late again?")` has `ins` text `"you're "` and the rest `same`.
  - delete: the reverse gives a `del` part `"you're "`.
  - replace: `diffWords('Get back!', 'Get out!')` is `same 'Get '`, `del 'back!'`, `ins 'out!'` in that order (del before ins).
  - placeholder stays whole: `diffWords('[[T0]]"Get back!"', '[[T0]]"Get out!"')` gives `same '[[T0]]"Get '`, `del 'back!"'`, `ins 'out!"'`; and `diffWords('[[T0]]a', '[[T1]]a')` has `del '[[T0]]'` and `ins '[[T1]]'`, never half a placeholder.
  - empty after: one `del` part with all of `before`. Empty before: one `ins` part.
  - invariant on two 400-word texts (build them with a seeded word list, changing every 7th word): `join(parts, same+del) === before` and `join(parts, same+ins) === after`.

- [ ] **Step 2: Run to verify it fails**

Run: `cd frontend && npx vitest run src/components/lines/diffWords.test.ts`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement `diffWords`**: tokenize each text with `text.match(/\[\[T\d+\]\]|\s+|(?:(?!\[\[T\d+\]\])\S)+/g) ?? []`; take the longest common subsequence of the token arrays with the usual dynamic-programming table (lines are short, so O(n·m) is fine); walk it to emit parts, deleting before inserting at each change; merge neighbouring parts of the same kind. No dependency.

- [ ] **Step 4: Run to verify it passes**

Run: `cd frontend && npx vitest run src/components/lines/diffWords.test.ts`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/lines/diffWords.ts frontend/src/components/lines/diffWords.test.ts
git commit -m "feat: word diff that keeps tag placeholders whole"
```

---

### Task 3: The history list

**Files:**
- Create: `frontend/src/components/common/relativeTime.ts`, `frontend/src/components/lines/LineHistory.tsx`
- Modify: `frontend/src/services/api.ts`, `frontend/src/types.ts`, `frontend/src/components/needs/NeedsDetail.tsx` (import `relativeTime` from the new file; delete the local copy and its `RELATIVE` and `UNITS` constants; no other change here)
- Test: `frontend/src/components/lines/LineHistory.test.tsx`

**Interfaces:**
- Consumes: `diffWords` (Task 2); `MaskedText`; `stageOf` from `components/run/stages.ts`.
- Produces: `types.ts` `export interface HistoryEntry { stage: string; author: string; action: string; note: string | null; text: string | null; created_at: string }`; `api.ts` `export const getLineHistory = (slug: string, id: number) => request<{ entries: HistoryEntry[] }>('GET', \`${base(slug)}/lines/${id}/history\`)`; `relativeTime(iso: string): string` (the existing function, exported); `export function LineHistory(props: { slug: string; lineId: number; refresh?: unknown }): JSX.Element`, which fetches the history when `slug`, `lineId` or `refresh` changes and renders an `<ol aria-label="History">`.

- [ ] **Step 1: Write the failing tests** in `LineHistory.test.tsx`, with `vi.spyOn(api, 'getLineHistory')`:
  - an entry shows `Draft, agy-gemini, 2 days ago` (`created_at` two days back) and its note; the first `li` has class `border-indigo`, the others `border-rule`.
  - diff: entries (newest first) with texts `[[T0]]"Get out!"` and `[[T0]]"Get back!"`: the newest entry has a `del` element containing `back!"` and an `ins` element containing `out!"`; the oldest entry shows its text with no `del` or `ins`.
  - equal texts show plain text, no `del` or `ins`.
  - an entry with `text: null`, `action: 'kept'`, no note shows `Kept as is` and no note paragraph; `flagged` shows `Flagged`.
  - `text: ''` after an older text shows that older text as `del`; with no older text it shows `Translation cleared`.
  - an empty list shows `No history yet`; a rejected request shows `Could not load the history.`
  - `rerender` with a new `refresh` value calls `getLineHistory` again for the same line.
  - out of order (Review Focus 1): render `lineId` 1, `rerender` with `lineId` 2, resolve the request for 2 first and then for 1 (deferred promises); only line 2's entries are on screen.
  - 60 entries render 60 `listitem`s (Review Focus 3).

- [ ] **Step 2: Run to verify it fails**

Run: `cd frontend && npx vitest run src/components/lines/LineHistory.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Add the type, the api function and `relativeTime.ts`** exactly as under Produces.

- [ ] **Step 4: Implement `LineHistory`**: fetch in an effect with a `current` flag cleared on cleanup (as `NeedsDetail` does) so a late reply is dropped; each entry's first line is `${stageOf(stage).label}, ${author}, ${relativeTime(created_at)}`; then the note when present; then the text. A text entry diffs against the nearest older entry that has a text (`diffWords(older, text)`): `same` as `MaskedText`, `del` as `<del className="text-crimson">`, `ins` as `<ins className="text-moss underline underline-offset-2">`; plain when there is no older text or it is equal. A null text shows the action label (`kept` is `Kept as is`, `flagged` is `Flagged`, anything else the action capitalised). Entry bars: `border-l-2 pl-3`, `border-indigo` for the first entry and `border-rule` for the rest.

- [ ] **Step 5: Run to verify it passes, and that Needs you still passes**

Run: `cd frontend && npx vitest run src/components/lines src/components/needs`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add frontend/src
git commit -m "feat: LineHistory shows the per-line timeline with word diffs"
```

---

### Task 4: Needs you shows the history

**Files:**
- Modify: `backend/app/api/lines.py` (`detail`: drop the `responses` query and key), `backend/tests/api/test_lines_api.py` (`test_detail_has_context_responses_and_reasons`), `frontend/src/components/needs/NeedsDetail.tsx`, `frontend/src/types.ts` (remove `responses` from `LineDetail`; remove `AiResponseOut`), `frontend/src/test/factories.ts` (`detail()`), `frontend/src/components/needs/NeedsYou.test.tsx`

**Interfaces:**
- Consumes: `LineHistory` (Task 3).
- Produces: `GET .../detail` no longer has `responses`; `LineDetail` is `{ line, before, after, reasons }`.

- [ ] **Step 1: Update the tests first.**
  - Backend: rename the test to `test_detail_has_context_and_reasons`, keep its `AiResponse` setup out, and assert `"responses" not in d` beside the existing `before`, `after` and `reasons` assertions.
  - `NeedsYou.test.tsx`: add `beforeEach(() => { vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] }) })` so every existing test has a history. Replace the test "shows the agents' notes with stage, author and time" with `shows the history with stage, author and time`: `getLineHistory` returns one entry (`stage: 'draft'`, `author: 'gpt-x'`, `action: 'translated'`, `note: 'Tone is too formal'`, `text: 'Hi'`, `created_at` three minutes ago); the pane shows the note and `Draft, gpt-x, 3 minutes ago`. Add `re-translate fetches the history again`: after clicking Re-translate, `getLineHistory` has been called twice for the line.

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_lines_api.py -k detail -v` then `cd frontend && npx vitest run src/components/needs`
Expected: FAIL (`responses` still returned; no History section).

- [ ] **Step 3: Implement.** Backend: delete the `responses` query and key from `detail`. Frontend: in `NeedsDetail`, delete `Note`, `notes` and the `stageOf` and `AiResponseOut` imports; below the "Why it's here" block add `<Heading>History</Heading>` and `<LineHistory slug={slug} lineId={lineId} refresh={reads} />` (`reads` already changes after a re-translate and after a saved-with-errors edit). Remove `responses` from `LineDetail`, delete `AiResponseOut`, and drop `responses: []` from `detail()` in `factories.ts`.

- [ ] **Step 4: Run everything that touched these files**

Run: `cd backend && .venv/bin/python -m pytest` then `cd frontend && npm test && npm run lint && npm run build`
Expected: PASS (the build confirms nothing still reads `responses`).

- [ ] **Step 5: Commit**

```bash
git add backend frontend
git commit -m "feat: Needs you shows the line history, detail drops responses"
```

---

### Task 5: The grid reports the active line

**Files:**
- Modify: `frontend/src/components/lines/LineGrid.tsx`
- Test: `frontend/src/components/lines/LineGrid.test.tsx`

**Interfaces:**
- Produces: new optional `LineGridProps`: `activeId?: number | null` (that row gets `aria-current="true"`, the `bg-indigo-tint` background and an `indigo` left bar); `compact?: boolean` (no Line column); `onActivate?: (line: LineOut) => void` (a row got focus, or was clicked); `onLineChange?: (line: LineOut) => void` (called with every line the grid replaces: save, approve, discard, re-translate).

- [ ] **Step 1: Write the failing tests** (use the existing `renderGrid` helper, extended to take these props):
  - focusing a row's English box calls `onActivate` with that line; `Alt+ArrowDown` from row 0 calls it with row 1's line.
  - clicking an orphaned row's Japanese text (it has no textarea) calls `onActivate` with that line.
  - `activeId` marks only that row with `aria-current="true"`.
  - a save (type, blur) calls `onLineChange` with the line `editLine` returned; `Alt+R` calls it with the line `retranslateLine` returned.
  - `compact` hides the `Line` column header and the ordinal and file path cells; without it they show.
  - existing tests still pass unchanged.

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/lines/LineGrid.test.tsx`
Expected: the new tests FAIL, the old ones pass.

- [ ] **Step 3: Implement.**
  - Row container: add `onFocusCapture` and `onClick` that call `onActivate(line)` when the row's line is loaded.
  - Wrap `replace` once (`const replaceLine = (line) => { replace(line); onLineChange?.(line) }`) and use it at all four call sites.
  - Columns: `COLUMNS_FULL` stays as today; `COLUMNS_COMPACT` is `grid grid-cols-[120px_minmax(200px,1fr)_minmax(200px,1fr)_170px] gap-x-4`. `RowCells` and the header skip the Line cell when `compact`.
  - Every row and the header get `border-l-[3px]` (`border-l-indigo` when active, else `border-l-transparent`) and `pl-[13px] pr-4` instead of `px-4`, so columns do not shift when a row becomes active.
  - Sideways scroll: wrap the header and the vertical scroller in one `overflow-x-auto` element whose child has `min-w-[770px]` when `compact` (and no minimum otherwise); the vertical scroller stays the inner element. jsdom has no layout, so this part is checked in Task 7's field check.

- [ ] **Step 4: Run to verify they pass**

Run: `cd frontend && npm test -- src/components/lines`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/lines
git commit -m "feat: LineGrid reports the active line and can hide its Line column"
```

---

### Task 6: The inspector pane on All lines

**Files:**
- Create: `frontend/src/components/lines/LineInspector.tsx`
- Modify: `frontend/src/pages/AllLinesPage.tsx`
- Test: `frontend/src/pages/AllLinesPage.test.tsx`

**Interfaces:**
- Consumes: `LineGrid` props (Task 5), `LineHistory` (Task 3), `MessageWindow`.
- Produces: `export function LineInspector(props: { slug: string; line: LineOut; onClose: () => void }): JSX.Element`, an `<aside aria-label="Line inspector">` 340px wide with a `rule` left border, scrolling on its own. Top to bottom: `${file_path}, line ${ordinal}, ${line_type}` (no `line N` for an orphaned line, as `NeedsDetail` does) and a close button (`aria-label="Close inspector"`, a lucide `X`); `MessageWindow speaker={line.speaker_raw} preview={line.preview}` (not for an orphaned line); a `History` heading and `<LineHistory slug lineId={line.id} refresh={line} />`. Task 7 adds the card.

- [ ] **Step 1: Write the failing tests** in `AllLinesPage.test.tsx` (stub `getLines`, `getFiles`, `getLineHistory`, `editLine`, `retranslateLine`; copy the viewport spies and the router and Outlet wrapper from `LineGrid.test.tsx`, extracting them to `src/test/` if both files use them; the existing filter test must still pass):
  - no `Line inspector` until a row's English box is focused; then it shows the file, line number and the history for that line id.
  - `Alt+ArrowDown` moves the pane to the next line (`getLineHistory` called with its id).
  - focusing the Search box keeps the pane on its line.
  - the close button hides it; focusing a row opens it again.
  - the `Line` column header is gone while it is open and back after closing.
  - after a save (type, blur), `getLineHistory` is called again for the same id; after `Alt+R` with `retranslateLine` returning a line with identical text, it is called again (a new copy, not a changed text, triggers the fetch).
  - a filter change that makes `getLines` return nothing leaves the pane on its line with its history.
  - Review Focus 2: `getLineHistory` rejects; the pane shows `Could not load the history.` and still shows the location and the textbox preview.
  - Review Focus 4: an orphaned row (`status: 'orphaned'`, no textarea) is clicked; the pane opens with no `line N` and no preview, and the history is requested.
  - Review Focus 5: row 0 is active and has unsaved text; clicking row 1's Approve button makes row 1 active, then row 0's save resolves; the pane still shows row 1's location.

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/pages/AllLinesPage.test.tsx`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement `LineInspector`** as under Produces.

- [ ] **Step 4: Wire `AllLinesPage`.** State: `active: LineOut | null` and `open: boolean`. `onActivate = (line) => { setActive(line); setOpen(true) }`. `onLineChange = (line) => setActive((prev) => (prev?.id === line.id ? line : prev))` (never write another line's copy into the pane). Replace the grid wrapper with a flex row: the grid in `min-w-0 flex-1` with `activeId={open ? active?.id ?? null : null}` and `compact={open && active !== null}`, then `<LineInspector>` when both are set (`onClose={() => setOpen(false)}`). The active copy stays when the grid drops the line (a filter change).

- [ ] **Step 5: Run to verify they pass**

Run: `cd frontend && npm test && npm run lint && npm run build`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add frontend/src
git commit -m "feat: line inspector pane on All lines"
```

---

### Task 7: The character card, final checks and docs

**Files:**
- Create: `frontend/src/components/lines/CharacterCard.tsx`, `CharacterCard.test.tsx`
- Modify: `backend/app/api/lines.py` (`line_outs`: add `"character_id": line.character_id`), `backend/tests/api/test_lines_api.py`, `frontend/src/types.ts` (`LineOut.character_id: number | null`), `frontend/src/test/factories.ts` (`line()`: `character_id: null`), `LineInspector.tsx` (optional `character?: CharacterOut` prop), `AllLinesPage.tsx`, `AllLinesPage.test.tsx`, `AGENTS.md`, `docs/superpowers/plans/2026-10-23-master-plan.md`, the spec's status line

**Interfaces:**
- Produces: `export function CharacterCard(props: { slug: string; character: CharacterOut }): JSX.Element`.

- [ ] **Step 1: Write the failing tests.**
  - Backend `test_lines_carry_character_id`: set `Line.character_id` on line 0 through `db_for`; `GET /lines` returns that id for it and `None` for line 1.
  - `CharacterCard.test.tsx` (inside a `MemoryRouter`): shows `name_en` as the heading (falls back to `name_jp` when `name_en` is empty), `Name box` only when `speaker_en` is set, `Gender` and `Style` (`personality_prompt`) only when set, and an `Edit in Settings` link to `/p/s/settings`.
  - `AllLinesPage.test.tsx` (add a `getCharacters` stub to every test there): a row with `character_id: 5` shows that character's card in the pane; a row with `character_id: null` shows none; `getCharacters` rejecting shows no card and the pane still works; `getCharacters` is called once however many rows are activated.

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_lines_api.py -k character -v` then `cd frontend && npx vitest run src/components/lines/CharacterCard.test.tsx src/pages/AllLinesPage.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implement.** `CharacterCard` is a heading and a `dl` in the style of the mockup (labels `text-meta text-muted`). `AllLinesPage` loads `getCharacters(slug)` once in an effect, keeping `[]` on failure, and passes `characters.find((c) => c.id === line.character_id)` to `LineInspector`, which renders the card below the History when it is defined.

- [ ] **Step 4: Run every suite**

Run: `cd backend && .venv/bin/python -m pytest`; `cd frontend && npm test && npm run lint && npm run build && npm run e2e`
Expected: all PASS; note the new test counts.

- [ ] **Step 5: Commit the feature**

```bash
git add backend frontend
git commit -m "feat: character card in the line inspector"
```

- [ ] **Step 6: Stop for the owner's D.C.5 field check.** Report the branch is ready. The owner restarts the server on Windows and checks, with the spec's Done-when lines: a G1-accepted line (one draft entry with its note), one of the 138 early re-drafts (two drafts with a diff), one of the 24 hand-reviewed lines (a human entry), an orphaned line, a narration line (no card), and a window narrower than about 1320px (the grid scrolls sideways, State column reachable). Do not go on until the owner reports.

- [ ] **Step 7: After the check passes, update the docs.** Spec status line to `Built`; M2b in the master plan marked done with the date; `AGENTS.md`: M2b under Done, M2c as Next, refreshed test counts and, if the check found any, new limits.

```bash
git add docs AGENTS.md
git commit -m "docs: M2b done, field-checked on D.C.5"
```
