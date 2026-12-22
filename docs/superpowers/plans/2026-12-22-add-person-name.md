# Add and Edit a Name in a Popup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add and edit a character's names, address forms and nicknames in one popup on Reference > Characters.

**Architecture:** The runner popup's mechanics move into a shared `FormDialog`. The Glossary form's fields move into a shared `EntryFields`. A new `PersonNameDialog` joins the two, and `CharacterNames` opens it for both add and edit in place of its inline editor.

**Tech Stack:** React, TypeScript, Tailwind, Vitest with Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-22-add-person-name-design.md`

## Global Constraints

- Frontend only: no server change, no new API route.
- `RunnerDialog.test.tsx` passes unedited.
- Copy, verbatim: `Add name`, `New name for <name_jp>`, `Edit <source_term>`, `Save`, `Cancel`, `Close`, `Discard changes?`, `Keep editing`, `Discard`, `Saved, but the name could not be linked to <name_jp>.`
- No captions or explainer lines in the UI; no gradients, shadows or emoji. Icons are Lucide.
- Create and update bodies never carry `character_id`; the link is its own call, made only when the reply's `owner_ids` lacks the character.
- Paths below are under `frontend/`. Run commands from `frontend/`; a fresh worktree needs `npm ci` first.
- Known: `NeedsYou.test.tsx` "a group that empties falls back to All" flakes, lint has three existing `set-state-in-effect` warnings in `GetScriptsPanel.tsx`, and the e2e "log prose stays whole" check may fail.

## Review Focus

- Escape pressed to cancel a kana conversion in Japanese must not close the popup or raise the question (Task 1).
- A re-read during a Reference run must not close the popup or reset the text (Task 3).
- A surname added on one character must stay shared with the others who hold it (Task 2).
- The row is saved but its link fails: the owner must not be left retrying into a 409 (Task 2).
- Unsaved text in a flexible row's New form must not be dropped by Save or Escape (Task 2).

---

### Task 1: Shared popup shell

**Files:**
- Create: `src/components/common/FormDialog.tsx`
- Create: `src/components/common/FormDialog.test.tsx`
- Modify: `src/components/settings/runners/RunnerDialog.tsx`

**Interfaces:**
- Produces:

```ts
export interface DialogQuestion {
  text: string
  confirmLabel: string
  onConfirm: () => void
  onDismiss: () => void
  /** Focused once the question is dismissed. */
  returnFocus: RefObject<HTMLElement | null>
}
export interface FormDialogProps {
  heading: ReactNode
  dirty: boolean
  busy: boolean
  saveLabel: string
  saveDisabled?: boolean
  onSave: () => void
  onClose: () => void
  onDirtyChange?: (dirty: boolean) => void
  /** Focused on open. */
  initialFocus: RefObject<HTMLElement | null>
  /** Left end of the footer, hidden while a question shows. */
  footerStart?: ReactNode
  question?: DialogQuestion | null
  children: ReactNode
}
export function FormDialog(props: FormDialogProps): JSX.Element
```

- [ ] **Step 1: Write the failing tests** in `FormDialog.test.tsx`. Use a harness with an `Open` button that mounts the dialog, one labelled input `Japanese` as `initialFocus`, and `dirty` set from the input's text. Tests and their assertions:

```tsx
test('focus starts in the first field and returns to the opener on close')
  // after Open: getByLabelText('Japanese') toHaveFocus(); after Close: the Open button toHaveFocus()
test('Tab wraps inside the dialog')
  // focus Save, user.tab(): Close toHaveFocus(); user.tab({ shift: true }): Save toHaveFocus()
test('Escape, Close, Cancel and the backdrop close at once when clean')
  // each: onClose toHaveBeenCalledTimes(1), no 'Discard changes?'
test('a dirty dialog asks first; Keep editing keeps the text, Discard closes')
  // Escape: 'Discard changes?' shown, 'Keep editing' focused, onClose not called
  // Keep editing: input keeps its text and has focus; Escape again then Discard: onClose called once
test('Escape during IME composition does nothing')
  fireEvent.keyDown(window, { key: 'Escape', isComposing: true })
  expect(onClose).not.toHaveBeenCalled()
  expect(screen.queryByText('Discard changes?')).toBeNull()
test('busy disables Close, Cancel and save, and Escape does nothing')
test('saveDisabled disables only the save button')
test('it reports dirty, and false on unmount')
  // onDirtyChange last called with true after typing, with false after unmount
