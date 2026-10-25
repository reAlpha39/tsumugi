# UI redesign U1d2: History, git style Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A line's History reads like a git log: a graph with one dot per entry, a header with title, `Current` tag, row stat, id and chevron, a second line with stage, author and time, and a unified row diff with the changed words highlighted; the newest entry is open, the others collapsed.

**Architecture:** The history route gives every entry an `id`. In the browser two pure modules do the thinking: `diffRows` (a unified diff over rows, with word highlights for paired rows) and `historyModel` (title, dot tone, `Current`, what each entry is compared with, the stat). `HistoryDiff` draws one diff, `HistoryEntryItem` draws one entry (graph, header button, second line, body) and `LineHistory` keeps its M2b job (fetch by line id, drop late replies, the failure message, refetch when the line object changes) plus the user's open and closed choices.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; React 19, TypeScript, Tailwind 4, Lucide, Vitest, Testing Library, Playwright. No new dependency.

**Spec:** `docs/superpowers/specs/2026-10-25-ui-redesign-design.md`, section 2.6 (read the whole document first; it wins over `2026-10-25-ui-redesign-mock.html`, whose `.gl`, `.gc`, `.gh`, `.gm`, `.gn`, `.df`, `.ln` CSS and `histHtml` and `diffHtml` functions are the visual reference). Also read `docs/superpowers/specs/2026-10-25-history-and-diff-design.md` and `docs/superpowers/plans/2026-10-25-history-and-diff.md`: the History restyled here was built by that plan. This plan is **U1d2**, the second half of part U1d (U1d1, Needs you, is `2026-10-25-ui-redesign-u1d1-needs-you.md`).

**Relies on U1a, U1b and U1d1** (public contracts only): the token utilities of spec 2.1 (`bg-surface`, `bg-indigo-solid`, `bg-indigo-tint`, `border-indigo-solid`, `border-moss`, `border-crimson`, `text-moss`, `text-moss-ink`, `bg-moss-tint`, `text-crimson`, `bg-crimson-tint`, `bg-del-strong`, `bg-add-strong`, `text-muted`, `text-ink`, `border-rule`, `bg-rule`, `rounded-control`, `rounded-window`) and `Pill` (`{ tone?: 'neutral' | 'indigo' | 'moss' | 'ochre' | 'crimson'; icon?: LucideIcon; className?: string; children: ReactNode }`). U1b's All lines inspector (360px, 12px side padding) and U1d1's Needs you detail body both render `LineHistory` with the props it has today; nothing here changes them.

## Global Constraints

- Every subagent runs on sonnet (owner rule, 2026-10-23). No new dependency; `diffWords` stays the word tokenizer (placeholders `[[Tn]]` kept whole) and `diffWords.ts` is not edited.
- Tests first (RED, GREEN, refactor); every new branch has a passing and a failing test. Immutable updates, small files, errors handled explicitly. Commit messages `<type>: <description>`. Do not commit `tools/VNTextPatch/names.xml`. Do not push.
- Commands: `cd backend && .venv/bin/python -m pytest`; `cd frontend && npm test`, `npm run lint`, `npm run build`, `npm run e2e`.
- Look (spec 2.1): IBM Plex Sans, sentence case, no all-caps, no shadows, no gradients, 1px `rule` borders, Lucide icons at 1.75 stroke. Colours only through the token utilities: never `bg-indigo` as a fill (use `bg-indigo-solid`), never `text-ochre`, never a hex in a component (the guard tests in `frontend/src/styles/guards.test.ts` fail the build); inline `style` colours only through `var(--name)`. Every text and background pair at least 4.5:1 in both themes. The diff block is `rounded-window` (8px).
- History values (spec 2.6, verbatim):
  - An entry is a commit: a graph runs down the left, one dot per entry joined by a 2px line. Dot: indigo ring for an agent entry (stage other than `human`), moss ring for a human one, crimson ring for a clear; the newest entry that has text is a filled indigo dot and carries a `Current` tag. If the line's text is empty now, no entry is Current.
  - Header line: the title, the `Current` tag, the stat (`+1` in moss, `−1` in crimson), then on the right the id and a chevron. Titles: translated "Translated", edited "Edited", cleared "Cleared", wrote "Wrote", kept "Kept as is", flagged "Flagged"; any other action is shown capitalised.
  - Second line: the stage in bold, the author, the relative time (the exact time on hover), separated by a middle dot. A human entry has no author part. Body: the note, when there is one, below the second line.
  - Diff: a bordered block, a unified diff over the text's rows (split on line breaks): a removed row has a `−` gutter, an added row a `+`, an unchanged row is muted with an empty gutter. Within a changed row pair the changed words have a background (`bg-del-strong` removed, `bg-add-strong` added). No strike-through or underline. The stat counts removed and added rows: a one-row change is `+1 −1`, a first text `+n`, a clear `−n`.
  - Compared with: the nearest older entry that has non-empty text, skipping clears. A first text has only `+` rows. A clear shows no diff body. A text equal to the one it is compared with shows "No change" and no diff.
  - Open and closed: the newest entry is open, the others collapsed to the header and second line. The header is a button with `aria-expanded`; Enter and Space toggle it.
  - Ids: `#` and the entry's id; the only monospace in History, 11px, muted.
- The minus sign is the true minus U+2212 (`−`, written `−` in code and tests), never a hyphen.
- Kept from M2b: newest first, fetch by line id, a late reply for another line is dropped, `Could not load the history.`, `No history yet`, a refetch whenever `slug`, `lineId` or `refresh` changes, `relativeTime`, 60 revisions render 60 list items, an orphaned line still shows its history.

