# Reference merge, Part C: Characters tab. Implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the interim Characters queue on Reference with the Characters tab of the spec. It is one list of waiting items, characters with lines and characters without lines, and one detail that reads first and edits on Edit. It also closes the three Part B carry-overs (j/k behind a non-modal dialog, the unsaved when-note, Delete with no confirmation).

**Architecture:**
- **Two refactors first.** Part B's Glossary list and Glossary tab hold logic Characters needs as well. Task 1 lifts the list shell into `RefList`, and Task 2 lifts load, write, re-read and motion state into `useTabData`. Glossary moves onto both, and its tests stay green unchanged.
- **Server:** two small fixes in Task 3. Unnamed tags skip orphaned lines, and the `/lines` `speaker` filter compares trimmed tags. No new route.
- **Characters tab:** lives in `components/reference/`.
  - It loads the characters, the character proposals and the unnamed tags. It reads the project once for its VNDB id.
  - A pure module (`characterRows.ts`) merges these into rows.
  - Detail components render a character, a proposed new character, an unnamed tag, a character form or the empty state.
- **Style guide** keeps `ProposalQueue` until Part D.

**Tech Stack:** FastAPI, SQLAlchemy, pytest; React 19, react-router data router (`useBlocker`, `useSearchParams`), Tailwind 4, vitest + Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-04-reference-merge-design.md` (sections "Page", "Characters tab", "Behaviour carried over", "In-app links to update", "Calls made without the owner"). Mockup: `docs/superpowers/specs/assets/2026-12-04-reference-merge-mockup-v2.html` (Characters and "Characters, empty" views). Parts A and B are on local `main` (`acf45b42`, `e1b85c5e`). Part B's plan, `docs/superpowers/plans/2026-12-04-reference-merge-b-glossary.md`, shows the patterns this part follows.

## Global Constraints

**UI rules** (as Part B):
- No gradients or shadows, no emoji, robot or sparkle icons, no all-caps labels. IBM Plex Sans everywhere.
- Monospace only in tag chips, the in-game message window and History revision ids. Speaker tag chips are tag chips, so they are mono.
- No captions, provenance headers or "applies from now on" hints: labels, data and actions only.
- Rounded flat cards: 10 px radius, 1 px rule. Controls are 6 px, and status chips are pills.
- Japanese text carries `lang="ja"`. Names break only after `・` (`JaName`); the last-resort break is `overflow-wrap: anywhere`.
- All motion is off under `prefers-reduced-motion`.

**Characters list:**
- Search placeholder **"Search names and speaker tags"**.
- Chips **All, Waiting, Unnamed, No lines, Rejected**. URL filter values: `all`, `waiting`, `unnamed`, `no-lines`, `rejected`.
- Groups:
  - **"Waiting for you N"** (heading in ochre);
  - **"In this game N"**;
  - **"No lines in this game N"**;
  - **"Rejected N"**, under the Rejected filter only.
- Waiting pills:
  - **Style proposed** and **New character**, ochre;
  - **Flagged** and **Unnamed**, crimson.
- Rejected rows have the pill **Rejected** (neutral).
- Character rows show, at the right, `N lines` (muted) over a bar. The bar is 64 × 3 px with radius 2, a `paper` track and an `indigo-line` fill. Its width is `max(3%, lines / most lines × 100%)`, and `0%` at 0 lines. "Most lines" is the largest count among the characters.
- Sublines:
  - a waiting proposal: `<English> · N lines`;
  - an unnamed tag: `No character holds this tag · N lines`, or `N lines` when the project has no characters;
  - a character: its English name.
  - `N lines` is `1 line`, `N lines` or `0 lines`, with en-US digit grouping (`1,020 lines`).
- The footer reads `VNDB <id>` with an **Import names again** button, or `VNDB not linked`. The footer has no key hints; j, k and / still work as on Glossary.

**Character detail (read view):**
- **Heading:** a labelled pair, `Japanese` over the Japanese name and `English` over `name_en` (`none`, muted, when empty), with **Edit** and **Delete**.
- **Facts strip,** in this order, between two thin rules:
  - Family name, Given name, Name box, Gender;
  - Speaker tags (chips: the Japanese name first, then the aliases);
  - Lines (the count, en-US grouping);
  - VNDB (link `https://vndb.org/<cNNN>`).
  - An empty value reads `none`, muted.
  - Name box shows `speaker_en`, else `given_en`, else `name_en`, else `none`.
- **Speaking style**, `none` when empty. A waiting style change shows below it in an ochre block (`border-need-line bg-need-bg`), holding:
  - the proposed text in `<ins>` with the `add-strong` background;
  - the proposal's sample lines;
  - **Accept** (primary), **Edit, then accept** and **Reject** (quiet).
- **Notes**, left out when empty.
- **Lines:** up to 5 of the character's lines, then **Show more** (10 more), left out when there are none.

**Other detail states:**
- **Proposed new character:**
  - the heading pair is the proposal key and `payload.name`;
  - the heading buttons are **Accept**, **Edit, then accept** and **Reject**, or **Restore** when rejected;
  - the facts strip, Speaking style (`payload.style`) and the Lines of its tag.
- **Unnamed speaker tag:**
  - the heading is the tag, labelled **Speaker tag**, with an **Edit** button only;
  - the facts strip holds Lines only;
  - then the tag's Lines.
- **Flagged** (style or new character): a crimson-outlined line in the block or under the heading, `Flagged by the judge: <reason>`. It reads `Flagged by the name check: <reason>` when `judged.runner` is `name check`. The reason is `judged.gate`, else `judged.reason`.

**Character form** (Edit, Edit then accept, a new character from a tag, a character by hand):
- The heading pair updates as the owner types. English is Family name and Given name, trimmed, joined by one space, or `none`.
- **Fields,** three per row at 1180 px and up, two below, one at 720 px and below:
  - **Japanese name**, **Family name**, **Given name**;
  - **Name box** (placeholder: the given name, else the joined English), **Gender**, **Speaker tags**;
  - **Speaking style** and **Notes** at full width.