test('the dialog is named by its heading')
  // getByRole('dialog', { name: 'Heading' })
```

- [ ] **Step 2: Run them.** `npx vitest run src/components/common/FormDialog.test.tsx`. Expected: FAIL, `FormDialog` cannot be resolved.
- [ ] **Step 3: Implement `FormDialog`** by moving the code out of `RunnerDialog.tsx`: `FOCUSABLE`, `ASK`, the focus effects, the dirty effects, `requestClose`, `discard`, the key listener and the shell markup with its classes unchanged. Differences from the original:
  - the heading id is `useId()`;
  - the discard question is the shell's own state and wins over `question`; raising it calls `question?.onDismiss()`;
  - Escape with `question` open calls `question.onDismiss()`;
  - when `question` goes away, focus goes to `question.returnFocus.current` (keep the last question in a ref);
  - Discard reports `onDirtyChange?.(false)` and then calls `onClose()`;
  - the save button keeps `data-save` and is `BusyButton` with `disabled={busy || saveDisabled}`.
- [ ] **Step 4: Move `RunnerDialog` onto it.** It keeps its draft, errors, `run`, `save`, `remove`, `clearKey`, and the effect that focuses the first `aria-invalid` field (give the fields a wrapper `div` with a ref for it). It passes `footerStart` = the Remove runner button and `question` = `{ text: "Remove <name>?<usedText>", confirmLabel: 'Remove', ... , returnFocus: removeRef }` while asking.
- [ ] **Step 5: Run.** `npx vitest run src/components/common/FormDialog.test.tsx src/components/settings`. Expected: PASS, with `git diff --stat` showing no change to `RunnerDialog.test.tsx`.
- [ ] **Step 6: Commit.** `git commit -m "refactor: share the runner popup's shell as FormDialog"`

### Task 2: The name popup

**Files:**
- Create: `src/components/reference/entryDraft.ts`, `src/components/reference/EntryFields.tsx`
- Create: `src/components/reference/savePersonName.ts`, `src/components/reference/PersonNameDialog.tsx`
- Create: `src/components/reference/PersonNameDialog.test.tsx`
- Modify: `src/components/reference/EntryEdit.tsx`
- Modify: `src/components/reference/EntryEdit.test.tsx` (import path of `exclusionsOf` only)

**Interfaces:**
- Consumes: `FormDialog` from Task 1.
- Produces:

```ts
// entryDraft.ts
export interface EntryDraft { source_term: string; target_term: string; category: GlossaryCategory; kind: GlossaryKind; notes: string; excluded: string }
export const draftOf: (entry: GlossaryOut | null) => EntryDraft
export const exclusionsOf: (text: string) => string[]
export const bodyOf: (draft: EntryDraft) => GlossaryBody // never holds character_id

// EntryFields.tsx
export interface EntryFieldsProps { draft: EntryDraft; onChange: (patch: Partial<EntryDraft>) => void; showCategory: boolean; firstRef?: Ref<HTMLInputElement> }

// savePersonName.ts: resolves to false when the row was saved but the link failed; rejects when the save was refused
export async function savePersonName(slug: string, characterId: number, entryId: number | null, body: GlossaryBody): Promise<boolean>

// PersonNameDialog.tsx
export interface PersonNameDialogProps {
  slug: string
  character: CharacterOut
  entry: GlossaryOut | null // null: a new name
  onSaved: () => void // close and re-read
  onClose: () => void
  onFormsChanged: () => void
  onDirtyChange?: (dirty: boolean) => void
}
```

- [ ] **Step 1: Write the failing tests** in `PersonNameDialog.test.tsx`, with `ichito = character({ id: 1, name_jp: '常坂 一登' })`, `vi.spyOn(api, ...)`, `mountToaster()` and `getTermNotes` mocked to `[]`:

```tsx
test('add: a term the character already owns by name is created without a link', async () => {
  // reply owner_ids: [1, 2]; type 常坂 / Tokisaka; click Add name
  expect(create).toHaveBeenCalledWith('s', { source_term: '常坂', target_term: 'Tokisaka', category: 'person', kind: 'fixed', notes: '', source_exclusions: [] })
  expect(update).not.toHaveBeenCalled()
  expect(onSaved).toHaveBeenCalledTimes(1)
})
test('add: a nickname nobody owns is linked to the character', async () => {
  // reply id 9, owner_ids: []; type いっくん / Ikkun
  expect(update).toHaveBeenCalledWith('s', 9, { character_id: 1 })
  expect(onSaved).toHaveBeenCalledTimes(1)
})
test('a failed link closes the popup and says the row was saved', async () => {
  expect(await findToast()).toHaveTextContent('Saved, but the name could not be linked to 常坂 一登.')
  expect(onSaved).toHaveBeenCalledTimes(1)
})
test('a refused save keeps the popup and its text')
  // create rejects ApiError(409, { detail: '"常坂" is already in the glossary' }): toast has the detail, onSaved not called, Japanese still 常坂