## Review Focus

Failure modes the spec implies but its test list does not name, most likely first. Each has its test in the task named.

1. New history arrives after a save, an approve or a re-translate (the line object changes, so the list is refetched): the user's open and closed choices must survive, the new newest entry opens, `Current` moves to it, and focus stays on the header the user used (Task 6). A switch to another line drops the choices.
2. Line endings: a text that differs only by CR LF versus LF is "No change", never a diff of unchanged rows; a blank row in the middle of a text stays a row (Tasks 2 and 3).
3. Clears at the edges: a clear with nothing before it, or right after another clear, removed nothing, so it shows no stat, no diff and no "No change" (Task 3). A draft after a clear is compared with the draft before it (Tasks 3 and 6).
4. An entry with no text (kept, flagged) that is the newest: it is not Current, the Current mark stays on the newest entry with text, and the diffs skip it (Tasks 3 and 5).
5. A long row with no break points (a URL, a run of Japanese the draft left untranslated) in the 336px pane must wrap, not widen the pane (Task 4).

Also pinned: two AiResponse rows that point at one revision still get distinct ids (Task 1).

## File structure

- Modify `backend/app/line_history.py` (the `id`) and `backend/tests/api/test_lines_api.py`.
- Modify `frontend/src/types.ts` (`HistoryEntry.id`), `frontend/src/test/factories.ts` (`historyEntry`), `frontend/src/components/common/relativeTime.ts` (`exactTime`) and create `relativeTime.test.ts` beside it.
- Create in `frontend/src/components/lines/`: `diffRows.ts` and `.test.ts`, `historyModel.ts` and `.test.ts`, `HistoryDiff.tsx` and `.test.tsx`, `HistoryEntryItem.tsx` and `.test.tsx`.
- Modify `LineHistory.tsx` and `LineHistory.test.tsx` (same folder), `frontend/src/components/needs/NeedsYou.test.tsx`, `frontend/src/pages/AllLinesPage.test.tsx`, `frontend/src/styles/contrast.test.ts` (four pairs).
- Docs: the spec (section 2.6 only; the Status line is changed only by U1e2), the M2b spec (one note), the master plan, `AGENTS.md`.

---

### Task 1: An `id` on every history entry

**Files:**
- Modify: `backend/app/line_history.py`, `frontend/src/types.ts` (`HistoryEntry`, line 313), `frontend/src/test/factories.ts`
- Modify (add `id` to inline entries): `frontend/src/components/lines/LineHistory.test.tsx` (`makeEntry`), `frontend/src/components/needs/NeedsYou.test.tsx` (the `getLineHistory` mock with `created_at`), `frontend/src/pages/AllLinesPage.test.tsx` (every `getLineHistory` mock with `created_at`; find them with `grep -n created_at`)
- Test: `backend/tests/api/test_lines_api.py`

**Interfaces:**
- Produces: every dict of `build_history` has `"id": str`: for an entry whose revision exists, `str(revision.id)` (a response with a revision, or a revision with no response); for an entry with no revision (a kept or flagged `AiResponse`), `f"a{response.id}"`. If a second `AiResponse` points at a revision an earlier one (lower id) already took, it gets `f"a{response.id}"` too, so ids are unique among a line's entries and stay stable when rows are added.
- Produces: `HistoryEntry` in `types.ts` gains `id: string` as its first field. `historyEntry(overrides: Partial<HistoryEntry> = {}): HistoryEntry` in `factories.ts`: defaults `id` a fresh decimal string from a module counter, `stage: 'draft'`, `author: 'agy-gemini'`, `action: 'translated'`, `note: null`, `text: 'Initial draft'`, `created_at: '2026-10-25T01:00:00Z'`; tests that need a given id pass `id`.

- [ ] **Step 1: Write the failing tests** in `test_lines_api.py` (fixtures `client`, `project_slug`, `db_for`; add `db_for` to the signatures that lack it):
  - In `test_history_merges_a_response_with_its_revision`: keep `rev_id = rev.id` after the flush and assert `e["id"] == str(rev_id)` and `isinstance(e["id"], str)`.
  - In `test_history_response_without_revision_has_null_text`: keep the response's id after the commit and assert `entries0[0]["id"] == f"a{resp_id}"`.
  - In `test_history_human_edit_is_edited_and_discard_is_cleared`: after the two PATCHes read the line's `Revision` ids ordered by id inside `db_for`; assert `edited["id"] == str(revs[0].id)` and `cleared["id"] == str(revs[1].id)`.
  - New `test_history_ids_are_distinct_strings_and_stable`: on one line add a draft response with its revision, a `kept` response with no revision, and PATCH a human edit. Two GETs return the same ids in the same order, and the ids are `{str(draft_rev.id), f"a{kept.id}", str(human_rev.id)}` (a set of 3).
  - New `test_history_ids_stay_distinct_when_two_responses_share_a_revision`: one revision, two `AiResponse` rows with that `revision_id` (`translated` at `datetime(2026, 10, 22, 10, tzinfo=UTC)`, `flagged` at 11:00). Entries are newest first: ids `[f"a{second.id}", str(rev.id)]`, both texts equal the revision's masked text.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_lines_api.py -k history -v`
Expected: FAIL (`KeyError: 'id'`).

- [ ] **Step 3: Implement the `id` in `build_history`.** Read the responses ordered by `AiResponse.id`; keep a `set` of revision ids already used by a response entry; put `"id"` first in each entry dict. Update the docstring to say what the id is.

