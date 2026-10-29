# U2a: Compact layout, shell and shared pieces — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The app shell holds together at 896 px: a layout sweep test, buttons that never wrap, an icon-only nav rail and a Settings dropdown below 1280 px, narrower list columns, and page titles that never wrap.

**Architecture:** Compact is the base (unprefixed) Tailwind classes and Wide is `xl:` (Tailwind 4's default `xl` = 80rem = 1280 px; no config change). One component tree; CSS switches the layout, code only where an element behaves differently (the Settings `<select>`). A Playwright sweep measures every page at 896, 1024, 1280 and 1440 px and is the test for the layout classes, since jsdom has no layout.

**Tech Stack:** React 19, Tailwind 4, react-router data router, vitest + Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-10-29-compact-layout-design.md` (parts U2b and U2c follow in their own plans).

## Global Constraints

- Switch point 1280 px: base classes = Compact, `xl:` = Wide. Container queries (`@container`, `@min-[Npx]:`, `@max-[Npx]:`) where a component depends on its own width.
- Every screen works at 896 px and wider: no sideways page or grid scrolling, no clipped or spilled button text.
- No second copy of any page or component; nothing hidden in Compact except labels that move into a tooltip.
- Owner UI rules: no gradients, shadows, emoji or all-caps; IBM Plex Sans; cards 10px radius, controls 6px, status chips pills; Light and Dark themes both checked.
- No new dependencies. Native `title` is an acceptable tooltip.
- Commands: `cd frontend && npm test`, `npm run build`, `npm run lint`, `npm run e2e`. Every subagent runs on sonnet.

## Review Focus

- A Settings section switch from the dropdown while a section has unsaved edits: the "Discard unsaved changes?" prompt shows, and Stay leaves the dropdown showing the current section (Task 4 test).
- Icon-only nav items keep their accessible names (`getByRole('link', { name: 'Needs you' })` still finds them; the count is in the name only as today) (Task 3 test).
- A run in progress while the rail is compact: the Run icon carries a status mark that links to Run; nothing else of the run card is lost in Wide (Task 3 test).
- The Assistant item in the rail (shown only when `chat?.runner.ok`) keeps its toggle, its `aria-pressed` and its running / waiting dot in Compact (Task 3 test).
- The theme toggle in Compact switches Light and Dark and announces the theme it will switch to (Task 3 test).

---

## File map

- Create `frontend/e2e/layout.spec.ts` (sweep), `frontend/e2e/layoutSweep.ts` (the in-page measuring function).
- Modify `frontend/src/components/common/buttons.ts`; `components/needs/NeedsDetail.tsx`; `components/spot/SpotCheckDetail.tsx`; `pages/SpotCheckPage.tsx`.
- Modify `components/layout/NavRail.tsx`, `RunCard.tsx`, `ThemeSwitch.tsx`.
- Modify `components/settings/SettingsNav.tsx`, `pages/SettingsPage.tsx`.
- Modify the two-pane grids: `pages/NeedsYouPage.tsx:229`, `pages/SpotCheckPage.tsx:319`, `pages/SetupPage.tsx:452`, `pages/LogsPage.tsx:51`, `components/settings/CharactersSection.tsx:156`; titles in `pages/AllLinesPage.tsx:136-138` and the other page headers.
- Modify `frontend/e2e/smoke.spec.ts` (Settings link clicks at 1100 px).

### Task 1: Layout sweep test

**Files:**
- Create: `frontend/e2e/layoutSweep.ts`, `frontend/e2e/layout.spec.ts`

**Interfaces:**
- Produces: `sweep(page: Page): Promise<string[]>` in `layoutSweep.ts`, returning one message per problem found in the current page; `PAGES` in `layout.spec.ts`, a list of `{ path: string; name: string; skip?: ('grid')[] }` that U2b and U2c extend.

- [ ] **Step 1: Write `sweep`.** It runs `page.evaluate` and reports: the document wider than the viewport; any element with `overflow-x: auto|scroll` whose `scrollWidth > clientWidth + 2` except a message window box whose font size is at the 9 px floor (`[data-testid="message-text"]`'s box; U2b adds the scaling, so until then message windows are reported and the page lists `skip: ['grid']` where needed); any `button` whose `scrollWidth > clientWidth + 2` or `scrollHeight > clientHeight + 2`; any `button`, `a`, `[role=tab]` or `h1`/`h2` whose text nodes sit on more than one line (group `Range.getClientRects()` tops of text nodes only, 6 px tolerance; skip elements taller than 80 px, which are list rows by design). Each message names the element (`tag "text"`) and the numbers.
- [ ] **Step 2: Write `layout.spec.ts`.** A `beforeAll` creates project "Layout" through the same New project steps as `smoke.spec.ts:3-8`, runs the fake pipeline through the API (`POST /api/projects/layout/pipeline` with `{ scope: {}, options: {} }`, as `runPipeline` sends for the whole project; poll `GET .../jobs/{id}` until not running), draws a Spot-check sample (`POST .../spot-check/sample`) and adds a character (`POST .../characters` with `{ name_jp: '可子' }`). Then for each width in `[896, 1024, 1280, 1440]` and each entry of `PAGES` (`/p/layout/run`, `needs-you`, `spot-check`, `setup`, `lines`, `patch`, `logs`, and each Settings section id from `SECTION_GROUPS`), set the viewport (height 900), go to the page, wait for the network to be idle, and `expect(await sweep(page)).toEqual([])`.
- [ ] **Step 3: Run it and record the failures.** Run `npm run e2e -- layout.spec.ts`. Expected: FAIL at 896 and 1024 (button wraps on Needs you and Spot-check, the Characters editor, grids). Keep the failure list in the task report; Tasks 2 to 5 turn it green except entries U2b and U2c own (mark those pages with `skip` and a comment naming the part, so this plan ends green).
- [ ] **Step 4: Commit** `test: layout sweep at four widths`.

### Task 2: Buttons never wrap; action bars wrap whole buttons

**Files:**
- Modify: `frontend/src/components/common/buttons.ts:1`, `components/needs/NeedsDetail.tsx:278-318`, `components/spot/SpotCheckDetail.tsx:140-162`, `pages/SpotCheckPage.tsx:295`
- Test: `components/common/buttons.test.ts` (create), `NeedsDetail.test.tsx`, `SpotCheckDetail.test.tsx`, `SpotCheckPage.test.tsx`

- [ ] **Step 1: Failing tests.** `buttons.test.ts`: `expect(primaryButton).toContain('whitespace-nowrap')` (and for `secondaryButton`, `dangerButton`). `NeedsDetail.test.tsx`: the text "Ctrl+Enter approves, Alt+R re-translates, Alt+Q auto-fixes" is no longer in the detail (`queryByText` null). `SpotCheckDetail.test.tsx`: "G looks good, S sends back" no longer in the detail. `SpotCheckPage.test.tsx`: the header reads "Audit a random sample of auto-accepted lines. G looks good, S sends back, J / K next, previous."
- [ ] **Step 2:** Run `npm test -- buttons NeedsDetail SpotCheckDetail SpotCheckPage`; expected FAIL.
- [ ] **Step 3: Implement.** Add `whitespace-nowrap` to `buttonClass`. In both bars the button group becomes `flex flex-wrap items-center gap-2`; drop the two hint spans; the Spot-check header `<p>` gets the shortcut sentence. The "Fix the QC errors..." and "Waiting for..." notes stay, wrapping under the buttons.
- [ ] **Step 4:** Unit tests PASS; `npm run e2e -- layout.spec.ts` shows no button wrap on Needs you and Spot-check.
- [ ] **Step 5: Commit** `fix: buttons keep their label on one line`.

### Task 3: Compact nav rail

**Files:**
- Modify: `frontend/src/components/layout/NavRail.tsx`, `RunCard.tsx`, `ThemeSwitch.tsx`
- Test: `NavRail.test.tsx`, `RunCard.test.tsx`, `ThemeSwitch.test.tsx`

**Interfaces:**
- Produces: `RunMark({ slug, status }: { slug: string; status: RunStatus }): JSX.Element | null` exported from `RunCard.tsx` (a small dot, indigo pulse while running, ochre when paused, `aria-label` "Run running" / "Run paused", `null` when idle or unknown).

- [ ] **Step 1: Failing tests.** `NavRail.test.tsx`: every item link has `title` equal to its label and is found by `getByRole('link', { name: <label> })`; the label span has class `sr-only xl:not-sr-only`; the project title `h1` has `hidden xl:block`; the Needs you count pill is still rendered; the Assistant button keeps `aria-pressed` and its label as accessible name. With a running `useRunStatus` mock, `getByLabelText('Run running')` is inside the Run link. `RunCard.test.tsx`: `RunMark` returns null for idle, and a labelled dot for running and paused. `ThemeSwitch.test.tsx`: a compact button (`xl:hidden`) named "Switch to light theme" in dark sets the theme to light when clicked; the segmented control has `hidden xl:flex`.
- [ ] **Step 2:** Run `npm test -- NavRail RunCard ThemeSwitch`; expected FAIL.
- [ ] **Step 3: Implement.** Rail width `w-14 xl:w-52`; items centre their icon in Compact (`justify-center xl:justify-start`); the count pill sits on the icon's corner in Compact (`absolute` inside a `relative` link) and inline in Wide; `RunMark` inside the Run link, shown `xl:hidden`; the run card `hidden xl:block`. All projects and the Assistant button follow the item rules. ThemeSwitch renders both controls, one per layout.
- [ ] **Step 4:** Unit tests PASS; at 896 the sweep finds no rail problems; screenshot check of the rail in both themes in the task report.
- [ ] **Step 5: Commit** `feat: icon-only nav rail below 1280 px`.

### Task 4: Settings dropdown below 1280 px

**Files:**
- Modify: `frontend/src/components/settings/SettingsNav.tsx`, `pages/SettingsPage.tsx:70`
- Test: `components/settings/SettingsNav.test.tsx` (create), `pages/SettingsPage.test.tsx`

- [ ] **Step 1: Failing tests.** `SettingsNav.test.tsx`: a `<select aria-label="Settings section">` lists every item of `SECTION_GROUPS` inside one `<optgroup label={group.name}>` per group, option text `"Characters (3)"` when a count is 3 and plain label otherwise, value = section id, selected = the current route's section; choosing "glossary" navigates to `/p/x/settings/glossary`. `SettingsPage.test.tsx`: with a dirty section, choosing another option shows "Discard unsaved changes?"; Stay keeps the select's value on the current section.
- [ ] **Step 2:** Run `npm test -- SettingsNav SettingsPage`; expected FAIL.
- [ ] **Step 3: Implement.** `SettingsNav` renders the select (`xl:hidden`) and the existing link list (`hidden xl:flex`); the select is controlled from the current route (`useParams` / `useLocation`), so a blocked navigation leaves it showing the current section. `SettingsPage` grid becomes `grid-cols-1 xl:grid-cols-[232px_minmax(0,1fr)]` with the nav above the section in Compact.
- [ ] **Step 4:** Unit tests PASS; at 896 the sweep finds no problem on any Settings section except entries U2c owns.
- [ ] **Step 5: Commit** `feat: Settings sections as a dropdown below 1280 px`.

### Task 5: List columns narrow; titles never wrap; smoke test steps

**Files:**
- Modify: `pages/NeedsYouPage.tsx:229`, `pages/SpotCheckPage.tsx:319`, `pages/SetupPage.tsx:452`, `pages/LogsPage.tsx:51`, `components/settings/CharactersSection.tsx:156`, page titles (`AllLinesPage.tsx:136-138`, `NeedsYouPage.tsx:216`, `SpotCheckPage.tsx:294`, `SetupHeader.tsx:64`, `PatchPage.tsx:156`, `LogsPage.tsx:28`, `SettingsPage.tsx:69`, `RunHeader.tsx:171`), `frontend/e2e/smoke.spec.ts:9-41`

- [ ] **Step 1: Failing check.** `layout.spec.ts` at 896 and 1024 reports the Characters editor and the All lines title (from Task 1's run).
- [ ] **Step 2: Implement.** Each list grid: `grid-cols-[280px_minmax(0,1fr)] xl:grid-cols-[380px_minmax(0,1fr)]` (Characters: `280px` / `xl:340px`). Each page title gets `whitespace-nowrap`; the All lines title row becomes `flex flex-wrap items-baseline gap-x-4` so the hint wraps under the title.
- [ ] **Step 3: Smoke steps.** In `smoke.spec.ts` set the viewport to 1440 x 800 before the Settings link clicks at lines 9-22 and 27, and keep the Character editor layout checks at 1100 and 1700 (they test the editor's own container query, which still holds once the menu is a dropdown; if the 1100 case changes because the editor is wider, assert the side-by-side layout at 1100 instead and say so in the report).
- [ ] **Step 4:** `npm test`, `npm run build`, `npm run lint`, `npm run e2e` all PASS (sweep green except `skip`ped U2b/U2c entries).
- [ ] **Step 5: Commit** `feat: narrower list columns below 1280 px`.

### Field check (after merge)

On D.C.5 through the DevTools MCP at 896, 1024, 1280 and 1440 px in both themes: the rail, the run mark during a run, the Assistant item, the theme toggle, the Settings dropdown with an unsaved edit, and the list columns on Needs you, Spot-check, Setup, Logs and Settings › Characters.