test('edit: fields are filled and Save sends the exact body')
  // entry id 4, 一登くん → Ichito-kun, reply owner_ids [1]; change English to Icchi-kun
  // update called once with ('s', 4, { source_term: '一登くん', target_term: 'Icchi-kun', category: 'person', kind: 'fixed', notes: '', source_exclusions: [] })
test('edit: a row that lost its owner is linked back')
  // reply owner_ids []: second update call is ('s', 4, { character_id: 1 })
test('edit: a row moved to another category is not linked')
  // choose Category 'other', reply category 'other', owner_ids []: update called once
test('Category shows in edit only')
test('headings and buttons')
  // dialog 'New name for 常坂 一登' with 'Add name'; dialog 'Edit 一登くん' with 'Save'
test('the save button waits for Japanese and English')
  // disabled when either is empty or only spaces, enabled with both
test('unsaved text in New form blocks Save and makes Escape ask')
  // flexible entry: type in 'New form'; Save disabled; Escape shows 'Discard changes?'
test('a re-read entry does not reset the text')
  // rerender with a new entry object of the same id: the typed English stays
```

- [ ] **Step 2: Run them.** `npx vitest run src/components/reference/PersonNameDialog.test.tsx`. Expected: FAIL, module not found.
- [ ] **Step 3: Move the form pieces.** `entryDraft.ts` takes `Draft` (as `EntryDraft`), `draftOf`, `exclusionsOf` and the body built in `EntryEdit`'s `save`. `EntryFields.tsx` takes the fields grid with `CATEGORIES`, `KINDS` and its classes; `showCategory` hides the Category label and select. `EntryEdit` renders `<EntryFields showCategory ... />` and sends `bodyOf(draft)`; its behaviour does not change. Drop the `mt-4` from the moved grid and keep it on a wrapper in `EntryEdit`.
- [ ] **Step 4: Implement `savePersonName`.** Create when `entryId` is null, else update. When the reply's `category` is `person` and its `owner_ids` lacks `characterId`, call `updateGlossaryEntry(slug, reply.id, { character_id: characterId })` inside its own try; return whether the row ended up with the character.
- [ ] **Step 5: Implement `PersonNameDialog`.** The draft is `useState(() => draftOf(entry))`, with `category: 'person'` for a new name. Dirty is `useBaseline(draft).dirty || formsDirty`. `saveDisabled` is a blank Japanese or English, or `formsDirty`. A refused save calls `showError(detailMessage(err, 'Could not save the name.'))`; a `false` result calls `showError` with the link text and still calls `onSaved()`. `GlossaryForms` renders under the fields when `entry?.kind === 'flexible'`. The heading uses the entry the popup was opened with.
- [ ] **Step 6: Run.** `npx vitest run src/components/reference/PersonNameDialog.test.tsx src/components/reference/EntryEdit.test.tsx src/components/reference/GlossaryTab.test.tsx`. Expected: PASS.
- [ ] **Step 7: Commit.** `git commit -m "feat: popup to add or edit a character's name"`

### Task 3: Open it from the Characters tab

**Files:**
- Modify: `src/components/reference/CharacterNames.tsx`, `src/components/reference/CharacterDetail.tsx`, `src/components/reference/CharactersTab.tsx`
- Test: `CharacterNames.test.tsx`, `CharacterDetail.test.tsx`, `CharactersTab.test.tsx` in the same folder

**Interfaces:**
- Consumes: `PersonNameDialog` from Task 2.
- Produces: `CharacterNames` gains `onDialogChange?: (open: boolean) => void`; `CharacterDetail` gains `onNamesDialogChange?: (open: boolean) => void` and passes it down.

- [ ] **Step 1: Update and add tests.** In `CharacterNames.test.tsx`, let `setup` take the character to show:

```tsx
test('a character with no rows shows only Add name')        // replaces the second half of "an empty group is left out, and no rows render nothing"
test('a group speaker shows no Add name')                    // character={group}, entries=[]: container is empty
test('Add name opens the popup, and saving re-reads')        // dialog 'New name for 常坂 一登'; after save: dialog gone, onChanged called
test('Edit opens the popup filled, and saving re-reads')     // replaces "Edit opens the glossary editor in place and saves the row"
  // dialog 'Edit 一登くん', English 'Ichito-kun'; no 'Save entry' button anywhere
