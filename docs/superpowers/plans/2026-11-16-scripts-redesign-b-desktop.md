# Scripts redesign, part B: desktop cards — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the Scripts page (`/p/<slug>/lines`) as the spec's three cards on the paper page: scenes, read-only lines, and a line card that holds the editor, with project-wide search in the page header.

**Architecture:** `AllLinesPage` keeps page state (selected scene, search, open line, drafts) in the URL and React state and lays out three `Card`s. Each card is its own component in `components/lines/`. The grid stays virtualised (`@tanstack/react-virtual`, `useLinePages`) but rows become read-only with measured heights; all editing moves to the new `LineCard`. Part A must be merged first: this plan reads its `/files`, `/lines/counts`, `agent`, `speaker_en` and `last_stage`.

**Tech Stack:** React, TypeScript, Vite, Tailwind, Lucide, vitest + Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-16-scripts-redesign-design.md`. Mockup: `docs/superpowers/specs/assets/2026-11-16-scripts-redesign-mockup.html` (open it beside each task; its values are the reference).

## Global Constraints

- No gradients, shadows, emoji, sparkle icons, all-caps labels or middle-dot meta strings. IBM Plex Sans throughout; monospace only in the message window and History revision ids.
- Rounded flat cards (`Card`: 10 px radius, 1 px rule, no shadow); controls 6 px; status chips are pills; Light and Dark both.
- One inset per card edge: 20 px on desktop (Tailwind `px-5`). Rows 16 px above and below; 24 px between the Japanese and English columns. Page padding 24 px; 16 px between the page header and the cards; 16 px between cards.
- Cards: scenes about 300 px; lines the rest; line card 380 px while open. Below `xl` (1280 px): scenes 240 px, and while a line is open the scene card hides and the line card is 360 px. The page header's search box is exactly the line card's width and right-aligned with it.
- A runner never overwrites a human-reviewed line, and the page adds no path around the server's edit/approve rules: Save is `editLine`, Approve is `editLine` (when dirty) then `approveLine`.
- Keep today's shortcuts: Alt+Up/Down move, Alt+R re-translate, Alt+Q auto-fix, Ctrl+Enter approve and next. `/` focuses the project search.
- Every new page or state goes into `frontend/e2e/layout.spec.ts`.
- Tests first; run single files with `cd frontend && npx vitest run <file>`.

## Review Focus

- Switching scene or search while the English box holds an unsaved edit: the draft survives and comes back when that line opens again (no prompt).
- A search for `#<id>` of a line in another scene: that line opens in the line card and is the only result.
- Approving the last visible row with Ctrl+Enter: the line is approved and the card stays on it (no crash, no jump).
- A scene with 0 lines after chip filtering: the empty state names the fix ("Clear a filter to see more") and the chips stay usable.
- A line whose source no longer parses (`REIMPORT_NEEDED`) or an orphan: the English box is read-only and Approve, Save, Auto-fix and Re-translate are absent.

---

### Task 1: Client types, API calls and chips

**Files:**
- Modify: `frontend/src/types.ts` (`FileOut`, `LineOut`, `LinesParams`; add `LineCounts`)
- Modify: `frontend/src/services/api.ts` (add `getLineCounts`)
- Modify: `frontend/src/components/common/FilterChips.tsx`
- Test: `frontend/src/components/common/FilterChips.test.tsx`

**Interfaces:**
- Produces: `FileOut { id: number; relative_path: string; lines: number; by_status: Partial<Record<LineStatus, number>>; triage: number }`
- Produces: `LineOut` gains `speaker_en: string | null` and `last_stage: string | null`; `LinesParams` gains `agent?: boolean`.
- Produces: `LineCounts { total: number; status: Partial<Record<LineStatus, number>>; qc: Partial<Record<QcStatus, number>>; agent: number; files: Record<string, number> }` and `getLineCounts(slug: string, params: { file_id?: number; q?: string }): Promise<LineCounts>` (`GET .../lines/counts`).
- Produces: `Chip` gains optional `tone?: 'ochre' | 'crimson'` (colours the count); `FilterChipsProps` gains optional `disableEmpty?: boolean` (a chip with count 0 is `disabled`). Existing callers are unchanged.

- [ ] **Step 1: Write the failing tests**

```tsx
test('a chip with count 0 is disabled when disableEmpty is set', ...)
  // expect(screen.getByRole('button', { name: /Edited 0/ })).toBeDisabled()
test('a chip tone colours its count', ...)
  // expect(screen.getByText('1')).toHaveClass('text-crimson')
test('without disableEmpty a zero chip stays clickable', ...)  // Triage keeps today's behaviour
```

