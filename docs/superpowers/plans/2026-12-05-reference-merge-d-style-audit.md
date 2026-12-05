# Reference merge, Part D: Style guide and Audit tabs. Implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the interim Style guide queue and the old Audit panel on Reference with the Style guide tab and the Audit tab of the spec. With this part, Parts A to D can deploy together.

**Architecture:**
- **Server:** three small changes in Task 1. `GET /lines` takes `ids=`; `GET /style-guide/history` also returns the guide text and the character limit; and one log line is reworded. No new table or route.
- **Style guide tab** (`components/reference/`):
  - It loads the history route and the style guide proposals. It never reads the project, so the 2 s poll does not run `project_out`.
  - Its parts are:
    - the meter;
    - the waiting addition box;
    - the guide as plain text, or the whole-guide editor;
    - the History timeline.
- **Audit tab:**
  - It loads `GET /audit` through `useTabData`.
  - A pure module (`auditRows.ts`) builds the rows. The list is a `RefList`.
  - The detail renders each state, and the renderings fetch their example lines by id.
  - The old `AuditPanel` and `AuditCard` go. The page header already owns the audit run line and Stop.
- The interim `ProposalQueue` and the old `components/setup` list and detail go when the Style guide tab lands.

**Tech Stack:** FastAPI, SQLAlchemy, pytest; React 19, react-router data router, Tailwind 4, vitest + Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-04-reference-merge-design.md` (sections "Page", "Style guide tab", "Audit tab", "Behaviour carried over", "Calls made without the owner"). Mockup: `docs/superpowers/specs/assets/2026-12-04-reference-merge-mockup-v2.html` (Style guide and Audit views). Parts A, B and C are on local `main` (`acf45b42`, `e1b85c5e`, `64e92093`). Part C's plan, `docs/superpowers/plans/2026-12-05-reference-merge-c-characters.md`, shows the shared pieces this part reuses (`RefList`, `useTabData`, `useHeldRow`, `RefPill`, `CharacterFacts`).

## Global Constraints

**UI rules** (as Parts B and C):
- No gradients or shadows, no emoji, robot or sparkle icons, no all-caps labels. IBM Plex Sans everywhere.
- Monospace only in tag chips, the in-game message window and History revision ids. The style guide text, its History and the audit renderings are not monospace.
- No captions, provenance headers or "applies from now on" hints: labels, data and actions only. The texts this plan fixes are the only sentences.
- Rounded flat cards: 10 px radius, 1 px rule. Controls are 6 px, and status chips are pills.
- Japanese text carries `lang="ja"`.
- All motion is off under `prefers-reduced-motion`: the `.ref-leaving` and `.ref-arrived` classes already handle it, and `scrollIntoView` uses `behavior: 'auto'` then.

**Style guide tab:**
- **One card.** At 1280 px and up (`xl:`) it has two columns: the guide at `minmax(0,76ch)` and **History** at `minmax(300px,1fr)`, with a 64 px column gap (`gap-x-16`). History is `sticky top-0 self-start` inside the card, which scrolls. Below 1280 px, History comes under the guide after `border-t border-rule`, with `mt-8 pt-6`.
- **Top row:** the meter at the left and **Edit** at the right. There is no title.
  - The meter reads `8,926 of 10,500 characters`, using en-US grouping. It has a 120 × 4 px bar (track `bg-paper`, fill `bg-indigo-line`).
  - At or above the limit, the label and the fill are crimson. Save stays allowed.
  - The count is in code points (`[...text].length`), as the server's `len`.
- **Waiting addition,** above the guide, in an ochre box (`rounded-card border border-need-line bg-need-bg`), with these parts in order:
  - **The rule lines** as plain text (`whitespace-pre-wrap`), with a 2 px ochre left border.
  - **The note line:** `Will be added to Project rules.`, then `Reference's note: <note>` when the proposal has a note, then `Lines #38 #336 #2210` (`LineLink`) when it has samples. The line is muted, `text-meta`.
  - **The buttons:** **Add to guide** (primary), **Edit, then add**, and **Reject** (quiet).
  - **A legacy addition** is an open style proposal with no `payload.rules`. Its box shows `payload.text`, and its note line starts `Will replace the guide.` instead.
- **The guide** is shown as its stored text. Blocks are split at blank lines (`/\n\s*\n/`), and each block is `whitespace-pre-wrap` with `mt-5` between blocks. There is no bold, no headings, no bullets and no per-block button. An empty guide reads `No style guide yet` (muted).
- **Edit** replaces the guide with one `<textarea aria-label="Style guide">`.
  - The box grows with its text up to 640 px, then scrolls.
  - **Save** (primary) and **Cancel** (quiet) sit under it. Edit hides while editing.
- **History**, as the mockup's `.changes` timeline:
  - **The dot** is 12 px with a 2 px border: moss for who `you`, indigo otherwise. The current version's dot is filled `indigo-solid` with a 3 px `indigo-tint` outline.
  - A 2 px rule joins the dots.
  - **The title row** is a `<button>`. It holds:
    - the label, cut with an ellipsis and with the full label in `title`;
    - `+N` (moss) and `−N` (crimson, U+2212), each only when N > 0;
    - a chevron (lucide `ChevronRight`, `ChevronDown` when open), only when the entry opens.
    - An entry that does not open has its button `disabled`.
  - **The date row:** `Dec 2 · you` (`shortDate` from `dates.ts`; just the date when who is null). At its right: `Current` (muted) on the current version, else a quiet **Restore**.
  - **An open entry** shows the removed lines first (`bg-crimson-tint text-crimson`), then the added lines (`bg-moss-tint text-moss-ink`). Each line is `rounded px-1.5 py-0.5 whitespace-pre-wrap`, with no strikethrough. One entry is open at a time.

