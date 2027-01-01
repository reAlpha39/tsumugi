# Reference shows its decisions: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the Reference page shows what waits and what each run added, every row with its reason, beside what is in use, the last runs and the speakers without details.

**In short**

- Seven tasks. The old page stays in use until task 6 swaps it; each task leaves the app working.
- Part 3 of 3 of the design. It uses the card of a right column (`SideCard`) from the Overview part. If that part is not on `main` yet, do its task 2 first.
- Nothing is pushed or deployed without the owner's word.

**Architecture:** the server builds the accepted rows and the missing details in one new read, `GET /reference/home`, because only it knows the run of a proposal and what the glossary and the characters hold now. What waits stays with the browser's row builders, which learn the reason. One hook per read says when it is read again.

**Tech stack:** FastAPI, SQLAlchemy; React, react-router, Tailwind, Lucide; pytest, vitest, Playwright. No new dependency.

**Spec:** `docs/superpowers/specs/2027-01-01-overview-reference-home-design.md`, sections "Reference" and "How it works". Its tables "What each row says and opens", "Still in use" and "Why" are the rules of tasks 1 and 3. **Mockup:** `.superpowers/overview-reference-mock/src/mock/{ReferenceHome,side}.tsx` in the main checkout (git-ignored), the source for sizes and classes, not for the data.

## Global constraints

- Tests first: write it, see it fail, implement, see it pass. Commits `<type>: <description>`, no game names in them, nothing pushed.
- UI: no gradients, shadows, emoji or all-caps labels; no explaining captions; IBM Plex Sans; Light and Dark. Japanese text carries `lang="ja"`.
- Made-up names in tests and docs. The repo is public; the mockup shows real games, so copy no text from it.
- Nothing about how a proposal is made, judged, accepted or stored changes. `GET /reference/home` writes nothing.
- A row never opens another item than the one it names.
- Exact texts: "Decisions", "All", "Glossary", "Characters", "Style guide", "Audit", "Japanese", "English", "Why", "Waiting for you", "Added 28 Dec 2026 10:20", "Added by the term audit 21 Dec 2026 13:40", "Added today 10:20", "Show all 312", "No decisions yet.", "Could not load.", "In use now", "Last Reference run" / "Reference run", "Last term audit" / "Term audit", "Status", "Judged", "Accepted by the Judge", "Flagged by the Judge", "Terms checked", "Not run yet", "Missing details", "Gender", "Speaking style", "Gender, speaking style", "Nothing is missing", "No characters yet".
- Functions that are not components live in `.ts` files (`react/only-export-components`); lint keeps its three known warnings.
- Run commands from `backend/` (`.venv/bin/python -m pytest <path>`) and `frontend/` (`npx vitest run <path>`, `npm run lint`, `npm run build`).

## Review focus

Cases the design implies but does not spell out. Each has a test in the task named.

1. An entry was deleted and another one holds the same letters inside its own text (`灯守り` in `灯守りの家`): the added row goes; it must not open the longer entry (task 1).
2. A note the agent wrote itself holds brackets: "A title (see line 4)." stays whole (tasks 1 and 3).
3. The owner opens "Show all" and a poll lands: the group stays open (task 4).
4. What waits loads and what was added fails, or the other way round: each says so in its own place (tasks 4 and 6).
5. A run is live and has added terms already: its group stands on top and grows (tasks 1 and 6).

## Before task 1

Make the worktree `.claude/worktrees/reference-decisions` on `feat/reference-decisions` from `main` (superpowers:using-git-worktrees), set up as AGENTS.md says. The design and its three plans are uncommitted in the main checkout: unless another part has brought them to `main`, copy the four files over and commit them first, `docs: plan the filled Overview and Reference pages`. The main checkout holds uncommitted work of other sessions: leave it alone.

---

### Task 1: What each run added

