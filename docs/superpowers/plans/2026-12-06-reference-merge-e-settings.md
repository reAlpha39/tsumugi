# Reference merge, Part E: Settings and redirects Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Settings keeps only configuration: the Glossary, Characters, Speaker names and Style guide sections leave Settings, their old links land on the matching Reference tab, and the code only those sections used is deleted.

**Architecture:** Frontend only, plus two server log messages. `SECTION_GROUPS` loses the Assistance group and Translation > Style guide; the four old routes become `<Navigate replace>` redirects to `/p/<slug>/reference?…` (the URL state Part B built); the Settings nav counts and their plumbing go; the pages and components nothing else imports are deleted. The e2e smoke and layout specs move off the removed pages.

**Tech Stack:** React, React Router 8 (`Navigate`), Vitest + Testing Library, Playwright; Python/pytest for the two messages.

**Spec:** `docs/superpowers/specs/2026-12-04-reference-merge-design.md` ("Settings after the merge", "In-app links to update", "Mockup limits"). Parts A to D are merged on local `main` (`acf45b42`, `e1b85c5e`, `64e92093`, `89088ad8`).

## Global Constraints

- Settings groups after the merge, verbatim: **Project:** Game and raw scripts, Text box and parser. **Translation:** Pipeline and runners, Prompts. **App:** Assistant, Base style guide, Host and access.
- "The Assistance group and Translation > Style guide are gone, with their nav counts."
- Old links, verbatim: `/settings/glossary` on Glossary; `/settings/characters` on Characters; `/settings/speakers` on Characters with the Unnamed filter; `/settings/style-guide` on Style guide.
- Reference URL state (from `components/reference/referenceUrl.ts`): `tab=glossary` and `filter=all` are left out of the URL; tabs are `glossary`, `characters`, `style-guide`, `audit`; the Characters Unnamed filter is `filter=unnamed`.
- "The product's Settings has neither" an explanation paragraph nor a list of moved links (no "moved to Reference" note anywhere).
- UI rules (AGENTS.md): no gradients, shadows, emoji or all-caps; no explainer lines.
- The backend routes do not move (`tests/assistant/test_rights.py` stays green); only the two user-facing messages change.
- Commits: `<type>: <description>`, no Co-Authored-By trailer; stage files by path, never `git add -A`.

## Review Focus

1. Pressing Back after a redirect must not bounce the owner back through the old Settings URL (redirect is `replace`). Test in Task 2.
2. An old Settings link for one project must land on that project's Reference, not another's (slug carried). Test in Task 2.
3. The Settings `*` catch-all (which sends unknown sections to Game) must not swallow the four old paths. Test in Task 2 covers all four.
4. On a phone the Settings section `<select>` must list only the remaining seven sections, with no empty optgroup. Test in Task 2.
5. Reference still needs the code it borrows from the Settings folder (`GlossaryForms`, `characters/characterDraft`, `vndbSummary`, `fieldStyles`, `useDirty`); deleting by folder would break it. Task 3's build and full test run catch this; Task 3 lists exactly what to delete.

## Calls made in this plan

- Files Reference still imports from `components/settings/` stay where they are (no move): moving them is churn with no behaviour change.
- The smoke test's Glossary-table and Characters-form checks are dropped (their components are deleted; the Reference tabs have their own layout tests). Its unsaved-changes guard check moves from the Style guide link to the Prompts link. It gains one redirect check.
- The Settings glossary forms layout test is not kept as a Settings test; its forms-specific checks (when-note wraps, forms card does not overflow, judge reason and hint stay inside the card) move into the Reference Glossary editor test, which already opens the same `GlossaryForms`.
- Poll cost (Part B open item) is a field-check measurement, not a code change, unless the numbers below fail.

---

### Task 1: Server messages point at Reference

**Files:**
- Modify: `backend/app/translation/pipeline.py:2250-2252`
- Modify: `backend/app/translation/name_job.py:72-74`
- Test: `backend/tests/translation/test_name_job.py:256-257`, `backend/tests/translation/test_pipeline.py:703,778,792`