**Audit tab:**
- **The list:**
  - **Search:** placeholder and `aria-label` **"Search Japanese or English"**.
  - **Chips** with counts: **All, Waiting, Accepted, Declined, Rejected**. The URL filter values are `all`, `waiting`, `accepted`, `declined` and `rejected`.
  - **The footer** has the same `j` `k` move and `/` search hints as Glossary's.
  - **Groups:** **"Waiting for you N"** (ochre heading), then **"Accepted N"**, **"Declined N"** and **"Rejected N"**. All four show under All, and empty groups are left out. The empty text is `No audit yet`.
  - **Rows:** row id `a<proposal id>`. The title is the Japanese key (`lang="ja"`).
  - **Sublines:** the renderings' `spelling`, joined by ` · `. An accepted row's subline is `<english> · automatically`, `· by the judge` or `· by you`.
  - **Pills:** **Flagged** (crimson) on a flagged row. **Edited since accepted** (indigo, as Glossary) on an accepted row whose `live.state` is `edited`.
- **The detail:**
  - **The heading** is a `Pair` (`CharacterFacts.tsx`): `Japanese` over the key. An accepted term adds `English` over `payload.english`.
  - **The facts strip** (`FactsStrip`, `Fact`):
    - for a waiting, declined or rejected term: **Lines** (`term_lines`), **Renderings** (number of groups), and **Not found** (`N lines`) only when `not_found` is not empty;
    - for an accepted term: **Kind** (`Fixed` or `Flexible`), **Accepted** (`automatically`, `by the judge` or `by you`) and **Lines**.
  - **The waiting reason** is one muted line under the strip. In order of precedence:
    - `payload.rolled_back` gives `Rolled back. The audit will not ask about it again.`;
    - a non-empty `not_found` with decision `consistent` or `majority` gives `Some lines leave the term out.`;
    - non-empty `short_forms` with decision `majority` gives `The other renderings are shorter forms of the main one.`;
    - otherwise by decision: `no_majority` gives `No rendering has a clear majority.`, `not_found` gives `Too many lines leave it out or render it another way.`, `majority` gives `Most lines agree, but the run did not settle it.`, and `consistent` gives `Every line agrees, but the run stopped before accepting it.`
  - **Flagged:** the heading, the strip and the reason sit in a crimson band, with the same classes as `EntryFlags` (`rounded-control border border-bad-line bg-bad-bg p-3`). Its first line is `Flagged by the judge` (crimson, semibold), and the reason is `judged.gate`, else `judged.reason`.
  - **Declined and rejected:** the reason is `item.note`, left out when empty.
  - **Renderings** (heading `Renderings`, `text-meta text-muted`). Each one is a row with, in order:
    - a checkbox (waiting only, `aria-label` the spelling);
    - the spelling (medium);
    - `N lines` (muted);
    - one example: the Japanese (`lang="ja"`, muted) over the English with every `spellings` form in bold (`markTerms`), and `LineLink` at the right;
    - **Show more** while the rendering has line ids not yet shown. It loads the next 10.
    - A muted **Not found** row comes last when `not_found` is not empty: no checkbox, `N lines`, its first example and Show more.
  - **The waiting buttons:** one primary button that follows the ticks.
    - 0 ticks: **Use as fixed**, disabled.
    - 1 tick: **Use as fixed**.
    - 2 to 4 ticks: **Keep as flexible**.
    - More than 4: **Keep as flexible**, disabled, with `At most 4.` (muted) beside it.
    - **Not a term** (quiet) follows.
  - **Accepted:** **Roll back** at the right of the heading.
    - When `live.state` is `edited`, Roll back is disabled, with `Edited since accepted` beside it (muted, `aria-describedby`).
    - Under the renderings sits an **Open in Glossary** link to `?item=e<live.entry.id>` on the Glossary tab, left out when there is no `live.entry`.
  - **Rejected:** **Restore** at the right of the heading.
- Phones (720 px and below) follow Glossary: the list first, then the detail with a **Back to list** button.

**Code:** tests first; immutable updates; small files; commit `<type>: <description>` with no Co-Authored-By trailer. Stage files by path, never `git add -A`, because other sessions share the checkout.

## Review Focus

1. **The whole guide is open in Edit while the guide changes.** A poll brings a newer guide, or the owner reaches for Add to guide or Restore.
   - The typed draft stays.
   - Add to guide, Edit then add, Reject and every History Restore are disabled while editing.
   - Save writes the draft.
   - Test: Task 5.
2. **Add to guide is refused.** A 409 says the guide would pass 10,500, or a 422 says the rule is empty.
   - The box stays, with the server's text.
   - A draft typed in Edit then add is kept.
   - Test: Task 4.
3. **A legacy whole-text addition** (no `rules`).
   - The box shows its text with `Will replace the guide.`
   - Add to guide sends no edit, and Edit then add sends `{ text }`.
   - A 409 "changed since" reply shows.
   - Test: Task 4.
4. **Restore of a rejected addition while another addition waits.** The server's 409 detail shows, and History is unchanged. Test: Task 3.
5. **An audit rendering whose example lines are gone** (orphaned or deleted ids).
   - The rendering shows with no example and no error.
   - Show more moves on through the id list and stops at its end.
   - Test: Task 7.