- **Gender** options: **Not set** (`""`), male, female, non-binary, ambiguous, both, none.
- **Speaker tags:**
  - the Japanese name is a fixed first chip with no ×;
  - each alias is a chip with ×, `aria-label="Remove <tag>"`. An alias equal to the Japanese name shows once, as the fixed chip, and is not sent on save;
  - a new character from a tag, and Edit then accept on a proposed one, start with the tag as an alias. Renaming the Japanese name keeps the tag;
  - an input with placeholder **"Add a tag"** and `aria-label="Add a speaker tag"`. Enter adds a tag and does not submit.
- **Buttons:** **Save**, **Accept** or **Add character**, then **Cancel**. The save button is disabled while the Japanese name is blank. VNDB id is not editable.
- **New character from a tag:** a row under the heading reads `Or add <tag chip> as a speaker tag of <select "Choose a character"> <Add tag>`.

**Empty state** (the project has no characters, and `?item=` opens nothing):
- The detail reads **"No characters yet"**.
- A form with one field (`aria-label` and placeholder **"Title or v id"**) and **Search VNDB**.
- Results show the title, the Japanese title (`lang="ja"`) and the date, each with **Import characters**. The first result's button is primary.
- Below the results, a quiet **Add a character by hand**.

**Delete** (Characters and Glossary):
- One click on **Delete** turns it into **Confirm delete** (crimson outline) beside **Cancel**.
- Escape, Cancel or moving to another item puts it back.

**Code:** tests first; immutable updates; small files; commit `<type>: <description>` with no Co-Authored-By trailer. Stage files by path, never `git add -A`: other sessions share the checkout.

## Review Focus

1. **A speaker tag with spaces around it.** For example ` 店長　` in the script. The count, the sample lines and Add tag use the trimmed tag, and the sample lines are not empty. Tests: Task 3 (server) and Task 7.
2. **A style proposal whose character is gone.** The character was deleted, or renamed so the key no longer matches. The row stays in Waiting, and its detail shows the key, the held English and the style block. Accept shows the server's 409 text. Tests: Task 3 (rows) and Task 6.
3. **Add character or Add tag refused with 409.** The tag is held by another character, for example after a VNDB import. The form keeps the draft and shows the server's detail. Test: Task 7.
4. **The 2-second poll during an open character form.** What was typed stays, and the guard still blocks leaving. Test: Task 6.
5. **A link `?item=t<tag>` to a tag that is a character now** (a Scripts link opened after the tag was named). It opens that character, not a fallback row. Tests: Task 3 (`findCharacterRow`) and Task 4.

## Calls made in this plan (for the owner to check)

**List:**
- **Row ids:** `c<character id>`, `p<proposal id>`, `t<tag>`. A `t<tag>` link resolves to, in order: the unnamed tag, the open proposal keyed on the tag, the character holding the tag, the rejected proposal keyed on the tag.
- **A character with a waiting style change shows twice:** in Waiting and in "In this game". Both open the same character, as Glossary does with an entry that has a new form.
- **"In this game" is sorted by lines, most first.** A character added from a tag lands at its place, selected, highlighted and scrolled into view. The spec says it lands at the top.
- **The Unnamed subline in the empty state is `N lines`**, as in the mockup.
- An **Add character** button sits in the list header, as Add term does on Glossary. It keeps Settings' "New character" when Part E removes Settings Characters.
- **VNDB id:** read once when the tab opens and again after an import, not on every poll tick.

**Detail:**
- **Speaker tags:** the Japanese name is always a tag (the server treats it as one), so it shows as a fixed first chip. Only the aliases can be removed. The mockup lets the first chip be removed too.
- **A form opened from a tag keeps the tag.** It starts with the tag as an alias. So renaming the Japanese name (店長 to 店長さん) still moves the tag's lines to the new character, and the row leaves Waiting. An alias equal to the Japanese name is dropped on save.
- **Name box** in the read view shows the name the game will show (`speaker_en`, else given name, else English). The facts strip in the mockup does the same.
- **Edit, then accept on a style change** opens the text in a small box inside the ochre block, with Accept and Cancel.
- **Edit, then accept on a new character** opens the full character form. The accept route reads only the name and the style. So Accept on the form sends the joined English and the style to the accept route, then sends the other fields to the character PATCH. The accept route does not change.
- **Flagged and rejected character proposals** follow Glossary: a crimson reason line, and a plain block with Restore. The mockup has neither.
- **Roll back on an accepted character proposal goes away.** Characters have no History. Delete or Edit undoes an accept.
- **Delete asks once**, on Characters and on Glossary. The Part B review asked for it before Part E removes the Settings editors.

**Server:**
- **Unnamed tags skip orphaned lines,** in the Characters list and the waiting count only (`GET /speakers` and `reference_counts`). It matches the character line counts, which already skip orphans. `attach_name_parts`, Reference's new-speaker candidates and the pipeline's speaker naming are unchanged.
- **The `/lines` `speaker` filter compares trimmed tags,** on both sides.

**Carry-overs from Part B:**
- **j and k are ignored only while an alert dialog or a modal dialog is open** (`[role="alertdialog"], [role="dialog"][aria-modal="true"]`). The assistant panel and the AGY usage popover no longer block them.
- **A when-note typed in a new form's Keep box counts as unsaved**, so the guard asks before it is lost.

**Code:**
- **`characterDraft.ts` stays under `components/settings/characters/`** and is imported from there. Part E moves it when it removes the Settings editor.
- **This part has 9 tasks**, against the master plan's "about 8". The two refactors are separate tasks, so a reviewer can reject either alone.

---

## File structure