- [ ] **Step 2: Run** `cd frontend && npx vitest run src/components/common/FilterChips.test.tsx` — Expected: FAIL.
- [ ] **Step 3: Implement** the type changes, `getLineCounts` (same `request`/`query` helpers as `getLines`), and the two `FilterChips` props.
- [ ] **Step 4: Run** the same file plus `npm run build` (type check). Expected: PASS; build clean.
- [ ] **Step 5: Commit** `git commit -m "feat: client types and chips for the Scripts redesign"`

### Task 2: Pure helpers: agent note, scene progress text, URL state

**Files:**
- Create: `frontend/src/components/lines/scriptsModel.ts`
- Create: `frontend/src/components/lines/useScriptsUrl.ts`
- Test: `frontend/src/components/lines/scriptsModel.test.ts`, `frontend/src/components/lines/useScriptsUrl.test.tsx`

**Interfaces:**
- Produces: `agentNote(lastStage: string | null): string | null` — `fluency` "Fluency rewrote", `review` "Review restored the draft", `escalate` "Escalate rewrote", `autofix` "Auto-fix changed it", `human` "You edited", anything else `null`.
- Produces: `isAgentChange(lastStage: string | null): boolean` — true for `review`, `fluency`, `escalate`, `autofix`.
- Produces: `sceneProgress(file: FileOut): { accepted: number; drafted: number; text: string }` — `accepted` counts `accepted`, `reviewed` and `approved`; `drafted` counts `drafted`; `text` is "All accepted" when `accepted === lines`, "Not started" when both are 0, else `"${accepted} accepted, ${drafted} drafted of ${lines}"`.
- Produces: `useScriptsUrl(): { fileId: number | null; q: string; lineId: number | null; setFile(id: number | null): void; setQuery(q: string): void; setLine(id: number | null): void }` over `useSearchParams`, keys `file`, `q`, `line`. `setQuery` drops `line`; empty values remove their key. Today's `?line=<id>` keeps working.