- [ ] **Step 4: Add the type, the factory and the test data.** `HistoryEntry.id: string`; `historyEntry` as under Produces (import `HistoryEntry` into `factories.ts`). In `LineHistory.test.tsx` make `makeEntry(overrides)` return `historyEntry({ text: 'Some translation', created_at: new Date().toISOString(), ...overrides })`; in `NeedsYou.test.tsx` and `AllLinesPage.test.tsx` replace each inline entry with `historyEntry({ ...the fields that test sets })` (the AllLinesPage ones use the defaults, changing only `text` where it is not `'Initial draft'`).

- [ ] **Step 5: Run everything**

Run: `cd backend && .venv/bin/python -m pytest` then `cd frontend && npm test && npm run lint && npm run build`
Expected: PASS (the frontend tests still pass because the old `LineHistory` ignores `id`).

- [ ] **Step 6: Commit**

```bash
git add backend/app/line_history.py backend/tests/api/test_lines_api.py frontend/src
git commit -m "feat: history entries carry an id"
```

---

### Task 2: The row diff

**Files:**
- Create: `frontend/src/components/lines/diffRows.ts`
- Test: `frontend/src/components/lines/diffRows.test.ts`

**Interfaces:**
- Consumes: `diffWords`, `DiffPart` from `./diffWords` (unchanged).
- Produces: `export type RowKind = 'same' | 'del' | 'add'`; `export interface DiffRow { kind: RowKind; text: string; words: DiffPart[] | null }` (`words` is set only on a changed row that has a partner in a change run: parts of kind `same` and `del` on a `del` row, `same` and `ins` on an `add` row; `null` otherwise); `export interface RowDiff { rows: DiffRow[]; added: number; removed: number }` (counts of `add` and `del` rows); `export function splitRows(text: string): string[]` (split on `/\r\n|\r|\n/`, so `''` is `['']` and `'a\n\nb'` is `['a', '', 'b']`); `export function diffRows(before: string | null, after: string): RowDiff` (`before` null means a first text: every row of `after` is an `add` row with `words: null`).

- [ ] **Step 1: Write the failing tests** (`describe('diffRows')`, test names as given):
  - `splitRows`: `'a\r\nb\rc\nd'` gives `['a', 'b', 'c', 'd']`; `''` gives `['']`; `'a\n\nb'` gives `['a', '', 'b']`.
  - `a first text is all additions`: `diffRows(null, 'a\n\nb')` has three `add` rows with texts `'a'`, `''`, `'b'`, every `words` null, `added` 3, `removed` 0.
  - `a one-row change is a removed and an added row with their words`: `diffRows('Get back!', 'Get out!')` rows are `{ kind: 'del', text: 'Get back!', words: [{ kind: 'same', text: 'Get ' }, { kind: 'del', text: 'back!' }] }` then `{ kind: 'add', text: 'Get out!', words: [{ kind: 'same', text: 'Get ' }, { kind: 'ins', text: 'out!' }] }`; `added` 1, `removed` 1.
  - `placeholders stay whole in the words`: `diffRows('[[T0]]a', '[[T1]]a')` del words `[{ kind: 'del', text: '[[T0]]' }, { kind: 'same', text: 'a' }]`, add words `[{ kind: 'ins', text: '[[T1]]' }, { kind: 'same', text: 'a' }]`.
  - `an unchanged row stays between the changed ones as context`: `diffRows('One\nTwo\nThree', 'One\nTwo more\nThree')` kinds `same, del, add, same`; the first and last rows have `words` null; the del row's words are `[{ kind: 'same', text: 'Two' }]` and the add row's `[{ kind: 'same', text: 'Two' }, { kind: 'ins', text: ' more' }]`; `added` 1, `removed` 1.
  - `a row added at the end and a row removed in the middle have no words`: `diffRows('One', 'One\nTwo')` kinds `same, add`, `added` 1, `removed` 0, the add row's `words` null; `diffRows('a\nb\nc', 'a\nc')` kinds `same, del, same`, `removed` 1, the del row's `words` null.
  - `rows are paired in order inside a change run`: `diffRows('x\na\nb', 'x\nc')` gives `[kind, text, words !== null]` of `['same', 'x', false]`, `['del', 'a', true]`, `['del', 'b', false]`, `['add', 'c', true]`; `diffRows('x\na', 'x\nb\nc')` gives `['same', 'x', false]`, `['del', 'a', true]`, `['add', 'b', true]`, `['add', 'c', false]`.
  - `line endings do not make a change` (Review Focus 2): `diffRows('a\r\nb', 'a\nb')` has two `same` rows, `added` 0, `removed` 0.
  - `the rows reproduce both texts`: for the pairs `('a\nb\nc', 'c\nb\na')`, `('one\ntwo', 'one\n\ntwo\nthree')`, `('x', 'x')` and `('p\nq', 'r')`: the texts of the `same` and `del` rows joined by `'\n'` equal `splitRows(before).join('\n')`, and those of the `same` and `add` rows equal `splitRows(after).join('\n')`.

- [ ] **Step 2: Run to verify it fails**

Run: `cd frontend && npx vitest run src/components/lines/diffRows.test.ts`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement** `splitRows` and `diffRows` in `diffRows.ts`. Take the longest common subsequence of the two row arrays with the usual dynamic-programming table (its own small table; do not touch `diffWords.ts`), walking it with a removal before an addition at a tie; collect each run of consecutive changed rows; emit a run's removed rows first, then its added rows; pair the k-th removed row with the k-th added row of the run and give each pair `words` from `diffWords(removed, added)` (the removed row keeps that result's `same` and `del` parts, the added row its `same` and `ins` parts); every other row has `words: null`.

- [ ] **Step 4: Run to verify it passes, then lint**