test('the popup stays open when its row leaves the glossary') // open Edit, rerender with entries=[]: dialog and typed text remain
```

  Remove "Edit on another row is disabled while one row is being edited": the popup is modal. In `CharacterDetail.test.tsx` (two tests) and `CharactersTab.test.tsx` ("Add character is disabled while a name row edit is dirty"), find Cancel inside `getByRole('dialog')`, then click `Discard`; keep every other assertion. Add to `CharactersTab.test.tsx`, using the harness that bumps `reloadKey`:

```tsx
test('the name popup and its text survive a re-read that brings a waiting row', async () => {
  // no ?item=, one character; Add name, type いっくん; getProposals then resolves with a pending style proposal for another character; bump reloadKey
  // wait until the list shows 'Waiting for you 1'
  expect(within(screen.getByRole('dialog', { name: 'New name for 常坂 一登' })).getByLabelText('Japanese')).toHaveValue('いっくん')
})
```

- [ ] **Step 2: Run them.** `npx vitest run src/components/reference`. Expected: FAIL on the new and changed tests only.
- [ ] **Step 3: Wire `CharacterNames`.** State is `useState<{ entry: GlossaryOut | null } | null>(null)`. The Add name button uses `BTN` in the groups' two-column row (empty first cell), not shown when `isGroup(character, characters)`. The component returns null only when there are no groups, no button and no open popup. Render `PersonNameDialog` once after the groups, passing `entries.find((e) => e.id === open.entry?.id) ?? open.entry`. `onSaved` closes it and calls `onChanged`. Report `onDialogChange` from an effect on open or closed, with `false` on unmount. Remove the inline `EntryEdit` branch and `editLocked`; `PersonDetail` keeps `EntryEdit`.
- [ ] **Step 4: Hold the row.** In `CharactersTab`, keep `const [namesOpen, setNamesOpen] = useState(false)`, pass `setNamesOpen` as `onNamesDialogChange`, and call `useHeldRow(linkedRow, fallback, rereading || namesOpen)`. Hold on the popup being open, not on `detailDirty`: a style edit stays dirty while its own accept lands, and holding there would keep the finished row on screen.
- [ ] **Step 5: Run.** `npm test`, `npm run build`, `npm run lint`. Expected: all pass, no lint warning beyond the three known ones.
- [ ] **Step 6: Commit.** `git commit -m "feat: add and edit a character's names in a popup on Characters"`

### Task 4: Layout check and docs

**Files:**
- Modify: `e2e/layout.spec.ts`
- Modify: `docs/known-limits.md` (repo root), section "Person names on Characters (part 1)"

- [ ] **Step 1: Add the e2e test** `Reference Characters name popup fits`, modelled on the dialog part of `runner table and popup fit`. Give `characterFixture`'s row 104 `kind: 'flexible'` with three listed forms with long when-notes, shaped as `GlossaryForm` in `src/types.ts`, and mock `getTermNotes`' route (`services/api.ts`) to `[]`. For both themes at 390, 896 and 1440 px, height 800, open `?tab=characters&item=c1`, then for (a) Add name and (b) Edit on かずっち assert:
  - the dialog lies inside the viewport, and at 390 px fills it (left and top 0, right and bottom at the edges, within 1 px);
  - the page has no sideways overflow (`pageOverflow` at most 2) and neither has the dialog's scrolling body;
  - the save button is inside the viewport without scrolling.
- [ ] **Step 2: Run.** `npm run build && npx playwright test e2e/layout.spec.ts -g "Reference Characters|runner table|on a phone the Characters"`. Expected: PASS. Look at one screenshot per theme for the add popup before going on.
- [ ] **Step 3: Record the limits** in `docs/known-limits.md`: a name added on one character that names another is linked to the first; form buttons in the popup save at once and Discard does not undo them; focus is lost when a save moves a row to another group.
- [ ] **Step 4: Run everything once.** `npm test && npm run build && npm run lint && npm run e2e`. Expected: pass apart from the known failures above.
- [ ] **Step 5: Commit.** `git commit -m "test: layout check for the name popup, and its limits"`

After merge: add the entry to `AGENTS.md` with the test counts and the spec's field check.