**Interfaces:** none.

- [ ] **Step 1: Update the tests to the new text.** Every `"... add them in Settings."` becomes `"... add them on Reference."` and `"... add it in Settings."` becomes `"... add it on Reference."` in the five assertions listed above.
- [ ] **Step 2: Run them to see them fail.** `cd backend && .venv/bin/python -m pytest tests/translation/test_name_job.py tests/translation/test_pipeline.py -k "speaker or nam" -q` — expected: the five assertions FAIL on the old text.
- [ ] **Step 3: Change the four message strings** in `pipeline.py` and `name_job.py` to the same text.
- [ ] **Step 4: Run again.** Same command, expected PASS. Then `grep -rn "in Settings\." backend/app backend/tests` prints nothing.
- [ ] **Step 5: Commit.** `git add backend/app/translation/pipeline.py backend/app/translation/name_job.py backend/tests/translation/test_name_job.py backend/tests/translation/test_pipeline.py && git commit -m "fix: unnamed-speaker messages point at Reference"`

### Task 2: Settings sections and redirects

**Files:**
- Create: `frontend/src/pages/settings/MovedToReference.tsx`
- Create: `frontend/src/pages/settings/settingsRoute.test.tsx`
- Modify: `frontend/src/components/settings/sections.ts`
- Modify: `frontend/src/pages/settings/settingsRoute.tsx`
- Modify: `frontend/src/components/settings/SettingsNav.test.tsx`
- Modify: `frontend/src/pages/SettingsPage.test.tsx` (delete the test `'counts come from the characters and the glossary'`: no section carries a count once the Assistance group goes)

**Interfaces:**
- Produces: `MovedToReference({ search }: { search: string }): JSX.Element` — renders `<Navigate replace to={`/p/${slug}/reference${search}`} />`, `slug` from `useParams`.
- Produces: `SectionId` without `'style-guide' | 'characters' | 'glossary' | 'speakers'`; `SECTION_GROUPS` with three groups. `CountKey`, `SectionItem.count` and the nav count rendering are removed in Task 3, not here (keep the type compiling: no remaining item sets `count`).

- [ ] **Step 1: Write the failing tests** in `settingsRoute.test.tsx`, rendering `settingsRoute` inside `<Routes><Route path="/p/:slug">…</Route><Route path="/p/:slug/reference" element={<Where />} /></Routes>` under a `createMemoryRouter` (data router, because `SettingsPage` uses `useBlocker`), where `Where` prints `useLocation().pathname + search`. Mock the API calls `SettingsPage` makes the same way `SettingsPage.test.tsx` does.

```tsx
test.each([
  ['glossary', '/p/dc5/reference'],
  ['characters', '/p/dc5/reference?tab=characters'],
  ['speakers', '/p/dc5/reference?tab=characters&filter=unnamed'],
  ['style-guide', '/p/dc5/reference?tab=style-guide'],
])('/settings/%s lands on %s', async (section, where) => {
  renderAt(`/p/dc5/settings/${section}`)
  expect(await screen.findByTestId('where')).toHaveTextContent(where)
})

test('the redirect replaces the old entry, so Back goes to the page before it', async () => {
  const router = renderAt(['/p/dc5/overview', '/p/dc5/settings/glossary'])
  await screen.findByTestId('where')
  expect(router.state.historyAction).toBe('REPLACE')
  await act(() => router.navigate(-1))
  expect(router.state.location.pathname).toBe('/p/dc5/overview')
})

test('another project keeps its own slug', async () => {
  renderAt('/p/other/settings/speakers')
  expect(await screen.findByTestId('where')).toHaveTextContent('/p/other/reference?tab=characters&filter=unnamed')
})
```