**Backend:**
- Modify `backend/app/characters.py` (`unassigned_speakers`: skip orphaned lines).
- Modify `backend/app/api/line_scope.py` (`scope_query`: trimmed speaker match).
- Tests: `backend/tests/api/test_characters_api.py`, `backend/tests/api/test_line_scope.py`.

**Frontend, shared** (`frontend/src/components/reference/`):
- `RefList.tsx` (new, Task 1): the list shell.
- `GlossaryList.tsx` (Task 1): becomes a wrapper on `RefList`.
- `useTabData.ts` (new, Task 2): load, write, re-read and motion state.
- `GlossaryTab.tsx` (Task 2): moves onto `useTabData`.
- `ConfirmDelete.tsx` (new, Task 2).
- `fold.ts` (new, Task 3): the search fold, moved out of `glossaryRows.ts`.
- `SampleLines.tsx` (Task 6): takes line filters instead of a term.

**Frontend, Characters** (`frontend/src/components/reference/`):
- `characterRows.ts`: the row model.
- `CharactersTab.tsx`, `CharactersList.tsx`: the tab and its list.
- `CharacterDetail.tsx`, `StyleChange.tsx`: the read view.
- `NewCharacterView.tsx`, `SpeakerTagView.tsx`: the other detail states.
- `CharacterForm.tsx`, `TagChips.tsx`: the form.
- `CharactersEmpty.tsx`: the empty state.

**Frontend, other:**
- `pages/ReferencePage.tsx`: renders `CharactersTab`.
- `types.ts`, `services/api.ts`: `LinesParams.character_id`, and the `judged` field on the character payload.
- `components/settings/VndbPanel.tsx`: exports `importSummary`.
- `components/lines/LineCard.tsx`: the Scripts link.
- `e2e/layout.spec.ts`.

---

### Task 1: Shared list shell, and j/k behind a non-modal dialog

**Files:**
- Create: `frontend/src/components/reference/RefList.tsx`, `RefList.test.tsx`
- Modify: `frontend/src/components/reference/GlossaryList.tsx`
- Test: `frontend/src/components/reference/GlossaryList.test.tsx` (stays green, unchanged)

**Interfaces:**
- Produces, in `RefList.tsx`:
  ```ts
  export interface RefListRow { id: string; title: string; subline: string; right: ReactNode }
  export interface RefListGroup { key: string; label: string; count: number; waiting?: boolean; rows: RefListRow[] }
  export interface RefListProps {
    label: string                // <section aria-label>
    searchLabel: string          // the search input's aria-label
    placeholder: string
    query: string; onQuery: (q: string) => void
    chips: Chip[]; filter: string; onFilter: (f: string) => void; chipsLabel: string
    groups: RefListGroup[]       // a group with no rows is left out
    selectedId: string | null; leavingId: string | null; arrivedIds: ReadonlySet<string>
    onSelect: (id: string, opts?: { replace?: boolean }) => void
    action?: ReactNode           // the header button (Add term, Add character)
    footer: ReactNode
    emptyText: string            // shown when every group is empty
  }
  export function RefList(p: RefListProps): JSX.Element
  export const MOVE_MS = 260     // moved here; GlossaryList re-exports it
  ```
- `GlossaryList` keeps its props and exports. It maps its rows to `RefListRow`, with the pill as `right` (`rowPill`) and `rowSubline`. The Glossary footer (`j` `k` move, `/` search) is its `footer`.

- [ ] **Step 1: Write the failing tests** in `RefList.test.tsx`:
  - `renders groups in order with their counts and leaves out an empty one`: three groups (one empty) give two `h3` headings, `Waiting for you 2` and `In this game 1`. The waiting heading has the ochre ink class.
  - `j and k move through every group in order and replace the URL entry`: `onSelect` is called with `('b', { replace: true })` after `j` from `a`.
  - `slash focuses the search`.
  - `j is ignored while an alert dialog is open`: render a `<div role="alertdialog">` beside it; `onSelect` is not called.
  - `j is ignored while a modal dialog is open`: `<div role="dialog" aria-modal="true">`; not called.
  - `j still moves while a non-modal dialog is open`: `<div role="dialog">` (the assistant panel) and `<div role="dialog" aria-modal="false">`; `onSelect` is called.
  - `the selected row has aria-current and the leaving and arrived classes apply`: `ref-leaving` on `leavingId`, `ref-arrived` on an id in `arrivedIds`.
- [ ] **Step 2: Run them, expect FAIL** (module missing): `cd frontend && npx vitest run src/components/reference/RefList.test.tsx`
- [ ] **Step 3: Implement `RefList`.** Move the row, group, search, chips, footer and key handling out of `GlossaryList.tsx`. The key guard is `document.querySelector('[role="alertdialog"], [role="dialog"][aria-modal="true"]') || search.current?.checkVisibility?.() === false`. Then rewrite `GlossaryList` on top of it.
- [ ] **Step 4: Run the tests:** `npx vitest run src/components/reference` must pass with `GlossaryList.test.tsx` and `GlossaryTab.test.tsx` unchanged. If a test in those files has to change, it is not a refactor: stop and report why.
- [ ] **Step 5: Commit:** `refactor: shared Reference list shell; j/k ignore only modal dialogs`

---

### Task 2: Shared tab state, the when-note guard and Delete with a confirm

**Files:**
- Create: `frontend/src/components/reference/useTabData.ts`, `useTabData.test.tsx`, `ConfirmDelete.tsx`, `ConfirmDelete.test.tsx`
- Modify: `frontend/src/components/reference/GlossaryTab.tsx`, `EntryDetail.tsx`, `EntryForms.tsx`
- Test: `GlossaryTab.test.tsx`, `EntryForms.test.tsx`, `EntryDetail.test.tsx`