**Files:**
- Create: `backend/app/reference_home.py`, `backend/tests/test_reference_home.py`
- Modify: `backend/app/proposals.py`, `backend/app/api/setup.py` (`_frequency_order` moves to `proposals.py` as `frequency_order` and also reads an audit's `term_lines`)

**Interfaces, produced:**

```python
def agent_note(note: str | None) -> str
    """The agent's own words: the note up to the first sentence the app added."""
def added(db: Session) -> list[dict]
    """One group per run that added something still in use, the newest run first:
    {"job_id": int, "kind": "prepare" | "audit", "started_at": datetime, "rows": [row]} with
    row = {"id": int, "page": "glossary" | "characters" | "style-guide", "item": str | None,
           "japanese": str, "english": str, "why": str}."""
```

  `item` is `e<entry id>`, `c<character id>` or `None` for the style guide. Rows stand by page (Glossary, Characters, Style guide), then by `frequency_order`. `started_at` falls back to `created_at`. Every proposal has a run: all its makers pass `job_id`, and runs are never deleted.

- [ ] **Step 1: Write the failing tests**

```python
APP_SENTENCES = [
    '(Accepted automatically: 5 of 5 lines say "lamp keeper".)', "(Accepted by the judge: Fine.)", "(Flagged by the judge: Two renderings.)",
    "(Flagged by the name check: Unknown name.)", "(Answered by b: a refused it.)", "(Answered with the fallback.)", "(English from character 澪)",
    "(Merged into 澪: the speaker is that character now)", "(Now the speaking style for 澪)",
]

@pytest.mark.parametrize("sentence", APP_SENTENCES)
def test_the_note_ends_where_the_app_begins(sentence):
    assert agent_note(f"A title (see line 4). {sentence} (Accepted by the judge: Later.)") == "A title (see line 4)."
    assert agent_note("A title (see line 4).") == "A title (see line 4)."


def test_a_term_opens_the_page_its_entry_is_on_now(db, run):
    place, person = _entry(db, "星見台", "Hoshimidai"), _entry(db, "澪ちゃん", "Mio-chan", category="person")
    _accepted(db, run, "glossary", "星見台", english="Star Hill", category="place")
    _accepted(db, run, "audit", "澪ちゃん", english="Mio", category="concept")
    [group] = added(db)
    assert [(r["page"], r["item"], r["english"]) for r in group["rows"]] == [
        ("glossary", f"e{place.id}", "Hoshimidai"), ("characters", f"e{person.id}", "Mio-chan")]


def test_the_judges_reason_shows_only_when_the_judge_added_it(db, run):
    judged = {"verdict": "accept", "reason": "All samples agree."}
    _entry(db, "a", "A"); _entry(db, "b", "B"); _entry(db, "c", "C")
    _accepted(db, run, "glossary", "a", note="From the script. (Accepted by the judge: All samples agree.)", judged=judged)
    _accepted(db, run, "glossary", "b", note="From the script.", judged=judged)  # rolled back, then accepted by the owner
    _accepted(db, run, "glossary", "c", note="From the script. (Flagged by the judge: No.)", judged=judged | {"gate": "No."})
    assert {r["japanese"]: r["why"] for r in added(db)[0]["rows"]} == {"a": "All samples agree.", "b": "From the script.", "c": "From the script."}
```

  `run` is a job with `options={"prepare": True}` and a start; `_accepted` and `_entry` are small helpers in the file. One test for each of these too:
  - Groups: two runs, the newest first; an audit's `kind`; a run whose rows are all gone has no group; a live run has one; pending, flagged, declined and rejected rows are in none.
  - Still in use, a term: no entry with that exact text leaves the row out, also when a longer entry holds it.
  - A character found by its name and by an alias, with `name_en` of today; its `why` is the style of today, else the note's; a proposal with `is_new: False` whose character has no style any more is left out.
  - Family name: Japanese is the proposal's key, English the character's `family_en`; left out when the character is gone, and when its id now belongs to a character without that name.
  - Same person: "澪 = 店主" (joined as on Characters), no English, the item of the first; left out when either is gone, and when one of the two ids now belongs to a character without that name.
  - Style guide and Context: always there, `item` is `None`, English "Style guide" or "Context"; `why` is the note, else the first rule without its "- ", else the first line of the text.

- [ ] **Step 2: See them fail:** `.venv/bin/python -m pytest tests/test_reference_home.py`
- [ ] **Step 3: Implement.** Read the glossary and the characters once each, not once per row. Only the text at the end of the note, "(Accepted by the judge: ...)", says that the Judge added a row; `judged` stays after a roll back and proves nothing.
- [ ] **Step 4: See them pass,** with `tests/api/test_reference_state_api.py` and the tests of `/proposals` (`-k proposals`)
- [ ] **Step 5: Commit** `feat: list what each Reference run added`

---

### Task 2: Missing details, and the route

**Files:**
- Modify: `backend/app/reference_home.py`, `backend/app/api/setup.py`
- Modify: `frontend/src/types.ts`, `frontend/src/services/api.ts`, `frontend/src/test/factories.ts`
- Test: `backend/tests/test_reference_home.py`; create `backend/tests/api/test_reference_home_api.py`

**Interfaces, produced:**
- `missing_details(db: Session) -> list[dict]`: `{"id": int, "name": str, "lacks": ["gender", "style"]}` per character, the one with the most lines first; `name` is `name_en`, else `name_jp`.
- `GET /api/projects/{slug}/reference/home` gives `{"added": added(db), "missing": missing_details(db)}`.
- `getReferenceHome(slug: string): Promise<ReferenceHomeData>`, with `AddedRow`, `AddedGroup`, `MissingRow` and `ReferenceHomeData { added: AddedGroup[]; missing: MissingRow[] }` in `types.ts`, and `referenceHome(over?)` in the factories, empty by default.

- [ ] **Step 1: Write the failing tests**

```python
def test_missing_details_follow_the_rule_for_a_speaking_style(db, project):
    mio = _speaker(db, "澪", 20, name_en="Mio")
    _speaker(db, "凪", 19)                                   # a walk-on
    _speaker(db, "???", 50); _speaker(db, "ナレーション（店）", 50)  # marks, narration
    _speaker(db, "澪・店主", 50); owner = _speaker(db, "店主", 30, gender="f")  # a group; no style
    _speaker(db, "猫", 40, gender="f", personality_prompt="Short.")
    assert missing_details(db) == [
        {"id": owner.id, "name": "店主", "lacks": ["style"]}, {"id": mio.id, "name": "Mio", "lacks": ["gender", "style"]}]
```

  `_speaker` adds the character and its lines, as `speaker_line_counts` counts them. A gender or a style of blanks counts as missing. API: the two keys; an empty project gives two empty lists; readable from the LAN, 401 without a session, 404 for an unknown project; `started_at` ends in a time zone.

- [ ] **Step 2: See them fail.** **Step 3: Implement** with `wants_style` and `speaker_line_counts` from `style_scope.py`; a name holding ナレーション is left out here and not in `wants_style`, because prompts use that rule too.
- [ ] **Step 4: See them pass:** `.venv/bin/python -m pytest tests/test_reference_home.py tests/api/test_reference_home_api.py`, `npm run build`
- [ ] **Step 5: Commit** `feat: GET /reference/home`

---

### Task 3: Every waiting row says why

**Files:**
- Create: `frontend/src/components/reference/notes.ts`, `frontend/src/components/reference/notes.test.ts`
- Modify: `frontend/src/components/reference/waitingRows.ts`, `frontend/src/components/reference/WaitingForYou.tsx` (only the new field names)
- Test: `frontend/src/components/reference/waitingRows.test.ts`

**Interfaces, produced:**

```ts
// notes.ts; the same rule as agent_note in app/reference_home.py
export function agentNote(note: string | null): string
/** Why a flagged proposal is doubted: judged.gate, else judged.reason, else the text of "(Flagged by x: text)" at the end of the note. */
export function objection(proposal: { note: string | null; payload: object }): string
// waitingRows.ts
export interface WaitingRow { id: string; item: string | null; japanese: string; english: string; why: string; pill: { label: string; tone: PillTone } | null }
```

- [ ] **Step 1: Write the failing tests.** `agentNote` with the same sentences as `APP_SENTENCES`; a comment in each test file names the other, so a new sentence reaches both. `objection`: a gate beside an approving reason gives the gate; no gate gives the reason; no `judged` gives the text inside the brackets, also when that text holds brackets. In `waitingRows.test.ts` every row of "a row of each kind" gets its `why`:

| Row | `japanese`, `english` | `why` |
|---|---|---|
| a term, a person's name | key, English | flagged: the objection; else the agent's note |
| a new form, a flagged form | the entry's term, the form | `reason` of the form or the flag, `''` for none |
| a new character, a speaking style | key, as today | flagged: the objection; else `payload.style` |
| a family name | key, `family_en` | flagged: the objection; else the agent's note |
| the same person | both names, `''` | the same |
| a speaker without a character | the tag, `''` | "18 lines" |
| an audit term | key, the renderings as today | flagged: the objection; else `waitingReason(item)` |
| Style guide, Context | `''`, "Style guide" or "Context" | flagged: the objection; else the agent's note, else today's second text |

- [ ] **Step 2: See them fail:** `npx vitest run src/components/reference/notes.test.ts src/components/reference/waitingRows.test.ts`
- [ ] **Step 3: Implement.** Until task 6 the old card shows `japanese || english`, and beside it `english || why` when there is a Japanese text, else `why`.
- [ ] **Step 4: See them pass,** with `WaitingForYou.test.tsx`; only an expectation about the style guide, a speaker's row or the same person (it loses its "2 lines") may change.
- [ ] **Step 5: Commit** `feat: a waiting row knows its reason`

---

### Task 4: The Decisions panel

**Files:**
- Create: `frontend/src/components/reference/Decisions.tsx`, `frontend/src/components/reference/Decisions.test.tsx`

**Interfaces:**
- Consumes: `WaitingRow`, `WaitingPage`, `AddedGroup`; `FilterChips`, `ScrollRegion`, `RefPill`, `NoticeBox`, `WaitBars`, `formatStarted`, `referencePath`.
- Produces:

```tsx
/** One page's part of what waits. rows: null until they are read. */
export interface WaitingPart { page: WaitingPage; count: number; rows: WaitingRow[] | null; hasFailed: boolean }
export function Decisions({ slug, waiting, added, hasAddedFailed }: {
  slug: string
  waiting: WaitingPart[] | null        // null: the counts are not read yet; only pages with something waiting, in the sidebar's order
  added: AddedGroup[] | null
  hasAddedFailed: boolean
}): JSX.Element
```

- [ ] **Step 1: Write the failing tests**

```tsx
test('a group of 50 shows whole, one of 51 shows 50 and the rest on request', async () => {
  show({ added: [group(1, 51)] })
  expect(rowsOf('Added 28 Dec 2025 10:20')).toHaveLength(50)
  await userEvent.click(screen.getByRole('button', { name: 'Show all 51' }))
  expect(rowsOf('Added 28 Dec 2025 10:20')).toHaveLength(51)
  again({ added: [group(1, 52)] }) // a later read
  expect(rowsOf('Added 28 Dec 2025 10:20')).toHaveLength(52)
  again({ added: [group(1, 50)] })
  expect(screen.queryByRole('button', { name: /^Show all/ })).toBeNull()
})

test('a row is one link with the Japanese, the English, the reason and its pill', () => {
  show({ waiting: [part('glossary', [{ id: 'p1', item: 'p1', japanese: '灯守り', english: 'lamp keeper', why: 'Two renderings.', pill: { label: 'Flagged', tone: 'crimson' } }])] })
  const row = screen.getByRole('link', { name: '灯守り lamp keeper Two renderings. Flagged' })
  expect(row).toHaveAttribute('href', '/p/s/reference?tab=glossary&item=p1')
  expect(within(row).getByText('灯守り')).toHaveAttribute('lang', 'ja')
  expect(within(row).getByText('Two renderings.')).toHaveAttribute('title', 'Two renderings.')
})
```

  `group(id, n)` starts at `new Date(2025, 11, 28, 10, 20).toISOString()`. The heading's time is `formatStarted` with its "Today" in lower case, so a start in this year has no year: "Added 28 Dec 10:20".

  The 50 count the rows of all pages of "Waiting for you" together. Filters, in one table of cases with waiting rows on every page and one group of each kind of run: Glossary, Characters and Style guide show the waiting rows of that page and the added rows that open it, also those an audit added; Audit shows the waiting audit terms and the audits' groups whole; a group without a row goes. The heading "Waiting for you 12" is the sum of the parts' `count`, with a filter that page's; it does not follow the rows. More cases: "Added today 10:20" and "Added by the term audit ..."; a part before its rows shows bars, a failed one "Could not load." and the others their rows; `hasAddedFailed` the same under what waits; "No decisions yet." with nothing at all and with a filter that finds nothing, and not while something is still being read; an item with `&`, `#` or a space arrives whole.

- [ ] **Step 2: See them fail:** `npx vitest run src/components/reference/Decisions.test.tsx`
- [ ] **Step 3: Implement.** Columns as in the mockup; the pill's column is wide enough for "New character" and is there in every group as soon as one row has a pill, so the columns stay in line. The reason is cut after two lines. Spaces between the cells keep the link's name readable.
- [ ] **Step 4: See them pass.** **Step 5: Commit** `feat: a panel of decisions with their reasons`

---

### Task 5: The right column

**Files:**
- Create: `frontend/src/components/reference/MissingDetails.tsx`, `frontend/src/components/reference/MissingDetails.test.tsx`
- Modify: `frontend/src/components/reference/RunCards.tsx`, `InUseCard.tsx`, `runLine.ts`, and their tests (`runLine.test.ts` where it exists, else in `RunCards.test.tsx`)

**Interfaces:**
- Consumes: `SideCard`, `SideRow` from `components/common/SideCard`; `runLook`, `formatRun`, `stepRow`, `failText`, `isLive`.
- Produces:

```tsx
export function RunCards({ slug, state }: { slug: string; state: ReferenceState | null }): JSX.Element     // as today
export function InUseCard({ slug, inUse }: { slug: string; inUse: ReferenceInUse | null }): JSX.Element
export function MissingDetails({ slug, rows, hasCharacters, hasFailed }: { slug: string; rows: MissingRow[] | null; hasCharacters: boolean; hasFailed: boolean }): JSX.Element
```

- [ ] **Step 1: Write the failing tests**

```tsx
const judge = { asked: 48, accepted: 30, edited: 7, flagged: 4, failed: 7 }

test('a finished run shows what it proposed and what the Judge did', () => {
  cards({ job: prepareJob({ runner: { name: 'job-runner' }, summary: { proposed: 35, judge } }) }) // the page's pill says state and start
  expect(rows('Last Reference run')).toEqual([
    ['Runner', 'job-runner'], ['Proposed', '35'], ['Judged', '48'], ['Accepted by the Judge', '37'], ['Flagged by the Judge', '4']])
})
test('a stopped audit says so', () => {
  cards({ audit_job: audit({ status: 'cancelled', chunks_done: 3, chunks_total: 12 }) })
  expect(rows('Last term audit').slice(1, 3)).toEqual([['Status', 'Stopped'], ['Batch', '3 of 12']])
})
```

  More cases: Judged is left out when it equals Proposed; a figure of 0 or none has no row; the styles' tally (`style_judge`) never shows; a Status row for Running, Paused, Stopping, Failed and Finished with errors and none for Finished; no Status and no Started on the card whose state the pill beside the title shows (today's `withStatus` rule); a live run has "Proposed so far", its batch or step, no progress bar and no Logs; an error and "2 batches failed" in crimson; "Logs" beside the title of an ended run goes to `/p/s/logs?run=7`; "Not run yet". The cases of today's `RunCards.test.tsx` about the runner of a step, the batch a run stopped at and an empty summary stay. In use: today's texts, each label a link to its page. Missing details: a row links to `?tab=characters&item=c3` and says "Gender, speaking style", "Gender" or "Speaking style"; the number beside the title is that of the rows; "Nothing is missing"; "No characters yet"; bars for `null`; "Could not load."