In `SettingsNav.test.tsx`, change the existing select test to assert the optgroups are exactly `['Project', 'Translation', 'App']` and the option labels exactly `['Game and raw scripts', 'Text box and parser', 'Pipeline and runners', 'Prompts', 'Assistant', 'Base style guide', 'Host and access']`; drop its count assertion (counts go in Task 3; pass `counts={{}}`).

- [ ] **Step 2: Run them to see them fail.** `cd frontend && npx vitest run src/pages/settings/settingsRoute.test.tsx src/components/settings/SettingsNav.test.tsx` — expected: redirects render the old Settings pages; the nav lists eleven sections.
- [ ] **Step 3: Implement.** Remove the Assistance group and the `style-guide` item from `SECTION_GROUPS` and their ids from `SectionId`. Add `MovedToReference.tsx`. In `settingsRoute.tsx` replace the four routes' elements with `<MovedToReference search="" />`, `"?tab=characters"`, `"?tab=characters&filter=unnamed"`, `"?tab=style-guide"`; drop the four page imports.
- [ ] **Step 4: Run again.** Same command, expected PASS. Then `npx vitest run src/pages src/components/settings` — all pass (the four removed pages' own tests render the components directly and still pass until Task 3 deletes them).
- [ ] **Step 5: Commit.** `git add` the six files, `git commit -m "feat: Settings keeps configuration; old Glossary, Characters, Speakers and Style guide links open Reference"`

### Task 3: Delete what only the old sections used

**Files:**
- Delete (with their `.test.tsx`/`.test.ts` where one exists): `frontend/src/pages/settings/GlossaryPage.tsx`, `CharactersPage.tsx`, `SpeakersPage.tsx`, `StyleGuidePage.tsx`; `frontend/src/components/settings/GlossaryEditor.tsx`, `CharactersSection.tsx`, `SpeakersList.tsx`, `VndbPanel.tsx`, `characters/CharacterList.tsx`, `characters/CharacterEditor.tsx`, `characters/AliasChips.tsx`.
- Keep: `GlossaryForms.tsx`, `characters/characterDraft.ts`, `vndbSummary.ts`, `fieldStyles.ts`, `useDirty.ts` (Reference imports them).
- Modify: `frontend/src/pages/SettingsPage.tsx`, `frontend/src/components/settings/SettingsNav.tsx`, `frontend/src/components/settings/settingsContext.ts`, `frontend/src/components/settings/sections.ts`, `frontend/src/pages/SettingsPage.test.tsx`, `frontend/src/pages/settings/TextBoxPage.test.tsx`

**Interfaces:**
- Produces: `SettingsNav({ slug }: { slug: string })`; `SettingsContext` = `ShellContext & { setDirty }` (no `setCount`); `SectionItem` = `{ id: SectionId; label: string }`; no `CountKey` export.

- [ ] **Step 1: Write the failing test** in `SettingsPage.test.tsx`: add `'Settings reads neither the characters nor the glossary'`: render `/p/x/settings/game` and assert the mocked `getCharacters` and `getGlossary` were not called, and that no nav link text ends in a digit.
- [ ] **Step 2: Run it to see it fail.** `cd frontend && npx vitest run src/pages/SettingsPage.test.tsx` — expected FAIL (the layout fetches both for counts).
- [ ] **Step 3: Implement.** Delete the files listed. In `SettingsPage.tsx` remove the counts state, the two fetches and `setCount`; `SettingsNav` loses `counts` and the count rendering in both the select and the links; `settingsContext.ts` loses `setCount`; `sections.ts` loses `CountKey` and `count`; `TextBoxPage.test.tsx` drops `setCount` from its outlet context.
- [ ] **Step 4: Verify.** `grep -rnE "GlossaryEditor|CharactersSection|SpeakersList|VndbPanel|CharacterList|CharacterEditor|AliasChips|setCount\(|CountKey" frontend/src` prints only `NeedsYouPage.tsx`'s own `setCounts`/`setCountReads` lines. Then `npx vitest run` (all pass, the known `NeedsYou` flake aside), `npm run build` (clean), `npm run lint` (only the three existing `GetScriptsPanel.tsx` warnings).
- [ ] **Step 5: Commit.** `git add` the modified files and `git rm` the deleted ones by path; `git commit -m "refactor: delete the Settings Glossary, Characters, Speakers and Style guide pages and the nav counts"`

### Task 4: e2e off the removed pages

**Files:**
- Modify: `frontend/e2e/smoke.spec.ts:16-60`
- Modify: `frontend/e2e/layout.spec.ts:82-89` (PAGES), `:354-414` (the Settings glossary forms test), and the Reference Glossary editor block around `:505-517`

**Interfaces:** none.

- [ ] **Step 1: smoke.** Replace lines 16-60 (from `goto('/p/smoke/settings/glossary')` through the 1700 px Characters boxes) with: `goto('/p/smoke/settings/glossary')`, expect URL `/\/p\/smoke\/reference$/` and `getByRole('tab', { name: /^Glossary/ })` with `aria-selected="true"`; then the existing Pipeline-runner and Text box steps; the guard check clicks `getByRole('link', { name: 'Prompts', exact: true })` instead of Style guide (Stay keeps `123`, then Discard and expect URL `/settings\/prompts$/`). Keep everything from the 1280 px Pipeline run onward unchanged.
- [ ] **Step 2: PAGES.** Add `{ path: '/p/layout/reference?tab=characters', name: 'reference characters' }`, `?tab=style-guide` (`reference style guide`) and `?tab=audit` (`reference audit`) after the `reference` entry. The four removed Settings sections drop out by themselves through `SECTION_GROUPS`. If the Characters empty state is not already swept by an existing test (look for a Characters test with no characters), add `name: 'reference characters empty'` the way that file seeds an empty project; otherwise note in the report which test covers it.
- [ ] **Step 3: forms checks.** Delete the test `'Settings glossary forms wrap long Japanese text and notes in both themes'`. In the Reference Glossary editor loop (after the forms region is visible, at both widths and themes), add from it: the when-note for the long-note form is a `TEXTAREA` with more than 2 lines and `scrollWidth - clientWidth <= 2`; the `Forms for <japanese>` region has `scrollWidth - clientWidth <= 2`; the judge reason and the `Hint: <long hint>` text end inside the region (`right <= region.right + 1`). Extend that test's mocks only as far as these elements need (the old test's `layout-forms.json` fixture already holds them).
- [ ] **Step 4: Run.** `cd frontend && npm run build && npx playwright test e2e/layout.spec.ts e2e/smoke.spec.ts` — expected: all pass except the known `log prose stays whole while paths wrap inside a narrow pane` failure. Report the pass count.
- [ ] **Step 5: Commit.** `git add frontend/e2e/smoke.spec.ts frontend/e2e/layout.spec.ts && git commit -m "test: e2e follows Glossary, Characters and Style guide to Reference"`

---

## Field check (after merge and deploy, with Parts A to D)

On the owner's Windows box, Light and Dark at 896 and 1440 px and on a phone:
- Settings shows three groups and seven sections, no counts; the phone select lists the same seven.
- Each old URL (`/p/dc5fl-test/settings/glossary`, `characters`, `speakers`, `style-guide`) lands on its Reference tab; `speakers` shows the Unnamed filter; Back returns to the page before.
- **Poll cost (Part B open item):** with a Reference run going on `dc5fl-test` (the 2 s poll fires only while a job runs; live dc5fl stays out of it), time five reads each of `GET /api/projects/dc5fl-test`, `GET /api/projects/dc5fl-test/reference/state` and `GET /api/projects/dc5fl-test/audit` from the browser. If any median is above 250 ms, open a follow-up to cache or narrow `reference_counts` in `project_out`; otherwise close the item.

## After merge (controller)

- AGENTS.md: the "Field-check access" Settings screen list drops `style-guide`, `characters`, `glossary` and `speakers`; set Part E's status and the field check above.