## Calls made in this plan (for the owner to check)

**Style guide:**
- **The history route also returns the guide and the limit:** `{style_guide, cut, items}`. The tab never reads the project, which keeps the 2 s poll off `project_out` (Part B's poll-cost watch).
- **While the whole guide is in Edit,** Add to guide, Edit then add, Reject and every Restore are disabled. Save would otherwise write the old draft over a rule just added or a version just restored.
- **Save overwrites a guide that changed on the server during Edit** (as Settings does today). History keeps both versions.
- **A History entry opens only when it has added or removed lines.** So the first entry, a reorder, a restore of the same text and a rejected addition do not open.
- **"Current" is the server's `current` flag,** not the top of the list: a rejected addition dated later sorts above it.
- **A restore's label** is `Restored the <date> version` (built from `restored_from_at`), or `Restored an earlier version` when that is null.
- **When several additions wait, the oldest one shows.** The tab count includes them all, and the next one shows after it is settled.
- **A legacy addition** (no `rules`) shows its whole text and `Will replace the guide.`
- **An empty guide** reads `No style guide yet`. History is left out while it has no entries.
- **After Add to guide,** each added rule line gets the green highlight and the first scrolls into view. The line marked is the last line of the guide equal to the rule (the server skips a rule the guide already holds).
- **Prepare's log** "Style guide written from the base guide and accepted. Roll it back on Reference." becomes "Style guide written from the base guide.", because Roll back for style goes away.

**Audit:**
- **`GET /lines?ids=1,2,3`** (at most 50) fetches example lines by id. Each rendering shows one example, and Show more loads the next 10. The Page section's "more than 5" rule is for Lines sections.
- **A flagged term's band is crimson** (mockup `band flag`, as Glossary's flags), not ochre (spec text).
- **A term the owner accepted** reads `· by you` and `Accepted: by you`.
- **The waiting reasons are shortened** to the sentences under Global Constraints. The old AuditCard texts told the owner what to click.
- **Declined and rejected terms** show the audit model's note as the reason.
- **Accept:** one tick sends `{english, kind: 'fixed'}`. Two to four send `{english: first, kind: 'flexible', forms: rest}`, with the first in the list's order as the main form.
- **The old audit panel's job line goes:** the spinner, progress bar, Stop and "Last audit …" summary. The header's run line and Stop cover a running audit, and the spec drops the last-run summary. The old "change it in Settings > Glossary" texts go too.

**Code:**
- **This part has 9 tasks,** against the master plan's "about 8". The audit renderings are a task of their own, so a reviewer can reject the example fetch apart from the detail.

---

## File structure

**Backend:**
- `app/api/lines.py`: `window` gains `ids`.
- `app/api/style_guide.py`: `history` returns `style_guide` and `cut`.
- `app/translation/prepare.py`: one log message.

**Frontend, new** (all in `components/reference/`):
- `styleGuideText.ts`: pure helpers: blocks, count, meter label, rule lines, history labels.
- `StyleGuideTab.tsx`: loads, edit state, layout.
- `GuideText.tsx`: the guide as plain blocks, with the highlight.
- `GuideAddition.tsx`: the ochre waiting box.
- `GuideEditor.tsx`: the whole-guide text box.
- `GuideHistory.tsx`: the timeline.
- `auditRows.ts`: the audit row model.
- `AuditList.tsx`: `RefList` for audit.
- `AuditTab.tsx`: loads, selection, writes, layout.
- `AuditDetail.tsx`: heading, strip, reason, band and buttons.
- `Renderings.tsx`: the rendering rows and their example lines.
- Each gets a `*.test.ts(x)` beside it.

**Frontend, modified:**
- `types.ts`, `services/api.ts`.
- `pages/ReferencePage.tsx` (and its test).
- `components/settings/PipelineStages.tsx` (the Judge description).
- `e2e/layout.spec.ts`.

**Frontend, deleted:**
- `components/reference/ProposalQueue.tsx` (and its test);
- `components/setup/ProposalList.tsx`, `ProposalDetail.tsx`, `LiveEntryPanels.tsx`, `live.ts`, `AuditPanel.tsx`, `AuditCard.tsx` (and their tests);
- any file under `components/setup/fields/` that nothing imports afterwards.
- Keep `setup/proposalEdit.ts` and `setup/fields/GlossaryFields.tsx`: `ProposalView` imports them.

---

### Task 1: Server data, client types and API

**Files:**
- Modify: `backend/app/api/lines.py`, `backend/app/api/style_guide.py`, `backend/app/translation/prepare.py`
- Test: `backend/tests/api/test_lines_api.py`, and the history route's test file (`grep -rln "style-guide/history" backend/tests`)
- Modify: `frontend/src/types.ts`, `frontend/src/services/api.ts`, `frontend/src/services/api.test.ts`, `frontend/src/components/settings/PipelineStages.tsx` (+ its test if it asserts the text)

**Interfaces:**
- **`GET /lines`** gains `ids: str | None = None`.
  - The value is comma-separated ints. It filters with `queries.line_id_in(ids, "ids")` on top of the other filters, so orphans stay out unless asked.
  - 422 `"ids must be line ids"` on a bad item; 422 `"at most 50 ids"` past 50.
  - Server order, as today.