**Interfaces:**
- Consumes: `useLatestReply(scope)` from `useLatestReply.ts`; `detailMessage`, `ApiError`.
- Produces, in `useTabData.ts`:
  ```ts
  export function useTabData<S>(opts: {
    slug: string
    reloadKey: number
    item: string | null                    // the current ?item=, to bind write errors
    load: (slug: string) => Promise<S>
    idsOf: (sources: S) => string[]        // every row id, for the arrived highlight
    onChanged: () => void
  }): {
    sources: S | null
    failed: boolean
    retry: () => void                      // re-read this tab
    busy: boolean                          // a write in flight, or its re-read pending
    rereading: boolean
    error: string | null                   // the last write's message, while ?item= is unchanged
    leavingId: string | null
    arrivedIds: ReadonlySet<string>
    markArrived: (ids: string[]) => void
    act: <T>(call: () => Promise<T>, then?: (result: T) => void) => Promise<void>
    leave: <T>(rowId: string, call: () => Promise<T>) => Promise<T>
  }
  export function useHeldRow<R>(linked: R | null, fallback: R | null, rereading: boolean): R | null
  ```
  The behaviour is GlossaryTab's today, moved as it is:
  - the sequence-guarded load;
  - `writeSeq`, so only a load issued after the write ends the re-read and the leave motion;
  - 404 and 409 re-read, and a 404 shows no message;
  - `ARRIVED_MS` 1400 for ids new since the previous load;
  - the leave motion with `MOVE_MS`, skipped under reduced motion.
  `useHeldRow` returns `linked ?? held` while re-reading, else `linked ?? fallback`, and holds the last row shown outside a re-read.
- Produces, in `ConfirmDelete.tsx`: `export function ConfirmDelete({ onConfirm, disabled }: { onConfirm: () => void; disabled?: boolean }): JSX.Element`. The parent keys it by the item, so moving to another item resets it.

- [ ] **Step 1: Write the failing tests:**
  - `useTabData.test.tsx`, through a small harness component:
    - `a load slower than two reloads still lands`;
    - `an older reply does not overwrite a newer one`;
    - `a successful write holds busy until a load issued after it lands`;
    - `a 409 shows the server detail and re-reads; a 404 re-reads and shows nothing`;
    - `the write error clears when item changes`;
    - `ids new since the last load are marked arrived, then cleared after 1400 ms`.
  - `ConfirmDelete.test.tsx`:
    - `the first click asks, the second confirms`: `onConfirm` is called once, after the click on `Confirm delete`;
    - `Cancel and Escape put Delete back`.
  - `EntryDetail.test.tsx`: `Delete asks for a confirm before deleting`.
  - `EntryForms.test.tsx`: `a typed when-note reports unsaved changes`. `onDirtyChange` gets `true` after typing in "When should this form be used?", then `false` when it is cleared.
  - `GlossaryTab.test.tsx`: update the existing delete test to click `Confirm delete`. This is the only edit an existing Glossary test may take in this task.
- [ ] **Step 2: Run them, expect FAIL:** `npx vitest run src/components/reference`
- [ ] **Step 3: Implement.**
  - Move the state into `useTabData` and `useHeldRow`, and rewrite `GlossaryTab` on them.
  - `EntryDetail` takes `onDirtyChange` and passes it through `EntryForms` to the new-form box. The box calls `useReportDirty(whenNote.trim() !== '', onDirtyChange)`.
  - `EntryDetail` uses `ConfirmDelete` keyed by the entry id. GlossaryTab passes its `onDirtyChange` down.
- [ ] **Step 4: Run:** `npx vitest run src/components/reference src/pages/ReferencePage.test.tsx`. Expect PASS.
- [ ] **Step 5: Commit:** `refactor: shared Reference tab state; when-note guard and Delete confirm on Glossary`

---

### Task 3: Server tag fixes, client types and the character row model

**Files:**
- Modify: `backend/app/characters.py` (`unassigned_speakers`), `backend/app/api/line_scope.py` (`scope_query`)
- Test: `backend/tests/api/test_characters_api.py`, `backend/tests/api/test_line_scope.py`, `backend/tests/test_reference_counts.py`
- Create: `frontend/src/components/reference/fold.ts`, `characterRows.ts`, `characterRows.test.ts`
- Modify: `frontend/src/components/reference/glossaryRows.ts` (import the fold from `fold.ts`), `frontend/src/types.ts`

**Interfaces:**
- Backend:
  - `unassigned_speakers(db, *, skip_orphans: bool = False)`: with `skip_orphans=True` it counts and lists only lines whose status is not `orphaned`. `GET /speakers` and `reference_counts` pass `True`. `attach_name_parts` keeps the default, so speaker naming is unchanged.
  - `scope_query(..., speaker=...)` filters with `trim(Line.speaker_raw, " \t　") == speaker.strip(" \t　")`. Reuse the trim characters `unassigned_speakers` uses.
- `types.ts`:
  - `LinesParams` gains `character_id?: number`.
  - `CharacterPayload` gains `judged?: { verdict: string; reason?: string; gate?: string; runner?: string }`.
