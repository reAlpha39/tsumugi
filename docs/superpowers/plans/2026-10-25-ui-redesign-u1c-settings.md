# UI redesign U1c: Settings Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Settings becomes eight one-page sections behind a grouped sub-navigation (`/p/:slug/settings/:section`), Characters becomes a list and one editor, runners become cards, and leaving a section with unsaved edits asks first.

**Architecture:** The app moves to a data router (`createBrowserRouter` with one splat route that mounts today's `<Routes>`), because `useBlocker` needs one. The Settings layout route owns the sub-navigation, the counts and the blocker; each section is its own route component that loads what it needs when it mounts and reports whether it has unsaved edits (`useReportDirty`). The leaf components (`RunnerEditor`, `GlossaryEditor`, `HostAccess`, `PipelineStages`, `VndbPanel`, `SpeakersList`) keep their saves, validation and messages. `CharactersSection` is rewritten around a pure draft module, an editor and a list.

**Tech Stack:** React 19, react-router 8.5 (data router), Tailwind 4 (container queries `@container` and `@min-[560px]:`), lucide-react, Vitest + Testing Library (jsdom), Playwright. No new dependency.

**Spec:** `docs/superpowers/specs/2026-10-25-ui-redesign-design.md` (read it first: 1.3, 2.1 narrow windows, 2.7, 6 Settings tests). Visual reference: `docs/superpowers/specs/2026-10-25-ui-redesign-mock.html` (the two Settings screens and the `.snav`, `.split`, `.clist`, `.editor`, `.rcard` CSS). Where they differ the spec wins. This part runs after U1a and U1b (`docs/superpowers/plans/2026-10-25-ui-redesign-u1a-tokens-theme-shell.md`), whose `Card`, `Pill`, `ScrollRegion`, tokens and guard tests it uses.

**The router decision (Task 1).** `useBlocker` calls `useDataRouterContext("useBlocker")` and throws under `BrowserRouter` and `MemoryRouter` (`frontend/node_modules/react-router/dist/development/lib/hooks.js` line 1253). `unstable_usePrompt` is built on it and asks with `window.confirm` (`lib/dom/lib.js` line 1231), but the spec wants an in-app prompt with Stay and Discard. So: a data router, `useBlocker`, and our own dialog. What it breaks: nothing that exists. Only the Settings layout calls `useBlocker`, so every test that renders a page under `MemoryRouter` keeps working; only the Settings tests (Task 2 on) mount a memory data router through a new helper.

## Global Constraints

- IBM Plex Sans everywhere, sentence case, no all-caps, no shadows, no gradients, no emoji, no robot or sparkle icons; icons are Lucide. Monospace only in tag chips, the message window and history ids.
- Radii: buttons, inputs, selects 6px (`rounded-control`); cards 10px (`rounded-card`); status chips full pills.
- Every text and background pair is at least 4.5:1 in both themes: use only the token utilities (`bg-paper`, `bg-surface`, `bg-input`, `text-ink`, `text-muted`, `border-rule`, `text-indigo`, `bg-indigo-solid`, `bg-indigo-tint`, `text-moss`, `text-ochre-ink`, `text-crimson`, `bg-crimson-tint`). U1a's guard test fails on `bg-indigo` without `-solid`, on `text-ochre` without `-ink`, and on any hard-coded `#rrggbb` in a non-test file.
- Settings sub-navigation: 232px wide, on the paper background beside the page; group names muted semibold; the selected item is a white rounded item with a 1px rule border and indigo text. Characters and Glossary show their counts.
- Routes `/p/:slug/settings/:section`, sections `game`, `text-box`, `pipeline`, `style-guide`, `characters`, `glossary`, `speakers`, `access`; `/settings` redirects to `game`; `settings#reimport`, `#get-scripts` and `#game` open `game` and scroll to that part.
- One section per page: the page title is 16px semibold, with its help text under it. Saving, validation and the messages of each section are unchanged.
- Unsaved edits: leaving a section (another sub-nav item, a main-nav item, the browser's back) asks "Discard unsaved changes?" with Stay and Discard; closing the tab warns with the browser's own prompt while the section is unsaved.
- Characters page: a card with "VNDB id", the id as a link, the Update from VNDB button and the novel search on the right; under it a 340px list card ("Find a character", "n characters", "Most lines first", groups "In this game" and "No lines in this game", a "New character" button) and one editor card; "Unsaved changes. Save or discard." when switching with unsaved edits.
- Narrow windows: a two-column area inside a card stacks to one column below a 560px container width (CSS container queries). The Settings sub-navigation stays.
- Every function of today's Settings stays (spec 1.3). Existing tests that pin behaviour stay; a test that pins the old table or single-page layout is changed deliberately and the change is named in its task.
- Every subagent runs on sonnet (owner rule, 2026-10-23). Tests first (RED, GREEN, refactor); every new branch has a passing and a failing test. Immutable updates, small files, errors handled explicitly. Commit messages `<type>: <description>`. Do not commit `tools/VNTextPatch/names.xml`. Do not push.
- Commands, from `frontend/`: `npm test`, `npm run lint`, `npm run build`, `npm run e2e`.

## Review Focus

Failure modes the spec implies but its test list does not name, most likely first. Each has its test in the task named.

1. An alias typed in the Aliases box but not yet committed with Enter or a comma, then Save: it is saved with the character, not lost (Task 6).
2. "Update from VNDB" (or any reload) while the editor shows a character: untouched fields show the new server values and Save does not send stale ones; fields the person edited keep what was typed (Tasks 6 and 7).
3. The browser's back button, a main-nav click, and a refused save: back and main-nav ask first; a save the server refuses leaves the edits and the prompt in place (Task 4).
4. An unknown section (`/settings/nope`) and a hash with no element (`#nothing`) neither blank the page nor throw (Tasks 2 and 3).
5. A stored gender word that is not in the select (the old field was free text): it is shown, kept as an option, and saved unchanged (Task 6).

## File structure

- Create `frontend/src/router.tsx` (`appRoutes`), `frontend/src/test/dataRouter.tsx` (+ `dataRouter.test.tsx`), `frontend/src/App.test.tsx`.
- Create in `frontend/src/components/settings/`: `sections.ts`, `settingsContext.ts`, `useSettingsData.ts`, `SettingsNav.tsx`, `SectionPage.tsx`, `PartCard.tsx`, `projectSave.tsx` (the save hook and row moved out of the old page), `fieldStyles.ts`, `useDirty.ts`, `UnsavedPrompt.tsx`, and `characters/` with `characterDraft.ts`, `AliasChips.tsx`, `CharacterEditor.tsx`, `CharacterList.tsx`; each with a `.test` file where it has logic.
- Create in `frontend/src/pages/settings/`: `SettingsIndex.tsx`, `GamePage.tsx`, `TextBoxPage.tsx`, `PipelinePage.tsx`, `StyleGuidePage.tsx`, `CharactersPage.tsx`, `GlossaryPage.tsx`, `SpeakersPage.tsx`, `AccessPage.tsx`, `settingsRoute.tsx`.
- Modify `frontend/src/main.tsx`, `App.tsx`, `services/session.ts`, `pages/SettingsPage.tsx` (becomes the layout), `components/common/buttons.ts` (`dangerButton`), `components/settings/RunnerEditor.tsx`, `PipelineStages.tsx`, `GlossaryEditor.tsx`, `HostAccess.tsx`, `VndbPanel.tsx`, `SpeakersList.tsx`, `CharactersSection.tsx` (rewritten), `components/projects/NewProjectFlow.tsx`, `pages/PatchPage.tsx`, `components/lines/CharacterCard.tsx`, their tests, `e2e/smoke.spec.ts`, and the docs of Task 8.

---

### Task 1: A data router, so a page can block navigation

**Files:**
- Create: `frontend/src/router.tsx`, `frontend/src/test/dataRouter.tsx`, `frontend/src/test/dataRouter.test.tsx`, `frontend/src/App.test.tsx`
- Modify: `frontend/src/main.tsx`, `frontend/src/services/session.ts`, `frontend/src/services/session.test.ts`

**Interfaces:**
- Produces: `router.tsx` `export const appRoutes: RouteObject[]` = `[{ path: '*', element: <App /> }]`. `main.tsx` renders `<RouterProvider router={createBrowserRouter(appRoutes)} />` instead of `<BrowserRouter><App /></BrowserRouter>`. `App.tsx` is not changed: its `<Routes>` keep working as descendant routes of the splat route, and every hook that needs a data router now has one.
- Produces: `test/dataRouter.tsx` `export function renderWithDataRouter(ui: ReactElement, entries: string | string[], initialIndex?: number): RenderResult & { router: ReturnType<typeof createMemoryRouter> }`. It builds `createMemoryRouter([{ path: '*', element: ui }], { initialEntries, initialIndex })` and renders it with `RouterProvider`. `ui` brings its own `<Routes>`, as `App` does.

- [ ] **Step 1: Write the failing tests.**
  - `dataRouter.test.tsx`: `a blocker holds a navigation until it proceeds`: a `Guard` component calls `useBlocker(true)` and renders a `Go` button (`onClick={blocker.proceed}`) when `blocker.state === 'blocked'`, else the text `stay`; routes `/a` (Guard) and `/b` (text `arrived`). `renderWithDataRouter(<Routes>...</Routes>, '/a')`; `await act(() => router.navigate('/b'))` shows `Go` and `router.state.location.pathname` is still `/a`; clicking `Go` shows `arrived`. Failing case: the same with `useBlocker(false)` arrives at `/b` at once. `entries` with an `initialIndex` of 1 and `router.navigate(-1)` is held by `useBlocker(true)` (the back button case).
  - `App.test.tsx` (`import * as session from './services/session'`, `import * as api from './services/api'`, `createMemoryRouter(appRoutes, { initialEntries: ['/'] })` with `RouterProvider`): `shows the Projects page at / under a data router` (`bootstrapSession` resolves `{ ok: true, isHost: false }`, `listProjects` resolves `[]`; `findByRole('heading', { name: 'Projects' })`); `shows the open-link message when the session is refused` (`{ ok: false }` gives `OPEN_LINK_MESSAGE`); `says it could not reach the server when the session call fails` (rejects; `Could not reach the server.`).
  - `session.test.ts`: `keeps the history entry's state when it strips the token`: `history.replaceState({ idx: 3 }, '', '/?token=abc')`, run `bootstrapSession` with the fetch stubs of the first test, expect `history.state` toEqual `{ idx: 3 }` and `location.search` empty. (The router stores its entry index in `history.state`; wiping it makes a later Back to that entry unblockable.)
- [ ] **Step 2: Run them to verify they fail.** Run: `cd frontend && npx vitest run src/test src/App.test.tsx src/services/session.test.ts` Expected: FAIL (modules not found; `history.state` is `null`).
- [ ] **Step 3: Implement** `router.tsx`, `test/dataRouter.tsx` and the `main.tsx` change as under Interfaces; in `session.ts` pass `history.state` instead of `null` as the first argument of `history.replaceState`.
- [ ] **Step 4: Run them to verify they pass, then the whole suite and the build.** Run: `cd frontend && npm test && npm run lint && npm run build` Expected: PASS (the tests that render pages under `MemoryRouter` are untouched).
- [ ] **Step 5: Commit.**

```bash
git add frontend/src
git commit -m "feat: mount the app on a data router so a page can block navigation"
```

---

### Task 2: The Settings shell: sub-navigation, routes, eight section pages

**Files:**
- Create: in `frontend/src/components/settings/`: `sections.ts`, `settingsContext.ts`, `useSettingsData.ts`, `SettingsNav.tsx`, `SectionPage.tsx`, `PartCard.tsx`, `projectSave.tsx`, `fieldStyles.ts`; in `frontend/src/pages/settings/`: `SettingsIndex.tsx`, `GamePage.tsx`, `TextBoxPage.tsx`, `PipelinePage.tsx`, `StyleGuidePage.tsx`, `CharactersPage.tsx`, `GlossaryPage.tsx`, `SpeakersPage.tsx`, `AccessPage.tsx`, `settingsRoute.tsx`
- Modify: `frontend/src/pages/SettingsPage.tsx` (becomes the layout), `frontend/src/App.tsx` (the `settings` route), `frontend/src/components/settings/SpeakersList.tsx` (field class from `fieldStyles`)
- Test: `frontend/src/pages/SettingsPage.test.tsx` (rewritten), `frontend/src/pages/settings/SpeakersPage.test.tsx`, `frontend/src/components/settings/SectionPage.test.tsx`

**Interfaces:**
- Consumes: `renderWithDataRouter` (Task 1); `Card`, `ScrollRegion` from `components/common/`; `ShellContext`, `useShellRefresh`, `IsHostContext` from `context.ts`.
- Produces `sections.ts`: `export type SectionId = 'game' | 'text-box' | 'pipeline' | 'style-guide' | 'characters' | 'glossary' | 'speakers' | 'access'`; `export type CountKey = 'characters' | 'glossary'`; `export interface SectionItem { id: SectionId; label: string; count?: CountKey }`; `export interface SectionGroup { name: string; items: SectionItem[] }`; `export const SECTION_GROUPS: SectionGroup[]` = Project (`game` "Game and scripts", `text-box` "Text box and parser"), Translation (`pipeline` "Pipeline and runners", `style-guide` "Style guide"), Assistance (`characters` "Characters" count `characters`, `glossary` "Glossary" count `glossary`, `speakers` "Speaker names"), Access (`access` "Host and access"); `export const DEFAULT_SECTION: SectionId = 'game'`.
- Produces `settingsContext.ts`: `export interface SettingsContext extends ShellContext { setDirty: (dirty: boolean) => void; setCount: (key: CountKey, count: number) => void }` and `export function useSettings(): SettingsContext` (reads `useOutletContext<SettingsContext | undefined>()`; every missing piece is a no-op, as `useShellRefresh` does). The layout's context must carry the shell's `refresh`, because its `Outlet` hides the shell's context from the sections.
- Produces `useSettingsData.ts`: `export interface SettingsData { project: ProjectOut; settings: SettingsOut }` and `export function useSettingsData(slug: string): { data: SettingsData | null; failed: boolean; refreshProject: () => void }`: reads `getProject(slug)` and `getSettings()` together when the section mounts (so a section never shows data cached before a save in another one); `failed` when either fails; `refreshProject` reads the project again and replaces only it, ignoring a failed read.
- Produces `SectionPage.tsx`: `export function SectionPage(props: { title: string; help?: ReactNode; failed?: boolean; scroll?: boolean; children: ReactNode }): JSX.Element`: a column holding an `h2` (`text-base font-semibold`, 16px) and the help (`text-muted`), then, when `failed`, `<p role="alert" className="text-crimson">Could not load the settings.</p>`, else the children inside `<ScrollRegion label={title} className="flex flex-1 flex-col gap-3.5 pr-1">` (default), or bare when `scroll` is `false`.
- Produces `PartCard.tsx`: `export function PartCard(props: { id?: string; title: string; children: ReactNode }): JSX.Element`: `Card as="section"` with `px-5 py-4`, `aria-labelledby` its `h3` (`mb-2 text-pane font-semibold`); `id` is the anchor id.
- Produces `projectSave.tsx`: `useProjectSave()` and `SaveRow` moved verbatim from the old `SettingsPage.tsx`. `fieldStyles.ts` (constants only): `export const control = 'h-[34px] rounded-control border border-rule bg-input px-2.5 text-body text-ink placeholder:text-muted'` (no width, for fields that set their own), `export const input = `${control} w-full``, `export const textarea = 'w-full rounded-control border border-rule bg-input px-2.5 py-2 text-body text-ink placeholder:text-muted'`, `export const fieldLabel = 'text-meta text-muted'`.
- Produces `SettingsNav.tsx`: `export function SettingsNav(props: { slug: string; counts: Partial<Record<CountKey, number>> }): JSX.Element`: `<nav aria-label="Settings sections">`, each group a muted semibold name (`text-meta font-semibold text-muted`, 18px above except the first) over `NavLink`s to `/p/${slug}/settings/${id}`; item `flex h-8 items-center justify-between rounded-control border px-2.5 text-body`, active `border-rule bg-surface font-medium text-indigo`, inactive `border-transparent text-ink hover:bg-surface`; a count shows only when it is a number, as `<span className="text-meta text-muted">` after the label with a literal `{' '}` text space between them (jsdom has no CSS, so without the space the link's accessible name would be "Characters24"; it must read "Characters 24").
- Produces `pages/SettingsPage.tsx`: `export function SettingsPage(): JSX.Element`, the layout route (it reads `slug` from `useParams()` and renders the layout keyed by it). It loads the two counts (`getCharacters(slug).length`, `getGlossary(slug).length`, a failure leaves a count unset), renders `h2 Settings` (`text-page font-semibold`), a grid `grid-cols-[232px_minmax(0,1fr)] gap-5` of `SettingsNav` and `<Outlet context={context} />` (root `flex h-full min-h-0 flex-col gap-3.5 p-5`), and provides a memoised `SettingsContext` whose `setCount` ignores an unchanged count (`setDirty` is a no-op here; Task 4 gives it a state).
- Produces `pages/settings/*Page.tsx`: `export function XPage(): JSX.Element` for `Game`, `TextBox`, `Pipeline`, `StyleGuide`, `Characters`, `Glossary`, `Speakers`, `Access`, each taking the slug from `useParams()` and rendering a `SectionPage`. `SettingsIndex()` returns `<Navigate to={{ pathname: `/p/${slug}/settings/${DEFAULT_SECTION}`, hash }} replace />` (the hash kept). `settingsRoute.tsx`: `export const settingsRoute` = `<Route path="settings" element={<SettingsPage />}>` with an `index` route and a `*` route (both `SettingsIndex`) and one route per section id.

Help text (exact):

| Section | Title | Help |
|---|---|---|
| game | Game and scripts | Where the game and its scripts are, and how to read the scripts again. |
| text-box | Text box and parser | The size of the game's message box, and the settings that decide where messages start and end. |
| pipeline | Pipeline and runners | Each stage uses one runner. Lines that come through clean are accepted automatically. Every stage explains non-obvious choices in a short note. |
| style-guide | Style guide | Sent with every chunk. Set the tone and say which cultural terms to keep, such as honorifics. |
| characters, glossary | Characters, Glossary | Characters and terms apply to chunks sent from now on. Lines already drafted keep their text until you draft them again. |
| speakers | Speaker names | Speaker tags in the script that no character holds yet. Add each as a character, or as an alias of one. |
| access | Host and access | Where the server listens, the tools it runs, and the access token. |

- [ ] **Step 1: Write the failing tests.**
  - `SectionPage.test.tsx`: shows the title as a level-2 heading and the help; the children sit in `getByRole('region', { name: <title> })` with the class `overflow-y-auto`; `scroll={false}` has no region; `failed` shows the alert `Could not load the settings.` and not the children.
  - `SpeakersPage.test.tsx` (a `MemoryRouter` with `Routes` at `/p/s/settings/speakers`; `getSpeakers`, `getCharacters` stubbed): lists each tag with its line count (the table and buttons of `SpeakersList`); `Add 杉並 as character` calls `createCharacter('s', { name_jp: '杉並' })` and, after `getSpeakers` answers `[]` the second time, the tag leaves the list; `Add as alias` calls `updateCharacter('s', 1, { aliases: [...] })` and the tag leaves; with no tags the page says `Every speaker tag in the script has a character.`; a rejected `getSpeakers` shows an alert `Could not load the speakers.`. (These replace the speaker tests that `CharactersSection.test.tsx` has today; Task 7 deletes those.)
  - `SettingsPage.test.tsx`, rewritten around `renderSettings(path = 'game', { isHost = false, dump, vndbId } = {})`: it stubs what today's `renderSettings` stubs, mounts `<IsHostContext.Provider value={isHost}><Routes><Route path="/p/:slug">{settingsRoute}</Route></Routes></IsHostContext.Provider>` with `renderWithDataRouter(..., `/p/s/settings/${path}`)`, and returns the router. New tests:
    - `the sub-navigation lists the groups and sections in order`: group names `Project, Translation, Assistance, Access`; link names (with `getCharacters` and `getGlossary` resolving `[]`) `Game and scripts, Text box and parser, Pipeline and runners, Style guide, Characters 0, Glossary 0, Speaker names, Host and access`.
    - `shows each section's title at its own route` (`test.each` over the eight ids and titles above): a level-2 heading with the title, and that section's link has `aria-current="page"`.
    - `counts come from the characters and the glossary`: 3 characters and 2 terms give `Characters 3` and `Glossary 2`; a rejected `getCharacters` leaves the link named `Characters`, and the page still renders.
    - `/settings redirects to game and keeps the hash`: entry `/p/s/settings#reimport` ends at `router.state.location` with pathname `/p/s/settings/game` and hash `#reimport`. `an unknown section goes to game too` (Review Focus 4): `/p/s/settings/nope`.
    - `clicking a sub-navigation item opens its section`.
    - `a section reads its data again each time it opens`: on `text-box`, save 48 (`updateProject` resolves a project with `chars_per_line: 48`), go to `Style guide`, come back with `getProject` now answering 48: the box shows 48, and `getProject` was called three times.
    - `a failed load says so and the sub-navigation stays`: `getProject` rejects; `Could not load the settings.` and the nav links are there.
  - Keep every other test of the old `SettingsPage.test.tsx`, mounted at the section that now holds its control: host and access → `access`; characters (novel link, `Add character`, the closing sentence now the help text) → `characters`; glossary → `glossary`; game folders, LAN client, dump, finished dump, re-import → `game`; parser (region change, invalid JSON, valid JSON) and text box size → `text-box`; style guide → `style-guide`. Drop `the sections come in order` (the nav tests replace it) and the heading-order assertions of the characters and glossary tests.
- [ ] **Step 2: Run them to verify they fail.** Run: `cd frontend && npx vitest run src/pages src/components/settings/SectionPage.test.tsx` Expected: FAIL (modules not found).
- [ ] **Step 3: Move, do not rewrite.** `TextBoxSection` and `ParserSection` (with `regionChanges` and `REGION_SETTINGS`) go to `TextBoxPage.tsx`; `StyleGuideSection` to `StyleGuidePage.tsx`; `GameSection`, `Path`, `ReimportSection`, `GetScriptsSection` to `GamePage.tsx`. They keep their bodies, labels, buttons and messages. Only the wrapper changes (`Section` becomes `PartCard`, with the same ids `game`, `reimport`, `get-scripts`), the data comes from `useSettingsData` instead of props, and the field classes come from `fieldStyles` (`input`; the two text-box number fields are `${control} w-28`; `pathInput` is `input`). `GamePage` keeps `key={project.extracted_dir ?? ''}` on `GameSection` and, after an import, calls the shell's `refresh` (from `useShellRefresh()`) and `refreshProject()`, as the old `imported()` did. Text Box and Parser are two `PartCard`s on one page, the Game page has three.
- [ ] **Step 4: Build the rest.** `StyleGuidePage` puts its textarea and `SaveRow` in a plain `Card className="px-5 py-4"` (the page title already names it). `PipelinePage`: a `PartCard title="Pipeline"` with `PipelineStages` and then `RunnerEditor` (Task 5 restyles both). `CharactersPage`: `SectionPage scroll={false}` around the existing `CharactersSection` for now (it still lists the speakers below its table; Task 7 removes that), `vndbId` from the project. `GlossaryPage` and `AccessPage` wrap `GlossaryEditor` and `HostAccess` in `Card className="px-5 py-4"` (access, not host: the explanation `Host settings and the access token can be changed only on the machine that runs the server.`). `SpeakersPage` (loads `getSpeakers` and `getCharacters`, reads them again after `SpeakersList`'s `onChanged`, shows the empty sentence above) puts the list in the same kind of card. In `SpeakersList` replace the local `input` by `${control} w-48` from `fieldStyles`. Then `SettingsNav`, the layout, `settingsRoute`, and in `App.tsx` replace the `settings` route with `{settingsRoute}`.
- [ ] **Step 5: Run the tests, then everything.** Run: `cd frontend && npm test && npm run lint && npm run build` Expected: PASS. jsdom has no layout, so heights and scrolling are not checked here (Task 7's e2e step and the owner's check after U1e cover them).
- [ ] **Step 6: Commit.**

```bash
git add frontend/src
git commit -m "feat: Settings sections behind a sub-navigation, one route each"
```

---

### Task 3: Hash links, in-app links and the smoke test

**Files:**
- Modify: `frontend/src/pages/settings/GamePage.tsx`, `frontend/src/components/projects/NewProjectFlow.tsx`, `frontend/src/pages/PatchPage.tsx`, `frontend/src/components/lines/CharacterCard.tsx`, `frontend/e2e/smoke.spec.ts`
- Test: `frontend/src/pages/SettingsPage.test.tsx`, `frontend/src/components/projects/NewProjectFlow.test.tsx`, `frontend/src/pages/PatchPage.test.tsx`, `frontend/src/components/lines/CharacterCard.test.tsx`

**Interfaces:**
- Consumes: the routes of Task 2.
- Produces: `GamePage` scrolls the element named by the URL hash into view once its data has loaded and whenever the hash changes. New link targets: `NewProjectFlow` "Open its settings" and `PatchPage` "Game settings" go to `/p/${slug}/settings/game`; `PatchPage` "Import again" to `/p/${slug}/settings/game#reimport`; `CharacterCard` "Edit in Settings" to `/p/${slug}/settings/characters`.

- [ ] **Step 1: Write the failing tests.**
  - `SettingsPage.test.tsx` (`beforeEach` assigns `Element.prototype.scrollIntoView = vi.fn()`, `afterEach` deletes it; jsdom has none): `#reimport` at `/p/s/settings/game#reimport` calls it once, on the element whose id is `reimport`; the old link form `/p/s/settings#get-scripts` lands on `game` and scrolls the `get-scripts` element (it exists for a LAN client too, as the explanation); `#game` likewise; Review Focus 4: `#nothing` does not call it and does not throw; no hash does not call it; going from `#reimport` to `#get-scripts` inside the page scrolls again.
  - Change the pinned hrefs deliberately: `NewProjectFlow.test.tsx` line 58 `'/p/s/settings#game'` becomes `'/p/s/settings/game'`; `PatchPage.test.tsx` line 72 `'/p/s/settings#reimport'` becomes `'/p/s/settings/game#reimport'` and line 81 `'/p/s/settings#game'` becomes `'/p/s/settings/game'`; `CharacterCard.test.tsx` lines 39 and 65 `'/p/s/settings'` become `'/p/s/settings/characters'`.
- [ ] **Step 2: Run them to verify they fail.** Run: `cd frontend && npx vitest run src/pages src/components/projects src/components/lines/CharacterCard.test.tsx` Expected: FAIL.
- [ ] **Step 3: Implement.** In `GamePage`, `useLocation().hash` and an effect `[ready, hash]` that calls `document.getElementById(hash.slice(1))?.scrollIntoView()` when `ready` (data loaded) and `hash` is not empty. Change the three links.
- [ ] **Step 4: Update `e2e/smoke.spec.ts`.** After `getByRole('link', { name: 'Settings', exact: true }).click()` expect `toHaveURL(/\/p\/smoke\/settings\/game$/)`, click the link `Pipeline and runners` before choosing the draft runner, and replace `getByRole('link', { name: 'Run' })` with `getByRole('link', { name: 'Run', exact: true })` (the name "Run" is also a substring of "Pipeline and runners", and of the run card's link).
- [ ] **Step 5: Run everything.** Run: `cd frontend && npm test && npm run lint && npm run build && npm run e2e` Expected: PASS.
- [ ] **Step 6: Commit.**

```bash
git add frontend
git commit -m "feat: Settings hash links scroll to their part, in-app links use the new routes"
```

---

### Task 4: Unsaved edits ask before they are lost

**Files:**
- Create: `frontend/src/components/settings/useDirty.ts`, `useDirty.test.ts`, `UnsavedPrompt.tsx`, `UnsavedPrompt.test.tsx`
- Modify: `frontend/src/components/common/buttons.ts`, `frontend/src/pages/SettingsPage.tsx`, `frontend/src/pages/settings/GamePage.tsx`, `TextBoxPage.tsx`, `StyleGuidePage.tsx`, `GlossaryPage.tsx`, `AccessPage.tsx`, `frontend/src/components/settings/GlossaryEditor.tsx`, `HostAccess.tsx`, `frontend/e2e/smoke.spec.ts`
- Test: `frontend/src/pages/SettingsPage.test.tsx`, `frontend/src/components/settings/GlossaryEditor.test.tsx`, `HostAccess.test.tsx`

**Interfaces:**
- Consumes: `renderWithDataRouter`, `useSettings().setDirty` and `setCount` (Task 2).
- Produces `useDirty.ts`: `export function useReportDirty(dirty: boolean, onDirtyChange?: (dirty: boolean) => void): void` (calls `onDirtyChange(dirty)` on mount and whenever `dirty` changes, and `onDirtyChange(false)` on unmount); `export function useBaseline<T>(draft: T): { dirty: boolean; markSaved: (saved: T) => void }` (the baseline starts as the first `draft`; `dirty` is `JSON.stringify` of the draft differing from the baseline; `markSaved` replaces the baseline).
- Produces `UnsavedPrompt.tsx`: `export function UnsavedPrompt(props: { onStay: () => void; onDiscard: () => void }): JSX.Element`: a fixed full-window scrim (`bg-paper/70`) holding a `Card` with `role="alertdialog"`, `aria-modal="true"`, `aria-labelledby` its heading `Discard unsaved changes?`, the text `Your edits on this page have not been saved.`, a `Stay` button (`secondaryButton`, `autoFocus`) and a `Discard` button (`dangerButton`); Escape calls `onStay`.
- Produces `buttons.ts`: `export const dangerButton` = the shared button class with `border-crimson bg-surface text-crimson hover:bg-crimson-tint` (if an earlier part already added one, reuse it).
- Produces: `GlossaryEditor` and `HostAccess` get optional `onDirtyChange?: (dirty: boolean) => void`; `GlossaryEditor` also `onCountChange?: (count: number) => void`, called with the number of saved terms once loaded and whenever it changes.
- Produces in the layout: `blocker = useBlocker(({ currentLocation, nextLocation }) => dirty && currentLocation.pathname !== nextLocation.pathname)` (a hash or query change inside a section is never held), `<UnsavedPrompt onStay={blocker.reset} onDiscard={blocker.proceed} />` while `blocker.state === 'blocked'`, and a `beforeunload` listener that calls `preventDefault()` and sets `returnValue = ''` while `dirty`.

- [ ] **Step 1: Write the failing tests.**
  - `useDirty.test.ts` (`renderHook`): `useReportDirty` reports `false` then `true` when `dirty` flips, and `false` on unmount; it does not call a missing callback. `useBaseline`: not dirty at first; dirty after the draft changes; not dirty again when the draft returns to the baseline; not dirty after `markSaved(draft)`; still dirty when `markSaved` got an older snapshot than the current draft.
  - `UnsavedPrompt.test.tsx`: the dialog is named `Discard unsaved changes?` and shows the text; `Stay` has focus; clicking Stay and Discard calls the matching handler once; Escape calls `onStay` and not `onDiscard`.
  - `SettingsPage.test.tsx`, `describe('unsaved edits')`, host mode, a `test.each` over (route, edit, save control, link to leave by): `game` types `D:/x` in `Extracted scripts folder`, `Save game` (`updateGame` resolves a project), leave by `Style guide`; `text-box` clears `Characters per line` and types `48`, `Save text box`, `Style guide`; `text-box` types a space in `Parser settings`, `Save parser`, `Style guide`; `style-guide` types `x` in `Style guide`, `Save style guide`, `Game and scripts`; `glossary` types in `Term 1 English` (one term stubbed), `Save term 1`, `Style guide`; `access` types in `Port`, `Save host settings`, `Style guide`. For each: clean, clicking the link goes straight there (no dialog); dirty, clicking it shows the dialog and the route is unchanged; `Stay` closes it and the typed text is still there; `Discard` goes to the section and, coming back, the saved value is shown, not the draft; after a successful save (`markSaved`) the same click goes straight there.
  - Also: `two edited parts of one page both count` (Text box and Parser both edited, Save text box succeeds: leaving still asks; after Save parser too it does not). `a save the server refuses keeps the prompt` (Review Focus 3): `updateProject` rejects; the error shows and leaving still asks. `back asks too`: entries `['/p/s/needs-you', '/p/s/settings/text-box']` with index 1, edit, `router.navigate(-1)` shows the dialog. `a main-nav link asks too`: `router.navigate('/p/s/run')` while dirty shows it. `a hash change inside the section is not held`: `router.navigate('#reimport')` on `game` while dirty shows no dialog. `closing the tab warns only while dirty`: `window.dispatchEvent(new Event('beforeunload', { cancelable: true }))` has `defaultPrevented` true when dirty, false when clean. `leaving a clean page does not warn`.
  - `GlossaryEditor.test.tsx`: `onDirtyChange` is `false` after load, `true` after typing in a term, `false` after typing the old value back, `false` after a save, `true` after `Add term` with text typed in the new row and `false` for an empty new row; `onCountChange` gets the loaded count, then +1 after a created term and -1 after a delete.
  - `HostAccess.test.tsx`: `onDirtyChange` follows the six fields against what was last saved; the field grid has the classes `grid-cols-1` and `@min-[560px]:grid-cols-2` and its wrapper has `@container`.
- [ ] **Step 2: Run them to verify they fail.** Run: `cd frontend && npx vitest run src/components/settings src/pages` Expected: FAIL.
- [ ] **Step 3: Implement.** The layout holds `const [dirty, setDirty] = useState(false)` and puts `setDirty` in the context. Each page reports one boolean with `useReportDirty(dirty, useSettings().setDirty)`. `TextBoxSection` and `ParserSection` share a page, so each takes an `onDirtyChange` prop, `TextBoxPage` keeps the two flags and reports their OR (one flag from two sections would clear while the other is still edited). `TextBoxSection` uses `useBaseline({ chars, lines })` and `markSaved({ chars, lines })` with the values it sent; `ParserSection` uses `useBaseline(text)` and marks the normalised text it puts back after a save; `StyleGuideSection` `useBaseline(text)`; `GameSection` `useBaseline({ gamePath, extracted, exe })` marking the values as typed. `GlossaryEditor`: dirty is some row whose body differs from its saved fields, or a new row whose body differs from the empty one; it calls `onCountChange` from an effect on the saved count once loaded. `HostAccess`: `useBaseline` of the six strings, marked from the server's answer. `GlossaryPage` passes `setDirty` and a memoised `(n) => setCount('glossary', n)`. In `HostAccess` wrap the field grid in `@container` and use `grid-cols-1 @min-[560px]:grid-cols-2`, with `@min-[560px]:col-span-2` on the full-width fields. In `GlossaryEditor` and `HostAccess` replace the local `input` constant by `input` (or `control` where the field sets its own width) and the labels' class by `fieldLabel`, from `fieldStyles`.
- [ ] **Step 4: Extend the smoke test** after the draft runner is chosen: open `Text box and parser`, `fill` `Characters per line` with `123`, click `Style guide`, expect `getByRole('alertdialog', { name: 'Discard unsaved changes?' })` visible, click `Stay`, expect the field to have value `123`, click `Style guide` again, click `Discard`, expect `toHaveURL(/settings\/style-guide$/)`. (A real browser history is what the memory router in jsdom cannot show.)
- [ ] **Step 5: Run everything.** Run: `cd frontend && npm test && npm run lint && npm run build && npm run e2e` Expected: PASS.
- [ ] **Step 6: Commit.**

```bash
git add frontend
git commit -m "feat: Settings asks before unsaved edits are lost"
```

---

### Task 5: Pipeline and runners as cards

**Files:**
- Modify: `frontend/src/components/settings/RunnerEditor.tsx`, `PipelineStages.tsx`, `frontend/src/pages/settings/PipelinePage.tsx`
- Test: `frontend/src/components/settings/RunnerEditor.test.tsx`, `PipelineStages.test.tsx`, `frontend/src/pages/SettingsPage.test.tsx`

**Interfaces:**
- Consumes: `Card`, `Pill` (`tone="indigo"`), `PartCard`, `useReportDirty`, `useBaseline`, `dangerButton`, `fieldStyles`.
- Produces: `RunnerEditor(props: { runners: RunnerView[]; onSaved: (runners: RunnerView[]) => void; usedByDraft?: string; onDirtyChange?: (dirty: boolean) => void })`; `PipelineStages(props: { slug: string; stageRunners: Record<string, string>; runners: RunnerView[]; onChanged?: (stageRunners: Record<string, string>) => void })`, where `onChanged` is called with the saved map after a runner choice is saved, and not after a failed one.

- [ ] **Step 1: Write the failing tests.** Every existing `RunnerEditor` test stays unchanged (they query by `Runner n ...` labels, which stay). New:
  - `RunnerEditor.test.tsx`: each runner is a region named `Runner 1`, `Runner 2` holding its fields; an API runner shows the visible labels `Name`, `Kind`, `Model`, `Parallel`, `Timeout (s)`, `Endpoint` and `JSON mode`; an agy runner shows the first five and not `Endpoint` or `JSON mode`; the heading `Runners` (level 3) and the `Add runner` button are in the same header row, and `Save runners`, the saved status and the sentence `Changing a runner's endpoint or kind, or removing it, deletes its stored key.` are below the cards; `Remove runner 1` has the danger style (class `text-crimson`); no runners shows `No runners yet.`; `usedByDraft="local"` puts the pill `Used by Draft` in the region of the saved runner named `local` and in no other, and a new unsaved row typed with the name `local` gets none; `onDirtyChange` is `false` at first, `true` after an edit, an added row or a removed row, `false` after typing the old value back, `false` after a successful save (`putRunners` mocked).
  - `PipelineStages.test.tsx`: `onChanged` is called with `{ draft: 'local' }` after the save succeeds and not after a rejection; the sentence `Lines that come through clean...` is no longer inside the component (the page help holds it).
  - `SettingsPage.test.tsx` at `pipeline`: with `stage_runners: { draft: 'local' }` the `local` card has `Used by Draft`; choosing another runner in `Draft runner` moves the pill to that runner's card; a failed save leaves it where it was.
- [ ] **Step 2: Run them to verify they fail.** Run: `cd frontend && npx vitest run src/components/settings/RunnerEditor.test.tsx src/components/settings/PipelineStages.test.tsx src/pages/SettingsPage.test.tsx` Expected: the new tests FAIL, the old ones pass.
- [ ] **Step 3: Implement.** `RunnerEditor`: replace the table by a header row (`h3 Runners`, `Add runner` as `secondaryButton`) and one `Card as="section" aria-label={`Runner ${n}`}` per row (`p-4`). Fields are `flex flex-wrap items-start gap-3`: Name (`w-44`), Kind (`w-24`), Model (`min-w-48 flex-1`, with its agy hint), Parallel (`w-20`), Timeout (s) (`w-24`), `Remove` (`dangerButton`, `aria-label` kept); an API row has a second line with Endpoint (`min-w-64 flex-1`) and a `JSON mode` checkbox; the key field or the save-first note stays under it; the `Used by Draft` pill (`Pill tone="indigo"`) shows where `row.saved?.name === usedByDraft`. Each control sits in a `<label>` whose visible text is the field name (`fieldLabel`) and keeps its current `aria-label`. All state, validation, `toConfigs`, `withKind`, `KeyField` and messages stay exactly as they are. Dirty: `useBaseline` of the rows as typed (every `Row` field except `id` and `saved`, numbers still text), `markSaved` with the same snapshot of the rows built from the saved views after a save; a typed but unset API key does not count (the key is write-only). Replace the local `input` by `fieldStyles`. `PipelineStages`: no heading and no sentence (the page has them), call `onChanged` after a successful save. `PipelinePage`: keep the draft runner name in state, from `project.stage_runners.draft`, updated by `onChanged`, and pass it as `usedByDraft`; `PartCard title="Pipeline"` around `PipelineStages`; pass `useSettings().setDirty` as `onDirtyChange`. Flex-wrap is used here instead of a container query because the runner fields wrap by themselves (the spec names the 560px rule for the Characters editor and for two-column areas).
- [ ] **Step 4: Run them to verify they pass, then everything.** Run: `cd frontend && npm test && npm run lint && npm run build` Expected: PASS.
- [ ] **Step 5: Commit.**

```bash
git add frontend/src
git commit -m "feat: runners as cards with a Used by Draft pill"
```

---

### Task 6: The character editor

**Files:**
- Create: `frontend/src/components/settings/characters/characterDraft.ts`, `characterDraft.test.ts`, `AliasChips.tsx`, `CharacterEditor.tsx`, `CharacterEditor.test.tsx`, `CharacterList.tsx`, `CharacterList.test.tsx`

**Interfaces:**
- Consumes: `Card`, `ScrollRegion`, `primaryButton`, `dangerButton`, `fieldStyles`, `useReportDirty`, `detailMessage` (from `components/common/errors`), `createCharacter`, `updateCharacter`, `deleteCharacter` (from `services/api`), `CharacterBody` and `CharacterOut` from `types.ts`.
- Produces `characterDraft.ts` (pure):
  - `export interface Draft { name_jp: string; family_en: string; given_en: string; speaker_en: string; aliases: string[]; aliasInput: string; gender: string; notes: string; personality_prompt: string }`
  - `export const GENDERS: readonly string[]` = `['male', 'female', 'non-binary', 'ambiguous', 'both', 'none']` (the words `backend/app/vndb.py` `GENDERS` writes)
  - `export function draftOf(character: CharacterOut | null): Draft` (`null` is the empty draft; `aliasInput` is `''`)
  - `export function mergeDraft(base: Draft, edits: Partial<Draft>): Draft`
  - `export function isDirty(base: Draft, edits: Partial<Draft>): boolean` (true when some edited field differs from `base`; aliases compare by content)
  - `export function addAlias(aliases: string[], text: string): string[]` (trims; ignores empty text and a name already there)
  - `export function toBody(draft: Draft): CharacterBody` (all eight fields as typed; `aliases` are `addAlias(aliases, aliasInput)`)
  - `export function groupCharacters(characters: CharacterOut[], query: string): { inGame: CharacterOut[]; noLines: CharacterOut[] }` (a character matches when the trimmed, lower-cased query is a substring of its `name_jp`, `name_en`, `family_en`, `given_en`, `speaker_en` or any alias; both groups sort by `lines` descending, then `id`; `inGame` has `lines > 0`)
  - `export function lineCount(n: number): string` (`0` gives `0`, `1` gives `1 line`, else `n lines`)
- Produces `CharacterEditor.tsx`: `export function CharacterEditor(props: { slug: string; character: CharacterOut | null; unsavedBar: { onDiscard: () => void } | null; onSaved: (saved: CharacterOut, created: boolean) => void; onDeleted: (id: number) => void; onDirtyChange: (dirty: boolean) => void }): JSX.Element`. The parent gives it a `key` that changes whenever another character (or a new one) is shown, so the edits of one character never reach another; saving a new character does not change it, so `Saved` stays on screen while `character` turns from `null` into the saved character. State is the edits only (`Partial<Draft>`); what is shown is `mergeDraft(draftOf(character), edits)`, so a new `character` prop (after a reload) updates every field the person has not touched.
- Produces `CharacterList.tsx`: `export function CharacterList(props: { characters: CharacterOut[]; selectedId: number | null; query: string; onQuery: (query: string) => void; onSelect: (id: number) => void; onNew: () => void }): JSX.Element`.

- [ ] **Step 1: Write the failing tests.**
  - `characterDraft.test.ts`: `draftOf(null)` is all empty; `draftOf` joins nothing (aliases stay an array); `isDirty` is false for `{}`, true for a changed field, false when an edit equals the base (typed and typed back), true for an `aliasInput` of text, false for blank spaces only, and compares aliases by content; `mergeDraft` lets edits win; `addAlias` trims, ignores `''` and `'  '`, and ignores a duplicate (and keeps the first of two that differ only by case); `toBody` has the eight keys and no `aliasInput`, with a pending `aliasInput` of `' ねむ '` added as `ねむ`; `groupCharacters` splits on `lines > 0`, sorts by lines then id, filters by name, English name, a part, speaker name and alias, ignores case, and returns two empty lists for no match; `lineCount(0)`, `(1)`, `(404)`.
  - `CharacterList.test.tsx`: shows the groups `In this game` and `No lines in this game` only when they have rows; each row (a button) shows the English name, the Japanese name under it and `404 lines` (`1 line`, `0`); a character without an English name shows its Japanese name once; the selected row has `aria-current="true"`; `n characters` follows the filter (`1 character`); `Most lines first` is shown; typing in `Find a character` calls `onQuery`; a query with no match shows `No characters match.`; no characters at all shows `No characters yet.`; `New character` calls `onNew`; clicking a row calls `onSelect` with its id; the rows sit in a region named `Characters`.
  - `CharacterEditor.test.tsx` (fixtures like the old `suginami` and `nemu`; `updateCharacter`, `createCharacter`, `deleteCharacter` spied):
    - shows the Japanese name as the heading and the subtitle `Sugi Nami, 12 lines, VNDB c1` (no VNDB part when `vndb_char_id` is null); with an empty `name_en` the subtitle starts `No English name yet`; a new character (`character={null}`) shows `New character`, `Not saved yet`, and no `Delete`.
    - the fields are labelled `Japanese name`, `Speaker name`, `Family name`, `Given name`, `Gender`, `Aliases`, `Notes`, `Speaking style` and hold the character's values; the hints are exactly `Shown in the game's name box. Empty uses the given name.` (under Speaker name) and `Family and given name make the full English name, family first, that the prompt uses.` (under Given name).
    - `Named automatically` shows under Japanese name only when `character.auto_named`, follows the prop and not the typed text, and is gone after a save whose answer has `auto_named: false` and the parent passing that character back.
    - saving sends all eight fields and no `name_en`: `updateCharacter('s', 1, { name_jp, family_en, given_en, speaker_en, aliases, gender, notes, personality_prompt })`; then `Saved` shows (`role="status"`) and `onSaved` is called with the answer and `false`; after the test re-renders with the answer as `character` (as the page does) the fields show what the server kept (trimmed) and the edits are gone.
    - aliases: typing `ねむちゃん,` adds a chip and empties the box; Enter adds; a pasted `a,b,c` makes chips `a` and `b` and leaves `c` in the box; a duplicate adds nothing; the chip's `Remove alias X` button removes it. Review Focus 1: type `ねむ先輩` and click `Save` without Enter: the body has `ねむ先輩` in `aliases`.
    - Review Focus 5: a character with `gender: 'futanari'` shows the select on `futanari` (an extra option after the six words and `Not set`), and saving sends `gender: 'futanari'` unchanged; choosing `female` sends `female`; `Not set` sends `''`.
    - a new character saves with `createCharacter('s', body)` and `onSaved(saved, true)`.
    - a refused save (`ApiError(409, { detail: '"杉並" is already held by ねむ' })`) shows that text in an alert and keeps what was typed; a 422 validation list shows its message; `onSaved` is not called.
    - `Delete` calls `deleteCharacter('s', 1)` then `onDeleted(1)`; a refusal (`404 character not found`) shows an alert and keeps the editor; both buttons are disabled while a request is running.
    - `onDirtyChange`: `false` first, `true` after typing, `false` after typing the original back, `false` after a save, and `false` when the editor unmounts while dirty.
    - Review Focus 2: `rerender` with a new `character` (given name changed on the server) while no field was touched shows the new given name; with the given name touched, the typed value stays and the others follow the server.
    - `unsavedBar` shows `Unsaved changes. Save or discard.` with a `Discard` button that calls `onDiscard`; `null` shows no bar.
    - the field grid has the classes `grid-cols-1` and `@min-[560px]:grid-cols-2`, `Notes` and `Speaking style` span both columns, and the card has `@container`.
- [ ] **Step 2: Run them to verify they fail.** Run: `cd frontend && npx vitest run src/components/settings/characters` Expected: FAIL (modules not found).
- [ ] **Step 3: Implement the pure module first, then the components.** `CharacterEditor` is `Card as="section" aria-label="Character editor"` with `@container flex min-h-0 flex-col overflow-hidden`: a fixed header (`h2` with the Japanese name or `New character`, `text-base font-semibold`; the muted subtitle; `Delete` as `dangerButton` for a saved character; `Save` as `primaryButton`), the bar when `unsavedBar` is set (`role="status"`, muted, `border-b border-rule bg-paper px-5 py-2`), then the fields in a `ScrollRegion label="Character fields"`. Labels use `useId`. Gender is a `<select>` with `Not set` (value `''`), the six `GENDERS`, and the stored value as one more option when it is none of them. `AliasChips({ aliases, input, onAliases, onInput })`: chips (`rounded-full bg-paper`) with a `X` button each (`aria-label` `Remove alias ${name}`), then a borderless text input labelled `Aliases`; typing a comma commits the text before it (and every complete piece of a paste), Enter commits and does not submit. `CharacterEditor` reports dirty with `useReportDirty(isDirty(base, edits), onDirtyChange)`, saves with `toBody(mergeDraft(base, edits))`, and after a successful save clears the edits. `CharacterList` is `Card` with a top block (the `New character` `secondaryButton` with a `Plus` icon, the `Find a character` search input, a line with `n characters` and `Most lines first`) and the groups in a `ScrollRegion label="Characters"`; group names are `h3` (`text-meta font-semibold text-muted`); a row is a `<button type="button">` of full width with the selected tint and a 3px `border-l-indigo-solid` bar like the mock's `.cr.on`.
- [ ] **Step 4: Run them to verify they pass, then everything.** Run: `cd frontend && npm test && npm run lint && npm run build` Expected: PASS. (The old `CharactersSection` is still the page's table; Task 7 swaps it.)
- [ ] **Step 5: Commit.**

```bash
git add frontend/src/components/settings/characters
git commit -m "feat: character editor and list components with a pure draft module"
```

---

### Task 7: The Characters page: list, editor, VNDB card

**Files:**
- Modify: `frontend/src/components/settings/CharactersSection.tsx` (rewritten), `VndbPanel.tsx`, `frontend/src/pages/settings/CharactersPage.tsx`, `frontend/e2e/smoke.spec.ts`
- Test: `frontend/src/components/settings/CharactersSection.test.tsx` (rewritten), `VndbPanel.test.tsx`

**Interfaces:**
- Consumes: `CharacterEditor`, `CharacterList`, `groupCharacters` (Task 6), `useReportDirty` (Task 4), `useSettings` (Task 2).
- Produces: `CharactersSection(props: { slug: string; vndbId: string | null; onCountChange?: (count: number) => void; onDirtyChange?: (dirty: boolean) => void }): JSX.Element` (same first two props as today). It no longer renders or loads the speakers; `getSpeakers` is not called. `CharactersPage` passes `vndbId` from the project, `setDirty` and a memoised `(n) => setCount('characters', n)`. `VndbPanel` keeps its props; it is now a `Card` row.

- [ ] **Step 1: Write the failing tests.**
  - `VndbPanel.test.tsx`: every existing test stays unchanged (the search box keeps `aria-label="Title or v<id>"`). New: a linked project shows the label `VNDB id` before the link; an unlinked one shows `VNDB id` with `Not linked` and still no link and no import button; the search box has the placeholder `Find another novel, title or v id`.
  - `CharactersSection.test.tsx`, rewritten (fixtures `suginami` with 12 lines and `nemu` with 3; `renderSection(characters)` stubs `getCharacters` only). Deliberate changes: the old row-per-character tests (table headers, `colspan`, per-row Save and Delete labels, the closing sentence under the table) are replaced by the tests below; the VNDB-row tests stay, with `getSpeakers` no longer stubbed; the speaker tests moved to `SpeakersPage.test.tsx` in Task 2.
    - loads and selects the character with the most lines; the list shows both; the editor shows its fields.
    - clicking the other row with no edits switches the editor to it.
    - with edits, clicking the other row keeps the first editor and its text, shows `Unsaved changes. Save or discard.`, and does not call `getCharacters` again; `Discard` shows the other character and drops the edits; `Save` (`updateCharacter` resolves) saves and then shows the other character; a refused save keeps the editor, the edits, the bar and the alert.
    - `New character` opens an empty editor; saving it (`createCharacter` resolves) adds the character to the list, in `In this game` or `No lines in this game` by its `lines`, selects it, and keeps `Saved` on screen; a second Save calls `updateCharacter` with the new id and `createCharacter` was called once; with edits in another character the click shows the bar and `Discard` then opens the empty editor.
    - `Delete` removes the character, selects the first one left, and calls `onCountChange` with the new count; deleting the last one shows `No characters yet. Add one with New character, or import them from VNDB.` and no editor fields.
    - search filters the list and keeps the editor on the selected character, even when the selected one is filtered out.
    - `Named automatically` follows the saved character; a saved edit that makes the server answer `auto_named: false` clears it.
    - `onCountChange` gets the count after load, after a create and after a delete; `onDirtyChange` follows the editor (true while a character has unsaved edits, false after save, discard and delete).
    - the VNDB row: shows the novel link and `Import characters` (no character from VNDB yet) or `Update from VNDB` (some character has a `vndb_char_id`); an import reloads the characters (`getCharacters` twice), keeps the selected character, and shows the sentence `Added 1, updated 0...`; Review Focus 2: with the selected character untouched, the reload shows its new server values in the editor; with a field edited, the edit stays; a failed import leaves list, editor and link as they were; a failed load shows the alert `Could not load the characters.`.
- [ ] **Step 2: Run them to verify they fail.** Run: `cd frontend && npx vitest run src/components/settings/CharactersSection.test.tsx src/components/settings/VndbPanel.test.tsx src/pages` Expected: FAIL.
- [ ] **Step 3: Implement `CharactersSection`.** State: `characters`, `selected: number | 'new' | null`, `pending: number | 'new' | null`, `editorKey: number` (the editor's `key`), `dirty`, `query`, `version` (bumped by an import to read the characters again), `linked` (the VNDB id; the project is not read again after an import). `show(next)` sets `selected` and bumps `editorKey`, which drops the editor's edits. After a load, `selected` stays if it is still there (or is `'new'`), else `show`s the first of `groupCharacters(characters, '')` (`inGame` before `noLines`), else `null`. Asking for another character (`select(next)`): the same as `selected` clears `pending`; with `dirty` it sets `pending`; else it `show`s it. The editor gets `key={editorKey}` and `unsavedBar={pending === null ? null : { onDiscard }}`, where `onDiscard` `show`s `pending` and clears it. `onSaved(saved, created)` adds or replaces the character and clears `pending`; with a `pending` it `show`s it; without one it only sets `selected` to `saved.id` (no new key, so `Saved` stays and the next Save updates the character). `onDeleted(id)` removes it, `show`s the first left (or `null`), clears `pending`. Layout: `flex min-h-0 flex-1 flex-col gap-3.5`, `VndbPanel`, the load alert, then `grid min-h-0 flex-1 grid-cols-[340px_minmax(0,1fr)] gap-3.5` with `CharacterList` and the editor (or a `Card` with the empty sentence). `useReportDirty(dirty, onDirtyChange)`, and an effect calling `onCountChange(characters.length)` once loaded. `VndbPanel`: wrap in `Card className="px-4 py-3"`; first row `flex flex-wrap items-center gap-3`: the muted label `VNDB id`, the link (or `Not linked`), the import button, a spacer, then the search form with `placeholder`; hits, the summary and the alert below in the same card; `input` from `fieldStyles`. Delete `SpeakersList` from the section and its imports.
- [ ] **Step 4: Add the real-browser check to `e2e/smoke.spec.ts`** after the guard steps of Task 4: `await page.setViewportSize({ width: 1100, height: 800 })`, open the link matching `/^Characters/`, click `New character`, read `getByLabel('Japanese name').boundingBox()` and `getByLabel('Speaker name').boundingBox()` and expect the second `y` greater than the first (stacked below 560px of editor width); then `setViewportSize({ width: 1700, height: 800 })` and expect the two `y` equal and the second `x` greater (two columns); then `setViewportSize({ width: 1280, height: 720 })` again, Playwright's default, so the later steps (the Run page and Logs scroll checks) run at the size they were written for. Nothing is edited, so the later `Run` click is not held by the prompt.
- [ ] **Step 5: Run everything.** Run: `cd frontend && npm test && npm run lint && npm run build && npm run e2e` Expected: PASS.
- [ ] **Step 6: Commit.**

```bash
git add frontend
git commit -m "feat: Characters as a list and one editor, VNDB as a card"
```

---

### Task 8: Whole-part checks and docs

**Files:**
- Modify: `docs/superpowers/specs/2026-10-25-ui-redesign-design.md`, `docs/superpowers/plans/2026-10-23-master-plan.md`, `AGENTS.md`

- [ ] **Step 1: Run every suite.** Run: `cd frontend && npm test && npm run lint && npm run build && npm run e2e`, then `cd ../backend && .venv/bin/python -m pytest` Expected: all PASS. Note the new frontend test count (the backend count must not have changed). No owner field check is part of U1c: the layout (separate scrolls, 560px stacking in both themes) is checked by class tests and the two real-browser steps only, and the owner checks it with the rest of U1 after U1e.
- [ ] **Step 2: Update the docs.**
  - Spec: in section 5, add `(built, <date>)` to the U1c row's "What" cell. Do not touch the Status line: only U1e2 changes it.
  - Master plan: under the U1 entry, mark U1c done with the date and one line of what was built (eight routed sections, the data router and the unsaved-edits prompt, Characters list and editor, runner cards), in the style of the M2b entry, with the plan path `plans/2026-10-25-ui-redesign-u1c-settings.md`.
  - `AGENTS.md`: add U1c to the Done line; set Next to **U1d1** (Needs you, plan `docs/superpowers/plans/2026-10-25-ui-redesign-u1d1-needs-you.md`), then U1d2, U1e1, U1e2, then M2c; refresh the backend and frontend test counts with the numbers measured in Step 1 (do not invent numbers); in "Field-check access" change `Settings screen: /p/dc5/settings` to `/p/dc5/settings/game` and name the other sections (`text-box`, `pipeline`, `style-guide`, `characters`, `glossary`, `speakers`, `access`); under "Known limits" remove the line about the 8-column Characters table and add: a typed but unset runner API key does not count as unsaved; clicking Settings in the main nav while inside Settings goes back to `game`; the app runs on a data router (`createBrowserRouter`, one splat route) so `useBlocker` works; the Settings layout was not checked in a browser until the U1e field check.
- [ ] **Step 3: Commit.**

```bash
git add docs AGENTS.md
git commit -m "docs: U1c Settings built"
```

---

## Self-review

- **Spec coverage (2.7 and 2.1).** Sub-navigation, groups, counts, selected look: Task 2. Routes, redirect, hash links, in-app links: Tasks 2 and 3. One section per page with title and help: Task 2. Unsaved-edits prompt and tab warning: Task 4 (the Characters editor reports into it in Task 7). Characters card, list, editor, bar, New character, VNDB: Tasks 6 and 7. Pipeline and runner cards, Used by Draft, Save runners and the key warning: Task 5. Narrow windows: Task 4 (Host fields), Task 6 (editor fields), Task 7 (real-browser check); runner cards wrap by themselves. Section 6 Settings tests: sections and redirect (2), hash (3), unsaved prompt (4), runner cards (5), Characters grouping, sort, editor, bar, New character (6, 7).
- **Types and names** used across tasks: `SectionId`, `CountKey`, `SECTION_GROUPS`, `DEFAULT_SECTION`, `SettingsContext`, `useSettings`, `useSettingsData`, `SectionPage`, `PartCard`, `useReportDirty`, `useBaseline`, `UnsavedPrompt`, `dangerButton`, `Draft`, `draftOf`, `mergeDraft`, `isDirty`, `addAlias`, `toBody`, `groupCharacters`, `lineCount`, `CharacterEditor`, `CharacterList`, `settingsRoute`, `appRoutes`, `renderWithDataRouter`; `onDirtyChange` and `onCountChange` have the same shape everywhere.
- **Proportion.** Eight tasks; the spec's Settings part is about 25 lines and this plan restates only the values the implementer cannot guess.

## Calls this plan makes that the owner did not (the owner may overrule them)

- A data router (`createBrowserRouter`, one splat route) with `useBlocker` and an own dialog; `unstable_usePrompt` was rejected because it uses `window.confirm`.
- Each section reads its data when it mounts; the layout keeps only the nav counts, the dirty flag and the blocker.
- The prompt holds only a change of path; a hash or query change inside a section passes. Closing the tab warns with the browser's prompt while the mounted section is dirty.
- `/settings/<unknown>` redirects to `game`. "Edit in Settings" opens `characters` without preselecting the character. The Settings link in the main nav, clicked from inside Settings, goes back to `game`.
- Gender is a select of `Not set` and the six words VNDB writes, plus a stored value that is none of them; before it was free text.
- Aliases are chips; a typed alias that was not committed is saved with the character.
- The Characters editor keeps only the person's edits over the server's values, so a reload updates every field not touched. Switching with edits shows the bar, remembers the target, and moves there after Save or Discard; the bar has a Discard button.
- The first character (most lines) is selected on load; the "New character" button is at the top of the list; empty states read `No characters yet. Add one with New character, or import them from VNDB.`, `No characters match.`, `No runners yet.`, `Every speaker tag in the script has a character.`.
- Section titles and help texts are the ones in Task 2's table; the Given name hint and the `Not linked` label are new copy.
- Runner cards wrap their fields instead of using a container query; the 560px rule is applied to the Characters editor and the Host fields. The danger buttons use `border-crimson`, not a softer line.
- A typed but unset API key does not count as unsaved.
- `session.ts` keeps `history.state` when it strips the token, so the router can block a Back to that entry.