Run: `cd frontend && npx vitest run src/components/lines/diffRows.test.ts && npm run lint`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/lines/diffRows.ts frontend/src/components/lines/diffRows.test.ts
git commit -m "feat: unified row diff with word highlights for paired rows"
```

---

### Task 3: The history model

**Files:**
- Create: `frontend/src/components/lines/historyModel.ts`
- Test: `frontend/src/components/lines/historyModel.test.ts`

**Interfaces:**
- Consumes: `HistoryEntry` (Task 1), `diffRows`, `splitRows`, `RowDiff` (Task 2).
- Produces: `export type DotTone = 'agent' | 'human' | 'clear'`; `export type Change = { kind: 'none' } | { kind: 'cleared'; removed: number } | { kind: 'same' } | { kind: 'diff'; diff: RowDiff }`; `export interface EntryView { entry: HistoryEntry; title: string; tone: DotTone; isCurrent: boolean; change: Change }`; `export function entryTitle(action: string): string`; `export function describeHistory(entries: HistoryEntry[]): EntryView[]` (entries newest first in, views in the same order and `entry` the same object); `export function statOf(view: EntryView): { added: number; removed: number }` (a `diff` gives its counts, a `cleared` gives `{ added: 0, removed }`, anything else zeros).
- Rules in `describeHistory`: `tone` is `clear` when `entry.text === ''`, else `human` when `entry.stage === 'human'`, else `agent`. `isCurrent` is true only for the newest entry whose `text` is not null, and only when that text is not `''`. `change`: `text === null` is `none`; `text === ''` is `cleared` with `removed` = the number of rows of the text just before it (the nearest older entry whose text is not null), `0` when that text is `''` or there is none; a non-empty text is compared with the nearest older non-empty text (clears and null-text entries skipped): with none it is `diff` from `diffRows(null, text)`, else `diffRows(older, text)` and, when that has `added === 0 && removed === 0`, `same`, else `diff`. One pass from the oldest entry up, remembering `lastText` and `lastNonEmpty`, does it.

- [ ] **Step 1: Write the failing tests** (`e = historyEntry` from factories; entries newest first; `texts` lists below are the entries' `text`):
  - `entryTitle`: `translated` is `Translated`, `edited` `Edited`, `cleared` `Cleared`, `wrote` `Wrote`, `kept` `Kept as is`, `flagged` `Flagged`, `rewrote` `Rewrote`, `fixed` `Fixed`, `''` is `''`.
  - `tone`: `e({ stage: 'draft' })` and `e({ stage: 'qc', author: 'rule' })` are `agent`; `e({ stage: 'human', author: 'human', action: 'edited' })` is `human`; `e({ stage: 'human', text: '' })` and `e({ stage: 'draft', text: '' })` are `clear`; `e({ stage: 'review', action: 'kept', text: null })` is `agent`.
  - `Current`: `[]` gives `[]`; texts `['B', 'A']` give `isCurrent` `[true, false]`; `[null (kept), 'A']` give `[false, true]` (Review Focus 4); `['', 'A']` give `[false, false]` (the line is empty now); `['C', '', 'A']` give `[true, false, false]`; `[null]` gives `[false]`.
  - `a first text is a diff of additions`: `['Hi\nthere']` gives `change.kind === 'diff'`, every row `add`, `statOf` `{ added: 2, removed: 0 }`.
  - `an edit is a diff against the older text`: `['Get out!', 'Get back!']`: entry 0 is `diff` with `statOf` `{ added: 1, removed: 1 }` and its first row is `del` with text `Get back!`; entry 1 is the first text.
  - `a draft after a clear is compared with the draft before it` (Review Focus 3): `['Get out!', '', 'Get back!']`: entry 0 is a `diff` whose rows are `del 'Get back!'` then `add 'Get out!'`; entry 1 is `{ kind: 'cleared', removed: 1 }`; entry 2 the first text.
  - `a clear removes the rows of the text before it`: `['', 'a\nb']` entry 0 is `{ kind: 'cleared', removed: 2 }`, `statOf` `{ added: 0, removed: 2 }`.
  - `a clear with nothing before it, or after another clear, removed nothing`: `['']` and `['', '', 'a']`: entry 0 of the first, and entry 0 of the second, are `{ kind: 'cleared', removed: 0 }` with `statOf` zeros; entry 1 of the second is `{ kind: 'cleared', removed: 1 }`.
  - `a draft after a clear with nothing before it is a first text`: `['A', '']` entry 0 is a `diff` of `add` rows only.
  - `an equal text is No change`: `['Same', 'Same']`: entry 0 is `{ kind: 'same' }`; and `['A', '', 'A']` entry 0 is `{ kind: 'same' }` (compared with the draft before the clear).
  - `line endings do not make a change` (Review Focus 2): `['a\nb', 'a\r\nb']` entry 0 is `{ kind: 'same' }`.
  - `an entry with no text has no change and is skipped by the diffs` (Review Focus 4): `['B', null, 'A']`: entry 1 is `{ kind: 'none' }` with `statOf` zeros; entry 0 diffs against `A`.
  - `the views keep the entries` : `describeHistory(list).map((v) => v.entry)` equals `list` element by element (`toBe`).

- [ ] **Step 2: Run to verify it fails**

Run: `cd frontend && npx vitest run src/components/lines/historyModel.test.ts`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement** `entryTitle`, `describeHistory` and `statOf` as under Interfaces. `entryTitle` maps the six actions, else capitalises the first letter (`''` stays `''`).

- [ ] **Step 4: Run to verify it passes, then lint**

Run: `cd frontend && npx vitest run src/components/lines/historyModel.test.ts && npm run lint`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/lines/historyModel.ts frontend/src/components/lines/historyModel.test.ts
git commit -m "feat: history model with titles, Current, compare rule and stats"
```