- [ ] **Step 2: See them fail.** **Step 3: Implement.** A row's label is unique within a card; the error's label is "Error".
- [ ] **Step 4: See them pass:** `npx vitest run src/components/reference`. **Step 5: Commit** `feat: Reference's right column`

---

### Task 6: The page and when it reads

**Files:**
- Create: `frontend/src/components/reference/useReferenceHome.ts`, `frontend/src/components/reference/useWaiting.ts`, and `ReferenceHome.test.tsx`
- Modify: `frontend/src/components/reference/ReferenceHome.tsx`, `frontend/src/pages/ReferencePage.tsx` (the classes of `view === 'home'`), and its tests
- Delete: `WaitingForYou.tsx`, `HomeCard.tsx` with their tests

**Interfaces, produced:**

```ts
/** What waits, read again when a count, a run's status, batch, step or a Judge's tally changes, and with `changeKey`. */
export function useWaiting(slug: string, state: ReferenceState | null, changeKey: number): WaitingPart[] | null
/** What was added and what is missing: the same moments without batch and step, and when a figure of "In use now" changes. */
export function useReferenceHome(slug: string, state: ReferenceState | null, changeKey: number): { data: ReferenceHomeData | null; hasFailed: boolean }
```

  `ReferenceHome({ slug, state, changeKey })` keeps its props.