- **`GET /style-guide/history`** returns `{"style_guide": project.style_guide or "", "cut": STYLE_GUIDE_CUT, "items": [...]}`. Import the cut from `app.translation.prepare_style`. The restore route is unchanged.
- **`prepare.py`:** the log message becomes `"Style guide written from the base guide."`
- **`types.ts`:**
  ```ts
  export interface StyleGuidePayload {       // rules first: a rolled-back addition keeps stale text/based_on
    rules?: string[]
    text?: string
    based_on?: string
    sample_line_ids: number[]
    live?: { state: 'same' | 'edited' }
  }
  export type StyleGuideWho = 'you' | 'Reference' | 'Assistant'
  export type StyleGuideHistoryItem =
    | { type: 'version'; id: number; event: string; label: string; who: StyleGuideWho | null; at: string
        added: string[]; removed: string[]; current: boolean; restored_from_at: string | null }
    | { type: 'rejected'; proposal_id: number; label: string; who: 'you'; at: string; rules: string[] }
  export interface StyleGuideHistoryOut { style_guide: string; cut: number; items: StyleGuideHistoryItem[] }
  ```
  - `ProposalEdit` gains `rules?: string[]`.
  - `LinesParams` gains `ids?: string` (comma-joined).
  - Where making `text` and `based_on` optional breaks a file this plan deletes later (`components/setup/*`), use `?? ''` there. Do not restyle those files.
- **`api.ts`:**
  - `getStyleGuideHistory(slug): Promise<StyleGuideHistoryOut>`;
  - `restoreStyleGuideVersion(slug, id): Promise<{ style_guide: string; items: StyleGuideHistoryItem[] }>` (POST `/style-guide/versions/{id}/restore`).
- **`PipelineStages.tsx`:** the Judge description reads `… and on Reference proposals. …`.

- [ ] **Step 1: Write the failing backend tests:**
  - `test_lines_by_ids_returns_only_those_lines`;
  - `test_lines_by_ids_leaves_out_orphans` (an orphaned id is not returned);
  - `test_lines_by_ids_refuses_a_bad_id` (422);
  - `test_lines_by_ids_refuses_more_than_50` (422);
  - `test_history_returns_the_guide_and_the_cut`: `style_guide` equals the project's guide and `cut == 10500`. An empty project gives `""` and `items == []`.
- [ ] **Step 2: Run, expect FAIL:** `cd backend && .venv/bin/python -m pytest tests/api/test_lines_api.py <the history route's test file> -q`
- [ ] **Step 3: Implement** the three server changes. Run the two files plus `tests/translation -k prepare -q`: PASS.
- [ ] **Step 4: Frontend:**
  - Add the types and the two API functions.
  - Add `api.test.ts` cases asserting the method and path of `getStyleGuideHistory`, `restoreStyleGuideVersion`, and `getLines(slug, { ids: '3,5' })` (`…/lines?ids=3%2C5`).
  - Change the Judge description, and its test if any.
  - Run `npx vitest run src/services src/components/settings` and `npm run build`: PASS.
- [ ] **Step 5: Commit:** `feat: lines by id, guide text and limit in style guide history`

---

### Task 2: Style guide tab: meter, guide text and page wiring

**Files:**
- Create: `frontend/src/components/reference/styleGuideText.ts` (+ `.test.ts`), `StyleGuideTab.tsx` (+ test), `GuideText.tsx` (+ test)
- Modify: `frontend/src/pages/ReferencePage.tsx`, `frontend/src/pages/ReferencePage.test.tsx`
- Delete: `components/reference/ProposalQueue.tsx` (+ test), `components/setup/ProposalList.tsx`, `ProposalDetail.tsx`, `LiveEntryPanels.tsx`, `live.ts` (+ their tests), and any `components/setup/fields/*` nothing imports after that. Run `grep -rn "<name>" frontend/src frontend/e2e` for each one before deleting it.

**Interfaces:**
- **`styleGuideText.ts`:**
  ```ts
  export function guideBlocks(text: string): string[]          // split at /\n\s*\n/, trimmed, empty dropped
  export function charCount(text: string): number              // [...text].length
  export function meterLabel(count: number, cut: number): string // '8,926 of 10,500 characters'
  export function toRules(text: string): string[]             // as the server's _edited_rules: each non-blank line stripped, a leading "- " or "-" dropped, then "- " + body
  ```
- **`StyleGuideTab({ slug, reloadKey, onChanged, onDirtyChange }: TabProps)`.**
  - It uses `useTabData` with `load = (slug) => Promise.all([getStyleGuideHistory(slug), getProposals(slug, 'style_guide')])`, mapped to `StyleGuideSources = { history: StyleGuideHistoryOut; proposals: StyleGuideProposal[] }`, and `idsOf = () => []`.
  - The waiting addition is the open proposal (`pending` or `flagged`) with the lowest id.
  - It calls `useAssistantFocus({ proposal_id: waiting?.id })`.
  - It renders the card layout from Global Constraints, with the guide column holding: the top row (meter and Edit), a slot for the addition (Task 4), and `GuideText`. History takes the second column (Task 3).
  - Load failure: `Could not load the style guide.` with a **Retry** button (as Glossary).
- **`GuideText({ text, highlight }: { text: string; highlight: string[] })`:**
  - It renders the blocks, or `No style guide yet`.
  - Each line of the guide equal (trimmed) to a `highlight` entry is wrapped in `<span className="ref-arrived">`. Only the last such line per entry is wrapped.
  - The first wrapped line is scrolled into view (`block: 'center'`, smooth unless reduced motion) when `highlight` changes.