- Produces, in `fold.ts`: `export function fold(text: string): string`. It returns NFKC, then lower case.
- Produces, in `characterRows.ts`:
  ```ts
  export type CharacterRow =
    | { kind: 'character'; id: string; character: CharacterOut }                                 // id `c<id>`
    | { kind: 'proposal'; id: string; proposal: CharacterProposal; character: CharacterOut | null } // id `p<id>`; character = the one holding a style proposal's key
    | { kind: 'tag'; id: string; tag: string; lines: number }                                    // id `t<tag>`
  export interface CharacterSources { characters: CharacterOut[]; proposals: CharacterProposal[]; speakers: SpeakerOut[] }
  export interface CharacterRows { waiting: CharacterRow[]; game: CharacterRow[]; noLines: CharacterRow[]; rejected: CharacterRow[] }
  export type CharacterFilter = 'all' | 'waiting' | 'unnamed' | 'no-lines' | 'rejected'
  export function buildCharacterRows(s: CharacterSources): CharacterRows
  export function filterCharacterRows(rows: CharacterRows, filter: CharacterFilter, query: string): CharacterRows
  export function findCharacterRow(rows: CharacterRows, id: string | null): CharacterRow | null
  export function characterPill(row: CharacterRow): { label: string; tone: 'ochre' | 'crimson' | 'neutral' } | null
  export function characterSubline(row: CharacterRow, hasCharacters: boolean): string
  export function linesLabel(n: number): string      // '1 line', '1,020 lines', '0 lines'
  export function barWidth(lines: number, most: number): string   // '0%' | e.g. '34.9%' (max 3, …)
  export function tagsOf(c: CharacterOut): string[]  // [name_jp, ...aliases]
  export function nameBoxOf(c: CharacterOut): string // speaker_en || given_en || name_en || ''
  export function joinName(family: string, given: string): string
  ```
  Rules:
  - **waiting:**
    - open proposals (status `pending` or `flagged`) in server order;
    - then unnamed tags in server order. A tag that is the key of an open proposal is left out.
  - **game:** characters with `lines > 0`, by lines (most first), then id.
  - **noLines:** characters with 0 lines, by id.
  - **rejected:** rejected proposals in server order. Accepted proposals make no row.
  - **Search:** fold the query and match a substring of:
    - a character's Japanese name, English, family, given, name box and aliases;
    - a proposal's key and `payload.name`, plus its character's names;
    - a tag's text.
  - **filter:**
    - `all` shows waiting, game and noLines;
    - `waiting` shows waiting only;
    - `unnamed` shows only waiting tag rows;
    - `no-lines` shows noLines only;
    - `rejected` shows rejected only.
  - **Pills:**
    - Style proposed (`is_new` false) and New character, ochre;
    - Flagged when the status is `flagged`, crimson;
    - Rejected, neutral;
    - Unnamed, crimson;
    - none on a character row.