- [ ] **Step 1: Write the failing tests** — one per mapping row above, `sceneProgress` for all three texts (use the mockup's numbers: 412/412, 0/0 of 290, 104+14 of 126), and `useScriptsUrl` round trips in a `MemoryRouter` (`?file=3&q=当主` read; `setQuery('')` removes `q`; `setLine(9359)` adds `line`).
- [ ] **Step 2: Run** `npx vitest run src/components/lines/scriptsModel.test.ts src/components/lines/useScriptsUrl.test.tsx` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "feat: Scripts helpers for agent notes, scene progress and URL state"`

### Task 3: Scene card

**Files:**
- Create: `frontend/src/components/lines/SceneList.tsx`
- Test: `frontend/src/components/lines/SceneList.test.tsx`

**Interfaces:**
- Consumes: `FileOut`, `sceneProgress` (Tasks 1-2).
- Produces: `SceneList(props: { files: FileOut[] | null; failed: boolean; selectedId: number | null; matches: Record<string, number> | null; narrowId: number | null; onSelect(id: number): void; onNarrow(id: number | null): void })`. `matches === null` means browsing; an object means a search is active.

Renders (mockup's scene card): a `Card` with a header holding a "Find a scene" search box (filters by path, client side, case-insensitive), the list, and a footer ("15 of 283 scenes" / "Sorted by name"). Each item: path (truncated with `title`), a 3 px bar (`bg-moss` accepted, `bg-indigo-line` drafted, `bg-rule` track), the progress text, and the Triage count in `text-ochre-ink` when > 0. Selected item: `bg-indigo-tint` and a 3 px `border-l-indigo-solid`. While searching: an "All matching scenes" row with the total first, only files with matches, each showing its match count (indigo) and "N matches" / "1 match"; footer "N of 283 scenes match"; clicking a file calls `onNarrow(id)`, clicking the narrowed file again or "All matching scenes" calls `onNarrow(null)`.

- [ ] **Step 1: Write the failing tests**

```tsx
test('shows progress text and the Triage count', ...)        // "104 accepted, 14 drafted of 126", "3"
test('find a scene filters by path', ...)
test('clicking a scene selects it', ...)                       // onSelect(id)
test('while searching only matching scenes show, with counts', ...)
test('clicking the narrowed scene again widens back', ...)     // onNarrow(null)
test('a failed file list says so', ...)                        // "Could not load the scenes."
```

- [ ] **Step 2: Run** — Expected: FAIL. **Step 3: Implement.** **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `git commit -m "feat: Scripts scene card with progress and search matches"`

### Task 4: Read-only grid

**Files:**
- Modify: `frontend/src/components/lines/LineGrid.tsx` (rewrite rows; keep `useLinePages`, `LineGridHandle.autofix`, `ScrollTarget`)
- Modify: `frontend/src/components/lines/LineGrid.test.tsx`

**Interfaces:**
- Consumes: `agentNote` (Task 2), `LineOut.speaker_en`, `LinesParams.agent`.
- Produces: `LineGrid(props: { slug: string; filters: LineFilters; activeId: number | null; searching: string | null; drafts: Readonly<Record<number, string>>; onOpen(line: LineOut, focusEditor: boolean): void; onLineChange(line: LineOut): void; updatedLine: LineOut | null; scrollTarget: ScrollTarget | null; ref: Ref<LineGridHandle>; onAutofixingChange(ids: ReadonlySet<number>): void; onVisibleChange(lines: readonly LineOut[]): void; initialRect? })`. `compact`, `onActivate` and every edit/approve/discard path leave the grid. `onVisibleChange` reports the loaded rows in order, for Ctrl+Enter's "next visible line".

Row (mockup): columns `56px | Japanese | English | 20px` with `gap-x-6`, `py-4`, `px-5`; line number with `#id` under it (`text-meta text-muted`); Japanese speaker above the Japanese (`text-meta text-muted`), Japanese at `text-jp`; English speaker above the English (`speaker_en`, or "No English name" in `text-ochre-ink` when the line has a speaker but no `speaker_en`); English text, or "Not translated yet" muted; under it the draft marker "Unsaved edit" (`text-ochre-ink`) when `drafts[id]` differs from the translation, else `agentNote(last_stage)` muted. The English shown is the draft when there is one. Status column: the existing status shape icon and QC/flag marks (drop the `Pill`). While `searching`: the scene path in `text-indigo` leads the Japanese cell and the match is wrapped in `<mark>` (ochre tint) in Japanese and English. Open row: `bg-indigo-tint` + left bar. Click opens (`onOpen(line, false)`); double-click or Enter opens with the editor focused (`onOpen(line, true)`). Measure rows with the virtualizer's `measureElement` instead of the fixed `ROW_HEIGHT`. Keep Alt+Up/Down, Alt+R, Alt+Q on a focused row.

- [ ] **Step 1: Rewrite the tests first**

```tsx
test('a row shows #id, both speakers and the agent note', ...)        // "#9355", "愛佳", "Aika", "Fluency rewrote"
test('a speaker without English shows No English name', ...)
test('a draft replaces the English and marks the row', ...)            // "Unsaved edit"
test('click opens, double-click and Enter open with the editor', ...)  // onOpen(line, false|true)
test('searching shows the scene and highlights the match', ...)        // <mark>当主</mark>
test('Alt+Q still auto-fixes the focused row', ...)                    // keep the existing assertion
test('no row renders a textarea or an Approve button', ...)
```

Delete the tests of inline editing, approve-on-row and discard-on-row.
- [ ] **Step 2: Run** `npx vitest run src/components/lines/LineGrid.test.tsx` — Expected: FAIL.
- [ ] **Step 3: Implement.** **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `git commit -m "feat: read-only Scripts rows with speakers, ids and agent notes"`

### Task 5: Lines card

**Files:**
- Create: `frontend/src/components/lines/LinesCard.tsx`
- Test: `frontend/src/components/lines/LinesCard.test.tsx`

**Interfaces:**
- Consumes: `getLineCounts` (Task 1), `LineGrid` (Task 4), `FilterChips` with `disableEmpty` and `tone`.
- Produces: `LinesCard(props: { slug: string; scope: { fileId: number | null; q: string; narrowId: number | null }; title: string; subtitle: string; onClearSearch(): void; children: (filters: LineFilters) => ReactNode })` — owns the chip state (one status, one problem, each cleared by clicking it again), fetches `getLineCounts` for the scope, and renders header, chips, column head, `children(filters)` (the grid) and the footer ("Showing N of M lines" and "Click a line to edit it"). Problems chips: Warnings (`qc=warning`, tone ochre), Errors (`qc=error`, tone crimson), Agent changes (`agent=true`). Status chips: Untranslated, Drafted, Accepted, Edited (`reviewed`), Approved, and Orphaned only when its count > 0. Chips reset when the scope changes. While searching, the header shows Clear search.

- [ ] **Step 1: Write the failing tests**

```tsx
test('chips show counts from /lines/counts and zero chips are disabled', ...)
test('clicking an active chip clears it', ...)
test('a status and a problem chip combine into the filters', ...)   // { status: 'drafted', qc: 'error', file_id }
test('Orphaned appears only when the scope has orphans', ...)
test('changing scope resets the chips', ...)
test('searching shows Clear search', ...)
```

- [ ] **Step 2-4:** run (FAIL), implement, run (PASS).
- [ ] **Step 5: Commit** `git commit -m "feat: Scripts lines card with count chips"`

### Task 6: Line card

**Files:**
- Create: `frontend/src/components/lines/LineCard.tsx`, `frontend/src/components/lines/ProblemBars.tsx`
- Modify: `frontend/src/components/lines/HistoryEntryItem.tsx` (meta separators " · " to ", ")
- Test: `frontend/src/components/lines/LineCard.test.tsx`, `frontend/src/components/lines/ProblemBars.test.tsx`, `frontend/src/components/lines/HistoryEntryItem.test.tsx`

**Interfaces:**
- Consumes: `MessageWindow`, `LineHistory`, `QcIssueActions`, `Pill`, `editLine`, `approveLine`, `retranslateLine`, and the page's auto-fix relay (`onAutofix`).
- Produces: `LineCard(props: { slug: string; line: LineOut; draft: string | null; searching: boolean; onDraft(text: string | null): void; onClose(): void; onSaved(line: LineOut): void; onApproveNext(line: LineOut): void; onAutofix(line: LineOut): void; autofixPending: boolean; autofixNote: AutofixNote | null; onOpenInScene(): void; focusEditor: boolean })`.
- Produces: `ProblemBars(props: { slug: string; line: LineOut; disabled: boolean; onAutofix(): void; onChanged(line: LineOut): void })` — one bar per QC issue and per flag (`border-l-[3px]`, crimson for error, ochre for warning and flags, Triage's `REASON_BAR` look); a QC bar carries a small Auto-fix button (Alt+Q) and the issue's `QcIssueActions`.

Layout, top to bottom (mockup's line card): header "Line {ordinal}" + status `Pill` + close button (tooltip "Close (Esc)"), muted "{file_path}, #{id}" with "Open in scene" link while `searching`; **Game window** block (label right: "{chars_per_line} characters, {lines_per_box} rows") with `MessageWindow` fed `speaker_en ?? speaker_raw` and the live text, and when there is no English "Shows the line as the game will draw it once there is English."; **Japanese** block (label right: speaker or "Narration"); **English** block (label right: "Name box: {speaker_en}", "No English name" in ochre, or "Narration"), then `ProblemBars`, the name hint for a speaker without English ("The game will show {speaker_raw} in the name box." + link to `/p/<slug>/settings/characters`), the textarea, and "Unsaved edit, kept if you open another line." + "Discard edit" only while dirty; **History** fold (`details`, change count, Lucide `ChevronRight`/`ChevronDown` 14 px stroke 1.75 muted on the right; open by default when `last_stage` is an agent change). Footer: Approve (primary), Save, Re-translate pushed right ("Translate" when untranslated). The game window shows `line.preview` while the box is unchanged; while dirty it asks `previewLine(slug, id, text)` (part A's `POST /lines/{id}/preview`, added to `services/api.ts` in this task) 250 ms after the last keystroke and shows that answer, keeping the last answer on screen while a request is in flight. Its fit line reads "Fits the game window: {rows} of {lines_per_box} rows" or, in `text-crimson`, "Too long for the game window: {rows} rows, it holds {lines_per_box}".

Button rules (exact): Save enabled only when the draft differs from the translation and is not blank. Approve disabled when the box is blank, and reads "Approved" disabled when `status === 'approved'` and not dirty. Auto-fix and Re-translate disabled while dirty, tooltip "Save or discard your edit first: this replaces the text". Orphaned or unparseable lines: textarea read-only, no Approve, Save, Auto-fix or Re-translate. Ctrl+Enter in the textarea approves and calls `onApproveNext`. Esc anywhere in the card calls `onClose` (the draft stays through `onDraft`).

- [ ] **Step 1: Write the failing tests**

```tsx
test('approved and unchanged: Approved disabled, Save disabled, Re-translate enabled', ...)
test('editing enables Save and Approve, disables Re-translate and Auto-fix, shows Discard edit', ...)
test('Discard edit restores the saved text', ...)                  // onDraft(null)
test('untranslated and empty: Approve and Save disabled, button reads Translate', ...)
test('an orphan is read-only with no actions', ...)
test('Ctrl+Enter saves the edit, approves and asks for the next line', ...)  // editLine then approveLine, onApproveNext
test('Esc closes and keeps the draft', ...)
test('the game window shows the English speaker name', ...)        // "Aika" in the name tab
test('typing asks for a preview and shows its overflow', ...)        // previewLine called once after 250 ms; "Too long for the game window: 4 rows, it holds 3"
test('a speaker without English shows the Characters hint', ...)
test('History opens by default after an agent change', ...)
// ProblemBars
test('one bar per QC issue and flag, Auto-fix on QC bars', ...)
// HistoryEntryItem
test('meta joins stage, runner and time with commas', ...)          // "Fluency, agy-gemini-low, ..."
```

- [ ] **Step 2-4:** run (FAIL), implement, run (PASS).
- [ ] **Step 5: Commit** `git commit -m "feat: Scripts line card with the editor and game window"`

### Task 7: The page

**Files:**
- Modify: `frontend/src/pages/AllLinesPage.tsx` (rewrite)
- Create: `frontend/src/components/lines/ProjectSearch.tsx`
- Delete: `frontend/src/components/lines/FilterBar.tsx`, `LineInspector.tsx`, `CharacterCard.tsx` and their tests
- Modify: `frontend/src/pages/AllLinesPage.test.tsx` (rewrite)

**Interfaces:**
- Consumes: everything above; `getFiles`, `getLineDetail`, `useAssistantFocus`, `useAssistantChanges`, `useShellRefresh`, `useSearchShortcut`.
- Produces: `ProjectSearch(props: { value: string; onCommit(q: string): void })` — debounced 300 ms, `/` hint, Esc clears (and does nothing else), placeholder "Search all scenes: text, speaker or #id".

Page: header (h2 "Scripts", muted totals from summed `FileOut`s: "{lines} lines in {files} scenes. {accepted} accepted, {triage} in Triage."; `ProjectSearch` on the right at the line card's width); grid of `SceneList`, `LinesCard` + `LineGrid`, and `LineCard` while a line is open. State: `useScriptsUrl` for scene, search and line; `drafts: Record<number, string>` in page state (kept across scene, search and chip changes); narrowed scene in state (reset with the search). Default scene: the first file when `?file` is absent. `?line=<id>` opens the line: `getLineDetail`, select its file (and `status: orphaned` for an orphan, as today), scroll to `position`, open the card. A search of exactly `#<id>` that finds a line opens it. When narrowing or a scene change leaves the open line out of the visible rows, close the card. Esc anywhere outside the search box closes the card and refocuses the line's row. Ctrl+Enter's next line is the row after the current one in `onVisibleChange`'s list; none means stay. Keep `useAssistantFocus({ line_id, file_id })`.

- [ ] **Step 1: Write the failing tests**

```tsx
test('opens on the first scene with its lines and counts', ...)
test('picking a scene updates the URL and the lines', ...)          // ?file=<id>
test('a search lists matches from every scene and narrows by scene', ...)
test('#<id> search opens that line', ...)
test('?line=<id> opens the line in its scene', ...)
test('a draft survives a scene change and comes back', ...)
test('Esc closes the card and focuses its row', ...)
test('Ctrl+Enter approves and opens the next visible line', ...)
test('narrowing away the open line closes the card', ...)
```

Mock `services/api` the way the current `AllLinesPage.test.tsx` does.
- [ ] **Step 2-4:** run (FAIL), implement, run (PASS). Then `npm test`, `npm run build`, `npm run lint` (only the three existing warnings).
- [ ] **Step 5: Commit** `git commit -m "feat: Scripts page with scene, lines and line cards"`

### Task 8: Layout sweep and field check list

**Files:**
- Modify: `frontend/e2e/layout.spec.ts`, `frontend/e2e/seed.py` (if the `layout` project lacks a second file, a character with `speaker_en`, or a line with a QC error)

- [ ] **Step 1:** Add to the sweep: Scripts with a line open, and Scripts while searching, at 896, 1024, 1280 and 1440 in Light and Dark; assert no horizontal page overflow, the search box's right edge equals the line card's right edge (±1 px), and the line card's footer buttons sit on one row at 1280 and wider.
- [ ] **Step 2:** Run `cd frontend && npm run build && npx playwright test e2e/layout.spec.ts`. Expected: PASS except the known `log prose stays whole while paths wrap inside a narrow pane`.
- [ ] **Step 3: Commit** `git commit -m "test: layout sweep for the redesigned Scripts page"`
- [ ] **Step 4:** Add the part to `AGENTS.md` under "Built, field check outstanding" with this check: on `dc5fl`, browse scenes and their progress; search 当主 across scenes and narrow; open a line from a log `#id`; edit, switch scene, return and find the draft; Approve with Ctrl+Enter through three lines; Light and Dark at 896 and 1440 px.