- **`ReferencePage`:** the `style-guide` tab renders `<StyleGuideTab key={slug} {...tabProps} />`.

- [ ] **Step 1: Write the failing tests:**
  - **`styleGuideText.test.ts`:**
    - `guideBlocks splits at blank lines with spaces in them`;
    - `charCount counts code points` (`charCount('𠮷a') === 2`);
    - `meterLabel groups digits` (`meterLabel(8926, 10500) === '8,926 of 10,500 characters'`);
    - `toRules adds the dash and drops blank lines` (`'a\n\n- b\n-c'` gives `['- a', '- b', '- c']`).
  - **`GuideText.test.tsx`:**
    - `shows each block as its own paragraph and keeps line breaks`;
    - `an empty guide reads No style guide yet`;
    - `highlights only the last line equal to a rule`.
  - **`StyleGuideTab.test.tsx`:**
    - `shows the meter from the history reply` (`8,926 of 10,500 characters`);
    - `the meter turns crimson at the limit`;
    - `shows the guide text`;
    - `a failed load shows Retry, and Retry loads again`;
    - `a poll tick re-reads the history`.
  - **`ReferencePage.test.tsx`:** update the style-guide tests to mock `getStyleGuideHistory` and assert that `StyleGuideTab` renders. No test may import a deleted file.
- [ ] **Step 2: Run, expect FAIL:** `npx vitest run src/components/reference src/pages/ReferencePage.test.tsx`
- [ ] **Step 3: Implement,** wire the page, delete the files. Run the same tests, then `npm run build` and `npm run lint`: PASS, with only the three known lint warnings.
- [ ] **Step 4: Commit:** `feat: Style guide tab shows the guide and its meter; old proposal queue removed`

---

### Task 3: Style guide History

**Files:**
- Create: `frontend/src/components/reference/GuideHistory.tsx` (+ test)
- Modify: `styleGuideText.ts` (+ test), `StyleGuideTab.tsx` (+ test)

**Interfaces:**
- **`styleGuideText.ts` gains:**
  ```ts
  export function historyLabel(item: StyleGuideHistoryItem): string // a restore: 'Restored the Dec 2 version' | 'Restored an earlier version'; else item.label
  export function canOpen(item: StyleGuideHistoryItem): boolean     // a version with added or removed lines
  ```
- **`GuideHistory({ items, busy, locked, onRestoreVersion, onRestoreRejected }: { items: StyleGuideHistoryItem[]; busy: boolean; locked: boolean; onRestoreVersion: (id: number) => void; onRestoreRejected: (proposalId: number) => void })`:**
  - It renders `<aside aria-label="History">` with the heading `History` (`text-meta font-semibold text-muted`), then an `<ol>`, as Global Constraints.
  - It returns null when `items` is empty.
  - Restore is disabled when `busy || locked` (`locked` is set while the whole guide is in Edit, Task 5).
- **`StyleGuideTab` wiring:**
  - `onRestoreVersion` runs `act(() => restoreStyleGuideVersion(slug, id))`.
  - `onRestoreRejected` runs `act(() => restoreProposal(slug, proposalId))`.
  - Errors show in the tab's one error line under the top row (`role="alert"`).

- [ ] **Step 1: Write the failing tests:**
  - **`styleGuideText.test.ts`:**
    - `historyLabel builds a restore label from restored_from_at`;
    - `historyLabel falls back to Restored an earlier version`;
    - `canOpen is false for a version with no changes and for a rejected item`.
  - **`GuideHistory.test.tsx`:**
    - `lists newest first with label, +N in moss and −N in crimson`;
    - `the current version shows Current and no Restore, and its dot is filled`;
    - `a dot is moss for you and indigo for Reference`;
    - `a version with no changes has a disabled title button and no chevron`;
    - `clicking a title opens removed lines first, then added; clicking again closes it`;
    - `opening one entry closes the other`;
    - `the label carries the full text in title`;
    - `a rejected entry has Restore and does not open`;
    - `the date row reads Dec 2 · you, and just the date when who is null`;
    - `Restore is disabled while locked`.
  - **`StyleGuideTab.test.tsx`:**
    - `Restore on a version posts and re-reads`;
    - `Restore on a rejected addition posts the proposal restore`;
    - `a 409 on a rejected restore shows the server's detail and History is unchanged` (Review Focus 4).
- [ ] **Step 2: Run, expect FAIL:** `npx vitest run src/components/reference`
- [ ] **Step 3: Implement** and run the tests: PASS.
- [ ] **Step 4: Commit:** `feat: Style guide History timeline with Restore`

---

### Task 4: The waiting addition

**Files:**
- Create: `frontend/src/components/reference/GuideAddition.tsx` (+ test)
- Modify: `StyleGuideTab.tsx` (+ test)

**Interfaces:**
- **`GuideAddition`** takes these props:
  ```ts
  interface GuideAdditionProps {
    slug: string
    proposal: StyleGuideProposal
    leaving: boolean            // the box carries ref-leaving
    busy: boolean
    locked: boolean             // the whole guide is in Edit (Task 5): every button disabled
    error: string | null
    onAdd: (edit?: ProposalEdit) => void
    onReject: () => void
    onDirtyChange: (dirty: boolean) => void
  }
  ```
  - **Edit, then add** swaps the rule text for a `<textarea aria-label="Rule">` seeded with `rules.join('\n')` (or `text` for a legacy addition), with **Add** (primary) and **Cancel**.
  - Add sends `{ rules: toRules(draft) }`, or `{ text: draft }` for a legacy addition. Add is disabled while `toRules(draft)` is empty (or the draft is blank).
  - It reports dirty through `useReportDirty` while the draft differs from what it was seeded with.
  - The error shows inside the box.