- [ ] **Step 1: Write the failing backend tests:**
  - `test_speakers_skip_orphaned_lines`: a tag whose only lines are orphaned is not listed, and a tag with one live and one orphaned line counts 1.
  - `test_reference_counts_skip_a_tag_with_only_orphaned_lines`.
  - `test_attach_name_parts_still_sees_a_tag_with_only_orphaned_lines` (the default keeps today's behaviour).
  - `test_speaker_filter_matches_a_tag_with_spaces_around_it`: lines with `speaker_raw` ` 店長　` and `店長` both match `speaker=店長`, and `speaker=" 店長"` matches both too.
- [ ] **Step 2: Run, expect FAIL:** `cd backend && .venv/bin/python -m pytest tests/api/test_characters_api.py tests/api/test_line_scope.py tests/test_reference_counts.py -q`
- [ ] **Step 3: Implement the two server changes,** then run the three files: PASS.
- [ ] **Step 4: Write the failing `characterRows.test.ts`:**
  - `a style proposal and its character give a waiting row and a game row`.
  - `a tag with an open new-character proposal is not an unnamed row; with only a rejected one it is`.
  - `a style proposal whose key no character holds keeps its row, with character null`.
  - `game rows sort by lines, most first; no-lines rows by id`.
  - `findCharacterRow resolves t<tag> to the tag, then the open proposal, then the holding character, then the rejected proposal`.
  - `search folds fullwidth and case: "ＲＩＡ" finds Ria; "りあ" finds a character with that alias`.
  - `each filter keeps only its groups`.
  - `sublines`:
    - `Ria · 412 lines`;
    - `No character holds this tag · 214 lines`;
    - `214 lines` when there are no characters;
    - `1 line`;
    - `1,020 lines`.
  - `barWidth`: `(0, 1020)` gives `'0%'`, `(12, 1020)` gives `'3%'` and `(1020, 1020)` gives `'100%'`.
  - `nameBoxOf falls back to the given name, then English`.
- [ ] **Step 5: Run, expect FAIL,** then implement `fold.ts` and `characterRows.ts`, and switch `glossaryRows.ts` to `fold`. Run `npx vitest run src/components/reference`: PASS.
- [ ] **Step 6: Commit:** `feat: character row model; unnamed tags skip orphans and match trimmed`

---

### Task 4: Characters tab list, page wiring, VNDB footer and the Scripts link

**Files:**
- Create: `frontend/src/components/reference/CharactersTab.tsx`, `CharactersTab.test.tsx`, `CharactersList.tsx`, `CharactersList.test.tsx`
- Modify: `frontend/src/pages/ReferencePage.tsx`, `frontend/src/components/settings/VndbPanel.tsx`, `frontend/src/components/lines/LineCard.tsx`
- Test: `pages/ReferencePage.test.tsx`, `components/lines/LineCard.test.tsx`

**Interfaces:**
- Consumes:
  - `RefList` (Task 1), `useTabData` and `useHeldRow` (Task 2), `characterRows` (Task 3);
  - `getCharacters`, `getProposals(slug, 'character')`, `getSpeakers`, `getProject`, `importVndb`.
- Produces:
  - `export function CharactersTab(p: TabProps): JSX.Element`.
  - `export function CharactersList(p: { rows: CharacterRows; hasCharacters: boolean; filter: CharacterFilter; onFilter: (f: CharacterFilter) => void; onAddCharacter: () => void; addDisabled: boolean; footer: ReactNode } & Pick<RefListProps, 'selectedId' | 'leavingId' | 'arrivedIds' | 'query' | 'onQuery' | 'onSelect'>): JSX.Element`. In this task `onAddCharacter` is a no-op; Task 8 wires it.
  - In `VndbPanel.tsx`: `export function importSummary(r: VndbImportOut): string`, today's wording moved out of the component.
- **The tab:**
  - Its detail in this task renders nothing for a row. Tasks 6 to 8 fill it.
  - It has the phone pattern (list, then detail with a `Back to list` button) and `useAssistantFocus({ proposal_id })` for a proposal row.
  - With no `?item=`, desktop opens the first waiting row, else the first game row.
- **The footer:** `VNDB v24519` and an **Import names again** button. It calls `importVndb(slug)`, then shows `importSummary` as `role="status"` in the footer, then re-reads the tab and the VNDB id. An error shows `Could not import from VNDB.` (or the server's detail) in crimson. It reads `VNDB not linked` when the project has no `vndb_id`.
- **LineCard:**
  - The link "Name this speaker in Characters" goes to `/p/<slug>/reference?tab=characters&item=t<tag>`, where the tag is the trimmed `speaker_raw`.
  - Build it with `URLSearchParams`.

- [ ] **Step 1: Write the failing tests:**
  - `CharactersList.test.tsx`:
    - the chips and their order;
    - the search placeholder;
    - the group headings with counts;
    - a game row shows `1,020 lines` and a bar whose fill width is `100%`;
    - a waiting row shows its pill and subline;
    - the footer slot renders.
  - `CharactersTab.test.tsx`, with `services/api` mocked:
    - `loads and lists waiting, game and no-lines groups`;
    - `opens the first waiting row on desktop`;
    - `?item=t店長 opens the character that now holds 店長`;
    - `Import names again shows the summary and re-reads`;
    - `VNDB not linked when the project has none`;
    - `the filter chip writes ?filter=no-lines`.
  - `ReferencePage.test.tsx`: `the Characters tab renders the Characters list, not the proposal queue`.
  - `LineCard.test.tsx`: the link `href` is `/p/s/reference?tab=characters&item=t%E5%BA%97%E9%95%B7` for `speaker_raw` `店長 `.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** `ReferencePage` renders `<CharactersTab key={slug} {...tabProps} />` for `tab === 'characters'`, and `ProposalQueue` stays for Style guide only.
- [ ] **Step 4: Run:** `npx vitest run src/components/reference src/pages/ReferencePage.test.tsx src/components/lines src/components/settings/VndbPanel.test.tsx`. Expect PASS.
- [ ] **Step 5: Commit:** `feat: Characters tab list with groups, VNDB footer and Scripts link`

---

### Task 5: Character form

**Files:**
- Create: `frontend/src/components/reference/CharacterForm.tsx`, `CharacterForm.test.tsx`, `TagChips.tsx`
- Consumes: `characterDraft.ts` from `components/settings/characters/` (`Draft`, `draftOf`, `toBody`, `addAlias`, `GENDERS`); `useBaseline`, `useReportDirty`; `fieldStyles`; `JaName`; `joinName` (Task 3).

**Interfaces:**
- Produces:
  ```ts
  export type FormMode = 'edit' | 'accept' | 'new'
  export interface CharacterFormProps {
    mode: FormMode
    initial: CharacterBody             // prefilled fields; the tab builds it per mode
    tagOf?: { tag: string; characters: CharacterOut[]; onAddTag: (characterId: number) => void }  // new from a tag only
    busy: boolean
    error: string | null
    onSave: (body: CharacterBody) => void
    onCancel: () => void
    onDirtyChange: (dirty: boolean) => void
  }
  export function CharacterForm(p: CharacterFormProps): JSX.Element
  ```
  `onSave` gets `toBody(draft)`, so a typed tag still in the input is committed.

- [ ] **Step 1: Write the failing tests:**
  - `the heading pair follows the Japanese, Family and Given fields`: typing Family `Asakura`, Given `Ria` shows `Asakura Ria`; clearing both shows `none`.
  - `the Name box placeholder is the given name, else the joined English`.
  - `the save button reads Save, Accept or Add character by mode, and is disabled while the Japanese name is blank`.
  - `gender options are Not set, male, female, non-binary, ambiguous, both, none`.
  - `the Japanese name is a fixed first tag chip; Enter in "Add a speaker tag" adds an alias without submitting; × removes it`.
  - `a duplicate or the Japanese name is not added as an alias`.
  - `an initial alias equal to the Japanese name shows once and is not sent; after renaming the Japanese name it shows as a removable alias and is sent`.
  - `onSave gets the body with a pending tag committed`.
  - `the tag-of row adds the tag to the chosen character; Add tag is disabled until one is chosen`. The options read `<Japanese> <English>`.
  - `editing reports dirty; a parent re-render with the same initial keeps the typed text`. This is the poll case.
  - `the error shows in crimson`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement `CharacterForm` and `TagChips`.** The grid is `grid-cols-2 min-[1180px]:grid-cols-3 max-[720px]:grid-cols-1`. Speaking style and Notes span all columns.
- [ ] **Step 4: Run:** `npx vitest run src/components/reference/CharacterForm.test.tsx`. Expect PASS.
- [ ] **Step 5: Commit:** `feat: character form with live heading and speaker tag chips`

---

### Task 6: Character read view: facts, style change, notes, lines, Edit and Delete

**Files:**
- Create: `frontend/src/components/reference/CharacterDetail.tsx`, `CharacterDetail.test.tsx`, `StyleChange.tsx`, `StyleChange.test.tsx`
- Modify: `frontend/src/components/reference/SampleLines.tsx` (and its Glossary callers), `CharactersTab.tsx`
- Test: `SampleLines.test.tsx`, `CharactersTab.test.tsx`, `EntryDetail.test.tsx`, `ProposalView.test.tsx`

**Interfaces:**
- Changes `SampleLines` to:
  ```ts
  export function SampleLines(p: {
    slug: string
    params: Pick<LinesParams, 'source' | 'character_id' | 'speaker'>
    mark?: { source?: string[]; english?: string[] }
  }): JSX.Element | null
  ```
  - Glossary passes `params={{ source: term }}` and `mark={{ source: [term], english: forms }}`.
  - The parent keys it by the params.
- Produces:
  - `export function StyleChange(p: { proposal: CharacterProposal; busy: boolean; onAccept: (style?: string) => void; onReject: () => void; onRestore: () => void; onDirtyChange: (d: boolean) => void; focused: boolean }): JSX.Element`.
    - It renders the ochre block for pending or flagged, with the flagged reason line, and a plain rule block with **Restore** for rejected.
    - Its samples are `proposal.samples` (Japanese, English, `#line` link).
    - **Edit, then accept** shows a textarea with the style, **Accept** and **Cancel**. A changed text reports dirty, and Accept sends it.
  - `export function CharacterDetail(p: { slug: string; character: CharacterOut | null; style: CharacterProposal | null; focusStyle: boolean; busy: boolean; error: string | null; onAcceptStyle: (style?: string) => void; onRejectStyle: () => void; onRestoreStyle: () => void; onEdit: () => void; onDelete: () => void; onDirtyChange: (d: boolean) => void }): JSX.Element`.
    - With `character` null (a style proposal whose character is gone), the heading pair is `style.key` and `style.payload.held.name_en`. It has no facts strip and no Edit or Delete, only the style block.
    - **Which style it gets:**
      - for a `p` row of a style proposal, that proposal (pending, flagged or rejected), with `focusStyle` true;
      - for a `c` row, the open style proposal whose key is the character's `name_jp`, else none.
- **CharactersTab writes** (all through `act`):
  - Accept style: `leave(row.id, () => acceptProposal(slug, id, style ? { style } : undefined))`. Then clear dirty and move to `c<character id>`.
  - Reject: `leave` the row, then move to the next waiting row (Glossary's `nextAfter`).
  - Restore: move to `p<id>`.
  - Edit opens `CharacterForm` in `edit` mode (`initial` from the character). Save calls `updateCharacter`, clears dirty and closes the form.
  - Delete calls `deleteCharacter` and moves to no item.
  - The open form closes when `?item=` changes, as Glossary's edit does.

- [ ] **Step 1: Write the failing tests:**
  - `SampleLines.test.tsx`:
    - `asks /lines with character_id and shows 5, then 10 more`;
    - `marks the source and English terms it is given`.
    - The existing Glossary tests are updated to the new props.
  - `CharacterDetail.test.tsx`:
    - `the facts strip lists Family name, Given name, Name box, Gender, Speaker tags, Lines, VNDB in order, with none for empty`;
    - `Name box falls back to the given name`;
    - `the VNDB fact links to https://vndb.org/c4521`;
    - `Notes is left out when empty`;
    - `Speaking style reads none when empty`;
    - `a gone character shows the key and the held English with the style block only`.
  - `StyleChange.test.tsx`:
    - `the proposed style is inside ins`;
    - `Accept sends no edit`;
    - `Edit, then accept sends the edited text and reports dirty`;
    - `a flagged proposal reads "Flagged by the judge: <gate>"`;
    - `"Flagged by the name check: …" for runner name check`;
    - `a rejected one shows Restore and no Accept`.
  - `CharactersTab.test.tsx`:
    - `accepting a style lands on the character with no live buttons until the re-read`;
    - `a 409 on accept shows the server text`;
    - `Edit then Save sends the PATCH body and closes the form`;
    - `the poll keeps a typed edit`;
    - `Delete needs Confirm delete`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run:** `npx vitest run src/components/reference src/pages/ReferencePage.test.tsx`. Expect PASS.
- [ ] **Step 5: Commit:** `feat: character read view with style change, lines, edit and delete`

---

### Task 7: Proposed new character and unnamed tag

**Files:**
- Create: `frontend/src/components/reference/NewCharacterView.tsx`, `NewCharacterView.test.tsx`, `SpeakerTagView.tsx`, `SpeakerTagView.test.tsx`
- Modify: `CharactersTab.tsx`, `CharactersTab.test.tsx`

**Interfaces:**
- Produces:
  - `export function NewCharacterView(p: { slug: string; proposal: CharacterProposal; busy: boolean; error: string | null; onAccept: () => void; onEditThenAccept: () => void; onReject: () => void; onRestore: () => void }): JSX.Element`.
    - Facts strip: Family name `none`, Given name `payload.name`, Name box `payload.name`, Gender `none`, Speaker tags `[key]`, Lines `payload.line_count`.
    - Speaking style is `payload.style`.
    - Lines comes from `SampleLines` with `params={{ speaker: key }}`.
    - A flagged proposal shows the reason line under the heading.
  - `export function SpeakerTagView(p: { slug: string; tag: string; lines: number; error: string | null; onEdit: () => void }): JSX.Element`.
    - The heading label is `Speaker tag`, and the only button is **Edit**.
    - The facts strip holds Lines only.
    - The Lines section uses `params={{ speaker: tag }}`.
- **CharactersTab writes:**
  - **Accept a new character:**
    - `leave` the `p` row, then `acceptProposal(slug, id)`;
    - then move to `t<key>`, which resolves to the new character after the re-read.
  - **Edit, then accept:**
    - opens the form in `accept` mode, prefilled: `name_jp` = key, `aliases` = `[key]`, `given_en` = `payload.name`, `personality_prompt` = `payload.style`, other fields empty;
    - **Accept** calls `acceptProposal(slug, id, { name: joinName(family, given), style })`;
    - then `getCharacters(slug)`, to find the character whose `name_jp` is the key;
    - then `updateCharacter(slug, thatId, body)` with the whole form body;
    - then clear dirty and move to `t<body.name_jp>`.
    - If the PATCH fails, its error shows and the character stays as the accept made it.
  - **Edit on a tag:**
    - opens the form in `new` mode with `name_jp` = tag, `aliases` = `[tag]` and the `tagOf` row;
    - **Add character** calls `leave(t row, () => createCharacter(slug, body))`, then clears dirty and moves to `c<new id>`.
  - **Add tag:** `leave(t row, () => updateCharacter(slug, id, { aliases: [...aliases, tag] }))`, then clear dirty and move to `c<id>`.
  - **Reject and Restore:** as in Task 6.

- [ ] **Step 1: Write the failing tests:**
  - `NewCharacterView.test.tsx`:
    - `the heading is the key over the proposed English, with Accept, Edit then accept, Reject`;
    - `facts show Given name and Name box from the proposal and Gender none`;
    - `a rejected proposal shows Restore only`;
    - `a flagged one shows the reason`.
  - `SpeakerTagView.test.tsx`:
    - `the heading label is Speaker tag with Edit only`;
    - `Lines asks /lines with speaker=<tag>`.
  - `CharactersTab.test.tsx`:
    - `Accept on a new character moves to t<key> and then shows the character`;
    - `Edit, then accept sends name and style to accept, then the rest to the character PATCH`;
    - `Add character from a tag creates it and opens it with the arrived highlight`;
    - `Add tag adds the alias and opens that character`;
    - `a 409 on Add character keeps the form and shows "…is already held by…"`;
    - `Add character after renaming the Japanese name sends the tag as an alias, and the tag row leaves Waiting`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run:** `npx vitest run src/components/reference`. Expect PASS.
- [ ] **Step 5: Commit:** `feat: proposed new character and unnamed speaker tag on Characters`

---

### Task 8: Empty state and Add character

**Files:**
- Create: `frontend/src/components/reference/CharactersEmpty.tsx`, `CharactersEmpty.test.tsx`
- Modify: `CharactersTab.tsx`, `CharactersTab.test.tsx`

**Interfaces:**
- Consumes: `searchVndb`, `importVndb`, `importSummary` (Task 4).
- Produces: `export function CharactersEmpty(p: { slug: string; onImported: (r: VndbImportOut) => void; onAddByHand: () => void }): JSX.Element`.
- **Strings kept from `VndbPanel`:** `No novel found.`, `Could not search VNDB.`, `Could not import from VNDB.`.
- **The tab** shows `CharactersEmpty` when there are no characters and `?item=` resolves nothing. It does not fall back to the first waiting row there.
- **Import characters:** after an import, the tab shows the summary as `role="status"` above the list and re-reads the tab and the VNDB id.
- **Opening a blank form:**
  - **Add a character by hand** and the list's **Add character** open the form in `new` mode, blank, with no tag-of row.
  - Add character is disabled while a form is open.
  - Saving moves to `c<new id>`.

- [ ] **Step 1: Write the failing tests:**
  - `CharactersEmpty.test.tsx`:
    - `searches VNDB and lists title, Japanese title and date`;
    - `the first Import characters is primary`;
    - `Import characters imports that id and reports the result`;
    - `No novel found. on zero hits`;
    - `Add a character by hand calls onAddByHand`.
  - `CharactersTab.test.tsx`:
    - `with no characters the detail is No characters yet, and the list shows tags with N lines`;
    - `a tag picked in the empty state opens its detail`;
    - `Add character opens a blank form and is disabled while it is open`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run:** `npx vitest run src/components/reference`. Expect PASS.
- [ ] **Step 5: Commit:** `feat: Characters empty state with VNDB import and Add character`

---

### Task 9: Layout checks: both themes, two widths and a phone

**Files:**
- Modify: `frontend/e2e/layout.spec.ts`

**Interfaces:** follow Part B's `mockGlossaryTab` pattern. A `mockCharactersTab(page, data)` routes:
- `reference/state`, with `tabs.characters` matching the waiting rows;
- `characters`, `proposals?*` (kind character), `speakers` and the project;
- `lines?*`;
- `vndb/search?*`.

Its data holds:
- a style proposal and a flagged new character;
- an unnamed tag `カフェの店長さん` with 214 lines;
- a character with a 20-character name with no `・`;
- a character with 5 aliases;
- a character with 0 lines.

- [ ] **Step 1: Add the tests:**
  - **`Reference Characters list and detail fit in both themes at 896 and 1440`.** For each theme and width, check that:
    - each row's title glyphs, measured with a Range plus `scrollWidth <= clientWidth + 1` as in Part B, stay inside the row;
    - the pill and the line count each stay on one line;
    - the facts strip and the style block stay inside the detail card;
    - the five tag chips wrap inside the strip;
    - the page has no sideways scroll.
  - **`Reference Characters form fits at 896 and 1440`:** Edit on the long-named character. The form has two columns at 896 and three at 1440, and nothing overflows the card.
  - **`Reference Characters empty state fits`:** no characters, two VNDB results. Run it in both themes at 1440.
  - **`on a phone the Characters list opens a detail with a back link`** (390 px): the list shows; picking the tag hides the list and shows the detail; `Back to list` returns; the form is one column.
- [ ] **Step 2: Run:** `cd frontend && npm run build && npx playwright test e2e/layout.spec.ts -g "Reference"`. Expect PASS. Prove each new title check RED once by removing `overflow-wrap:anywhere` from `.ja-name` (then restore it), as Part B did.
- [ ] **Step 3: Commit:** `test: Reference Characters layout in both themes, two widths and a phone`

---

## After the last task

- **Backend:** `cd backend && .venv/bin/python -m pytest -n auto`. Expect the known Siglus failures only.
- **Frontend:** `cd frontend && npm test -- --run && npm run build && npm run lint && npx playwright test e2e/layout.spec.ts`. Run vitest alone, because under load two timing tests can flake. The narrow-log e2e failure is known.
- **AGENTS.md:** add a "Reference merge, Part C" entry under "Where the plan stands", covering:
  - what the part built;
  - the calls above;
  - that it is not deployed until Part D;
  - the test counts.
  - Remove the two Part C items from Part B's "Open" list, and keep the poll-cost watch.
- **Field check** (owner's Windows box, with Part D): on `dc5fl` or `daunyasan`, in Light and Dark at 896 and 1440 px and on a phone, check:
  - a Run Reference that proposes speaking styles and new speakers;
  - accepting one of each;
  - Add character from an unnamed tag, and Add tag;
  - Import names again on a VNDB-linked project;
  - the Scripts "Name this speaker in Characters" link;
  - Delete with its confirm.