- [ ] **Step 1: Write the failing tests.** The `describe('reading')` of `WaitingForYou.test.tsx` moves to `ReferenceHome.test.tsx` whole and gains a column: for each change, whether `/reference/home` is read again too.

| What changes | What waits | `/reference/home` |
|---|---|---|
| a count | again | again |
| the status of the run or the audit | again | again |
| the batch or the step of either | again | no |
| the Judge's tally, the style Judge's tally | again | again |
| a figure of `in_use` and nothing else (an audit added a term) | no | again |
| `changeKey` | again | again |
| a poll that brings the same | no | no |

  Also: `/reference/home` is read once when the page opens, not again when the state arrives; a page with a count of 0 is not asked; the old rows stay while they are read again; an older answer that lands last changes nothing, for both reads; a group that was empty in between starts with bars; a failed `/reference/home` leaves what waits and the run cards, says "Could not load." under what waits and in Missing details, and the next read clears it; "Show all" stays open over a poll.

- [ ] **Step 2: See them fail:** `npx vitest run src/components/reference src/pages/ReferencePage.test.tsx`
- [ ] **Step 3: Implement.** Both hooks use `useLatestReply(slug)`. The frame is the one of Overview: `minmax(0,1fr)` and 340 px, filling the window; under 1000 px of window width stacked, Decisions in a box of 620 px and the page scrolls.
- [ ] **Step 4: See them pass,** then `npm run build`, `npm run lint`, and search for what was deleted: nothing may name it.
- [ ] **Step 5: Commit** `feat: Reference shows its decisions`