- **`StyleGuideTab` wiring:**
  - **Add:** `act(() => leave('addition', () => acceptProposal(slug, id, edit)), …)`. On success it calls `onDirtyChange(false)`, then sets the highlight to the rules added (`edit.rules ?? payload.rules`; none for a legacy addition). The highlight clears after 1400 ms: export `ARRIVED_MS` from `useTabData.ts` and use it.
  - **Reject:** `act(() => leave('addition', () => rejectProposal(slug, id)))`.
  - The box renders only when there is a waiting addition. It is keyed by the proposal id.

- [ ] **Step 1: Write the failing tests:**
  - **`GuideAddition.test.tsx`:**
    - `shows the rule, the note with line links and the three buttons`;
    - `the note line leaves out Reference's note when there is none`;
    - `Add to guide calls onAdd with no edit`;
    - `Edit, then add sends the edited lines as rules`;
    - `Add is disabled while the edit is blank`;
    - `Edit, then add reports dirty, and Cancel clears it`;
    - `a legacy addition shows its text and Will replace the guide., and Edit then add sends text` (Review Focus 3);
    - `every button is disabled while locked`.
  - **`StyleGuideTab.test.tsx`:**
    - `Add to guide accepts, the box leaves and the added line is highlighted`;
    - `a 409 over the limit keeps the box and shows the server's text` (Review Focus 2);
    - `a refused Edit then add keeps the typed draft` (Review Focus 2);
    - `Reject rejects and the box leaves`;
    - `with two waiting additions the lower id shows`.
- [ ] **Step 2: Run, expect FAIL:** `npx vitest run src/components/reference`
- [ ] **Step 3: Implement** and run the tests: PASS.
- [ ] **Step 4: Commit:** `feat: waiting style guide addition with Add to guide, Edit then add and Reject`

---

### Task 5: The whole-guide editor

**Files:**
- Create: `frontend/src/components/reference/GuideEditor.tsx` (+ test)
- Modify: `StyleGuideTab.tsx` (+ test)

**Interfaces:**
- **`GuideEditor({ initial, busy, error, onSave, onCancel, onDirtyChange }: { initial: string; busy: boolean; error: string | null; onSave: (text: string) => void; onCancel: () => void; onDirtyChange: (dirty: boolean) => void })`:**
  - The draft is seeded once from `initial`, so a poll never resets it.
  - The text box height follows `scrollHeight`, capped at 640 px (`max-h-[640px] overflow-y-auto`), and it is focused on open.
  - Save is disabled while `busy`.
  - It reports dirty while the draft differs from `initial`.
  - The error shows under the buttons.
- **`StyleGuideTab`:**
  - `editing` state. While editing, Edit is hidden and `locked` is passed to `GuideAddition` and `GuideHistory`.
  - **Save** runs `act(() => updateProject(slug, { style_guide: text }), () => { onDirtyChange(false); setEditing(false) })`.
  - **Cancel** runs `onDirtyChange(false)` and leaves Edit.
  - A failed save keeps the draft and stays in Edit.

- [ ] **Step 1: Write the failing tests:**
  - **`GuideEditor.test.tsx`:**
    - `opens with the guide text`;
    - `reports dirty after typing and clean after typing it back`;
    - `Save sends the draft`;
    - `Cancel calls onCancel`.
  - **`StyleGuideTab.test.tsx`:**
    - `Edit hides the Edit button and shows the text box`;
    - `Save patches the project, leaves Edit and re-reads`;
    - `a failed save keeps the draft in Edit`;
    - `a poll tick while editing keeps the draft` (Review Focus 1);
    - `while editing, the addition's buttons and every Restore are disabled` (Review Focus 1);
    - `leaving the page while editing asks first`: render under the page's `useBlocker` as `GlossaryTab.test.tsx` does for its editor.
- [ ] **Step 2: Run, expect FAIL:** `npx vitest run src/components/reference`
- [ ] **Step 3: Implement** and run the tests: PASS.
- [ ] **Step 4: Commit:** `feat: edit the whole style guide on Reference`

---

### Task 6: Audit row model, list and page wiring

**Files:**
- Create: `frontend/src/components/reference/auditRows.ts` (+ test), `AuditList.tsx` (+ test), `AuditTab.tsx` (+ test)
- Modify: `frontend/src/pages/ReferencePage.tsx` (+ test)
- Delete: `components/setup/AuditPanel.tsx`, `AuditCard.tsx` (+ tests). In `ReferencePage`, drop `auditKey`; `onAudit` still switches to the Audit tab.

**Interfaces:**
- **`auditRows.ts`:**
  ```ts
  export const FORM_CAP = 4
  export type AuditFilter = 'all' | 'waiting' | 'accepted' | 'declined' | 'rejected'
  export interface AuditRow { id: string; item: AuditProposal }   // id `a<id>`
  export interface AuditRows { waiting: AuditRow[]; accepted: AuditRow[]; declined: AuditRow[]; rejected: AuditRow[] }
  export function buildAuditRows(items: AuditProposal[]): AuditRows     // waiting = pending | flagged; each group keeps server order
  export function filterAuditRows(rows: AuditRows, filter: AuditFilter, query: string): AuditRows
  export function findAuditRow(rows: AuditRows, id: string | null): AuditRow | null
  export function auditSubline(item: AuditProposal): string
  export function auditPill(item: AuditProposal): { label: string; tone: PillTone } | null
  export function acceptedBy(item: AuditProposal): 'automatically' | 'by the judge' | 'by you'
  ```
  - **Search** folds the query (`fold.ts`) and matches a substring of the key, `payload.english` or any group's `spellings`.
  - **Filter:** `all` keeps all four groups; each other filter keeps its own group.