---

### Task 4: The diff block

**Files:**
- Create: `frontend/src/components/lines/HistoryDiff.tsx`
- Test: `frontend/src/components/lines/HistoryDiff.test.tsx`
- Modify: `frontend/src/styles/contrast.test.ts`

**Interfaces:**
- Consumes: `RowDiff`, `DiffRow` (Task 2), `MaskedText`.
- Produces: `export function HistoryDiff(props: { diff: RowDiff }): JSX.Element`. A `div role="group" aria-label="Changes"` with classes `mt-2 overflow-hidden rounded-window border border-rule text-body`, holding one `div` per row with `data-kind={row.kind}`, classes `grid grid-cols-[24px_1fr] py-1 pr-2.5` plus: `add` `bg-moss-tint`, `del` `bg-crimson-tint`, `same` `text-muted`. Each row has two children: the gutter `span` (`text-center font-semibold`; `add` shows `+` with `text-moss-ink`, `del` shows `−` with `text-crimson`, `same` is empty) and the text `span` (`min-h-5 min-w-0 whitespace-pre-wrap break-words`). A row with `words` renders each part through `MaskedText`; a part of kind `del` or `ins` is wrapped in `<mark className="rounded-sm bg-del-strong px-px text-inherit">` (`del`) or `bg-add-strong` (`ins`); `same` parts are plain. A row without `words` renders `MaskedText` of its `text`. No `del`, `ins`, `line-through` or `underline` anywhere.

- [ ] **Step 1: Write the failing tests** (rows come from the real `diffRows`; the row elements are `container.querySelectorAll('[data-kind]')`):
  - `a changed row pair`: `diffRows('Get back!', 'Get out!')`: the group `Changes` has two rows `del`, `add`; the del row has `bg-crimson-tint`, gutter text `−` with `text-crimson`, one `mark` with text `back!` and class `bg-del-strong`; the add row has `bg-moss-tint`, gutter `+` with `text-moss-ink`, one `mark` with text `out!` and class `bg-add-strong`; the text cell of the del row reads `Get back!`.
  - `an unchanged row is muted context with an empty gutter`: `diffRows('One\nTwo\nThree', 'One\nTwo more\nThree')`: kinds `same, del, add, same`; the `same` rows have `text-muted`, an empty gutter (`textContent === ''`), no `mark`, and neither tint class.
  - `rows without a partner have no highlight`: `diffRows(null, 'Hi')` and `diffRows('One', 'One\nTwo')`: the added `Two` row and the `Hi` row have no `mark`.
  - `placeholders stay whole`: `diffRows('[[T0]]a', '[[T1]]a')`: the del row's `mark` has `textContent` `[[T0]]` and holds one `.font-mono` chip; the add row's `mark` `[[T1]]`; the `a` is outside both marks.
  - `an empty row keeps its height`: `diffRows(null, 'a\n\nb')`: the middle row's text cell has `min-h-5`.
  - `a long unbroken row wraps` (Review Focus 5): every text cell has `whitespace-pre-wrap` and `break-words` and the cell has `min-w-0`.
  - `no strike-through, no underline`: the markup has no `del` or `ins` element and no `line-through` or `underline` class.
  - `the block is bordered and rounded`: the group has `rounded-window`, `border-rule` and `overflow-hidden`.

- [ ] **Step 2: Run to verify it fails**

Run: `cd frontend && npx vitest run src/components/lines/HistoryDiff.test.tsx`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement `HistoryDiff`** as under Produces.