---

### Task 7: In the browser, and the docs

**Files:**
- Modify: `frontend/e2e/layout.spec.ts`
- Modify: `docs/architecture.md` ("Reference pages"), `docs/known-limits.md`, `docs/status-log.md`, `AGENTS.md`

- [ ] **Step 1: Change the browser tests.** `mockReferenceHome` also answers `/reference/home` with two runs, an audit and 20 speakers with missing details. "Reference with ... fits from 390 to 1440 px": all seven audit terms stand in "Waiting for you 13" and no "more in" link; the Japanese and the English share a line on a phone and the reason stands under them; the columns of two groups start at the same place; no pill wraps; a name of 28 letters wraps in its own column. At 1440 x 900 and 1366 x 768 the page itself does not scroll and both lists do. The check of the 160 px column goes.
- [ ] **Step 2: Run them:** `npx playwright test e2e/layout.spec.ts`, then `npm run e2e` once.
- [ ] **Step 3: Look** at Light and Dark at 1440 x 900, 1366 x 768, 896 px and on a phone, with copies of real projects: one with many decisions, one fresh. Open ten added rows of each page at random: each opens the item it names.
- [ ] **Step 4: Docs.** Architecture: the two reads of `ReferenceHome` and when each is read again. Known limits: the one about "N more in ..." goes, the one about a group that could not load names the new places, and a new one: a narrator is known by the name ナレーション only, so one with another name is listed in Missing details. Status log: one entry. AGENTS.md: a field check (a real Reference run and an audit with the page open; the time of `/reference/home` on the Windows server) and the test counts.
- [ ] **Step 5: All tests:** both suites, `npm run lint`, `npm run build`. Commit `docs: Reference shows its decisions`.