- **`AuditList`** wraps `RefList`, as `CharactersList` does: label `Audit`, `rowsLabel` `Audit rows`, and the search, chips, footer and empty text from Global Constraints.
- **`AuditTab({ slug, reloadKey, onChanged, onDirtyChange }: TabProps)`:**
  - It uses `useTabData` with `load = (slug) => getAudit(slug).then((a) => a.items)` and `idsOf = (items) => items.map((i) => \`a${i.id}\`)`.
  - It uses the URL filter and item.
  - The fallback row is the first waiting row, else the first row. `useHeldRow` holds the row through a re-read.
  - It calls `useAssistantFocus({ proposal_id })`.
  - Layout and phone pattern are as `GlossaryTab`: `<section aria-label="Audit detail">`, with the Back to list button.
  - In this task the detail shows only the heading `Pair`. Task 8 fills it in.

- [ ] **Step 1: Write the failing tests:**
  - **`auditRows.test.ts`:**
    - `pending and flagged rows wait; the others go to their group in server order`;
    - `the subline joins the spellings with ·`;
    - `an accepted subline reads english · automatically, · by the judge or · by you`;
    - `a flagged row has the Flagged pill; an edited accepted row has Edited since accepted`;
    - `search matches the key, the english and any spelling, folding width and case`;
    - `each filter keeps only its group; all keeps the four`;
    - `findAuditRow finds a<id> and returns null for a stale id`.
  - **`AuditList.test.tsx`:**
    - `groups in order with counts, empty groups left out`;
    - `the chips carry counts`;
    - `No audit yet when there is nothing`.
  - **`AuditTab.test.tsx`:**
    - `opens the first waiting row when no item is in the URL`;
    - `a click sets ?item=a<id>`;
    - `j moves to the next row`;
    - `a new row from a poll gets the arrived highlight`;
    - `on a phone the detail has Back to list`.
  - **`ReferencePage.test.tsx`:** the audit tab renders `AuditTab`. Audit terms still switches to it.
- [ ] **Step 2: Run, expect FAIL:** `npx vitest run src/components/reference src/pages/ReferencePage.test.tsx`
- [ ] **Step 3: Implement,** wire, delete. Run the tests, `npm run build` and `npm run lint`: PASS.
- [ ] **Step 4: Commit:** `feat: Audit tab list; old audit panel removed`

---

### Task 7: Audit renderings with example lines

**Files:**
- Create: `frontend/src/components/reference/Renderings.tsx` (+ test)

**Interfaces:**
- **`Renderings({ slug, item, picked, onPick, disabled }: { slug: string; item: AuditProposal; picked?: string[]; onPick?: (spelling: string) => void; disabled: boolean })`:**
  - With `picked` undefined there are no checkboxes. A checkbox is checked when its group's `spelling` is in `picked`.
  - **On mount:** one `getLines(slug, { ids: ids.join(','), limit: ids.length })`, where `ids` holds the first id of each group and of `not_found`, when they exist. The lines are mapped by id.
  - **Show more on a rendering** fetches its next 10 ids (from `line_ids`, after those already asked for) and appends the lines returned. It stays while some id of that rendering was not yet asked for, so an id that returns no line is skipped.
  - A failed fetch shows `Could not load lines.` (`text-meta text-crimson`) once, under the list.
  - It is keyed by `item.id` in its parent.
  - It renders `<section>` with the heading `Renderings`, the rows from Global Constraints, then the Not found row.

- [ ] **Step 1: Write the failing tests:**
  - `shows each rendering with its count and its first example, the spelling forms in bold`;
  - `fetches all first examples in one call`;
  - `Show more loads the next 10 of that rendering and disappears at the end`;
  - `an id that returns no line leaves the rendering without an example and no error` (Review Focus 5);
  - `Show more keeps going past ids that return nothing` (Review Focus 5);
  - `the Not found row is last, muted, with no checkbox`;
  - `checkboxes show only with picked, and onPick gets the spelling`;
  - `a failed fetch shows Could not load lines.`
- [ ] **Step 2: Run, expect FAIL:** `npx vitest run src/components/reference/Renderings.test.tsx`
- [ ] **Step 3: Implement** and run: PASS.
- [ ] **Step 4: Commit:** `feat: audit renderings with example lines`

---

### Task 8: Audit detail states and writes

**Files:**
- Create: `frontend/src/components/reference/AuditDetail.tsx` (+ test)
- Modify: `AuditTab.tsx` (+ test)

**Interfaces:**
- Consumes: `Renderings` (Task 7), `Pair`, `Fact`, `FactsStrip` (`CharacterFacts.tsx`), `acceptedBy` and `FORM_CAP` (`auditRows.ts`).
- **`AuditDetail`** takes these props:
  ```ts
  interface AuditDetailProps {
    slug: string
    item: AuditProposal
    busy: boolean
    error: string | null
    onAccept: (edit: ProposalEdit) => void
    onReject: () => void
    onRollback: () => void
    onRestore: () => void
  }
  ```
  - It renders every state from Global Constraints. The ticks are local state; the parent keys the detail by `item.id`, so ticks reset per term.
  - The accept edit is built from the ticked spellings in group order. One gives `{ english, kind: 'fixed' }`. Two to four give `{ english: first, kind: 'flexible', forms: rest }`.
  - The reason helper is `waitingReason(item: AuditProposal): string`, exported for its test.