- [ ] **Step 4: Add the new colour pairs** to the pair list in `frontend/src/styles/contrast.test.ts` (U1a's file; one entry per pair in its own style, both themes, at least 4.5): `ink/crimson-tint`, `ink/moss-tint`, `ink/del-strong`, `ink/add-strong`, and, for the reason bars of U1d1 and the failure cards of U1e2 (no other part adds them), `ink/why`, `ink/need-why`, `ink/bad-why`, `muted/why`, `muted/need-why`, `muted/bad-why`. Measured: the lowest of the History pairs is 6.99 (dark, `ink/add-strong`) and the lowest of the other six is 5.02 (light, `muted/bad-why`); `crimson/crimson-tint`, `moss-ink/moss-tint`, `muted/surface`, `moss/surface` and `crimson/surface`, which History also uses, are already in the list.

- [ ] **Step 5: Run to verify they pass, then lint**

Run: `cd frontend && npx vitest run src/components/lines/HistoryDiff.test.tsx src/styles && npm run lint`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/lines/HistoryDiff.tsx frontend/src/components/lines/HistoryDiff.test.tsx frontend/src/styles/contrast.test.ts
git commit -m "feat: HistoryDiff unified row diff block"
```

---

### Task 5: One history entry: graph, header, second line, body

**Files:**
- Create: `frontend/src/components/lines/HistoryEntryItem.tsx`, `frontend/src/components/common/relativeTime.test.ts`
- Modify: `frontend/src/components/common/relativeTime.ts` (add `exactTime`)
- Test: `frontend/src/components/lines/HistoryEntryItem.test.tsx`

**Interfaces:**
- Consumes: `EntryView`, `statOf`, `describeHistory` (Task 3), `HistoryDiff` (Task 4), `Pill`, `stageOf` (`components/run/stages.ts`), `relativeTime`.
- Produces: `export function exactTime(iso: string): string` in `relativeTime.ts`: `new Date(iso).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' })`.
- Produces: `export function HistoryEntryItem(props: { view: EntryView; open: boolean; onToggle: () => void }): JSX.Element`, one `li` with classes `relative pb-3.5 pl-[26px] last:pb-0 before:absolute before:left-[7px] before:top-4 before:-bottom-[3px] before:w-0.5 before:bg-rule last:before:hidden` (the 2px graph line; hidden on the last item), holding in order:
  - the dot, `span data-testid="history-dot" aria-hidden="true"` with `absolute left-0.5 top-[5px] size-3 rounded-full border-2` plus the ring `border-indigo-solid` (`agent`), `border-moss` (`human`) or `border-crimson` (`clear`) and the fill `bg-surface`, or, when `isCurrent`, `bg-indigo-solid outline-3 outline-indigo-tint` instead of `bg-surface`;
  - the header `button type="button"` with `aria-expanded={open}`, classes `flex min-h-[22px] w-full items-center gap-2 rounded-control text-left text-body focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-solid`, calling `onToggle` on click: the title (`font-medium`), `<Pill tone="indigo">Current</Pill>` when `isCurrent`, the stat (a `span` `inline-flex gap-1.5 text-meta font-medium`: `+{added}` with `text-moss` when `added > 0`, then `−{removed}` with `text-crimson` when `removed > 0`; nothing when both are 0), the id (`span` `ml-auto font-mono text-[11px] leading-none text-muted`, text `#` plus `entry.id`), and a Lucide `ChevronDown` (open) or `ChevronRight` (closed), `size={14}`, `strokeWidth={1.75}`, `className="shrink-0 text-muted"`;
  - the second line, `p` `text-meta text-muted`: `<b className="font-semibold text-ink">{stageOf(stage).label}</b>`, then ` · {author}` unless the stage is `human` or the author is empty, then ` · ` and `<time dateTime={created_at} title={exactTime(created_at)}>{relativeTime(created_at)}</time>`; the separator is the middle dot U+00B7 with a space each side;
  - only when `open`, a body `div className="mt-1"`: the note as `p` `mt-1 text-body` when there is one, then by `change.kind`: `diff` renders `HistoryDiff`, `same` renders `p` `mt-2 text-meta text-muted` reading `No change`, `cleared` and `none` render nothing.

- [ ] **Step 1: Write the failing tests.**
  - `relativeTime.test.ts`: `exactTime('2026-10-24T12:00:00Z')` matches `/Oct 2[45], 2026/` and contains `AM` or `PM`; the result differs from `relativeTime` of the same value.
  - `HistoryEntryItem.test.tsx` (render inside an `<ol>`; build each `view` as `describeHistory([...])[0]` from `historyEntry` data; `onToggle` is `vi.fn()`):
    - `the header is a button that reports its state`: `getByRole('button', { name: /Translated/ })` has `aria-expanded="true"` when `open` and `"false"` when not; a click calls `onToggle` once; focus it and press Enter, then Space (`userEvent.keyboard('{Enter}')`, `' '`): two more calls.
    - `Current` (Review Focus 4): a view of a single text entry shows the pill `Current` inside the header button; a view of the `kept` entry of `[kept (text null), draft 'A']` (index 0) shows none; title `Kept as is`.
    - `stat`: for `['Get out!', 'Get back!']` entry 0 the header has `+1` (class `text-moss`) and `−1` (class `text-crimson`); a first text of three rows shows `+3` and no `−`; a clear after `'a\nb'` shows `−2` and no `+`; a `same` view, a `kept` view and a clear with nothing before it show neither.
    - `the id is the only monospace`: a collapsed entry with id `4521` shows `#4521` with classes `font-mono`, `text-muted` and `text-[11px]`, and `container.querySelectorAll('.font-mono')` has length 1.
    - `the second line`: stage `draft`, author `agy-gemini`, `created_at` two days ago: the `p` containing the bold `Draft` has text content `Draft · agy-gemini · 2 days ago`; a human entry (stage `human`, author `human`) reads `Human · 2 hours ago`; an agent entry with author `''` reads `QC · 2 days ago` (stage `qc`); the `time` element has `dateTime` equal to `created_at` and `title` equal to `exactTime(created_at)`.
    - `the dot`: `agent` has `border-indigo-solid` and `bg-surface`; `human` has `border-moss`; `clear` has `border-crimson`; a Current view has `bg-indigo-solid` and not `bg-surface`; the `li` has `relative` and `last:before:hidden`.
    - `closed shows only the header and the second line`: with `open={false}` and a note, the note is not in the document and there is no `Changes` group and no `No change`.
    - `open shows the body`: with `open` and a note the note is shown; a `diff` view shows the `Changes` group; an equal-text view shows `No change` and no group; a cleared view shows neither; a `kept` view with a note (Review Focus 4) shows the note and nothing else.

- [ ] **Step 2: Run to verify it fails**

Run: `cd frontend && npx vitest run src/components/common/relativeTime.test.ts src/components/lines/HistoryEntryItem.test.tsx`
Expected: FAIL (`exactTime` and the module missing).

- [ ] **Step 3: Implement `exactTime` and `HistoryEntryItem`** as under Produces.

- [ ] **Step 4: Run to verify it passes, then lint**

Run: `cd frontend && npx vitest run src/components/common src/components/lines/HistoryEntryItem.test.tsx && npm run lint`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/common frontend/src/components/lines/HistoryEntryItem.tsx frontend/src/components/lines/HistoryEntryItem.test.tsx
git commit -m "feat: HistoryEntryItem with graph dot, header button and second line"
```

---

### Task 6: LineHistory as a git log

**Files:**
- Modify: `frontend/src/components/lines/LineHistory.tsx`, `frontend/src/components/lines/LineHistory.test.tsx`, `frontend/src/components/needs/NeedsYou.test.tsx`

**Interfaces:**
- Consumes: `describeHistory` (Task 3), `HistoryEntryItem` (Task 5), `getLineHistory`.
- Produces: `LineHistory(props: { slug: string; lineId: number; refresh?: unknown }): JSX.Element | null`, props unchanged. Keep from M2b: the fetch effect on `[slug, lineId, refresh]` with its `current` flag, `loadFailed` (`Could not load the history.` in `text-body text-crimson`), `null` before the first reply, `No history yet` for an empty list, the `ol aria-label="History"`, now `className="flex flex-col"`. Each entry is `<HistoryEntryItem key={view.entry.id} view={view} open={isOpen} onToggle={...} />`; the views come from `useMemo(() => describeHistory(entries ?? []), [entries])` (declare every hook before the early returns).
- **Open and closed choices (decided):** an entry is open when the user chose so, else when it is the first of the list. The user's choices are a map from entry id to a boolean kept with the line they were made on, so they survive every refetch of the same line (a save, approve or re-translate gives new entries; their ids are stable) and are ignored for any other line:

```ts
const scope = `${slug}:${lineId}`
const [toggled, setToggled] = useState({ scope, open: {} as Record<string, boolean> })
const choices = toggled.scope === scope ? toggled.open : {}
const isOpen = (id: string, index: number) => choices[id] ?? index === 0
const toggle = (id: string, index: number) =>
  setToggled({ scope, open: { ...choices, [id]: !isOpen(id, index) } })
```

  So after new history arrives the new newest entry (no choice yet) is open, the old newest collapses unless the user had opened it, and an entry the user closed stays closed.

- [ ] **Step 1: Rewrite the tests** in `LineHistory.test.tsx` (`historyEntry` from factories; `vi.spyOn(api, 'getLineHistory')`; keep the M2b tests `an empty list shows No history yet; a rejected request shows Could not load the history.`, `rerender with a new refresh value calls getLineHistory again for the same line`, `out of order (Review Focus 1)` and `60 entries render 60 listitems`, the last one also asserting exactly one `aria-expanded="true"` header; delete the tests of the old look (`border-indigo`, `del` and `ins`, `Translation cleared`, the one-line `Draft, agy-gemini, 2 days ago`)). New tests:
  - `lists the entries in the order given, each with its title`: actions `edited`, `translated`, `cleared` give list items whose first words are `Edited`, `Translated`, `Cleared`.
  - `Current is on the newest entry that has text`: `[kept (text null), draft 'A']`: only the second item has `Current`; `a line whose text is empty now has no Current`: `[cleared '', draft 'A']`: `queryByText('Current')` is null.
  - `the newest entry is open and the others are collapsed`: three entries with notes `n0`, `n1`, `n2`: the first header has `aria-expanded="true"` and its note shows; the others are `false` and their notes are absent.
  - `a click opens a collapsed entry and closes an open one`; `Enter and Space toggle the header` (focus it, `{Enter}`, then `' '`: open, then closed).
  - `the diff of an open entry`: newest `[[T0]]"Get out!"`, older `[[T0]]"Get back!"`: the first item's `Changes` group has a del row and an add row, a `mark` `back!"` (`bg-del-strong`) and a `mark` `out!"` (`bg-add-strong`), the `[[T0]]` chip in both rows, the stat `+1` and `−1`; no `del` or `ins` element anywhere; the older item is collapsed (no group) and, once opened, shows one `+` row `[[T0]]"Get back!"`.
  - `a draft after a clear is compared with the draft before it` (Review Focus 3): `[draft 'Get out!', human '' (action cleared), draft 'Get back!']`: the first item's group has a del row `Get back!`; the cleared item, once opened, shows `−1`, no group and no `No change`.
  - `an equal text shows No change and no diff` (newest open) and `a kept entry shows its note only`.
  - `choices survive a refetch of the same line` (Review Focus 1): first reply `[E1, E0]` (explicit ids `e1`, `e0`, notes shown when open); the user closes `E1` and opens `E0`, focuses `E0`'s header; `rerender` with `refresh={1}` and the second reply `[E2, E1, E0]`: `E2` is open and the only one with `Current`, `E1` stays closed, `E0` stays open and `document.activeElement` is still `E0`'s header (`toBe`).
  - `with no choices the new newest opens and the old newest collapses`: the same replies, no clicks: after the refetch `E2` is open and `E1` collapsed.
  - `choices belong to their line`: line 1 replies `[x1, x0]` (ids `x1`, `x0`) and the user opens `x0`; `rerender` with `lineId={2}` and a reply with the same two ids: `x0` is collapsed again and `x1` open.

  In `NeedsYou.test.tsx` change `shows the history with stage, author and time` to find `await within(pane).findByRole('list', { name: 'History' })` and assert it has text content `Draft · gpt-x · 3 minutes ago` and shows `Tone is too formal` (the newest entry is open). Find any other test that reads the old one-line form or a `del` or `ins` element with `grep -rnE "minutes ago|days ago|querySelector\('(del|ins)'\)" frontend/src` and update it; `AllLinesPage.test.tsx` checks only that the history text is present, which an open newest entry still shows.

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/lines/LineHistory.test.tsx src/components/needs src/pages/AllLinesPage.test.tsx`
Expected: the new tests FAIL (the old look still renders).

- [ ] **Step 3: Rewrite `LineHistory.tsx`** as under Interfaces; delete `formatAction`, `findNearestOlderText`, `renderEntryText` and the imports they used.

- [ ] **Step 4: Run everything, then check that the odd Tailwind variants generate CSS** (a typo in an arbitrary variant yields no rule and no error)

Run: `cd frontend && npm test && npm run lint && npm run build && npm run e2e`
Expected: PASS.
Run: `cd frontend && grep -lF 'before\:bg-rule' dist/assets/*.css && grep -lF 'outline-3' dist/assets/*.css`
Expected: one CSS file listed each time.

- [ ] **Step 5: Commit**

```bash
git add frontend/src
git commit -m "feat: LineHistory reads like a git log"
```

---

### Task 7: Final checks and docs

**Files:**
- Modify: `docs/superpowers/specs/2026-10-25-ui-redesign-design.md` (section 2.6 only), `docs/superpowers/specs/2026-10-25-history-and-diff-design.md` (section 2.2, one note), `docs/superpowers/plans/2026-10-23-master-plan.md` (the U1 section), `AGENTS.md`

- [ ] **Step 1: Run every suite and note the counts**

Run: `cd backend && .venv/bin/python -m pytest`; `cd frontend && npm test && npm run lint && npm run build && npm run e2e`
Expected: all PASS.

- [ ] **Step 2: Update the spec.** In section 2.6 record what was built: the `Id` bullet names the choice (the revision id as a decimal string, or `a` plus the AiResponse id for an entry with no revision; a second response on the same revision gets the `a` form); the compare bullet adds that a clear after a clear, or with nothing before it, shows no stat, that "equal" is decided by rows (CR LF and LF are the same), and that a text equal to the last non-empty one is "No change" even across a clear; the open and closed bullet adds that the user's choices are kept per line by entry id and survive a refetch, that a collapsed entry hides its note (the mock shows it; this section wins), and that `Current` comes from the history (the newest entry with text), not from the line's translation. Do not touch the Status line: only U1e2, the last plan, changes it.

- [ ] **Step 3: Add the M2b note.** At the start of section 2.2 of `2026-10-25-history-and-diff-design.md` add one line: `The look of the diff (struck and underlined words) is replaced by a row diff in 2026-10-25-ui-redesign-design.md section 2.6; the tokenizer and the compare-with-the-older-text idea stay.`

- [ ] **Step 4: Update the master plan.** In the U1 section mark **U1d2 History, git style** done with the date and a one-line "Built" (graph and `Current` tag, row diff with word highlights, open and closed with kept choices, the entry `id`); the plan path is `plans/2026-10-25-ui-redesign-u1d2-history-git-style.md` (if the bullet names `plans/2026-10-25-ui-redesign-u1d2-history.md`, correct it). The next U1 part is U1e1 (Logs backend), then U1e2.

- [ ] **Step 5: Update `AGENTS.md`.** In "Where the plan stands": add U1d2 to the Done line and set Next to **U1e1** (Logs backend, plan `docs/superpowers/plans/2026-10-25-ui-redesign-u1e1-logs-backend.md`), then U1e2, then M2c (replace the line a previous part left naming U1d2); refresh the backend and frontend test counts with the numbers measured in Step 1 (do not invent numbers). In "Data model and behaviour worth knowing" add: history entries carry an `id` (the revision id, or `a` plus the AiResponse id), shown as `#id`. In "Known limits" add: `Current` in History comes from the history (the newest entry with text), not from the line's translation; a text equal to the last non-empty one shows "No change" even after a clear; a collapsed entry hides its note.

- [ ] **Step 6: Commit**

```bash
git add docs AGENTS.md
git commit -m "docs: U1d2 done (History, git style)"
```

---

## Self-review

- **Spec coverage (2.6):** the graph, dots and `Current` (Tasks 3, 5); header with title, tag, stat, id and chevron, titles by action (Tasks 3, 5); second line with bold stage, author, relative and exact time, no author for a human (Task 5); the note in the body (Tasks 5, 6); the unified row diff, gutters, muted context rows, word highlights with placeholders whole, no strike-through (Tasks 2, 4); the compare rule, first text, clear, "No change" (Tasks 2, 3, 6); open and closed with `aria-expanded`, Enter and Space (Tasks 5, 6); the id, `#`, monospace 11px muted (Tasks 1, 5). Section 6's History test list: order, `Current`, stats, word highlight with placeholders whole, a multi-row text with a context row, a draft after a clear, a first text, a clear, "No change", open and closed, the id, an empty line without `Current` (Tasks 2 to 6); the backend `id` (Task 1). M2b behaviour kept: fetch by id, out-of-order replies, failure message, many revisions, orphaned line (page tests untouched), refetch on a new line object, `diffWords` and `relativeTime` (Task 6).
- **Step scan:** each code step names a signature, file and values; the only bodies shown are the toggle state (a choice the signature does not fix).
- **Type consistency:** `HistoryEntry.id` and `historyEntry` (Task 1) feed Tasks 3 to 6; `RowDiff`, `DiffRow`, `diffRows`, `splitRows` (Task 2) are used by Tasks 3 and 4 as written; `EntryView`, `Change`, `DotTone`, `describeHistory`, `statOf`, `entryTitle` (Task 3) are used by Tasks 5 and 6; `HistoryDiff({ diff })` (Task 4) and `HistoryEntryItem({ view, open, onToggle })`, `exactTime` (Task 5) are used by Task 6 as written. The minus is U+2212 everywhere.
- **Review Focus:** 1 in Task 6, 2 in Tasks 2 and 3, 3 in Tasks 3 and 6, 4 in Tasks 3 and 5, 5 in Task 4; the duplicate-revision id in Task 1.
- **Proportion:** seven tasks, none over about ten steps; the plan is shorter than the code it describes.