- **`AuditTab` writes.** These mirror `GlossaryTab`'s `acceptRow`, `rejectRow` and `restoreRow`:
  - **Accept and Not a term on a waiting row:**
    - `act(() => leave(row.id, () => acceptProposal(...)))`, or `rejectProposal`;
    - then `setItem(next waiting row, else the row before, else null)`;
    - on accept, `markArrived([row.id])`.
  - **Roll back and Restore:** `act(() => rollbackProposal(...))` or `restoreProposal(...)`, then `markArrived([row.id])`.
  - Errors show in the detail (`role="alert"`).

- [ ] **Step 1: Write the failing tests:**
  - **`AuditDetail.test.tsx`:**
    - `a waiting term shows the strip with Not found only when some lines lack a rendering`;
    - `waitingReason follows the order: rolled back, left out, short forms, then the decision`;
    - `the button reads Use as fixed at 0 and 1 ticks, Keep as flexible at 2 to 4, and is disabled at 0 and past 4 with At most 4.`;
    - `one tick sends fixed; three ticks send flexible with the first ticked in list order as english`;
    - `Not a term calls onReject`;
    - `a flagged term shows the crimson band with Flagged by the judge and the gate, else the reason`;
    - `an accepted term shows Kind, Accepted and Lines, renderings without checkboxes, and Open in Glossary to ?item=e<id>`;
    - `Roll back is disabled with Edited since accepted when the entry was edited`;
    - `Open in Glossary is left out when there is no live entry`;
    - `a declined term shows the note as its reason`;
    - `a rejected term has Restore`.
  - **`AuditTab.test.tsx`:**
    - `accepting a waiting term moves to the next waiting row and highlights the accepted row`;
    - `Not a term moves the row to Rejected`;
    - `a 409 on accept shows the server's text and keeps the ticks`;
    - `Roll back re-reads and the row lands in Waiting with the highlight`.
- [ ] **Step 2: Run, expect FAIL:** `npx vitest run src/components/reference`
- [ ] **Step 3: Implement** and run: PASS.
- [ ] **Step 4: Commit:** `feat: audit term detail with accept, Not a term, Roll back and Restore`

---

### Task 9: Layout checks: both themes, two widths and a phone

**Files:**
- Modify: `frontend/e2e/layout.spec.ts`

**Interfaces:**
- `mockStyleGuideTab(page, data?)` and `mockAuditTab(page, data?)`, built like `mockCharactersTab`, route the tab's reads:
  - **Style guide:** history (a guide of about 9,000 characters with a Japanese example line, plus four entries: a restore, an edit by you, a rejected addition and the seed) and one waiting addition with a note and two samples.
  - **Audit:** one term each for waiting (with a Not found), flagged, accepted and edited, declined and rejected, with example lines for the `ids` call.

- [ ] **Step 1: Write the tests** (they fail until the mocks are right; prove each new assertion RED once by breaking the class it checks):
  - `style guide: History sits beside the guide at 1440 and under it at 896, no sideways scroll`, in Light and Dark;
  - `style guide: an open History entry and the Edit text box (capped at 640 px) fit`;
  - `style guide: the waiting addition box fits at 896 and on a 390 px phone`;
  - `audit: each detail state fits at 896 and 1440 in Light and Dark, with no sideways scroll`;
  - `audit: on a 390 px phone the list shows first and Back to list returns to it`;
  - `audit: the flagged band is crimson-outlined`.
- [ ] **Step 2: Run:** `npm run build && npx playwright test e2e/layout.spec.ts -g "style guide|audit"`: PASS.
- [ ] **Step 3: Run the whole layout spec:** expect only the known `log prose stays whole while paths wrap inside a narrow pane` failure.
- [ ] **Step 4: Commit:** `test: layout checks for the Style guide and Audit tabs`

---

## After the last task

- Run the full suites:
  - backend `pytest -n auto`: expect only the four `...differently_spelled_record` Siglus failures;
  - frontend `npx vitest run`, `npm run build` and `npm run lint` (three known warnings);
  - `npx playwright test e2e/layout.spec.ts` (only the known narrow-log failure).
- Grep for leftovers:
  - `grep -rn "ProposalQueue\|AuditPanel\|AuditCard\|LiveEntryPanels\|ProposalDetail\|ProposalList" frontend/src frontend/e2e` returns nothing;
  - `grep -rnw "Scan" frontend/src --include=*.tsx | grep -v test` returns nothing user-facing.
- **AGENTS.md:** add a "Reference merge, Part D" entry (what it is, the calls, tests). Mark Parts A to D as **ready to deploy together**, with one combined field check on `dc5fl` or `daunyasan`, in Light and Dark at 896 and 1440 px and on a phone. It covers:
  - Part B's list;
  - Part C's list;
  - a Run Reference that proposes a style addition, then Add to guide, Edit then add, and Reject then Restore from History;
  - an Edit and Save of the guide, and a Restore of an older version;
  - an Audit terms run, then Use as fixed, Keep as flexible with two ticks, Not a term, and a Roll back.
- **Push and deploy only with the owner's OK.**
